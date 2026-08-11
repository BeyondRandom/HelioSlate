import { useEffect, useMemo, useState } from "react";
import { api } from "../api";
import type { HistoryRange, PanelPerformanceSeries } from "../types";
import { PanelPerformanceHistory } from "./PanelPerformanceHistory";

interface Props {
  showDevices?: boolean;
}

const width = 860;
const height = 170;
const ranges: HistoryRange[] = ["day", "week", "month", "year"];
const labels: Record<HistoryRange, string> = {
  day: "24 hours",
  week: "7 days",
  month: "30 days",
  year: "365 days",
};
const refreshAfterMs: Record<HistoryRange, number> = {
  day: 60_000,
  week: 2 * 60_000,
  month: 5 * 60_000,
  year: 5 * 60_000,
};
const minimumBaselineBuckets = 14;
const performanceCache = new Map<HistoryRange, {
  series: PanelPerformanceSeries;
  fetchedAt: number;
}>();
const performanceRequests = new Map<HistoryRange, Promise<PanelPerformanceSeries>>();
let rememberedRange: HistoryRange = "month";
const performanceSessionKey = "helioslate:panel-performance-cache:v1";
const performanceSessionMaxAgeMs = 24 * 60 * 60 * 1000;
let sessionCacheHydrated = false;

function hydratePerformanceCache() {
  if (sessionCacheHydrated || typeof window === "undefined") return;
  sessionCacheHydrated = true;

  try {
    const saved = JSON.parse(window.sessionStorage.getItem(performanceSessionKey) ?? "{}") as Record<string, {
      series?: PanelPerformanceSeries;
      fetchedAt?: number;
    }>;
    (Object.keys(refreshAfterMs) as HistoryRange[]).forEach((range) => {
      const entry = saved[range];
      const fetchedAt = entry?.fetchedAt;
      if (!entry?.series || typeof fetchedAt !== "number" || !Number.isFinite(fetchedAt)) return;
      if (Date.now() - fetchedAt > performanceSessionMaxAgeMs) return;
      performanceCache.set(range, { series: entry.series, fetchedAt });
    });
  } catch {
    // A malformed browser cache is disposable; the local API remains authoritative.
  }
}

function persistPerformanceCache() {
  if (typeof window === "undefined") return;
  try {
    const saved = Object.fromEntries(performanceCache.entries());
    window.sessionStorage.setItem(performanceSessionKey, JSON.stringify(saved));
  } catch {
    // Storage can be unavailable in private browsing; keep the in-memory cache.
  }
}

function getCachedPerformance(range: HistoryRange) {
  hydratePerformanceCache();
  return performanceCache.get(range);
}

function requestPerformance(range: HistoryRange): Promise<PanelPerformanceSeries> {
  const pending = performanceRequests.get(range);
  if (pending) return pending;
  const request = api.panelPerformance(range).then((series) => {
    performanceCache.set(range, { series, fetchedAt: Date.now() });
    persistPerformanceCache();
    return series;
  }).finally(() => {
    performanceRequests.delete(range);
  });
  performanceRequests.set(range, request);
  return request;
}

function median(values: number[]): number | null {
  if (!values.length) return null;
  const ordered = [...values].sort((a, b) => a - b);
  const middle = Math.floor(ordered.length / 2);
  return ordered.length % 2
    ? ordered[middle]
    : (ordered[middle - 1] + ordered[middle]) / 2;
}

