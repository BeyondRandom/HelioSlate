import { useMemo, useState } from "react";
import type { HistoryRange, PanelPerformanceSeries } from "../types";

interface Props {
  range: HistoryRange;
  series: PanelPerformanceSeries | null;
  loading: boolean;
  refreshing?: boolean;
}

type PanelSeries = PanelPerformanceSeries["devices"][number];
type PanelPoint = PanelSeries["points"][number];

interface BaselineModel {
  mode: "fleet" | "self";
  baseline: number;
  baselineBucketCount: number;
  validBucketCount: number;
  requiredBucketCount: number;
}

const chartWidth = 520;
const chartHeight = 104;
const chartViewBoxLeft = -22;
const chartViewBoxWidth = chartWidth + 28;
const chartFloor = 70;
const chartCeiling = 130;

const rangeLabels: Record<HistoryRange, string> = {
  day: "Rolling 24 hours",
  week: "Rolling 7 days",
  month: "Rolling 30 days",
  year: "Rolling 365 days",
};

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

function median(values: number[]): number | null {
  if (!values.length) return null;
  const ordered = [...values].sort((left, right) => left - right);
  const middle = Math.floor(ordered.length / 2);
  return ordered.length % 2
    ? ordered[middle]
    : (ordered[middle - 1] + ordered[middle]) / 2;
}

function qualifyingPoints(panel: PanelSeries, range: HistoryRange): PanelPoint[] {
  const candidates = panel.points.filter(
    (point) => point.relative_yield_percent != null && point.comparison_minutes > 0,
  );
  if (range !== "month" && range !== "year") return candidates;
  const typicalCoverage = median(candidates.map((point) => point.comparison_minutes));
  if (typicalCoverage == null || typicalCoverage <= 0) return [];
  return candidates.filter((point) => point.comparison_minutes >= typicalCoverage * 0.7);
}

function recentYield(panel: PanelSeries, range: HistoryRange): number | null {
  const values = qualifyingPoints(panel, range)
    .map((point) => point.relative_yield_percent)
    .filter((value): value is number => value != null && Number.isFinite(value));
  return median(values.slice(-3)) ?? panel.range_relative_yield_percent;
}

function baselineModel(panel: PanelSeries, range: HistoryRange): BaselineModel {
  const values = qualifyingPoints(panel, range)
    .map((point) => point.relative_yield_percent)
    .filter((value): value is number => value != null && Number.isFinite(value));
  const requiredBucketCount = range === "year" ? 6 : 7;
  if ((range === "month" || range === "year") && values.length >= requiredBucketCount) {
    const baselineBucketCount = Math.min(
      Math.max(4, Math.ceil(values.length / 3)),
      values.length - 3,
    );
    const baseline = median(values.slice(0, baselineBucketCount));
    if (baseline != null && baseline > 0) {
      return {
        mode: "self",
        baseline,
        baselineBucketCount,
        validBucketCount: values.length,
        requiredBucketCount,
      };
    }
  }
  return {
    mode: "fleet",
    baseline: 100,
    baselineBucketCount: 0,
    validBucketCount: values.length,
    requiredBucketCount,
  };
}

function relativeDelta(value: number, baseline: number): number {
  return ((value / baseline) - 1) * 100;
}

function signedPercent(value: number): string {
  return `${value >= 0 ? "+" : ""}${value.toFixed(1)}%`;
}

