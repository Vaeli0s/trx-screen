"""Run with: python -m unittest discover tests      (no screen needed)"""
import datetime as dt
import io
import os
import sys
import tempfile
import time
import unittest

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app  # noqa: E402
import themes  # noqa: E402
from trx import gifs, lcd, pages, screens, sensors, tray  # noqa: E402
from trx.tray import Tray  # noqa: E402
from trx.scene import COOL, HOT, PARTS, WARM, Scene, heat_zone  # noqa: E402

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
            self.assertTrue((page == screen.pixels(im)).all())


class DroppingOut(unittest.TestCase):
    def test_a_failing_screen_is_not_restarted_over_and_over(self):
        opened, a = [], app.App()
        a.change = None  # nothing in this test may touch the saved settings
        a.settings = dict(SETTINGS, theme="terminal")

        class Failing:
            is_open, tries, speed, name = False, 0, 1e9, "pretend"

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

        clock, real = [1000.0], (app.time.monotonic, screens.make, app.time.sleep, screens.plugged_in)
        pretend = Failing()

        class Wake:
            def wait(self, seconds):
                clock[0] += max(seconds, .05)
                if clock[0] > 2000:
                    a.stop.set()

            def clear(self):
                pass
        a.wake = Wake()
        app.time.monotonic, screens.make, app.time.sleep, screens.plugged_in = (lambda: clock[0]), (lambda choice: pretend), (lambda s: None), (lambda choice: True)
        app.logging.disable()
        try:
            a.screen_loop()
        finally:
            app.time.monotonic, screens.make, app.time.sleep, screens.plugged_in = real
            app.logging.disable(app.logging.NOTSET)
        self.assertTrue(a.calm)
        self.assertLessEqual(len(opened), 8)  # in more than 16 minutes


class Drawing(unittest.TestCase):
    def test_every_theme_in_every_state(self):
        found = themes.load_all()
        self.assertGreaterEqual(len(found), 9)
        more = dict(cores=[100.0, 0.0] * 64, cpu_ghz=5.7, cpu_power=253.0, gpu_ghz=2.9, gpu_power=600.0, gpu_fan=100.0, gpu_mem_used=23.9, gpu_mem_total=24.0)
        full = dict(more, cpu=71.4, gpu=100.0, cpu_use=100.0, gpu_use=0.0, ram_used=63.9, ram_total=64.0, weather={"temp": -12.4, "icon": "snow"})
        nothing = dict({k: None for k in more}, cores=[], cpu=None, gpu=None, cpu_use=None, gpu_use=None, ram_used=0.0, ram_total=0.0, weather=None)
        for name, theme in found.items():
            for state in (full, nothing):
                for moving, turn, unit, clock in ((True, 0, "c", "24"), (False, 0, "f", "12"), (True, 90, "f", "12"), (False, 270, "c", "24")):
                    with self.subTest(theme=name, moving=moving, turn=turn, empty=state is nothing):
                        settings = dict(SETTINGS, turn=turn, unit=unit, clock=clock)
                        t, scene = theme(settings), Scene(settings)
                        for i in range(12):
                            for key, value in state.items():
                                setattr(scene, key, value)
                            scene.step(dt.datetime(2026, 12, 31, 23, 59, 55) + dt.timedelta(seconds=i), 0.1, moving)
                            im = themes.picture(t, scene)
                            self.assertEqual((im.size, im.mode), ((480, 320) if turn else (320, 480), "RGB"))
                            self.assertGreater(t.fps(scene), 0)

    def test_every_theme_shows_use(self):
        for name, theme in themes.load_all().items():
            for turn in (0, 90):
                seen = []
                for use in (3, 58):
                    s = dict(SETTINGS, turn=turn, animations=False)
                    t, scene = theme(s), Scene(s)
                    scene.cpu, scene.gpu, scene.cpu_use, scene.gpu_use, scene.ram_used, scene.ram_total = 50, 50, use, 3, 8, 16
                    scene.cores = [30] * 8
                    if hasattr(t, "loader"):
                        t.loader.join(30)
                    scene.step(dt.datetime(2026, 12, 31, 9, 5), 0.1, False)
                    seen.append(themes.picture(t, scene).tobytes())
                self.assertNotEqual(*seen, (name, turn))

    def test_every_choice_of_what_to_show(self):
        choices(self, [n for n in themes.load_all() if n not in ("gif", "stats")])

    def test_every_colour(self):
        scene = Scene(SETTINGS)
        scene.step(dt.datetime(2026, 12, 31, 9, 5), 0.1, False)
        for name, theme in themes.load_all().items():
            looks = set()
            for colour in getattr(theme, "colours", {}):
                looks.add(themes.make(name, theme, dict(SETTINGS, colours={name: colour})).draw(scene).tobytes())
            self.assertEqual(len(looks), len(getattr(theme, "colours", {})), name)

    def test_your_page_with_every_piece(self):
        every = [pages.piece(k, 160, 240, 60, "#ffffff", look) for k in pages.KINDS for look in (pages.LOOKS if k in pages.READINGS else ("number",))]
        half = len(every) // 2
        self.assertLessEqual(len(every) - half, pages.MOST)
        for turn, way in ((0, "upright"), (90, "wide")):
            for corner, pieces in (((0, 0), every[:half]), ((999, 999), every[:half]), ((0, 0), every[half:]), ((999, 999), every[half:])):
                old = pages.start()
                mine = pages.clean({way: {"pieces": [dict(p, x=corner[0], y=corner[1]) for p in pieces]}}, old, [])
                s = dict(SETTINGS, turn=turn, pages=mine)
                scene, theme = Scene(s), themes.load_all()["mine"](s)
                scene.step(dt.datetime(2026, 12, 31, 9, 5), 0.1, True)
                self.assertEqual(themes.picture(theme, scene).size, (480, 320) if turn else (320, 480))
                self.assertEqual(len(theme.boxes), len(pieces))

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


