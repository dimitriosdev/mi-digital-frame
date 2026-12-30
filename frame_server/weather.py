import json
import threading
import time
import urllib.error
import urllib.request

from .config import log_info


WEATHER_TTL_SEC = 1800
WEATHER_RETRY_SEC = 60
WEATHER_TIMEOUT_SEC = 5


class WeatherCache:
    def __init__(self, latitude, longitude):
        self.latitude = latitude
        self.longitude = longitude
        self._lock = threading.Lock()
        self._data = None
        self._last_success = 0.0
        self._last_attempt = 0.0

    def _fetch_open_meteo(self):
        url = (
            "https://api.open-meteo.com/v1/forecast"
            f"?latitude={self.latitude}&longitude={self.longitude}"
            "&current=temperature_2m,weather_code,is_day"
            "&timezone=auto"
        )
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "DigitalFrame/1.0"},
        )
        with urllib.request.urlopen(req, timeout=WEATHER_TIMEOUT_SEC) as resp:
            payload = json.loads(resp.read().decode("utf-8"))

        current = payload.get("current", {})
        temp = current.get("temperature_2m")
        code = current.get("weather_code")
        is_day = current.get("is_day")
        if temp is None or code is None or is_day is None:
            raise ValueError("Missing weather fields in Open-Meteo response")

        return {
            "temp": round(float(temp)),
            "code": int(code),
            "is_day": 1 if int(is_day) else 0,
        }

    def get(self):
        now = time.time()
        with self._lock:
            if self._data is not None and (now - self._last_success) < WEATHER_TTL_SEC:
                return self._data
            if (now - self._last_attempt) < WEATHER_RETRY_SEC:
                return self._data
            self._last_attempt = now

        try:
            fresh = self._fetch_open_meteo()
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError) as exc:
            log_info(f"WARN: Weather fetch failed: {exc}")
            with self._lock:
                return self._data

        with self._lock:
            self._data = fresh
            self._last_success = time.time()
            return self._data
