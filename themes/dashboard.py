"""An old car dashboard: green enamel, cream dials, a sweeping orange second hand."""
import math

from PIL import Image, ImageDraw

from trx.draw import H, W, number, text, weather_icon

GREEN, DEEP, CREAM, RIM = (22, 62, 52), (14, 44, 37), (246, 239, 221), (201, 192, 168)
INK, NEEDLE, RED = (30, 32, 30), (232, 92, 36), (206, 48, 38)
S = 3  # dials are drawn 3 times larger, then reduced
CLOCK, R = (160, 122), 106
GAUGES = {"cpu": (84, 322), "gpu": (236, 322)}
GR = 68
LOW, HIGH = 20, 100
A0, A1 = 135, 405  # where the scale starts and ends, in degrees clockwise from the right


def at(c, r, deg):
    a = math.radians(deg)
    return c[0] + r * math.cos(a), c[1] + r * math.sin(a)


def angle(temp):
    return A0 + (A1 - A0) * max(0, min(1, (temp - LOW) / (HIGH - LOW)))


class Theme:
    name = "Dashboard"

    def __init__(self, settings):
        self.hot = settings["hot_at"]
        self.base = self.make_base()
        self.kept = {}

    def fps(self, scene):
        return 12

    def make_base(self):
        im = Image.new("RGB", (W * S, H * S), GREEN)
        d = ImageDraw.Draw(im)

        def ring(c, r, fill):
            d.ellipse([(v + s * r) * S for s in (-1, 1) for v in c], fill=fill)

        def tick(c, r1, r2, deg, wide, fill):
            d.line([v * S for v in (*at(c, r1, deg), *at(c, r2, deg))], fill=fill, width=round(wide * S))

        ring((CLOCK[0], CLOCK[1] + 3), R + 7, DEEP), ring(CLOCK, R + 6, RIM), ring(CLOCK, R + 3, INK), ring(CLOCK, R, CREAM)
        for m in range(60):
            tick(CLOCK, R - (15 if m % 5 == 0 else 9), R - 5, m * 6, 3 if m % 5 == 0 else 1.2, INK)
        for c in GAUGES.values():
            ring((c[0], c[1] + 3), GR + 6, DEEP), ring(c, GR + 5, RIM), ring(c, GR + 2.5, INK), ring(c, GR, CREAM)
            d.arc([(v + s * (GR - 5)) * S for s in (-1, 1) for v in c], angle(self.hot), A1, fill=RED, width=5 * S)
            for t in range(LOW, HIGH + 1, 5):
                tick(c, GR - (13 if t % 20 == 0 else 9), GR - 5, angle(t), 2.4 if t % 20 == 0 else 1.1, INK)
        im = im.resize((W, H), Image.LANCZOS)
        d = ImageDraw.Draw(im)
        for h in range(1, 13):
            text(d, at((CLOCK[0], CLOCK[1] + 1), R - 28, h * 30 - 90), str(h), "din-bold", 23, INK, "mm")
        for c in GAUGES.values():
            for t in range(LOW, HIGH + 1, 20):
                text(d, at(c, GR - 22, angle(t)), str(t), "din-bold", 12, INK, "mm")
        text(d, (GAUGES["cpu"][0], 416), "Processor", "din", 17, CREAM, "ms")
        text(d, (GAUGES["gpu"][0], 416), "Graphics", "din", 17, CREAM, "ms")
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
        now, w = scene.now, scene.weather
        key = (now.hour, now.minute, w and (round(w["temp"]), w["icon"]))
        if self.kept.get("clock key") != key:
            im = self.base.copy()
            d = ImageDraw.Draw(im)
            text(d, (18, 30), now.strftime("%a"), "din", 17, RIM)
            text(d, (18, 53), str(now.day), "din-bold", 25, CREAM)
            if w:
                icon = weather_icon(w["icon"], 26, RIM, (214, 206, 240))
                im.paste(icon, (278, 9), icon)
                text(d, (304, 53), "%d°" % round(w["temp"]), "din-bold", 25, CREAM, "rs")
            minute = now.minute * 6 - 90
            hour = (now.hour % 12 + now.minute / 60) * 30 - 90
            self.hand(im, CLOCK, R, [(INK, self.blade(CLOCK, hour, 14, 54, 5, 3.4)), (INK, self.blade(CLOCK, minute, 16, 82, 3.8, 2.2))])
            self.kept["clock key"], self.kept["clock"] = key, im
        return self.kept["clock"].copy()

    def draw(self, scene):
        im = self.clock(scene)
        d = ImageDraw.Draw(im)
        now = scene.now
        second = (now.second + (now.microsecond / 1e6 if scene.animate else 0)) * 6 - 90
        self.hand(im, CLOCK, R, [(NEEDLE, self.blade(CLOCK, second, 24, 90, 1.5, .8)), (NEEDLE, [(*CLOCK, 6)]), (CREAM, [(*CLOCK, 2)])])
        for part, c in GAUGES.items():
            temp, zone = getattr(scene, part), getattr(scene, part + "_zone")
            text(d, (c[0], c[1] + 48), number(temp) + ("" if temp is None else "°"), "din-bold", 30, RED if zone == 2 else INK, "ms")
            deg = angle(scene.soft(part, LOW))
            self.hand(im, c, GR, [(NEEDLE, self.blade(c, deg, 13, 49, 2.8, 1)), (INK, [(*c, 8)]), (RIM, [(*c, 3)])])
        # memory as a fuel gauge
        x0, x1, y = 22, 298, 458
        text(d, (x0, y - 14), "Memory", "din", 15, CREAM)
        text(d, (x1, y - 14), "%d of %d GB" % (round(scene.ram_used), round(scene.ram_total)), "din", 15, CREAM, "rs")
        for i in range(21):
            x = x0 + (x1 - x0) * i / 20
            d.line((x, y, x, y + (12 if i % 5 == 0 else 7)), fill=CREAM if i < 19 else (240, 110, 90), width=2)
        x = round(x0 + (x1 - x0) * scene.soft("ram"))
        d.polygon(((x - 6, y - 7), (x + 6, y - 7), (x + 1, y + 13), (x - 1, y + 13)), fill=NEEDLE)
        return im
