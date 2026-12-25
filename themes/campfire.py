"""A night camp. The hotter the processor, the taller the fire. Real rain and snow fall when it rains or snows outside."""
import numpy as np
from PIL import Image

from trx.draw import LARGE, enlarge, number, pixel_text, sprite, stamp

SKY = [(17, 19, 46), (22, 24, 56), (30, 30, 68), (42, 38, 80), (58, 46, 90), (80, 56, 96)]
FAR, NEAR, TREE, TREE_LIT = (38, 36, 74), (26, 28, 58), (15, 24, 40), (24, 40, 48)
GROUND, GROUND_LIT, GROUND_HOT, SOIL = (30, 34, 40), (66, 52, 42), (104, 72, 44), (15, 17, 28)
CREAM, MUTED, WARM, HOT = (250, 238, 214), (148, 146, 184), (255, 190, 84), (255, 112, 84)
FLAME = np.array([(0, 0, 0), (92, 26, 24), (150, 40, 22), (206, 64, 22), (240, 104, 28), (252, 156, 44), (255, 208, 92), (255, 244, 196)], np.uint8)
FX, FW, FH, BASE = 28, 24, 36, 94  # fire: left, width, height, bottom row

TENT = sprite([
    ".........oo.........",
    "........oOOo........",
    ".......oOOOOd.......",
    "......oOOLLOdd......",
    ".....oOOOLLOddd.....",
    "....oOOOLLLLOddd....",
    "...oOOOOLYYLOdddd...",
    "..oOOOOLLYYLLOdddd..",
    ".oOOOOOLYYYYLOddddd.",
    "oOOOOOLLYYYYLLOddddd",
    "OOOOOOLYYYYYYLOddddd"],
    {"o": (244, 150, 84), "O": (222, 112, 62), "d": (150, 66, 58), "L": (92, 40, 48), "Y": (255, 206, 112)})
CAT = [sprite(rows, {"c": (232, 150, 78), "C": (188, 108, 58), "w": (250, 228, 196), "k": (40, 28, 36)}) for rows in ([
    "............",
    ".......c..c.",
    ".......cccc.",
    "..cccccckck.",
    ".cCcCcccccw.",
    "ccccccccwww.",
    "CCccccccccc."], [
    ".......c..c.",
    ".......cccc.",
    "..cccccckck.",
    ".cCcCcccccw.",
    ".cccccccwww.",
    "cccccccccc..",
    "CCccccccccc."])]
LOGS = sprite([
    "..bb............bb..",
    ".bBBbb........bbBBb.",
    "..bbBBbbb..bbbBBbb..",
    "....bbbBBbbBBbbb....",
    "..bbbBBbbbbbbBBbbb..",
    ".bBBbbb......bbbBBb."], {"b": (92, 56, 40), "B": (130, 82, 54)})


