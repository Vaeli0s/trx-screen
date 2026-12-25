"""Installs, updates and removes TRX Screen for real: python tests/try_installer.py build/TRX-Screen-Setup.exe

For GitHub's throwaway PCs. On your own PC add --no-shortcuts, and it leaves the desktop and the start with Windows alone.
"""
import os
import subprocess
import sys
import tempfile
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import try_program  # noqa: E402

HELLO = try_program.URL + "/hello"


def answers():
    try:
        urllib.request.urlopen(HELLO, timeout=2).close()
        return True
    except OSError:
        return False


def wait_for(test, what, seconds=40):
    end = time.monotonic() + seconds
    while not test():
        assert time.monotonic() < end, what
        time.sleep(.3)


def main(setup, shortcuts):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        app, data = os.path.join(folder, "TRX Screen"), os.path.join(folder, "data")
        exe, remove = os.path.join(app, "TRX Screen.exe"), os.path.join(app, "unins000.exe")
        os.environ.update(TRX_DATA=data, TRX_PORT=str(try_program.PORT))  # the installer passes these on
        os.makedirs(data)
        with open(os.path.join(data, "settings.json"), "w", encoding="utf-8") as f:
            f.write('{"screen": "weact", "theme": "flip"}')
        links = [os.path.join(os.path.expanduser("~"), "Desktop", "TRX Screen.lnk"),
                 os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\TRX Screen.lnk")]
        quiet = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]
        install = [setup, *quiet, "/DIR=" + app, "/TASKS=" + ("startup,desktop" if shortcuts else "")]
        subprocess.run(install, check=True, timeout=120)
        assert os.path.exists(exe)
        assert not shortcuts or all(map(os.path.exists, links)), links
        print("installs")
        first = subprocess.Popen([exe, "--no-window"])
        wait_for(answers, "it did not start")
        old = os.path.join(app, "_internal", "from-an-old-version.txt")
        open(old, "w").close()
        subprocess.run(install, check=True, timeout=120)  # an update while it is running
        assert first.wait(5) == 0 and not os.path.exists(old)
        print("updates while it is running")
        second = subprocess.Popen([exe, "--no-window"])
        wait_for(answers, "it did not start after the update")
        subprocess.run([remove, *quiet], check=True, timeout=120)
        wait_for(lambda: not os.path.exists(exe), "it is still installed")
        assert second.wait(5) == 0 and not answers()
        assert not any(map(os.path.exists, links)) or not shortcuts
        with open(os.path.join(data, "settings.json"), encoding="utf-8") as f:
            assert '"flip"' in f.read()
        print("removes itself and keeps your settings")


if __name__ == "__main__":
    main(os.path.abspath(sys.argv[1]), "--no-shortcuts" not in sys.argv)
