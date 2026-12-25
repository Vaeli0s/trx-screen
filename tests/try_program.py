"""Uses the finished TRX Screen.exe the way a person would, without a screen: python tests/try_program.py "build/TRX Screen/TRX Screen.exe"

It gets its own folder and its own port, so a TRX Screen that is already running is left alone.
"""
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

from PIL import Image

PORT = 47650
URL = "http://127.0.0.1:%d" % PORT
MINE = """import colorsys
from PIL import Image
from trx.draw import H, W


class Theme:
    name = "Mine"

    def __init__(self, settings):
        self.colour = tuple(int(255 * v) for v in colorsys.hsv_to_rgb(.5, 1, 1))

    def fps(self, scene):
        return 5

    def draw(self, scene):
        return Image.new("RGB", (W, H), self.colour)
"""


def main(exe):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as data:
        os.makedirs(os.path.join(data, "themes"))
        for name, code in (("extra.py", MINE), ("wrong.py", "this is not a theme")):
            with open(os.path.join(data, "themes", name), "w", encoding="utf-8") as f:
                f.write(code)
        with open(os.path.join(data, "settings.json"), "w", encoding="utf-8") as f:
            json.dump({"screen": "weact"}, f)  # chosen by hand, so no other screen on this PC is opened
        env = dict(os.environ, TRX_DATA=data, TRX_PORT=str(PORT))
        for key in [k for k in env if k.startswith(("PYTHON", "_PYI"))]:
            del env[key]
        started = time.monotonic()
        running = subprocess.Popen([exe, "--no-window"], env=env, cwd=data)
        try:
            use(data, started, running)
        finally:
            subprocess.run([exe, "--close"], env=env, cwd=data, timeout=40)
            code = running.wait(15) if running.poll() is None else running.returncode
        assert code == 0, "it ended with %r" % code
    print("closes by itself when asked: all good")


def use(data, started, running):
    while True:
        try:
            with urllib.request.urlopen(URL + "/", timeout=5) as r:
                page = r.read().decode()
            break
        except (urllib.error.URLError, OSError):
            assert running.poll() is None, "it stopped at the start"
            assert time.monotonic() - started < 60, "it did not start"
            time.sleep(.2)
    print("starts in %.1f seconds" % (time.monotonic() - started))
    token = re.search(r'token="([^"]+)"', page).group(1)

    def ask(path, body=None, raw=None, **headers):
        data = raw if raw is not None else None if body is None else json.dumps(body).encode()
        with urllib.request.urlopen(urllib.request.Request(URL + path, data, {"X-Token": token, **headers}), timeout=60) as r:
            return r.read()

    names = [t["id"] for t in json.loads(re.search(r"about=(\{.*?\}); let", page).group(1))["themes"]]
    assert names[:9] == ["tubes", "stats", "dashboard", "flip", "campfire", "aquarium", "terminal", "gif", "mine"], names
    assert "extra" in names and "wrong" not in names, names
    for name in names:
        im = Image.open(io.BytesIO(ask("/theme/%s.png" % name)))
        assert im.size == (240, 360), (name, im.size)
        assert name == "extra" or len(im.convert("RGB").getcolors(100000)) > 20, name
    print("draws", ", ".join(names))
    for name in names:
        state = json.loads(ask("/settings", {"theme": name}))
        time.sleep(.6)
        state = json.loads(ask("/state"))
        assert state["settings"]["theme"] == name and not state["broken"], state["broken"]
    assert state["status"] in ("missing", "starting"), state["status"]
    picture = io.BytesIO()
    frames = [Image.new("RGB", (40, 40), (i * 20, 90, 200 - i * 20)) for i in range(6)]
    frames[0].save(picture, "GIF", save_all=True, append_images=frames[1:], duration=100)
    state = json.loads(ask("/gif", raw=picture.getvalue(), **{"X-Name": "my.gif"}))
    assert state["gifs"] == ["my.gif", "planet.gif"], state["gifs"]
    picture = io.BytesIO()
    frames[0].save(picture, "PNG")
    assert json.loads(ask("/picture", raw=picture.getvalue()))["name"].endswith(".jpg")
    print("takes a GIF and a picture")
    with open(os.path.join(data, "log.txt"), encoding="utf-8") as f:
        log = f.read()
    assert "theme wrong could not be loaded" in log and "SyntaxError" in log, log
    assert "Traceback" not in log.replace("Traceback", "", 1), log  # nothing else went wrong
    print("writes what is wrong in log.txt")


if __name__ == "__main__":
    main(os.path.abspath(sys.argv[1]))