class Theme:
    name = "Campfire"

    def __init__(self, settings):
        self.r = np.random.default_rng(7)
        rough = self.r.random((16, 16)).astype(np.float32)
        self.noise = np.array(Image.fromarray(np.tile(rough, (3, 3))).resize((144, 144), Image.BICUBIC))[48:96, 48:96]
        self.noise = (self.noise - self.noise.min()) / np.ptp(self.noise)  # soft, and it repeats without a seam
        self.stars = [(int(x), int(y), float(p)) for x, y, p in zip(self.r.integers(1, 79, 40), self.r.integers(1, 56, 40), self.r.random(40) * 9)
                      if not (13 < x < 67 and 4 < y < 41)]  # none behind the clock and the date
        self.flakes = self.r.random((16, 2)) * (80, 92)
        self.sparks = []
        self.base = self.make_base()

    def fps(self, scene):
        return 8

    def make_base(self):
        g = np.zeros((120, 80, 3), np.uint8)
        for y in range(84):  # sky in bands, with a chequered step between them
            k = y / 84 * (len(SKY) - 1)
            low, part = int(k), k % 1
            g[y] = SKY[low]
            if part > .72:
                g[y, (y % 2)::2] = SKY[min(low + 1, len(SKY) - 1)]
        x = np.arange(80)
        far = 62 - 9 * np.abs(np.sin(x / 13 + .6)) - 3 * np.abs(np.sin(x / 4.1))
        near = 73 - 8 * np.abs(np.sin(x / 17 + 2.2)) - 2 * np.abs(np.sin(x / 3.3 + 1))
        for i in range(80):
            g[int(far[i]):84, i], g[int(near[i]):84, i] = FAR, NEAR
        for cx, top, bottom in ((4, 52, 90), (15, 60, 88), (75, 50, 90), (66, 61, 88)):
            for y in range(top, bottom):
                half = ((y - top) % 7) * .55 + (y - top) * .16
                left, right = int(max(0, cx - half)), int(min(79, cx + half))
                g[y, left:right + 1] = TREE
                if (y - top) % 7 == 6:
                    g[y, left + 1:right:2] = TREE_LIT
        g[84:102] = GROUND
        yy, xx = np.mgrid[84:102, 0:80]
        near_fire = ((xx - 40) / 34) ** 2 + ((yy - 94) / 8) ** 2
        ground = g[84:102]
        ground[(near_fire < 1) & ((xx + yy) % 2 == 0)] = GROUND_LIT
        ground[near_fire < .62] = GROUND_LIT
        ground[(near_fire < .38) & ((xx + yy) % 2 == 0)] = GROUND_HOT
        ground[near_fire < .2] = GROUND_HOT
        g[102:] = SOIL
        stamp(g, TENT, 3, 78)
        return g

    def flames(self, t, power):
        """Three tongues of fire, torn by noise that streams upwards. Returns levels 0 to 7."""
        up = (FH - 1 - np.arange(FH))[:, None].astype(np.float32)
        x = np.arange(FW)[None, :] - (FW - 1) / 2
        best = np.zeros((FH, FW), np.float32)
        for at, tall, wide, phase in ((0, 1.0, 6.4, 0.0), (-4.5, .62, 4.0, 2.1), (4.5, .7, 4.2, 4.4)):
            tall = (13 + 17 * power) * tall * (1 + .12 * np.sin(t * 5.1 + phase))
            h = up / tall
            half = wide * np.sqrt(np.clip(1 - h, 0, 1)) * (.72 + .5 * np.clip(h * 3, 0, 1) - .45 * np.clip(h, 0, 1))
            centre = at * (1 - .6 * h) + 1.5 * h * np.sin(t * 3.3 + phase + h * 3)
            best = np.maximum(best, np.clip(1 - np.abs(x - centre) / np.maximum(half, .3), 0, 1) * (h < 1) * (1.12 - .62 * h))
        flow = self.noise[(np.arange(FH)[:, None] + int(t * 24)) % 48, (np.arange(FW)[None, :] * 2) % 48]
        heat = best * 1.45 - flow * (.28 + .5 * np.clip(up / (13 + 17 * power), 0, 1))
        return np.clip(np.ceil(heat * 7), 0, 7).astype(int)

    def draw(self, scene):
        g = self.base.copy()
        now, w = scene.now, scene.weather
        covered = w and w["icon"] in ("cloud", "rain", "snow", "fog", "storm")
        for i, (x, y, p) in enumerate(self.stars):
            if covered and i % 3:
                continue
            bright = np.sin(scene.t * .9 + p * 3)
            g[y, x] = (228, 228, 250) if bright > .5 else (150, 150, 196) if bright > -.75 else (84, 84, 130)
        power = max(0.0, min(1.0, (scene.soft("cpu", 40) - 35) / 55))
        stamp(g, LOGS, FX + 2, BASE - 5)
        level = self.flames(scene.t, power)
        part, on = g[BASE - FH:BASE, FX:FX + FW], level > 0
        part[on] = FLAME[level[on]]
        self.fly(g, scene, power)
        stamp(g, CAT[int(scene.t / 1.6) % 2], 58, 88)
        if w and w["icon"] in ("rain", "snow", "storm"):
            self.fall(g, scene, w["icon"] == "snow")
        pixel_text(g, 40, 7, now.strftime("%H:%M"), CREAM, LARGE, 2, "centre")
        pixel_text(g, 40, 26, now.strftime("%a ").upper() + str(now.day) + now.strftime(" %b").upper(), MUTED, align="centre")
        if w:
            pixel_text(g, 40, 34, "%d°" % round(w["temp"]) + (" " + w["icon"].split("-")[0].upper() if covered else ""), MUTED, align="centre")
        for x, name, part in ((14, "CPU", "cpu"), (40, "GPU", "gpu")):
            v = getattr(scene, part)
            pixel_text(g, x, 104, name, MUTED, align="centre")
            pixel_text(g, x + 1, 111, number(v) + "°", (CREAM, WARM, HOT)[getattr(scene, part + "_zone")], LARGE, align="centre")
        pixel_text(g, 66, 104, "RAM", MUTED, align="centre")
        pixel_text(g, 64, 111, str(round(100 * scene.ram)), CREAM, LARGE, align="centre")
        pixel_text(g, 71, 113, "%", CREAM)
        return enlarge(g)

    def fly(self, g, scene, power):
        if scene.dt and self.r.random() < .12 + .5 * power and len(self.sparks) < 7:
            self.sparks.append([FX + FW / 2 + self.r.normal() * 3, BASE - 10 - 14 * power, self.r.random() * 6])
        for s in self.sparks:
            s[1] -= scene.dt * 13
            x, y = int(s[0] + 2 * np.sin(s[1] / 5 + s[2])), int(s[1])
            if 42 < y < BASE and 0 <= x < 80:
                g[y, x] = FLAME[5] if y > 58 else FLAME[3]
        self.sparks = [s for s in self.sparks if s[1] > 42]

    def fall(self, g, scene, snow):
        self.flakes[:, 1] += scene.dt * (9 if snow else 62)
        self.flakes[:, 0] += scene.dt * (2.5 * np.sin(scene.t + np.arange(16)) if snow else -9)
        gone = self.flakes[:, 1] > 100
        self.flakes[gone] = np.stack([self.r.random(gone.sum()) * 90, -self.r.random(gone.sum()) * 12], 1)
        for x, y in self.flakes.astype(int):
            for k in range(1 if snow else 3):
                if 0 <= y - k < 100 and 0 <= x + k // 2 < 80:
                    g[y - k, x + k // 2] = (236, 240, 252) if snow else (112, 140, 200)
