"""TRX Screen: draws a theme on the USB screen and serves the control window.

Start it with "TRX Screen" (the shortcut). Starting it again only opens the window.
The window is a page on this PC only (127.0.0.1); other devices cannot reach it.
"""
import datetime as dt
import io
import json
import logging
import logging.handlers
import math
import os
import re
import secrets
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import serial
from PIL import Image, ImageDraw

import themes
from trx import gifs, lcd, weather
from trx.draw import H, W, text
from trx.scene import Scene, heat_zone, is_wide
from trx.sensors import Sensors
from trx.tray import Tray

HERE = os.path.dirname(os.path.abspath(__file__))
GIFS = os.path.join(HERE, "gifs")
PORT = 47635
URL = "http://127.0.0.1:%d/" % PORT
SETTINGS_FILE = os.path.join(HERE, "settings.json")
DEFAULTS = {"theme": "tubes", "animations": True, "brightness": 80, "hot_at": 85, "turn": 0,
            "cool_colour": "sky", "gif": "planet.gif", "gif_size": "balanced", "gif_stats": True,
            "city": "", "lat": None, "lon": None}
CHOICES = {"cool_colour": ("sky", "mint", "lilac", "silver"), "gif_size": ("smooth", "balanced", "large")}
LOOK = ("theme", "cool_colour", "hot_at", "gif", "gif_size", "gif_stats", "turn")  # a change here starts the theme again
MAX_GIF = 40 * 1024 * 1024
EASY = 120 * 1024  # bytes a second; the screen can take about 155
THEMES = themes.load_all()


def is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def clean(new, old):
    """Keep only known settings with sensible values."""
    out = dict(old)
    if new.get("theme") in THEMES:
        out["theme"] = new["theme"]
    for key, values in CHOICES.items():
        if new.get(key) in values:
            out[key] = new[key]
    for key, low, high in (("brightness", 10, 100), ("hot_at", 60, 95)):
        if is_number(new.get(key)):
            out[key] = int(max(low, min(high, new[key])))
    if is_number(new.get("turn")) and new["turn"] in (0, 90, 180, 270):
        out["turn"] = int(new["turn"])
    elif new.get("upside_down") is True:  # settings saved by the first version
        out["turn"] = 180
    for key in ("animations", "gif_stats"):
        if isinstance(new.get(key), bool):
            out[key] = new[key]
    if isinstance(new.get("gif"), str) and new["gif"] in gifs.listing(GIFS):
        out["gif"] = new["gif"]
    if (isinstance(new.get("city"), str) and new["city"].strip() and is_number(new.get("lat")) and is_number(new.get("lon"))
            and abs(new["lat"]) <= 90 and abs(new["lon"]) <= 180):
        out.update(city=new["city"].strip()[:60], lat=float(new["lat"]), lon=float(new["lon"]))
    return out


