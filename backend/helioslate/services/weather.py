from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

from helioslate import __version__
from helioslate.config import ConfigStore

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
CACHE_LIFETIME = timedelta(minutes=15)
# Sample low, middle and high cloud winds in the same forecast request.
CLOUD_LEVELS = (925, 850, 700, 500, 300)


def _cloud_winds(current: dict[str, Any]) -> list[dict[str, float]]:
    surface = _number(current.get("surface_pressure"))
    winds = []
    for level in CLOUD_LEVELS:
        if surface is not None and level >= surface:
            continue  # This pressure level is below the local terrain.
        cover = _number(current.get(f"cloud_cover_{level}hPa"))
        speed = _number(current.get(f"wind_speed_{level}hPa"))
        direction = _number(current.get(f"wind_direction_{level}hPa"))
        if (cover is not None and 0 < cover <= 100 and speed is not None and speed >= 0
                and direction is not None and 0 <= direction <= 360):
            winds.append({
                "pressure_hpa": level, "cover_percent": cover,
                "wind_mph": speed, "direction_deg": direction,
            })
    return winds


WMO_CONDITIONS: dict[int, tuple[str, str]] = {
    0: ("clear", "Clear sky"),
    1: ("mainly-clear", "Mainly clear"),
    2: ("partly-cloudy", "Partly cloudy"),
    3: ("overcast", "Overcast"),
    45: ("fog", "Fog"),
    48: ("rime-fog", "Rime fog"),
    51: ("drizzle", "Light drizzle"),
    53: ("drizzle", "Drizzle"),
    55: ("drizzle", "Heavy drizzle"),
    56: ("freezing-drizzle", "Light freezing drizzle"),
    57: ("freezing-drizzle", "Freezing drizzle"),
    61: ("rain", "Light rain"),
    63: ("rain", "Rain"),
    65: ("rain", "Heavy rain"),
    66: ("freezing-rain", "Light freezing rain"),
    67: ("freezing-rain", "Freezing rain"),
    71: ("snow", "Light snow"),
    73: ("snow", "Snow"),
    75: ("snow", "Heavy snow"),
    77: ("snow-grains", "Snow grains"),
    80: ("rain-showers", "Light rain showers"),
    81: ("rain-showers", "Rain showers"),
    82: ("rain-showers", "Heavy rain showers"),
    85: ("snow-showers", "Light snow showers"),
    86: ("snow-showers", "Heavy snow showers"),
    95: ("thunderstorm", "Thunderstorm"),
    96: ("thunderstorm-hail", "Thunderstorm with light hail"),
    99: ("thunderstorm-hail", "Thunderstorm with heavy hail"),
}


class WeatherUnavailable(RuntimeError):
    pass


def condition_for_code(code: int | float | None) -> tuple[str, str]:
    try:
        return WMO_CONDITIONS[int(code)]
    except (KeyError, TypeError, ValueError):
        return "unknown", "Weather unavailable"


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, int | float) else None


