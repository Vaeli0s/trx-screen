"""TRX Screen: draws a theme on the USB screen and serves the control window.

Start it with "TRX Screen" (the shortcut). Starting it again only opens the window.
The window is a page on this PC only (127.0.0.1); other devices cannot reach it.
"""
import copy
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
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import serial
from PIL import Image, ImageDraw

import themes
from trx import SUPPORT, VERSION, gifs, lcd, pages, screens, weather
from trx.draw import H, W, text
from trx.places import DATA, GIFS, ROOT, prepare
from trx.scene import PARTS, Scene, heat_zone, is_wide
from trx.sensors import Sensors
from trx.tray import Tray

PORT = int(os.environ.get("TRX_PORT") or 47635)
URL = "http://127.0.0.1:%d/" % PORT
SETTINGS_FILE = os.path.join(DATA, "settings.json")
DEFAULTS = {"theme": "tubes", "animations": True, "brightness": 80, "hot_at": 85, "turn": 0,
            "unit": "c", "clock": "24", "colours": {}, "gif": "planet.gif", "gif_size": "balanced", "show": {},
            "night": False, "night_from": 22, "night_to": 7, "night_brightness": 20, "screen": "auto",
            "city": "", "lat": None, "lon": None, "pages": pages.start()}
CHOICES = {"unit": ("c", "f"), "clock": ("24", "12"), "gif_size": ("smooth", "balanced", "large"), "screen": ("auto", *screens.MODELS)}
MAX_FILE = 40 * 1024 * 1024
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
    for key, low, high in (("brightness", 10, 100), ("hot_at", 60, 95), ("night_from", 0, 23), ("night_to", 0, 23), ("night_brightness", 0, 100)):
        if is_number(new.get(key)):
            out[key] = int(max(low, min(high, new[key])))
    if is_number(new.get("turn")) and new["turn"] in (0, 90, 180, 270):
        out["turn"] = int(new["turn"])
    elif new.get("upside_down") is True:  # settings saved by the first version
        out["turn"] = 180
    for key in ("animations", "night"):
        if isinstance(new.get(key), bool):
            out[key] = new[key]
    wanted = new["colours"] if isinstance(new.get("colours"), dict) else {"tubes": new.get("cool_colour")}  # the first versions had one
    out["colours"] = {**old["colours"], **{k: v for k, v in wanted.items() if k in THEMES and isinstance(v, str) and v in getattr(THEMES[k], "colours", {})}}
    show = new["show"] if isinstance(new.get("show"), dict) else {}
    if new.get("gif_stats") is False and "show" not in new:  # one switch for everything under a GIF, until version 1.3
        show = {"gif": dict.fromkeys(THEMES["gif"].parts, False)}
    out["show"] = dict(old["show"])
    for name, parts in show.items():
        if name in THEMES and isinstance(parts, dict):
            known = getattr(THEMES[name], "parts", ())
            out["show"][name] = {**old["show"].get(name, {}), **{p: v for p, v in parts.items() if p in known and isinstance(v, bool)}}
    if "pages" in new:
        out["pages"] = pages.clean(new["pages"], old["pages"], pages.listing())
    if isinstance(new.get("gif"), str) and new["gif"] in gifs.listing(GIFS):
        out["gif"] = new["gif"]
    if (isinstance(new.get("city"), str) and new["city"].strip() and is_number(new.get("lat")) and is_number(new.get("lon"))
            and abs(new["lat"]) <= 90 and abs(new["lon"]) <= 180):
        out.update(city=new["city"].strip()[:60], lat=float(new["lat"]), lon=float(new["lon"]))
    return out


def look(name, s):
    """Everything a theme is started with. When this changes, the theme starts again."""
    gif = (s["gif"], s["gif_size"]) if name == "gif" else ()
    return name, themes.colour_of(name, THEMES[name], s), s["hot_at"], s["unit"], s["clock"], s["turn"], tuple(sorted(themes.shown(name, THEMES[name], s) or ())), *gif


