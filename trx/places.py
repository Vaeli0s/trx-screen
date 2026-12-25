"""Where things are. The installed version keeps your things apart from its own files, so an update never touches them."""
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # the program, its fonts and its window
INSTALLED = bool(getattr(sys, "frozen", False))  # started from TRX Screen.exe instead of with Python
DATA = os.environ.get("TRX_DATA") or (os.path.join(os.environ["LOCALAPPDATA"], "TRX Screen") if INSTALLED else ROOT)
GIFS = os.path.join(DATA, "gifs")
PICTURES = os.path.join(DATA, "pictures")  # backgrounds of your page, made smaller
THEMES = os.path.join(DATA, "themes")  # themes you add yourself


def prepare():
    """Make your folders the first time, with the sample GIF in them."""
    if DATA != ROOT:
        os.makedirs(THEMES, exist_ok=True)
        if not os.path.isdir(GIFS):
            shutil.copytree(os.path.join(ROOT, "gifs"), GIFS, ignore=lambda folder, names: [n for n in names if n != "planet.gif"])
