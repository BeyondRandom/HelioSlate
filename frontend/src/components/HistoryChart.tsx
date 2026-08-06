import { useMemo, useState } from "react";
import type { HistoryRange, HistorySeries, HistorySeriesPoint } from "../types";

interface Props {
  range: HistoryRange;
  series: HistorySeries | null;
  loading: boolean;
  onRangeChange: (range: HistoryRange) => void;
}

type Field = "solar_kwh" | "home_kwh" | "grid_export_kwh";

const width = 860;
const height = 190;
const viewBoxLeft = -8;
const viewBoxWidth = width + 16;
const rangeLabels: Record<HistoryRange, string> = {
  day: "Day",
  week: "Week",
  month: "Month",
  year: "Year",
};
const intervalLabels: Record<HistoryRange, string> = {
  day: "minute",
  week: "hour",
  month: "day",
  year: "week",
};
const rangeDescriptions: Record<HistoryRange, string> = {
  day: "Rolling 24-hour energy",
  week: "Rolling 7-day energy",
  month: "Rolling 30-day energy",
  year: "Rolling 365-day energy",
};

function lineSegments(
  points: HistorySeriesPoint[],
  field: Field,
  startMs: number,
  endMs: number,
  maximum: number,
  bucketMs: number,
): string[] {
  const segments: string[][] = [];
  let segment: string[] = [];
  let previous = 0;
  for (const point of points) {
    const timestamp = Date.parse(point.timestamp);
    const value = point[field];
    if (value == null || point.is_partial || (previous && timestamp - previous > bucketMs * 1.5)) {
      if (segment.length) segments.push(segment);
      segment = [];
    }
    if (value != null && !point.is_partial) {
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

function axisLabel(timestamp: number, range: HistoryRange): string {
  const options: Intl.DateTimeFormatOptions = range === "day"
    ? { hour: "numeric", minute: "2-digit" }
    : range === "week"
      ? { weekday: "short" }
      : range === "month"
        ? { month: "short", day: "numeric" }
        : { month: "short", year: "2-digit" };
  return new Intl.DateTimeFormat(undefined, options).format(new Date(timestamp));
}

function tickCount(range: HistoryRange): number {
  return {
    day: 5,
    week: 8,
    month: 6,
    year: 7,
  }[range];
}

function scaleLabel(maximum: number): string {
  if (maximum < 0.1) return `${Math.ceil(maximum * 1000)} Wh`;
  return `${maximum.toFixed(maximum < 10 ? 1 : 0)} kWh`;
}

function pointEnergy(value: number | null): string {
  if (value == null) return "Not recorded";
  if (value < 0.01) return `${Math.round(value * 1000)} Wh`;
  return `${value.toFixed(value < 1 ? 3 : 2)} kWh`;
}

function hoverTimeLabel(timestamp: string, range: HistoryRange): string {
  const options: Intl.DateTimeFormatOptions = range === "day"
    ? { hour: "numeric", minute: "2-digit" }
    : range === "week"
      ? { weekday: "short", hour: "numeric", minute: "2-digit" }
      : range === "month"
        ? { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }
        : { month: "short", day: "numeric", year: "numeric" };
  return new Intl.DateTimeFormat(undefined, options).format(new Date(timestamp));
}

export function HistoryChart({ range, series, loading, onRangeChange }: Props) {
  const [activePointIndex, setActivePointIndex] = useState<number | null>(null);
  const model = useMemo(() => {
    if (!series) return null;
    const points = [...series.points].sort(
      (a, b) => Date.parse(a.timestamp) - Date.parse(b.timestamp),
    );
    const numericValues = points.flatMap((point) => [
      point.solar_kwh,
      point.home_kwh,
      point.grid_export_kwh,
    ]).filter((value): value is number => value != null);
    const maximumValue = Math.max(
      0.001,
      ...numericValues,
    );
    const magnitude = 10 ** Math.floor(Math.log10(maximumValue));
    const maximum = Math.ceil(maximumValue / magnitude) * magnitude;
    const startMs = Date.parse(series.start);
    const endMs = Date.parse(series.end);
    const ticksTotal = tickCount(range);
    const ticks = Array.from(
      { length: ticksTotal },
      (_, index) => startMs + ((endMs - startMs) * index) / (ticksTotal - 1),
    );
    const bucketMs = series.bucket_seconds * 1000;
    const dots = points.length <= 100
      ? points.map((point) => {
          const x = ((Date.parse(point.timestamp) - startMs) / Math.max(1, endMs - startMs)) * width;
          return {
            x,
            solar: point.solar_kwh == null ? null : height - (Math.max(0, point.solar_kwh) / maximum) * height,
            home: point.home_kwh == null ? null : height - (Math.max(0, point.home_kwh) / maximum) * height,
            export: point.grid_export_kwh == null ? null : height - (Math.max(0, point.grid_export_kwh) / maximum) * height,
            partial: point.is_partial,
          };
        })
      : [];
    const partialDots = points.filter((point) => point.is_partial).map((point) => ({
      x: ((Date.parse(point.timestamp) - startMs) / Math.max(1, endMs - startMs)) * width,
      solar: point.solar_kwh == null ? null : height - (Math.max(0, point.solar_kwh) / maximum) * height,
      home: point.home_kwh == null ? null : height - (Math.max(0, point.home_kwh) / maximum) * height,
      export: point.grid_export_kwh == null ? null : height - (Math.max(0, point.grid_export_kwh) / maximum) * height,
    }));
    return {
      points,
      maximum,
      ticks,
      dots,
      partialDots,
      startMs,
      endMs,
      solar: lineSegments(points, "solar_kwh", startMs, endMs, maximum, bucketMs),
      home: lineSegments(points, "home_kwh", startMs, endMs, maximum, bucketMs),
      export: lineSegments(points, "grid_export_kwh", startMs, endMs, maximum, bucketMs),
    };
  }, [range, series]);
  const activePoint = activePointIndex == null ? null : model?.points[activePointIndex] ?? null;
  const activeX = activePoint && model
    ? ((Date.parse(activePoint.timestamp) - model.startMs) / Math.max(1, model.endMs - model.startMs)) * width
    : null;
  const activeY = activePoint && model
    ? {
        solar: activePoint.solar_kwh == null ? null : height - (Math.max(0, activePoint.solar_kwh) / model.maximum) * height,
        home: activePoint.home_kwh == null ? null : height - (Math.max(0, activePoint.home_kwh) / model.maximum) * height,
        export: activePoint.grid_export_kwh == null ? null : height - (Math.max(0, activePoint.grid_export_kwh) / model.maximum) * height,
      }
    : null;
  const selectNearestPoint = (clientX: number, element: HTMLElement) => {
    if (!model?.points.length) return;
    const bounds = element.getBoundingClientRect();
    const pointerRatio = (clientX - bounds.left) / Math.max(1, bounds.width);
    const svgX = viewBoxLeft + pointerRatio * viewBoxWidth;
    const ratio = Math.max(0, Math.min(1, svgX / width));
    const targetTimestamp = model.startMs + ratio * Math.max(1, model.endMs - model.startMs);
    let nearestIndex = 0;
    let nearestDistance = Number.POSITIVE_INFINITY;
    model.points.forEach((point, index) => {
      const distance = Math.abs(Date.parse(point.timestamp) - targetTimestamp);
      if (distance < nearestDistance) {
        nearestDistance = distance;
        nearestIndex = index;
      }
    });
    setActivePointIndex(nearestIndex);
  };
  return (
    <section className="chart-card history-chart-card glass-card">
      <div className="card-heading history-chart-heading">
        <div>
          <p className="eyebrow">{rangeDescriptions[range]}</p>
          <h2>Production, use &amp; export</h2>
        </div>
        <div className="chart-heading-tools">
          <div className="history-chart-actions">
            <div className="period-tabs" role="group" aria-label="History graph period">
              {(Object.keys(rangeLabels) as HistoryRange[]).map((name) => (
                <button
                  key={name}
                  className={range === name ? "active" : ""}
                  aria-pressed={range === name}
                  onClick={() => onRangeChange(name)}
                >
                  {rangeLabels[name]}
                </button>
              ))}
            </div>
            <a
              className="history-export-button"
              href={`/api/v1/history/export.csv?period=${range}`}
              download
            >
              Export {rangeLabels[range]} CSV
            </a>
          </div>
          <div className="chart-legend">
            <span><i className="solar" /> Generated</span>
            <span><i className="home" /> Used</span>
            <span><i className="export" /> Exported</span>
          </div>
        </div>
      </div>
      <div className={`history-inspection-rail${activePoint ? " active" : ""}`} role="status">
        {activePoint ? (
          <>
            <time>{hoverTimeLabel(activePoint.timestamp, range)}</time>
            <span className="solar"><i />Generated <strong>{pointEnergy(activePoint.solar_kwh)}</strong></span>
            <span className="home"><i />Used <strong>{pointEnergy(activePoint.home_kwh)}</strong></span>
            <span className="export"><i />Exported <strong>{pointEnergy(activePoint.grid_export_kwh)}</strong></span>
            {activePoint.is_partial && <small>Partial bucket · recorded observations only</small>}
          </>
        ) : (
          <small>Hover over the plot to inspect all three recorded values without covering the graph.</small>
        )}
      </div>
      <div
        className="chart-wrap interactive-history-chart"
        tabIndex={0}
        aria-label={`Interactive ${rangeLabels[range]} energy chart. Move across the chart or use arrow keys to inspect generated, used, and exported energy.`}
        onMouseMove={(event) => selectNearestPoint(event.clientX, event.currentTarget)}
        onMouseLeave={() => setActivePointIndex(null)}
        onFocus={() => setActivePointIndex((current) => current ?? Math.max(0, (model?.points.length ?? 1) - 1))}
        onBlur={() => setActivePointIndex(null)}
        onKeyDown={(event) => {
          if (!model?.points.length || (event.key !== "ArrowLeft" && event.key !== "ArrowRight")) return;
          event.preventDefault();
          const direction = event.key === "ArrowLeft" ? -1 : 1;
          setActivePointIndex((current) => Math.max(0, Math.min(model.points.length - 1, (current ?? model.points.length - 1) + direction)));
        }}
      >
        <svg
          viewBox={`${viewBoxLeft} -8 ${viewBoxWidth} ${height + 30}`}
          preserveAspectRatio="none"
          role="img"
          aria-label={`${rangeLabels[range]} collected energy history; missing intervals are shown as gaps`}
        >
          <defs>
            <linearGradient id="historySolarArea" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#f4c95d" stopOpacity=".20" />
              <stop offset="100%" stopColor="#f4c95d" stopOpacity="0" />
            </linearGradient>
            <linearGradient id="historyHomeArea" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#6ccde0" stopOpacity=".11" />
              <stop offset="100%" stopColor="#6ccde0" stopOpacity="0" />
            </linearGradient>
            <linearGradient id="historyExportArea" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#58d5aa" stopOpacity=".12" />
              <stop offset="100%" stopColor="#58d5aa" stopOpacity="0" />
            </linearGradient>
          </defs>
          {[0, 1, 2, 3].map((lineIndex) => (
            <line key={lineIndex} x1="0" y1={lineIndex * (height / 3)} x2={width} y2={lineIndex * (height / 3)} className="grid-rule" />
          ))}
          {model?.solar.map((path, index) => <path key={`sa-${index}`} d={areaPath(path)} fill="url(#historySolarArea)" />)}
          {model?.home.map((path, index) => <path key={`ha-${index}`} d={areaPath(path)} fill="url(#historyHomeArea)" />)}
          {model?.export.map((path, index) => <path key={`ea-${index}`} d={areaPath(path)} fill="url(#historyExportArea)" />)}
          {model?.solar.map((path, index) => <path key={`s-${index}`} d={path} className="chart-line solar-line-chart" />)}
          {model?.home.map((path, index) => <path key={`h-${index}`} d={path} className="chart-line home-line-chart" />)}
          {model?.export.map((path, index) => <path key={`e-${index}`} d={path} className="chart-line export-line-chart" />)}
          {model?.dots.map((dot, index) => dot.solar == null || dot.partial ? null : <circle key={`sd-${index}`} cx={dot.x} cy={dot.solar} r="2.4" className="chart-dot solar-dot" />)}
          {model?.dots.map((dot, index) => dot.home == null || dot.partial ? null : <circle key={`hd-${index}`} cx={dot.x} cy={dot.home} r="2.4" className="chart-dot home-dot" />)}
          {model?.dots.map((dot, index) => dot.export == null || dot.partial ? null : <circle key={`ed-${index}`} cx={dot.x} cy={dot.export} r="2.4" className="chart-dot export-dot" />)}
          {model?.partialDots.map((dot, index) => dot.solar == null ? null : <circle key={`ps-${index}`} cx={dot.x} cy={dot.solar} r="4" className="chart-partial-dot solar" />)}
          {model?.partialDots.map((dot, index) => dot.home == null ? null : <circle key={`ph-${index}`} cx={dot.x} cy={dot.home} r="4" className="chart-partial-dot home" />)}
          {model?.partialDots.map((dot, index) => dot.export == null ? null : <circle key={`pe-${index}`} cx={dot.x} cy={dot.export} r="4" className="chart-partial-dot export" />)}
          {activeX != null && activeY && (
            <>
              <line className="history-hover-crosshair" x1={activeX} y1="0" x2={activeX} y2={height} />
              {activeY.solar != null && <circle className="history-hover-dot solar" cx={activeX} cy={activeY.solar} r="4" />}
              {activeY.home != null && <circle className="history-hover-dot home" cx={activeX} cy={activeY.home} r="4" />}
              {activeY.export != null && <circle className="history-hover-dot export" cx={activeX} cy={activeY.export} r="4" />}
            </>
          )}
        </svg>
        {((loading && !model) || (!loading && !model?.points.length)) && (
          <div className="chart-empty">
            {loading ? "Loading recorded energy…" : `No recorded energy in this ${range}`}
          </div>
        )}
      </div>
      <div className="chart-axis">
        {model?.ticks.map((tick) => <span key={tick}>{axisLabel(tick, range)}</span>)}
      </div>
      <div className="chart-scale">
        {model ? `Peak ${scaleLabel(model.maximum)} per ${intervalLabels[range]}` : ""}
        {" · "}gaps are uncollected time
      </div>
    </section>
  );
}
