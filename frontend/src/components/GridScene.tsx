import { useRef } from "react";
import { flowSpeed } from "./energyPaths";
import type { WeatherResponse } from "../types";
import { useForeground, useLandscape } from "./Landscape";
import type { Pulse } from "./landscapePaint";
import "./gridScene.css";

// Endpoints and midspan sag projected from the two Blender conductors,
// in the same orthographic plane as the model (704 × 230).
const wires = [
  { x: 219.36, y: 64.14, endX: 569.11, endY: 63.84, sag: 30.45 },
  { x: 219.36, y: 96.09, endX: 557.91, endY: 94.32, sag: 28.56 },
] as const;

function halo(ctx: CanvasRenderingContext2D, x: number, y: number, r: number, color: string) {
  const paint = ctx.createRadialGradient(x, y, 0, x, y, r);
  paint.addColorStop(0, color);
  paint.addColorStop(.29, color + "73");
  paint.addColorStop(1, color + "00");
  ctx.fillStyle = paint;
  ctx.fillRect(x - r, y - r, 2 * r, 2 * r);
}

function conductor(ctx: CanvasRenderingContext2D, wire: typeof wires[number], phase: number,
                   importing: boolean, color: string, primary: boolean, pulse?: Pulse) {
  const { x, y, endX, endY, sag } = wire;
  const width = endX - x;
  const at = (t: number) => y + (endY - y) * t + 4 * sag * t * (1 - t);
  ctx.save();
  ctx.beginPath();
  ctx.moveTo(x, y);
  ctx.quadraticCurveTo(x + width / 2, (y + endY) / 2 + sag * 2, endX, endY);
  ctx.strokeStyle = color;
  ctx.lineWidth = primary ? 3.5 : 2.2;
  ctx.globalAlpha = primary ? .74 : .49;
  ctx.stroke();
  const count = 3;
  const sign = importing ? -1 : 1;
  ctx.lineCap = "round";
  for (let i = 0; i < count; i++) {
    const t = (phase + i / count) % 1;
    const head = importing ? 1 - t : t;
    const hx = x + width * head, hy = at(head);
    const tail = Math.max(0, Math.min(1, head - sign * .145));
    const tx = x + width * tail, ty = at(tail);
    ctx.globalAlpha = Math.min(1, t * 28, (1 - t) * 26) * (primary ? 1 : .72);
    if (head === tail) continue;
    // Draw the trail along the conductor's parabola, even near the insulators.
    const glow = ctx.createLinearGradient(tx, ty, hx, hy);
    glow.addColorStop(0, color + "00");
    glow.addColorStop(.78, color);
    glow.addColorStop(1, "#fffbea");
    ctx.strokeStyle = glow;
    ctx.lineWidth = primary ? 6 : 4;
    ctx.beginPath();
    ctx.moveTo(tx, ty);
    const middle = (tail + head) / 2;
    ctx.quadraticCurveTo((tx + hx) / 2, 2 * at(middle) - (ty + hy) / 2, hx, hy);
    ctx.stroke();
    halo(ctx, hx, hy, primary ? 20 : 14, color);
    pulse?.(hx, hy, color, ctx.globalAlpha);
    pulse?.(tx + (hx - tx) * .6, at(tail + .6 * (head - tail)), color, ctx.globalAlpha * .42);
    ctx.beginPath();
    ctx.arc(hx, hy, primary ? 4.8 : 3.5, 0, 2 * Math.PI);
    ctx.fillStyle = "#fffbea";
    ctx.fill();
  }
  ctx.globalAlpha = 1;
  for (const [px, py] of [[x, y], [endX, endY]]) {
    halo(ctx, px, py, 17, color);
    ctx.beginPath();
    ctx.arc(px, py, 4, 0, 2 * Math.PI);
    ctx.fillStyle = color;
    ctx.fill();
  }
  ctx.restore();
}

type Props = { watts: number | null; importing: boolean; weather: WeatherResponse | null };

export function GridScene({ watts, importing, weather }: Props) {
  const scene = useLandscape(weather, "grid");
  const travel = useRef(.12);
  const color = importing ? "#ff7893" : "#50efb1";
  const speed = flowSpeed(watts);
  const canvas = useForeground(scene, speed !== 0, (ctx, seconds, delta, pulse) => {
    if (!speed) return;
    travel.current = (travel.current + speed * delta / 236) % 1;
    conductor(ctx, wires[0], travel.current, importing, color, true, pulse);
    conductor(ctx, wires[1], travel.current + .16, importing, color, false, pulse);
    ctx.save();
    ctx.globalCompositeOperation = "lighter";
    ctx.globalAlpha = .19 + .77 * Math.max(0, Math.sin(seconds * 2.55)) ** 8;
    halo(ctx, 607.2, 17.46, 24, "#ff6a4c");
    ctx.restore();
  });
  return (
    <div {...scene.props} aria-hidden="true">
      {scene.background}
      <canvas className="grid-power" ref={canvas} width="704" height="230" />
    </div>
  );
}
