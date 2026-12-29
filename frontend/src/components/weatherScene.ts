import type { WeatherConditionKey as Condition } from "../types";
import sheets from "../assets/weather/index.json";

export type Asset = keyof typeof sheets;
const images = new Map<Asset, HTMLImageElement>();
const pending = new Map<Asset, Promise<void>>();

// One decoded copy per sheet. Only fetch assets needed by this household's
// current conditions and visible forecast, even if several days share a sky.
export function loadSheet(id: Asset): Promise<void> {
  if (images.has(id)) return Promise.resolve();
  const active = pending.get(id);
  if (active) return active;
  const image = new Image();
  image.src = new URL(`../assets/weather/${id}.webp`, import.meta.url).href;
  const job = image
    .decode()
    .then(() => {
      images.set(id, image);
    })
    .finally(() => pending.delete(id));
  pending.set(id, job);
  return job;
}

export function weatherAssets(key: Condition, day: boolean): Asset[] {
  const light = day ? "cloud" : "blue";
  const dark = day ? "blue" : "storm";
  const sky: Asset[] = day ? [] : ["star"];
  const orb: Asset[] = day ? ["sun", "rays"] : ["moon"];
  switch (key) {
    case "unknown":
      return ["query"];
    case "unavailable":
      return ["sad", "drop"];
    case "clear":
      return [...orb, "star"];
    case "partly-cloudy":
    case "mainly-clear":
      return [...orb, ...sky, light];
    case "overcast":
      return [...sky, dark, light];
    case "fog":
      return [...sky, day ? "sun" : "moon", "pine", "mist", "haze"];
    case "rime-fog":
      return [day ? "sun" : "moon", "rime", "mist", "haze", "star", "snow"];
    case "snow-grains":
      return [...sky, light, "grain"];
    case "snow":
      return [...sky, light, "grain", "snow"];
    case "snow-showers":
      return [...orb, ...sky, light, "grain", "snow"];
    case "drizzle":
      return [...sky, light, "streak"];
    case "rain-showers":
      return [...orb, ...sky, light, "streak"];
    case "rain":
      return [...sky, dark, "storm", "streak"];
    case "freezing-drizzle":
    case "freezing-rain":
      return [key === "freezing-drizzle" ? light : dark, "storm", "streak", "snow", "star", "hail"];
    case "thunderstorm":
      return [...sky, "storm", "fork", "streak"];
    case "thunderstorm-hail":
      return [...sky, "storm", "fork", "streak", "hail"];
  }
}

export function sheetsReady(ids: Iterable<Asset>) {
  return Array.from(ids).every(id => images.has(id));
}

export async function loadWeather(key: Condition, day: boolean) {
  await Promise.all(weatherAssets(key, day).map(loadSheet));
}

const TAU = Math.PI * 2,
  sin = Math.sin,
  cos = Math.cos;
const fract = (x: number) => x - Math.floor(x);
const clamp = (x: number) => Math.max(0, Math.min(1, x));
function split(x: number) {
  return fract(Math.sin(x * 123.541 + 5.14) * 3434.945);
}
const ease = (x: number) => {
  const u = clamp(x);
  return u * u * (3 - 2 * u);
};
const fade = (progress: number, enter: number, leave: number) =>
  ease(progress / enter) * ease((1 - progress) / leave);
// Separate layers keep a larger sprite's previous pixels out of the sampling
// border of a smaller one. A transparent gutter also keeps subpixel edges clean.
const layers = new Map<string, CanvasRenderingContext2D>();
function blendLayer(w: number, h: number, slot: string) {
  const key = w + "x" + h + slot;
  const prior = layers.get(key);
  if (prior) return prior;
  const layer = document.createElement("canvas");
  layer.width = w + 4;
  layer.height = h + 4;
  const ctx = layer.getContext("2d")!;
  layers.set(key, ctx);
  return ctx;
}
// Three spaced strikes, with a brief attack and a longer tail. Both the bolt
// and the light it casts go fully dark for the interval between strikes.
export function discharge(t: number) {
  const loop = t % 11.8;
  const which = loop >= 8.25 ? 2 : loop >= 4.65 ? 1 : 0;
  const since = loop - [0.42, 4.65, 8.25][which];
  const width = [0.92, 0.73, 1.02][which];
  const intensity = ease(since / 0.075) * (1 - ease((since - 0.205) / (width - 0.205)));
  return { intensity, side: [0, 1, -1][which] };
}
// Both the forecast illustrations and the miniature landscape use the same
// decoded frames, alpha blending and scratch canvases.
const lastBlend = new WeakMap<CanvasRenderingContext2D, number>();

