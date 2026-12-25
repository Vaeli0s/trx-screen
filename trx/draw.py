"""Shared drawing tools for themes: fonts, smooth shapes, weather icons, pixel letters."""
import math
import os
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .places import ROOT
from .scene import is_wide, wants

W, H = 320, 480
_USER = os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Windows\Fonts")
_WIN = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
_FREE = os.path.join(ROOT, "assets", "fonts", "Urbanist.ttf")

# each entry: file, then the settings of a variable font; the first one that exists is used
FACES = {
    "medium": [(_USER + r"\Satoshi-Medium.otf", None), (_FREE, [560]), (_WIN + r"\segoeui.ttf", None)],
    "bold": [(_USER + r"\Satoshi-Bold.otf", None), (_FREE, [720]), (_WIN + r"\segoeuib.ttf", None)],
    "din": [(_WIN + r"\bahnschrift.ttf", [500, 100]), (_FREE, [600])],
    "din-bold": [(_WIN + r"\bahnschrift.ttf", [700, 88]), (_FREE, [720])],
    "mono": [(_WIN + r"\consolab.ttf", None), (_FREE, [600])],
}


if os.environ.get("TRX_FONTS") == "bundled":  # the look everyone gets, used for the pictures in the README
    FACES = {k: [f for f in v if not f[0].startswith(_USER)] for k, v in FACES.items()}


@lru_cache(maxsize=128)
def font(face, size):
    for path, axes in FACES[face]:
        try:
            f = ImageFont.truetype(path, size)
            if axes:
                f.set_variation_by_axes(axes)
            return f
        except OSError:
            continue
    return ImageFont.load_default(size)


def text(d, xy, s, face, size, fill, anchor="ls"):
    d.text(xy, s, font=font(face, size), fill=fill, anchor=anchor)


def width(s, face, size):
    return font(face, size).getlength(s)


def shorten(s, face, size, room):
    while len(s) > 3 and width(s, face, size) > room:
        s = s.rstrip("…")[:-1].rstrip() + "…"
    return s


def mix(a, b, k):
    return tuple(round(x + (y - x) * k) for x, y in zip(a, b))


@lru_cache(maxsize=64)
def round_mask(w, h, r):
    s = 4
    big = Image.new("L", (w * s, h * s), 0)
    ImageDraw.Draw(big).rounded_rectangle((0, 0, w * s - 1, h * s - 1), r * s, fill=255)
    return big.resize((w, h), Image.LANCZOS)


def spread(heights, start, end, most=36):
    """Where each block begins, so that blocks of these heights sit evenly between start and end."""
    if not heights:
        return []
    free = end - start - sum(heights)
    gap = min(most, free / (len(heights) + 1))
    y, out = start + (free - gap * (len(heights) - 1)) / 2, []
    for h in heights:
        out.append(round(y))
        y += h + gap
    return out


def clock_page(im, d, scene, box, ink, soft):
    """The time, date and weather in the middle, for a page where everything else is switched off."""
    x0, y0, x1, y1 = box
    weather, middle, blocks = scene.weather if scene.shows("weather") else None, (x0 + x1) // 2, []
    others = [18] * scene.shows("date") + [40] * bool(weather)
    size = min(150, int((x1 - x0) * 100 / width("00:00", "bold", 100)), round((y1 - y0 - sum(others) - 44 * len(others)) / .72))
    if scene.shows("time"):
        blocks.append((round(size * .72), lambda y, h: text(d, (middle, y + h), scene.clock(), "bold", size, ink, "ms")))
    if scene.shows("date"):
        blocks.append((18, lambda y, h: text(d, (middle, y + h), date_text(scene.now), "medium", 25, soft, "ms")))
    if weather:
        def draw_weather(y, h):
            line = scene.degrees(weather["temp"]) + "°"
            left = round(middle - (width(line, "bold", 42) + 62) / 2)
            icon = weather_icon(weather["icon"], 52, mix(soft, (176, 188, 203), .6))
            im.paste(icon, (left, y - 6), icon)
            text(d, (left + 62, y + h - 4), line, "bold", 42, ink)
        blocks.append((40, draw_weather))
    for (h, draw_block), y in zip(blocks, spread([h for h, _ in blocks], y0, y1)):
        draw_block(y, h)
    return bool(blocks)


def number(v):
    return "--" if v is None else str(round(v))


def date_text(now):
    return now.strftime("%A ") + str(now.day) + now.strftime(" %b")