class WeatherService:
    def __init__(
        self,
        store: ConfigStore,
        cache_path: Path,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.store = store
        self.cache_path = cache_path
        self.transport = transport
        self._memory_cache: dict[str, Any] | None = None

    def invalidate(self) -> None:
        self._memory_cache = None

    def _location_key(self) -> str | None:
        config = self.store.load()
        if config.weather_latitude is None or config.weather_longitude is None:
            return None
        return f"{config.weather_latitude:.3f},{config.weather_longitude:.3f}"

    def _read_cache(self) -> dict[str, Any] | None:
        if self._memory_cache is not None:
            return self._memory_cache
        try:
            value = json.loads(self.cache_path.read_text(encoding="utf-8"))
            if isinstance(value, dict):
                self._memory_cache = value
                return value
        except (OSError, json.JSONDecodeError):
            pass
        return None

    def _write_cache(self, value: dict[str, Any]) -> None:
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.cache_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
        temporary.replace(self.cache_path)
        self._memory_cache = value

    def _public_cache(self, cache: dict[str, Any], *, stale: bool) -> dict[str, Any]:
        payload = cache.get("payload")
        if not isinstance(payload, dict):
            raise WeatherUnavailable("The cached weather response is invalid")
        return {**payload, "stale": stale}

    def _unavailable(self, message: str) -> dict[str, Any]:
        config = self.store.load()
        return {
            "configured": True,
            "unavailable": True,
            "message": message,
            "provider": "Open-Meteo",
            "attribution_url": "https://open-meteo.com/",
            "location_label": config.weather_location_label or "Home",
            "stale": False,
            "current": None,
            "daily": [],
        }

    async def get(self) -> dict[str, Any]:
        config = self.store.load()
        key = self._location_key()
        if key is None:
            return {
                "configured": False,
                "provider": "Open-Meteo",
                "attribution_url": "https://open-meteo.com/",
            }
        cache = self._read_cache()
        fresh = False
        now = datetime.now(UTC)
        if cache and cache.get("location_key") == key:
            try:
                fetched = datetime.fromisoformat(str(cache["fetched_at"]))
                fresh = now - fetched <= CACHE_LIFETIME
                if fresh and cache.get("weather_schema") == 2:
                    return self._public_cache(cache, stale=False)
            except (KeyError, ValueError, TypeError):
                pass

        params = {
            "latitude": config.weather_latitude,
            "longitude": config.weather_longitude,
            "current": ",".join((
                "temperature_2m", "apparent_temperature", "relative_humidity_2m",
                "precipitation", "weather_code", "cloud_cover", "wind_speed_10m",
                "wind_gusts_10m", "wind_direction_10m", "is_day", "shortwave_radiation",
                "visibility", "snow_depth", "surface_pressure",
                "dew_point_2m", "soil_temperature_0cm",
                *(f"{field}_{level}hPa" for level in CLOUD_LEVELS
                  for field in ("cloud_cover", "wind_speed", "wind_direction")),
            )),
            "daily": ",".join((
                "weather_code", "temperature_2m_max", "temperature_2m_min",
                "precipitation_probability_max", "sunrise", "sunset",
                "shortwave_radiation_sum",
            )),
            "forecast_days": 4,
            "timezone": "auto",
            "temperature_unit": "fahrenheit",
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
        }
        try:
            async with httpx.AsyncClient(
                timeout=8,
                transport=self.transport,
                headers={"User-Agent": f"HelioSlate/{__version__}"},
            ) as client:
                response = await client.get(FORECAST_URL, params=params)
                response.raise_for_status()
                raw = response.json()
            payload = self._normalize_forecast(raw, config.weather_location_label or "Home")
            stored = {
                "weather_schema": 2, "location_key": key,
                "fetched_at": now.isoformat(), "payload": payload,
            }
            self._write_cache(stored)
            return {**payload, "stale": False}
        except (httpx.HTTPError, ValueError, TypeError, KeyError):
            if cache and cache.get("location_key") == key:
                return self._public_cache(cache, stale=not fresh)
            return self._unavailable("Current weather could not be reached")

    async def search(self, query: str) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(
            timeout=8,
            transport=self.transport,
            headers={"User-Agent": f"HelioSlate/{__version__}"},
        ) as client:
            response = await client.get(
                GEOCODING_URL,
                params={"name": query, "count": 5, "language": "en", "format": "json"},
            )
            response.raise_for_status()
            results = response.json().get("results", [])
        normalized: list[dict[str, Any]] = []
        for item in results if isinstance(results, list) else []:
            if not isinstance(item, dict):
                continue
            latitude, longitude = _number(item.get("latitude")), _number(item.get("longitude"))
            if latitude is None or longitude is None:
                continue
            parts = [item.get("name"), item.get("admin1"), item.get("country_code")]
            normalized.append({
                "label": ", ".join(str(part) for part in parts if part),
                "latitude": latitude,
                "longitude": longitude,
            })
        return normalized

    def _normalize_forecast(self, raw: dict[str, Any], label: str) -> dict[str, Any]:
        current = raw.get("current") if isinstance(raw.get("current"), dict) else {}
        daily = raw.get("daily") if isinstance(raw.get("daily"), dict) else {}
        current_code_value = current.get("weather_code")
        current_code = (
            int(current_code_value)
            if isinstance(current_code_value, int | float)
            else -1
        )
        condition_key, condition_label = condition_for_code(current_code)
        dates = daily.get("time") if isinstance(daily.get("time"), list) else []
        days: list[dict[str, Any]] = []
        for index, date in enumerate(dates[:4]):
            def day_value(field: str, item_index: int = index) -> Any:
                values = daily.get(field)
                return (
                    values[item_index]
                    if isinstance(values, list) and item_index < len(values)
                    else None
                )

            code = day_value("weather_code")
            day_key, day_label = condition_for_code(code)
            days.append({
                "date": date,
                "weather_code": int(code) if isinstance(code, int | float) else None,
                "condition_key": day_key,
                "condition_label": day_label,
                "temp_max_f": _number(day_value("temperature_2m_max")),
                "temp_min_f": _number(day_value("temperature_2m_min")),
                "precip_probability_percent": _number(day_value("precipitation_probability_max")),
                "sunrise": day_value("sunrise"),
                "sunset": day_value("sunset"),
                "shortwave_radiation_mj_m2": _number(day_value("shortwave_radiation_sum")),
            })
        # Open-Meteo can return feet or metres depending on unit preferences.
        units = raw.get("current_units") or {}

        def metres(name: str) -> float | None:
            value = _number(current.get(name))
            factor = {"m": 1.0, "ft": 0.3048}.get(units.get(name))
            return value * factor if value is not None and value >= 0 and factor else None

        return {
            "configured": True,
            "provider": "Open-Meteo",
            "attribution_url": "https://open-meteo.com/",
            "location_label": label,
            "timezone": raw.get("timezone"),
            "fetched_at": datetime.now(UTC).isoformat(),
            "current": {
                "temperature_f": _number(current.get("temperature_2m")),
                "apparent_temperature_f": _number(current.get("apparent_temperature")),
                "humidity_percent": _number(current.get("relative_humidity_2m")),
                "precipitation_in": _number(current.get("precipitation")),
                "weather_code": current_code if current_code >= 0 else None,
                "condition_key": condition_key,
                "condition_label": condition_label,
                "cloud_cover_percent": _number(current.get("cloud_cover")),
                "wind_mph": _number(current.get("wind_speed_10m")),
                "wind_direction_deg": _number(current.get("wind_direction_10m")),
                "cloud_winds": _cloud_winds(current),
                "visibility_m": metres("visibility"),
                "snow_depth_m": metres("snow_depth"),
                "dew_point_f": _number(current.get("dew_point_2m")),
                "ground_temperature_f": _number(current.get("soil_temperature_0cm")),
                "wind_gust_mph": _number(current.get("wind_gusts_10m")),
                "is_day": bool(current.get("is_day", 1)),
                "shortwave_radiation_w_m2": _number(current.get("shortwave_radiation")),
            },
            "daily": days,
        }
