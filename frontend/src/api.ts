import type { HistoryCollectionSummary, HistoryLedger, HistoryRange, HistorySample, HistorySeries, HouseholdAccess, NodeStatus, OnboardingFunnelStatus, PanelHistory, PanelPerformanceSeries, RemoteAccessStatus, RemoteSession, SetupStatus, Snapshot, TariffSettings, WeatherLocationSearchResult, WeatherResponse } from "./types";

import { isInstalledApp } from "./viewerUpdates";
import packageInfo from "../package.json";

let dashboardRegistration: { id: string; label: string } | null = null;

export class ApiError extends Error {
  constructor(readonly status: number, message: string) {
    super(message);
    this.name = "ApiError";
  }
}

export class PrivateNetworkUnavailableError extends Error {
  constructor() {
    super("HelioSlate could not reach the private household network.");
    this.name = "PrivateNetworkUnavailableError";
  }
}

function currentDashboardRegistration(): { id: string; label: string } {
  if (dashboardRegistration) return dashboardRegistration;
  const storageKey = "helioslate-dashboard-id";
  let id = "";
  try {
    id = window.localStorage.getItem(storageKey) ?? "";
    if (!id) {
      id = window.crypto.randomUUID();
      window.localStorage.setItem(storageKey, id);
    }
  } catch {
    id = window.crypto.randomUUID();
  }
  const agent = navigator.userAgent;
  const isIPad = /iPad/i.test(agent) || (/Macintosh/i.test(agent) && navigator.maxTouchPoints > 1);
  const device = /iPhone/i.test(agent)
    ? "iPhone"
    : isIPad
      ? "iPad"
      : /Android/i.test(agent)
        ? "Android"
        : /Windows/i.test(agent)
          ? "Windows"
          : /Macintosh|Mac OS X/i.test(agent)
            ? "Mac"
            : /Linux/i.test(agent)
              ? "Linux"
              : "Remote device";
  const browser = /Edg/i.test(agent)
    ? "Edge"
    : /CriOS|Chrome/i.test(agent)
      ? "Chrome"
      : /FxiOS|Firefox/i.test(agent)
        ? "Firefox"
        : /Safari/i.test(agent)
          ? "Safari"
          : "browser";
  const surface = isInstalledApp() ? "Home Screen app" : browser;
  dashboardRegistration = { id, label: `${device} - ${surface} - v${packageInfo.version}` };
  return dashboardRegistration;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...init?.headers,
      },
    });
  } catch (error) {
    // Browsers intentionally do not reveal whether Tailscale is installed or
    // connected. A failed private-host fetch is the useful signal we can show.
    if (error instanceof TypeError) throw new PrivateNetworkUnavailableError();
    throw error;
  }
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: string } | null;
    throw new ApiError(response.status, body?.detail ?? `Request failed (${response.status})`);
  }
  return response.json() as Promise<T>;
}

