"""A 1970s flip clock in mustard plastic. The cards really fold when a digit changes."""
from functools import lru_cache

from PIL import Image, ImageDraw

from trx.draw import H, W, date_text, font, mix, round_mask, text, weather_icon

SLOT = (52, 38, 18)
PLASTIC = {"mustard": (238, 176, 46), "tomato": (238, 118, 88), "mint": (128, 200, 178), "sky": (136, 186, 226), "cream": (234, 226, 208)}
CARD, CARD_TOP, INK = (38, 35, 33), (50, 46, 43), (249, 241, 224)
TINT = (INK, (255, 190, 84), (255, 112, 88))
FOLD = 0.55  # seconds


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
    colours = {k: (k.capitalize(), v) for k, v in PLASTIC.items()}

    def __init__(self, settings):
        self.shown, self.old, self.start = {}, {}, {}
        self.body = PLASTIC[settings.get("colour") or "mustard"]
        self.edge = (214, 150, 28) if self.body == PLASTIC["mustard"] else mix(self.body, SLOT, .22)
        self.pale = (255, 238, 205) if self.body != PLASTIC["cream"] else (255, 253, 247)
        self.base = None
        self.held, self.hold_until = {}, {}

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

    def make_base(self, size, slots, labels):
        im = Image.new("RGB", size, self.body)
        d = ImageDraw.Draw(im)
        for box in slots:
            w, h = box[2] - box[0] + 1, box[3] - box[1] + 1
            im.paste(self.edge, (box[0], box[1] + 2), round_mask(w, h, 16))
            im.paste(SLOT, box[:2], round_mask(w, h, 16))
        for xy, name in labels:
            text(d, xy, name, "din-bold", 18, SLOT)
        return im

    def draw(self, scene):
        self.base = self.base or self.make_base((W, H), ((8, 22, 311, 196), (14, 276, 145, 376), (176, 276, 307, 376)),
                                                (((18, 264), "Processor"), ((180, 264), "Graphics"), ((18, 440), "Memory")))
        im = self.base.copy()
        d = ImageDraw.Draw(im)
        self.time_and_date(im, d, scene, 226)
        self.temperature(im, d, scene, "cpu", (22, 80), 284, 56, 264)
        self.temperature(im, d, scene, "gpu", (184, 242), 284, 56, 264)
        self.memory(d, scene, 440)
        self.seconds(d, scene, 400)
        return im

    def draw_wide(self, scene):
        self.base = self.base or self.make_base((H, W), ((8, 20, 311, 194), (328, 42, 471, 142), (328, 190, 471, 290)),
                                                (((332, 33), "Processor"), ((332, 181), "Graphics"), ((18, 274), "Memory")))
        im = self.base.copy()
        d = ImageDraw.Draw(im)
        self.time_and_date(im, d, scene, 224, top=30)
        self.temperature(im, d, scene, "cpu", (336, 402), 50, 62, 33)
        self.temperature(im, d, scene, "gpu", (336, 402), 198, 62, 181)
        self.memory(d, scene, 274)
        self.seconds(d, scene, 241)
        return im

    def time_and_date(self, im, d, scene, y, top=32):
        for i, ch in enumerate(scene.clock().replace(":", "").rjust(4)):
            self.flip(im, "t%d" % i, ch, 16 + i * 71 + (i > 1) * 6, top, 68, 154, 118, INK, scene)
        text(d, (18, y), date_text(scene.now), "din-bold", 18, SLOT)
        if scene.weather:
            text(d, (304, y), scene.degrees(scene.weather["temp"]) + "°", "din-bold", 20, SLOT, "rs")
            icon = weather_icon(scene.weather["icon"], 28, self.pale, (112, 84, 40))
            im.paste(icon, (234, y - 22), icon)

    def temperature(self, im, d, scene, part, xs, y, w, label_y):
        if scene.t >= self.hold_until.get(part, -1) or not scene.animate:  # a new one every 3 seconds, or the cards never rest
            self.held[part], self.hold_until[part] = getattr(scene, part), scene.t + 3
        temp, use = self.held[part], getattr(scene, part + "_use")
        if scene.settings.get("unit") == "f":  # Fahrenheit needs three cards in the same space
            digits, gap = scene.degrees(temp).rjust(3), 3
            cw = (xs[1] + w - xs[0] - 2 * gap) // 3
            cards, size = [(xs[0] + i * (cw + gap), cw) for i in range(3)], 54
        else:
            digits, cards, size = "--" if temp is None else "%2d" % min(99, round(temp)), [(x, w) for x in xs], 66
        for i, (x, cw) in enumerate(cards):
            self.flip(im, part + str(i), digits[i], x, y, cw, 84, size, TINT[getattr(scene, part + "_zone")], scene)
        text(d, (xs[1] + w + 1, label_y), "–" if use is None else "%d%%" % round(use), "din", 17, SLOT, "rs")

    def memory(self, d, scene, y):
        x0, x1 = 18, 303
        text(d, (x1, y), "%d of %d GB" % (round(scene.ram_used), round(scene.ram_total)), "din", 17, SLOT, "rs")
        lit = round(24 * scene.ram)
        for i in range(24):
            x = x0 + i * (x1 - x0 + 3) / 24
            d.rounded_rectangle((x, y + 12, x + 8, y + 24), 2, fill=SLOT if i < lit else self.edge)

    def seconds(self, d, scene, y):
        """A thin line that fills once a minute."""
        s = scene.now.second + (scene.now.microsecond / 1e6 if scene.animate else 0)
        d.rectangle((18, y, 303, y + 3), fill=self.edge)
        d.rectangle((18, y, 18 + round(285 * s / 60), y + 3), fill=SLOT)
