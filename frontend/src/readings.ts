import type { Measurement, Snapshot } from "./types";

const kwh = new Intl.NumberFormat(undefined, { minimumFractionDigits: 1, maximumFractionDigits: 1 });

export function energy(value: number | null): string {
  return value == null ? "—" : `${kwh.format(value)} kWh`;
}

export function power(value: number | null): string {
  if (value == null) return "—";
  if (value >= 1000) return `${(value / 1000).toFixed(2)} kW`;
  return `${Math.round(value)} W`;
}

// Keep the last reading visible, but only animate current measurements.
export function isCurrent(snapshot: Snapshot, reading: Measurement): boolean {
  return snapshot.connection.state === "demo" ||
    (snapshot.connection.state === "live" && reading.freshness === "live");
}

export function gridReading(snapshot: Snapshot) {
  const { grid_import_w: incoming, grid_export_w: outgoing } = snapshot.flow;
  const exporting = (outgoing.value ?? 0) > 0;
  const importing = !exporting && (incoming.value ?? 0) > 0;
  const reading = exporting ? outgoing : incoming;
  const balanced = outgoing.value === 0 && incoming.value === 0;
  return {
    exporting, importing,
    tone: exporting ? "export" : importing ? "import" : "neutral",
    watts: exporting || importing ? reading.value : balanced ? 0 : null,
    moving: (exporting || importing) && isCurrent(snapshot, reading),
  };
}
