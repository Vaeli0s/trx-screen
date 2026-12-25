"""All the readings on one white panel. The processor has one lit column for each of its threads, like the meters of a hi-fi."""
import math

from PIL import Image, ImageDraw

from trx.draw import H, W, text, weather_icon, width

# the panel, writing, quieter writing, dark segments, lit segments for the processor and for the rest, warm and hot
PANELS = {
    "white": ((250, 251, 252), (22, 27, 38), (92, 101, 117), (226, 231, 238), (38, 96, 224), (12, 156, 122), (184, 96, 0), (208, 40, 36)),
    "black": ((17, 19, 23), (244, 243, 238), (152, 156, 165), (42, 46, 54), (176, 230, 72), (84, 202, 232), (255, 190, 84), (255, 112, 92)),
    "sand": ((242, 232, 212), (50, 39, 28), (118, 100, 78), (224, 210, 184), (18, 112, 108), (186, 104, 28), (170, 84, 0), (200, 40, 32)),
    "pink": ((253, 230, 232), (66, 22, 44), (140, 86, 106), (244, 206, 212), (190, 34, 98), (92, 84, 190), (176, 88, 0), (204, 32, 28))}
STEP = 8  # segments sit on the 8 x 8 grid of the screen, so little has to be sent


class Theme:
    name = "Stats"
    colours = {k: (k.capitalize(), v[0]) for k, v in PANELS.items()}

    def __init__(self, settings):
        self.panel = PANELS[settings.get("colour") or "white"]
        self.level, self.peak = [], []

    def fps(self, scene):
        return 6

    def draw(self, scene):
        PAPER, INK, SOFT, DARK, FIRST, SECOND, _, _ = self.panel
        im = Image.new("RGB", (W, H), PAPER)
        d = ImageDraw.Draw(im)
        self.top(im, d, scene, 304)
        d.rectangle((16, 64, 303, 65), fill=DARK)
        self.part(d, scene, "cpu", "Processor", 16, 304, 92)
        self.columns(d, scene, 16, 160, 288, 9)
        d.rectangle((16, 248, 303, 249), fill=DARK)
        self.part(d, scene, "gpu", "Graphics", 16, 304, 276)
        self.meter(d, 16, 344, 288, scene.soft("gpu_use") / 100, SECOND)
        self.memory(d, scene, 16, 304, 384, 432)
        return im

    def draw_wide(self, scene):
        PAPER, INK, SOFT, DARK, FIRST, SECOND, _, _ = self.panel
        im = Image.new("RGB", (H, W), PAPER)
        d = ImageDraw.Draw(im)
        self.top(im, d, scene, 464)
        d.rectangle((16, 64, 463, 65), fill=DARK)
        self.part(d, scene, "cpu", "Processor", 16, 224, 92)
        self.columns(d, scene, 16, 160, 208, 18)
        self.part(d, scene, "gpu", "Graphics", 256, 464, 92)
        self.meter(d, 256, 160, 208, scene.soft("gpu_use") / 100, SECOND)
        self.memory(d, scene, 256, 464, 208, 264)
        return im

    def top(self, im, d, scene, right):
        _, INK, SOFT, *_ = self.panel
        text(d, (15, 49), scene.clock(), "din-bold", 48, INK)
        text(d, (right, 28), scene.now.strftime("%a ") + str(scene.now.day) + scene.now.strftime(" %b"), "medium", 17, SOFT, "rs")
        if scene.weather:
            line = scene.degrees(scene.weather["temp"]) + "°"
            text(d, (right, 50), line, "medium", 17, SOFT, "rs")
            icon = weather_icon(scene.weather["icon"], 24)
            im.paste(icon, (round(right - width(line, "medium", 17)) - 30, 32), icon)

    def part(self, d, scene, part, name, left, right, y):
        """Name, speed and power, then use and temperature as large as they fit."""
        _, INK, SOFT, _, _, _, WARM, HOT = self.panel
        temp, ghz, watts = getattr(scene, part), getattr(scene, part + "_ghz"), getattr(scene, part + "_power")
        text(d, (left, y), name, "bold", 17, INK)
        more = ([] if ghz is None else ["%.1f GHz" % ghz]) + ([] if watts is None else ["%d W" % round(watts)])
        text(d, (right, y), "   ".join(more), "medium", 17, SOFT, "rs")
        size = 60 if right - left > 250 else 54
        text(d, (left - 1, y + 56), scene.percent(getattr(scene, part + "_use")), "din-bold", size, INK)
        text(d, (right, y + 56), scene.degrees(temp) + ("" if temp is None else "°"), "din-bold", size, (INK, WARM, HOT)[getattr(scene, part + "_zone")], "rs")

    def columns(self, d, scene, x, y, wide, tall):
        """How busy every thread is, with a mark that falls slowly from the last peak."""
        now = scene.cores or [scene.soft("cpu_use")] * 16
        side = math.ceil(len(now) / 32)  # large processors: neighbours share a column
        now = [sum(now[i:i + side]) / len(now[i:i + side]) for i in range(0, len(now), side)]
        if len(self.level) != len(now) or not scene.dt:
            self.level, self.peak = now, now
        else:
            k = 1 - math.exp(-scene.dt * 5)
            self.level = [a + (b - a) * k for a, b in zip(self.level, now)]
            self.peak = [max(a, b - 30 * scene.dt) for a, b in zip(self.level, self.peak)]
        _, _, _, DARK, FIRST, *_ = self.panel
        for i, (level, peak) in enumerate(zip(self.level, self.peak)):
            x0, x1 = x + round(i * wide / len(now)), x + round((i + 1) * wide / len(now)) - 3
            lit, mark = max(1, round(level / 100 * tall)), round(peak / 100 * tall)
            for n in range(1, tall + 1):
                bottom = y + (tall - n) * STEP
                d.rectangle((x0, bottom, x1, bottom + STEP - 3), fill=FIRST if n <= lit or n == mark else DARK)

    def meter(self, d, x, y, wide, share, colour):
        cells = wide // STEP
        lit = max(1 if share > 0 else 0, round(cells * share))
        for i in range(cells):
            d.rectangle((x + i * STEP, y, x + i * STEP + STEP - 3, y + 7), fill=colour if i < lit else self.panel[3])

    def memory(self, d, scene, left, right, y, y2):
        """Video memory, when the graphics card tells it, and memory, each with its own meter."""
        _, INK, SOFT, _, _, SECOND, *_ = self.panel
        rows = [("Memory", "%d of %d GB" % (round(scene.ram_used), round(scene.ram_total)), scene.soft("ram"))]
        if scene.gpu_mem is not None:
            rows.insert(0, ("Video memory" if right - left > 250 else "Video RAM", "%.1f of %d GB" % (scene.gpu_mem_used, round(scene.gpu_mem_total)), scene.soft("gpu_mem")))
        for at, (name, value, share) in zip((y, y2), rows):
            text(d, (left, at), name, "bold", 17, INK)
            text(d, (right, at), value, "medium", 17, SOFT, "rs")
            self.meter(d, left, at + 8, right - left, share, SECOND)
