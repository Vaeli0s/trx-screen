"""A fish tank. Fish swim faster when the processor works, bubbles rise from the sunken chip, and memory is the water level."""
import numpy as np

from trx.draw import LARGE, enlarge, number, pixel_text, sprite, stamp

WALL, WALL_LINE, INK = (255, 236, 214), (246, 214, 184), (72, 52, 68)
WATER = [(92, 208, 212), (70, 190, 204), (52, 168, 194), (40, 144, 180), (32, 120, 162)]
SURFACE, SAND, SAND_DARK, SAND_LIGHT = (206, 246, 240), (244, 212, 150), (222, 182, 118), (252, 230, 180)
WARM, HOT = (206, 104, 12), (208, 40, 44)
SAND_Y = 98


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


KINDS = [fish((255, 132, 60), (255, 236, 214), (232, 88, 40)), small_fish((255, 214, 72), (60, 60, 88)),
         fish((236, 92, 140), (255, 206, 214), (190, 56, 112)), small_fish((250, 250, 250), (232, 88, 60)), small_fish((130, 96, 210), (214, 196, 255))]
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

    def __init__(self, settings):
        self.r = np.random.default_rng(3)
        self.fish = [[float(self.r.random() * 70), k, 1 if i % 2 else -1, float(self.r.random() * 6), .7 + .5 * float(self.r.random())] for i, k in enumerate((0, 1, 2, 3, 4))]
        self.bubbles = []

    def fps(self, scene):
        return 9

    def draw(self, scene):
        g = np.empty((120, 80, 3), np.uint8)
        g[:] = WALL
        g[:, ::8] = WALL_LINE
        now, w, t = scene.now, scene.weather, scene.t
        pixel_text(g, 40, 5, now.strftime("%H:%M"), INK, LARGE, 2, "centre")
        if w:
            pixel_text(g, 15, 22, now.strftime("%a ").upper() + str(now.day), (150, 112, 112))
            pixel_text(g, 65, 22, "%d°" % round(w["temp"]), (150, 112, 112), align="right")
        else:
            pixel_text(g, 40, 22, now.strftime("%a ").upper() + str(now.day) + now.strftime(" %b").upper(), (150, 112, 112), align="centre")
        # more free memory means more water: the level is what is left
        top = int(round(31 + 22 * scene.soft("ram")))
        depth = SAND_Y - top
        for y in range(top, SAND_Y):
            k = (y - top) / depth * (len(WATER) - 1)
            low, part = int(k), k % 1
            g[y] = WATER[low]
            if part > .75:
                g[y, (y % 2)::2] = WATER[min(low + 1, len(WATER) - 1)]
        x = np.arange(80)
        crest = np.sin(x / 5 + t * 1.6) > .25
        g[top - 1, crest] = SURFACE
        g[top] = SURFACE
        self.weed(g, 5, 19, t, 0), self.weed(g, 10, 12, t, 2), self.weed(g, 73, 22, t, 1), self.weed(g, 68, 11, t, 3)
        g[SAND_Y:] = SAND
        g[SAND_Y, ::3] = SAND_LIGHT
        for i in range(26):
            g[SAND_Y + 1 + (i * 7) % 21, (i * 29) % 80] = SAND_DARK if i % 2 else SAND_LIGHT
        stamp(g, ROCK, 54, SAND_Y - 4), stamp(g, CHIP, 23, SAND_Y - 9)
        self.rise(g, scene, top)
        self.swim(g, scene, top)
        for cx, name, part in ((14, "CPU", "cpu"), (40, "GPU", "gpu")):
            v = getattr(scene, part)
            pixel_text(g, cx, 103, name, (150, 104, 60), align="centre")
            pixel_text(g, cx + 1, 110, number(v) + "°", (INK, WARM, HOT)[getattr(scene, part + "_zone")], LARGE, align="centre")
        pixel_text(g, 66, 103, "RAM", (150, 104, 60), align="centre")
        pixel_text(g, 64, 110, str(round(100 * scene.ram)), INK, LARGE, align="centre")
        pixel_text(g, 71, 112, "%", INK)
        return enlarge(g)

    @staticmethod
    def weed(g, x, tall, t, phase):
        for i in range(tall):
            sway = int(round(1.6 * np.sin(t * .9 + phase + i / 4) * i / tall))
            y = SAND_Y - 1 - i
            for k, c in ((0, (30, 132, 98)), (1, (60, 172, 112))):
                if 0 <= x + sway + k < 80:
                    g[y, x + sway + k] = c
            if i % 4 == 2 and 0 <= x + sway - 1 and x + sway + 2 < 80:
                g[y, x + sway + (2 if i % 8 == 2 else -1)] = (60, 172, 112)

    def rise(self, g, scene, top):
        busy = scene.soft("cpu_use") / 100
        if scene.dt and self.r.random() < scene.dt * (.6 + 6 * busy) and len(self.bubbles) < 12:
            self.bubbles.append([26 + self.r.random() * 9, SAND_Y - 11, self.r.random() * 6, 1 + (self.r.random() < .35)])
        for b in self.bubbles:
            b[1] -= scene.dt * 15
            x, y, n = int(b[0] + 1.4 * np.sin(b[1] / 4 + b[2])), int(b[1]), int(b[3])
            if y > top + 1:
                g[y:y + n, x:x + n] = (200, 244, 240)
        self.bubbles = [b for b in self.bubbles if b[1] > top + 1]

    def swim(self, g, scene, top):
        speed = 3.5 + 17 * scene.soft("cpu_use") / 100
        lanes = np.linspace(top + 5, SAND_Y - 19, len(self.fish))
        for f, lane in zip(self.fish, lanes):
            x, kind, way, phase, own = f
            frames = KINDS[kind]
            f[0] = x = x + way * speed * own * scene.dt
            wide = frames[0][0][1].shape[1]
            if (way > 0 and x > 82) or (way < 0 and x < -wide - 2):
                f[2] = -way
            step = int(scene.t * (2 + speed / 4) + phase) % 2
            stamp(g, frames[step][0 if way > 0 else 1], int(round(x)), int(round(lane + 1.5 * np.sin(scene.t * .7 + phase))))