def choices(test, names):
    """Everything on, one part off, only one part on, and nothing at all: each choice fits the page and each switch does something."""
    for name in names:
        theme = themes.load_all()[name]
        parts = getattr(theme, "parts", ())
        for part in parts:
            test.assertIn(part, PARTS)
        sets = [frozenset(parts), frozenset()] + [frozenset(parts) - {p} for p in parts] + [frozenset({p}) for p in parts]
        for turn, empty in ((0, False), (90, False), (0, True), (90, True)) if parts else ():
            seen = {}
            for on in sets:
                s = dict(SETTINGS, turn=turn, animations=False, show={name: {p: p in on for p in parts}})
                t, scene = themes.make(name, theme, s), Scene(s)
                if hasattr(t, "loader"):
                    t.loader.join(30)
                if not empty:
                    scene.example(3)
                    scene.weather = {"temp": 18, "icon": "partly"}
                scene.step(dt.datetime(2026, 12, 31, 9, 5), 0.1, False)
                im = themes.picture(t, scene)
                test.assertEqual(im.size, (480, 320) if turn else (320, 480), (name, turn, on))
                seen[on] = im.tobytes()
            if not empty:
                for p in parts:
                    test.assertNotEqual(seen[frozenset(parts)], seen[frozenset(parts) - {p}], (name, turn, p, "off"))
                    test.assertNotEqual(seen[frozenset()], seen[frozenset({p})], (name, turn, p, "alone"))


