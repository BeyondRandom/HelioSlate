import { describe, expect, it } from "vitest";
import type { WeatherConditionKey, WeatherResponse } from "../types";
import { energyWeather, sceneModel } from "./energyWeather";
import { advanceWind, newDrift } from "./sceneWind";

function weather(key: WeatherConditionKey, cloud: number | null = null, day = true): WeatherResponse {
  return {
    configured: true,
    provider: "fixture",
    attribution_url: "",
    current: {
      is_day: day,
      condition_key: key,
      condition_label: key,
      cloud_cover_percent: cloud,
      temperature_f: null,
      apparent_temperature_f: null,
      humidity_percent: null,
      precipitation_in: null,
      weather_code: null,
      wind_mph: null,
      wind_gust_mph: null,
      shortwave_radiation_w_m2: null,
    },
  };
}

describe("Overview and Grid weather", () => {
  it("moves each cloud layer with its wind, including above the old 28 mph limit", () => {
    const report = weather("overcast");
    Object.assign(report.current!, {
      wind_mph: 0,
      cloud_winds: [
        { pressure_hpa: 500, cover_percent: 67, wind_mph: 35, direction_deg: 90 },
        { pressure_hpa: 850, cover_percent: 91, wind_mph: 56, direction_deg: 270 },
      ],
    });
    const { winds } = energyWeather(report);
    const drift = newDrift();
    advanceWind(drift, winds, 2, "overview");
    expect(drift.near.x * winds.near.span).toBeCloseTo(56 * .44704 * 2);
    expect(drift.far.x * winds.far.span).toBeCloseTo(-35 * .44704 * 2);
    expect(drift.surface.x).toBe(0);
    const grid = newDrift();
    advanceWind(grid, winds, 2, "grid");
    expect(grid.near.x).toBeGreaterThan(drift.near.x);
    const before = { ...grid.near };
    advanceWind(grid, winds, 0, "grid");
    expect(grid.near).toEqual(before);
  });

  it("preserves calm, handles missing data and changes heading without jumping", () => {
    const report = weather("partly-cloudy");
    const drift = newDrift();
    advanceWind(drift, energyWeather(report).winds, 12, "overview");
    expect(drift).toEqual(newDrift());
    Object.assign(report.current!, { wind_mph: 15, wind_direction_deg: 0 });
    advanceWind(drift, energyWeather(report).winds, 5, "overview");
    expect(drift.near.depth).toBeLessThan(0);
    report.current!.wind_direction_deg = 180;
    advanceWind(drift, energyWeather(report).winds, 5, "overview");
    expect(drift.near.depth).toBeCloseTo(0);
  });

  it("uses visibility for fog and persists snow and frost independently of falling precipitation", () => {
    const report = weather("fog");
    report.current!.visibility_m = 40;
    const thick = energyWeather(report);
    report.current!.visibility_m = 950;
    expect(energyWeather(report).density).toBeLessThan(thick.density);
    const clear = weather("clear");
    Object.assign(clear.current!, { dew_point_f: 31, ground_temperature_f: 28 });
    expect(sceneModel(energyWeather(clear), "grid")).toBe("exchange-ice");
    expect(sceneModel(energyWeather(clear), "overview")).toBe("valley-ice");
    clear.current!.dew_point_f = 5;
    expect(energyWeather(clear).glaze).toBe(false);
    clear.current!.snow_depth_m = .02;
    expect(energyWeather(clear)).toMatchObject({ winter: true, fall: "none" });
    expect(sceneModel(energyWeather(clear), "grid")).toBe("exchange-snow");
    expect(sceneModel(energyWeather({ ...clear, stale: true }), "grid")).toBe("exchange");
  });

  it("follows current daylight and cloud cover independently of power and the daily forecast", () => {
    expect(energyWeather(weather("clear", 0))).toMatchObject({ dark: false, orb: true, cover: 0 });
    expect(energyWeather(weather("clear", 0, false))).toMatchObject({ dark: true, orb: true });
    expect(energyWeather(weather("overcast", 100, false))).toMatchObject({ dark: true, orb: false });
    expect(energyWeather(weather("overcast"))).toMatchObject({ orb: false, cover: 1 });
    expect(energyWeather(weather("partly-cloudy", 68)).cover).toBeGreaterThan(
      energyWeather(weather("partly-cloudy", 38)).cover,
    );
  });

  it("leaves the sky neutral if the current report is missing or out of date", () => {
    const storm = weather("thunderstorm-hail", 100, false);
    for (const report of [
      null,
      { ...storm, configured: false },
      { ...storm, stale: true },
      { ...storm, unavailable: true },
      { ...storm, current: undefined },
      weather("unknown"),
      weather("unavailable"),
    ]) {
      const sky = energyWeather(report);
      expect(sky).toMatchObject({ orb: false, thunder: false, cover: 0, fall: "none" });
      expect(sky.assets.size).toBe(0);
    }
  });

  it("separates frost, rain, snow, ice and thunderstorms", () => {
    expect(energyWeather(weather("fog"))).toMatchObject({ fog: true, winter: false });
    expect(energyWeather(weather("rime-fog"))).toMatchObject({ fog: true, winter: true, fall: "none" });
    expect(energyWeather(weather("snow-grains")).fall).toBe("grains");
    expect(energyWeather(weather("snow-showers"))).toMatchObject({ winter: true, orb: true });
    expect(energyWeather(weather("rain-showers"))).toMatchObject({ wet: true, orb: true });
    expect(energyWeather(weather("freezing-drizzle"))).toMatchObject({ icy: true, fall: "drizzle" });
    expect(energyWeather(weather("freezing-rain"))).toMatchObject({ icy: true, fall: "rain" });
    expect(energyWeather(weather("thunderstorm-hail"))).toMatchObject({
      thunder: true,
      fall: "hail",
      winter: false,
    });
    expect(energyWeather(weather("thunderstorm")).assets.has("fork")).toBe(true);
    expect(energyWeather(weather("rain")).assets.has("fork")).toBe(false);
  });

  it("varies drift and intensity from the reported wind and precipitation", () => {
    const rain = weather("rain");
    Object.assign(rain.current!, { weather_code: 61, wind_mph: 3 });
    const light = energyWeather(rain);
    Object.assign(rain.current!, { weather_code: 65, wind_mph: 39 });
    const heavy = energyWeather(rain);
    expect(heavy.intensity).toBeGreaterThan(light.intensity);
    expect(heavy.winds.surface.east).toBeGreaterThan(light.winds.surface.east);
    expect(heavy.winds.surface.east).toBeCloseTo(39 * .44704);
  });
});