export function weatherBrush(ctx: CanvasRenderingContext2D, tiny: boolean) {
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = "low";
  function sprite(id: Asset, x: number, y: number, width: number, frame = 0, opacity = 1, angle = 0, slot = "") {
    if (opacity <= 0.002 || width < 0.01) return;
    const sheet = sheets[id],
      im = images.get(id);
    if (!im) return;
    const { w, h, n, cols } = sheet;
    const index = fract(frame) * n,
      f = Math.floor(index),
      a = index - f;
    const height = (width * h) / w;
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(angle);
    ctx.globalAlpha = clamp(opacity);
    if (n > 1) {
      // Blend adjacent ray-traced poses in premultiplied alpha, including the wrap.
      // Keep the blend dimensions constant while a sprite breathes.
      const dw = tiny
        ? Math.min(
            w,
            (
              {
                cloud: 177,
                blue: 177,
                storm: 177,
                sad: 177,
                moon: 145,
                rays: 162,
                snow: 64,
                hail: 48,
              } as Record<string, number>
            )[id] || w,
          )
        : w;
      const dh = Math.round((dw * h) / w);
      // Cloud silhouettes morph slowly. Reuse the blended pose between
      // changes while still moving the sprite on every display refresh.
      const mix = blendLayer(dw, dh, slot ? id + slot : "");
      const pose = Math.floor(index * 16);
      if (!slot || lastBlend.get(mix) !== pose) {
        const blend = slot ? (pose % 16) / 16 : a;
        mix.clearRect(0, 0, dw + 4, dh + 4);
        mix.globalCompositeOperation = "source-over";
        mix.globalAlpha = 1 - blend;
        mix.drawImage(im, (f % cols) * w, Math.floor(f / cols) * h, w, h, 2, 2, dw, dh);
        const k = (f + 1) % n;
        mix.globalCompositeOperation = "lighter";
        mix.globalAlpha = blend;
        mix.drawImage(im, (k % cols) * w, Math.floor(k / cols) * h, w, h, 2, 2, dw, dh);
        if (slot) lastBlend.set(mix, pose);
      }
      ctx.drawImage(mix.canvas, 2, 2, dw, dh, -width / 2, -height / 2, width, height);
    } else {
      ctx.drawImage(im, (f % cols) * w, Math.floor(f / cols) * h, w, h, -width / 2, -height / 2, width, height);
    }
    ctx.restore();
  }
  function halo(x: number, y: number, r: number, color: string, a: number) {
    const g = ctx.createRadialGradient(x, y, 0, x, y, r);
    g.addColorStop(0, color + "f5");
    g.addColorStop(0.45, color + "66");
    g.addColorStop(1, color + "00");
    ctx.globalAlpha = clamp(a);
    ctx.fillStyle = g;
    ctx.fillRect(x - r, y - r, r * 2, r * 2);
    ctx.globalAlpha = 1;
  }
  return { sprite, halo };
}

