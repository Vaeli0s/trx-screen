"""White page: two tubes fill up as the processor and graphics card heat up."""
import numpy as np
from PIL import Image, ImageDraw

from trx.draw import H, W, clock_page, date_text, round_mask, shorten, spread, text, weather_icon, width

PAPER, TUBE, INK, SOFT = (252, 253, 254), (233, 237, 242), (22, 27, 38), (92, 101, 117)
COOL = {"sky": (132, 206, 240), "mint": (134, 217, 184), "lilac": (190, 178, 242), "rose": (246, 178, 196), "silver": (190, 200, 212)}
WARM, HOT = (255, 194, 92), (255, 122, 104)
T_MIN, T_MAX = 25, 110  # 110 keeps the level below the title even when very hot


class Theme:
    name = "Tubes"
    parts = ("time", "date", "weather", "cpu_use", "cpu", "gpu_use", "gpu", "ram")
    colours = {k: (k.capitalize(), v) for k, v in COOL.items()}

    def __init__(self, settings):
        self.cool = COOL[settings.get("colour") or "sky"]
        self.phase = [0.0, 1.7]

    def fps(self, scene):
        return 12

    def draw(self, scene):
        im = Image.new("RGB", (W, H), PAPER)
        d = ImageDraw.Draw(im)
        groups, ram = scene.groups(), scene.shows("ram")
        if groups:
            top, bottom = self.header(im, d, scene), 376 if ram else 460
            wide = 134 if len(groups) == 2 else 280
            for i, group in enumerate(groups):
                self.tube(im, d, (20 + 146 * i, top, wide, bottom - top), scene, group, 256)
        else:
            clock = clock_page(im, d, scene, (20, 20, 300, 390 if ram else 460), INK, SOFT)
        if ram:
            self.memory(im, d, 20, 434 if groups or clock else 236, 280, scene)
        return im

    def header(self, im, d, scene):
        """Time, date and weather above the tubes. Returns where the tubes can begin."""
        weather, time, date = scene.weather if scene.shows("weather") else None, scene.shows("time"), scene.shows("date")
        if not weather and not (time and date):  # one line is enough
            if time:
                text(d, (20, 70), scene.clock(), "bold", 58, INK)
            elif date:
                text(d, (22, 46), date_text(scene.now), "bold", 22, INK)
            return 98 if time else 72 if date else 20
        if time:
            text(d, (20, 70), scene.clock(), "bold", 58, INK)
        if date:
            line, size = date_text(scene.now), 20
            while weather and not time and width(line, "bold", size) + width(scene.degrees(weather["temp"]) + "°", "bold", 30) > 216:
                size -= 1
            text(d, (22, 98 if time else 62), line, *(("medium", 17, SOFT) if time else ("bold", size, INK)))
        if weather:
            self.weather(im, d, scene, 300 if time or date else None, 62)
        return 120

    @staticmethod
    def weather(im, d, scene, right, y, room=112):
        """Icon, temperature and city, against the right side or, without one, from the left."""
        t, city = scene.degrees(scene.weather["temp"]) + "°", shorten(scene.settings["city"], "medium", 17, room)
        icon = weather_icon(scene.weather["icon"])
        if right:
            text(d, (right, y), t, "bold", 30, INK, "rs")
            im.paste(icon, (right - int(width(t, "bold", 30)) - 44, y - 30), icon)
            text(d, (right, y + 36), city, "medium", 17, SOFT, "rs")
        else:
            im.paste(icon, (20, y - 30), icon)
            text(d, (66, y), t, "bold", 30, INK)
            text(d, (22, y + 31), city, "medium", 17, SOFT)

    def draw_wide(self, scene):
        im = Image.new("RGB", (H, W), PAPER)
        d = ImageDraw.Draw(im)
        groups, ram = scene.groups(), scene.shows("ram")
        if not groups:
            clock = clock_page(im, d, scene, (20, 14, 460, 236 if ram else 306), INK, SOFT)
            if ram:
                self.memory(im, d, 100, 276 if clock else 156, 280, scene)
            return im
        left = [("time", 45), ("date", 14), ("weather", 62), ("ram", 50)]
        left = [(k, h) for k, h in left if scene.shows(k) and (k != "weather" or scene.weather)]
        for (k, h), y in zip(left, spread([h for _, h in left], 14, 312, 40)):
            if k == "time":
                text(d, (18, y + h), scene.clock(), "bold", 62, INK)
            elif k == "date":
                text(d, (22, y + h), date_text(scene.now), "medium", 17, SOFT)
            elif k == "weather":
                self.weather(im, d, scene, None, y + 30, 170)
            else:
                self.memory(im, d, 20, y + h - 18, 176, scene)
        x0 = 218 if left else 20
        wide = (460 - x0 - 12 * (len(groups) - 1)) // len(groups)
        for i, group in enumerate(groups):
            self.tube(im, d, (x0 + (wide + 12) * i, 20, wide, 280), scene, group, 280)
        return im

    def memory(self, im, d, x, y, w, scene):
        text(d, (x + 2, y - 16), "Memory", "bold", 17, INK)
        value = "%d of %d GB" % (round(scene.ram_used), round(scene.ram_total))
        if width("Memory", "bold", 17) + width(value, "medium", 17) > w - 16:
            value = scene.percent(100 * scene.ram)
        text(d, (x + w - 2, y - 16), value, "medium", 17, SOFT, "rs")
        bar, fill = Image.new("RGB", (w, 18), TUBE), max(18, round(w * scene.soft("ram")))
        bar.paste(Image.new("RGB", (fill, 18), HOT if scene.ram > .92 else self.cool), (0, 0), round_mask(fill, 18, 9))
        im.paste(bar, (x, y), round_mask(w, 18, 9))

    def tube(self, im, d, box, scene, group, usual):
        """One tube of water: as high as the temperature, or as the use when the temperature is switched off."""
        x, y, TW, TH = box
        part, _, heat = group
        n, title = ("cpu", "gpu").index(part), {"cpu": "Processor", "gpu": "Graphics"}[part]
        xs, use = np.arange(TW) * 2 * np.pi / TW, getattr(scene, part + "_use")
        value, busy = getattr(scene, part) if heat else use, scene.soft(part + "_use") / 100
        body = np.empty((TH, TW, 3), np.float32)
        body[:] = TUBE
        if value is not None:
            level = max(0.0, min(1.0, (scene.soft(part) - T_MIN) / (T_MAX - T_MIN))) if heat else .05 + .75 * busy
            self.phase[n] += scene.dt * (1.6 + 3.2 * busy)  # busier means livelier water
            size = 1.5 + 4.5 * busy
            colour = np.array((self.cool, WARM, HOT)[getattr(scene, part + "_zone") if heat else 0], np.float32)
            rows = np.arange(TH)[:, None]
            for shift, tint in ((2.4, .5), (0.0, 1.0)):  # a pale wave behind, the full colour in front
                top = TH * (1 - level) + size * np.sin(xs * (1 if tint == 1 else 1.5) + self.phase[n] * (1 if tint == 1 else -.8) + shift) - (3 if tint < 1 else 0)
                cover = np.clip(rows - top[None, :] + .5, 0, 1)[..., None]
                body += (np.array(TUBE, np.float32) * (1 - tint) + colour * tint - body) * cover
        im.paste(Image.fromarray(body.round().astype(np.uint8)), (x, y), round_mask(TW, TH, 38))
        cx, middle = x + TW // 2, y + 76 + (TH - usual) // 2
        text(d, (cx, y + 38), title, "bold", 17, INK, "ms")
        if value is None:
            text(d, (cx, middle + 58), "No reading", "bold", 18, INK, "ms")
        else:
            num, sign = (scene.degrees(value), "°") if heat else (str(round(use)), "%")
            big = 120 if TW > 200 else 76 if TW > 130 else 66
            small = round(34 * max(1, big / 76))
            while width(num, "bold", big) + (2 if heat else 1) * width(sign, "medium", small) > TW - 8:  # three digits must fit in the tube
                big -= 2
            cx -= 7 * (len(num) > 2) if heat else width(sign, "medium", small) / 2  # room for the sign
            base = middle + 76 + (big - 76) // 2 * (TW > 200)
            text(d, (cx, base), num, "bold", big, INK, "ms")
            text(d, (cx + width(num, "bold", big) / 2 + 1, base - big // 2 + (10 if heat else big // 2)), sign, "medium", small, INK)
        if heat and scene.shows(part + "_use"):
            text(d, (x + TW // 2, y + TH - 24), "–" if use is None else "%d%% busy" % round(use), "bold", 16, INK, "ms")
