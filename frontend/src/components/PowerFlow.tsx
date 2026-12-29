import type { Snapshot, WeatherResponse } from "../types";
import { EnergyScene } from "./EnergyScene";
import { gridReading, isCurrent, power } from "../readings";

export function PowerFlow({ snapshot, weather }: { snapshot: Snapshot; weather: WeatherResponse | null }) {
  const { flow, connection } = snapshot;
  const solar = flow.solar_w.value;
  const home = flow.home_w.value;
  const { exporting, importing, watts: grid, moving } = gridReading(snapshot);
  const direction = exporting ? "Export" : importing ? "Import" : grid == null ? "Grid" : "Balanced";

  return (
    <section className="flow-card glass-card" aria-label="Live energy flow">
      <div className="card-heading">
        <div><p className="eyebrow">{["live", "demo"].includes(connection.state) ? "Power now" : "Last reading"}</p><h2>Energy flow</h2></div>
        <span className={`status-pill ${connection.state}`}>
          <span className="status-dot" />
          {connection.state === "demo" ? "Preview" : connection.state}
        </span>
      </div>
      <EnergyScene
        solar={isCurrent(snapshot, flow.solar_w) ? solar : null}
        grid={moving ? grid : null}
        importing={importing}
        weather={weather}
      />
      <div className="flow-values">
        <div className="solar-text"><span>Solar</span><strong>{power(solar)}</strong></div>
        <div className="home-text"><span>Home</span><strong>{power(home)}</strong></div>
        <div className={exporting ? "export-text" : importing ? "import-text" : ""}>
          <span>{direction}</span><strong>{power(grid)}</strong>
        </div>
      </div>
      <div className="direct-use">
        <span>Solar used at home</span>
        <strong>{power(flow.self_consumed_w.value)}</strong>
      </div>
    </section>
  );
}
