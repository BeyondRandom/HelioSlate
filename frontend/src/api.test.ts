import { afterEach, describe, expect, it, vi } from "vitest";

import { api, PrivateNetworkUnavailableError } from "./api";

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("HelioSlate API client", () => {
  it("exposes startup discovery and panel-history loaders", () => {
    expect(api.discoverPvs).toBeTypeOf("function");
    expect(api.saveAutomaticCredential).toBeTypeOf("function");
    expect(api.snapshot).toBeTypeOf("function");
    expect(api.panelHistory).toBeTypeOf("function");
    expect(api.panelPerformance).toBeTypeOf("function");
  });

  it("turns browser fetch failures into a private-network recovery signal", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));

    await expect(api.snapshot()).rejects.toBeInstanceOf(PrivateNetworkUnavailableError);
  });
});