export function paint(
  ctx: CanvasRenderingContext2D,
  key: Condition,
  day: boolean,
  t: number,
  tiny: boolean,
  extra: number,
) {
  const phase = (t * TAU) / 8 + extra;
  const { sprite, halo } = weatherBrush(ctx, tiny);
  function star(x: number, y: number, size: number, seed: number) {
    const f = 0.67 + 0.33 * cos(phase * ((seed % 2) + 2) + seed * 5.35);
    halo(x, y, size * 1.2, "#90cfff", f * 0.29);
    sprite("star", x, y, size * (0.68 + 0.35 * f), 0, 0.6 + f * 0.4, 0.12 * sin(phase + seed));
  }
  function orb(x: number, y: number, d: number) {
    y += sin(phase) * 3.5;
    if (day) {
      halo(x, y, d * 1.04, "#ffa321", 0.48 + 0.11 * cos(phase * 2));
      halo(x, y, d * 0.73, "#ffb741", 0.79);
      sprite("rays", x, y, d * 1.62 * (1 + 0.021 * sin(2 * phase)), t / 6);
      sprite("sun", x, y, d * 1.11);
      halo(x - 0.14 * d, y - 0.16 * d, d * 0.55, "#ffed79", 0.25);
    } else {
      halo(x, y, d * 0.94, "#649bff", 0.55);
      sprite("moon", x, y, d * 1.08, t / 8);
      star(x + d * 0.18, y - d * 0.155, d * 0.245, 1);
      star(x + d * 0.37, y - d * 0.345, d * 0.11, 4);
    }
  }
  function cloud(mat: Asset, x: number, y: number, w: number, seed = 0, alpha = 1) {
    const p = phase + seed;
    const shift = seed ? 9 : 6;
    sprite(mat, x + shift * sin(p), y + 3 * cos(2 * p), w, p / TAU, alpha, 0.022 * sin(p));
  }
  function vapor(icy: boolean) {
    const tree = icy ? "rime" : "pine";
    const drift = phase * 0.79;
    // Shallow, overlapping banks move past different rows of trees. No hard
    // edge underneath the fog and no falling flakes for frozen fog.
    const fog = (i: number, x: number, y: number, w: number, amount: number, speed: number) => {
      const p = drift * speed + i * 2.31;
      sprite(
        i % 2 ? "mist" : "haze",
        x + sin(p) * (8 + speed * 7),
        y + sin(p * 1.5) * 2.4,
        w,
        0,
        amount * (0.94 + 0.06 * cos(p * 1.8)),
        0.04 * sin(p * 0.6),
      );
    };
    const light = day && !icy;
    halo(124, 97, 119, light ? "#ffc868" : "#87cbff", 0.36);
    halo(149, 143, 132, icy ? "#4abff7" : "#9ddaff", 0.36);
    const sy = 80 + sin(drift) * 2;
    if (day) {
      halo(122, sy, 72, light ? "#ffcb67" : "#d4eeff", 0.7);
      sprite("sun", 122, sy, 90, 0, icy ? 0.56 : 0.94);
    } else {
      sprite("moon", 121, sy, 94, t / 8, 0.91);
    }
    fog(0, 127, 94, 222, 0.65, 0.65);
    sprite(tree, 112, 139, 66, 0, 0.48);
    sprite(tree, 207, 104, 72, 0, 0.59);
    fog(1, 150, 114, 278, 0.7, 0.82);
    sprite(tree, 171, 123, 113, 0, 0.99);
    sprite(tree, 78, 143, 78, 0, 0.93);
    fog(2, 132, 148, 270, 0.91, 1);
    sprite(tree, 213, 150, 62, 0, 0.9);
    fog(3, 174, 164, 252, 0.98, 1.36);
    fog(6, 154, 177, 264, 0.77, 1.14);
    fog(4, 137, 184, 270, 0.98, 1.62);
    fog(5, 133, 196, 194, 0.72, 1.98);
    if (icy) {
      star(173, 55, 25, 2);
      star(92, 137, 17, 5);
      star(218, 131, 15, 7);
      sprite("snow", 110 + sin(drift) * 2, 174, 53, t / 10);
    }
  }
  const storm = key.startsWith("thunderstorm"),
    freezing = key.startsWith("freezing-"),
    shower = key.endsWith("-showers");
  const drizzle = key.endsWith("drizzle"),
    snow = key.startsWith("snow"),
    grains = key === "snow-grains";
  const fog = key === "fog" || key === "rime-fog",
    clear = key === "clear",
    fair = key === "mainly-clear";
  const rest = key === "unavailable" || key === "unknown";
  const light = day ? "cloud" : "blue",
    dark = day ? "blue" : "storm";
  if (!day && !rest) {
    [
      [43, 75, 15],
      [76, 37, 9],
      [221, 41, 19],
      [259, 90, 11],
      [40, 164, 9],
      [246, 170, 14],
      [177, 22, 10],
    ].forEach(([x, y, w], j) => star(x, y, w, j));
  }
  const { intensity: flash, side } = storm
    ? discharge(t + (tiny && key === "thunderstorm-hail" ? 1.56 : 0))
    : { intensity: 0, side: 0 };
  if (clear || fair || key === "partly-cloudy") {
    if (clear) {
      orb(150, 121, day ? 133 : 172);
      if (day) {
        star(51, 60, 15, 2);
        star(250, 159, 17, 3);
        star(68, 190, 9, 4);
      }
    } else if (fair) {
      orb(128, 106, day ? 116 : 144);
      cloud(light, 196, 171, 140, 0.52);
    } else {
      orb(101, 88, day ? 95 : 119);
      halo(174, 157, 119, day ? "#62b3ff" : "#638afa", 0.18);
      cloud(light, 168, 148, 234);
      if (day) halo(109 + 4 * sin(phase), 106, 49, "#ffd073", 0.25);
    }
  } else if (rest) {
    halo(148, 120, 136, "#67b4f7", 0.22);
    if (key === "unavailable") {
      cloud("sad", 147, 106, 233);
      const p = fract(t / 3.2 + 0.25);
      sprite(
        "drop",
        176 + 7 * sin(phase) + 4 * sin(p * 4),
        133 + 4 * cos(phase * 2) + 90 * p * p * p,
        23 * (0.45 + 0.55 * clamp(p * 4)),
        0,
        clamp((1 - p) * 6),
      );
    } else {
      sprite("query", 150, 122 + 4 * sin(phase), 146, 0, 1, 0.04 * sin(phase));
    }
  } else if (key === "overcast") {
    halo(155, 116, 140, "#6697cf", 0.27);
    cloud(dark, 179, 92, 213, 2.75);
    cloud(light, 132, 151, 240);
  } else if (fog) {
    vapor(key === "rime-fog");
  } else {
    const hailStorm = key === "thunderstorm-hail";
    const count = storm ? 19 : grains ? 16 : snow ? (shower ? 8 : 9) : drizzle ? 21 : shower ? 15 : 24;
    const width = storm ? 233 : shower ? 207 : 225;
    if (shower) orb(100, 73, day ? 72 : 95);
    else if (storm || key === "rain" || freezing) cloud("storm", 177, 69, 166, 2.6);
    halo(151, 113, 134, storm ? "#8e80ff" : snow ? "#84efff" : "#3eabff", 0.2 + flash * 0.25);
    const cy = shower ? 99 : 86;
    function precip(j: number) {
      const ice = (freezing && j % 4 === 1) || (hailStorm && j % 3 === 1);
      const z = split(j * 2 + 9);
      const period = snow ? 3.4 + z * 0.81 : ice ? 1.14 + z * 0.26 : drizzle ? 1.9 + z * 0.51 : 1.04 + z * 0.36;
      const p = fract(t / period + j * 0.381966 + extra + split(j + 12) * 0.104);
      const a = fade(p, 0.205, 0.245);
      // A nearly uniform fall speed, with varying depth and a shared, gentle wind.
      // The cycle restarts behind the lower edge of the cloud at zero opacity.
      const x = (shower ? 176 : 150) + ((j + 0.5) / count - 0.5) * (shower ? 149 : 175) + 4 * sin(j * 5.6);
      const y0 = cy + 14 + 7 * z;
      const d = 229 - y0 - 6 * split(j + 7);
      if (snow) {
        const y = y0 + d * p;
        const drift = x + sin(t * (1.6 + z) + j * 1.928) * (6 + z * 6) + (shower ? -12 : 3) * p;
        if (grains || j % 3 === 0) sprite("grain", drift, y, grains ? 6 + z * 5 : 8 + z * 4, 0, a);
        else
          sprite(
            "snow",
            drift,
            y,
            (tiny ? 32 : 27) + z * 11,
            ((j % 2 === 0 ? 1 : -1) * t) / (3 + z * 2) + z,
            a,
          );
      } else if (ice) {
        const drop = Math.min(1, p / 0.785);
        const rebound = clamp((p - 0.785) / 0.215);
        const y = y0 + d * (0.4 * drop + 0.6 * drop * drop) - 4 * rebound * (1 - rebound) * 12;
        sprite(
          "hail",
          x + 7 - 22 * p,
          y,
          (hailStorm ? 19 : drizzle ? 11 : 14) + z * 6,
          p + z,
          fade(p, 0.23, 0.13),
        );
      } else {
        const depth = 1 - z;
        const w = (drizzle ? 3.8 + 2.2 * depth : 5.2 + 5.7 * depth) * (tiny ? 1.2 : 1);
        const run = (shower ? 47 : drizzle ? 11 : storm ? 33 : 23) + 4 * sin(phase * 1.12) + 3 * depth;
        const y = y0 + d * p;
        const drift = x + 4 * sin(phase + 1.3) + run * (0.18 - p);
        sprite("streak", drift, y, w, 0, a * (0.56 + 0.44 * depth), Math.atan(run / d));
      }
    }
    for (let j = 0; j < count; j++) precip(j);
    const front = storm ? "storm" : snow || shower || drizzle ? light : dark;
    cloud(front, shower ? 171 : 146, cy, width);
    if (hailStorm) {
      for (let j = 0; j < 4; j++) {
        const p = fract(t / 1.5 + j * 0.25);
        const rebound = clamp((p - 0.74) / 0.26);
        const y = 121 + 94 * Math.min(1, p / 0.74) ** 2 - 4 * rebound * (1 - rebound) * 17;
        sprite(
          "hail",
          [72, 107, 205, 241][j] - 14 * p,
          y,
          (tiny ? 28 : 24) - (j % 2) * 5,
          p + j * 0.27,
          fade(p, 0.17, 0.14),
        );
      }
    }
    if (freezing) {
      sprite("snow", 204, 159 + 3 * sin(phase), drizzle ? 43 : 48, t / 6);
      star(181, 142, 14, 2);
    }
    if (storm && flash > 0.001) {
      const x = 151 + side * 19;
      halo(x, 111, 84, "#b6d5ff", flash * 0.73);
      halo(x, 150, 59, "#ffbc37", flash * 0.56);
      sprite("fork", x, 162, 116, 0, flash, 0.032 - side * 0.18);
      halo(x, 161, 32, "#fff2ac", 0.22 * flash);
    }
  }
}
