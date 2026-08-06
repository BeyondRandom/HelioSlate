import { useMemo, useState } from "react";
import type { HistoryRange, PanelPerformanceSeries } from "../types";

interface Props {
  range: HistoryRange;
  series: PanelPerformanceSeries | null;
  loading: boolean;
  context?: "panels" | "microinverters";
}

type PanelSeries = PanelPerformanceSeries["devices"][number];

const width = 520;
const height = 126;
const viewBoxLeft = -30;
const viewBoxWidth = width + 38;
const rangeLabels: Record<HistoryRange, string> = {
  day: "Rolling 24 hours",
  week: "Rolling 7 days",
  month: "Rolling 30 days",
  year: "Rolling 365 days",
};

function panelEnergy(value: number | null): string {
  if (value == null) return "—";
  if (value < 0.01) return `${Math.round(value * 1000)} Wh`;
  return `${value.toFixed(value < 10 ? 2 : 1)} kWh`;
}

function timeLabel(value: string, range: HistoryRange): string {
  const options: Intl.DateTimeFormatOptions = range === "day"
    ? { hour: "numeric", minute: "2-digit" }
    : range === "week"
      ? { weekday: "short", hour: "numeric" }
      : range === "month"
        ? { month: "short", day: "numeric" }
        : { month: "short", year: "2-digit" };
  return new Intl.DateTimeFormat(undefined, options).format(new Date(value));
}

function tooltipTimeLabel(value: string): string {
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(new Date(value));
}

function averageWatts(kwh: number, observedMinutes: number): number | null {
  if (observedMinutes <= 0) return null;
  return (kwh * 60_000) / observedMinutes;
}

function watts(value: number | null): string {
  if (value == null) return "—";
  return `${Math.round(value).toLocaleString()} W`;
}

function performanceTone(relativeYield: number | null): {
  className: string;
  label: string;
} {
  if (relativeYield == null) return { className: "unavailable", label: "Not enough overlap" };
  const delta = Math.round(relativeYield - 100);
  if (delta <= -10) return { className: "low", label: `${Math.abs(delta)}% below median` };
  if (delta < -3) return { className: "watch", label: `${Math.abs(delta)}% below median` };
  if (delta >= 10) return { className: "high", label: `${delta}% above median` };
  if (delta > 3) return { className: "high", label: `${delta}% above median` };
  return { className: "normal", label: "Tracking median" };
}

function median(values: number[]): number | null {
  if (!values.length) return null;
  const ordered = [...values].sort((left, right) => left - right);
  const middle = Math.floor(ordered.length / 2);
  return ordered.length % 2
    ? ordered[middle]
    : (ordered[middle - 1] + ordered[middle]) / 2;
}

function longTermTone(panel: PanelSeries, range: HistoryRange) {
  if (range !== "month" && range !== "year") {
    return performanceTone(panel.range_relative_yield_percent);
  }
  const values = panel.points
    .map((point) => point.relative_yield_percent)
    .filter((value): value is number => value != null);
  if (values.length < 14) return { className: "unavailable", label: "Learning self baseline" };
  const window = Math.max(4, Math.floor(values.length / 3));
  const baseline = median(values.slice(0, window));
  const recent = median(values.slice(-window));
  if (baseline == null || recent == null || baseline <= 0) {
    return { className: "unavailable", label: "Learning self baseline" };
  }
  const index = recent / baseline * 100;
  if (index < 90) return { className: "low", label: `${Math.round(100 - index)}% below own baseline` };
  if (index < 96) return { className: "watch", label: `${Math.round(100 - index)}% below own baseline` };
  if (index > 106) return { className: "high", label: `${Math.round(index - 100)}% above own baseline` };
  return { className: "normal", label: "Stable vs own baseline" };
}

