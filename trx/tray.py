"""The icon next to the clock. Plain Windows calls, so nothing extra has to be installed.

Click it to open the window. Right-click it for the themes, rotating, a restart of the screen, and closing the app.
"""
import ctypes
import logging
import threading
from ctypes import wintypes as w

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
WM_DESTROY, WM_CLOSE, WM_TIMER, WM_CONTEXTMENU, WM_TRAY = 0x2, 0x10, 0x113, 0x7B, 0x8001
CLICK, KEY_CLICK = 0x400, 0x401
ADD, DELETE, SET_VERSION = 0, 2, 4
OPEN, RESTART, CLOSE, ROTATE, THEME = 1, 2, 3, 4, 100
SEPARATOR = 0x800


class WindowClass(ctypes.Structure):
    _fields_ = [("style", w.UINT), ("proc", WNDPROC), ("extra1", ctypes.c_int), ("extra2", ctypes.c_int), ("instance", w.HINSTANCE),
                ("icon", w.HANDLE), ("cursor", w.HANDLE), ("brush", w.HANDLE), ("menu", w.LPCWSTR), ("name", w.LPCWSTR)]


class IconData(ctypes.Structure):
    _fields_ = [("size", w.DWORD), ("hwnd", w.HWND), ("id", w.UINT), ("flags", w.UINT), ("message", w.UINT), ("icon", w.HANDLE),
                ("tip", w.WCHAR * 128), ("state", w.DWORD), ("mask", w.DWORD), ("info", w.WCHAR * 256), ("version", w.UINT),
                ("title", w.WCHAR * 64), ("info_flags", w.DWORD), ("guid", ctypes.c_byte * 16), ("balloon", w.HANDLE)]


def _calls():
    user, shell, kernel = (ctypes.WinDLL(n, use_last_error=True) for n in ("user32", "shell32", "kernel32"))
    for lib, name, result, *args in (
            (kernel, "GetModuleHandleW", w.HMODULE, w.LPCWSTR), (user, "RegisterClassW", w.ATOM, ctypes.POINTER(WindowClass)),
            (user, "CreateWindowExW", w.HWND, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, *[ctypes.c_int] * 4, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID),
            (user, "DefWindowProcW", LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM), (user, "DestroyWindow", w.BOOL, w.HWND),
            (user, "PostMessageW", w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM), (user, "PostQuitMessage", None, ctypes.c_int),
            (user, "GetMessageW", ctypes.c_int, ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT),
            (user, "TranslateMessage", w.BOOL, ctypes.POINTER(w.MSG)), (user, "DispatchMessageW", LRESULT, ctypes.POINTER(w.MSG)),
            (user, "RegisterWindowMessageW", w.UINT, w.LPCWSTR), (user, "SetTimer", ctypes.c_size_t, w.HWND, ctypes.c_size_t, w.UINT, w.LPVOID),
            (user, "KillTimer", w.BOOL, w.HWND, ctypes.c_size_t), (user, "GetSystemMetrics", ctypes.c_int, ctypes.c_int),
            (user, "LoadImageW", w.HANDLE, w.HINSTANCE, w.LPCWSTR, w.UINT, ctypes.c_int, ctypes.c_int, w.UINT), (user, "DestroyIcon", w.BOOL, w.HANDLE),
            (user, "CreatePopupMenu", w.HMENU), (user, "DestroyMenu", w.BOOL, w.HMENU), (user, "SetMenuDefaultItem", w.BOOL, w.HMENU, w.UINT, w.UINT),
            (user, "AppendMenuW", w.BOOL, w.HMENU, w.UINT, ctypes.c_size_t, w.LPCWSTR), (user, "SetForegroundWindow", w.BOOL, w.HWND),
            (user, "CheckMenuRadioItem", w.BOOL, w.HMENU, w.UINT, w.UINT, w.UINT, w.UINT),
            (user, "TrackPopupMenu", ctypes.c_int, w.HMENU, w.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.HWND, w.LPVOID),
            (user, "SetThreadDpiAwarenessContext", w.HANDLE, w.HANDLE), (shell, "Shell_NotifyIconW", w.BOOL, w.DWORD, ctypes.POINTER(IconData))):
        call = getattr(lib, name)
        call.restype, call.argtypes = result, args
    return user, shell, kernel


