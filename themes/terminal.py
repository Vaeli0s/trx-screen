"""Amber phosphor terminal with a running history of both temperatures."""
from collections import deque

from PIL import Image, ImageDraw

from trx.draw import H, W, shorten, text, width

HOT = (255, 92, 60)
GLOW = {"amber": ((255, 176, 40), (164, 104, 18), (66, 42, 10), (18, 11, 3)), "green": ((92, 240, 128), (44, 144, 74), (18, 58, 32), (4, 15, 8)),
        "ice": ((130, 214, 255), (62, 126, 166), (24, 50, 68), (5, 12, 18)), "paper": ((238, 234, 224), (150, 146, 138), (60, 58, 54), (17, 16, 15))}
COLUMNS, EVERY = 56, 2.0  # one column every 2 seconds, so the graph covers almost 2 minutes
LOW, HIGH = 30, 100


class Theme:
    name = "Terminal"
    colours = {k: (k.capitalize(), v[0]) for k, v in GLOW.items()}

    def __init__(self, settings):
        self.hot = settings["hot_at"]
        self.glow = GLOW[settings.get("colour") or "amber"]
        self.history = {"cpu": deque(maxlen=COLUMNS), "gpu": deque(maxlen=COLUMNS)}
        self.clock = 0.0

    def fps(self, scene):
        return 6

    def draw(self, scene):
        self.clock -= scene.dt or 1
        if self.clock <= 0:
            self.clock = EVERY
            for part, line in self.history.items():
                line.append(getattr(scene, part))
        AMBER, DIM, FAINT, BLACK = self.glow
        im = Image.new("RGB", (H, W) if scene.wide else (W, H), BLACK)
        right = im.width - 16
        d = ImageDraw.Draw(im)
        now = scene.now
        text(d, (16, 38), scene.clock() + now.strftime(":%S"), "mono", 30, AMBER)
        text(d, (right, 38), now.strftime("%d %b").lower(), "mono", 17, DIM, "rs")
        if scene.wide:
            self.block(d, (16, 232), 56, 96, "cpu", "processor", scene)
            self.block(d, (248, right), 56, 96, "gpu", "graphics", scene)
        else:
            self.block(d, (16, right), 60, 80, "cpu", "processor", scene)
            self.block(d, (16, right), 218, 80, "gpu", "graphics", scene)
        y = 248 if scene.wide else 398
        text(d, (16, y), "memory", "mono", 17, AMBER)
        text(d, (right, y), "%.1f/%d GB" % (scene.ram_used, round(scene.ram_total)), "mono", 17, AMBER, "rs")
        cells = (right - 16) // 8
        lit = round(cells * scene.ram)
        for i in range(cells):
            d.rectangle((16 + i * 8, y + 10, 21 + i * 8, y + 22), fill=AMBER if i < lit else FAINT)
        line = "> "
        if scene.weather:
            sky = {"partly": "some cloud", "partly-night": "some cloud", "moon": "clear", "sun": "sunny"}
            line += "%s %s°, %s" % (shorten(scene.settings["city"].lower(), "mono", 17, 130), scene.degrees(scene.weather["temp"]), sky.get(scene.weather["icon"], scene.weather["icon"]))
        line, y = shorten(line, "mono", 17, right - 36), im.height - (20 if scene.wide else 24)
        text(d, (16, y), line, "mono", 17, DIM)
        if not scene.animate or scene.t % 1.1 < .6:
            x = 18 + width(line, "mono", 17)
            d.rectangle((x, y - 14, x + 9, y + 3), fill=AMBER)
        return im

    draw_wide = draw

    def block(self, d, sides, y, tallest, part, title, scene):
        left, right = sides
        AMBER, DIM, _, _ = self.glow
        temp, use, zone = getattr(scene, part), getattr(scene, part + "_use"), getattr(scene, part + "_zone")
        colour = HOT if zone == 2 else AMBER
        text(d, (left, y + 20), title, "mono", 17, AMBER)
        text(d, (left, y + 42), "no load" if use is None else "%d%% load" % round(use), "mono", 17, DIM)
        text(d, (right, y + 42), scene.degrees(temp) + "°", "mono", 48, colour, "rs")
        top, bottom, columns = y + 58, y + 58 + tallest, min(COLUMNS, (right - left - 8) // 5)
        x0 = right - columns * 5 - 8
        d.line((x0, bottom + 2, right, bottom + 2), fill=DIM)
        limit = bottom - (self.hot - LOW) * (bottom - top) / (HIGH - LOW)
        for x in range(x0, right, 8):
            d.line((x, limit, x + 3, limit), fill=(120, 44, 24))
        line = list(self.history[part])[-columns:]
        for i, v in enumerate(line):
            if v is not None:
                x = right - (len(line) - i) * 5
                tall = max(1, min(1, (v - LOW) / (HIGH - LOW)) * (bottom - top))
                c = HOT if v >= self.hot else AMBER if i >= len(line) - 1 else DIM
                d.rectangle((x, bottom - tall, x + 3, bottom), fill=c)