function EfficiencyTrend({
  panel,
  range,
  start,
  end,
  bucketSeconds,
}: {
  panel: PanelSeries;
  range: HistoryRange;
  start: string;
  end: string;
  bucketSeconds: number;
}) {
  const [activePointIndex, setActivePointIndex] = useState<number | null>(null);
  const model = useMemo(() => {
    const startMs = Date.parse(start);
    const endMs = Date.parse(end);
    const values = panel.points
      .map((point) => point.relative_yield_percent)
      .filter((value): value is number => value != null);
    if (!values.length) return null;
    const rawMinimum = Math.min(100, ...values);
    const rawMaximum = Math.max(100, ...values);
    const spread = Math.max(30, rawMaximum - rawMinimum);
    const minimum = Math.max(0, Math.floor((rawMinimum - spread * 0.18) / 10) * 10);
    const maximum = Math.ceil((rawMaximum + spread * 0.18) / 10) * 10;
    const y = (value: number) =>
      height - ((value - minimum) / Math.max(1, maximum - minimum)) * height;
    const segments: string[] = [];
    let commands: string[] = [];
    let previousTimestamp = 0;
    for (const point of panel.points) {
      const timestamp = Date.parse(point.timestamp);
      const relative = point.relative_yield_percent;
      const gap = previousTimestamp
        && timestamp - previousTimestamp > bucketSeconds * 1000 * 1.5;
      if (relative == null || gap) {
        if (commands.length) segments.push(commands.join(" "));
        commands = [];
      }
      if (relative != null) {
        const x = ((timestamp - startMs) / Math.max(1, endMs - startMs)) * width;
        commands.push(
          `${commands.length ? "L" : "M"} ${x.toFixed(1)} ${y(relative).toFixed(1)}`,
        );
      }
      previousTimestamp = timestamp;
    }
    if (commands.length) segments.push(commands.join(" "));
    const interactivePoints = panel.points.flatMap((point) => {
      if (point.relative_yield_percent == null) return [];
      const timestamp = Date.parse(point.timestamp);
      const comparisonMinutes = point.comparison_minutes;
      return [{
        point,
        x: ((timestamp - startMs) / Math.max(1, endMs - startMs)) * width,
        y: y(point.relative_yield_percent),
        panelWatts: averageWatts(point.panel_kwh, comparisonMinutes || point.sample_minutes),
        medianWatts: averageWatts(point.median_kwh, comparisonMinutes),
      }];
    });
    return {
      minimum,
      maximum,
      medianY: y(100),
      segments,
      startMs,
      endMs,
      interactivePoints,
    };
  }, [bucketSeconds, end, panel.points, start]);

  if (!model) {
    return (
      <div className="panel-history-graph empty">
        No overlapping daytime samples in this range
      </div>
    );
  }

  const active = activePointIndex == null ? null : model.interactivePoints[activePointIndex] ?? null;
  const selectNearestPoint = (clientX: number, element: HTMLElement) => {
    if (!model.interactivePoints.length) return;
    const bounds = element.getBoundingClientRect();
    const pointerRatio = (clientX - bounds.left) / Math.max(1, bounds.width);
    const svgX = viewBoxLeft + pointerRatio * viewBoxWidth;
    const ratio = Math.max(0, Math.min(1, svgX / width));
    const targetTimestamp = model.startMs + ratio * Math.max(1, model.endMs - model.startMs);
    let nearestIndex = 0;
    let nearestDistance = Number.POSITIVE_INFINITY;
    model.interactivePoints.forEach(({ point }, index) => {
      const distance = Math.abs(Date.parse(point.timestamp) - targetTimestamp);
      if (distance < nearestDistance) {
        nearestDistance = distance;
        nearestIndex = index;
      }
    });
    setActivePointIndex(nearestIndex);
  };
  return (
    <div className="panel-history-graph">
      <div className={`panel-history-inspection-rail${active ? " active" : ""}`} role="status">
        {active ? (
          <>
            <time>{tooltipTimeLabel(active.point.timestamp)}</time>
            <span className="panel"><i />{range === "day" ? "Panel" : "Panel avg"} <strong>{watts(active.panelWatts)}</strong></span>
            <span className="median"><i />{range === "day" ? "Median" : "Median avg"} <strong>{watts(active.medianWatts)}</strong></span>
            <small>{active.point.relative_yield_percent?.toFixed(1)}% of median</small>
          </>
        ) : (
          <small>Hover over the trend to compare this panel with the household median.</small>
        )}
      </div>
      <div
        className="panel-history-plot"
        tabIndex={0}
        aria-label={`${rangeLabels[range]} interactive relative panel yield. Move across the line or use arrow keys to inspect panel watts against the median.`}
        onMouseMove={(event) => selectNearestPoint(event.clientX, event.currentTarget)}
        onMouseLeave={() => setActivePointIndex(null)}
        onFocus={() => setActivePointIndex((current) => current ?? model.interactivePoints.length - 1)}
        onBlur={() => setActivePointIndex(null)}
        onKeyDown={(event) => {
          if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
          event.preventDefault();
          const direction = event.key === "ArrowLeft" ? -1 : 1;
          setActivePointIndex((current) => Math.max(0, Math.min(model.interactivePoints.length - 1, (current ?? model.interactivePoints.length - 1) + direction)));
        }}
      >
        <svg
          viewBox={`${viewBoxLeft} -8 ${viewBoxWidth} ${height + 20}`}
          preserveAspectRatio="none"
          role="img"
          aria-label={`${rangeLabels[range]} relative panel yield; 100 percent matches the household median`}
        >
          <line x1="0" y1="0" x2={width} y2="0" className="edge-rule" />
          <line x1="0" y1={height} x2={width} y2={height} className="edge-rule" />
          <line x1="0" y1={model.medianY} x2={width} y2={model.medianY} className="median-rule" />
          <text x="-5" y="7" textAnchor="end">{Math.round(model.maximum)}%</text>
          <text x="-5" y={model.medianY + 4} textAnchor="end">100%</text>
          <text x="-5" y={height} textAnchor="end">{Math.round(model.minimum)}%</text>
          {model.segments.map((path, index) => (
            <path className="efficiency-line" d={path} key={index} />
          ))}
          {active && (
            <>
              <line className="panel-history-crosshair" x1={active.x} y1="0" x2={active.x} y2={height} />
              <ellipse className="panel-history-hover-point" cx={active.x} cy={active.y} rx="2.2" ry="3.6" />
            </>
          )}
        </svg>
      </div>
      <div className="panel-history-axis">
        <span>{timeLabel(start, range)}</span>
        <span>{timeLabel(end, range)}</span>
      </div>
    </div>
  );
}

