import { describe, expect, it } from "vitest";
import { cablePositions, flowSpeed, outlets } from "./energyPaths";
import { discharge, weatherAssets } from "./weatherScene";

describe("Energy flow", () => {
  it("stops on missing or idle readings and reverses for imports", () => {
    for (const value of [null, 0, -1, NaN, Infinity]) {
      expect(flowSpeed(value)).toBe(0);
      expect(flowSpeed(value, true)).toBe(0);
    }
    expect(flowSpeed(1)).toBeGreaterThan(0);
    expect(flowSpeed(5400)).toBeGreaterThan(flowSpeed(300));
    expect(flowSpeed(1800, true)).toBe(-flowSpeed(1800));
  });

  it("keeps lights on both cables and moves smoothly around the corners", () => {
    for (const ends of Object.values(outlets)) {
      const { point, length } = cablePositions(ends);
      expect(point(0)).toEqual(ends.slice(0, 2));
      expect(point(length)[0]).toBeCloseTo(ends[2]);
      expect(point(length)[1]).toBeCloseTo(ends[3]);
      for (let i = 1; i <= length; i++) {
        const [x, y] = point(i - 1);
        const [nextX, nextY] = point(i);
        expect(Math.hypot(nextX - x, nextY - y)).toBeCloseTo(1, 3);
      }
    }
  });
});

describe("Weather scenes", () => {
  it("fully extinguishes lightning between the three strikes and across a loop", () => {
    for (const t of [0, 1.8, 3.9, 6, 10, 11.8]) expect(discharge(t).intensity).toBe(0);
    for (const t of [0.6, 4.8, 8.4]) {
      expect(discharge(t).intensity).toBe(1);
      expect(discharge(t + 11.8).intensity).toBe(1);
    }
  });

  it("selects distinct art for day, night, fog, freezing fog and missing reports", () => {
    expect(weatherAssets("clear", true)).toContain("sun");
    expect(weatherAssets("clear", false)).toContain("moon");
    expect(weatherAssets("fog", true)).toContain("pine");
    expect(weatherAssets("rime-fog", false)).toContain("rime");
    expect(weatherAssets("unknown", true)).toEqual(["query"]);
    expect(weatherAssets("unavailable", true)).toContain("sad");
    expect(weatherAssets("thunderstorm-hail", false)).toContain("fork");
  });
});
