"""A fish tank. Fish swim faster when the processor works, bubbles rise from the sunken chip, and memory is the water level."""
import numpy as np

from trx.draw import LARGE, enlarge, pixel_room, pixel_stats, pixel_text, sprite, stamp
from trx.scene import is_wide, wants

INK = (72, 52, 68)
# wall and its stripes, the clock and the date on it, and the water from top to bottom
ROOMS = {
    "peach": ((255, 235, 214), (246, 214, 184), INK, (150, 112, 112), [(92, 208, 212), (74, 190, 206), (52, 168, 194), (40, 144, 180), (32, 120, 162)]),
    "mint": ((220, 242, 228), (190, 224, 206), (38, 72, 66), (84, 124, 114), [(120, 214, 206), (92, 194, 196), (74, 170, 181), (48, 140, 168), (38, 114, 150)]),
    "lilac": ((236, 228, 250), (214, 202, 236), (66, 52, 98), (120, 106, 150), [(132, 190, 236), (115, 166, 222), (82, 138, 214), (68, 118, 192), (56, 96, 168)]),
    "night": ((33, 40, 66), (49, 52, 82), (240, 232, 214), (156, 158, 196), [(48, 118, 160), (38, 98, 146), (30, 80, 130), (24, 64, 112), (20, 50, 94)])}
SURFACE, SAND, SAND_DARK, SAND_LIGHT = (206, 246, 240), (244, 212, 150), (222, 182, 118), (252, 230, 180)
WARM, HOT = (206, 104, 12), (206, 40, 49)
SAND_INK = (150, 104, 60)
# where everything goes: grid size, how far the water can drop when memory fills up,
# weeds (left, height, phase), rock, chip, and where the bubbles start
UPRIGHT = dict(w=80, h=120, drop=22, weeds=((5, 19, 0), (10, 12, 2), (73, 22, 1), (68, 11, 3)), rock=54, chip=23)
WIDE = dict(w=120, h=80, drop=13, weeds=((5, 19, 0), (10, 12, 2), (112, 23, 1), (107, 11, 3), (70, 9, 4)), rock=88, chip=36)


def fish(body, belly, fin, eye=(34, 30, 48)):
    c = {"b": body, "l": belly, "f": fin, "e": eye}
    frames = []
    for tail in (("f", "."), (".", "f")):
        a, b = tail
        right = sprite(["...fff.....", a + "..bbbbb...", "f" + a + "bbbbbbeb.", ".fbbbbbbbbb", "f" + a + "lbbbbbbb.", a + "..lllll...", "....ff....."], c)
        frames.append((right, (right[0][:, ::-1], right[1][:, ::-1])))
    return frames


def small_fish(body, stripe):
    c = {"b": body, "s": stripe, "e": (34, 30, 48)}
    frames = []
    for rows in (["b..bbb..", "bbbbsbe.", ".bbbsbbb", "b..bbb.."], [".b.bbb..", ".bbbsbe.", "bbbbsbbb", ".b.bbb.."]):
        right = sprite(rows, c)
        frames.append((right, (right[0][:, ::-1], right[1][:, ::-1])))
    return frames


KINDS = [fish((255, 132, 60), (255, 235, 214), (231, 85, 41)), small_fish((255, 214, 72), (60, 60, 88)),
         fish((236, 92, 140), (255, 203, 214), (190, 56, 112)), small_fish((250, 250, 250), (232, 88, 60)), small_fish((130, 96, 210), (214, 196, 255))]
CHIP = sprite([
    ".p.p.p.p.p.p.p.",
    "ggggggggggggggg",
    "gGGGGGGGGGGGGGg",
    "gGGwwGwwGGwGwGg",
    "gGwGGGwGwGwGwGg",
    "gGwGGGwwGGwGwGg",
    "gGwGGGwGGGwGwGg",
    "gGGwwGwGGGwwwGg",
    "gGGGGGGGGGGGGGg",
    "ggggggggggggggg"], {"p": (226, 196, 110), "g": (34, 74, 78), "G": (48, 100, 100), "w": (206, 238, 226)})
ROCK = sprite(["...rrr....", "..rRRRrr..", ".rRRRRRRr.", "rRRRRrRRRr", "rRRRRRRRRr"], {"r": (92, 98, 132), "R": (122, 130, 164)})


