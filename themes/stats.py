"""All the readings on one white panel. The processor has one lit column for each of its threads, like the meters of a hi-fi."""
import math

from PIL import Image, ImageDraw

from trx.draw import H, W, clock_page, date_text, text, weather_icon, width

# the panel, writing, quieter writing, dark segments, lit segments for the processor and for the rest, warm and hot
PANELS = {
    "white": ((250, 251, 252), (22, 27, 38), (92, 101, 117), (226, 231, 238), (38, 96, 224), (12, 156, 122), (184, 96, 0), (208, 40, 36)),
    "black": ((17, 19, 23), (244, 243, 238), (152, 156, 165), (42, 46, 54), (176, 230, 72), (84, 202, 232), (255, 190, 84), (255, 112, 92)),
    "sand": ((242, 232, 212), (50, 39, 28), (118, 100, 78), (224, 210, 184), (18, 112, 108), (186, 104, 28), (170, 84, 0), (200, 40, 32)),
    "pink": ((253, 230, 232), (66, 22, 44), (140, 86, 106), (244, 206, 212), (190, 34, 98), (92, 84, 190), (176, 88, 0), (204, 32, 28))}
STEP = 8  # segments sit on the 8 x 8 grid of the screen, so little has to be sent


class Theme:
    name = "Stats"
    parts = ("time", "date", "weather", "cpu_use", "cpu", "cores", "gpu_use", "gpu", "speed", "power", "gpu_mem", "ram")
    colours = {k: (k.capitalize(), v[0]) for k, v in PANELS.items()}

    def __init__(self, settings):
        self.panel = PANELS[settings.get("colour") or "white"]
        self.level, self.peak = [], []

    def fps(self, scene):
        return 6

    def draw(self, scene):
        return self.page(scene, W, H)

    def draw_wide(self, scene):
        return self.page(scene, H, W)

    def page(self, scene, wide, tall):
        PAPER, INK, SOFT, *_ = self.panel
        im = Image.new("RGB", (wide, tall), PAPER)
        d = ImageDraw.Draw(im)
        more = scene.shows("speed") or scene.shows("power")
        first = ["cpu"] if scene.groups()[:1] and scene.groups()[0][0] == "cpu" or scene.shows("cores") or more else []
        rest = ["gpu"] if any(g[0] == "gpu" for g in scene.groups()) or more else []
        memory = [k for k in ("gpu_mem", "ram") if scene.shows(k) and (k == "ram" or scene.gpu_mem is not None)]
        if not first and not rest:
            clock = clock_page(im, d, scene, (16, 16, wide - 16, tall - 16 - 56 * len(memory)), INK, SOFT)
            self.stack(d, scene, 16, wide - 16, tall - 16 - 56 * len(memory) if clock else 8, tall - 8, memory)
            return im
        top = self.top(im, d, scene, wide - 16)
        if wide < 400:
            self.stack(d, scene, 16, wide - 16, top, tall - 24, first + rest + memory)
        elif first and rest + memory:
            halves = (16, 224, first), (256, 464, rest + memory)
            plans = [self.plan(scene, r - l, top, tall, b) for l, r, b in halves]
            both = min(p[0] for p in plans), min(p[1] for p in plans)  # the same height and size on both sides
            for left, right, blocks in halves:
                self.stack(d, scene, left, right, top, tall, blocks, both)
        else:
            self.stack(d, scene, 16, 464, top, tall, first + rest + memory)
        return im

    def top(self, im, d, scene, right):
        """Time, date and weather, with a thin line under them. Returns where the rest can begin."""
        _, INK, SOFT, DARK, *_ = self.panel
        time, date, weather = scene.shows("time"), scene.shows("date"), scene.weather if scene.shows("weather") else None
        if not (time or date or weather):
            return 0
        if time:
            text(d, (15, 49), scene.clock(), "din-bold", 48, INK)
        elif date:
            text(d, (16, 42), date_text(scene.now), "bold", 21, INK)
        if time and date:
            text(d, (right, 28 if weather else 40), scene.now.strftime("%a ") + str(scene.now.day) + scene.now.strftime(" %b"), "medium", 17, SOFT, "rs")
        if weather:
            line, y, size = scene.degrees(weather["temp"]) + "°", 50 if time and date else 42, 17 if time and date else 24
            at = right if time or date else round(54 + width(line, "medium", size))
            text(d, (at, y), line, "medium", size, SOFT, "rs")
            icon = weather_icon(weather["icon"], size + 7)
            im.paste(icon, (round(at - width(line, "medium", size)) - size - 13, y - size - 1), icon)
        d.rectangle((16, 64, right - 1, 65), fill=DARK)
        return 64

    @staticmethod
    def tall(scene, b, big):
        """How many rows a block needs, with numbers of this size."""
        if b not in ("cpu", "gpu"):
            return 48
        last = (16 if scene.shows("gpu_use") else 8) if b == "gpu" else 88 if scene.shows("cores") else 8
        return 40 + big * (scene.shows(b) or scene.shows(b + "_use")) + last

    def plan(self, scene, room, y0, y1, blocks):
        """(y, size of the numbers, room between the blocks, rows of the columns). Free room goes to the columns, or else around the blocks."""
        big, both = 56, any(scene.shows(b) and scene.shows(b + "_use") for b in blocks if b in ("cpu", "gpu"))
        if (room > 400 or not both) and sum(self.tall(scene, b, 88) for b in blocks) <= y1 - y0:
            big = 88
        free = max(0, y1 - y0 - sum(self.tall(scene, b, big) for b in blocks))
        if "cpu" in blocks and scene.shows("cores"):
            return y0, big, 0, 9 + free // STEP
        gap = min(40, free // (len(blocks) + (y0 == 0)) // STEP * STEP) if blocks else 0
        return y0 + (free - gap * (len(blocks) - 1)) // 2 // STEP * STEP, big, gap, 9

    def stack(self, d, scene, left, right, y0, y1, blocks, both=None):
        """Put the blocks under each other between y0 and y1."""
        room, cores = right - left, scene.shows("cores")
        numbers = {b: scene.shows(b + "_use") + scene.shows(b) for b in blocks if b in ("cpu", "gpu")}
        y, big, gap, rows = self.plan(scene, room, y0, y1, blocks)
        if both:
            y, big = both
            free = y1 - 8 - y - sum(self.tall(scene, b, big) for b in blocks)
            gap, rows = max(0, min(40, free // max(1, len(blocks) - 1))), 9 + ((free + 8) // STEP if rows > 9 else 0)
        for i, b in enumerate(blocks):
            if b in numbers:
                if i and blocks[i - 1] in numbers:
                    d.rectangle((left, y - gap // 2, right - 1, y - gap // 2 + 1), fill=self.panel[3])
                self.part(d, scene, b, left, right, y + 28, big)
                after = y + 40 + big * (numbers[b] > 0)
                if b == "cpu" and cores:
                    self.columns(d, scene, left, after, room, rows)
                elif b == "gpu" and scene.shows("gpu_use"):
                    self.meter(d, left, after, room, scene.soft("gpu_use") / 100, self.panel[5])
            else:
                self.memory(d, scene, b, left, right, y + 24)
            y += self.tall(scene, b, big) + (rows - 9) * STEP * (b == "cpu") + gap

    def part(self, d, scene, part, left, right, y, big):
        """Name, speed and power, then use and temperature."""
        _, INK, SOFT, _, _, _, WARM, HOT = self.panel
        temp, ghz, watts, use, heat = (getattr(scene, part + k) for k in ("", "_ghz", "_power", "_use", "_zone"))
        text(d, (left, y), {"cpu": "Processor", "gpu": "Graphics"}[part], "bold", 17, INK)
        more = (["%.1f GHz" % ghz] if ghz is not None and scene.shows("speed") else []) + (["%d W" % round(watts)] if watts is not None and scene.shows("power") else [])
        line = next((s.join(more) for s in ("   ", "  ") if width(s.join(more), "medium", 17) < right - left - 84), " ".join(more))
        text(d, (right, y), line, "medium", 17, SOFT, "rs")
        size = 100 if big > 56 else 60 if right - left > 250 else 54
        y += 56 if big == 56 else 86
        if scene.shows(part + "_use"):
            text(d, (left - 1, y), scene.percent(use), "din-bold", size, INK)
        if scene.shows(part):
            line, colour = scene.degrees(temp) + ("" if temp is None else "°"), (INK, WARM, HOT)[heat]
            text(d, (right if scene.shows(part + "_use") else left - 1, y), line, "din-bold", size, colour, "rs" if scene.shows(part + "_use") else "ls")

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

    def memory(self, d, scene, kind, left, right, y):
        """Memory or video memory, each with its own meter."""
        _, INK, SOFT, _, _, SECOND, *_ = self.panel
        if kind == "ram":
            name, value = "Memory", "%d of %d GB" % (round(scene.ram_used), round(scene.ram_total))
        else:
            name, value = "Video memory" if right - left > 250 else "Video RAM", "%.1f of %d GB" % (scene.gpu_mem_used, round(scene.gpu_mem_total))
        text(d, (left, y), name, "bold", 17, INK)
        text(d, (right, y), value, "medium", 17, SOFT, "rs")
        self.meter(d, left, y + 8, right - left, scene.soft(kind), SECOND)
