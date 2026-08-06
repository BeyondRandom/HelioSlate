import { useMemo, useState } from "react";
import type { HistorySample } from "../types";

interface Props {
  history: HistorySample[];
}

type Field = "solar_w" | "home_w" | "grid_export_w";

const width = 860;
const height = 190;
const viewBoxLeft = -8;
const viewBoxWidth = width + 16;
const gapLimitMs = 90_000;

function sameLocalDay(value: Date, reference: Date): boolean {
  return value.getFullYear() === reference.getFullYear()
    && value.getMonth() === reference.getMonth()
    && value.getDate() === reference.getDate();
}

function pathSegments(
  samples: HistorySample[],
  field: Field,
  startMs: number,
  endMs: number,
  maximum: number,
): string[] {
  const segments: string[][] = [];
  let segment: string[] = [];
  let previous = 0;
  for (const sample of samples) {
    const value = sample[field];
    const timestamp = new Date(sample.timestamp).getTime();
    if (value == null || (previous && timestamp - previous > gapLimitMs)) {
      if (segment.length) segments.push(segment);
      segment = [];
    }
    if (value != null) {
      const x = ((timestamp - startMs) / Math.max(1, endMs - startMs)) * width;
      const y = height - (Math.max(0, value) / maximum) * height;
      segment.push(`${segment.length ? "L" : "M"} ${x.toFixed(1)} ${y.toFixed(1)}`);
      previous = timestamp;
    }
  }
  if (segment.length) segments.push(segment);
  return segments.map((commands) => commands.join(" "));
}

function areaPath(linePath: string): string {
  const coordinates = [...linePath.matchAll(/[ML] ([\d.]+) ([\d.]+)/g)];
  if (!coordinates.length) return "";
  const firstX = coordinates[0][1];
  const lastX = coordinates[coordinates.length - 1][1];
  return `${linePath} L ${lastX} ${height} L ${firstX} ${height} Z`;
}

function timeLabel(timestamp: number): string {
  return new Intl.DateTimeFormat(undefined, {
    hour: "numeric",
    minute: timestamp % 3_600_000 ? "2-digit" : undefined,
  }).format(new Date(timestamp));
}

