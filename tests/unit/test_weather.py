from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from helioslate.config import ConfigStore
from helioslate.services.weather import WMO_CONDITIONS, WeatherService, condition_for_code


def forecast_payload() -> dict[str, object]:
    return {
        "timezone": "America/Los_Angeles",
        "current": {
            "temperature_2m": 72.5,
            "apparent_temperature": 71.0,
            "relative_humidity_2m": 48,
            "precipitation": 0,
            "weather_code": 2,
            "cloud_cover": 37,
            "wind_speed_10m": 6.2,
            "wind_direction_10m": 248,
            "wind_speed_850hPa": 32.4,
            "wind_direction_850hPa": 275,
            "cloud_cover_850hPa": 93,
            "wind_speed_925hPa": 22,
            "wind_direction_925hPa": 257,
            "cloud_cover_925hPa": 46,
            "surface_pressure": 910,
            "visibility": 900,
            "snow_depth": 0.2,
            "soil_temperature_0cm": 29.8,
            "dew_point_2m": 30.2,
            "wind_gusts_10m": 10.1,
            "is_day": 1,
            "shortwave_radiation": 655,
        },
        "current_units": {"visibility": "ft", "snow_depth": "ft"},
        "daily": {
            "time": ["2026-08-09", "2026-08-10"],
            "weather_code": [2, 61],
            "temperature_2m_max": [80, 76],
            "temperature_2m_min": [61, 60],
            "precipitation_probability_max": [5, 65],
            "sunrise": ["2026-08-09T06:11", "2026-08-10T06:12"],
            "sunset": ["2026-08-09T19:48", "2026-08-10T19:47"],
            "shortwave_radiation_sum": [24.5, 15.2],
        },
    }


def configured_store(tmp_path: Path) -> ConfigStore:
    store = ConfigStore(tmp_path / "config.json")
    config = store.load()
    config.weather_latitude = 34.123
    config.weather_longitude = -118.456
    config.weather_location_label = "Home"
    store.save(config)
    return store


def test_sky_without_wind_or_units_preserves_unknown_values(tmp_path: Path) -> None:
    service = WeatherService(configured_store(tmp_path), tmp_path / "cache.json")
    report = service._normalize_forecast({"current": {
        "visibility": 100, "cloud_cover_850hPa": 87, "wind_speed_850hPa": 9,
    }}, "Home")
    current = report["current"]
    assert current["cloud_winds"] == []
    assert current["wind_direction_deg"] is None
    assert current["snow_depth_m"] is current["visibility_m"] is None


def test_all_documented_wmo_codes_have_condition_artwork_keys() -> None:
    assert len(WMO_CONDITIONS) == 28
    for code, expected in WMO_CONDITIONS.items():
        assert condition_for_code(code) == expected
    assert condition_for_code(None) == ("unknown", "Weather unavailable")
    assert condition_for_code(999) == ("unknown", "Weather unavailable")


@pytest.mark.asyncio
async def test_forecast_is_normalized_cached_and_never_exposes_coordinates(
    tmp_path: Path,
) -> None:
    requests = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal requests
        requests += 1
        assert request.url.host == "api.open-meteo.com"
        requested = request.url.params["current"].split(",")
        assert {"wind_speed_850hPa", "cloud_cover_700hPa", "wind_direction_300hPa",
                "wind_direction_10m", "visibility", "snow_depth"} <= set(requested)
        assert request.url.params["wind_speed_unit"] == "mph"
        return httpx.Response(200, json=forecast_payload())

    service = WeatherService(
        configured_store(tmp_path),
        tmp_path / "weather-cache.json",
        transport=httpx.MockTransport(handler),
    )
    first = await service.get()
    second = await service.get()

    assert requests == 1
    assert first["configured"] is True
    assert first["current"]["condition_key"] == "partly-cloudy"
    current = first["current"]
    # The 925 hPa level is underground at this location.
    assert current["cloud_winds"] == [{
        "pressure_hpa": 850, "cover_percent": 93, "wind_mph": 32.4, "direction_deg": 275,
    }]
    assert current["wind_direction_deg"] == 248
    assert current["visibility_m"] == pytest.approx(274.32)
    assert current["snow_depth_m"] == pytest.approx(0.06096)
    assert current["dew_point_f"] == 30.2
    assert current["ground_temperature_f"] == 29.8
    assert first["daily"][1]["condition_key"] == "rain"
    assert first["stale"] is False
    assert second == first
    # A previously installed host might have a fresh forecast without wind layers.
    previous = json.loads(service.cache_path.read_text(encoding="utf-8"))
    del previous["weather_schema"]
    del previous["payload"]["current"]["cloud_winds"]
    service.cache_path.write_text(json.dumps(previous), encoding="utf-8")
    service.invalidate()
    updated = await service.get()
    assert updated["current"]["cloud_winds"] == current["cloud_winds"]
    assert requests == 2
    serialized = str(first).casefold()
    assert "latitude" not in serialized
    assert "longitude" not in serialized
    assert "34.123" not in serialized
    assert "-118.456" not in serialized


@pytest.mark.asyncio
async def test_cached_weather_is_returned_as_stale_when_provider_fails(
    tmp_path: Path,
) -> None:
    store = configured_store(tmp_path)
    cache_path = tmp_path / "weather-cache.json"
    success = WeatherService(
        store,
        cache_path,
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json=forecast_payload())
        ),
    )
    await success.get()

    # Force the persisted response beyond the normal fifteen-minute freshness window.
    cache = cache_path.read_text(encoding="utf-8").replace(
        '"fetched_at": "2026', '"fetched_at": "2020'
    )
    cache_path.write_text(cache, encoding="utf-8")
    failure = WeatherService(
        store,
        cache_path,
        transport=httpx.MockTransport(
            lambda request: httpx.Response(503, text="temporarily unavailable")
        ),
    )

    result = await failure.get()

    assert result["configured"] is True
    assert result["stale"] is True
    assert result["fetched_at"]


@pytest.mark.asyncio
async def test_provider_failure_without_cache_returns_friendly_unavailable_state(
    tmp_path: Path,
) -> None:
    service = WeatherService(
        configured_store(tmp_path),
        tmp_path / "weather-cache.json",
        transport=httpx.MockTransport(
            lambda request: httpx.Response(503, text="temporarily unavailable")
        ),
    )

    result = await service.get()

    assert result["configured"] is True
    assert result["unavailable"] is True
    assert result["current"] is None
    assert result["daily"] == []
    assert "latitude" not in str(result).casefold()


@pytest.mark.asyncio
async def test_unconfigured_weather_does_not_make_a_network_request(tmp_path: Path) -> None:
    service = WeatherService(
        ConfigStore(tmp_path / "config.json"),
        tmp_path / "weather-cache.json",
        transport=httpx.MockTransport(
            lambda request: pytest.fail("unconfigured weather must not call the provider")
        ),
    )

    assert await service.get() == {
        "configured": False,
        "provider": "Open-Meteo",
        "attribution_url": "https://open-meteo.com/",
    }