export function FleetHealthDashboard({ showDevices = false }: Props) {
  const initialCache = getCachedPerformance(rememberedRange);
  const [range, setRange] = useState<HistoryRange>(rememberedRange);
  const [series, setSeries] = useState<PanelPerformanceSeries | null>(initialCache?.series ?? null);
  const [loading, setLoading] = useState(!initialCache);
  const [refreshing, setRefreshing] = useState(false);
  const [activeIndex, setActiveIndex] = useState<number | null>(null);

  useEffect(() => {
    let current = true;
    const refreshIfStale = () => {
      if (document.visibilityState !== "visible") return;
      const cached = getCachedPerformance(range);
      if (cached) {
        setSeries(cached.series);
        setLoading(false);
        if (Date.now() - cached.fetchedAt < refreshAfterMs[range]) {
          setRefreshing(false);
          return;
        }
        setRefreshing(true);
      } else {
        setLoading(true);
        setRefreshing(false);
      }
      requestPerformance(range)
        .then((result) => { if (current) setSeries(result); })
        .catch(() => { if (current && !cached) setSeries(null); })
        .finally(() => {
          if (current) {
            setLoading(false);
            setRefreshing(false);
          }
        });
    };
    refreshIfStale();
    const interval = window.setInterval(refreshIfStale, 30_000);
    window.addEventListener("focus", refreshIfStale);
    document.addEventListener("visibilitychange", refreshIfStale);
    return () => {
      current = false;
      window.clearInterval(interval);
      window.removeEventListener("focus", refreshIfStale);
      document.removeEventListener("visibilitychange", refreshIfStale);
    };
  }, [range]);

  useEffect(() => {
    let cancelled = false;
    const warmOtherRanges = async () => {
      for (const candidate of ranges) {
        if (cancelled || candidate === range) continue;
        const cached = getCachedPerformance(candidate);
        if (cached && Date.now() - cached.fetchedAt < refreshAfterMs[candidate]) continue;
        try {
          await requestPerformance(candidate);
        } catch {
          // Cache warming is optional and never interrupts the active view.
        }
        await new Promise<void>((resolve) => window.setTimeout(resolve, 150));
      }
    };

    const timer = window.setTimeout(() => { void warmOtherRanges(); }, 900);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [range]);

  const selectRange = (nextRange: HistoryRange) => {
    rememberedRange = nextRange;
    const cached = getCachedPerformance(nextRange);
    setRange(nextRange);
    setSeries(cached?.series ?? null);
    setLoading(!cached);
    setRefreshing(Boolean(cached && Date.now() - cached.fetchedAt >= refreshAfterMs[nextRange]));
    setActiveIndex(null);
  };

  const model = useMemo(() => {
    if (!series) return null;
    const grouped = new Map<string, { yields: number[]; reporting: number[] }>();
    for (const device of series.devices) {
      for (const point of device.points) {
        const group = grouped.get(point.timestamp) ?? { yields: [], reporting: [] };
        if (point.relative_yield_percent != null) group.yields.push(point.relative_yield_percent);
        if (point.sample_minutes > 0) group.reporting.push(point.sample_minutes);
        grouped.set(point.timestamp, group);
      }
    }
    const maximumMinutesByTimestamp = new Map<string, number>();
    grouped.forEach((group, timestamp) => {
      maximumMinutesByTimestamp.set(timestamp, Math.max(0, ...group.reporting));
    });
    const points = [...grouped.entries()].sort(([left], [right]) => Date.parse(left) - Date.parse(right)).map(([timestamp, group]) => {
      const expected = maximumMinutesByTimestamp.get(timestamp) ?? 0;
      return {
        timestamp,
        yieldPercent: median(group.yields),
        comparable: group.yields.length,
        reportingPercent: expected > 0 && series.devices.length
          ? Math.min(100, group.reporting.reduce((sum, minutes) => sum + Math.min(1, minutes / expected), 0) / series.devices.length * 100)
          : null,
      };
    });
    const yieldValues = points.map((point) => point.yieldPercent).filter((value): value is number => value != null);
    const reportingValues = points.map((point) => point.reportingPercent).filter((value): value is number => value != null);
    const startMs = Date.parse(series.start);
    const endMs = Date.parse(series.end);
    const y = (value: number) => height - (Math.max(50, Math.min(150, value)) - 50) / 100 * height;
    const paths: string[] = [];
    let commands: string[] = [];
    let previous = 0;
    for (const point of points) {
      const timestamp = Date.parse(point.timestamp);
      if (point.yieldPercent == null || (previous && timestamp - previous > series.bucket_seconds * 1500)) {
        if (commands.length) paths.push(commands.join(" "));
        commands = [];
      }
      if (point.yieldPercent != null) {
        const x = (timestamp - startMs) / Math.max(1, endMs - startMs) * width;
        commands.push(`${commands.length ? "L" : "M"} ${x.toFixed(1)} ${y(point.yieldPercent).toFixed(1)}`);
        previous = timestamp;
      }
    }
    if (commands.length) paths.push(commands.join(" "));
    const qualifying = points.filter((point) => point.yieldPercent != null);
    const baselineWindow = qualifying.slice(0, Math.max(0, Math.floor(qualifying.length / 3)));
    const recentWindow = qualifying.slice(-Math.max(1, Math.floor(qualifying.length / 3)));
    const baseline = median(baselineWindow.map((point) => point.yieldPercent as number));
    const recent = median(recentWindow.map((point) => point.yieldPercent as number));
    const longRange = series.period === "month" || series.period === "year";
    const healthIndex = longRange && baseline && recent != null && qualifying.length >= minimumBaselineBuckets
      ? recent / baseline * 100
      : null;
    const firstObservedMs = qualifying.length ? Date.parse(qualifying[0].timestamp) : null;
    const lastObservedMs = qualifying.length ? Date.parse(qualifying[qualifying.length - 1].timestamp) : null;
    const observedWindowPercent = Math.min(100, qualifying.length * series.bucket_seconds / Math.max(1, (endMs - startMs) / 1000) * 100);
    return {
      points,
      paths,
      startMs,
      endMs,
      medianYield: median(yieldValues),
      medianReporting: median(reportingValues),
      healthIndex,
      qualifyingBuckets: qualifying.length,
      supportsBaseline: longRange,
      firstObservedMs,
      lastObservedMs,
      observedWindowPercent,
      y,
    };
  }, [series]);

  const active = activeIndex == null ? null : model?.points[activeIndex] ?? null;
  const selectNearest = (clientX: number, element: HTMLElement) => {
    if (!model?.points.length) return;
    const bounds = element.getBoundingClientRect();
    const target = model.startMs + Math.max(0, Math.min(1, (clientX - bounds.left) / Math.max(1, bounds.width))) * (model.endMs - model.startMs);
    let nearest = 0;
    let distance = Number.POSITIVE_INFINITY;
    model.points.forEach((point, index) => {
      const candidate = Math.abs(Date.parse(point.timestamp) - target);
      if (candidate < distance) { nearest = index; distance = candidate; }
    });
    setActiveIndex(nearest);
  };
  const baselineUnit = range === "year" ? "weeks" : "days";
  const remainingBaselineBuckets = Math.max(0, minimumBaselineBuckets - (model?.qualifyingBuckets ?? 0));
  const healthLabel = !model?.supportsBaseline
    ? "Compare a longer view"
    : model.healthIndex == null
      ? "Building reference"
      : model.healthIndex < 90 ? "Recent balance declined" : model.healthIndex < 96 ? "Recent balance lower" : "Recent balance stable";
  const healthDetail = !model?.supportsBaseline
    ? "Use 30 or 365 days for a recent-versus-earlier comparison."
    : model.healthIndex == null
      ? `Needs ${remainingBaselineBuckets} more qualifying ${baselineUnit}.`
      : "Recent output compared with the earlier observed reference.";
  const title = "Array channel health";
  const evidenceFormatter = new Intl.DateTimeFormat(undefined, range === "day"
    ? { hour: "numeric", minute: "2-digit" }
    : { month: "short", day: "numeric", year: range === "year" ? "numeric" : undefined });
  const evidenceRangeLabel = model?.firstObservedMs != null && model.lastObservedMs != null
    ? `${evidenceFormatter.format(new Date(model.firstObservedMs))} – ${evidenceFormatter.format(new Date(model.lastObservedMs))}`
    : "No comparable daylight evidence";

  return <>
    <section className="fleet-health glass-card">
      <div className="panel-history-heading">
        <div>
          <p className="eyebrow">Household fleet reference</p>
          <h2>{title}</h2>
          <p>The gold trend is the median normalized output across all comparable panel + microinverter channels. Every channel is evaluated at the same observed daylight moments, keeping shared weather and sun-angle changes common to the fleet reference.</p>
        </div>
        <div className="period-tabs" role="group" aria-label={`${title} period`}>
          {ranges.map((item) => <button key={item} className={range === item ? "active" : ""} onClick={() => selectRange(item)}>{labels[item]}</button>)}
        </div>
      </div>
      <div className="health-summary-strip">
        <div className="health-metric-card solar-metric">
          <div className="health-metric-top"><span>Fleet balance</span><i /></div>
          <strong>{model?.medianYield == null ? "—" : `${model.medianYield.toFixed(1)}%`}</strong>
          <small>100% = comparable-channel median</small>
          <div className="health-meter"><i style={{ width: `${Math.min(100, Math.max(0, (model?.medianYield ?? 0) / 110 * 100))}%` }} /></div>
        </div>
        <div className="health-metric-card continuity-metric">
          <div className="health-metric-top"><span>Evidence continuity</span><i /></div>
          <strong>{model?.medianReporting == null ? "—" : `${model.medianReporting.toFixed(0)}%`}</strong>
          <small>Channels present at matching intervals</small>
          <div className="health-meter"><i style={{ width: `${model?.medianReporting ?? 0}%` }} /></div>
        </div>
        <div className="health-metric-card comparison-metric">
          <div className="health-metric-top"><span>Recent vs earlier</span><i /></div>
          <strong>{model?.healthIndex == null ? "—" : `${model.healthIndex.toFixed(1)}%`}</strong>
          <small>{model?.supportsBaseline ? "Recent reference compared with earlier evidence" : "Available in the 30- and 365-day views"}</small>
          <div className="health-meter"><i style={{ width: `${model?.healthIndex == null ? 0 : Math.min(100, Math.max(0, model.healthIndex))}%` }} /></div>
        </div>
        <div className={`health-metric-card trend-metric${model?.healthIndex != null && model.healthIndex < 90 ? " low" : ""}`}>
          <div className="health-metric-top"><span>Trend readout</span><i /></div>
          <strong>{healthLabel}</strong>
          <small>{healthDetail}</small>
        </div>
      </div>
      <div className="fleet-timeline-context">
        <span><i />True rolling {labels[range]} window</span>
        <strong>{evidenceRangeLabel}</strong>
        <small>{model ? `${model.observedWindowPercent.toFixed(0)}% comparable evidence. Empty time remains empty.` : "Waiting for comparable daylight evidence."}</small>
      </div>
      <div className={`history-inspection-rail${active ? " active" : ""}`} role="status">
        {active ? <>
          <time>{new Intl.DateTimeFormat(undefined, range === "day"
            ? { hour: "numeric", minute: "2-digit" }
            : { month: "short", day: "numeric", year: range === "year" ? "numeric" : undefined }
          ).format(new Date(active.timestamp))}</time>
          <span className="solar"><i />Normalized yield <strong>{active.yieldPercent == null ? "Not comparable" : `${active.yieldPercent.toFixed(1)}%`}</strong></span>
          <span className="home"><i />Reporting <strong>{active.reportingPercent == null ? "Not observed" : `${active.reportingPercent.toFixed(0)}%`}</strong></span>
          <small>{active.comparable} comparable devices</small>
        </> : <small>Hover over the trend to inspect observed fleet evidence.</small>}
      </div>
      <div className="fleet-health-plot" onMouseMove={(event) => selectNearest(event.clientX, event.currentTarget)} onMouseLeave={() => setActiveIndex(null)}>
        <svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none" role="img" aria-label={`${title} over ${labels[range]}`}>
          {model && model.firstObservedMs != null && model.lastObservedMs != null && (() => {
            const denominator = Math.max(1, model.endMs - model.startMs);
            const firstX = Math.max(0, Math.min(width, (model.firstObservedMs - model.startMs) / denominator * width));
            const lastX = Math.max(0, Math.min(width, (model.lastObservedMs - model.startMs) / denominator * width));
            return <>
              {firstX > 1 && <rect x="0" y="0" width={firstX} height={height} className="fleet-unobserved-zone" />}
              {lastX < width - 1 && <rect x={lastX} y="0" width={width - lastX} height={height} className="fleet-unobserved-zone" />}
            </>;
          })()}
          <line x1="0" x2={width} y1={height / 2} y2={height / 2} className="median-rule" />
          {model?.paths.map((path, index) => <path key={index} d={path} className="fleet-health-line" />)}
          {active && model && active.yieldPercent != null && (() => {
            const x = (Date.parse(active.timestamp) - model.startMs) / Math.max(1, model.endMs - model.startMs) * width;
            return <><line x1={x} x2={x} y1="0" y2={height} className="history-hover-crosshair" /><circle cx={x} cy={model.y(active.yieldPercent)} r="4" className="history-hover-dot solar" /></>;
          })()}
        </svg>
        {loading && !series && <div className="chart-empty">Loading observed health evidence…</div>}
        {!loading && !model?.points.length && <div className="chart-empty">No comparable observations in this range</div>}
      </div>
      <p className="panel-history-footnote">100% is the household median across comparable channels. This can flag a channel that diverges from the fleet, but cannot identify the physical cause. Recent-versus-earlier is deterministic—not AI—and activates after 14 qualifying daily buckets (30 days) or weekly buckets (365 days). Empty periods are never treated as zero.</p>
    </section>
      {showDevices && <PanelPerformanceHistory range={range} series={series} loading={loading} refreshing={refreshing} />}
  </>;
}