export function MiniChart({ history }: Props) {
  const [activePointIndex, setActivePointIndex] = useState<number | null>(null);
  const model = useMemo(() => {
    const now = new Date();
    const start = new Date(now);
    start.setHours(0, 0, 0, 0);
    const samples = history
      .filter((sample) => {
        const timestamp = new Date(sample.timestamp);
        return sameLocalDay(timestamp, now) && timestamp <= now;
      })
      .sort((a, b) => Date.parse(a.timestamp) - Date.parse(b.timestamp));
    const values = samples.flatMap((sample) => [
      sample.solar_w,
      sample.home_w,
      sample.grid_export_w,
    ]).filter((value): value is number => value != null && value >= 0);
    const rawMaximum = Math.max(1000, ...values);
    const maximum = Math.ceil(rawMaximum / 1000) * 1000;
    const startMs = start.getTime();
    const endMs = now.getTime();
    const ticks = Array.from({ length: 5 }, (_, index) =>
      startMs + ((endMs - startMs) * index) / 4
    );
    return {
      samples,
      maximum,
      ticks,
      startMs,
      endMs,
      solar: pathSegments(samples, "solar_w", startMs, endMs, maximum),
      home: pathSegments(samples, "home_w", startMs, endMs, maximum),
      export: pathSegments(samples, "grid_export_w", startMs, endMs, maximum),
    };
  }, [history]);
  const active = activePointIndex == null ? null : model.samples[activePointIndex] ?? null;
  const activeX = active
    ? ((Date.parse(active.timestamp) - model.startMs) / Math.max(1, model.endMs - model.startMs)) * width
    : null;
  const activeY = active ? {
    solar: active.solar_w == null ? null : height - (Math.max(0, active.solar_w) / model.maximum) * height,
    home: active.home_w == null ? null : height - (Math.max(0, active.home_w) / model.maximum) * height,
    export: active.grid_export_w == null ? null : height - (Math.max(0, active.grid_export_w) / model.maximum) * height,
  } : null;
  const selectNearestPoint = (clientX: number, element: HTMLElement) => {
    if (!model.samples.length) return;
    const bounds = element.getBoundingClientRect();
    const svgX = viewBoxLeft + ((clientX - bounds.left) / Math.max(1, bounds.width)) * viewBoxWidth;
    const target = model.startMs + Math.max(0, Math.min(1, svgX / width)) * (model.endMs - model.startMs);
    let nearest = 0;
    let distance = Number.POSITIVE_INFINITY;
    model.samples.forEach((sample, index) => {
      const candidate = Math.abs(Date.parse(sample.timestamp) - target);
      if (candidate < distance) {
        nearest = index;
        distance = candidate;
      }
    });
    setActivePointIndex(nearest);
  };
  const livePower = (value: number | null) => value == null
    ? "Not recorded"
    : value >= 1000 ? `${(value / 1000).toFixed(2)} kW` : `${Math.round(value)} W`;

  return (
    <section className="chart-card glass-card">
      <div className="card-heading">
        <div>
          <p className="eyebrow">Today through {timeLabel(Date.now())}</p>
          <h2>Production, use &amp; export</h2>
        </div>
        <div className="chart-legend">
          <span><i className="solar" /> Generated</span>
          <span><i className="home" /> Used</span>
          <span><i className="export" /> Exported</span>
        </div>
      </div>
      <div className={`history-inspection-rail${active ? " active" : ""}`} role="status">
        {active ? <>
          <time>{new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit" }).format(new Date(active.timestamp))}</time>
          <span className="solar"><i />Generated <strong>{livePower(active.solar_w)}</strong></span>
          <span className="home"><i />Used <strong>{livePower(active.home_w)}</strong></span>
          <span className="export"><i />Exported <strong>{livePower(active.grid_export_w)}</strong></span>
        </> : <small>Hover over the plot to inspect live power without covering the graph.</small>}
      </div>
      <div
        className="chart-wrap interactive-history-chart"
        tabIndex={0}
        onMouseMove={(event) => selectNearestPoint(event.clientX, event.currentTarget)}
        onMouseLeave={() => setActivePointIndex(null)}
        onFocus={() => setActivePointIndex((current) => current ?? Math.max(0, model.samples.length - 1))}
        onBlur={() => setActivePointIndex(null)}
        onKeyDown={(event) => {
          if (!model.samples.length || (event.key !== "ArrowLeft" && event.key !== "ArrowRight")) return;
          event.preventDefault();
          const direction = event.key === "ArrowLeft" ? -1 : 1;
          setActivePointIndex((current) => Math.max(0, Math.min(model.samples.length - 1, (current ?? model.samples.length - 1) + direction)));
        }}
      >
        <svg viewBox={`${viewBoxLeft} -8 ${viewBoxWidth} ${height + 30}`} preserveAspectRatio="none" role="img" aria-label="Collected power history from midnight through the current time; missing intervals are shown as gaps">
          <defs>
            <linearGradient id="solarArea" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#f4c95d" stopOpacity=".20" />
              <stop offset="100%" stopColor="#f4c95d" stopOpacity="0" />
            </linearGradient>
            <linearGradient id="homeArea" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#6ccde0" stopOpacity=".11" />
              <stop offset="100%" stopColor="#6ccde0" stopOpacity="0" />
            </linearGradient>
            <linearGradient id="exportArea" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#58d5aa" stopOpacity=".12" />
              <stop offset="100%" stopColor="#58d5aa" stopOpacity="0" />
            </linearGradient>
          </defs>
          {[0, 1, 2, 3].map((lineIndex) => (
            <line key={lineIndex} x1="0" y1={lineIndex * (height / 3)} x2={width} y2={lineIndex * (height / 3)} className="grid-rule" />
          ))}
          {model.solar.map((path, index) => <path key={`sa-${index}`} d={areaPath(path)} fill="url(#solarArea)" />)}
          {model.home.map((path, index) => <path key={`ha-${index}`} d={areaPath(path)} fill="url(#homeArea)" />)}
          {model.export.map((path, index) => <path key={`ea-${index}`} d={areaPath(path)} fill="url(#exportArea)" />)}
          {model.solar.map((path, index) => <path key={`s-${index}`} d={path} className="chart-line solar-line-chart" />)}
          {model.home.map((path, index) => <path key={`h-${index}`} d={path} className="chart-line home-line-chart" />)}
          {model.export.map((path, index) => <path key={`e-${index}`} d={path} className="chart-line export-line-chart" />)}
          {activeX != null && activeY && <>
            <line className="history-hover-crosshair" x1={activeX} y1="0" x2={activeX} y2={height} />
            {activeY.solar != null && <circle className="history-hover-dot solar" cx={activeX} cy={activeY.solar} r="4" />}
            {activeY.home != null && <circle className="history-hover-dot home" cx={activeX} cy={activeY.home} r="4" />}
            {activeY.export != null && <circle className="history-hover-dot export" cx={activeX} cy={activeY.export} r="4" />}
          </>}
        </svg>
        {!model.samples.length && <div className="chart-empty">No live samples collected today</div>}
      </div>
      <div className="chart-axis">
        {model.ticks.map((tick) => <span key={tick}>{timeLabel(tick)}</span>)}
      </div>
      <div className="chart-scale">Peak scale {(model.maximum / 1000).toFixed(0)} kW · gaps are uncollected time</div>
    </section>
  );
}
