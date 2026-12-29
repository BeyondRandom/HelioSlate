import type { EnergyWeather, LandscapeView } from "./energyWeather";
import type { Drift } from "./sceneWind";
import { discharge, weatherBrush } from "./weatherScene";

type Brush = ReturnType<typeof weatherBrush>;
export type Pulse = (x: number, y: number, color: string, strength: number) => void;
const { sin, cos, PI } = Math;
const unit = (n: number) => Math.max(0, Math.min(1, n));
const fract = (x: number) => x - Math.floor(x);
// A bank only recycles once its entire silhouette is beyond the canvas.
const wrap = (x: number, width: number, pad: number) =>
  fract((x + pad) / (width + 2 * pad)) * (width + 2 * pad) - pad;

function clouds(ctx: CanvasRenderingContext2D, { sprite }: Brush, sky: EnergyWeather, t: number,
                drift: Drift, grid: boolean, width: number) {
  const { cover, cloudLayer, fog, dark } = sky;
  const dense = unit((cover - .27) / .65);
  const opacity = (dark ? .72 : 1) * (fog ? .36 : 1);
  for (const far of [true, false]) {
    const flow = far ? drift.far : drift.near;
    const count = far ? 3 + Math.round(3 * dense) : cover < .32 ? 0 : 3 + Math.round(3 * dense);
    const pad = far ? 102 : 148;
    const offset = grid ? (far ? 92 : 242) : (far ? 236 : 155 - 52 * dense);
    for (let i = 0; i < count; i++) {
      const seed = i * 4.81 + (grid ? 1.9 : .1) + (far ? 2.56 : 0);
      const x = wrap(offset + i * (width + 2 * pad) / count + flow.x * width, width, pad);
      // A headwind changes apparent size and height, even when there is
      // little sideways travel. Fade out the ends of each depth cycle.
      const depth = fract(.5 + flow.depth + .37 * sin(seed) + (far ? .09 : 0));
      const alpha = unit(Math.min(depth, 1 - depth) * 6);
      const y = (far ? 36 : 64 - 11 * dense) + (grid ? -6 : 0) + 10 * sin(seed)
        + (depth - .5) * 35 + 1.6 * sin(t * .24 + seed);
      const w = (far ? 81 + cover * 71 : 115 + dense * 89)
        * (1.16 - depth * .34 + .11 * cos(seed * 1.7));
      if (x < -w / 2 || x > width + w / 2 || alpha < .01) continue;
      ctx.save();
      ctx.translate(x, y);
      ctx.scale(i % 2 ? 1 : -1, (far ? .54 : .71) + .09 * sin(seed * 2.2));
      sprite(cloudLayer, 0, 0, w, t / (far ? 43 : 29) + seed,
        alpha * opacity * (far ? .36 + .35 * cover : .95), 0, (far ? "far" : "near") + i);
      ctx.restore();
    }
  }
}

// The same moving density field serves as the visible fog and a light mask.
// Each stratum has its own depth, height, and drift. Grid has an extra wisp
// across the suspended wires, while Overview has a low bank by the outlets.
function mist({ sprite }: Brush, sky: EnergyWeather, t: number, drift: Drift, grid: boolean, front: boolean) {
  const width = grid ? 704 : 720;
  const levels = front ? (grid ? [91, 143, 188] : [125, 177, 220]) : [70, 122];
  for (let layer = 0; layer < levels.length; layer++) {
    for (let i = 0; i < 3; i++) {
      const seed = layer * 2.23 + i * 4.19 + (grid ? 1.2 : 0) + (front ? .45 : 2.4);
      const phase = seed + t * .17 + drift.surface.depth * 2 * PI;
      const travel = drift.surface.x * width * (.56 + layer * .16) * (front ? 1 : .67);
      const x = wrap(83 + 406 * i + layer * 166 + travel + 14 * sin(phase), width, 250);
      const y = levels[layer] + 10 * sin(phase) + 5 * cos(phase * 1.37);
      const opacity = sky.density * (front ? .66 + .21 * cos(phase * 1.67) : .94);
      sprite((i + layer) % 2 ? "haze" : "mist", x, y, 448 + 37 * cos(phase), 0, opacity, .085 * sin(phase));
    }
  }
}

const sparkles = {
  overview: [[84, 116], [204, 157], [343, 84], [443, 146], [561, 81], [644, 153]],
  grid: [[66, 83], [137, 44], [206, 114], [524, 172], [581, 57], [639, 98]],
};
function iceLight({ sprite, halo }: Brush, view: LandscapeView, t: number) {
  for (const [x, y] of sparkles[view]) {
    const light = ((1 + sin(t * 1.68 + x)) / 2) ** 3;
    halo(x, y, 14, "#77dcff", light * .31);
    sprite("star", x, y, 6 + light * 9, 0, light * .87);
  }
}