function channelTone(panel: PanelSeries, range: HistoryRange): {
  className: string;
  label: string;
  baseline: BaselineModel;
  current: number | null;
  delta: number | null;
} {
  const baseline = baselineModel(panel, range);
  const current = recentYield(panel, range);
  if (current == null) {
    return { className: "unavailable", label: "No shared daylight samples", baseline, current, delta: null };
  }
  if (baseline.mode === "self") {
    const delta = relativeDelta(current, baseline.baseline);
    if (delta <= -8) return { className: "low", label: "Below usual output", baseline, current, delta };
    if (delta <= -4) return { className: "watch", label: "Watch trend", baseline, current, delta };
    if (delta >= 7) return { className: "high", label: "Above usual output", baseline, current, delta };
    return { className: "normal", label: "Stable output", baseline, current, delta };
  }
  if (range === "month" || range === "year") {
    const remaining = Math.max(0, baseline.requiredBucketCount - baseline.validBucketCount);
    return {
      className: "unavailable",
      label: remaining ? `${remaining} more ${range === "year" ? "weeks" : "days"} of evidence` : "Reference pending",
      baseline,
      current,
      delta: null,
    };
  }
  const delta = current - 100;
  if (delta <= -10) return { className: "low", label: "Below fleet", baseline, current, delta };
  if (delta <= -4) return { className: "watch", label: "Below fleet", baseline, current, delta };
  if (delta >= 7) return { className: "high", label: "Above fleet", baseline, current, delta };
  return { className: "normal", label: "Near fleet", baseline, current, delta };
}

function smoothingWindow(range: HistoryRange): number {
  if (range === "day") return 5;
  if (range === "week") return 3;
  return 5;
}

