"""A night camp. The hotter the processor, the taller the fire. Real rain and snow fall when it rains or snows outside."""
import numpy as np
from PIL import Image

from trx.draw import LARGE, enlarge, pixel_room, pixel_stats, pixel_text, sprite, stamp
from trx.scene import is_wide

# sky from top to bottom, far and near mountains, trees and their lit branches, and a colour for the window
SKIES = {
    "night": ([(17, 19, 46), (22, 24, 56), (30, 30, 68), (49, 36, 82), (58, 46, 90), (80, 56, 96)], (33, 32, 74), (26, 28, 58), (16, 20, 41), (24, 40, 48), (57, 48, 107)),
    "dusk": ([(49, 28, 66), (76, 34, 82), (118, 46, 88), (168, 66, 84), (214, 101, 82), (240, 146, 88)], (104, 46, 84), (64, 32, 66), (34, 22, 44), (54, 32, 50), (214, 101, 82)),
    "aurora": ([(8, 20, 40), (10, 34, 54), (14, 58, 70), (22, 88, 84), (40, 116, 92), (26, 72, 80)], (18, 48, 66), (12, 32, 50), (8, 22, 34), (16, 40, 49), (40, 132, 104)),
    "winter": ([(20, 32, 62), (30, 46, 82), (44, 64, 104), (64, 86, 126), (92, 112, 148), (128, 144, 172)], (96, 112, 146), (66, 81, 115), (34, 52, 70), (196, 212, 226), (128, 154, 196))}
GROUND, GROUND_LIT, GROUND_HOT, SOIL = (30, 34, 40), (66, 52, 42), (107, 73, 49), (15, 17, 28)
CREAM, MUTED, WARM, HOT = (247, 235, 214), (148, 146, 184), (255, 190, 84), (255, 112, 84)
FLAME = np.array([(0, 0, 0), (90, 28, 24), (150, 40, 22), (206, 64, 22), (240, 104, 28), (252, 156, 44), (255, 208, 92), (255, 244, 196)], np.uint8)
FW, FH = 24, 36  # the fire's width and height
# where everything goes: grid size, first row of the ground and of the soil, left side and bottom row of the fire,
# tent, cat, trees (middle, top, bottom), and the part of the sky behind the clock, which stays empty
UPRIGHT = dict(w=80, h=120, ground=79, soil=96, fx=28, base=89, tent=(3, 73), cat=(58, 83),
               trees=((4, 47, 85), (15, 55, 83), (75, 45, 85), (66, 56, 83)), clock=(13, 4, 67, 41), stars=40, sky=42)
WIDE = dict(w=120, h=80, ground=51, soil=65, fx=68, base=60, tent=(40, 45), cat=(97, 54),
            trees=((4, 38, 56), (16, 46, 55), (25, 40, 54), (116, 16, 57), (106, 25, 55)), clock=(4, 3, 63, 40), stars=62, sky=6)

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
    {"o": (244, 150, 84), "O": (222, 112, 62), "d": (150, 66, 58), "L": (92, 40, 48), "Y": (255, 203, 115)})
