"""Run with: python -m unittest discover tests      (no screen needed)"""
import datetime as dt
import os
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app  # noqa: E402
import themes  # noqa: E402
from trx import gifs, lcd, tray  # noqa: E402
from trx.tray import Tray  # noqa: E402
from trx.scene import COOL, HOT, WARM, Scene, heat_zone  # noqa: E402

SETTINGS = dict(app.DEFAULTS, city="Paris")


class Sending(unittest.TestCase):
    def test_boxes_rebuild_the_picture(self):
        r = np.random.default_rng(1)
        for changes in (0, 1, 50, 3000):
            old = r.integers(0, 65535, (lcd.H, lcd.W), dtype=np.uint16)
            new = old.copy()
            for _ in range(changes):
                new[r.integers(lcd.H), r.integers(lcd.W)] ^= 1
            boxes = lcd.changed_boxes(old, new)
            for x0, y0, x1, y1 in boxes:
                self.assertTrue(x0 % 8 == y0 % 8 == 0 and x1 % 8 == y1 % 8 == 7)  # never smaller than a tile
                old[y0:y1 + 1, x0:x1 + 1] = new[y0:y1 + 1, x0:x1 + 1]
            self.assertTrue((old == new).all())

    def test_command_layout(self):
        self.assertEqual(lcd.Screen._pack(1, 2, 319, 479, 197), bytes((0, 64, 36, 253, 223, 197)))

    def test_turning(self):
        class Port:
            def write(self, b):
                pass
        for turn, corner in ((0, (0, 0)), (90, (0, 319)), (180, (479, 319)), (270, (479, 0))):  # clockwise: top left goes to top right first
            im = Image.new("RGB", (480, 320) if turn % 180 else (320, 480))
            im.putpixel((0, 0), (255, 255, 255))
            screen = lcd.Screen()
            screen.port = Port()
            screen.show(im, turn)
            self.assertEqual(screen.shown.shape, (480, 320))
            self.assertEqual([tuple(map(int, p)) for p in np.argwhere(screen.shown)], [corner])

    def test_everything_sent_makes_the_picture(self):
        class Port:
            data = b""

            def write(self, b):
                self.data += b
        screen, page = lcd.Screen(), np.zeros((lcd.H, lcd.W), np.uint16)
        screen.port = port = Port()
        r = np.random.default_rng(2)
        for reveal in (True, False, True):
            im = Image.fromarray(r.integers(0, 255, (lcd.H, lcd.W, 3), dtype=np.uint8))
            port.data = b""
            screen.show(im, reveal=reveal)
            i = 0
            while i < len(port.data):
                n = int.from_bytes(port.data[i:i + 5], "big")
                x0, y0, x1, y1 = n >> 30, n >> 20 & 1023, n >> 10 & 1023, n & 1023
                self.assertEqual(port.data[i + 5], 197)
                size = (x1 - x0 + 1) * (y1 - y0 + 1) * 2
                page[y0:y1 + 1, x0:x1 + 1] = np.frombuffer(port.data[i + 6:i + 6 + size], "<u2").reshape(y1 - y0 + 1, x1 - x0 + 1)
                i += 6 + size
            self.assertTrue((page == lcd.to_rgb565(im)).all())


class DroppingOut(unittest.TestCase):
    def test_a_failing_screen_is_not_restarted_over_and_over(self):
        opened, a = [], app.App()
        a.change = None  # nothing in this test may touch the saved settings
        a.settings = dict(SETTINGS, theme="terminal")

        class Failing:
            is_open, tries = False, 0

            def open(self):
                opened.append(clock[0])
                self.is_open = True

            def show(self, *args, **more):
                if len(opened) < 40:
                    raise app.serial.SerialException("gone")

            def close(self):
                self.is_open = False

            def brightness(self, percent):
                pass

            def explain(self):
                return ""

        clock, real = [1000.0], (app.time.monotonic, app.lcd.Screen, app.time.sleep, app.lcd.find_port)

        class Wake:
            def wait(self, seconds):
                clock[0] += max(seconds, .05)
                if clock[0] > 2000:
                    a.stop.set()

            def clear(self):
                pass
        a.wake = Wake()
        app.time.monotonic, app.lcd.Screen, app.time.sleep, app.lcd.find_port = (lambda: clock[0]), Failing, (lambda s: None), (lambda: "COM9")
        app.logging.disable()
        try:
            a.screen_loop()
        finally:
            app.time.monotonic, app.lcd.Screen, app.time.sleep, app.lcd.find_port = real
            app.logging.disable(app.logging.NOTSET)
        self.assertTrue(a.calm)
        self.assertLessEqual(len(opened), 8)  # in more than 16 minutes