class Theme:
    name = "Aquarium"
    parts = ("time", "date", "weather", "cpu_use", "cpu", "gpu_use", "gpu", "ram")
    colours = {k: (k.capitalize(), v[0]) for k, v in ROOMS.items()}

    def __init__(self, settings):
        self.r = np.random.default_rng(3)
        self.room = ROOMS[settings.get("colour") or "peach"]
        self.at = WIDE if is_wide(settings) else UPRIGHT
        rows = pixel_room(settings)
        time, small = wants(settings, "time"), wants(settings, "date") + wants(settings, "weather")
        if is_wide(settings):  # nothing written on the wall, so the water can come higher
            self.full = 22 if time or small == 2 else 14 if small else 6
        else:
            self.full = 31 if time else 18 if small else 8
        self.w, self.sand = self.at["w"], self.at["h"] - (rows + 4 if rows else 6)  # less to write, more water
        self.fish = [[float(self.r.random() * (self.w - 10)), k, 1 if i % 2 else -1, float(self.r.random() * 6), .7 + .5 * float(self.r.random())] for i, k in enumerate((0, 1, 2, 3, 4))]
        self.bubbles = []

    def fps(self, scene):
        return 9

    def draw(self, scene):
        at, SAND_Y = self.at, self.sand
        WALL, WALL_LINE, CLOCK_INK, PALE_INK, WATER = self.room
        g = np.empty((at["h"], self.w, 3), np.uint8)
        g[:] = WALL
        g[:, ::8] = WALL_LINE
        now, w, t = scene.now, scene.weather, scene.t
        date, month = now.strftime("%a ").upper() + str(now.day), now.strftime(" %b").upper()
        w, dated = w if scene.shows("weather") else None, scene.shows("date")
        if scene.shows("time"):
            pixel_text(g, 6 if scene.wide else 40, 4 if scene.wide else 5, scene.clock(), CLOCK_INK, LARGE, 2, "left" if scene.wide else "centre")
        if scene.wide:
            if dated:
                pixel_text(g, 114, 5, date + month, PALE_INK, align="right")
            if w:
                pixel_text(g, 114, 13 if dated else 5, scene.degrees(w["temp"]) + "°", PALE_INK, align="right")
        else:
            y = 22 if scene.shows("time") else 8
            if w and dated:
                pixel_text(g, 15, y, date, PALE_INK)
                pixel_text(g, 65, y, scene.degrees(w["temp"]) + "°", PALE_INK, align="right")
            elif w or dated:
                pixel_text(g, 40, y, date + month if dated else scene.degrees(w["temp"]) + "°", PALE_INK, align="centre")
        # more free memory means more water: the level is what is left
        top = int(round(self.full + at["drop"] * scene.soft("ram")))
        depth = SAND_Y - top
        for y in range(top, SAND_Y):
            k = (y - top) / depth * (len(WATER) - 1)
            low, part = int(k), k % 1
            g[y] = WATER[low]
            if part > .75:
                g[y, (y % 2)::2] = WATER[min(low + 1, len(WATER) - 1)]
        x = np.arange(self.w)
        crest = np.sin(x / 5 + t * 1.6) > .25
        g[top - 1, crest] = SURFACE
        g[top] = SURFACE
        for left, tall, phase in at["weeds"]:
            self.weed(g, left, tall, t, phase)
        g[SAND_Y:] = SAND
        g[SAND_Y, ::3] = SAND_LIGHT
        for i in range(26):
            g[SAND_Y + 1 + (i * (5 if scene.wide else 7)) % (at["h"] - SAND_Y - 1), (i * 29) % self.w] = SAND_DARK if i % 2 else SAND_LIGHT
        stamp(g, ROCK, at["rock"], SAND_Y - 4), stamp(g, CHIP, at["chip"], SAND_Y - 9)
        self.rise(g, scene, top)
        self.swim(g, scene, top)
        pixel_stats(g, self.sand + 2, scene, SAND_INK, (INK, WARM, HOT))
        return enlarge(g)

    draw_wide = draw

    def weed(self, g, x, tall, t, phase):
        for i in range(tall):
            sway = int(round(1.6 * np.sin(t * .9 + phase + i / 4) * i / tall))
            y = self.sand - 1 - i
            for k, c in ((0, (30, 132, 98)), (1, (57, 170, 115))):
                if 0 <= x + sway + k < self.w:
                    g[y, x + sway + k] = c
            if i % 4 == 2 and 0 <= x + sway - 1 and x + sway + 2 < self.w:
                g[y, x + sway + (2 if i % 8 == 2 else -1)] = (57, 170, 115)

    def rise(self, g, scene, top):
        busy = scene.soft("cpu_use") / 100
        if scene.dt and self.r.random() < scene.dt * (.6 + 6 * busy) and len(self.bubbles) < 12:
            self.bubbles.append([self.at["chip"] + 3 + self.r.random() * 9, self.sand - 11, self.r.random() * 6, 1 + (self.r.random() < .35)])
        for b in self.bubbles:
            b[1] -= scene.dt * 15
            x, y, n = int(b[0] + 1.4 * np.sin(b[1] / 4 + b[2])), int(b[1]), int(b[3])
            if y > top + 1:
                g[y:y + n, x:x + n] = (200, 244, 240)
        self.bubbles = [b for b in self.bubbles if b[1] > top + 1]

    def swim(self, g, scene, top):
        speed = 3.5 + 17 * scene.soft("cpu_use") / 100
        lanes = np.linspace(top + 5, self.sand - 19, len(self.fish))
        for f, lane in zip(self.fish, lanes):
            x, kind, way, phase, own = f
            frames = KINDS[kind]
            f[0] = x = x + way * speed * own * scene.dt
            wide = frames[0][0][1].shape[1]
            if (way > 0 and x > self.w + 2) or (way < 0 and x < -wide - 2):
                f[2] = -way
            step = int(scene.t * (2 + speed / 4) + phase) % 2
            stamp(g, frames[step][0 if way > 0 else 1], int(round(x)), int(round(lane + 1.5 * np.sin(scene.t * .7 + phase))))
