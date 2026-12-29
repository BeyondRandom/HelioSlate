import { useRef } from "react";
import type { WeatherResponse } from "../types";
import { useForeground, useLandscape } from "./Landscape";
import type { Pulse } from "./landscapePaint";
import { cablePositions, flowSpeed, outlets } from "./energyPaths";

type SceneProps = {
  solar: number | null;
  grid: number | null;
  importing: boolean;
  weather: WeatherResponse | null;
};
const panelPath = cablePositions(outlets.solar);
const utilityPath = cablePositions(outlets.grid);

function cable(
  ctx: CanvasRenderingContext2D,
  path: typeof panelPath,
  phase: number,
  speed: number,
  color: string,
  pulse?: Pulse,
) {
  const { length, point } = path;
  const live = speed !== 0;
  ctx.save();
  ctx.lineJoin = ctx.lineCap = "round";
  ctx.beginPath();
  for (let i = 0; i < length; i += 2) {
    const [x, y] = point(i);
    ctx.lineTo(x, y);
  }
  const [endX, endY] = point(length);
  ctx.lineTo(endX, endY);
  for (const [thickness, paint] of [
    [10, "#47657a"],
    [8.2, "#07121f"],
    [2.4, live ? color + "95" : "#435668"],
  ] as const) {
    ctx.lineWidth = thickness;
    ctx.strokeStyle = paint;
    ctx.stroke();
  }
  const glow = (x: number, y: number, radius: number) => {
    const g = ctx.createRadialGradient(x, y, 0, x, y, radius);
    g.addColorStop(0, color + "ae");
    g.addColorStop(0.4, color + "45");
    g.addColorStop(1, color + "00");
    ctx.fillStyle = g;
    ctx.fillRect(x - radius, y - radius, radius * 2, radius * 2);
  };

  if (live) {
    const spacing = length / 3;
    const offset = ((phase % spacing) + spacing) % spacing;
    for (let head = offset - spacing; head < length + spacing; head += spacing) {
      const [hx, hy] = point(head);
      for (let j = 10; j >= 0; j--) {
        const at = head - Math.sign(speed) * j * 2.1;
        if (at < 0 || at > length) continue;
        const [x, y] = point(at);
        ctx.globalAlpha = (1 - j / 11) ** 1.4;
        ctx.fillStyle = j === 0 ? "#fffde7" : color;
        ctx.beginPath();
        ctx.arc(x, y, 3.1 - 0.14 * j, 0, Math.PI * 2);
        ctx.fill();
      }
      if (head >= 0 && head <= length) {
        ctx.globalAlpha = Math.min(1, head / 5, (length - head) / 5);
        glow(hx, hy, 14);
        pulse?.(hx, hy, color, ctx.globalAlpha);
      }
    }
  }
  ctx.globalAlpha = 1;
  for (const at of [0, length]) {
    const [x, y] = point(at);
    if (live) glow(x, y, 13);
    ctx.beginPath();
    ctx.arc(x, y, 3.3, 0, Math.PI * 2);
    ctx.fillStyle = live ? color : "#60748b";
    ctx.fill();
  }
  ctx.restore();
}

export function EnergyScene({ solar, grid, importing, weather }: SceneProps) {
  const scene = useLandscape(weather, "overview");
  const { dark, orb, fog } = scene.sky;
  const solarSpeed = flowSpeed(solar);
  const exchange = flowSpeed(grid, importing);
  const phase = useRef({ panel: 0, utility: 0 });
  const canvas = useForeground(scene, solarSpeed !== 0 || exchange !== 0, (ctx, _time, delta, pulse) => {
    phase.current.panel += solarSpeed * delta;
    phase.current.utility += exchange * delta;
    cable(ctx, panelPath, phase.current.panel, solarSpeed, "#ffca59", pulse);
    cable(ctx, utilityPath, phase.current.utility, exchange, importing ? "#ff7891" : "#53e7af", pulse);
  });

  return (
    <div {...scene.props} aria-hidden="true">
      {scene.background}
      {!dark && orb && !fog && solarSpeed > 0 && <div className="array-glint" />}
      <div className="chimney-light" />
      <div className="tower-beacon" />
      <canvas className="flow-cables" ref={canvas} width="720" height="270" />
    </div>
  );
}
