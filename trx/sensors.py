"""Live readings for the TRX screen. Read only: nothing here changes the PC.

Temperatures and clock come from MSI Afterburner's shared memory, the graphics
card from NVIDIA's own library, memory and processor use from Windows.
"""
import ctypes
import struct
import time
from ctypes import wintypes

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.OpenFileMappingW.restype = wintypes.HANDLE
k32.OpenFileMappingW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
k32.MapViewOfFile.restype = ctypes.c_void_p
k32.MapViewOfFile.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_size_t]
k32.UnmapViewOfFile.argtypes = [ctypes.c_void_p]
k32.CloseHandle.argtypes = [wintypes.HANDLE]


def read_afterburner(max_age=15):
    """{name: value} from Afterburner, or {} when it is closed or frozen."""
    handle = k32.OpenFileMappingW(0x0004, False, "MAHMSharedMemory")
    if not handle:
        return {}
    view = k32.MapViewOfFile(handle, 0x0004, 0, 0, 0)
    try:
        if not view:
            return {}
        head = ctypes.string_at(view, 32)
        sig, _ver, head_size, count, entry_size, stamp = struct.unpack_from("<6I", head)
        if sig != 0x4D41484D or count > 512 or abs(time.time() - stamp) > max_age:
            return {}
        out = {}
        for i in range(count):
            raw = ctypes.string_at(view + head_size + i * entry_size, 1304)
            name = raw[:260].split(b"\0", 1)[0].decode("latin1")
            value = struct.unpack_from("<f", raw, 1300)[0]
            if abs(value) < 1e30:  # Afterburner marks "no reading" with FLT_MAX
                out[name] = value
        return out
    finally:
        if view:
            k32.UnmapViewOfFile(view)
        k32.CloseHandle(handle)


class _MemoryStatus(ctypes.Structure):
    _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD)] + [
        (n, ctypes.c_ulonglong) for n in
        ("total", "avail", "ptotal", "pavail", "vtotal", "vavail", "xavail")]


def read_memory():
    m = _MemoryStatus()
    m.dwLength = ctypes.sizeof(m)
    k32.GlobalMemoryStatusEx(ctypes.byref(m))
    return (m.total - m.avail) / 2 ** 30, m.total / 2 ** 30


class _Util(ctypes.Structure):
    _fields_ = [("gpu", ctypes.c_uint), ("mem", ctypes.c_uint)]


class Gpu:
    def __init__(self):
        self.dev = None
        try:
            self.lib = ctypes.CDLL("nvml.dll")
            if self.lib.nvmlInit_v2() == 0:
                dev = ctypes.c_void_p()
                if self.lib.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(dev)) == 0:
                    self.dev = dev
        except OSError:
            pass

    def read(self):
        if not self.dev:
            return None, None
        temp, util = ctypes.c_uint(), _Util()
        t = self.lib.nvmlDeviceGetTemperature(self.dev, 0, ctypes.byref(temp))
        u = self.lib.nvmlDeviceGetUtilizationRates(self.dev, ctypes.byref(util))
        return (temp.value if t == 0 else None), (util.gpu if u == 0 else None)


class Sensors:
    def __init__(self):
        self.gpu = Gpu()
        self._last = self._times()

    @staticmethod
    def _times():
        idle, kern, user = (ctypes.c_ulonglong() for _ in range(3))
        k32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(user))
        return idle.value, kern.value + user.value

    def read(self):
        now, last = self._times(), self._last
        self._last = now
        total = now[1] - last[1]
        cpu_use = 100 * (1 - (now[0] - last[0]) / total) if total > 0 else 0
        ab = read_afterburner()
        clocks = [v for k, v in ab.items() if k.startswith("CPU") and k.endswith("clock")]
        gpu_temp, gpu_use = self.gpu.read()
        used, size = read_memory()
        return {
            "cpu_temp": ab.get("CPU temperature"),
            "cpu_use": max(0, min(100, cpu_use)),
            "cpu_ghz": max(clocks) / 1000 if clocks else None,
            "gpu_temp": gpu_temp if gpu_temp is not None else ab.get("GPU temperature"),
            "gpu_use": gpu_use if gpu_use is not None else ab.get("GPU usage"),
            "ram_used": used,
            "ram_total": size,
            "afterburner": bool(ab),
        }
