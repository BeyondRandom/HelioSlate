import { useEffect, useMemo, useState } from "react";
import { api } from "../api";
import type { HistoryRange, PanelPerformanceSeries } from "../types";
import { PanelPerformanceHistory } from "./PanelPerformanceHistory";

interface Props {
  mode: "panels" | "microinverters";
  historyToken: string | null;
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

function median(values: number[]): number | null {
  if (!values.length) return null;
  const ordered = [...values].sort((a, b) => a - b);
  const middle = Math.floor(ordered.length / 2);
  return ordered.length % 2
    ? ordered[middle]
    : (ordered[middle - 1] + ordered[middle]) / 2;
}

export function FleetHealthDashboard({ mode, historyToken, showDevices = false }: Props) {
  const [range, setRange] = useState<HistoryRange>("month");
  const [series, setSeries] = useState<PanelPerformanceSeries | null>(null);
  const [loading, setLoading] = useState(true);
  const [activeIndex, setActiveIndex] = useState<number | null>(null);

  useEffect(() => {
    let current = true;
    setLoading(true);
    api.panelPerformance(range)
      .then((result) => { if (current) setSeries(result); })
      .catch(() => { if (current) setSeries(null); })
      .finally(() => { if (current) setLoading(false); });
    return () => { current = false; };
  }, [historyToken, range]);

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
    const healthIndex = longRange && baseline && recent != null && qualifying.length >= 14
      ? recent / baseline * 100
      : null;
    return {
      points,
      paths,
      startMs,
      endMs,
      medianYield: median(yieldValues),
      medianReporting: median(reportingValues),
      healthIndex,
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
  const healthLabel = model?.healthIndex == null
    ? "Learning baseline"
    : model.healthIndex < 90 ? "Sustained relative decline" : model.healthIndex < 96 ? "Watch relative trend" : "Stable channel balance";
  const title = mode === "panels" ? "Panel output health" : "Microinverter operational evidence";

  return <>
    <section className="fleet-health glass-card">
      <div className="panel-history-heading">
        <div>
          <p className="eyebrow">Observed performance over time</p>
          <h2>{title}</h2>
          <p>{mode === "panels"
            ? "Normalized yield compares each panel channel with the household median during identical observed intervals. It cannot distinguish shade, debris, wiring, module, or inverter causes."
            : "Reporting continuity and normalized channel output use only telemetry the PVS actually supplied. Missing diagnostics remain unavailable rather than inferred."}</p>
        </div>
        <div className="period-tabs" role="group" aria-label={`${title} period`}>
          {ranges.map((item) => <button key={item} className={range === item ? "active" : ""} onClick={() => setRange(item)}>{labels[item]}</button>)}
        </div>
      </div>
      <div className="health-summary-strip">
        <div><span>Fleet normalized yield</span><strong>{model?.medianYield == null ? "—" : `${model.medianYield.toFixed(1)}%`}</strong></div>
        <div><span>Relative reporting continuity</span><strong>{model?.medianReporting == null ? "—" : `${model.medianReporting.toFixed(0)}%`}</strong></div>
        <div><span>Fleet-balance baseline</span><strong>{model?.healthIndex == null ? "—" : `${model.healthIndex.toFixed(1)}%`}</strong></div>
        <div><span>Status</span><strong className={model?.healthIndex != null && model.healthIndex < 90 ? "low" : ""}>{healthLabel}</strong></div>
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
      <p className="panel-history-footnote">A 100% normalized yield tracks the household median. Fleet-balance baseline status is available only for 30- and 365-day ranges after at least 14 qualifying buckets; no missing interval is filled or extrapolated.</p>
    </section>
    {showDevices && <PanelPerformanceHistory range={range} series={series} loading={loading} context={mode} />}
  </>;
}
