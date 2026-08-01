import { GridIcon, HomeIcon, SunIcon } from "./Icons";
import type { Snapshot } from "../types";

function power(value: number | null): string {
  if (value == null) return "—";
  if (value >= 1000) return `${(value / 1000).toFixed(2)} kW`;
  return `${Math.round(value)} W`;
}

export function PowerFlow({ snapshot }: { snapshot: Snapshot }) {
  const { flow } = snapshot;
  const exporting = (flow.grid_export_w.value ?? 0) > 0;
  const gridValue = exporting ? flow.grid_export_w.value : flow.grid_import_w.value;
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

      <div className="flow-stage">
        <div className="flow-node solar-node">
          <span className="node-icon"><SunIcon /></span>
          <span className="node-label">Solar</span>
          <strong>{power(flow.solar_w.value)}</strong>
          <span className="node-meta">Generating</span>
        </div>

        <div className="energy-line solar-line" aria-hidden="true">
          <span className="particle p1" />
          <span className="particle p2" />
          <span className="particle p3" />
        </div>

        <div className="flow-hub" aria-hidden="true">
          <span />
        </div>

        <div className="energy-line home-line" aria-hidden="true">
          <span className="particle p1" />
          <span className="particle p2" />
        </div>

        <div className="flow-node home-node">
          <span className="node-icon"><HomeIcon /></span>
          <span className="node-label">Home</span>
          <strong>{power(flow.home_w.value)}</strong>
          <span className="node-meta">Using now</span>
        </div>

        <div className={`energy-line grid-line ${exporting ? "is-exporting" : "is-importing"}`} aria-hidden="true">
          <span className="particle p1" />
          <span className="particle p2" />
          <span className="particle p3" />
        </div>

        <div className={`flow-node grid-node ${exporting ? "exporting" : "importing"}`}>
          <span className="node-icon"><GridIcon /></span>
          <span className="node-label">Grid</span>
          <strong>{power(gridValue)}</strong>
          <span className="node-meta">{exporting ? "Exporting" : "Importing"}</span>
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

