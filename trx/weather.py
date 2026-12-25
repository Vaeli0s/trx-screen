"""Weather from Open-Meteo (free, no account). Only the city's position is sent."""
import ctypes
import json
import urllib.parse
import urllib.request


def _get(url, params):
    req = urllib.request.Request(url + "?" + urllib.parse.urlencode(params), headers={"User-Agent": "trx-screen"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)


def _icon(code, day):
    if code <= 1:
        return "sun" if day else "moon"
    if code == 2:
        return "partly" if day else "partly-night"
    if code == 3:
        return "cloud"
    if code in (45, 48):
        return "fog"
    if 71 <= code <= 77 or code in (85, 86):
        return "snow"
    if code >= 95:
        return "storm"
    return "rain"


def current(lat, lon):
    c = _get("https://api.open-meteo.com/v1/forecast", {
        "latitude": round(lat, 2), "longitude": round(lon, 2),
        "current": "temperature_2m,weather_code,is_day"})["current"]
    return {"temp": c["temperature_2m"], "icon": _icon(int(c["weather_code"]), c["is_day"])}


def _home():
    """Two-letter country and language of this Windows, such as ("FR", "fr")."""
    country, language = "", "en"
    try:
        k, buf = ctypes.windll.kernel32, ctypes.create_unicode_buffer(85)
        if k.GetUserDefaultGeoName(buf, 85):
            country = buf.value
        if k.GetUserDefaultLocaleName(buf, 85):
            language = buf.value.split("-")[0]
    except (AttributeError, OSError):
        pass
    return country, language


def search(name):
    """Towns with this name, those in your own country first, then the largest."""
    home, own = _home()
    towns = {}
    for language in dict.fromkeys((own, "en", "fr")):  # so Alger, Algiers and Cologne, Köln are all found
        found = _get("https://geocoding-api.open-meteo.com/v1/search", {"name": name, "count": 20, "language": language})
        for r in found.get("results", []):
            if str(r.get("feature_code", "")).startswith("PPL"):
                towns.setdefault(r["id"], r)
    best = sorted(towns.values(), key=lambda r: (r.get("country_code") != home, -(r.get("population") or 0)))[:5]
    out = []
    for r in best:
        where = ", ".join(x for x in (r.get("admin1"), r.get("country")) if x and x != r["name"])
        out.append({"city": r["name"], "where": where, "lat": r["latitude"], "lon": r["longitude"]})
    return out