export function PanelPerformanceHistory({ range, series, loading, context = "microinverters" }: Props) {
  const comparable = series?.devices.filter(
    (panel) => panel.range_relative_yield_percent != null,
  ).length ?? 0;
  return (
    <section className="panel-history-section glass-card">
      <div className="panel-history-heading">
        <div>
          <p className="eyebrow">{context === "panels" ? "Individual panel evidence" : "Microinverter channel evidence"}</p>
          <h2>{context === "panels" ? "Panel trends over time" : "Relative yield by microinverter"}</h2>
          <p>
            The line compares each {context === "microinverters" ? "microinverter channel’s" : "panel’s"} energy with the household median
            during the same observed daylight intervals. A 100% line tracks the
            median; gaps remain uncollected time.
          </p>
        </div>
        <div className="panel-history-summary">
          <strong>{comparable} / {series?.devices.length ?? 0}</strong>
          <span>{context === "microinverters" ? "comparable channels" : "comparable panels"}</span>
          <small>{rangeLabels[range]}</small>
        </div>
      </div>

      {loading && !series ? (
        <div className="panel-history-loading">Loading recorded panel performance…</div>
      ) : series?.devices.length ? (
        <div className="panel-history-grid">
          {series.devices.map((panel, index) => {
            const tone = longTermTone(panel, range);
            return (
              <article className="panel-history-card" key={panel.id}>
                <div className="panel-history-card-head">
                  <div>
                    <span>Panel {String(index + 1).padStart(2, "0")}</span>
                    <small>{panel.serial_masked ?? panel.model ?? "Microinverter"}</small>
                  </div>
                  <strong className={tone.className}>{tone.label}</strong>
                </div>
                <div className="panel-history-metrics">
                  <div>
                    <span>Recorded rolling 24h</span>
                    <strong>{panelEnergy(panel.rolling_24h_kwh)}</strong>
                    <small>{panel.rolling_24h_sample_minutes} observed minute buckets</small>
                  </div>
                  <div className="estimate">
                    <span>30-day pace</span>
                    <strong>{panelEnergy(panel.thirty_day_pace_kwh)}</strong>
                    <small>Rolling 24h × 30 · estimate</small>
                  </div>
                  <div>
                    <span>{rangeLabels[range]} output</span>
                    <strong>{panelEnergy(panel.range_panel_kwh)}</strong>
                    <small>{panel.comparison_minutes} median comparisons</small>
                  </div>
                </div>
                <div className="panel-history-chart-title">
                  <span>Relative-yield trend</span>
                  <small>100% = household median</small>
                </div>
                <EfficiencyTrend
                  panel={panel}
                  range={range}
                  start={series.start}
                  end={series.end}
                  bucketSeconds={series.bucket_seconds}
                />
              </article>
            );
          })}
        </div>
      ) : (
        <div className="panel-history-loading">
          {context === "microinverters" ? "Microinverter history" : "Panel history"} will appear after HelioSlate records microinverter samples.
        </div>
      )}
      <p className="panel-history-footnote">
        Relative yield is a field-comparison indicator, not laboratory conversion
        efficiency. The 30-day pace always means 30 repetitions of the recorded
        rolling 24-hour total—not the remainder of the calendar month.
      </p>
    </section>
  );
}
