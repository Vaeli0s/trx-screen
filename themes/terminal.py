"""Amber phosphor terminal with a running history of both temperatures."""
from collections import deque

from PIL import Image, ImageDraw

from trx.draw import H, W, number, shorten, text, width

BLACK, AMBER, DIM, FAINT, HOT = (18, 11, 3), (255, 176, 40), (164, 104, 18), (66, 42, 10), (255, 92, 60)
COLUMNS, EVERY = 56, 2.0  # one column every 2 seconds, so the graph covers almost 2 minutes
LOW, HIGH = 30, 100


class Theme:
    name = "Terminal"

    def __init__(self, settings):
        self.hot = settings["hot_at"]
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
        im = Image.new("RGB", (W, H), BLACK)
        d = ImageDraw.Draw(im)
        now = scene.now
        text(d, (16, 38), now.strftime("%H:%M:%S"), "mono", 30, AMBER)
        text(d, (304, 38), now.strftime("%d %b").lower(), "mono", 17, DIM, "rs")
        self.block(d, 60, "cpu", "processor", scene)
        self.block(d, 218, "gpu", "graphics", scene)
        y = 398
        text(d, (16, y), "memory", "mono", 17, AMBER)
        text(d, (304, y), "%.1f/%d GB" % (scene.ram_used, round(scene.ram_total)), "mono", 17, AMBER, "rs")
        lit = round(36 * scene.ram)
        for i in range(36):
            d.rectangle((16 + i * 8, y + 10, 21 + i * 8, y + 22), fill=AMBER if i < lit else FAINT)
        line = "> "
        if scene.weather:
            sky = {"partly": "some cloud", "partly-night": "some cloud", "moon": "clear", "sun": "sunny"}
            line += "%s %d°, %s" % (shorten(scene.settings["city"].lower(), "mono", 17, 130), round(scene.weather["temp"]), sky.get(scene.weather["icon"], scene.weather["icon"]))
        line = shorten(line, "mono", 17, 268)
        text(d, (16, 456), line, "mono", 17, DIM)
        if not scene.animate or scene.t % 1.1 < .6:
            x = 18 + width(line, "mono", 17)
            d.rectangle((x, 442, x + 9, 459), fill=AMBER)
        return im

    def block(self, d, y, part, title, scene):
        temp, use, zone = getattr(scene, part), getattr(scene, part + "_use"), getattr(scene, part + "_zone")
        colour = HOT if zone == 2 else AMBER
        text(d, (16, y + 20), title, "mono", 17, AMBER)
        text(d, (16, y + 42), "no load" if use is None else "%d%% load" % round(use), "mono", 17, DIM)
        text(d, (304, y + 42), number(temp) + "°", "mono", 48, colour, "rs")
        top, bottom, x0 = y + 58, y + 138, 304 - COLUMNS * 5 - 8
        d.line((x0, bottom + 2, 304, bottom + 2), fill=DIM)
        limit = bottom - (self.hot - LOW) * (bottom - top) / (HIGH - LOW)
        for x in range(x0, 304, 8):
            d.line((x, limit, x + 3, limit), fill=(120, 44, 24))
        line = self.history[part]
        for i, v in enumerate(line):
            if v is not None:
                x = 304 - (len(line) - i) * 5
                tall = max(1, min(1, (v - LOW) / (HIGH - LOW)) * (bottom - top))
                c = HOT if v >= self.hot else AMBER if i >= len(line) - 1 else DIM
                d.rectangle((x, bottom - tall, x + 3, bottom), fill=c)
