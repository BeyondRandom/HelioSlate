import type { CSSProperties } from "react";
import { GridIcon, HomeIcon, SunIcon } from "./Icons";
import type { Snapshot } from "../types";

function power(value: number | null): string {
  if (value == null) return "—";
  if (value >= 1000) return `${(value / 1000).toFixed(2)} kW`;
  return `${Math.round(value)} W`;
}

type FlowStyle = CSSProperties & Record<`--${string}`, string | number>;

function packetCount(watts: number, reference: number): number {
  if (watts <= 5) return 0;
  const share = reference > 0 ? watts / reference : 1;
  if (share < 0.04) return 1;
  if (share < 0.18) return 2;
  if (share < 0.42) return 3;
  if (share < 0.72) return 4;
  return 5;
}

function PacketStream({
  tone,
  watts,
  reference,
}: {
  tone: "solar" | "grid";
  watts: number;
  reference: number;
}) {
  const count = packetCount(watts, reference);
  if (!count) return null;
  return (
    <span className={`packet-stream ${tone}-stream`}>
      {Array.from({ length: 5 }, (_, index) => (
        <i
          key={index}
          className={`energy-packet ${index < count ? "is-visible" : ""}`}
          style={{ "--packet-delay": `${(-3.2 * index / 5).toFixed(2)}s` } as FlowStyle}
        />
      ))}
    </span>
  );
}

export function PowerFlow({ snapshot }: { snapshot: Snapshot }) {
  const { flow } = snapshot;
  const solarWatts = Math.max(0, flow.solar_w.value ?? 0);
  const homeWatts = Math.max(0, flow.home_w.value ?? 0);
  const importWatts = Math.max(0, flow.grid_import_w.value ?? 0);
  const exportWatts = Math.max(0, flow.grid_export_w.value ?? 0);
  const selfConsumedWatts = Math.max(
    0,
    flow.self_consumed_w.value ?? Math.min(solarWatts, homeWatts),
  );
  const exporting = exportWatts > 5;
  const importing = !exporting && importWatts > 5;
  const solarActive = solarWatts > 5;
  const homeActive = homeWatts > 5;
  const gridActive = importing || exporting;
  const gridValue = exporting ? exportWatts : importWatts;
  const homeReference = Math.max(homeWatts, selfConsumedWatts + importWatts, 1);
  const routeReference = Math.max(homeWatts, solarWatts, gridValue, 1);
  const solarShare = Math.min(1, selfConsumedWatts / homeReference);
  const gridShare = Math.min(1, importWatts / homeReference);
  const exportShare = Math.min(1, exportWatts / Math.max(solarWatts, 1));
  const homeSourceClass = gridShare > solarShare && gridShare > 0.04
    ? "grid-dominant"
    : solarShare > 0.04
      ? "solar-dominant"
      : "";
  const stageStyle = {
    "--solar-share": solarShare.toFixed(3),
    "--grid-share": gridShare.toFixed(3),
    "--export-share": exportShare.toFixed(3),
  } as FlowStyle;

  return (
    <section className="flow-card glass-card" aria-label="Live energy flow">
      <div className="card-heading">
        <div>
          <p className="eyebrow">Right now</p>
          <h2>Energy flow</h2>
        </div>
        <span className={`status-pill ${snapshot.connection.state}`}>
          <span className="status-dot" />
          {snapshot.connection.state === "demo" ? "Preview" : snapshot.connection.state}
        </span>
      </div>

      <div
        className={`flow-stage ${exporting ? "is-exporting" : importing ? "is-importing" : "is-balanced"}`}
        style={stageStyle}
      >
        <div className={`flow-node solar-node ${solarActive ? "is-producing" : ""}`}>
          <span className="node-icon"><SunIcon /></span>
          <span className="node-label">Solar</span>
          <strong>{power(flow.solar_w.value)}</strong>
          <span className="node-meta">Generating</span>
        </div>

        <div className={`energy-line solar-line ${solarActive ? "is-active" : "is-idle"}`} aria-hidden="true">
          <span className="route-track solar-track" />
          <PacketStream tone="solar" watts={solarWatts} reference={routeReference} />
        </div>

        <div className={`flow-hub ${gridActive || solarActive ? "is-active" : "is-idle"}`} aria-hidden="true">
          <span className="vertical-track" />
          <span className="hub-core" />
          {importing && (
            <span className="vertical-stream import-up">
              <PacketStream tone="grid" watts={importWatts} reference={routeReference} />
            </span>
          )}
          {exporting && (
            <span className="vertical-stream export-down">
              <PacketStream tone="solar" watts={exportWatts} reference={routeReference} />
            </span>
          )}
        </div>

        <div className={`energy-line home-line ${homeActive ? "is-active" : "is-idle"}`} aria-hidden="true">
          <span className="route-track home-track" />
          <PacketStream tone="solar" watts={selfConsumedWatts} reference={homeReference} />
          {importing && <PacketStream tone="grid" watts={importWatts} reference={homeReference} />}
        </div>

        <div className={`flow-node home-node ${homeActive ? "is-receiving" : ""} ${homeSourceClass}`}>
          <span className="receiver-glow solar-receiver" aria-hidden="true" />
          <span className="receiver-glow grid-receiver" aria-hidden="true" />
          <span className="node-icon"><HomeIcon /></span>
          <span className="node-label">Home</span>
          <strong>{power(flow.home_w.value)}</strong>
          <span className="node-meta">Using now</span>
        </div>

        <div className={`energy-line grid-line ${exporting ? "is-exporting" : "is-importing"} ${gridActive ? "is-active" : "is-idle"}`} aria-hidden="true">
          <span className={`route-track ${exporting ? "solar-track" : "grid-track"}`} />
          {exporting
            ? <PacketStream tone="solar" watts={exportWatts} reference={routeReference} />
            : <PacketStream tone="grid" watts={importWatts} reference={routeReference} />}
        </div>

        <div className={`flow-node grid-node ${exporting ? "exporting is-receiving-solar" : importing ? "importing is-producing-grid" : "idle"}`}>
          {exporting && <span className="receiver-glow export-receiver" aria-hidden="true" />}
          <span className="node-icon"><GridIcon /></span>
          <span className="node-label">Grid</span>
          <strong>{power(gridValue)}</strong>
          <span className="node-meta">{exporting ? "Exporting" : importing ? "Importing" : "Balanced"}</span>
        </div>
      </div>

      <div className="flow-footer">
        <span>
          <span className="legend-dot solar" /> Solar generated
          <strong>{power(flow.solar_w.value)}</strong>
        </span>
        <span>
          <span className="legend-dot home" /> Used directly
          <strong>{power(flow.self_consumed_w.value)}</strong>
        </span>
        <span>
          <span className={`legend-dot ${exporting ? "export" : "import"}`} />
          {exporting ? "Sent to grid" : "Drawn from grid"}
          <strong>{power(gridValue)}</strong>
        </span>
      </div>
    </section>
  );
}
