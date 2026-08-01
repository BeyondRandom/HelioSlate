import { describe, expect, it } from "vitest";

import { api } from "./api";

describe("HelioSlate API client", () => {
  it("exposes startup discovery and panel-history loaders", () => {
    expect(api.discoverPvs).toBeTypeOf("function");
    expect(api.saveAutomaticCredential).toBeTypeOf("function");
    expect(api.snapshot).toBeTypeOf("function");
    expect(api.panelHistory).toBeTypeOf("function");
    expect(api.panelPerformance).toBeTypeOf("function");
  });
});
