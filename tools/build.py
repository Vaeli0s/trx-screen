"""Makes the Windows download: TRX Screen without Python, in one installer.

  pip install -r requirements.txt pyinstaller==6.22.3
  python tools/build.py            build/TRX Screen/  and  build/TRX-Screen-Setup.exe

The second part needs Inno Setup 6 (https://jrsoftware.org/isinfo.php). GitHub runs this for every
version, see .github/workflows/release.yml.
"""
import datetime as dt
import importlib.metadata
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, "build")
sys.path.insert(0, ROOT)
os.environ["TRX_FONTS"] = "bundled"
from PIL import Image  # noqa: E402

import themes  # noqa: E402
from trx import VERSION  # noqa: E402
from trx.draw import round_mask  # noqa: E402
from trx.scene import Scene  # noqa: E402

PACKAGES = ("pillow", "numpy", "pyserial")
FOR_THEMES = ("random", "colorsys", "calendar", "itertools", "statistics", "fractions", "textwrap")  # a theme you add may want these
NOT_NEEDED = ("tkinter", "unittest", "pydoc", "setuptools", "numpy.f2py", "PIL.ImageTk", "PIL.ImageQt")

ABOUT = """VSVersionInfo(ffi=FixedFileInfo(filevers=({n}), prodvers=({n})), kids=[
  StringFileInfo([StringTable('040904B0', [StringStruct('CompanyName', 'Spectra'), StringStruct('FileDescription', 'TRX Screen'),
    StringStruct('FileVersion', '{v}'), StringStruct('ProductName', 'TRX Screen'), StringStruct('ProductVersion', '{v}'),
    StringStruct('LegalCopyright', 'Copyright 2026 Spectra, GPL-3.0'), StringStruct('OriginalFilename', 'TRX Screen.exe')])]),
  VarFileInfo([VarStruct('Translation', [1033, 1200])])])"""


def licences(folder):
    """The licences of everything that is packed along."""
    os.makedirs(folder)
    shutil.copy(os.path.join(ROOT, "assets", "fonts", "Urbanist-OFL.txt"), folder)
    shutil.copy(os.path.join(sys.base_prefix, "LICENSE.txt"), os.path.join(folder, "Python.txt"))
    for package in PACKAGES:
        files = [f for f in importlib.metadata.files(package) or () if ".dist-info" in str(f) and any(
            w in f.name.upper() for w in ("LICEN", "COPYING"))]
        for i, f in enumerate(files):
            shutil.copy(f.locate(), os.path.join(folder, package + ("" if i == 0 else "-%d" % i) + ".txt"))
        if not files:  # pyserial ships without the text
            shutil.copy(os.path.join(ROOT, "assets", "licences", package + ".txt"), folder)


def program():
    shutil.rmtree(BUILD, ignore_errors=True)
    os.makedirs(BUILD)
    with open(os.path.join(BUILD, "about.txt"), "w", encoding="utf-8") as f:
        f.write(ABOUT.format(v=VERSION, n=", ".join((VERSION + ".0.0.0").split(".")[:4])))
    add = [("window.html", "."), ("assets/icon.ico", "assets"), ("assets/fonts", "assets/fonts"), ("gifs/planet.gif", "gifs"), ("themes", "themes")]
    args = ["--noconfirm", "--clean", "--windowed", "--name", "TRX Screen", "--icon", os.path.join(ROOT, "assets", "icon.ico"),
            "--version-file", os.path.join(BUILD, "about.txt"), "--distpath", BUILD, "--workpath", os.path.join(BUILD, "work"), "--specpath", BUILD,
            "--log-level", "WARN", "--noupx"]
    for source, target in add:
        args += ["--add-data", os.path.join(ROOT, source) + os.pathsep + target]
    names = ["themes." + f[:-3] for f in os.listdir(os.path.join(ROOT, "themes")) if f.endswith(".py") and not f.startswith("_")]
    for name in (*names, *FOR_THEMES):
        args += ["--hidden-import", name]
    for name in NOT_NEEDED:
        args += ["--exclude-module", name]
    subprocess.run([sys.executable, "-m", "PyInstaller", *args, os.path.join(ROOT, "app.py")], cwd=ROOT, check=True)
    folder = os.path.join(BUILD, "TRX Screen")
    shutil.rmtree(os.path.join(folder, "_internal", "themes", "__pycache__"), ignore_errors=True)
    shutil.copy(os.path.join(ROOT, "LICENSE"), os.path.join(folder, "LICENSE.txt"))
    licences(os.path.join(folder, "licences"))


def pictures():
    """What the installer shows: the icon at the top, a theme next to the last page."""
    with Image.open(os.path.join(ROOT, "assets", "icon.ico")) as im:
        icon = im.convert("RGBA").resize((138, 138), Image.LANCZOS)
    page = Image.new("RGB", (138, 138), (255, 255, 255))
    page.paste(icon, (0, 0), icon)
    page.save(os.path.join(BUILD, "small.bmp"))
    settings = {"colours": {}, "unit": "c", "clock": "24", "hot_at": 85, "turn": 0, "city": ""}
    theme, scene = themes.make("campfire", themes.load_all()["campfire"], settings), Scene(settings)
    scene.cpu, scene.gpu, scene.cpu_use, scene.gpu_use, scene.ram_used, scene.ram_total = 62, 51, 34, 18, 14, 32
    for _ in range(40):
        scene.step(dt.datetime(2026, 1, 9, 10, 9), .2, True)
        screen = themes.picture(theme, scene)
    side = Image.new("RGB", (328, 628), (236, 239, 243))
    side.paste(screen.resize((280, 420), Image.LANCZOS), (24, 104), round_mask(280, 420, 18))
    side.save(os.path.join(BUILD, "side.bmp"))


def installer():
    places = [shutil.which("iscc")] + [os.path.join(os.environ.get(v, ""), *more, "Inno Setup 6", "ISCC.exe") for v, more in
                                       (("ProgramFiles(x86)", ()), ("ProgramFiles", ()), ("LOCALAPPDATA", ("Programs",)))]
    compiler = next((p for p in places if p and os.path.exists(p)), None)
    if not compiler:
        sys.exit("Inno Setup 6 is needed to make the installer.")
    subprocess.run([compiler, "/Qp", "/DVersion=" + VERSION, os.path.join(ROOT, "tools", "installer.iss")], check=True)


if __name__ == "__main__":
    program()
    pictures()
    installer()