class Choices(unittest.TestCase):
    def test_gif(self):
        choices(self, ["gif"])

    def test_stats(self):
        choices(self, ["stats"])

    def test_a_switch_does_not_stop_the_gif(self):
        s = dict(SETTINGS, animations=True)
        first, scene, begin = themes.make("gif", app.THEMES["gif"], s), Scene(s), dt.datetime(2026, 12, 31, 9, 5)
        first.loader.join(30)
        scene.step(begin, 0.1, True)
        before = themes.picture(first, scene)
        real, gifs.open_clip = gifs.open_clip, lambda *a: time.sleep(.5) or real(*a)
        try:
            for turn in (0, 90):
                off = dict(s, turn=turn, show={"gif": dict.fromkeys(first.parts, False)})
                after, scene = themes.make("gif", app.THEMES["gif"], off), Scene(off)
                scene.step(begin, 0.1, True)
                im = themes.picture(after, scene)
                self.assertIsNone(after.clip)  # the new size is not ready yet
                self.assertGreater(len(im.getcolors(1 << 18)), 8)  # and the planet is still there
                after.loader.join(30)
                scene.step(begin, 0.1, True)
                self.assertNotEqual(themes.picture(after, scene).tobytes(), before.tobytes())
        finally:
            gifs.open_clip = real

    def test_settings(self):
        gif, old = app.THEMES["gif"], app.DEFAULTS
        self.assertEqual(themes.shown("gif", gif, old), frozenset(gif.parts) - {"ram", "gpu_mem"})
        self.assertIsNone(themes.shown("mine", app.THEMES["mine"], old))
        s = app.clean({"show": {"gif": {"ram": True, "date": False, "speed": True, "time": 0}, "mine": {"time": False}, "nope": {"time": False}, "tubes": 5}}, old)
        self.assertEqual((s["show"], old["show"]), ({"gif": {"ram": True, "date": False}, "mine": {}}, {}))
        s = app.clean({"show": {"gif": {"date": True}, "stats": {"cores": False}}}, s)
        self.assertEqual(s["show"], {"gif": {"ram": True, "date": True}, "mine": {}, "stats": {"cores": False}})
        self.assertNotIn("cores", themes.shown("stats", app.THEMES["stats"], s))
        self.assertIn("cpu", themes.shown("tubes", app.THEMES["tubes"], s))

    def test_the_one_switch_of_older_versions(self):
        self.assertEqual(app.clean({"gif_stats": True}, app.DEFAULTS), app.DEFAULTS)
        self.assertEqual(themes.shown("gif", app.THEMES["gif"], app.clean({"gif_stats": False}, app.DEFAULTS)), frozenset())

    def test_a_switch_starts_the_theme_again(self):
        off = app.clean({"show": {"tubes": {"ram": False}}}, app.DEFAULTS)
        self.assertNotEqual(app.look("tubes", app.DEFAULTS), app.look("tubes", off))
        self.assertEqual(app.look("flip", app.DEFAULTS), app.look("flip", off))
        self.assertEqual(len({app.look("tubes", app.DEFAULTS), app.look("tubes", off)}), 2)  # also used as the name of a small picture


class Readings(unittest.TestCase):
    def test_this_pc(self):
        s = sensors.Sensors()
        app.time.sleep(.3)
        r = s.read()
        self.assertEqual(len(r["cores"]), os.cpu_count())
        self.assertTrue(all(0 <= v <= 100 for v in r["cores"] + [r["cpu_use"]]))
        self.assertLess(abs(sum(r["cores"]) / len(r["cores"]) - r["cpu_use"]), 12)  # two ways to ask, one answer
        self.assertTrue(0 < r["ram_used"] < r["ram_total"])

    def test_other_graphics_cards(self):
        s, real = sensors.Sensors(), sensors.read_afterburner
        s.gpu.dev = None  # no NVIDIA card
        try:
            sensors.read_afterburner = lambda: {"GPU temperature": 61.0, "GPU usage": 40.0, "Core clock": 2400.0, "Memory usage": 2048.0, "CPU power": 65.0, "CPU1 clock": 4200.0}
            r = s.read()
            self.assertEqual([r[k] for k in ("gpu_temp", "gpu_use", "gpu_ghz", "gpu_mem_used", "gpu_mem_total", "gpu_power", "cpu_power", "cpu_ghz")], [61, 40, 2.4, 2, None, None, 65, 4.2])
            sensors.read_afterburner = dict
            r = s.read()
            self.assertEqual([r[k] for k in ("cpu_temp", "gpu_temp", "gpu_use", "cpu_ghz", "gpu_power")], [None] * 5)
        finally:
            sensors.read_afterburner = real


