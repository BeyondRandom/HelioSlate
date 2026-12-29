import type { WeatherCurrent } from "../types";
import type { LandscapeView } from "./energyWeather";

type Velocity = { east: number; north: number; span: number };

// Meteorological bearings describe where the air comes FROM. Both cameras
// look north. Distances are metres and the visual span widens with altitude.
function velocity(mph: number | null | undefined, from: number | null | undefined, span: number): Velocity {
  const speed = mph != null && Number.isFinite(mph) && mph > 0 ? mph * 0.44704 : 0;
  // Older hosts reported only speed. Use a lateral view in that case.
  const angle = ((from != null && Number.isFinite(from) ? from : 270) * Math.PI) / 180;
  return { east: -speed * Math.sin(angle), north: -speed * Math.cos(angle), span };
}

export function sceneWind(current?: WeatherCurrent | null) {
  const { wind_mph, wind_direction_deg, cloud_winds = [] } = current ?? {};
  const surface = velocity(wind_mph, wind_direction_deg, 310);
  // The two best covered, above-ground levels supply near and distant
  // winds. With one level available both banks follow the same air mass.
  const layers = [...cloud_winds]
    .sort((a, b) => b.cover_percent - a.cover_percent)
    .slice(0, 2)
    .sort((a, b) => b.pressure_hpa - a.pressure_hpa);
  function cloud(index: number) {
    const layer = layers[index] ?? layers[0];
    const scale = layer ? (1000 / layer.pressure_hpa) ** 1.45 : 1;
    const span = (index === 0 ? 610 : 990) * scale;
    return layer ? velocity(layer.wind_mph, layer.direction_deg, span)
      : velocity(wind_mph, wind_direction_deg, span);
  }
  return { near: cloud(0), far: cloud(1), surface };
}

export function newDrift() {
  return { near: { x: 0, depth: 0 }, far: { x: 0, depth: 0 }, surface: { x: 0, depth: 0 } };
}
export type Drift = ReturnType<typeof newDrift>;
const planes = ["near", "far", "surface"] as const;

// Integrating rather than multiplying by elapsed time avoids teleporting
// clouds when a new report changes wind speed or reverses its direction.
export function advanceWind(drift: Drift, winds: ReturnType<typeof sceneWind>, dt: number, view: LandscapeView) {
  if (!dt) return;
  for (const plane of planes) {
    const { east, north, span } = winds[plane];
    const step = dt / (span * (view === "grid" ? 0.89 : 1));
    drift[plane].x += east * step;
    drift[plane].depth += north * step;
  }
}
