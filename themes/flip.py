"""A 1970s flip clock in mustard plastic. The cards really fold when a digit changes."""
from functools import lru_cache

from PIL import Image, ImageDraw

from trx.draw import H, W, date_text, font, mix, round_mask, spread, text, weather_icon
from trx.scene import is_wide, wants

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
    parts = ("time", "date", "weather", "cpu_use", "cpu", "gpu_use", "gpu", "ram")
    colours = {k: (k.capitalize(), v) for k, v in PLASTIC.items()}

    def __init__(self, settings):
        self.shown, self.old, self.start = {}, {}, {}
        self.body = PLASTIC[settings.get("colour") or "mustard"]
        self.edge = (214, 150, 28) if self.body == PLASTIC["mustard"] else mix(self.body, SLOT, .22)
        self.pale = (255, 238, 205) if self.body != PLASTIC["cream"] else (255, 253, 247)
        self.size = (H, W) if is_wide(settings) else (W, H)
        self.wanted = lambda part: wants(settings, part)
        self.plan()
        self.base = self.make_base()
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

    def plan(self):
        """Where every part begins, spread evenly over the page. Parts that are switched off leave no gap."""
        want, wide = self.wanted, self.size[0] > 400
        self.groups = [p for p in ("cpu", "gpu") if want(p) or want(p + "_use")]
        blocks = [("time", 175)] * want("time") + [("line", 22)] * (want("date") or want("weather"))
        if not wide:
            blocks += [("groups", 122)] * bool(self.groups)
        blocks += [("seconds", 4)] * want("time") + [("ram", 38)] * want("ram")
        self.at = dict(zip([k for k, _ in blocks], spread([h for _, h in blocks], 0, self.size[1], 40)))
        self.left = 0 if not wide or self.groups else 80  # first column of the part with the clock
        if not wide:
            self.slots = [((14, 176) if len(self.groups) == 2 else (94,))[i] for i in range(len(self.groups))]
            self.slots = {p: (x, self.at["groups"], 132) for p, x in zip(self.groups, self.slots)}
        elif blocks:  # beside the clock, under each other
            self.slots = {p: (328, y, 144) for p, y in zip(self.groups, spread([122] * len(self.groups), 0, W))}
        else:
            self.slots = {p: (x, 99, 144) for p, x in zip(self.groups, (72, 264) if len(self.groups) == 2 else (168,))}

    def make_base(self):
        im = Image.new("RGB", self.size, self.body)
        d = ImageDraw.Draw(im)
        boxes = [(self.left + 8, self.at[k], 304, 175) for k in self.at if k == "time"] + [(x, y + 21, w, 101) for x, y, w in self.slots.values()]
        for x, y, w, h in boxes:
            im.paste(self.edge, (x, y + 2), round_mask(w, h, 16))
            im.paste(SLOT, (x, y), round_mask(w, h, 16))
        for part, (x, y, _) in self.slots.items():
            text(d, (x + 4, y + 12), {"cpu": "Processor", "gpu": "Graphics"}[part], "din-bold", 18, SLOT)
        if "ram" in self.at:
            text(d, (self.left + 18, self.at["ram"] + 13), "Memory", "din-bold", 18, SLOT)
        return im

    def draw(self, scene):
        im = self.base.copy()
        d = ImageDraw.Draw(im)
        if "time" in self.at:
            for i, ch in enumerate(scene.clock().replace(":", "").rjust(4)):
                self.flip(im, "t%d" % i, ch, self.left + 16 + i * 71 + (i > 1) * 6, self.at["time"] + 10, 68, 154, 118, INK, scene)
            self.seconds(d, scene, self.left, self.at["seconds"])
        if "line" in self.at:
            self.date_and_weather(im, d, scene, self.left, self.at["line"] + 18)
        for part, (x, y, w) in self.slots.items():
            self.numbers(im, d, scene, part, x + 8, y + 29, (w - 20) // 2, y + 12)
        if "ram" in self.at:
            self.memory(d, scene, self.left, self.at["ram"] + 13)
        return im

    draw_wide = draw  # the same drawing; plan() chose where everything goes

    def date_and_weather(self, im, d, scene, left, y):
        if scene.shows("date"):
            text(d, (left + 18, y), date_text(scene.now), "din-bold", 18, SLOT)
        if scene.weather and scene.shows("weather"):
            right = left + (304 if scene.shows("date") else 88)
            text(d, (right, y), scene.degrees(scene.weather["temp"]) + "°", "din-bold", 20, SLOT, "rs")
            icon = weather_icon(scene.weather["icon"], 28, self.pale, (112, 84, 40))
            im.paste(icon, (right - 70, y - 22), icon)

    def numbers(self, im, d, scene, part, x, y, w, label_y):
        """Two cards with the temperature, or with the use when the temperature is switched off."""
        heat, use = scene.shows(part), getattr(scene, part + "_use")
        if scene.t >= self.hold_until.get(part, -1) or not scene.animate:  # a new one every 3 seconds, or the cards never rest
            self.held[part], self.hold_until[part] = getattr(scene, part) if heat else use, scene.t + 3
        value, both = self.held[part], 2 * w + 4
        if heat and scene.settings.get("unit") == "f":
            digits = scene.degrees(value).rjust(3)
        else:
            digits = "--" if value is None else "%2d" % round(value)
        cw, size = (w, 66) if len(digits) == 2 else ((both - 6) // 3, 54)  # Fahrenheit and 100 need three cards in the same space
        step = (both - cw) // (len(digits) - 1)
        for i, ch in enumerate(digits):
            self.flip(im, part + str(i), ch, x + i * step, y, cw, 84, size, TINT[getattr(scene, part + "_zone") if heat else 0], scene)
        text(d, (x + both + 1, label_y), "%" if not heat else scene.percent(use) if scene.shows(part + "_use") else "", "din", 17, SLOT, "rs")

    def memory(self, d, scene, left, y):
        x0, x1 = left + 18, left + 303
        text(d, (x1, y), "%d of %d GB" % (round(scene.ram_used), round(scene.ram_total)), "din", 17, SLOT, "rs")
        lit = round(24 * scene.ram)
        for i in range(24):
            x = x0 + i * (x1 - x0 + 3) / 24
            d.rounded_rectangle((x, y + 12, x + 8, y + 24), 2, fill=SLOT if i < lit else self.edge)

    def seconds(self, d, scene, left, y):
        """A thin line that fills once a minute."""
        s = scene.now.second + (scene.now.microsecond / 1e6 if scene.animate else 0)
        d.rectangle((left + 18, y, left + 303, y + 3), fill=self.edge)
        d.rectangle((left + 18, y, left + 18 + round(285 * s / 60), y + 3), fill=SLOT)