class Tray:
    def __init__(self, icon, themes, current, on_open, on_theme, on_rotate, on_restart, on_close):
        """themes is [(id, name)]; current() gives the id of the theme that is showing."""
        self.icon, self.themes, self.current = icon, themes, current
        self.actions = {OPEN: on_open, ROTATE: on_rotate, RESTART: on_restart, CLOSE: on_close}
        self.on_theme = on_theme
        self.hwnd, self.added, self.data = None, False, None
        self.thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self.thread.start()

    def stop(self):
        if self.hwnd:
            self.user.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)
            self.thread.join(3)

    def _run(self):
        try:
            self.user, self.shell, kernel = _calls()
            self.user.SetThreadDpiAwarenessContext(w.HANDLE(-4))  # sharp icon and menu on large screens
            self.taskbar_is_back = self.user.RegisterWindowMessageW("TaskbarCreated")
            self.proc = WNDPROC(self._message)  # kept here, or Python would throw it away while Windows uses it
            here = kernel.GetModuleHandleW(None)
            self.user.RegisterClassW(ctypes.byref(WindowClass(proc=self.proc, instance=here, name="TRXScreenTray")))
            self.hwnd = self.user.CreateWindowExW(0, "TRXScreenTray", "TRX Screen", 0, 0, 0, 0, 0, None, None, here, None)
            if not self.hwnd:
                raise ctypes.WinError(ctypes.get_last_error())
            size = self.user.GetSystemMetrics(49)
            self.data = IconData(size=ctypes.sizeof(IconData), hwnd=self.hwnd, id=1, flags=0x87, message=WM_TRAY, tip="TRX Screen",
                                 icon=self.user.LoadImageW(None, self.icon, 1, size, size, 0x10))
            self._add()
            msg = w.MSG()
            while self.user.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                self.user.TranslateMessage(ctypes.byref(msg))
                self.user.DispatchMessageW(ctypes.byref(msg))
        except Exception:  # the app works without the icon too
            logging.exception("no tray icon")

    def _add(self):
        self.added = bool(self.shell.Shell_NotifyIconW(ADD, ctypes.byref(self.data)))
        if self.added:
            self.data.version = 4
            self.shell.Shell_NotifyIconW(SET_VERSION, ctypes.byref(self.data))
            self.user.KillTimer(self.hwnd, 1)
        else:  # right after sign-in the taskbar may not be there yet
            self.user.SetTimer(self.hwnd, 1, 3000, None)

    def _message(self, hwnd, msg, wparam, lparam):
        try:
            if msg == WM_TRAY:
                event = lparam & 0xFFFF
                if event in (CLICK, KEY_CLICK):
                    self._do(OPEN)
                elif event == WM_CONTEXTMENU:
                    self._menu(ctypes.c_short(wparam & 0xFFFF).value, ctypes.c_short(wparam >> 16 & 0xFFFF).value)
                return 0
            if msg == self.taskbar_is_back or (msg == WM_TIMER and not self.added):
                self._add()
                return 0
            if msg == WM_CLOSE:
                self.shell.Shell_NotifyIconW(DELETE, ctypes.byref(self.data))
                self.user.DestroyWindow(hwnd)
                return 0
            if msg == WM_DESTROY:
                self.user.DestroyIcon(self.data.icon)
                self.user.PostQuitMessage(0)
                return 0
        except Exception:
            logging.exception("tray icon")
        return self.user.DefWindowProcW(hwnd, msg, wparam, lparam)

    def build_menu(self):
        menu, u = self.user.CreatePopupMenu(), self.user
        u.AppendMenuW(menu, 0, OPEN, "Open TRX Screen")
        u.SetMenuDefaultItem(menu, OPEN, 0)
        u.AppendMenuW(menu, SEPARATOR, 0, None)
        for i, (_, name) in enumerate(self.themes):
            u.AppendMenuW(menu, 0, THEME + i, name.replace("&", "&&"))
        ids = [t[0] for t in self.themes]
        if self.current() in ids:
            u.CheckMenuRadioItem(menu, THEME, THEME + len(ids) - 1, THEME + ids.index(self.current()), 0)
        u.AppendMenuW(menu, SEPARATOR, 0, None)
        u.AppendMenuW(menu, 0, ROTATE, "Rotate")
        u.AppendMenuW(menu, 0, RESTART, "Restart the screen")
        u.AppendMenuW(menu, 0, CLOSE, "Close TRX Screen")
        return menu

    def _menu(self, x, y):
        menu = self.build_menu()
        self.user.SetForegroundWindow(self.hwnd)  # otherwise the menu stays open when you click elsewhere
        chosen = self.user.TrackPopupMenu(menu, 0x182, x, y, 0, self.hwnd, None)
        self.user.PostMessageW(self.hwnd, 0, 0, 0)
        self.user.DestroyMenu(menu)
        if chosen:
            self._do(chosen)

    def _do(self, what):
        if what >= THEME:
            self.on_theme(self.themes[what - THEME][0])
        else:
            self.actions[what]()