@lru_cache(maxsize=48)
def weather_icon(kind, size=38, cloud=(176, 188, 203), moon=(112, 122, 190)):
    """Flat icons on a clear background, drawn large and scaled down so edges stay smooth."""
    n = 200
    im = Image.new("RGBA", (n, n), (*cloud, 0))
    d = ImageDraw.Draw(im)
    sun, rain = (255, 190, 70), (84, 160, 222)

    def disc(x, y, r, c):
        d.ellipse((x - r, y - r, x + r, y + r), fill=(*c, 255))

    def draw_sun(x, y, r, ray):
        for i in range(8):
            a = i * math.pi / 4
            x1, y1 = x + math.cos(a) * (r + 14), y + math.sin(a) * (r + 14)
            x2, y2 = x + math.cos(a) * (r + 14 + ray), y + math.sin(a) * (r + 14 + ray)
            d.line((x1, y1, x2, y2), fill=(*sun, 255), width=13)
            disc(x1, y1, 6, sun), disc(x2, y2, 6, sun)
        disc(x, y, r, sun)

    def draw_moon(x, y, r):
        disc(x, y, r, moon)
        d.ellipse((x - r * .35, y - r * 1.25, x + r * 1.45, y + r * .55), fill=(*moon, 0))

    def draw_cloud(dy=0):
        for x, y, r in ((62, 118, 34), (104, 92, 46), (146, 116, 36)):
            disc(x, y + dy, r, cloud)
        d.rounded_rectangle((40, 112 + dy, 170, 152 + dy), 20, fill=(*cloud, 255))

    if kind == "sun":
        draw_sun(100, 100, 42, 20)
    elif kind == "moon":
        draw_moon(96, 104, 66)
    elif kind == "partly":
        draw_sun(132, 66, 30, 14), draw_cloud(18)
    elif kind == "partly-night":
        draw_moon(138, 56, 52), draw_cloud(24)
    else:
        draw_cloud(0 if kind == "cloud" else -28)
        if kind == "rain":
            for x in (66, 106, 146):
                d.line((x, 146, x - 14, 182), fill=(*rain, 255), width=13)
        elif kind == "snow":
            for x, y in ((64, 152), (106, 162), (148, 152), (84, 184), (128, 184)):
                disc(x, y, 9, rain)
        elif kind == "fog":
            for y in (146, 172):
                d.rounded_rectangle((44, y, 166, y + 12), 6, fill=(*cloud, 255))
        elif kind == "storm":
            d.polygon(((108, 128), (76, 168), (100, 168), (88, 198), (130, 154), (106, 154)), fill=(*sun, 255))
    return im.resize((size, size), Image.LANCZOS)


# --- pixel art -----------------------------------------------------------------------
# Pixel themes draw on an 80 x 120 grid, or 120 x 80 when the screen lies on its side.
# Every cell becomes 4 x 4 real pixels.

SMALL = {c: rows.split() for c, rows in {
    "A": "010 101 111 101 101", "B": "110 101 110 101 110", "C": "011 100 100 100 011", "D": "110 101 101 101 110",
    "E": "111 100 110 100 111", "F": "111 100 110 100 100", "G": "011 100 101 101 011", "H": "101 101 111 101 101",
    "I": "111 010 010 010 111", "J": "001 001 001 101 010", "K": "101 101 110 101 101", "L": "100 100 100 100 111",
    "M": "101 111 111 101 101", "N": "110 101 101 101 101", "O": "010 101 101 101 010", "P": "110 101 110 100 100",
    "Q": "010 101 101 110 011", "R": "110 101 110 101 101", "S": "011 100 010 001 110", "T": "111 010 010 010 010",
    "U": "101 101 101 101 111", "V": "101 101 101 101 010", "W": "101 101 111 111 101", "X": "101 101 010 101 101",
    "Y": "101 101 010 010 010", "Z": "111 001 010 100 111", "0": "111 101 101 101 111", "1": "010 110 010 010 111",
    "2": "111 001 111 100 111", "3": "111 001 011 001 111", "4": "101 101 111 001 001", "5": "111 100 111 001 111",
    "6": "111 100 111 101 111", "7": "111 001 001 010 010", "8": "111 101 111 101 111", "9": "111 101 111 001 111",
    "/": "001 001 010 100 100", "-": "000 000 111 000 000", "%": "101 001 010 100 101", "°": "11 11 00 00 00",
    ":": "0 1 0 1 0", ".": "0 0 0 0 1", " ": "00 00 00 00 00"}.items()}

LARGE = {c: rows.split() for c, rows in {
    "0": "01110 11011 11011 11011 11011 11011 01110", "1": "00110 01110 00110 00110 00110 00110 01111",
    "2": "01110 11011 00011 00110 01100 11000 11111", "3": "11110 00011 00011 01110 00011 00011 11110",
    "4": "00110 01110 11010 11010 11111 00010 00010", "5": "11111 11000 11110 00011 00011 11011 01110",
    "6": "01110 11000 11000 11110 11011 11011 01110", "7": "11111 00011 00110 00110 01100 01100 01100",
    "8": "01110 11011 11011 01110 11011 11011 01110", "9": "01110 11011 11011 01111 00011 00011 01110",
    "-": "00000 00000 00000 11111 00000 00000 00000", ":": "00 11 11 00 11 11 00", "°": "111 101 111 000 000 000 000",
    " ": "000 000 000 000 000 000 000"}.items()}


