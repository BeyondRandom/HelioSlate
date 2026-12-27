import { describe, expect, it } from "vitest";
import { energy, gridReading, power } from "./readings";
import type { Freshness, Snapshot } from "./types";

function sample(incoming: number | null, outgoing: number | null, state = "live", freshness: Freshness = "live") {
  return {
    flow: {
      grid_import_w: { value: incoming, freshness },
      grid_export_w: { value: outgoing, freshness },
    },
    connection: { state },
  } as Snapshot;
}

describe("dashboard readings", () => {
  it("keeps a missing reading distinct from measured zero", () => {
    expect(energy(null)).toBe("—");
    expect(power(null)).toBe("—");
    expect(power(0)).toBe("0 W");
    expect(gridReading(sample(0, null))).toMatchObject({ watts: null, tone: "neutral", moving: false });
    expect(gridReading(sample(0, 0))).toMatchObject({ watts: 0, tone: "neutral", moving: false });
  });

  it("uses the reported direction and scales the displayed power", () => {
    expect(gridReading(sample(0, 1200))).toMatchObject({ watts: 1200, tone: "export", moving: true });
    expect(gridReading(sample(800, 0))).toMatchObject({ watts: 800, tone: "import", moving: true });
    expect(power(1200)).toBe("1.20 kW");
  });

  it("keeps the last value visible without animating stale or offline readings", () => {
    expect(gridReading(sample(270, 0, "offline"))).toMatchObject({ watts: 270, moving: false });
    expect(gridReading(sample(0, 500, "live", "stale"))).toMatchObject({ watts: 500, moving: false });
  });
});
