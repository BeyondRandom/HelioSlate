import { afterEach, describe, expect, it, vi } from "vitest";

import { api, ApiError, PrivateNetworkUnavailableError } from "./api";
import { classifyFailure } from "./useHouseholdConnection";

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

  it("rechecks access with the existing dashboard ID and bypasses cached approvals", async () => {
    vi.stubGlobal("window", { localStorage: { getItem: () => "same-dashboard" } });
    vi.stubGlobal("navigator", { userAgent: "iPhone" });
    const fetch = vi.fn().mockImplementation(async () => Response.json({ status: "pending" }));
    vi.stubGlobal("fetch", fetch);
    const { signal } = new AbortController();
    await api.remoteSession(signal);
    await api.remoteSession(signal);
    expect(fetch).toHaveBeenCalledTimes(2);
    for (const [url, options] of fetch.mock.calls) {
      expect(url).toBe("/api/v1/remote/session");
      expect(options).toMatchObject({
        cache: "no-store", signal,
        headers: { "X-HelioSlate-Device-Id": "same-dashboard" },
      });
    }
  });

  it("distinguishes reachability, authentication, rate limiting and failed readings", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({}, { status: 401 })));
    await expect(api.snapshot()).rejects.toMatchObject({ status: 401 });
    expect(classifyFailure(new ApiError(401, "Unauthorized"), false)).toBe("identity");
    expect(classifyFailure(new ApiError(403, "Forbidden"), true)).toBe("identity");
    expect(classifyFailure(new ApiError(429, "Slow down"), false)).toBe("busy");
    expect(classifyFailure(new ApiError(503, "Unavailable"), true)).toBe("readings");
    expect(classifyFailure(new PrivateNetworkUnavailableError(), false)).toBe("unreachable");
    expect(classifyFailure(new DOMException("Timed out", "AbortError"), false)).toBe("unreachable");
  });
});
