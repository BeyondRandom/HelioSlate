import packageInfo from "../package.json";
import type { RemoteSession } from "./types";

export function isInstalledApp(): boolean {
  return Boolean(window.matchMedia?.("(display-mode: standalone)").matches
    || (navigator as Navigator & { standalone?: boolean }).standalone);
}

export function dashboardUpdatePath(
  previous: RemoteSession | null, current: RemoteSession, pathname: string,
): string | null {
  if (current.status !== "approved") return null;
  const requested = current.remote && previous?.remote && previous.status === "approved"
    && previous.id === current.id && previous.login === current.login
    && current.refresh_id && current.refresh_id !== previous.refresh_id;
  const version = current.app_version || packageInfo.version;
  const prefix = `/refresh/${encodeURIComponent(version)}/`;
  // Make one attempt per host version, even if the host serves a mixed build.
  const installPrefix = `/install/${encodeURIComponent(version)}/`;
  const upgrade = version !== packageInfo.version && !pathname.startsWith(prefix)
    && !pathname.startsWith(installPrefix);
  if (!requested && !upgrade) return null;
  if (pathname === "/install" || pathname.startsWith("/install/")) return installPrefix + Date.now();
  return prefix + "live-" + Date.now();
}

export function isUpdateLink(pathname: string) {
  return /^\/refresh\/[^/]+\/[a-f0-9]{16}$/.test(pathname);
}