def pixel_width(s, table=SMALL, scale=1):
    return (sum(len(table[c][0]) + 1 for c in s if c in table) - 1) * scale


def pixel_text(grid, x, y, s, colour, table=SMALL, scale=1, align="left"):
    """Write on a numpy (rows, columns, 3) grid. Letters that are not in the table are skipped."""
    w = pixel_width(s, table, scale)
    x -= w if align == "right" else w // 2 if align == "centre" else 0
    for c in s:
        rows = table.get(c)
        if rows is None:
            continue
        for j, row in enumerate(rows):
            for i, bit in enumerate(row):
                if bit == "1":
                    y0, x0 = y + j * scale, x + i * scale
                    if y0 >= 0 and x0 >= 0:
                        grid[y0:y0 + scale, x0:x0 + scale] = colour
        x += (len(rows[0]) + 1) * scale


def pixel_room(settings):
    """How many rows pixel_stats needs with what people want to see: 0 when that is nothing."""
    pairs = [(wants(settings, p + "_use"), wants(settings, p)) for p in ("cpu", "gpu")]
    if not wants(settings, "ram") and not any(map(any, pairs)):
        return 0
    small = any(map(all, pairs)) or not any(map(any, pairs))
    return (11 if small else 7) if is_wide(settings) else 20 if small else 13


def pixel_stats(grid, y, scene, label, colours):
    """Processor, graphics and memory next to each other, from row y. Only what people want to see."""
    groups = []  # name, large number and its sign, the small number, heat
    for part, use, heat in scene.groups():
        busy = scene.percent(getattr(scene, part + "_use"))
        if heat:
            groups.append((part.upper(), scene.degrees(getattr(scene, part)), "°", busy if use else "", getattr(scene, part + "_zone")))
        else:
            groups.append((part.upper(), busy.rstrip("%"), "%", "", 0))
    small = any(g[3] for g in groups) or not groups
    if scene.shows("ram"):
        used = round(scene.ram_used)
        groups.append(("RAM", str(min(99, round(100 * scene.ram))), "%", "%dG" % used + "B" * (used < 100 or not scene.wide) if small else "", 0))
    middles = {(3, False): (14, 40, 66), (2, False): (24, 56), (1, False): (40,), (3, True): (22, 62, 101), (2, True): (38, 82), (1, True): (60,)}
    for (name, large, sign, line, zone), x in zip(groups, middles.get((len(groups), scene.wide), ())):
        digits = pixel_width(large, LARGE)
        if scene.wide:
            x -= 19
            pixel_text(grid, x, y if line else y + small * 2 + 1, name, label), pixel_text(grid, x, y + 6, line, colours[0])
            x, y1 = x + (17 if line or not small else 15) + (sign == "%" and name == "RAM"), y + 2 * small
        else:
            y1 = y + 6
            pixel_text(grid, x, y, name, label, align="centre"), pixel_text(grid, x, y + 15, line, colours[0], align="centre")
            x -= digits // 2 if sign == "°" else (digits + 4) // 2  # the ° hangs outside, the % does not
        pixel_text(grid, x, y1, large, colours[zone], LARGE)
        if sign == "°":
            pixel_text(grid, x + digits + 1, y1, sign, colours[zone], LARGE)
        else:
            pixel_text(grid, x + digits + 1, y1 + 2, sign, colours[zone])


def sprite(rows, colours):
    """Turn lines of letters into (pixels, where to draw). Dots are see-through."""
    h, w = len(rows), max(map(len, rows))
    px, on = np.zeros((h, w, 3), np.uint8), np.zeros((h, w), bool)
    for y, row in enumerate(rows):
        for x, c in enumerate(row):
            if c in colours:
                px[y, x], on[y, x] = colours[c], True
    return px, on


def stamp(grid, spr, x, y):
    px, on = spr
    h, w = on.shape
    x0, y0, x1, y1 = max(0, x), max(0, y), min(grid.shape[1], x + w), min(grid.shape[0], y + h)
    if x0 >= x1 or y0 >= y1:
        return
    cut = (slice(y0 - y, y1 - y), slice(x0 - x, x1 - x))
    grid[y0:y1, x0:x1][on[cut]] = px[cut][on[cut]]


def enlarge(grid, scale=4):
    return Image.fromarray(grid.repeat(scale, 0).repeat(scale, 1))
