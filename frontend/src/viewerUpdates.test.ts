import { describe, expect, it } from "vitest";
import type { RemoteSession } from "./types";
import { dashboardUpdatePath, isUpdateLink } from "./viewerUpdates";

const viewer: RemoteSession = {
  id: "1", remote: true, login: "viewer@example.org", display_name: "Demo", role: "viewer",
  status: "approved", refresh_id: null,
};

describe("private dashboard updates", () => {
  it("reloads once per request and ignores revisions already present at launch", () => {
    const updated = { ...viewer, refresh_id: "first" };
    const second = { ...updated, refresh_id: "second" };
    expect(dashboardUpdatePath(null, updated, "/")).toBeNull();
    expect(dashboardUpdatePath(viewer, updated, "/")).toContain("/refresh/");
    expect(dashboardUpdatePath(updated, updated, "/")).toBeNull();
    expect(dashboardUpdatePath(updated, second, "/")).toContain("/refresh/");
    expect(dashboardUpdatePath(viewer, { ...updated, id: "2" }, "/")).toBeNull();
  });
  it("updates stale builds once and leaves local and revoked views alone", () => {
    const newRelease = { ...viewer, app_version: "9.9.9", refresh_id: "next" };
    const path = dashboardUpdatePath(null, newRelease, "/")!;
    expect(path).toMatch(/^\/refresh\/9\.9\.9\/live-/);
    expect(dashboardUpdatePath(null, newRelease, path)).toBeNull();
    expect(dashboardUpdatePath(viewer, { ...viewer, remote: false, refresh_id: "next" }, "/")).toBeNull();
    expect(dashboardUpdatePath(null, { ...newRelease, remote: false }, "/")).toContain("/refresh/9.9.9/");
    expect(dashboardUpdatePath(null, newRelease, "/install")).toContain("/install/9.9.9/");
    expect(dashboardUpdatePath(null, newRelease, "/install/9.9.9/123")).toBeNull();
    expect(dashboardUpdatePath(viewer, { ...newRelease, status: "revoked" }, "/")).toBeNull();
    expect(isUpdateLink(path)).toBe(false);
    expect(isUpdateLink("/refresh/0.17.0/fedcba9876543210")).toBe(true);
  });
});