def brightness_now(s, hour):
    start, end = s["night_from"], s["night_to"]
    night = start <= hour < end if start < end else hour >= start or hour < end  # most nights pass midnight
    return s["night_brightness"] if s["night"] and night and start != end else s["brightness"]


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
        self.scene, self.screen = Scene(self.settings), None
        self.scene.now = dt.datetime.now()
        self.editor, self.editor_lock = THEMES["mine"](self.settings) if "mine" in THEMES else None, threading.Lock()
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
            other_screen = before["screen"] != self.settings["screen"]
        if new.get("animations") is True:  # the switch was turned on by hand: try again
            self.calm, self.lost = False, []
        if moved:
            self.weather = None
            self.weather_wake.set()
        if other_screen:
            self.restart()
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
        scene.cores = data.get("cores") or []
        for key in ("ram_used", "ram_total", "cpu_ghz", "cpu_power", "gpu_ghz", "gpu_power", "gpu_fan", "gpu_mem_used", "gpu_mem_total"):
            setattr(scene, key, data.get(key))

    def draw(self, scene, s):
        """The next picture. A theme with a mistake in it gives way to the first theme."""
        now = look(s["theme"], s)
        fresh = now != getattr(self, "look", None)
        if fresh:
            self.look, self.broken = now, None
            scene.settings = s
        try:
            if fresh:
                self.theme = themes.make(s["theme"], THEMES[s["theme"]], s)
            return themes.picture(self.theme, scene), fresh
        except Exception:
            logging.exception("theme %s stopped working", s["theme"])
            self.broken, self.theme = s["theme"], themes.make("tubes", THEMES["tubes"], s)
            return themes.picture(self.theme, scene), True

    def screen_loop(self):
        sensors, screen, scene, calm = Sensors(), screens.make(self.settings["screen"]), self.scene, {}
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
                    look_at, there = start + 3, screens.plugged_in(s["screen"])
                    if there and unplugged:  # plugged in again by hand: no need to wait any longer
                        self.lost, retry_at = [], 0.0
                    unplugged = not there
                if not screen.is_open and time.monotonic() >= retry_at:
                    if self.status not in ("busy", "frozen"):
                        self.status = "starting"
                    screen = screens.make(s["screen"])
                    screen.open()
                    self.screen, shown_brightness = screen.name, None
                if screen.is_open:
                    bright = brightness_now(s, scene.now.hour)
                    if shown_brightness != bright:
                        screen.brightness(bright)
                        shown_brightness = bright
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
                # never faster than its speed, so the screen always gets a moment to breathe
                rest = start + max(1 / max(.2, min(15, self.theme.fps(scene))), sent / screen.speed) - time.monotonic()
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
        key = self.preview_key(name, s)
        with self.preview_lock:
            if key not in self.previews:
                scene = Scene(s)
                scene.cpu, scene.gpu, scene.cpu_use, scene.gpu_use = 62.0, 48.0, 34.0, 18.0
                scene.ram_used, scene.ram_total, scene.weather = 14.0, 32.0, {"temp": 18, "icon": "partly"}
                theme = themes.make(name, THEMES[name], s)
                loader = getattr(theme, "loader", None)
                if loader:
                    loader.join(30)
                for i in range(0 if name != "mine" else 65, 70):  # some themes need a moment to fill, so big steps first
                    scene.cpu, scene.gpu = 62 + 9 * math.sin(i * .5) * math.sin(i * .13), 48 + 4 * math.sin(i * .2)
                    scene.example()
                    scene.step(dt.datetime(2026, 1, 9, 10, 9, 12), 2 if i < 55 else 0.2, True)
                    im = themes.picture(theme, scene)
                buf = io.BytesIO()
                im.resize((im.width * 3 // 4, im.height * 3 // 4), Image.LANCZOS).save(buf, "PNG")
                self.previews = {k: v for k, v in self.previews.items() if k[0] != name}
                self.previews[key] = buf.getvalue()
            return self.previews[key]

    @staticmethod
    def preview_key(name, s):
        return look(name, dict(s, turn=90 if is_wide(s) else 0)) + ((s["city"], json.dumps(s["pages"])) if name == "mine" else ())

    def page_picture(self, new, turn):
        """The page being put together in the window, before the slower screen has it. Also where its pieces are."""
        s = dict(self.settings, pages=pages.clean(new, self.settings["pages"], pages.listing()))
        s["turn"] = turn if turn in (0, 90, 180, 270) else s["turn"]
        scene = copy.copy(self.scene)
        scene.settings, scene.weather = s, self.weather
        with self.editor_lock:
            return self.editor.draw(scene), self.editor.boxes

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
                "speed": round(self.speed, 1), "screen": self.screen,
                "pictures": {k: "%08x" % zlib.crc32(repr(self.preview_key(k, s)).encode()) for k in THEMES}}


def make_handler(app, close, token):
    hosts = {"127.0.0.1:%d" % PORT, "localhost:%d" % PORT}
    about = json.dumps({
        "themes": [{"id": k, "name": t.name, "options": getattr(t, "options", ()), "colours": [(c, *v) for c, v in getattr(t, "colours", {}).items()],
                    "parts": [(p, PARTS[p], p not in getattr(t, "extra", ())) for p in getattr(t, "parts", ()) if p in PARTS]} for k, t in THEMES.items()],
        "screens": [(k, m.name) for k, m in screens.MODELS.items()],
        "version": VERSION, "support": SUPPORT, "kinds": pages.KINDS, "readings": pages.READINGS, "looks": pages.LOOKS, "most": pages.MOST, "start": pages.START,
    }).replace("<", "\\u003c")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, body, kind="application/json", code=200, boxes=None):
            if not isinstance(body, bytes):
                body = json.dumps(body, ensure_ascii=False).encode()
            try:
                self.send_response(code)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                if boxes is not None:
                    self.send_header("X-Boxes", json.dumps(boxes))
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
                with open(os.path.join(ROOT, "window.html"), encoding="utf-8") as f:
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
            if path.startswith("/picture/") and path[9:] in pages.listing():
                with open(os.path.join(pages.PICTURES, path[9:]), "rb") as f:
                    return self.reply(f.read(), "image/jpeg")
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
            if self.path in ("/gif", "/picture"):
                if not 0 < size <= MAX_FILE:
                    self.close_connection = True
                    return self.reply({"error": "too large"}, code=413)
                if self.path == "/picture":
                    name = pages.add_picture(self.rfile.read(size))
                    return self.reply({"name": name}) if name else self.reply({"error": "not a picture"}, code=415)
                name = app.add_gif(urllib.parse.unquote(self.headers.get("X-Name") or "gif"), self.rfile.read(size))
                if not name:
                    return self.reply({"error": "not a gif"}, code=415)
                app.change({"gif": name, "theme": "gif"})
                return self.reply(app.state())
            try:
                if not 0 <= size <= 60_000:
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
            if self.path == "/page" and app.editor:
                im, boxes = app.page_picture(body.get("pages"), body.get("turn"))
                buf = io.BytesIO()
                im.save(buf, "PNG", compress_level=1)
                return self.reply(buf.getvalue(), "image/png", boxes=boxes)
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
            subprocess.Popen([edge, "--app=" + URL, "--window-size=1020,860"])
            return
    webbrowser.open(URL)