class App:
    def __init__(self):
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.wake = threading.Event()
        self.weather_wake = threading.Event()
        self.restart_screen = threading.Event()
        self.settings = self.load()
        self.weather, self.weather_error = None, False
        self.status = "starting"
        self.frame = Image.new("RGB", (W, H), (24, 26, 34))
        self.theme, self.broken = None, None
        self.afterburner = False
        self.speed = 0.0  # pictures a second, measured
        self.previews, self.preview_lock = {}, threading.Lock()
        self.lost = []  # when the screen dropped out lately
        self.calm = False  # animations paused by the app, because the screen kept dropping out

    @staticmethod
    def load():
        try:
            with open(SETTINGS_FILE, encoding="utf-8") as f:
                return clean(json.load(f), DEFAULTS)
        except (OSError, ValueError, AttributeError):
            return dict(DEFAULTS)

    def change(self, new):
        with self.lock:
            before, self.settings = self.settings, clean(new, self.settings)
            tmp = SETTINGS_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.settings, f, ensure_ascii=False, indent=2)
            os.replace(tmp, SETTINGS_FILE)
            moved = (before["lat"], before["lon"]) != (self.settings["lat"], self.settings["lon"])
        if new.get("animations") is True:  # the switch was turned on by hand: try again
            self.calm, self.lost = False, []
        if moved:
            self.weather = None
            self.weather_wake.set()
        self.wake.set()

    def rotate(self):
        self.change({"turn": (self.settings["turn"] + 90) % 360})

    def restart(self):
        self.status, self.lost = "starting", []
        self.restart_screen.set()
        self.wake.set()

    def weather_loop(self):
        good = 0.0
        while not self.stop.is_set():
            s, wait = self.settings, 20 * 60
            if s["lat"] is not None:
                try:
                    found = weather.current(s["lat"], s["lon"])
                    if (s["lat"], s["lon"]) == (self.settings["lat"], self.settings["lon"]):
                        self.weather, self.weather_error, good = found, False, time.monotonic()
                except (OSError, ValueError, KeyError):
                    self.weather_error, wait = True, 2 * 60
                    if time.monotonic() - good > 3 * 3600:  # too old to trust
                        self.weather = None
            self.weather_wake.wait(wait)
            self.weather_wake.clear()

    # --- drawing ---------------------------------------------------------------------

    def read(self, sensors, scene, calm):
        """New readings, once a second, with jumpy numbers settled a little."""
        data = sensors.read()
        self.afterburner = bool(data["afterburner"])
        for key, name in (("cpu", "cpu_temp"), ("gpu", "gpu_temp"), ("cpu_use", "cpu_use"), ("gpu_use", "gpu_use")):
            v, old = data[name], calm.get(key)
            calm[key] = v if v is None or old is None else old + (v - old) * 0.5
            setattr(scene, key, calm[key])
        scene.ram_used, scene.ram_total = data["ram_used"], data["ram_total"]

    def draw(self, scene, s):
        """The next picture. A theme with a mistake in it gives way to the first theme."""
        look = [s[k] for k in LOOK]
        fresh = look != getattr(self, "look", None)
        if fresh:
            self.look, self.broken = look, None
            scene.settings = s
        try:
            if fresh:
                self.theme = THEMES[s["theme"]](s)
            return themes.picture(self.theme, scene), fresh
        except Exception:
            logging.exception("theme %s stopped working", s["theme"])
            self.broken, self.theme = s["theme"], THEMES["tubes"](s)
            return themes.picture(self.theme, scene), True

    def screen_loop(self):
        sensors, screen, scene, calm = Sensors(), lcd.Screen(), Scene(self.settings), {}
        shown_brightness, retry_at, next_read, last = None, 0.0, 0.0, time.monotonic()
        count, count_from = 0, last
        look_at, unplugged = 0.0, False
        time.sleep(0.3)  # processor use needs two moments to compare
        while not self.stop.is_set():
            s, start = self.settings, time.monotonic()
            if start >= next_read:
                self.read(sensors, scene, calm)
                next_read = start + 1
            for part in ("cpu", "gpu"):
                setattr(scene, part + "_zone", heat_zone(getattr(scene, part), s["hot_at"], getattr(scene, part + "_zone")))
            scene.settings, scene.weather = s, self.weather
            moving = s["animations"] and not self.calm
            scene.step(dt.datetime.now(), min(start - last, 0.5), moving)
            last = start
            self.frame, fresh = self.draw(scene, s)
            sent = 0
            try:
                if self.restart_screen.is_set():
                    self.restart_screen.clear()
                    screen.close()
                    retry_at = 0.0
                if self.lost and not screen.is_open and start - self.lost[-1] > 10 and start >= look_at:
                    look_at, there = start + 3, lcd.find_port() is not None
                    if there and unplugged:  # plugged in again by hand: no need to wait any longer
                        self.lost, retry_at = [], 0.0
                    unplugged = not there
                if not screen.is_open and time.monotonic() >= retry_at:
                    if self.status not in ("busy", "frozen"):
                        self.status = "starting"
                    screen.open()
                    shown_brightness = None
                if screen.is_open:
                    if shown_brightness != s["brightness"]:
                        screen.brightness(s["brightness"])
                        shown_brightness = s["brightness"]
                    sent = screen.show(self.frame, s["turn"], reveal=fresh and moving)
                    self.status = "on"
            except lcd.ScreenBusy:
                self.status, retry_at = "busy", time.monotonic() + 4
            except lcd.ScreenFrozen:
                if self.status != "frozen":
                    logging.warning("the screen is there but does not answer")
                self.status, retry_at = "frozen", time.monotonic() + 4
            except (lcd.ScreenMissing, serial.SerialException, OSError) as e:
                if screen.is_open:
                    logging.warning("lost the screen: %r with theme %s, %s", e, s["theme"], screen.explain())
                    self.lost = [t for t in self.lost if time.monotonic() - t < 3600] + [time.monotonic()]
                    if len(self.lost) >= 2 and not self.calm:
                        logging.warning("animations paused")
                        self.calm = True
                screen.close()
                # wait longer each time, so a screen in trouble is not restarted over and over
                self.status, retry_at = "missing", time.monotonic() + (4, 4, 8, 30, 120, 600)[min(5, len(self.lost))]
            count += 1
            if start - count_from >= 3:
                self.speed, count, count_from = count / (start - count_from), 0, start
            if moving:
                # never faster than EASY bytes a second, so the screen always gets a moment to breathe
                rest = start + max(1 / max(.2, min(15, self.theme.fps(scene))), sent / EASY) - time.monotonic()
            else:
                rest = 1 - time.time() % 1
            if self.wake.wait(max(0.002, rest)):
                self.wake.clear()
        if screen.is_open:  # do not leave an old time and temperature standing there
            try:
                screen.show(self.goodbye(), self.settings["turn"], reveal=True)
            except (serial.SerialException, OSError):
                pass
            screen.close()

    def goodbye(self):
        w, h = (H, W) if is_wide(self.settings) else (W, H)
        im = Image.new("RGB", (w, h), (252, 253, 254))
        d = ImageDraw.Draw(im)
        text(d, (w // 2, h // 2 - 4), "TRX Screen", "bold", 28, (22, 27, 38), "ms")
        text(d, (w // 2, h // 2 + 26), "is closed", "medium", 19, (92, 101, 117), "ms")
        return im

    def preview(self, name):
        """A small example picture of a theme for the control window."""
        s = dict(self.settings, city=self.settings["city"] or "Paris")
        key = (name, is_wide(s), *(s[k] for k in LOOK[1:-1]))
        with self.preview_lock:
            if key not in self.previews:
                scene = Scene(s)
                scene.cpu, scene.gpu, scene.cpu_use, scene.gpu_use = 62.0, 48.0, 34.0, 18.0
                scene.ram_used, scene.ram_total, scene.weather = 14.0, 32.0, {"temp": 18, "icon": "partly"}
                theme = THEMES[name](s)
                loader = getattr(theme, "loader", None)
                if loader:
                    loader.join(30)
                for i in range(70):  # some themes need a moment to fill, so big steps first
                    scene.cpu, scene.gpu = 62 + 9 * math.sin(i * .5) * math.sin(i * .13), 48 + 4 * math.sin(i * .2)
                    scene.step(dt.datetime(2026, 1, 9, 10, 9, 12), 2 if i < 55 else 0.2, True)
                    im = themes.picture(theme, scene)
                buf = io.BytesIO()
                im.resize((im.width * 3 // 4, im.height * 3 // 4), Image.LANCZOS).save(buf, "PNG")
                self.previews = {k: v for k, v in self.previews.items() if k[0] != name}
                self.previews[key] = buf.getvalue()
            return self.previews[key]

    def add_gif(self, name, data):
        """Save a copy in the gifs folder. Returns its name, or None when it is not a picture we can play."""
        os.makedirs(GIFS, exist_ok=True)
        tmp = os.path.join(GIFS, "upload-%s.part" % secrets.token_hex(6))
        try:
            with open(tmp, "wb") as f:
                f.write(data)
            ending = gifs.check(tmp)
            if not ending:
                return None
            stem = re.sub(r"[^\w\- ]+", " ", os.path.splitext(name)[0]).strip()[:50] or "gif"
            final, n = stem + ending, 2
            while os.path.exists(os.path.join(GIFS, final)):
                final, n = "%s %d%s" % (stem, n, ending), n + 1
            os.replace(tmp, os.path.join(GIFS, final))
            return final
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)

    def state(self):
        s = self.settings
        return {"status": self.status, "settings": s, "afterburner": self.afterburner, "broken": self.broken,
                "calm": self.calm, "dropping": len(self.lost) >= 3,
                "weather": self.weather is not None, "weather_error": self.weather_error,
                "note": getattr(self.theme, "note", "") if s["theme"] == "gif" else "", "gifs": gifs.listing(GIFS),
                "speed": round(self.speed, 1)}


def make_handler(app, close, token):
    hosts = {"127.0.0.1:%d" % PORT, "localhost:%d" % PORT}
    about = json.dumps({"themes": [{"id": k, "name": t.name, "options": getattr(t, "options", ())} for k, t in THEMES.items()]}).replace("<", "\\u003c")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, body, kind="application/json", code=200):
            if not isinstance(body, bytes):
                body = json.dumps(body, ensure_ascii=False).encode()
            try:
                self.send_response(code)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Frame-Options", "DENY")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(body)
            except ConnectionError:  # the window was closed or reloaded meanwhile
                self.close_connection = True

        def allowed(self, need_token):
            # other websites open in a browser must not be able to use this page
            if self.headers.get("Host") not in hosts:
                return False
            return not need_token or secrets.compare_digest((self.headers.get("X-Token") or "").encode(), token.encode())

        def do_GET(self):
            path = self.path.split("?")[0]
            theme = path[7:-4] if path.startswith("/theme/") and path.endswith(".png") else None
            if not self.allowed(path == "/state"):
                return self.reply({"error": "not allowed"}, code=403)
            if path == "/":
                with open(os.path.join(HERE, "window.html"), encoding="utf-8") as f:
                    page = f.read().replace("__TOKEN__", token).replace("__ABOUT__", about)
                return self.reply(page.encode(), "text/html; charset=utf-8")
            if path == "/hello":
                return self.reply({"app": "trx-screen"})
            if path == "/frame.png":
                buf = io.BytesIO()
                app.frame.save(buf, "PNG", compress_level=1)
                return self.reply(buf.getvalue(), "image/png")
            if theme in THEMES:
                try:
                    return self.reply(app.preview(theme), "image/png")
                except Exception:  # a theme with a mistake simply has no picture
                    logging.exception("no preview for %s", theme)
            if path == "/state":
                return self.reply(app.state())
            self.reply({"error": "not found"}, code=404)

        def do_POST(self):
            if not self.allowed(True):
                self.close_connection = True
                return self.reply({"error": "not allowed"}, code=403)
            try:
                size = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                size = -1
            if self.path == "/gif":
                if not 0 < size <= MAX_GIF:
                    self.close_connection = True
                    return self.reply({"error": "too large"}, code=413)
                name = app.add_gif(urllib.parse.unquote(self.headers.get("X-Name") or "gif"), self.rfile.read(size))
                if not name:
                    return self.reply({"error": "not a gif"}, code=415)
                app.change({"gif": name, "theme": "gif"})
                return self.reply(app.state())
            try:
                if not 0 <= size <= 10_000:
                    raise ValueError
                body = json.loads(self.rfile.read(size) or b"{}")
                if not isinstance(body, dict):
                    raise ValueError
            except ValueError:
                self.close_connection = True
                return self.reply({"error": "bad request"}, code=400)
            if self.path == "/settings":
                app.change(body)
                return self.reply(app.state())
            if self.path == "/city":
                name = str(body.get("name", "")).strip()[:60]
                try:
                    return self.reply({"found": weather.search(name) if len(name) > 1 else []})
                except (OSError, ValueError, KeyError):
                    return self.reply({"error": "offline"}, code=502)
            if self.path == "/restart":
                app.restart()
                return self.reply(app.state())
            if self.path == "/folder":
                os.makedirs(GIFS, exist_ok=True)
                os.startfile(GIFS)
                return self.reply({"ok": True})
            if self.path == "/quit":
                self.reply({"ok": True})
                return close()
            self.reply({"error": "not found"}, code=404)

    return Handler


def open_window():
    for root in (os.environ.get("ProgramFiles(x86)", ""), os.environ.get("ProgramFiles", "")):
        edge = os.path.join(root, r"Microsoft\Edge\Application\msedge.exe")
        if os.path.exists(edge):
            subprocess.Popen([edge, "--app=" + URL, "--window-size=960,800"])
            return
    webbrowser.open(URL)


def already_running():
    try:
        with urllib.request.urlopen(URL + "hello", timeout=2) as r:
            return json.load(r).get("app") == "trx-screen"
    except (OSError, ValueError):
        return False


def main():
    quiet = "--no-window" in sys.argv
    if already_running():
        if not quiet:
            open_window()
        return
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(message)s", handlers=[
        logging.handlers.RotatingFileHandler(os.path.join(HERE, "log.txt"), maxBytes=200_000, backupCount=1, encoding="utf-8", delay=True)])
    app = App()

    def close():  # from another thread, because the server waits for its own requests to end
        threading.Thread(target=server.shutdown, daemon=True).start()

    ThreadingHTTPServer.allow_reuse_address = False
    ThreadingHTTPServer.request_queue_size = 64  # the window asks for all theme pictures at once
    server = ThreadingHTTPServer(("127.0.0.1", PORT), make_handler(app, close, secrets.token_urlsafe(24)))
    screen = threading.Thread(target=app.screen_loop)
    screen.start()
    threading.Thread(target=app.weather_loop, daemon=True).start()
    tray = Tray(os.path.join(HERE, "assets", "icon.ico"), [(k, t.name) for k, t in THEMES.items()], lambda: app.settings["theme"],
                on_open=open_window, on_theme=lambda name: app.change({"theme": name}), on_rotate=app.rotate, on_restart=app.restart, on_close=close)
    tray.start()
    if not quiet:
        open_window()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    tray.stop()
    app.stop.set()
    app.wake.set()
    screen.join(10)


if __name__ == "__main__":
    main()