const particles = Array.from({ length: 172 }, (_, i) => ({
  x: fract(i * .618034),
  z: fract(i * .754878 + .1),
  phase: fract(i * .358841 + .36),
}));

function precipitation({ sprite }: Brush, sky: EnergyWeather, t: number, grid: boolean, front: boolean) {
  const { fall, snow, icy, intensity, thunder, showers } = sky;
  const width = grid ? 704 : 720;
  const drizzle = fall === "drizzle";
  const count = Math.round((snow ? 63 : thunder ? 108 : drizzle ? 65 : 91) * intensity * (showers ? .72 : 1));
  const cross = sky.winds.surface.east;
  const lean = (snow ? 89 : 71) * Math.tanh(cross / (snow ? 6 : 12));
  for (let i = 0; i < count; i++) {
    const { x, z, phase } = particles[i];
    if (front !== (z > .72)) continue;
    const ice = icy && i % (thunder ? 3 : 5) === 0;
    const duration = (snow ? 4.5 : drizzle ? 1.84 : ice ? 1.3 : 1.13) * (1.23 - .45 * z);
    const p = fract(phase + t / duration);
    const start = (grid ? 28 : 45) + 26 * phase;
    const end = (front ? 198 : 170) + 16 * sin(i * 7.16);
    const drift = lean + 3 * sin(t * .78 + z);
    const dx = width * fract(x + (drift * (p - .34) + (snow ? 9 * sin(phase * 14 + t * 1.68) : 0)) / width);
    const y = start + (end - start) * (ice ? p * (.51 + .49 * p) : p);
    const alpha = Math.min(1, p * 6, (1 - p) * 6) * unit(Math.min(dx, width - dx) / 26);
    if (snow) {
      if (fall === "snow" && i % 4 === 2) {
        sprite("snow", dx, y, 9 + 10 * z, phase + t / 7, alpha * .94);
      } else sprite("grain", dx, y, 2.8 + z * 4.1, 0, alpha * .9);
    } else if (ice) {
      sprite("hail", dx, y, 5 + 7 * z, phase + t / 2, alpha * .88);
    } else {
      const size = (drizzle ? 1.7 : 2.6) + z * (drizzle ? 1.2 : 2.1);
      sprite("streak", dx, y, size, 0, alpha * (front ? .47 : .61), -Math.atan(drift / (end - start)));
    }
  }
}

export function paintLandscape(ctx: CanvasRenderingContext2D, sky: EnergyWeather, t: number,
                               view: LandscapeView, drift: Drift, front: boolean) {
  const brush = weatherBrush(ctx, true);
  const grid = view === "grid";
  if (grid) t += 3.18;
  if (!front && sky.cover) clouds(ctx, brush, sky, t, drift, grid, grid ? 704 : 720);
  if (!front && sky.fog) mist(brush, sky, t, drift, grid, false);
  if (sky.fall !== "none") precipitation(brush, sky, t, grid, front);
  if (front && (sky.glaze || (sky.winter && sky.fog))) iceLight(brush, view, t);
  if (!front && sky.thunder) {
    const { intensity, side } = discharge(t);
    if (intensity < .001) return;
    const x = grid ? 371 + side * 118 : side === 1 ? 222 : 498 + side * 23;
    brush.halo(x, 83, 119, "#a299ff", intensity * .81);
    brush.halo(x, 102, 56, "#c1e9ff", intensity * .64);
    brush.sprite("fork", x, 100, 101, 0, intensity, side * .17);
  }
}

// The same moving wisps mask the light and veil the cables. Both buffers
// stay at logical resolution and are only allocated in fog. No pixel reads.
export function fogLayer(width: number, height: number) {
  function layer() {
    const buffer = document.createElement("canvas");
    buffer.width = width;
    buffer.height = height;
    return buffer.getContext("2d")!;
  }
  const density = layer();
  const light = layer();
  const vapor = weatherBrush(density, true);
  const glow = weatherBrush(light, true);
  function pulse(x: number, y: number, color: string, strength: number) {
    glow.halo(x, y, 47, color, .94 * strength);
    glow.halo(x, y, 22, color, .85 * strength);
  }
  function paint(ctx: CanvasRenderingContext2D, sky: EnergyWeather, t: number, view: LandscapeView, drift: Drift) {
    density.clearRect(0, 0, width, height);
    mist(vapor, sky, t, drift, view === "grid", true);
    light.globalCompositeOperation = "destination-in";
    light.drawImage(density.canvas, 0, 0);
    light.globalCompositeOperation = "source-over";
    ctx.save();
    ctx.globalAlpha = sky.dark ? .37 : .53;
    ctx.drawImage(density.canvas, 0, 0);
    ctx.globalCompositeOperation = "screen";
    ctx.globalAlpha = .8;
    ctx.drawImage(light.canvas, 0, 0);
    ctx.restore();
    light.clearRect(0, 0, width, height);
  }
  return { pulse, paint };
}
