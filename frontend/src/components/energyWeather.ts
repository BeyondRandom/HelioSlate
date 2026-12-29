import type { WeatherResponse, WeatherConditionKey } from "../types";
import type { Asset } from "./weatherScene";
import { sceneWind } from "./sceneWind";

type Precipitation = "none" | "drizzle" | "rain" | "snow" | "grains" | "hail";

type Atmosphere = {
  cover: number;
  fall?: Precipitation;
  fog?: boolean;
  icy?: boolean;
  thunder?: boolean;
  showers?: boolean;
};

// Cover is expressed as a fraction. These defaults also work when the
// weather station provides only a condition code and no cloud percentage.
const conditions: Record<WeatherConditionKey, Atmosphere> = {
  clear: { cover: 0 },
  "mainly-clear": { cover: 0.19 },
  "partly-cloudy": { cover: 0.53 },
  overcast: { cover: 1 },
  fog: { cover: 0.72, fog: true },
  "rime-fog": { cover: 0.85, fog: true, icy: true },
  drizzle: { cover: 0.8, fall: "drizzle" },
  "freezing-drizzle": { cover: 0.83, fall: "drizzle", icy: true },
  rain: { cover: 0.94, fall: "rain" },
  "freezing-rain": { cover: 0.96, fall: "rain", icy: true },
  snow: { cover: 0.93, fall: "snow" },
  "snow-grains": { cover: 0.88, fall: "grains" },
  "rain-showers": { cover: 0.55, fall: "rain", showers: true },
  "snow-showers": { cover: 0.55, fall: "snow", showers: true },
  thunderstorm: { cover: 1, fall: "rain", thunder: true },
  "thunderstorm-hail": { cover: 1, fall: "hail", thunder: true, icy: true },
  unknown: { cover: 0 },
  unavailable: { cover: 0 },
};

const unit = (n: number) => Math.max(0, Math.min(1, n));

export function energyWeather(report: WeatherResponse | null) {
  const current = report?.configured && !report.stale && !report.unavailable ? report.current : undefined;
  const key = current?.condition_key ?? "unavailable";
  const spec = conditions[key] ?? conditions.unknown;
  const dayKnown = current != null && key !== "unavailable";
  const dark = dayKnown && current.is_day === false;
  const known = dayKnown && key !== "unknown" && key in conditions;
  const { fog = false, thunder = false, icy = false, showers = false, fall = "none" } = spec;
  const measured = current?.cloud_cover_percent;
  const cloud = measured != null && Number.isFinite(measured) ? unit(measured / 100) : spec.cover;
  // Weather codes describe the scene even when individual measurements
  // disagree. Keep a break in the clouds for intermittent showers.
  const cover = !known
    ? 0
    : key === "clear"
      ? 0
      : key === "mainly-clear"
        ? Math.min(0.3, Math.max(0.12, cloud))
        : key === "partly-cloudy"
          ? Math.min(0.79, Math.max(0.35, cloud))
          : showers
            ? Math.min(0.76, Math.max(0.48, cloud))
            : Math.max(spec.cover - 0.09, cloud);
  const orb = known && (cover < 0.8 || fog) && !thunder && (fall === "none" || showers);
  const snow = fall === "snow" || fall === "grains";
  const code = current?.weather_code ?? -1;
  const amount = current?.precipitation_in;
  const intensity = [51, 56, 61, 66, 71, 80, 85, 96].includes(code)
    ? 0.62
    : [55, 65, 75, 82, 99].includes(code)
      ? 1.45
      : amount != null && amount > 0
        ? 0.85 + unit(amount / 0.15) * 0.55
        : 1;
  const winds = sceneWind(known ? current : undefined);
  const visibility = current?.visibility_m;
  const density = fog ? (visibility == null ? 0.72 : 0.36 + 0.64 * unit(1 - visibility / 1100)) : 0;
  const ground = current?.ground_temperature_f;
  const dew = current?.dew_point_f;
  // Ground frost can occur in clear weather. Require both cold ground
  // and moisture at the surface rather than assuming any cold day is frosty.
  const frost = known && !thunder && (icy || (ground != null && dew != null && ground <= 32 && dew >= ground));
  const winter = snow || (known && (current?.snow_depth_m ?? 0) >= 0.005);
  const glaze = frost && !winter;
  const cloudLayer: Asset =
    thunder || (dark && cover > 0.6) ? "storm" : dark || (!snow && cover > 0.65 && !fog) ? "blue" : "cloud";
  const assets = new Set<Asset>();
  if (cover > 0) assets.add(cloudLayer);
  if (fog) {
    assets.add("mist");
    assets.add("haze");
  }
  if (thunder) assets.add("fork");
  if (fall !== "none") {
    assets.add(snow ? "grain" : "streak");
    if (icy) assets.add("hail");
    if (fall === "snow") assets.add("snow");
  }
  if (glaze || (fog && winter)) assets.add("star");
  const wet = !winter && !thunder && (fall !== "none" || cover >= 0.8);
  return {
    key,
    dark,
    cover,
    orb,
    fog,
    thunder,
    icy,
    winds,
    density,
    snow,
    glaze,
    winter: winter || (icy && fog),
    wet,
    fall,
    showers,
    intensity,
    cloudLayer,
    assets,
  };
}

export type EnergyWeather = ReturnType<typeof energyWeather>;

export type LandscapeView = "overview" | "grid";

export function sceneModel(sky: EnergyWeather, view: LandscapeView) {
  if (view === "grid") {
    if (sky.glaze) return "exchange-ice";
    if (sky.winter) return sky.dark ? "exchange-snow-night" : "exchange-snow";
    if (sky.dark) return "exchange-night";
    return sky.wet || sky.thunder ? "exchange-rain" : "exchange";
  }
  if (sky.glaze) return "valley-ice";
  if (sky.winter) return sky.dark ? "winter-night" : "winter-day";
  if (sky.dark) return "night";
  return sky.wet || sky.thunder ? "rainlight" : "day";
}
