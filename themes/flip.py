"""A 1970s flip clock in mustard plastic. The cards really fold when a digit changes."""
from functools import lru_cache

from PIL import Image, ImageDraw

from trx.draw import H, W, date_text, font, round_mask, text, weather_icon

BODY, EDGE, SLOT = (238, 176, 46), (214, 150, 28), (52, 38, 18)
CARD, CARD_TOP, INK = (38, 35, 33), (50, 46, 43), (249, 241, 224)
TINT = (INK, (255, 190, 84), (255, 112, 88))
FOLD = 0.55  # seconds
SMALL_X = {"cpu": (22, 80), "gpu": (184, 242)}


@lru_cache(maxsize=160)
def card(ch, w, h, size, colour):
    im = Image.new("RGB", (w, h), CARD)
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, w, h // 2 - 1), fill=CARD_TOP)
    if ch != " ":
        x0, y0, x1, y1 = font("din-bold", size).getbbox("0", anchor="ls")
        d.text((w / 2, h / 2 + (y1 - y0) / 2 - 1), ch, font=font("din-bold", size), fill=colour, anchor="ms")
    d.rectangle((0, h // 2 - 1, w, h // 2), fill=(20, 18, 17))
    return im


class Theme:
    name = "Flip clock"

    def __init__(self, settings):
        self.shown, self.old, self.start = {}, {}, {}
        self.base = None
        self.held, self.hold_until = {}, -1.0

    def fps(self, scene):
        return 15 if self.start else 4

    def flip(self, im, key, ch, x, y, w, h, size, colour, scene):
        new = card(ch, w, h, size, colour)
        if self.shown.get(key) != ch:
            if key in self.shown and scene.animate:
                self.old[key], self.start[key] = card(self.shown[key], w, h, size, colour), scene.t
            self.shown[key] = ch
        out, half = new, h // 2
        if key in self.start:
            k = (scene.t - self.start[key]) / FOLD
            if k >= 1 or not scene.animate:
                self.start.pop(key), self.old.pop(key)
            else:
                old = self.old[key]
                out = Image.new("RGB", (w, h))
                out.paste(new.crop((0, 0, w, half)), (0, 0))
                out.paste(old.crop((0, half, w, h)), (0, half))
                k = k * k * (3 - 2 * k)
                if k < .5:  # the old top half falls towards us
                    tall = max(1, round(half * (1 - 2 * k)))
                    part = old.crop((0, 0, w, half)).resize((w, tall))
                    out.paste(part.point(lambda v: round(v * (1 - k * .7))), (0, half - tall))
                else:  # and lands as the new bottom half
                    tall = max(1, round(half * (2 * k - 1)))
                    part = new.crop((0, half, w, h)).resize((w, tall))
                    out.paste(part.point(lambda v: round(v * (.65 + k * .35))), (0, half))
        im.paste(out, (x, y), round_mask(w, h, max(6, w // 9)))

    def make_base(self):
        im = Image.new("RGB", (W, H), BODY)
        d = ImageDraw.Draw(im)
        for box in ((8, 22, 311, 196), (14, 276, 145, 376), (176, 276, 307, 376)):
            w, h = box[2] - box[0] + 1, box[3] - box[1] + 1
            im.paste(EDGE, (box[0], box[1] + 2), round_mask(w, h, 16))
            im.paste(SLOT, box[:2], round_mask(w, h, 16))
        text(d, (18, 264), "Processor", "din-bold", 18, SLOT)
        text(d, (180, 264), "Graphics", "din-bold", 18, SLOT)
        text(d, (18, 440), "Memory", "din-bold", 18, SLOT)
        return im

    def draw(self, scene):
        self.base = self.base or self.make_base()
        im = self.base.copy()
        d = ImageDraw.Draw(im)
        for i, ch in enumerate(scene.now.strftime("%H%M")):
            self.flip(im, "t%d" % i, ch, 16 + i * 71 + (i > 1) * 6, 32, 68, 154, 118, INK, scene)
        text(d, (18, 226), date_text(scene.now), "din-bold", 18, SLOT)
        if scene.weather:
            text(d, (304, 226), "%d°" % round(scene.weather["temp"]), "din-bold", 20, SLOT, "rs")
            icon = weather_icon(scene.weather["icon"], 28, (255, 238, 205), (112, 84, 40))
            im.paste(icon, (234, 204), icon)
        if scene.t >= self.hold_until or not scene.animate:  # new temperatures every 3 seconds, or the cards never rest
            self.held = {"cpu": scene.cpu, "gpu": scene.gpu}
            self.hold_until = scene.t + 3
        for part, xs in SMALL_X.items():
            temp, use = self.held[part], getattr(scene, part + "_use")
            digits = "--" if temp is None else "%2d" % min(99, round(temp))
            for i, ch in enumerate(digits):
                self.flip(im, part + str(i), ch, xs[i], 284, 56, 84, 66, TINT[getattr(scene, part + "_zone")], scene)
            text(d, (xs[1] + 57, 264), "–" if use is None else "%d%%" % round(use), "din", 17, SLOT, "rs")
        x0, x1, y = 18, 303, 452
        text(d, (x1, 440), "%d of %d GB" % (round(scene.ram_used), round(scene.ram_total)), "din", 17, SLOT, "rs")
        lit = round(24 * scene.ram)
        for i in range(24):
            x = x0 + i * (x1 - x0 + 3) / 24
            d.rounded_rectangle((x, y, x + 8, y + 12), 2, fill=SLOT if i < lit else EDGE)
        # a thin line runs along the bottom of the clock once a minute
        s = scene.now.second + (scene.now.microsecond / 1e6 if scene.animate else 0)
        d.rectangle((18, 400, 303, 403), fill=EDGE)
        d.rectangle((18, 400, 18 + round(285 * s / 60), 403), fill=SLOT)
        return im