class Drawing(unittest.TestCase):
    def test_every_theme_in_every_state(self):
        found = themes.load_all()
        self.assertGreaterEqual(len(found), 7)
        full = dict(cpu=71.4, gpu=100.0, cpu_use=100.0, gpu_use=0.0, ram_used=63.9, ram_total=64.0, weather={"temp": -12.4, "icon": "snow"})
        nothing = dict(cpu=None, gpu=None, cpu_use=None, gpu_use=None, ram_used=0.0, ram_total=0.0, weather=None)
        for name, theme in found.items():
            for state in (full, nothing):
                for moving, turn in ((True, 0), (False, 0), (True, 90), (False, 270)):
                    with self.subTest(theme=name, moving=moving, turn=turn, empty=state is nothing):
                        settings = dict(SETTINGS, turn=turn)
                        t, scene = theme(settings), Scene(settings)
                        for i in range(12):
                            for key, value in state.items():
                                setattr(scene, key, value)
                            scene.step(dt.datetime(2026, 12, 31, 23, 59, 55) + dt.timedelta(seconds=i), 0.1, moving)
                            im = themes.picture(t, scene)
                            self.assertEqual((im.size, im.mode), ((480, 320) if turn else (320, 480), "RGB"))
                            self.assertGreater(t.fps(scene), 0)

    def test_a_theme_made_for_upright_only_still_fits(self):
        class Old:
            def draw(self, scene):
                return Image.new("RGB", (320, 480), (200, 10, 10))
        im = themes.picture(Old(), Scene(dict(SETTINGS, turn=90)))
        self.assertEqual((im.size, im.getpixel((0, 0)), im.getpixel((240, 160))), ((480, 320), (200, 10, 10), (200, 10, 10)))

    def test_colours_do_not_flicker(self):
        zone, seen = COOL, []
        for temp in (79, 80, 79, 78, 77, 84, 85, 84, 83, 82, 77):
            zone = heat_zone(temp, 85, zone)
            seen.append(zone)
        self.assertEqual(seen, [COOL, WARM, WARM, WARM, COOL, WARM, HOT, HOT, HOT, WARM, COOL])


class Gifs(unittest.TestCase):
    def test_sample_plays(self):
        path = os.path.join(app.GIFS, "planet.gif")
        sizes = [gifs.open_clip(path, (320, 348), want) for want in (10, 4, 0)]
        self.assertEqual([c.size[0] for c in sizes], [144, 216, 288])
        self.assertTrue(sizes[0].fps > sizes[1].fps > sizes[2].fps)
        self.assertEqual(sizes[0].at(0).shape, sizes[0].at(999.9).shape)

    def test_bad_files_are_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            for data in (b"", b"hello", b"GIF89a" + bytes(40)):
                path = os.path.join(folder, "x.gif")
                with open(path, "wb") as f:
                    f.write(data)
                self.assertIsNone(gifs.check(path))


class TrayIcon(unittest.TestCase):
    def test_menu(self):
        done = []
        names = [(k, t.name) for k, t in themes.load_all().items()]
        t = Tray("", names, lambda: "campfire", lambda: done.append("open"), done.append, lambda: done.append("rotate"), lambda: done.append("restart"), lambda: done.append("close"))
        t.user = tray._calls()[0]
        menu = t.build_menu()
        try:
            self.assertEqual(t.user.GetMenuItemCount(menu), len(names) + 6)
            checked = [k for i, (k, _) in enumerate(names) if t.user.GetMenuState(menu, tray.THEME + i, 0) & 8]
            self.assertEqual(checked, ["campfire"])
        finally:
            t.user.DestroyMenu(menu)
        for what in (tray.OPEN, tray.THEME + 1, tray.ROTATE, tray.RESTART, tray.CLOSE):
            t._do(what)
        self.assertEqual(done, ["open", names[1][0], "rotate", "restart", "close"])


class Settings(unittest.TestCase):
    def test_bad_values_are_ignored(self):
        bad = {"theme": "nope", "gif": "../settings.json", "gif_size": [1], "hot_at": True, "brightness": "9",
               "animations": 1, "turn": 45, "lat": 999, "lon": 1, "city": "x", "other": 1}
        self.assertEqual(app.clean(bad, app.DEFAULTS), app.DEFAULTS)

    def test_turn(self):
        self.assertEqual(app.clean({"turn": 270}, app.DEFAULTS)["turn"], 270)
        self.assertEqual(app.clean({"upside_down": True}, app.DEFAULTS)["turn"], 180)  # saved by the first version
        self.assertEqual(app.clean({"turn": False}, dict(app.DEFAULTS, turn=90))["turn"], 90)

    def test_limits(self):
        s = app.clean({"brightness": 900, "hot_at": 1, "theme": "campfire"}, app.DEFAULTS)
        self.assertEqual((s["brightness"], s["hot_at"], s["theme"]), (100, 60, "campfire"))


if __name__ == "__main__":
    unittest.main()