CAT = [sprite(rows, {"c": (232, 150, 78), "C": (189, 105, 57), "w": (250, 228, 196), "k": (33, 28, 33)}) for rows in ([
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
    ".bBBbbb......bbbBBb."], {"b": (90, 60, 41), "B": (130, 82, 54)})


class Theme:
    name = "Campfire"
    parts = ("time", "date", "weather", "cpu_use", "cpu", "gpu_use", "gpu", "ram")
    colours = {k: (k.capitalize(), v[5]) for k, v in SKIES.items()}

    def __init__(self, settings):
        self.r = np.random.default_rng(7)
        self.sky = SKIES[settings.get("colour") or "night"]
        self.at = at = dict(WIDE if is_wide(settings) else UPRIGHT)
        self.stats = pixel_room(settings)
        lower = at["h"] - (self.stats + 4 if self.stats else 5) - at["soil"]  # less to write, more to see
        at.update({k: at[k] + lower for k in ("ground", "soil", "base")}, tent=(at["tent"][0], at["tent"][1] + lower),
                  cat=(at["cat"][0], at["cat"][1] + lower), trees=[(x, top + lower, bottom + lower) for x, top, bottom in at["trees"]])
        self.fx, self.fire_y, self.w = at["fx"], at["base"], at["w"]
        rough = self.r.random((16, 16)).astype(np.float32)
        self.noise = np.array(Image.fromarray(np.tile(rough, (3, 3))).resize((144, 144), Image.BICUBIC))[48:96, 48:96]
        self.noise = (self.noise - self.noise.min()) / np.ptp(self.noise)  # soft, and it repeats without a seam
        n, (x0, y0, x1, y1) = at["stars"], at["clock"]
        self.stars = [(int(x), int(y), float(p)) for x, y, p in zip(self.r.integers(1, self.w - 1, n), self.r.integers(1, at["ground"] - 28, n), self.r.random(n) * 9)
                      if not (x0 < x < x1 and y0 < y < y1)]  # none behind the clock and the date
        self.flakes = self.r.random((16, 2)) * (self.w, at["soil"] - 10)
        self.sparks = []
        self.base = self.make_base()

    def fps(self, scene):
        return 8

    def make_base(self):
        at, w, ground, soil = self.at, self.w, self.at["ground"], self.at["soil"]
        SKY, FAR, NEAR, TREE, TREE_LIT, _ = self.sky
        g = np.zeros((at["h"], w, 3), np.uint8)
        for y in range(ground):  # sky in bands, with a chequered step between them
            k = y / ground * (len(SKY) - 1)
            low, part = int(k), k % 1
            g[y] = SKY[low]
            if part > .72:
                g[y, (y % 2)::2] = SKY[min(low + 1, len(SKY) - 1)]
        x = np.arange(w)
        far = ground - 22 - 9 * np.abs(np.sin(x / 13 + .6)) - 3 * np.abs(np.sin(x / 4.1))
        near = ground - 11 - 8 * np.abs(np.sin(x / 17 + 2.2)) - 2 * np.abs(np.sin(x / 3.3 + 1))
        for i in range(w):
            g[int(far[i]):ground, i], g[int(near[i]):ground, i] = FAR, NEAR
        for cx, top, bottom in at["trees"]:
            for y in range(top, bottom):
                half = ((y - top) % 7) * .55 + (y - top) * .16
                left, right = int(max(0, cx - half)), int(min(w - 1, cx + half))
                g[y, left:right + 1] = TREE
                if (y - top) % 7 == 6:
                    g[y, left + 1:right:2] = TREE_LIT
        g[ground:soil] = GROUND
        yy, xx = np.mgrid[ground:soil, 0:w]
        near_fire = ((xx - self.fx - FW / 2) / 34) ** 2 + ((yy - self.fire_y) / 8) ** 2
        lit = g[ground:soil]
        lit[(near_fire < 1) & ((xx + yy) % 2 == 0)] = GROUND_LIT
        lit[near_fire < .62] = GROUND_LIT
        lit[(near_fire < .38) & ((xx + yy) % 2 == 0)] = GROUND_HOT
        lit[near_fire < .2] = GROUND_HOT
        g[soil:] = SOIL
        stamp(g, TENT, *at["tent"])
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
        now, w, FX, BASE = scene.now, scene.weather, self.fx, self.fire_y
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
        stamp(g, CAT[int(scene.t / 1.6) % 2], *self.at["cat"])
        if w and w["icon"] in ("rain", "snow", "storm"):
            self.fall(g, scene, w["icon"] == "snow")
        x, y, align = (7, 6, "left") if scene.wide else (40, 7, "centre")
        if scene.shows("time"):
            pixel_text(g, x, y, scene.clock(), CREAM, LARGE, 2, align)
            y += 19
        if scene.shows("date"):
            pixel_text(g, x, y, now.strftime("%a ").upper() + str(now.day) + now.strftime(" %b").upper(), MUTED, align=align)
            y += 8
        if w and scene.shows("weather"):
            pixel_text(g, x, y, scene.degrees(w["temp"]) + "°" + (" " + w["icon"].split("-")[0].upper() if covered else ""), MUTED, align=align)
        pixel_stats(g, self.at["soil"] + 2, scene, MUTED, (CREAM, WARM, HOT))
        return enlarge(g)

    draw_wide = draw

    def fly(self, g, scene, power):
        FX, BASE, top = self.fx, self.fire_y, self.at["sky"]
        if scene.dt and self.r.random() < .12 + .5 * power and len(self.sparks) < 7:
            self.sparks.append([FX + FW / 2 + self.r.normal() * 3, BASE - 10 - 14 * power, self.r.random() * 6])
        for s in self.sparks:
            s[1] -= scene.dt * 13
            x, y = int(s[0] + 2 * np.sin(s[1] / 5 + s[2])), int(s[1])
            if top < y < BASE and 0 <= x < self.w:
                g[y, x] = FLAME[5] if y > BASE - 36 else FLAME[3]
        self.sparks = [s for s in self.sparks if s[1] > top]

    def fall(self, g, scene, snow):
        self.flakes[:, 1] += scene.dt * (9 if snow else 62)
        self.flakes[:, 0] += scene.dt * (2.5 * np.sin(scene.t + np.arange(16)) if snow else -9)
        end = self.at["soil"] - 2
        gone = self.flakes[:, 1] > end
        self.flakes[gone] = np.stack([self.r.random(gone.sum()) * (self.w + 10), -self.r.random(gone.sum()) * 12], 1)
        for x, y in self.flakes.astype(int):
            for k in range(1 if snow else 3):
                if 0 <= y - k < end and 0 <= x + k // 2 < self.w:
                    g[y - k, x + k // 2] = (236, 240, 252) if snow else (115, 142, 198)