def already_running():
    try:
        with urllib.request.urlopen(URL + "hello", timeout=2) as r:
            return json.load(r).get("app") == "trx-screen"
    except (OSError, ValueError):
        return False


def close_running():
    """Ask the app that is running to close, and wait until it has. The installer does this before an update."""
    if already_running():
        with urllib.request.urlopen(URL, timeout=5) as r:
            token = re.search(r'token="([^"]+)"', r.read().decode()).group(1)
        urllib.request.urlopen(urllib.request.Request(URL + "quit", b"{}", {"X-Token": token}), timeout=5).close()
        end = time.monotonic() + 15
        while already_running() and time.monotonic() < end:
            time.sleep(.2)
        time.sleep(3)  # it still says goodbye on the screen


def main():
    if "--close" in sys.argv:
        return close_running()
    quiet = "--no-window" in sys.argv
    if already_running():
        if not quiet:
            open_window()
        return
    prepare()
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(message)s", handlers=[
        logging.handlers.RotatingFileHandler(os.path.join(DATA, "log.txt"), maxBytes=200_000, backupCount=1, encoding="utf-8", delay=True)])
    for name, why in themes.problems.items():
        logging.warning("theme %s could not be loaded\n%s", name, why)
    app = App()

    def close():  # from another thread, because the server waits for its own requests to end
        threading.Thread(target=server.shutdown, daemon=True).start()

    ThreadingHTTPServer.allow_reuse_address = False
    ThreadingHTTPServer.request_queue_size = 64  # the window asks for all theme pictures at once
    server = ThreadingHTTPServer(("127.0.0.1", PORT), make_handler(app, close, secrets.token_urlsafe(24)))
    screen = threading.Thread(target=app.screen_loop)
    screen.start()
    threading.Thread(target=app.weather_loop, daemon=True).start()
    tray = Tray(os.path.join(ROOT, "assets", "icon.ico"), [(k, t.name) for k, t in THEMES.items()], lambda: app.settings["theme"],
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