function HealthTrend({
  panel,
  range,
  start,
  end,
  bucketSeconds,
  tone,
}: {
  panel: PanelSeries;
  range: HistoryRange;
  start: string;
  end: string;
  bucketSeconds: number;
  tone: string;
}) {
  const [activeIndex, setActiveIndex] = useState<number | null>(null);
  const model = useMemo(() => {
    const startMs = Date.parse(start);
    const endMs = Date.parse(end);
    const windowSize = smoothingWindow(range);
    const observed = qualifyingPoints(panel, range).flatMap((point) => {
      if (point.relative_yield_percent == null) return [];
      return [{ point, timestamp: Date.parse(point.timestamp), relative: point.relative_yield_percent }];
    });
    if (!observed.length) return null;

    const y = (value: number) => {
      const constrained = Math.max(chartFloor, Math.min(chartCeiling, value));
      return chartHeight - ((constrained - chartFloor) / (chartCeiling - chartFloor)) * chartHeight;
    };
    const x = (timestamp: number) => ((timestamp - startMs) / Math.max(1, endMs - startMs)) * chartWidth;
    const segments: string[] = [];
    const interactivePoints: Array<{ point: PanelPoint; timestamp: number; x: number; y: number; relative: number; trend: number }> = [];
    let commands: string[] = [];
    let rollingValues: number[] = [];
    let previousTimestamp = 0;

    observed.forEach(({ point, timestamp, relative }) => {
      const gap = previousTimestamp && timestamp - previousTimestamp > bucketSeconds * 1000 * 1.5;
      if (gap) {
        if (commands.length) segments.push(commands.join(" "));
        commands = [];
        rollingValues = [];
      }
      rollingValues.push(relative);
      const trend = median(rollingValues.slice(-windowSize)) ?? relative;
      const pointX = x(timestamp);
      const pointY = y(trend);
      commands.push(`${commands.length ? "L" : "M"} ${pointX.toFixed(1)} ${pointY.toFixed(1)}`);
      interactivePoints.push({ point, timestamp, x: pointX, y: pointY, relative, trend });
      previousTimestamp = timestamp;
    });
    if (commands.length) segments.push(commands.join(" "));
    return { startMs, endMs, segments, interactivePoints, referenceY: y(100) };
  }, [bucketSeconds, end, panel, range, start]);

  if (!model) return <div className="panel-history-graph empty">No comparable daylight samples in this range</div>;

  const active = activeIndex == null ? null : model.interactivePoints[activeIndex] ?? null;
  const selectNearest = (clientX: number, element: HTMLElement) => {
    const bounds = element.getBoundingClientRect();
    const pointerRatio = Math.max(0, Math.min(1, (clientX - bounds.left) / Math.max(1, bounds.width)));
    const target = model.startMs + pointerRatio * Math.max(1, model.endMs - model.startMs);
    let selected = 0;
    let distance = Number.POSITIVE_INFINITY;
    model.interactivePoints.forEach((item, index) => {
      const candidate = Math.abs(item.timestamp - target);
      if (candidate < distance) {
        distance = candidate;
        selected = index;
      }
    });
    setActiveIndex(selected);
  };

  return (
    <div className="panel-history-graph compact-health-graph">
      <div className={`panel-history-inspection-rail${active ? " active" : ""}`} role="status">
        {active ? (
          <>
            <time>{tooltipTimeLabel(active.point.timestamp)}</time>
            <span className="panel"><i />Channel <strong>{active.relative.toFixed(1)}% of fleet</strong></span>
            <span className="median"><i />Smoothed <strong>{active.trend.toFixed(1)}%</strong></span>
            <small>{active.point.comparison_minutes.toLocaleString()} matched daylight minutes</small>
          </>
        ) : (
          <small>Hover to inspect the normalized output at a recorded interval.</small>
        )}
      </div>
      <div
        className="panel-history-plot"
        tabIndex={0}
        aria-label={`${rangeLabels[range]} channel health trend. Use arrow keys to inspect recorded output relative to the household fleet.`}
        onMouseMove={(event) => selectNearest(event.clientX, event.currentTarget)}
        onMouseLeave={() => setActiveIndex(null)}
        onFocus={() => setActiveIndex((current) => current ?? model.interactivePoints.length - 1)}
        onBlur={() => setActiveIndex(null)}
        onKeyDown={(event) => {
          if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
          event.preventDefault();
          const direction = event.key === "ArrowLeft" ? -1 : 1;
          setActiveIndex((current) => Math.max(0, Math.min(model.interactivePoints.length - 1, (current ?? model.interactivePoints.length - 1) + direction)));
        }}
      >
        <svg
          viewBox={`${chartViewBoxLeft} -4 ${chartViewBoxWidth} ${chartHeight + 10}`}
          preserveAspectRatio="none"
          role="img"
          aria-label={`${rangeLabels[range]} normalized channel output. One hundred percent is the household fleet median.`}
        >
          <line x1="0" y1="0" x2={chartWidth} y2="0" className="edge-rule" />
          <line x1="0" y1={chartHeight} x2={chartWidth} y2={chartHeight} className="edge-rule" />
          <line x1="0" y1={model.referenceY} x2={chartWidth} y2={model.referenceY} className="median-rule" />
          <text x="-5" y="7" textAnchor="end">130%</text>
          <text x="-5" y={model.referenceY + 4} textAnchor="end">100%</text>
          <text x="-5" y={chartHeight} textAnchor="end">70%</text>
          {model.segments.map((path, index) => <path className={`channel-health-line ${tone}`} d={path} key={index} />)}
          {active && (
            <>
              <line className="panel-history-crosshair" x1={active.x} y1="0" x2={active.x} y2={chartHeight} />
              <circle className={`panel-history-hover-point ${tone}`} cx={active.x} cy={active.y} r="3" />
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

export function PanelPerformanceHistory({ range, series, loading, refreshing = false }: Props) {
  const comparable = series?.devices.filter((panel) => panel.range_relative_yield_percent != null).length ?? 0;
  const toneCounts = useMemo(() => {
    const counts = { normal: 0, watch: 0, low: 0, unavailable: 0 };
    series?.devices.forEach((panel) => {
      const tone = channelTone(panel, range).className;
      if (tone === "normal" || tone === "high") counts.normal += 1;
      else if (tone === "watch") counts.watch += 1;
      else if (tone === "low") counts.low += 1;
      else counts.unavailable += 1;
    });
    return counts;
  }, [range, series]);

  return (
    <section className="panel-history-section glass-card">
      <div className="panel-history-heading">
        <div>
          <p className="eyebrow">Normalized performance</p>
          <h2>Array performance</h2>
          <p>
            Each row is one panel and its attached microinverter output channel. The line is normalized against the household fleet during the same recorded daylight intervals, so weather and time of day are compared fairly. Gaps stay gaps.
          </p>
        </div>
        <div className="panel-history-summary">
          <strong>{comparable} / {series?.devices.length ?? 0}</strong>
          <span>comparable channels</span>
          <small>{rangeLabels[range]}</small>
        </div>
      </div>

      {series?.devices.length ? (
        <div className="panel-health-summary-row" aria-label="Channel status summary">
          <span><i className="normal" />{toneCounts.normal} stable</span>
          <span><i className="watch" />{toneCounts.watch} watch</span>
          <span><i className="low" />{toneCounts.low} below reference</span>
          <span><i className="unavailable" />{toneCounts.unavailable} building evidence</span>
        </div>
      ) : null}

      <div className={`panel-history-refresh-note${refreshing ? " is-refreshing" : ""}`} role="status">
        {loading && !series
          ? "Preparing saved channel evidence. Your recorded solar history stays on this computer."
          : refreshing
            ? "Showing the last recorded result while HelioSlate quietly checks for newer local samples."
            : range === "year"
              ? "Long-range evidence fills only as qualifying recorded weeks accumulate. Unobserved dates remain gaps."
              : "Channel evidence is cached locally and refreshed quietly while this view is open."}
      </div>

      {loading && !series ? (
        <div className="panel-history-loading">Loading recorded channel performance…</div>
      ) : series?.devices.length ? (
        <div className="panel-history-grid">
          {series.devices.map((panel, index) => {
            const tone = channelTone(panel, range);
            const evidence = qualifyingPoints(panel, range).length;
            return (
              <article className="panel-history-card compact-channel-card" key={panel.id}>
                <div className="panel-history-card-head">
                  <div>
                    <span>Panel {String(index + 1).padStart(2, "0")}</span>
                    <small>Channel {panel.serial_masked ?? panel.model ?? "unidentified"}</small>
                  </div>
                  <strong className={tone.className}>{tone.label}</strong>
                </div>
                <div className="panel-history-metrics compact-channel-metrics">
                  <div>
                    <span>Recent yield</span>
                    <strong>{tone.current == null ? "—" : `${tone.current.toFixed(1)}%`}</strong>
                    <small>100% is fleet median</small>
                  </div>
                  <div className="baseline-metric">
                    <span>{tone.baseline.mode === "self" ? "Vs own reference" : "Reference status"}</span>
                    <strong>{tone.delta == null ? "—" : signedPercent(tone.delta)}</strong>
                    <small>{tone.baseline.mode === "self" ? `${tone.baseline.baselineBucketCount} earlier intervals` : `${evidence} qualifying intervals`}</small>
                  </div>
                  <div>
                    <span>Evidence</span>
                    <strong>{evidence}</strong>
                    <small>matched daylight samples</small>
                  </div>
                </div>
                <div className="panel-history-chart-area">
                  <div className="panel-history-chart-title">
                    <span>Normalized output trend</span>
                    <small>Shared 70–130% scale · 100% = fleet</small>
                  </div>
                  <HealthTrend
                    panel={panel}
                    range={range}
                    start={series.start}
                    end={series.end}
                    bucketSeconds={series.bucket_seconds}
                    tone={tone.className}
                  />
                </div>
              </article>
            );
          })}
        </div>
      ) : (
        <div className="panel-history-loading">
          <strong>No comparable channel evidence yet</strong>
          <span>It appears after HelioSlate records matching daylight samples from this array.</span>
        </div>
      )}
      <p className="panel-history-footnote">
        This is a comparative output signal, not a diagnosis of a panel or microinverter component. A sustained deviation can be caused by shade, debris, wiring, module behavior, or inverter behavior. It uses only observed intervals and never fills missing data.
      </p>
    </section>
  );
}
