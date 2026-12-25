"""Amber phosphor terminal with a running history of both temperatures."""
from collections import deque

from PIL import Image, ImageDraw

from trx.draw import H, W, shorten, text, width

HOT = (255, 92, 60)
GLOW = {"amber": ((255, 176, 40), (164, 104, 18), (66, 42, 10), (18, 11, 3)), "green": ((92, 240, 128), (44, 144, 74), (18, 58, 32), (4, 15, 8)),
        "ice": ((130, 214, 255), (62, 126, 166), (24, 50, 68), (5, 12, 18)), "paper": ((238, 234, 224), (150, 146, 138), (60, 58, 54), (17, 16, 15))}
COLUMNS, EVERY = 88, 2.0  # one column every 2 seconds, so the graph covers 2 to 3 minutes
LOW, HIGH = 30, 100


class Theme:
    name = "Terminal"
    parts = ("time", "date", "weather", "cpu_use", "cpu", "gpu_use", "gpu", "ram")
    colours = {k: (k.capitalize(), v[0]) for k, v in GLOW.items()}

    def __init__(self, settings):
        self.hot = settings["hot_at"]
        self.glow = GLOW[settings.get("colour") or "amber"]
        self.history = {k: deque(maxlen=COLUMNS) for k in ("cpu", "gpu", "cpu_use", "gpu_use")}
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
        groups, time, date, weather = scene.groups(), scene.shows("time"), scene.shows("date"), scene.weather if scene.shows("weather") else None
        end = im.height - (44 if scene.wide else 48)  # above the last line
        if scene.shows("ram"):
            y = end - 28 if scene.wide else end - 34
            end = y - 16
            text(d, (16, y), "memory", "mono", 17, AMBER)
            text(d, (right, y), "%.1f/%d GB" % (scene.ram_used, round(scene.ram_total)), "mono", 17, AMBER, "rs")
            cells = (right - 16) // 8
            lit = round(cells * scene.ram)
            for i in range(cells):
                d.rectangle((16 + i * 8, y + 10, 21 + i * 8, y + 22), fill=AMBER if i < lit else FAINT)
        if groups:
            if time:
                text(d, (16, 38), scene.clock() + now.strftime(":%S"), "mono", 30, AMBER)
            if date:
                text(d, (right, 38) if time else (16, 34), now.strftime("%d %b" if time else "%A %d %b").lower(), "mono", 17, DIM, "rs" if time else "ls")
            top = 56 if time or date else 12
            if scene.wide:
                half = (right - 16 - 16 * (len(groups) - 1)) // len(groups)
                for i, group in enumerate(groups):
                    x = 16 + (half + 16) * i
                    self.block(d, (x, x + half), top, end - top - 72, group, scene)
            else:
                top += 4 if time or date else 0
                pitch = (end + 2 - top) // len(groups)
                for i, group in enumerate(groups):
                    self.block(d, (16, right), top + pitch * i, pitch - 80, group, scene)
        else:  # only the time is left, so it can be large
            size = 58 if not scene.wide else 88
            if time:
                text(d, (im.width // 2, end // 2 + 16), scene.clock() + now.strftime(":%S"), "mono", size, AMBER, "ms")
            if date:
                text(d, (im.width // 2, end // 2 + 16 + (46 if time else 0)), now.strftime("%A %d %b").lower(), "mono", 20, DIM, "ms")
        line = "> "
        if weather:
            sky = {"partly": "some cloud", "partly-night": "some cloud", "moon": "clear", "sun": "sunny"}
            line += "%s %s°, %s" % (shorten(scene.settings["city"].lower(), "mono", 17, 130), scene.degrees(weather["temp"]), sky.get(weather["icon"], weather["icon"]))
        line, y = shorten(line, "mono", 17, right - 36), im.height - (20 if scene.wide else 24)
        text(d, (16, y), line, "mono", 17, DIM)
        if not scene.animate or scene.t % 1.1 < .6:
            x = 18 + width(line, "mono", 17)
            d.rectangle((x, y - 14, x + 9, y + 3), fill=AMBER)
        return im

    draw_wide = draw

    def block(self, d, sides, y, tallest, group, scene):
        """Name, load and temperature over a graph of the last two minutes: of the temperature, or of the load without it."""
        (left, right), (part, busy, heat) = sides, group
        AMBER, DIM, _, _ = self.glow
        temp, use, zone = getattr(scene, part), getattr(scene, part + "_use"), getattr(scene, part + "_zone")
        low, high = (LOW, HIGH) if heat else (0, 100)
        text(d, (left, y + 20), {"cpu": "processor", "gpu": "graphics"}[part], "mono", 17, AMBER)
        if busy and heat:
            text(d, (left, y + 42), "no load" if use is None else "%d%% load" % round(use), "mono", 17, DIM)
        elif busy:
            text(d, (left, y + 42), "load", "mono", 17, DIM)
        text(d, (right, y + 42), scene.degrees(temp) + "°" if heat else scene.percent(use), "mono", 48, HOT if heat and zone == 2 else AMBER, "rs")
        top, bottom, columns = y + 58, y + 58 + tallest, min(COLUMNS, (right - left - 8) // 5)
        x0 = right - columns * 5 - 8
        d.line((x0, bottom + 2, right, bottom + 2), fill=DIM)
        if heat:
            limit = bottom - (self.hot - low) * (bottom - top) / (high - low)
            for x in range(x0, right, 8):
                d.line((x, limit, x + 3, limit), fill=(120, 44, 24))
        line = list(self.history[part if heat else part + "_use"])[-columns:]
        for i, v in enumerate(line):
            if v is not None:
                x = right - (len(line) - i) * 5
                tall = max(1, min(1, (v - low) / (high - low)) * (bottom - top))
                c = HOT if heat and v >= self.hot else AMBER if i >= len(line) - 1 else DIM
                d.rectangle((x, bottom - tall, x + 3, bottom), fill=c)
