"""Your own page, put together in the control window. The pieces are described in trx/pages.py."""
import logging
import os

from PIL import Image, ImageDraw, ImageOps

from trx import pages
from trx.draw import H, W, date_text, font, mix, round_mask, text, weather_icon

HOT, WARM = (255, 104, 84), (255, 184, 76)
NAMES = {"cpu": "Processor", "gpu": "Graphics", "cpu_use": "Processor", "gpu_use": "Graphics", "ram": "Memory",
         "gpu_mem": "Video memory", "gpu_fan": "Fan"}


class Theme:
    name = "Your page"
    options = ("mine",)

    def __init__(self, settings):
        self.back = None, None
        self.boxes = []  # where every piece is, so the window can let you drag it

    def fps(self, scene):
        return 6

    def background(self, page, size):
        key = page["back"], page["picture"], size
        if self.back[0] != key:
            im = Image.new("RGB", size, pages.rgb(page["back"]))
            if page["picture"]:
                try:
                    with Image.open(os.path.join(pages.PICTURES, os.path.basename(page["picture"]))) as p:
                        im = ImageOps.fit(p.convert("RGB"), size, Image.LANCZOS)
                except OSError:
                    logging.warning("the background picture is gone")
            self.back = key, im
        return self.back[1].copy()

    def draw(self, scene):
        size = (H, W) if scene.wide else (W, H)
        page = scene.settings["pages"]["wide" if scene.wide else "upright"]
        im = self.background(page, size)
        d = ImageDraw.Draw(im)
        self.boxes = [self.piece(im, d, p, pages.FONTS[page["font"]], scene) for p in page["pieces"]]
        return im

    draw_wide = draw

    def piece(self, im, d, p, face, scene):
        """Draw one piece around its middle. Returns the box it takes."""
        kind, x, y, size, colour = p["kind"], p["x"], p["y"], p["size"], pages.rgb(p["colour"])
        if kind in pages.READINGS:
            value, share, zone = self.reading(kind, scene)
            colour = (colour, WARM, HOT)[zone]
            if p["look"] == "ring":
                return self.ring(im, d, x, y, size, colour, face, value, share, NAMES[kind])
            if p["look"] == "bar":
                return self.bar(im, d, x, y, size, colour, face, value, share, NAMES[kind])
            line = value
        elif kind.endswith(("_ghz", "_power")):
            value = getattr(scene, kind)
            line = "--" if value is None else "%.1f GHz" % value if kind.endswith("_ghz") else "%d W" % round(value)
        elif kind == "weather":
            if not scene.weather:
                return self.line(d, x, y, size, colour, face, "--°")
            line, wide = scene.degrees(scene.weather["temp"]) + "°", round(size * 1.15)
            box = self.line(d, x + wide // 2, y, size, colour, face, line)
            icon = weather_icon(scene.weather["icon"], wide, mix(colour, (150, 164, 184), .35), mix(colour, (140, 146, 214), .5))
            im.paste(icon, (box[0] - wide - 2, y - wide // 2), icon)
            return [box[0] - wide - 2, min(box[1], y - wide // 2), box[2], max(box[3], y + wide // 2)]
        else:
            line = {"time": scene.clock(), "date": date_text(scene.now), "city": scene.settings["city"] or "City", "text": p["text"] or "Text"}[kind]
        return self.line(d, x, y, size, colour, face, line)

    @staticmethod
    def reading(kind, scene):
        """(what to write, how full from 0 to 1, how hot)"""
        if kind == "ram":
            return "%d%%" % round(100 * scene.ram), scene.soft("ram"), 0
        if kind == "gpu_mem":
            return scene.percent(None if scene.gpu_mem is None else 100 * scene.gpu_mem), scene.soft("gpu_mem"), 0
        value = getattr(scene, kind)
        if kind in ("cpu", "gpu"):
            return scene.degrees(value) + "°", max(0, min(1, (scene.soft(kind, 20) - 20) / 80)), getattr(scene, kind + "_zone")
        return scene.percent(value), (value or 0) / 100 if kind == "gpu_fan" else scene.soft(kind) / 100, 0

    @staticmethod
    def line(d, x, y, size, colour, face, s):
        f = font(face, size)
        x0, top, x1, bottom = f.getbbox("0", anchor="ls")
        base = y - (top + bottom) / 2  # digits sit exactly in the middle, whatever the font
        wide = f.getlength(s)
        d.text((x - wide / 2, base), s, font=f, fill=colour, anchor="ls")
        return [round(x - wide / 2) - 4, round(base + top) - 6, round(x + wide / 2) + 4, round(base + size * .2) + 4]

    @staticmethod
    def ring(im, d, x, y, size, colour, face, value, share, name):
        n, s, thick = size, 3, max(5, size // 11)
        box, at = (0, 0, n * s - 1, n * s - 1), (x - n // 2, y - n // 2)
        for part, strength in ((1, .22), (share, 1)):
            m = Image.new("L", (n * s, n * s), 0)
            md = ImageDraw.Draw(m)
            if part > 0:
                md.arc(box, 135, 135 + 270 * part, fill=round(255 * strength), width=thick * s)
            im.paste(colour, (at[0], at[1], at[0] + n, at[1] + n), m.reduce(s))
        text(d, (x, y + size * .09), value, face, max(12, round(size * .27)), colour, "ms")
        if size >= 90:
            text(d, (x, y + size * .44), name, face, max(12, round(size * .115)), colour, "ms")
        return [at[0], at[1], at[0] + n, at[1] + n]

    @staticmethod
    def bar(im, d, x, y, size, colour, face, value, share, name):
        letters, tall = max(12, min(26, round(size * .068))), max(8, min(26, round(size * .06)))
        left, top = x - size // 2, y + 2
        text(d, (left, y - 7), name, face, letters, colour)
        text(d, (left + size, y - 7), value, face, letters, colour, "rs")
        track = im.crop((left, top, left + size, top + tall))
        track.paste(Image.blend(track, Image.new("RGB", track.size, colour), .22))
        full = max(tall, round(size * share))
        track.paste(colour, (0, 0, full, tall), round_mask(full, tall, tall // 2))
        im.paste(track, (left, top), round_mask(size, tall, tall // 2))
        return [left - 4, y - 9 - letters, left + size + 4, top + tall + 4]
