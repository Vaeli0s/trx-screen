"""An old car dashboard: green enamel, cream dials, a sweeping orange second hand."""
import math

from PIL import Image, ImageDraw

from trx.draw import H, W, mix, text, weather_icon, width
from trx.scene import fahrenheit, is_wide, wants

CREAM, RIM = (246, 239, 221), (201, 192, 168)
ENAMEL = {"green": (22, 62, 52), "navy": (26, 44, 80), "burgundy": (92, 28, 38), "black": (34, 35, 38), "sky": (58, 104, 124)}
INK, NEEDLE, RED = (30, 32, 30), (232, 92, 36), (206, 48, 38)
S = 3  # dials are drawn 3 times larger, then reduced
LOW, HIGH = 20, 100
A0, A1 = 135, 405  # where the scale starts and ends, in degrees clockwise from the right


def at(c, r, deg):
    a = math.radians(deg)
    return c[0] + r * math.cos(a), c[1] + r * math.sin(a)


def angle(value, low=LOW):
    return A0 + (A1 - A0) * max(0, min(1, (value - low) / (HIGH - low)))


def plan(settings):
    """Where everything goes: the clock (x, y, radius) or None, the middles of the gauges and their radius,
    and the memory scale (left, right, height) or None. Fewer parts make the others larger."""
    clock, ram = wants(settings, "time"), wants(settings, "ram")
    n = sum(wants(settings, p) or wants(settings, p + "_use") for p in ("cpu", "gpu"))
    corners = wants(settings, "date") or wants(settings, "weather")
    if is_wide(settings):
        if clock and n == 2:
            dy = 0 if ram else 12
            return (240, 114 + dy, 100), [(77, 192 + dy), (403, 192 + dy)], 65, (162, 318, 281) if ram else None
        if clock and not n and not ram:
            return (240, 160, 146), [], 0, None
        if clock:  # the clock on the left, the rest on the right
            r = 66 if ram else 72
            return (166, 160, 142), [(396, 70 + r)] * n, r, ((330, 462, 281 if n else 170) if ram else None)
        low = 250 if ram else 312
        r = min(132 if n == 1 else 90 if corners else 100, (low - 36) // 2 - 6)
        return None, [(x, (low - 20) // 2) for x in {2: (130, 350), 1: (240,)}.get(n, ())], r, ((100, 380, 288 if n else 170) if ram else None)
    low = 428 if ram else 474
    memory = (22, 298, 458 if clock or n else 244) if ram else None
    if clock and n == 2:
        return (160, 122 if ram else 130, 106), [(84, 322 if ram else 346), (236, 322 if ram else 346)], 68, memory
    if clock and n:
        r = min(84, (low - 234 - 38) // 2 - 6)
        return (160, 122, 106), [(160, (234 + low - 28) // 2 + 2)], r, memory
    if clock:
        return (160, 230 if ram else 250, 144), [], 0, memory
    top = 60 if corners and n == 1 else 8  # two are small enough to sit between the corners
    each = (low - top) // max(1, n)
    r = min(104 if n == 2 else 136, (each - 28) // 2 - 6)
    return None, [(160, top + each * i + (each - 28) // 2) for i in range(n)], r, memory


class Theme:
    name = "Dashboard"
    parts = ("time", "date", "weather", "cpu_use", "cpu", "gpu_use", "gpu", "ram")
    colours = {k: (k.capitalize(), v) for k, v in ENAMEL.items()}

    def __init__(self, settings):
        self.hot, self.fahrenheit = settings["hot_at"], settings.get("unit") == "f"
        self.enamel = ENAMEL[settings.get("colour") or "green"]
        self.size = (H, W) if is_wide(settings) else (W, H)
        self.at, middles, self.gr, self.memory = plan(settings)
        self.parts_shown = [p for p in ("cpu", "gpu") if wants(settings, p) or wants(settings, p + "_use")]
        self.gauges = dict(zip(self.parts_shown, middles))
        self.heat = {p: wants(settings, p) for p in self.parts_shown}  # a gauge shows the temperature, or the use without it
        self.base = self.make_base()
        self.kept = {}

    def fps(self, scene):
        return 12

    def make_base(self):
        GR, DEEP = self.gr, (14, 44, 37) if self.enamel == ENAMEL["green"] else mix(self.enamel, (0, 0, 0), .3)
        im = Image.new("RGB", (self.size[0] * S, self.size[1] * S), self.enamel)
        d = ImageDraw.Draw(im)

        def ring(c, r, fill):
            d.ellipse([(v + s * r) * S for s in (-1, 1) for v in c], fill=fill)

        def tick(c, r1, r2, deg, wide, fill):
            d.line([v * S for v in (*at(c, r1, deg), *at(c, r2, deg))], fill=fill, width=round(wide * S))

        if self.at:
            CLOCK, R = self.at[:2], self.at[2]
            ring((CLOCK[0], CLOCK[1] + 3), R + 7, DEEP), ring(CLOCK, R + 6, RIM), ring(CLOCK, R + 3, INK), ring(CLOCK, R, CREAM)
            for m in range(60):
                tick(CLOCK, R - (15 if m % 5 == 0 else 9), R - 5, m * 6, 3 if m % 5 == 0 else 1.2, INK)
        for part, c in self.gauges.items():
            low = LOW if self.heat[part] else 0
            ring((c[0], c[1] + 3), GR + 6, DEEP), ring(c, GR + 5, RIM), ring(c, GR + 2.5, INK), ring(c, GR, CREAM)
            if self.heat[part]:
                d.arc([(v + s * (GR - 5)) * S for s in (-1, 1) for v in c], angle(self.hot), A1, fill=RED, width=5 * S)
            for t in range(low, HIGH + 1, 5):
                tick(c, GR - (13 if t % 20 == 0 else 9), GR - 5, angle(t, low), 2.4 if t % 20 == 0 else 1.1, INK)
        im = im.resize(self.size, Image.LANCZOS)
        d = ImageDraw.Draw(im)
        for h in range(1, 13) if self.at else ():
            text(d, at((CLOCK[0], CLOCK[1] + 1), R - 28 * R / 106, h * 30 - 90), str(h), "din-bold", round(23 * R / 106), INK, "mm")
        for part, c in self.gauges.items():
            low, size = LOW if self.heat[part] else 0, max(12, round(12 * GR / 68))
            for t in range(low, HIGH + 1, 20):
                text(d, at(c, GR - 10 - size, angle(t, low)), str(round(fahrenheit(t)) if self.fahrenheit and self.heat[part] else t), "din-bold", size, INK, "mm")
        return im

    @staticmethod
    def hand(im, c, r, shapes):
        """Draw smooth pointers on the square around a dial."""
        x, y = round(c[0] - r), round(c[1] - r)
        n = 2 * r
        for colour, points in shapes:
            m = Image.new("L", (n * S, n * S), 0)
            d = ImageDraw.Draw(m)
            if len(points) == 1:
                (px, py, pr), = points
                d.ellipse([(v + s * pr) * S for s in (-1, 1) for v in (px - x, py - y)], fill=255)
            else:
                d.polygon([((px - x) * S, (py - y) * S) for px, py in points], fill=255)
            im.paste(colour, (x, y, x + n, y + n), m.reduce(S))

    @staticmethod
    def blade(c, deg, tail, length, w1, w2):
        a, b = at(c, tail, deg + 180), at(c, length, deg)
        side = deg + 90
        return [at(a, w1, side), at(b, w2, side), at(b, -w2, side), at(a, -w1, side)]

    def clock(self, scene):
        """Face with the hour and minute hands; it only changes once a minute."""
        now, w, right = scene.now, scene.weather if scene.shows("weather") else None, self.size[0]
        key = (now.hour, now.minute, w and (round(w["temp"]), w["icon"]))
        if self.kept.get("clock key") != key:
            im = self.base.copy()
            d = ImageDraw.Draw(im)
            if scene.shows("date"):
                text(d, (18, 30), now.strftime("%a"), "din", 17, RIM)
                text(d, (18, 53), str(now.day), "din-bold", 25, CREAM)
            if w:
                icon = weather_icon(w["icon"], 26, RIM, (214, 206, 240))
                im.paste(icon, (right - 42, 9), icon)
                text(d, (right - 16, 53), scene.degrees(w["temp"]) + "°", "din-bold", 25, CREAM, "rs")
            if self.at:
                CLOCK, k = self.at[:2], self.at[2] / 106
                minute = now.minute * 6 - 90
                hour = (now.hour % 12 + now.minute / 60) * 30 - 90
                self.hand(im, CLOCK, self.at[2], [(INK, self.blade(CLOCK, hour, 14 * k, 54 * k, 5 * k, 3.4 * k)), (INK, self.blade(CLOCK, minute, 16 * k, 82 * k, 3.8 * k, 2.2 * k))])
            self.kept["clock key"], self.kept["clock"] = key, im
        return self.kept["clock"].copy()

    def draw(self, scene):
        im = self.clock(scene)
        d = ImageDraw.Draw(im)
        now = scene.now
        if self.at:
            CLOCK, k = self.at[:2], self.at[2] / 106
            second = (now.second + (now.microsecond / 1e6 if scene.animate else 0)) * 6 - 90
            self.hand(im, CLOCK, self.at[2], [(NEEDLE, self.blade(CLOCK, second, 24 * k, 90 * k, 1.5, .8)), (NEEDLE, [(*CLOCK, 6 * k)]), (CREAM, [(*CLOCK, 2 * k)])])
        for part, c in self.gauges.items():
            heat, k = self.heat[part], self.gr / 68
            use, name = scene.percent(getattr(scene, part + "_use")), {"cpu": "Processor", "gpu": "Graphics"}[part]
            num = scene.degrees(getattr(scene, part)) if heat else use
            text(d, (c[0], c[1] + round(48 * k)), num + ("°" if heat and num != "--" else ""), "din-bold", round((30 if len(num) < 3 else 24) * k), RED if heat and getattr(scene, part + "_zone") == 2 else INK, "ms")
            y, use = c[1] + self.gr + 26, use if heat and scene.shows(part + "_use") else ""
            left = c[0] - (width(name, "din", 17) + (7 + width(use, "din-bold", 23) if use else 0)) / 2
            text(d, (left, y), name, "din", 17, CREAM)
            text(d, (left + width(name, "din", 17) + 7, y), use, "din-bold", 23, CREAM)
            deg = angle(scene.soft(part, LOW)) if heat else angle(scene.soft(part + "_use"), 0)
            self.hand(im, c, self.gr, [(NEEDLE, self.blade(c, deg, 13 * k, 49 * k, 2.8 * k, k)), (INK, [(*c, 8 * k)]), (RIM, [(*c, 3 * k)])])
        if self.memory:  # like a fuel gauge
            x0, x1, y = self.memory
            text(d, (x0, y - 14), "Memory", "din", 15, CREAM)
            text(d, (x1, y - 14), "%d of %d GB" % (round(scene.ram_used), round(scene.ram_total)) if x1 - x0 > 150 else scene.percent(100 * scene.ram), "din", 15, CREAM, "rs")
            for i in range(21):
                x = x0 + (x1 - x0) * i / 20
                d.line((x, y, x, y + (12 if i % 5 == 0 else 7)), fill=CREAM if i < 19 else (240, 110, 90), width=2)
            x = round(x0 + (x1 - x0) * scene.soft("ram"))
            d.polygon(((x - 6, y - 7), (x + 6, y - 7), (x + 1, y + 13), (x - 1, y + 13)), fill=NEEDLE)
        return im

    draw_wide = draw  # the same drawing; __init__ chose where everything goes
