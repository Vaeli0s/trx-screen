"""Makes the shortcuts. install.bat runs this; you can also run it yourself.

  setup.py            asks whether to start with Windows
  setup.py --remove   takes the shortcuts away again
"""
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = """
$shell = New-Object -ComObject WScript.Shell
$folder = if ($env:TRX_FOLDER) { $env:TRX_FOLDER } else { $shell.SpecialFolders.Item($env:TRX_PLACE) }
$path = Join-Path $folder 'TRX Screen.lnk'
if ($env:TRX_REMOVE) { if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path }; exit }
$link = $shell.CreateShortcut($path)
$link.TargetPath = $env:TRX_PYTHON
$link.Arguments = '"' + $env:TRX_APP + '"' + $env:TRX_EXTRA
$link.WorkingDirectory = $env:TRX_ROOT
$link.IconLocation = $env:TRX_ICON
$link.Save()
"""


def shortcut(place, extra="", remove=False, folder=""):
    env = dict(os.environ, TRX_PLACE=place, TRX_FOLDER=folder, TRX_REMOVE="1" if remove else "", TRX_EXTRA=extra, TRX_ROOT=ROOT,
               TRX_APP=os.path.join(ROOT, "app.py"), TRX_ICON=os.path.join(ROOT, "assets", "icon.ico"),
               TRX_PYTHON=os.path.join(os.path.dirname(sys.executable), "pythonw.exe"))
    subprocess.run(["powershell", "-NoProfile", "-Command", SCRIPT], env=env, check=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--remove", action="store_true")
    p.add_argument("--autostart", choices=("yes", "no"), help="answer the question in advance")
    p.add_argument("--no-start", action="store_true", help="do not open the app when done")
    p.add_argument("--folder", default="", help="put the shortcuts here instead (for testing)")
    a = p.parse_args()
    start_folder = os.path.join(a.folder, "startup") if a.folder else ""
    if a.remove:
        shortcut("Desktop", remove=True, folder=a.folder)
        shortcut("Startup", remove=True, folder=start_folder)
        print("The shortcuts are gone. Delete this folder to remove the rest.")
        return
    shortcut("Desktop", folder=a.folder)
    answer = a.autostart or input("Start TRX Screen together with Windows? (y/n) ").strip().lower()
    shortcut("Startup", " --no-window", remove=not answer.startswith("y"), folder=start_folder)
    print('Done. Open "TRX Screen" on your desktop.')
    if not a.no_start:
        subprocess.Popen([os.path.join(os.path.dirname(sys.executable), "pythonw.exe"), os.path.join(ROOT, "app.py")], cwd=ROOT)


if __name__ == "__main__":
    main()
