"""What a theme gets each time it draws: the time, the readings and the settings."""
import math

COOL, WARM, HOT = 0, 1, 2
# what people can switch on and off; a theme lists the ones it can show in "parts"
PARTS = {"time": "Time", "date": "Date", "weather": "Weather", "cpu_use": "Processor use", "cpu": "Processor temperature", "cores": "Processor threads",
         "gpu_use": "Graphics use", "gpu": "Graphics temperature", "speed": "Speed (GHz)", "power": "Power (watts)", "gpu_mem": "Video memory", "ram": "Memory"}


def heat_zone(temp, hot_at, before=COOL):
    """Cool, warm or hot. Going back down needs 2 degrees extra, so colours never flicker."""
    if temp is None:
        return COOL
    temp = round(temp)
    zone = HOT if temp >= hot_at else WARM if temp >= hot_at - 5 else COOL
    if zone < before and temp > (hot_at if before == HOT else hot_at - 5) - 3:
        return before
    return zone


def fahrenheit(temp):
    return temp * 9 / 5 + 32


def wants(settings, part):
    """The same as scene.shows, for a theme that is being started and has no scene yet."""
    show = settings.get("show")
    return not isinstance(show, frozenset) or part in show


def is_wide(settings):
    """True when the screen lies on its side: pages are then 480 x 320 instead of 320 x 480."""
    return settings.get("turn", 0) in (90, 270)


class Scene:
    """
    now      the date and time
    t, dt    seconds since the theme started, and since the last picture (dt is 0 when animations are off)
    cpu, gpu temperature in degrees, or None when there is no reading
    cpu_use, gpu_use   0 to 100, or None
    cpu_zone, gpu_zone COOL, WARM or HOT
    cores    use of every processor thread, a list of 0 to 100
    cpu_ghz, gpu_ghz     speed, or None
    cpu_power, gpu_power watts, or None
    gpu_mem_used, gpu_mem_total   video memory in GB, or None
    gpu_fan  0 to 100, or None
    ram_used, ram_total in GB
    weather  {"temp": 5.1, "icon": "rain"} or None; the icon names are in draw.weather_icon
    soft     the same readings, but gliding from one value to the next: scene.soft("cpu")
    wide     True when the screen lies on its side

    Ready to write, the way people chose in the window:
    clock()        "14:05" or "2:05"
    degrees(temp)  "64", or "147" in Fahrenheit, or "--" when there is no reading
    percent(use)   "34%", or "--" when there is no reading

    shows(part)    False when people switched this part of your theme off
    """

    def __init__(self, settings):
        self.settings, self.show = settings, None
        self.t = self.dt = 0.0
        self.now = self.weather = None
        self.cpu = self.gpu = self.cpu_use = self.gpu_use = None
        self.cpu_ghz = self.gpu_ghz = self.cpu_power = self.gpu_power = None
        self.gpu_mem_used = self.gpu_mem_total = self.gpu_fan = None
        self.cores = []
        self.cpu_zone = self.gpu_zone = COOL
        self.ram_used, self.ram_total = 0.0, 1.0
        self.animate = True
        self._soft = {}

    @property
    def ram(self):
        return max(0.0, min(1.0, self.ram_used / self.ram_total)) if self.ram_total else 0.0

    @property
    def wide(self):
        return is_wide(self.settings)

    def shows(self, part):
        return self.show is None or part in self.show

    def groups(self):
        """[("cpu", use?, temperature?), ("gpu", ...)], without the ones that have both switched off."""
        found = [(part, self.shows(part + "_use"), self.shows(part)) for part in ("cpu", "gpu")]
        return [g for g in found if g[1] or g[2]]

    def clock(self):
        hour = self.now.hour
        return ("%d:%02d" % (hour % 12 or 12, self.now.minute)) if self.settings.get("clock") == "12" else "%02d:%02d" % (hour, self.now.minute)

    def degrees(self, temp):
        return "--" if temp is None else str(round(fahrenheit(temp) if self.settings.get("unit") == "f" else temp))

    @staticmethod
    def percent(use):
        return "--" if use is None else "%d%%" % round(use)

    @property
    def gpu_mem(self):
        """How full the video memory is, from 0 to 1, or None."""
        return max(0.0, min(1.0, self.gpu_mem_used / self.gpu_mem_total)) if self.gpu_mem_total and self.gpu_mem_used is not None else None

    def step(self, now, dt, animate):
        self.now, self.animate = now, animate
        self.dt = dt if animate else 0.0
        self.t += self.dt
        k = 1 - math.exp(-dt * 3) if animate else 1.0
        for name in ("cpu", "gpu", "cpu_use", "gpu_use", "ram", "gpu_mem"):
            v, old = getattr(self, name), self._soft.get(name)
            self._soft[name] = v if v is None or old is None else old + (v - old) * k

    def example(self, t=0.0):
        """Made-up extra readings, for pictures of a theme."""
        self.cpu_ghz, self.cpu_power, self.gpu_ghz, self.gpu_power, self.gpu_fan, self.gpu_mem_used, self.gpu_mem_total = 4.2, 65, 1.8, 90, 40, 3.4, 8.0
        self.cores = [max(4, min(96, 34 + 44 * math.sin(i * 2.4 + t * .9) * math.cos(i * .7 + t * .23))) for i in range(16)]

    def soft(self, name, missing=0.0):
        v = self._soft.get(name)
        return missing if v is None else v
