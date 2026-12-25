"""Live readings for the TRX screen. Read only: nothing here changes the PC.

The processor's temperature, speed and power come from MSI Afterburner's shared
memory, the graphics card from NVIDIA's own library (or Afterburner for other
brands), memory and processor use from Windows.
"""
import ctypes
import struct
import time
from ctypes import wintypes

k32, ntdll = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.WinDLL("ntdll")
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
            if name.lower().endswith("power") and raw[260:520].split(b"\0", 1)[0].strip() != b"W":
                continue  # some cards give a percentage of their limit instead of watts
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


class _Core(ctypes.Structure):
    _fields_ = [(n, ctypes.c_longlong) for n in ("idle", "kernel", "user", "dpc", "interrupt")] + [("count", ctypes.c_ulong)]


def read_cores():
    """[(time idle, time in all)] for every processor thread, or [] when Windows does not say."""
    cores, size = (_Core * 256)(), ctypes.c_ulong()
    if ntdll.NtQuerySystemInformation(8, ctypes.byref(cores), ctypes.sizeof(cores), ctypes.byref(size)) != 0:
        return []
    return [(c.idle, c.kernel + c.user) for c in cores[:size.value // ctypes.sizeof(_Core)]]


class _Util(ctypes.Structure):
    _fields_ = [("gpu", ctypes.c_uint), ("mem", ctypes.c_uint)]


class _GpuMemory(ctypes.Structure):
    _fields_ = [("total", ctypes.c_ulonglong), ("free", ctypes.c_ulonglong), ("used", ctypes.c_ulonglong)]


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

    def ask(self, name, answer, *how):
        """One question to the card. None when it has no answer: not every card has a fan or tells its power."""
        try:
            return answer if getattr(self.lib, name)(self.dev, *how, ctypes.byref(answer)) == 0 else None
        except AttributeError:  # an older driver
            return None

    def read(self):
        """{"temp", "use", "ghz", "power", "fan", "mem_used", "mem_total"}, only what the card tells."""
        if not self.dev:
            return {}
        out = {}
        for key, name, how, scale in (("temp", "nvmlDeviceGetTemperature", (0,), 1), ("ghz", "nvmlDeviceGetClockInfo", (0,), 1000),
                                      ("power", "nvmlDeviceGetPowerUsage", (), 1000), ("fan", "nvmlDeviceGetFanSpeed", (), 1)):
            v = self.ask(name, ctypes.c_uint(), *how)
            if v is not None:
                out[key] = v.value / scale
        use, memory = self.ask("nvmlDeviceGetUtilizationRates", _Util()), self.ask("nvmlDeviceGetMemoryInfo", _GpuMemory())
        if use is not None:
            out["use"] = use.gpu
        if memory is not None:
            out["mem_used"], out["mem_total"] = memory.used / 2 ** 30, memory.total / 2 ** 30
        return out


class Sensors:
    def __init__(self):
        self.gpu = Gpu()
        self._last, self._cores = self._times(), read_cores()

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
        before, self._cores = self._cores, read_cores()
        cores = [max(0, min(100, 100 * (1 - (b[0] - a[0]) / (b[1] - a[1])))) if b[1] > a[1] else 0 for a, b in zip(before, self._cores)]
        ab = read_afterburner()
        clocks = [v for k, v in ab.items() if k.startswith("CPU") and k.endswith("clock")]
        gpu = {k: ab[name] / scale for k, name, scale in (("temp", "GPU temperature", 1), ("use", "GPU usage", 1), ("ghz", "Core clock", 1000),
               ("power", "Power", 1), ("fan", "Fan speed", 1), ("mem_used", "Memory usage", 1024)) if name in ab}
        gpu.update(self.gpu.read())
        used, size = read_memory()
        return {
            "cpu_temp": ab.get("CPU temperature"),
            "cpu_use": max(0, min(100, cpu_use)),
            "cpu_ghz": max(clocks) / 1000 if clocks else None,
            "cpu_power": ab.get("CPU power"),
            "cores": cores,
            **{"gpu_" + k: gpu.get(k) for k in ("temp", "use", "ghz", "power", "fan", "mem_used", "mem_total")},
            "ram_used": used,
            "ram_total": size,
            "afterburner": bool(ab),
        }
