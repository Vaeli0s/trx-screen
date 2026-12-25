"""White page: two tubes fill up as the processor and graphics card heat up."""
import numpy as np
from PIL import Image, ImageDraw

from trx.draw import H, W, date_text, round_mask, shorten, text, weather_icon, width

PAPER, TUBE, INK, SOFT = (252, 253, 254), (233, 237, 242), (22, 27, 38), (92, 101, 117)
COOL = {"sky": (132, 206, 240), "mint": (134, 217, 184), "lilac": (190, 178, 242), "rose": (246, 178, 196), "silver": (190, 200, 212)}
WARM, HOT = (255, 194, 92), (255, 122, 104)
T_MIN, T_MAX = 25, 110  # 110 keeps the level below the title even when very hot


class Theme:
    name = "Tubes"
    colours = {k: (k.capitalize(), v) for k, v in COOL.items()}

    def __init__(self, settings):
        self.cool = COOL[settings.get("colour") or "sky"]
        self.phase = [0.0, 1.7]

    def fps(self, scene):
        return 12

    def draw(self, scene):
        im = Image.new("RGB", (W, H), PAPER)
        d = ImageDraw.Draw(im)
        text(d, (20, 70), scene.clock(), "bold", 58, INK)
        text(d, (22, 98), date_text(scene.now), "medium", 17, SOFT)
        if scene.weather:
            t = scene.degrees(scene.weather["temp"]) + "°"
            text(d, (300, 62), t, "bold", 30, INK, "rs")
            icon = weather_icon(scene.weather["icon"])
            im.paste(icon, (300 - int(width(t, "bold", 30)) - 44, 32), icon)
            text(d, (300, 98), shorten(scene.settings["city"], "medium", 17, 112), "medium", 17, SOFT, "rs")
        self.tube(im, d, (20, 120, 134, 256), 0, "Processor", scene, "cpu")
        self.tube(im, d, (166, 120, 134, 256), 1, "Graphics", scene, "gpu")
        text(d, (22, 418), "Memory", "bold", 17, INK)
        text(d, (298, 418), "%d of %d GB" % (round(scene.ram_used), round(scene.ram_total)), "medium", 17, SOFT, "rs")
        self.memory(im, 20, 434, 280, scene)
        return im

    def draw_wide(self, scene):
        im = Image.new("RGB", (H, W), PAPER)
        d = ImageDraw.Draw(im)
        text(d, (18, 72), scene.clock(), "bold", 62, INK)
        text(d, (22, 101), date_text(scene.now), "medium", 17, SOFT)
        if scene.weather:
            icon = weather_icon(scene.weather["icon"])
            im.paste(icon, (20, 143), icon)
            text(d, (66, 173), scene.degrees(scene.weather["temp"]) + "°", "bold", 30, INK)
            text(d, (22, 204), shorten(scene.settings["city"], "medium", 17, 170), "medium", 17, SOFT)
        text(d, (22, 268), "Memory", "bold", 17, INK)
        text(d, (194, 268), "%d of %d GB" % (round(scene.ram_used), round(scene.ram_total)), "medium", 17, SOFT, "rs")
        self.memory(im, 20, 282, 176, scene)
        self.tube(im, d, (218, 20, 115, 280), 0, "Processor", scene, "cpu")
        self.tube(im, d, (345, 20, 115, 280), 1, "Graphics", scene, "gpu")
        return im

    def memory(self, im, x, y, w, scene):
        bar, fill = Image.new("RGB", (w, 18), TUBE), max(18, round(w * scene.soft("ram")))
        bar.paste(Image.new("RGB", (fill, 18), HOT if scene.ram > .92 else self.cool), (0, 0), round_mask(fill, 18, 9))
        im.paste(bar, (x, y), round_mask(w, 18, 9))

    def tube(self, im, d, box, n, title, scene, part):
        x, y, TW, TH = box
        xs, temp, use = np.arange(TW) * 2 * np.pi / TW, getattr(scene, part), getattr(scene, part + "_use")
        body = np.empty((TH, TW, 3), np.float32)
        body[:] = TUBE
        if temp is not None:
            level = max(0.0, min(1.0, (scene.soft(part) - T_MIN) / (T_MAX - T_MIN)))
            busy = scene.soft(part + "_use") / 100
            self.phase[n] += scene.dt * (1.6 + 3.2 * busy)  # busier means livelier water
            size = 1.5 + 4.5 * busy
            colour = np.array((self.cool, WARM, HOT)[getattr(scene, part + "_zone")], np.float32)
            rows = np.arange(TH)[:, None]
            for shift, tint in ((2.4, .5), (0.0, 1.0)):  # a pale wave behind, the full colour in front
                top = TH * (1 - level) + size * np.sin(xs * (1 if tint == 1 else 1.5) + self.phase[n] * (1 if tint == 1 else -.8) + shift) - (3 if tint < 1 else 0)
                cover = np.clip(rows - top[None, :] + .5, 0, 1)[..., None]
                body += (np.array(TUBE, np.float32) * (1 - tint) + colour * tint - body) * cover
        im.paste(Image.fromarray(body.round().astype(np.uint8)), (x, y), round_mask(TW, TH, 38))
        cx = x + TW // 2
        text(d, (cx, y + 38), title, "bold", 17, INK, "ms")
        if temp is None:
            text(d, (cx, y + 134), "No reading", "bold", 18, INK, "ms")
        else:
            num = scene.degrees(temp)
            big = (76 if TW > 130 else 66) if len(num) < 3 else 60 if TW > 130 else 50  # three digits must fit in the tube
            cx -= 7 * (len(num) > 2)  # room for the degree sign
            text(d, (cx, y + 76 + big), num, "bold", big, INK, "ms")
            text(d, (cx + width(num, "bold", big) / 2 + 1, y + 86 + big // 2), "°", "medium", 34, INK)
        text(d, (x + TW // 2, y + TH - 24), "–" if use is None else "%d%% busy" % round(use), "bold", 16, INK, "ms")