export const api = {
  remoteSession: (signal?: AbortSignal) => {
    const dashboard = currentDashboardRegistration();
    return request<RemoteSession>("/api/v1/remote/session", {
      signal,
      cache: "no-store",
      headers: {
        "X-HelioSlate-Device-Id": dashboard.id,
        "X-HelioSlate-Device-Label": dashboard.label,
      },
    });
  },
  remoteStatus: () => request<RemoteAccessStatus>("/api/v1/remote/status"),
  enableRemoteAccess: (
    ownerEmail?: string,
    ownerName?: string,
    remoteUrl?: string,
  ) =>
    request<RemoteAccessStatus & { restart_required: boolean }>("/api/v1/remote/enable", {
      method: "POST",
      body: JSON.stringify({
        owner_email: ownerEmail || null,
        owner_name: ownerName || null,
        remote_url: remoteUrl || null,
      }),
    }),
  disableRemoteAccess: () =>
    request<{ enabled: false; restart_required: boolean }>("/api/v1/remote/disable", {
      method: "POST",
    }),
  snapshot: (signal?: AbortSignal) => request<Snapshot>("/api/v1/snapshot", { signal, cache: "no-store" }),
  refresh: () => request<Snapshot>("/api/v1/refresh", { method: "POST" }),
  history: (signal?: AbortSignal) => request<HistorySample[]>("/api/v1/history?hours=24", { signal }),
  historySummary: (signal?: AbortSignal) => request<HistoryCollectionSummary>("/api/v1/history/summary", { signal }),
  historySeries: (period: HistoryRange, signal?: AbortSignal) =>
    request<HistorySeries>(`/api/v1/history/series?period=${period}`, { signal }),
  panelHistory: (signal?: AbortSignal) => request<PanelHistory>("/api/v1/panels?hours=24", { signal }),
  panelPerformance: (period: HistoryRange) =>
    request<PanelPerformanceSeries>(`/api/v1/panels/series?period=${period}`),
  dayLedger: (signal?: AbortSignal) => request<Pick<HistoryLedger, "generated_at"> & {
    periods: Pick<HistoryLedger["periods"], "day">;
  }>("/api/v1/history/ledger?period=day", { signal }),
  ledger: (signal?: AbortSignal) => request<HistoryLedger>("/api/v1/history/ledger", { signal }),
  tariff: () => request<TariffSettings>("/api/v1/settings/tariff"),
  saveTariff: (exportCreditPerKwh: number | null, importCostPerKwh: number | null) =>
    request<TariffSettings>("/api/v1/settings/tariff", {
      method: "POST",
      body: JSON.stringify({
        export_credit_per_kwh: exportCreditPerKwh,
        import_cost_per_kwh: importCostPerKwh,
      }),
    }),
  weather: (signal?: AbortSignal) => request<WeatherResponse>("/api/v1/weather", { signal }),
  searchWeatherLocations: (query: string) =>
    request<WeatherLocationSearchResult[]>(`/api/v1/weather/search?q=${encodeURIComponent(query)}`),
  saveWeatherLocation: (latitude: number, longitude: number, label: string) =>
    request<WeatherResponse>("/api/v1/settings/weather", {
      method: "POST",
      body: JSON.stringify({ latitude, longitude, label }),
    }),
  setupStatus: () => request<SetupStatus>("/api/v1/setup/status"),
  nodeStatus: () => request<NodeStatus>("/api/v1/node/status"),
  configureHost: (serverName: string) =>
    request<{ mode: "host"; restart_required: boolean }>("/api/v1/node/host", {
      method: "POST",
      body: JSON.stringify({ server_name: serverName }),
    }),
  inspectRemoteServer: (serverUrl: string) =>
    request<{ fingerprint: string }>("/api/v1/node/inspect-remote", {
      method: "POST",
      body: JSON.stringify({ server_url: serverUrl }),
    }),
  connectToServer: (
    serverUrl: string,
    pairingCode: string,
    clientName: string,
    expectedCertificateFingerprint: string,
  ) =>
    request<{
      mode: "client";
      server_name: string;
      certificate_fingerprint: string;
      restart_required: boolean;
    }>("/api/v1/node/connect", {
      method: "POST",
      body: JSON.stringify({
        server_url: serverUrl,
        pairing_code: pairingCode,
        client_name: clientName,
        expected_certificate_fingerprint: expectedCertificateFingerprint,
      }),
    }),
  createPairingCode: () =>
    request<{ pairing_code: string; expires_at: string }>("/api/v1/pairing/code", {
      method: "POST",
    }),
  householdAccess: (signal?: AbortSignal) => request<HouseholdAccess>("/api/v1/household/access", { signal }),
  renameHousehold: (householdName: string) =>
    request<{ household_name: string }>("/api/v1/household/name", {
      method: "PATCH",
      body: JSON.stringify({ household_name: householdName }),
    }),
  createHouseholdInvitation: (
    email: string,
    displayName: string | null,
    tailscaleShareUrl?: string,
  ) =>
    request<{
      invitation: HouseholdAccess["invitations"][number];
      email_sent: boolean;
      email_draft: { to: string; subject: string; body: string };
      mailto_url: string | null;
    }>(
      "/api/v1/household/invitations",
      {
        method: "POST",
        body: JSON.stringify({
          email,
          display_name: displayName,
          send_email: false,
          tailscale_share_url: tailscaleShareUrl || null,
        }),
      },
    ),
  cancelHouseholdInvitation: (invitationId: string) =>
    request<{ cancelled: true; network_revoked: boolean }>(
      `/api/v1/household/invitations/${invitationId}`,
      { method: "DELETE" },
    ),
  configureTailscaleInvites: (credential: string) =>
    request<{ configured: true; device_name: string }>("/api/v1/integrations/tailscale", {
      method: "POST",
      body: JSON.stringify({ credential }),
    }),
  configureTailscaleOAuth: (clientId: string, clientSecret: string) =>
    request<{ configured: true; device_name: string; auth_method: "oauth" }>(
      "/api/v1/integrations/tailscale/oauth",
      {
        method: "POST",
        body: JSON.stringify({ client_id: clientId, client_secret: clientSecret }),
      },
    ),
  removeTailscaleIntegration: () =>
    request<{ configured: false }>("/api/v1/integrations/tailscale", {
      method: "DELETE",
    }),
  configureEmail: (
    smtpHost: string,
    smtpPort: number,
    sender: string,
    appPassword: string,
    useTls: boolean,
  ) =>
    request<{ configured: true; sender: string }>("/api/v1/integrations/email", {
      method: "POST",
      body: JSON.stringify({
        smtp_host: smtpHost,
        smtp_port: smtpPort,
        sender,
        app_password: appPassword,
        use_tls: useTls,
      }),
    }),
  removeEmailIntegration: () =>
    request<{ configured: false }>("/api/v1/integrations/email", {
      method: "DELETE",
    }),
  onboardingFunnelStatus: () =>
    request<OnboardingFunnelStatus>("/api/v1/remote/funnel"),
  enableOnboardingFunnel: () =>
    request<OnboardingFunnelStatus>("/api/v1/remote/funnel", { method: "POST" }),
  disableOnboardingFunnel: () =>
    request<{ enabled: false }>("/api/v1/remote/funnel", { method: "DELETE" }),
  approveHouseholdRequest: (requestId: string) =>
    request<{ status: "approved" }>(`/api/v1/household/requests/${requestId}/approve`, {
      method: "POST",
    }),
  denyHouseholdRequest: (requestId: string) =>
    request<{ status: "denied" }>(`/api/v1/household/requests/${requestId}/deny`, {
      method: "POST",
    }),
  requestViewerUpdate: (memberId: string, action: "refresh" | "email", linkId?: string) =>
    request<{ sent?: boolean; requested?: boolean }>(
      `/api/v1/household/members/${encodeURIComponent(memberId)}/update`,
      { method: "POST", body: JSON.stringify({ action, link_id: linkId }) },
    ),
  viewerUpdateLink: (memberId: string) =>
    request<{ url: string; link_id: string; draft: { to: string; subject: string; body: string } | null }>(
      `/api/v1/household/members/${encodeURIComponent(memberId)}/update`,
      { method: "POST", body: JSON.stringify({ action: "link" }) },
    ),
  revokeHouseholdMember: (clientId: string) =>
    request<{ revoked: true; network_revoked?: boolean; network_review_required?: boolean }>(`/api/v1/household/members/${clientId}`, {
      method: "DELETE",
    }),
  setHost: (host: string) =>
    request<{ host: string }>("/api/v1/setup/host", {
      method: "POST",
      body: JSON.stringify({ host }),
    }),
  probe: () =>
    request<{ reachable: boolean; latency_ms: number; response: unknown }>(
      "/api/v1/setup/probe",
      { method: "POST" },
    ),
  discoverPvs: () =>
    request<{ candidates: Array<{ host: string; firmware: string }> }>(
      "/api/v1/setup/discover",
      { method: "POST" },
    ),
  inspectCertificate: () =>
    request<{
      fingerprint: string;
      subject: string;
      issuer: string;
      not_before: string;
      not_after: string;
    }>("/api/v1/setup/certificate/inspect", { method: "POST" }),
  trustCertificate: (fingerprint: string) =>
    request<{ fingerprint: string }>("/api/v1/setup/certificate/trust", {
      method: "POST",
      body: JSON.stringify({ fingerprint }),
    }),
  saveCredential: (credential: string) =>
    request<{ stored: boolean }>("/api/v1/setup/credential", {
      method: "POST",
      body: JSON.stringify({ credential }),
    }),
  saveAutomaticCredential: () =>
    request<{
      stored: boolean;
      automatic: boolean;
      manual_required: boolean;
      message: string;
    }>("/api/v1/setup/credential/automatic", {
      method: "POST",
    }),
  setMode: (mode: "fixture" | "live") =>
    request<{ mode: string }>("/api/v1/setup/mode", {
      method: "POST",
      body: JSON.stringify({ mode }),
    }),
};
