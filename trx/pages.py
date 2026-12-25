"""The page people put together themselves: which pieces, where, how large and in which colour."""
import copy
import io
import os
import re
import zlib

from PIL import Image, UnidentifiedImageError

from .places import PICTURES

KINDS = {"time": "Time", "date": "Date", "weather": "Weather", "city": "City", "text": "Text",
         "cpu": "Processor heat", "gpu": "Graphics heat", "cpu_use": "Processor use", "gpu_use": "Graphics use", "ram": "Memory",
         "cpu_ghz": "Processor speed", "gpu_ghz": "Graphics speed", "cpu_power": "Processor power", "gpu_power": "Graphics power",
         "gpu_mem": "Video memory", "gpu_fan": "Graphics fan"}
READINGS = ("cpu", "gpu", "cpu_use", "gpu_use", "ram", "gpu_mem", "gpu_fan")  # these can be a ring or a bar too
LOOKS = {"number": (12, 170), "ring": (60, 300), "bar": (80, 440)}  # smallest and largest size
FONTS = {"round": "bold", "narrow": "din-bold", "typewriter": "mono"}
MOST = 24  # pieces on a page


def piece(kind, x, y, size, colour, look="number", text=""):
    return {"kind": kind, "x": x, "y": y, "size": size, "colour": colour, "look": look, "text": text}


CREAM, MUTED, CORAL, TEAL, SAND = "#f7efe2", "#93a0b4", "#ff9a7a", "#6fd0c4", "#f2cc7c"
START = {
    "upright": {"back": "#18222f", "picture": "", "font": "round", "pieces": [
        piece("time", 160, 92, 96, CREAM), piece("date", 160, 160, 20, MUTED),
        piece("cpu", 88, 270, 128, CORAL, "ring"), piece("gpu", 232, 270, 128, TEAL, "ring"),
        piece("cpu_use", 88, 356, 30, CORAL), piece("gpu_use", 232, 356, 30, TEAL),
        piece("ram", 160, 426, 272, SAND, "bar")]},
    "wide": {"back": "#18222f", "picture": "", "font": "round", "pieces": [
        piece("time", 156, 96, 92, CREAM), piece("date", 156, 160, 20, MUTED),
        piece("ram", 156, 262, 248, SAND, "bar"),
        piece("cpu", 396, 72, 112, CORAL, "ring"), piece("cpu_use", 396, 142, 24, CORAL),
        piece("gpu", 396, 224, 112, TEAL, "ring"), piece("gpu_use", 396, 294, 24, TEAL)]}}


def start():
    return copy.deepcopy(START)


def is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) < 1e6


def is_colour(v):
    return isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v) is not None


def rgb(colour):
    return tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))


def clean_piece(new, w, h):
    if not isinstance(new, dict) or new.get("kind") not in KINDS or not all(is_number(new.get(k)) for k in ("x", "y", "size")):
        return None
    look = new.get("look") if new["kind"] in READINGS and new.get("look") in LOOKS else "number"
    low, high = LOOKS[look]
    text = new.get("text") if isinstance(new.get("text"), str) else ""
    return piece(new["kind"], int(max(0, min(w, new["x"]))), int(max(0, min(h, new["y"]))), int(max(low, min(high, new["size"]))),
                 new["colour"].lower() if is_colour(new.get("colour")) else CREAM, look, "".join(c for c in text if c.isprintable())[:40])


def clean(new, old, pictures):
    """Only sensible values, whatever was sent or written in a shared file."""
    out = copy.deepcopy(old)
    for way, (w, h) in (("upright", (320, 480)), ("wide", (480, 320))):
        page = new.get(way) if isinstance(new, dict) else None
        if not isinstance(page, dict):
            continue
        if is_colour(page.get("back")):
            out[way]["back"] = page["back"].lower()
        if page.get("font") in FONTS:
            out[way]["font"] = page["font"]
        if isinstance(page.get("picture"), str) and (page["picture"] == "" or page["picture"] in pictures):
            out[way]["picture"] = page["picture"]
        if isinstance(page.get("pieces"), list):
            out[way]["pieces"] = [p for p in (clean_piece(p, w, h) for p in page["pieces"][:MOST]) if p]
    return out


def add_picture(data):
    """Keep a small copy that is certainly a picture. Returns its name, or None when it is not one."""
    os.makedirs(PICTURES, exist_ok=True)
    name = "%08x.jpg" % zlib.crc32(data)
    try:
        with Image.open(io.BytesIO(data)) as im:
            if im.width * im.height > 60_000_000:
                return None
            im = im.convert("RGB")
            im.thumbnail((960, 960), Image.LANCZOS)
            im.save(os.path.join(PICTURES, name), "JPEG", quality=93)
        return name
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return None


def listing():
    try:
        return sorted(f for f in os.listdir(PICTURES) if f.lower().endswith(".jpg"))
    except OSError:
        return []