class Gifs(unittest.TestCase):
    def test_sample_plays(self):
        path = os.path.join(app.GIFS, "planet.gif")
        clip = gifs.open_clip(path, (320, 348), 7)
        self.assertEqual((clip.size, len(clip.frames)), ((320, 320), 144))  # large, and not one picture left out
        self.assertGreater(clip.fps, 8)

    def test_a_heavy_gif_keeps_an_even_step(self):
        r = np.random.default_rng(5)
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "noise.gif")
            noise = [Image.fromarray(r.integers(0, 255, (200, 200, 3), dtype=np.uint8)) for _ in range(14)]
            noise[0].save(path, save_all=True, append_images=noise[1:], duration=50, loop=0)
            small, large = gifs.open_clip(path, (320, 348), 12), gifs.open_clip(path, (320, 348), 3)
        self.assertLess(small.size[0], large.size[0])
        self.assertGreater(small.fps, large.fps)
        for clip in (small, large):
            self.assertLess(max(clip.waits[:-1]) - min(clip.waits[:-1]), .002)
            self.assertLess(gifs._bytes(clip.frames, 1) * clip.fps, gifs.SPEED * 1.25)

    def test_no_picture_is_skipped(self):
        s = dict(SETTINGS, theme="gif")
        theme, scene = themes.load_all()["gif"](s), Scene(s)
        theme.loader.join(30)
        seen = []
        for wait in [.12] * 20 + [.4] * 10 + [.05] * 20:  # also when the screen is late
            scene.step(dt.datetime(2026, 1, 1), wait, True)
            theme.draw(scene)
            seen.append(theme.at)
        self.assertTrue(all((b - a) % 144 <= 1 for a, b in zip(seen, seen[1:])))
        self.assertGreater(seen[-1], 30)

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
    def test_the_first_colour_setting_is_kept(self):
        self.assertEqual(app.clean({"cool_colour": "mint"}, app.DEFAULTS)["colours"], {"tubes": "mint"})
        self.assertEqual(app.clean({"colours": {"flip": "mint", "tubes": "no", "x": "y", "gif": []}}, app.DEFAULTS)["colours"], {"flip": "mint"})

    def test_dim_at_night(self):
        s = dict(app.DEFAULTS, night=True, brightness=80, night_brightness=20)
        self.assertEqual([app.brightness_now(s, h) for h in (21, 22, 0, 6, 7, 12)], [80, 20, 20, 20, 80, 80])
        day = dict(s, night_from=9, night_to=17)
        self.assertEqual([app.brightness_now(day, h) for h in (8, 9, 16, 17)], [80, 20, 20, 80])
        self.assertEqual(app.brightness_now(dict(s, night_to=22), 22), 80)
        self.assertEqual(app.brightness_now(dict(s, night=False), 23), 80)

    def test_a_strange_page_is_made_safe(self):
        bad = {"upright": {"back": "red", "picture": "../../secret.jpg", "font": 5, "pieces": [
            None, {"kind": "virus", "x": 1, "y": 1, "size": 9}, {"kind": "time", "x": "1", "y": 1, "size": 9}, {"kind": "time", "x": float("nan"), "y": 1, "size": 9},
            {"kind": "text", "x": -50, "y": 1e5, "size": 9e4, "colour": "#zzz", "look": "ring", "text": "a\n" * 99}]}, "wide": 7}
        page = app.clean({"pages": bad}, app.DEFAULTS)["pages"]
        self.assertEqual({k: page["upright"][k] for k in ("back", "picture", "font")}, {k: pages.START["upright"][k] for k in ("back", "picture", "font")})
        self.assertEqual(page["upright"]["pieces"], [pages.piece("text", 0, 480, 170, pages.CREAM, "number", "a" * 40)])
        self.assertEqual(page["wide"], pages.START["wide"])
        many = {"upright": {"pieces": [pages.piece("time", 1, 1, 20, "#FFFFFF")] * 500}}
        self.assertEqual(len(app.clean({"pages": many}, app.DEFAULTS)["pages"]["upright"]["pieces"]), pages.MOST)

    def test_pictures(self):
        with tempfile.TemporaryDirectory() as folder:
            real, pages.PICTURES = pages.PICTURES, os.path.join(folder, "pictures")
            try:
                self.assertIsNone(pages.add_picture(b"<html>"))
                self.assertEqual(pages.listing(), [])
                good = io.BytesIO()
                Image.new("RGBA", (3000, 1000), (9, 9, 9, 100)).save(good, "PNG")
                name = pages.add_picture(good.getvalue())
                self.assertEqual(pages.listing(), [name])
                with Image.open(os.path.join(pages.PICTURES, name)) as im:
                    self.assertEqual(im.size, (960, 320))
            finally:
                pages.PICTURES = real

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
