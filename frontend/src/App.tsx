import { useEffect, useMemo, useState } from "react";
import { chartControls } from "./chartControls";
import { energy, gridReading, isCurrent, power } from "./readings";
import packageInfo from "../package.json";
import { api } from "./api";
import { useHouseholdConnection, type ConnectionFailure } from "./useHouseholdConnection";
import "./components/reconnect.css";
import { ViewerUpdates, UpdateNotice } from "./components/ViewerUpdates";
import { openMailDraft, type EmailDraft } from "./emailDraft";
import { isInstalledApp } from "./viewerUpdates";
import { prepareBackdrop, prepareScene } from "./startup";
import { useReadings } from "./useReadings";
import { GridIcon, HomeIcon, HistoryIcon, HouseholdIcon, InstallIcon, OverviewIcon, PanelsIcon, SunIcon, SystemIcon } from "./components/Icons";
import { HistoryChart } from "./components/HistoryChart";
import { GridScene } from "./components/GridScene";
import { FleetHealthDashboard } from "./components/FleetHealthDashboard";
import { MiniChart } from "./components/MiniChart";
import { PowerFlow } from "./components/PowerFlow";
import { SetupDialog } from "./components/SetupDialog";
import { WeatherCard } from "./components/WeatherCard";
import { MotionPaused } from "./components/sceneMotion";
import type { Device, HistoryCollectionSummary, HistoryLedger, HistoryPeriod, HistoryRange, HistorySample, HistorySeries, HouseholdAccess, NodeStatus, PanelHistory, RemoteSession, Snapshot, TariffSettings, WeatherResponse } from "./types";

type Page = "overview" | "history" | "grid" | "panels" | "household" | "system";

type BeforeInstallPromptEvent = Event & {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed"; platform: string }>;
};

const navigation: { page: Page; label: string; icon: typeof OverviewIcon }[] = [
  { page: "overview", label: "Overview", icon: OverviewIcon },
  { page: "history", label: "History", icon: HistoryIcon },
  { page: "grid", label: "Grid exchange", icon: GridIcon },
  { page: "panels", label: "Panels", icon: PanelsIcon },
  { page: "household", label: "Household access", icon: HouseholdIcon },
  { page: "system", label: "System", icon: SystemIcon },
];

function isIOSDevice(): boolean {
  return /iPhone|iPad|iPod/i.test(navigator.userAgent)
    || (/Macintosh/i.test(navigator.userAgent) && navigator.maxTouchPoints > 1);
}


function collectionDuration(minutes: number): string {
  if (minutes < 60) return `${minutes} ${minutes === 1 ? "minute" : "minutes"}`;
  const days = Math.floor(minutes / 1440);
  const hours = Math.floor((minutes % 1440) / 60);
  const remainingMinutes = minutes % 60;
  if (days > 0) return `${days}d ${hours}h ${remainingMinutes}m`;
  return `${hours}h ${remainingMinutes}m`;
}

type EnergyBreakdownValues = {
  solarDirectKwh: number | null;
  gridImportKwh: number | null;
  gridExportKwh: number | null;
  homeKwh: number | null;
  solarKwh: number | null;
  productionBalanceKwh: number | null;
};

function energyBreakdown(
  solarKwh: number | null,
  homeKwh: number | null,
  gridImportKwh: number | null,
  gridExportKwh: number | null,
): EnergyBreakdownValues {
  const solarDirectKwh = homeKwh != null && gridImportKwh != null
    ? Math.max(0, homeKwh - gridImportKwh)
    : solarKwh != null && gridExportKwh != null
      ? Math.max(0, solarKwh - gridExportKwh)
      : null;
  const productionBalanceKwh = solarKwh != null && solarDirectKwh != null && gridExportKwh != null
    ? solarKwh - solarDirectKwh - gridExportKwh
    : null;
  return { solarDirectKwh, gridImportKwh, gridExportKwh, homeKwh, solarKwh, productionBalanceKwh };
}

function energyShare(value: number | null, total: number | null): number {
  if (value == null || total == null || total <= 0) return 0;
  return Math.max(0, Math.min(100, (value / total) * 100));
}

function timeAgo(value: string | null): string {
  if (!value) return "Never";
  const seconds = Math.max(0, Math.round((Date.now() - new Date(value).getTime()) / 1000));
  if (seconds < 5) return "just now";
  if (seconds < 60) return `${seconds}s ago`;
  return `${Math.round(seconds / 60)}m ago`;
}

function LaunchScreen({ status }: { status: string }) {
  return (
    <main className="launch-screen">
      <div className="launch-sun" aria-hidden="true" />
      <strong>HelioSlate</strong>
      <span role="status">{status}</span>
      <div className="launch-track" aria-hidden="true" />
    </main>
  );
}

const loadDay = (signal: AbortSignal) => api.historySeries("day", signal);
const loadWeek = (signal: AbortSignal) => api.historySeries("week", signal);
const loadMonth = (signal: AbortSignal) => api.historySeries("month", signal);
const loadYear = (signal: AbortSignal) => api.historySeries("year", signal);

export default function App() {
  const { session, initialSnapshot, failure, checking, paused, reconnect, retrying, reading } = useHouseholdConnection();
  const [installHelpOpen, setInstallHelpOpen] = useState(() =>
    /^\/install(?:\/|$)/.test(window.location.pathname) && !isInstalledApp());
  useEffect(() => { void prepareBackdrop(); }, []);
  const [installPrompt, setInstallPrompt] = useState<BeforeInstallPromptEvent | null>(null);
  const [appInstalled, setAppInstalled] = useState(isInstalledApp);

  useEffect(() => {
    const capturePrompt = (event: Event) => {
      event.preventDefault();
      setInstallPrompt(event as BeforeInstallPromptEvent);
    };
    const markInstalled = () => {
      setAppInstalled(true);
      setInstallPrompt(null);
      setInstallHelpOpen(false);
    };
    window.addEventListener("beforeinstallprompt", capturePrompt);
    window.addEventListener("appinstalled", markInstalled);
    return () => {
      window.removeEventListener("beforeinstallprompt", capturePrompt);
      window.removeEventListener("appinstalled", markInstalled);
    };
  }, []);

  const promptInstall = async () => {
    if (!installPrompt) return;
    try {
      await installPrompt.prompt();
      const choice = await installPrompt.userChoice;
      if (choice.outcome === "accepted") setAppInstalled(true);
    } finally {
      setInstallPrompt(null);
      setInstallHelpOpen(false);
    }
  };

  if (failure) {
    return <PrivateNetworkRecovery failure={failure} checking={checking} paused={paused} reconnect={reconnect} />;
  }
  if (session && session.status !== "approved") {
    return <RemoteAccessGate session={session} checking={checking} reconnect={reconnect} />;
  }
  if (!session || !initialSnapshot) {
    return <LaunchScreen status={reading ? "Loading live readings…" : "Checking private access…"} />;
  }

  // A new account starts with new data, including all per-page state.
  return <Dashboard key={JSON.stringify([session.remote, session.login])} remoteSession={session}
    firstSnapshot={initialSnapshot} retrying={!!retrying} appInstalled={appInstalled} startInstall={() => setInstallHelpOpen(true)}
    installDialog={installHelpOpen && <InstallHelpDialog onClose={() => setInstallHelpOpen(false)}
      promptInstall={installPrompt ? promptInstall : null} />} />;
}

function Dashboard({ remoteSession, firstSnapshot, retrying, appInstalled, startInstall, installDialog }: {
  remoteSession: RemoteSession;
  retrying: boolean;
  firstSnapshot: Snapshot;
  appInstalled: boolean;
  startInstall: () => void;
  installDialog: React.ReactNode;
}) {
  const [snapshot, setSnapshot] = useState(firstSnapshot);
  const [page, setPage] = useState<Page>("overview");
  const [ready, setReady] = useState(false);
  const [modelsReady, setModelsReady] = useState(false);
  const daily = useReadings(api.dayLedger, page === "overview");
  const forecast = useReadings(api.weather, true, 15 * 60_000);
  const { data: weather, error: weatherError } = forecast;
  const recent = useReadings(api.history, page === "overview");
  const { data: historySummary } = useReadings(api.historySummary, page === "history");
  const { data: ledger } = useReadings(api.ledger, page === "grid");
  const { data: panelHistory } = useReadings(api.panelHistory, page === "panels");
  const { data: householdAccess, replace: setHouseholdAccess } = useReadings(
    api.householdAccess, !remoteSession.remote, page === "household" ? 5_000 : 20_000,
  );
  const daySeries = useReadings(loadDay, page === "history" || (page === "overview" && ready && !!recent.data), 60_000);
  const [tariff, setTariff] = useState<TariffSettings>({
    export_credit_per_kwh: null,
    import_cost_per_kwh: null,
  });
  const [nodeStatus, setNodeStatus] = useState<NodeStatus | null>(null);

  const [motionPaused, setMotionPaused] = useState(false);
  const motionLabel = motionPaused ? "Resume animations" : "Pause animations";
  const [setupOpen, setSetupOpen] = useState(false);

  useEffect(() => {
    setSnapshot(firstSnapshot);
  }, [firstSnapshot]);

  useEffect(() => {
    const maximum = window.setTimeout(() => setReady(true), 1500);
    return () => window.clearTimeout(maximum);
  }, []);
  useEffect(() => {
    if (!weather && !weatherError) return;
    let current = true;
    void prepareScene(weather).then(() => { if (current) setModelsReady(true); });
    return () => { current = false; };
  }, [weather, weatherError]);
  useEffect(() => {
    if (modelsReady && daily.data) setReady(true);
  }, [modelsReady, daily.data]);

  useEffect(() => {
    api.tariff().then(setTariff).catch(() => undefined);
    api.nodeStatus().then(setNodeStatus).catch(() => undefined);
    if (window.location.hash === "#settings") setSetupOpen(true);
    const events = new EventSource("/api/v1/events");
    events.onmessage = (event) => setSnapshot(JSON.parse(event.data) as Snapshot);
    return () => events.close();
  }, []);

  useEffect(() => {
    window.scrollTo(0, 0);
  }, [page]);

  const updated = useMemo(() => timeAgo(snapshot.generated_at), [snapshot]);

  const isRemote = remoteSession.remote;
  const visibleNavigation = isRemote
    ? navigation.map((item) => item.page === "household" ? { ...item, label: "Access" } : item)
    : navigation;
  const nodeRole = isRemote
    ? "Remote viewer"
    : nodeStatus?.mode === "client" ? "Paired dashboard" : "Host server";
  const nodeRoleDetail = isRemote
    ? `Signed in as ${remoteSession.login}`
    : nodeStatus?.mode === "client"
    ? nodeStatus.server_name || "Connected to household host"
    : "Collecting for this household";

  if (!ready) return <LaunchScreen status={daily.data ? "Preparing energy flow…" : "Loading the past 24 hours…"} />;
  const household = householdAccess?.household_name || nodeStatus?.server_name || "HelioSlate";
  return (
    <div className={`app-shell${motionPaused ? " motion-paused" : ""}`}>
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark"><SunIcon /></span>
          <span>HelioSlate<small>Local solar <b className="brand-version">v{packageInfo.version}</b></small></span>
        </div>
        <div className="site-name"><HomeIcon /><span>{household}</span></div>
        <nav aria-label="Primary">
          {visibleNavigation.map(({ page: target, label, icon: Icon }) => (
            <button key={target} aria-current={page === target ? "page" : undefined} aria-label={label} title={label} className={page === target ? "active" : ""} onClick={() => setPage(target)}>
              <Icon /><span>{label}</span>
              {target === "household" && (householdAccess?.requests.length ?? 0) > 0 && (
                <b className="nav-count">{householdAccess?.requests.length}</b>
              )}
            </button>
          ))}
          {!appInstalled && (
            <button className="install-nav-button" aria-label="Install app" title="Install app" onClick={startInstall}>
              <InstallIcon /><span>Install app</span>
            </button>
          )}
        </nav>
        <div className="sidebar-foot">
          <div className="gateway-chip">
            <span className={`status-dot ${snapshot.connection.state}`} />
            <span>{snapshot.gateway.model}<small>{snapshot.gateway.address}</small></span>
          </div>
          {!isRemote && snapshot.connection.needs_setup && <button className="text-button" onClick={() => setSetupOpen(true)}>Finish setup</button>}
        </div>
      </aside>

      <main className="content">
        <header className="topbar">
          <div>
            <p className="eyebrow">{new Date(snapshot.generated_at).toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" })}</p>
            <h1 key={page}>{visibleNavigation.find((item) => item.page === page)?.label}</h1>
            <span className="page-household-name">{household}</span>
          </div>
          <div className="topbar-actions">
            <button className="icon-button motion-toggle" title={motionLabel} aria-label={motionLabel} onClick={() => setMotionPaused(paused => !paused)}>
              <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="currentColor">
                <path d={motionPaused ? "M6 4v16l14-8Z" : "M6 5h4v14H6Zm8 0h4v14h-4Z"} />
              </svg>
            </button>
            {!appInstalled && <button className="mobile-install icon-button" aria-label="Install app" onClick={startInstall}><InstallIcon /></button>}
            {(householdAccess?.requests.length ?? 0) > 0 && (
              <button className="approval-alert" onClick={() => setPage("household")}>
                {householdAccess?.requests.length} approval {householdAccess?.requests.length === 1 ? "request" : "requests"}
              </button>
            )}
            {nodeStatus && (
              <button className={`node-role-pill ${nodeStatus.mode}`} onClick={() => setPage("system")} title={nodeRoleDetail} aria-label={nodeRole}>
                <span className="status-dot live" />
                <span>{nodeRole}</span>
              </button>
            )}
            <div className="updated">Updated <strong>{updated}</strong><span className={`status-dot ${snapshot.connection.state}`} /></div>
            {!isRemote && snapshot.connection.needs_setup && <button className="icon-button" onClick={() => setSetupOpen(true)} aria-label="Open setup"><SystemIcon /></button>}
          </div>
        </header>

        {retrying && <p className="readings-notice" role="status">Reconnecting… Showing the last readings.</p>}
        {snapshot.connection.needs_setup && (
          <button className="setup-banner" onClick={() => setSetupOpen(true)}>
            <span><strong>Preview mode</strong> Connect your PVS6 to replace sample readings with live data.</span>
            <b>Finish setup <span>→</span></b>
          </button>
        )}
        {isRemote && (
          <section className="remote-context-banner">
            <span className="status-dot live" />
            <span><strong>Remote read-only view</strong> {nodeStatus?.server_name || "Household solar"} · {remoteSession.login}</span>
            <b className="remote-version">HelioSlate v{packageInfo.version}</b>
          </section>
        )}

        {isRemote && <UpdateNotice installed={appInstalled} startInstall={startInstall}
          current={!remoteSession.app_version || remoteSession.app_version === packageInfo.version} />}

        <div hidden={page !== "overview"}>
          <MotionPaused.Provider value={motionPaused || page !== "overview"}>
            <Overview
              snapshot={snapshot}
              history={recent.data}
              historyError={!!recent.error}
              today={daily.data?.periods.day}
              dayError={!!daily.error}
              reloadDay={daily.refresh}
              householdAccess={householdAccess}
              weather={weather}
              weatherError={weatherError}
              weatherReadOnly={isRemote || nodeStatus?.mode === "client"}
              onSaveWeather={async (latitude, longitude, label) => {
                const nextWeather = await api.saveWeatherLocation(latitude, longitude, label);
                forecast.replace(nextWeather);
              }}
            />
          </MotionPaused.Provider>
        </div>
        {page === "history" && <History collection={historySummary} day={daySeries} />}
        {page === "grid" && (
          <MotionPaused.Provider value={motionPaused}>
            <GridExchange
              snapshot={snapshot}
              weather={weatherError ? null : weather}
              ledger={ledger}
              tariff={tariff}
              readOnly={isRemote}
              onSaveTariff={async (exportRate, importRate) => setTariff(await api.saveTariff(exportRate, importRate))}
            />
          </MotionPaused.Provider>
        )}
        {page === "panels" && <Panels snapshot={snapshot} history={panelHistory} />}
        {page === "household" && isRemote && (
          <RemoteHousehold session={remoteSession} householdName={nodeStatus?.server_name || "HelioSlate household"} />
        )}
        {page === "household" && !isRemote && (
          <Household
            access={householdAccess}
            onRefresh={() => api.householdAccess().then(setHouseholdAccess)}
          />
        )}
        {page === "system" && <System snapshot={snapshot} nodeStatus={nodeStatus} remote={isRemote} />}
      </main>

      <nav className="mobile-nav" aria-label="Mobile navigation">
        {visibleNavigation.map(({ page: target, label, icon: Icon }) => (
          <button key={target} aria-current={page === target ? "page" : undefined} aria-label={label} title={label} className={page === target ? "active" : ""} onClick={() => setPage(target)}><Icon /><span>{target === "household" ? "Access" : target === "overview" ? "Home" : label.split(" ")[0]}</span></button>
        ))}
      </nav>

      {installDialog}

      {!isRemote && <SetupDialog
        open={setupOpen}
        onClose={() => setSetupOpen(false)}
        onConnected={() => {
          api.snapshot().then(setSnapshot);
          api.nodeStatus().then(setNodeStatus);
        }}
      />}
    </div>
  );
}

function InstallHelpDialog({ onClose, promptInstall }: {
  onClose: () => void;
  promptInstall: (() => Promise<void>) | null;
}) {
  const [check, setCheck] = useState<"checking" | "failed" | "ready" | "outdated">("checking");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const timeout = window.setTimeout(() => { controller.abort(); setCheck("failed"); }, 10000);
    setCheck("checking");
    void api.remoteSession(controller.signal).then(session => {
      if (controller.signal.aborted) return;
      if (!session.app_version || session.status !== "approved") setCheck("failed");
      else if (session.app_version === packageInfo.version) setCheck("ready");
      else {
        const prefix = "/install/" + encodeURIComponent(session.app_version) + "/";
        if (window.location.pathname.startsWith(prefix)) setCheck("outdated");
        else window.location.replace(prefix + Date.now());
      }
    }).catch(() => {
      if (!controller.signal.aborted) setCheck("failed");
    }).finally(() => window.clearTimeout(timeout));
    return () => { window.clearTimeout(timeout); controller.abort(); };
  }, [attempt]);
  const ios = isIOSDevice();
  const android = /Android/i.test(navigator.userAgent);

  useEffect(() => {
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [onClose]);

  return (
    <div className="install-dialog-backdrop" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <section className="install-dialog" role="dialog" aria-modal="true" aria-labelledby="install-title">
        <button className="install-dialog-close" onClick={onClose} aria-label="Close install instructions">×</button>
        <span className="brand-mark"><SunIcon /></span>
        <p className="eyebrow">Home Screen app</p>
        <h2 id="install-title">Install HelioSlate</h2>
        {check === "checking" ? <p role="status">Checking the latest version on your household PC…</p>
          : check === "failed" ? <>
            <p role="alert">Couldn’t verify the latest version. Check the private connection and try again.</p>
            <button className="primary-button install-dialog-done" onClick={() => setAttempt(a => a + 1)}>Try again</button>
          </> : check === "outdated" ? <>
            <p>The household PC has a different version. Open the current dashboard before installing.</p>
            <button className="primary-button install-dialog-done" onClick={() => window.location.replace("/install?check=" + Date.now())}>Load latest version</button>
          </> : <>
        <p className="install-confirmed">Version {packageInfo.version} · Verified with your PC</p>
        {promptInstall ? (
          <p>Launch HelioSlate from your Home Screen in its own window. It checks for updates each time you connect.</p>
        ) : ios ? (
          <>
            <p>Use Safari to add HelioSlate in its own window, without browser controls.</p>
            <ol className="install-steps">
              <li><b>1</b><span>In Safari, tap <strong>Share</strong> (the square with an arrow).</span></li>
              <li><b>2</b><span>Scroll down and tap <strong>Add to Home Screen</strong>.</span></li>
              <li><b>3</b><span>Keep <strong>Open as Web App</strong> on if shown, then tap <strong>Add</strong>.</span></li>
            </ol>
          </>
        ) : (
          <>
            <p>Use the installation option to open HelioSlate in its own window. If it’s already installed, reopen the existing app while connected.</p>
            <ol className="install-steps">
              <li><b>1</b><span>Open the browser menu {android ? <strong>⋮</strong> : <strong>…</strong>}.</span></li>
              <li><b>2</b><span>Choose <strong>{android ? "Install app" : "Install HelioSlate"}</strong> or <strong>Add to Home screen</strong>.</span></li>
              <li><b>3</b><span>Choose <strong>Install</strong> if offered. A simple shortcut can open a browser tab.</span></li>
            </ol>
          </>
        )}
        <aside className="install-private-note">
          <strong>{ios ? "Replacing an old icon?" : "Private connection"}</strong>
          <span>{ios ? "Name this one HelioSlate Live. Test it with Tailscale connected before removing the old icon."
            : "Keep Tailscale connected to load the latest household dashboard."}</span>
        </aside>
        <button className="primary-button install-dialog-done" onClick={promptInstall || onClose}>
          {promptInstall ? "Install HelioSlate" : "Got it"}
        </button>
        </>}
      </section>
    </div>
  );
}

type RetryProps = { checking: boolean; reconnect: () => void };

function ReconnectButton({ checking, reconnect }: RetryProps) {
  return (
    <button className="primary-button reconnect-button" type="button" onClick={reconnect}
      disabled={checking} aria-busy={checking}>
      {checking ? "Checking connection…" : "Reconnect"}
    </button>
  );
}

function PrivateNetworkRecovery({ failure, checking, paused, reconnect }: RetryProps & {
  failure: ConnectionFailure;
  paused: boolean;
}) {
  const ios = isIOSDevice();
  const android = /Android/i.test(navigator.userAgent);
  const privateHost = window.location.hostname.endsWith(".ts.net");
  const installUrl = ios ? "https://tailscale.com/download/ios"
    : android ? "https://tailscale.com/download/android" : "https://tailscale.com/download";
  const titles: Record<ConnectionFailure, string> = {
    unreachable: "Connection interrupted",
    identity: "Check your sign-in",
    busy: "Give it a moment",
    readings: "Waiting for readings",
    server: "Couldn’t check access",
  };

  return (
    <main className="loading-screen private-network-screen">
      <section className="private-network-card" aria-labelledby="connection-title">
        <span className="brand-mark"><SunIcon /></span>
        <p className="eyebrow">HelioSlate · Private connection</p>
        <h1 id="connection-title">{titles[failure]}</h1>
        <p className="private-network-lead">
          {failure === "unreachable" && "HelioSlate couldn’t reach the household computer."}
          {failure === "identity" && "The household computer couldn’t verify your access."}
          {failure === "busy" && "The household computer received too many requests. Wait a minute before reconnecting."}
          {failure === "readings" && "Access was verified, but the household computer couldn’t return the latest readings."}
          {failure === "server" && "The household computer couldn’t complete the access check."}
          {(privateHost || ios || android) && (failure === "unreachable" || failure === "identity") && (
            <> Open Tailscale from its own icon. Check that your invited account says <strong>Connected</strong>, then come back here.</>
          )}
        </p>
        <div className="private-network-actions">
          <ReconnectButton checking={checking} reconnect={reconnect} />
        </div>
        <p className="private-network-auto" role="status">
          {checking ? "Checking private access…" : paused ? "Automatic retries paused. Tap Reconnect to try again."
            : "HelioSlate will check again automatically."}
        </p>
        <p className="private-network-help">
          {ios && privateHost
            ? "If Tailscale can ping the household computer but Safari cannot open the private address, check for an iCloud Private Relay or DNS conflict before reinstalling."
            : "Make sure the household computer is awake and HelioSlate is running."}
          {privateHost && (failure === "unreachable" || failure === "identity") && (
            <> <a href={installUrl} target="_blank" rel="noreferrer">Download Tailscale</a></>
          )}
        </p>
      </section>
    </main>
  );
}

function RemoteAccessGate({ session, checking, reconnect }: RetryProps & { session: RemoteSession }) {
  const refused = session.status === "denied" || session.status === "revoked";
  return (
    <main className="remote-gate">
      <section className="remote-gate-card glass-card">
        <span className={`access-orb ${refused ? "viewer" : "owner"}`}><HouseholdIcon /></span>
        <p className="eyebrow">Private household access</p>
        <h1>{refused ? "Access is not active" : "Waiting for owner approval"}</h1>
        <p>
          {refused
            ? "The household owner has denied or revoked this account. No solar information is available."
            : "Your authenticated request reached the HelioSlate host. No solar information will be shown until the owner approves it on the host computer."}
        </p>
        <div className="identity-proof">
          <small>Authenticated by Tailscale</small>
          <strong>{session.display_name || session.login}</strong>
          <span>{session.login}</span>
        </div>
        {!session.email_match && session.invited_email && (
          <p className="identity-warning">The signed-in account differs from the invited email. The owner will see both before deciding.</p>
        )}
        <ReconnectButton checking={checking} reconnect={reconnect} />
        {!refused && <span className="waiting-pulse">Checking approval automatically…</span>}
      </section>
    </main>
  );
}

function Overview({
  snapshot,
  history,
  historyError,
  today,
  dayError,
  reloadDay,
  householdAccess,
  weather,
  weatherError,
  weatherReadOnly,
  onSaveWeather,
}: {
  snapshot: Snapshot;
  history: HistorySample[] | null;
  historyError: boolean;
  today?: HistoryPeriod;
  dayError: boolean;
  reloadDay: () => void;
  householdAccess: HouseholdAccess | null;
  weather: WeatherResponse | null;
  weatherError: string | null;
  weatherReadOnly: boolean;
  onSaveWeather: (latitude: number, longitude: number, label: string) => Promise<void>;
}) {

  const breakdown = energyBreakdown(
    today?.solar_kwh ?? null,
    today?.home_kwh ?? null,
    today?.grid_import_kwh ?? null,
    today?.grid_export_kwh ?? null,
  );
  const remote = householdAccess?.mode === "host" && "installed" in householdAccess.remote
    ? householdAccess.remote
    : null;
  return (
    <div className="page-grid overview-grid">
      <PowerFlow snapshot={snapshot} weather={weatherError ? null : weather} />
      <section className="today-card glass-card">
        <div className="card-heading"><div><p className="eyebrow">Energy summary</p><h2>Past 24 hours</h2></div><HistoryIcon /></div>
        {dayError ? <p className="readings-notice" role="status">
          {today ? "Showing the last 24-hour totals." : "Couldn’t load the past 24 hours."}
          <button onClick={reloadDay}>Retry</button></p>
          : !today && <p className="readings-notice" role="status">Loading recorded energy…</p>}
        <div className="today-metrics">
          <span><small>Generated</small><strong>{energy(today?.solar_kwh ?? null)}</strong><i className="solar" /></span>
          <span><small>Consumed</small><strong>{energy(today?.home_kwh ?? null)}</strong><i className="home" /></span>
          <span><small>Imported</small><strong>{energy(today?.grid_import_kwh ?? null)}</strong><i className="import" /></span>
          <span><small>Exported</small><strong>{energy(today?.grid_export_kwh ?? null)}</strong><i className="export" /></span>
        </div>
        <div className="overview-ledger-equations">
          <div>
            <small>Home powered by</small>
            <div className="energy-split-bar" aria-hidden="true">
              <i className="solar-fill" style={{width: `${energyShare(breakdown.solarDirectKwh, breakdown.homeKwh)}%`}} />
              <i className="import-fill" style={{width: `${energyShare(breakdown.gridImportKwh, breakdown.homeKwh)}%`}} />
            </div>
            <strong><span className="solar-text">{energy(breakdown.solarDirectKwh)} solar</span><b>+</b><span className="import-text">{energy(breakdown.gridImportKwh)} grid</span></strong>
          </div>
          <div>
            <small>Solar sent to</small>
            <div className="energy-split-bar" aria-hidden="true">
              <i className="home-fill" style={{width: `${energyShare(breakdown.solarDirectKwh, breakdown.solarKwh)}%`}} />
              <i className="export-fill" style={{width: `${energyShare(breakdown.gridExportKwh, breakdown.solarKwh)}%`}} />
            </div>
            <strong><span className="home-text">{energy(breakdown.solarDirectKwh)} home</span><b>+</b><span className="export-text">{energy(breakdown.gridExportKwh)} grid</span></strong>
          </div>
        </div>
      </section>
      <MiniChart history={history ?? []} status={historyError ? "Retrying recorded power…" : !history ? "Loading recorded power…" : undefined} />
      {weather || weatherError
        ? <WeatherCard weather={weather} error={weatherError} readOnly={weatherReadOnly} onSave={onSaveWeather} />
        : <section className="weather-card glass-card"><p role="status">Loading local weather…</p></section>}
      {remote?.enabled && remote.remote_url && (
        <section className="overview-share-card glass-card">
          <div className="overview-share-copy">
            <p className="eyebrow">Family shortcut</p>
            <h2>Scan to open HelioSlate</h2>
            <p>
              Scan this with a phone or tablet instead of typing the private address.
              Tailscale must be installed, connected, and approved for this household.
            </p>
          </div>
          <div className="overview-share-link">
            <img src="/api/v1/remote/qr" alt="QR code for the private HelioSlate family address" />
            <div>
              <small>Private family address</small>
              <code>{remote.remote_url}</code>
              <a className="secondary-button" href={remote.remote_url} target="_blank" rel="noreferrer">Open link</a>
              <a className="secondary-button" href={new URL("/install", remote.remote_url).href} target="_blank" rel="noreferrer">Install latest version</a>
            </div>
          </div>
        </section>
      )}
    </div>
  );
}

function MetricCard({ tone, label, value, note }: { tone: string; label: string; value: string; note: string }) {
  const Icon = tone === "solar" ? SunIcon : tone === "home" ? HomeIcon : tone === "export" ? GridIcon : HistoryIcon;
  return (
    <article className={`metric-card glass-card ${tone}`}>
      <span><Icon />{label}</span>
      <strong>{value}</strong>
      <small>{note}</small>
    </article>
  );
}

function EnergyBreakdown({ values, rangeLabel }: { values: EnergyBreakdownValues; rangeLabel: string }) {
  const homeSolarShare = energyShare(values.solarDirectKwh, values.homeKwh);
  const homeGridShare = energyShare(values.gridImportKwh, values.homeKwh);
  const solarHomeShare = energyShare(values.solarDirectKwh, values.solarKwh);
  const solarGridShare = energyShare(values.gridExportKwh, values.solarKwh);
  const hasHomeSplit = values.homeKwh != null && values.homeKwh > 0 && values.solarDirectKwh != null && values.gridImportKwh != null;
  const hasSolarSplit = values.solarKwh != null && values.solarKwh > 0 && values.solarDirectKwh != null && values.gridExportKwh != null;
  const balanceDifference = values.productionBalanceKwh;
  const showBalanceNote = balanceDifference != null && Math.abs(balanceDifference) >= 0.1;
  return (
    <section className="energy-breakdown-card glass-card">
      <div className="card-heading energy-breakdown-heading">
        <div><p className="eyebrow">Energy breakdown</p><h2>Home use and solar output</h2></div>
        <span className="subtle">Recorded · {rangeLabel}</span>
      </div>
      <div className="energy-breakdown-grid">
        <article className="energy-story home-story">
          <div className="energy-story-heading"><span>Where home energy came from</span><strong>{energy(values.homeKwh)}</strong></div>
          <div className="energy-equation">
            <span className="solar-text"><small>Used directly from solar</small><strong>{energy(values.solarDirectKwh)}</strong></span>
            <b>+</b>
            <span className="import-text"><small>Drawn from grid</small><strong>{energy(values.gridImportKwh)}</strong></span>
          </div>
          {hasHomeSplit && <>
            <div className="energy-split-bar" aria-label={`${homeSolarShare.toFixed(0)} percent solar and ${homeGridShare.toFixed(0)} percent grid`}>
              <i className="solar-fill" style={{ width: `${homeSolarShare}%` }} />
              <i className="import-fill" style={{ width: `${homeGridShare}%` }} />
            </div>
            <p><span className="solar-text">{homeSolarShare.toFixed(0)}% solar</span><span className="import-text">{homeGridShare.toFixed(0)}% grid</span></p>
          </>}
        </article>
        <article className="energy-story solar-story">
          <div className="energy-story-heading"><span>Where solar production went</span><strong>{energy(values.solarKwh)}</strong></div>
          <div className="energy-equation">
            <span className="home-text"><small>Used by home</small><strong>{energy(values.solarDirectKwh)}</strong></span>
            <b>+</b>
            <span className="export-text"><small>Sent to grid</small><strong>{energy(values.gridExportKwh)}</strong></span>
          </div>
          {hasSolarSplit && <>
            <div className="energy-split-bar" aria-label={`${solarHomeShare.toFixed(0)} percent used at home and ${solarGridShare.toFixed(0)} percent exported`}>
              <i className="home-fill" style={{ width: `${solarHomeShare}%` }} />
              <i className="export-fill" style={{ width: `${solarGridShare}%` }} />
            </div>
            <p><span className="home-text">{solarHomeShare.toFixed(0)}% used here</span><span className="export-text">{solarGridShare.toFixed(0)}% exported</span></p>
          </>}
        </article>
      </div>
      <p className="energy-breakdown-note">
        Direct solar use is estimated from recorded home and grid readings or from production minus exports.
        {showBalanceNote && ` The two meter paths differ by ${energy(Math.abs(balanceDifference))}. Gaps are excluded.`}
      </p>
    </section>
  );
}

function History({ collection, day }: {
  collection: HistoryCollectionSummary | null;
  day: ReturnType<typeof useReadings<HistorySeries>>;
}) {
  const [range, setRange] = useState<HistoryRange>("day");
  const week = useReadings(loadWeek, range === "week", 60_000);
  const month = useReadings(loadMonth, range === "month", 60_000);
  const year = useReadings(loadYear, range === "year", 60_000);
  const { data: series, error, refresh } = { day, week, month, year }[range];
  const totals = useMemo(() => {
    if (!series) return null;
    return series.points.reduce(
      (sum, point) => ({
        solar_kwh: sum.solar_kwh + (point.solar_kwh ?? 0),
        home_kwh: sum.home_kwh + (point.home_kwh ?? 0),
        grid_import_kwh: sum.grid_import_kwh + (point.grid_import_kwh ?? 0),
        grid_export_kwh: sum.grid_export_kwh + (point.grid_export_kwh ?? 0),
        coverage_seconds: sum.coverage_seconds + point.coverage_seconds,
        has_solar: sum.has_solar || point.solar_kwh != null,
        has_home: sum.has_home || point.home_kwh != null,
        has_grid_import: sum.has_grid_import || point.grid_import_kwh != null,
        has_grid_export: sum.has_grid_export || point.grid_export_kwh != null,
      }),
      {
        solar_kwh: 0,
        home_kwh: 0,
        grid_import_kwh: 0,
        grid_export_kwh: 0,
        coverage_seconds: 0,
        has_solar: false,
        has_home: false,
        has_grid_import: false,
        has_grid_export: false,
      },
    );
  }, [series]);
  const elapsedSeconds = series
    ? Math.max(0, (Date.parse(series.end) - Date.parse(series.start)) / 1000)
    : 0;
  const coverage = totals && elapsedSeconds
    ? Math.min(100, Math.round((totals.coverage_seconds / elapsedSeconds) * 100))
    : 0;
  const coverageText = !series ? "—" : totals?.coverage_seconds
    ? coverage === 0 ? "<1%" : `${coverage}%`
    : "No live data";
  const rangeText: Record<HistoryRange, string> = {
    day: "past 24 hours",
    week: "past 7 days",
    month: "past 30 days",
    year: "past 365 days",
  };
  const breakdown = energyBreakdown(
    totals?.has_solar ? totals.solar_kwh : null,
    totals?.has_home ? totals.home_kwh : null,
    totals?.has_grid_import ? totals.grid_import_kwh : null,
    totals?.has_grid_export ? totals.grid_export_kwh : null,
  );
  return (
    <div className="section-page">
      <section className="summary-strip history-summary-strip">
        <MetricCard tone="solar" label="Generated" value={energy(breakdown.solarKwh)} note={rangeText[range]} />
        <MetricCard tone="home" label="Used at home" value={energy(breakdown.homeKwh)} note={rangeText[range]} />
        <MetricCard tone="export" label="Sent to grid" value={energy(breakdown.gridExportKwh)} note={rangeText[range]} />
        <MetricCard tone="coverage" label="Coverage" value={coverageText} note={rangeText[range]} />
      </section>
      {error && <p role="status" className="readings-notice">Couldn’t refresh history.<button onClick={refresh}>Retry</button></p>}
      <HistoryChart range={range} series={series} loading={!series} onRangeChange={setRange} />
      <EnergyBreakdown values={breakdown} rangeLabel={rangeText[range]} />
      <section className="glass-card collection-summary-card">
        <span className="collection-summary-icon"><HistoryIcon /></span>
        <div className="collection-summary-copy">
          <p className="eyebrow">Observed collection · All time</p>
          <h2>{collection == null ? "—" : collection.sample_minutes ? collectionDuration(collection.sample_minutes) : "History begins with live collection"}</h2>
          <p>Includes only minutes with recorded data.</p>
        </div>
        {(collection?.sample_minutes ?? 0) > 0 && (
          <div className="collection-summary-exact">
            <small>Exact records</small>
            <strong>{collection!.sample_minutes.toLocaleString()}</strong>
            <span>minute buckets</span>
          </div>
        )}
      </section>
    </div>
  );
}

function GridExchange({
  snapshot,
  weather,
  ledger,
  tariff,
  readOnly,
  onSaveTariff,
}: {
  snapshot: Snapshot;
  weather: WeatherResponse | null;
  ledger: HistoryLedger | null;
  tariff: TariffSettings;
  readOnly: boolean;
  onSaveTariff: (exportRate: number | null, importRate: number | null) => Promise<void>;
}) {
  const [periodName, setPeriodName] = useState<"day" | "week" | "month" | "year">("day");
  const [exportRateText, setExportRateText] = useState("");
  const [importRateText, setImportRateText] = useState("");
  const [saving, setSaving] = useState(false);
  const [saveState, setSaveState] = useState<"idle" | "saved" | "error">("idle");
  const period = ledger?.periods[periodName];
  const { exporting, importing, tone: gridTone, watts, moving } = gridReading(snapshot);
  const current = moving || (watts === 0 && isCurrent(snapshot, snapshot.flow.grid_import_w)
    && isCurrent(snapshot, snapshot.flow.grid_export_w));
  const importValue = period?.grid_import_kwh ?? null;
  const exportValue = period?.grid_export_kwh ?? null;
  const periodLabels = {
    day: "Past 24 hours",
    week: "Past 7 days",
    month: "Past 30 days",
    year: "Past 365 days",
  };
  const exportRate = tariff.export_credit_per_kwh;
  const importRate = tariff.import_cost_per_kwh;
  const day = ledger?.periods.day;
  const month = ledger?.periods.month;
  const dayImportCost = importRate != null && day?.grid_import_kwh != null
    ? day.grid_import_kwh * importRate
    : null;
  const dayExportCredit = exportRate != null && day?.grid_export_kwh != null
    ? day.grid_export_kwh * exportRate
    : null;
  const lifetimeGenerationKwh = snapshot.energy.solar_kwh;
  const lifetimeExportValue = exportRate != null && lifetimeGenerationKwh != null
    ? lifetimeGenerationKwh * exportRate
    : null;
  const lifetimeRetailValue = importRate != null && lifetimeGenerationKwh != null
    ? lifetimeGenerationKwh * importRate
    : null;
  const midpointRate = exportRate != null && importRate != null
    ? (exportRate + importRate) / 2
    : null;
  const lifetimeMidpointValue = midpointRate != null && lifetimeGenerationKwh != null
    ? lifetimeGenerationKwh * midpointRate
    : null;
  const monthImportCost = importRate != null && month?.grid_import_kwh != null
    ? month.grid_import_kwh * importRate
    : null;
  const monthExportCredit = exportRate != null && month?.grid_export_kwh != null
    ? month.grid_export_kwh * exportRate
    : null;
  const monthNet = monthImportCost != null && monthExportCredit != null
    ? monthImportCost - monthExportCredit
    : null;
  const recordedDayEquivalents = (month?.coverage_seconds ?? 0) / 86_400;
  const hasDailyPace = recordedDayEquivalents >= 0.75;
  const projected30DayNet = monthNet != null && hasDailyPace
    ? (monthNet / recordedDayEquivalents) * 30
    : null;
  const projectionBasis = hasDailyPace
    ? `Based on ${recordedDayEquivalents.toLocaleString(undefined, { maximumFractionDigits: 1 })} recorded day-equivalent${recordedDayEquivalents >= 1.5 ? "s" : ""}`
    : "Needs at least 18 recorded hours";
  const currency = (value: number | null) => value == null
    ? "—"
    : value.toLocaleString(undefined, { style: "currency", currency: "USD" });
  const netCurrency = (value: number | null) => value == null
    ? "—"
    : value < 0 ? `${currency(Math.abs(value))} credit` : `${currency(value)} cost`;

  useEffect(() => {
    setExportRateText(exportRate == null ? "" : String(exportRate));
    setImportRateText(importRate == null ? "" : String(importRate));
  }, [exportRate, importRate]);

  async function saveRate() {
    const parsedExport = exportRateText.trim() === "" ? null : Number(exportRateText);
    const parsedImport = importRateText.trim() === "" ? null : Number(importRateText);
    const invalid = [parsedExport, parsedImport].some(
      (value) => value != null && (!Number.isFinite(value) || value < 0 || value > 10),
    );
    if (invalid) {
      setSaveState("error");
      return;
    }
    setSaving(true);
    setSaveState("idle");
    try {
      await onSaveTariff(parsedExport, parsedImport);
      setSaveState("saved");
    } catch {
      setSaveState("error");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="section-page">
      <section className={`ledger-hero glass-card grid-exchange-hero ${gridTone}`}>
        <div>
          <p className="eyebrow">{current ? "Power now" : "Last reading"}</p>
          <h2>{exporting ? "Sending surplus to the grid" : importing ? "Drawing power from the grid" : watts == null ? "Waiting for a grid reading" : "Grid balanced"}</h2>
          <p>Energy totals below cover recorded intervals only.</p>
        </div>
        <GridScene watts={moving ? watts : null} importing={importing} weather={weather} />
        <div className={`grid-reading ${gridTone}`}>
          <small>{exporting ? "Export" : importing ? "Import" : "Grid power"}</small>
          <strong>{power(watts)}</strong>
        </div>
      </section>
      <div className="period-tabs" role="group" aria-label="Grid history period">
        {(Object.keys(periodLabels) as Array<keyof typeof periodLabels>).map((name) => (
          <button key={name} aria-pressed={periodName === name} className={periodName === name ? "active" : ""} onClick={() => setPeriodName(name)}>
            {periodLabels[name]}
          </button>
        ))}
      </div>
      <section className="exchange-columns">
        <ExchangeCard label="From grid" value={importValue} tone="import" period={period} />
        <ExchangeCard label="To grid" value={exportValue} tone="export" period={period} />
      </section>
      <section className="glass-card tariff-card">
        <div className="tariff-copy">
          <p className="eyebrow">Utility value estimate</p>
          <h2>{exportRate == null && importRate == null ? "Add your import price and export credit" : "Energy cost and credit"}</h2>
          <p>Estimates use your saved rates. The 30-day projection scales recorded usage to 30 full days.</p>
        </div>
        <section className="lifetime-value-section" aria-label="Lifetime generation value scenarios">
          <div className="lifetime-value-heading">
            <div>
              <small>Lifetime generation value</small>
              <strong>{energy(lifetimeGenerationKwh)}</strong>
            </div>
            <p>Compare the same lifetime output at both rates and their average. Actual savings depend on how much you used at home.</p>
          </div>
          <div className="lifetime-value-grid">
            <article className="lifetime-value-scenario export-rate">
              <small>If every kWh were sold</small>
              <strong>{currency(lifetimeExportValue)}</strong>
              <span>{lifetimeGenerationKwh == null
                ? "Lifetime production has not been reported"
                : exportRate == null
                  ? "Add an export-credit rate below"
                  : `${energy(lifetimeGenerationKwh)} × ${exportRate.toLocaleString(undefined, { style: "currency", currency: "USD", minimumFractionDigits: 3, maximumFractionDigits: 3 })} per kWh`}</span>
            </article>
            <article className="lifetime-value-scenario retail-rate">
              <small>If every kWh were purchased</small>
              <strong>{currency(lifetimeRetailValue)}</strong>
              <span>{lifetimeGenerationKwh == null
                ? "Lifetime production has not been reported"
                : importRate == null
                  ? "Add an import price below"
                  : `${energy(lifetimeGenerationKwh)} × ${importRate.toLocaleString(undefined, { style: "currency", currency: "USD", minimumFractionDigits: 3, maximumFractionDigits: 3 })} per kWh`}</span>
            </article>
            <article className="lifetime-value-scenario midpoint-rate">
              <small>Simple average estimate</small>
              <strong>{currency(lifetimeMidpointValue)}</strong>
              <span>{lifetimeGenerationKwh == null
                ? "Lifetime production has not been reported"
                : midpointRate == null
                  ? "Add both rates to calculate the average"
                  : `${energy(lifetimeGenerationKwh)} × ${midpointRate.toLocaleString(undefined, { style: "currency", currency: "USD", minimumFractionDigits: 3, maximumFractionDigits: 3 })} average per kWh`}</span>
            </article>
          </div>
        </section>
        <div className="credit-estimate-grid">
          <article className="cost"><small>Past 24h · import cost</small><strong>{currency(dayImportCost)}</strong><span>{energy(day?.grid_import_kwh ?? null)} imported</span></article>
          <article><small>Past 24h · export credit</small><strong>{currency(dayExportCredit)}</strong><span>{energy(day?.grid_export_kwh ?? null)} exported</span></article>
          <article className="net"><small>Past 30d · recorded net</small><strong>{netCurrency(monthNet)}</strong><span>Import cost minus export credit</span></article>
          <article className="projection"><small>30-day pace · estimate</small><strong>{netCurrency(projected30DayNet)}</strong><span>{projectionBasis}</span></article>
        </div>
        <div className="tariff-settings-row">
          <label>
            Credit per exported kWh
            <span><b>$</b><input type="number" min="0" max="10" step="0.001" value={exportRateText} placeholder="0.300" disabled={readOnly} onChange={(event) => { setExportRateText(event.target.value); setSaveState("idle"); }} /></span>
          </label>
          <label>
            Cost per imported kWh
            <span><b>$</b><input type="number" min="0" max="10" step="0.001" value={importRateText} placeholder="0.250" disabled={readOnly} onChange={(event) => { setImportRateText(event.target.value); setSaveState("idle"); }} /></span>
          </label>
          {!readOnly && <button className={`save-action-button ${saveState === "saved" ? "saved" : ""}`} disabled={saving} onClick={saveRate}>{saving ? "Saving…" : saveState === "saved" ? "Rates saved ✓" : "Save rates"}</button>}
          {readOnly && <span className="read-only-rate">Rate changes are available on the host computer; estimates are visible here.</span>}
          <span className={`save-feedback ${saveState}`} role="status" aria-live="polite">
            {saveState === "saved" ? "Utility rates saved." : saveState === "error" ? "Enter rates from $0 to $10 per kWh." : ""}
          </span>
        </div>
      </section>
      <section className="glass-card truth-card"><span>i</span><div><strong>Estimate, not a utility bill</strong><p>Flat-rate credit estimates do not model time-of-use prices, netting rules, fixed charges, bonus adders, or annual true-up adjustments.</p></div></section>
    </div>
  );
}

function ExchangeCard({ label, value, tone, period }: { label: string; value: number | null; tone: "import" | "export"; period: HistoryPeriod | undefined }) {
  const maximum = Math.max(period?.grid_import_kwh ?? 0, period?.grid_export_kwh ?? 0);
  const width = value != null && maximum > 0 ? `${(value / maximum) * 100}%` : "0%";
  return (
    <article className={`glass-card ${tone}`}>
      <p className="eyebrow">{label}</p>
      <h3>{energy(value)}</h3>
      <div className="exchange-track"><div className={`exchange-bar ${tone}`} style={{ width }} /></div>
      <small>{period?.sample_minutes ? `${collectionDuration(period.sample_minutes)} recorded` : "No recorded intervals in this period."}</small>
    </article>
  );
}

function Panels({ snapshot, history }: { snapshot: Snapshot; history: PanelHistory | null }) {
  const devices = snapshot.inverters;
  const reporting = devices.filter((device) => device.power_w != null);
  const median = reporting.length ? [...reporting].map((device) => device.power_w as number).sort((a, b) => a - b)[Math.floor(reporting.length / 2)] : null;
  const series = new Map(history?.devices.map((device) => [device.id, device]) ?? []);
  return (
    <div className="section-page">
      <SystemVitals snapshot={snapshot} />
      <section className="panel-summary glass-card">
        <div>
          <p className="eyebrow">Panels & microinverters</p>
          <h2>{devices.length} channels</h2>
          <p>Each reading combines a panel and its microinverter. Low output can have several causes, including shade.</p>
        </div>
        <div><small>Reporting now</small><strong>{reporting.length} / {devices.length}</strong><small>Median {power(median)}</small></div>
      </section>
      <div className="panel-grid">
        {devices.map((device, index) => {
          const panelSeries = series.get(device.id);
          return (
            <article className="panel-card glass-card" key={device.id}>
              <div className="panel-card-top">
                <div className="panel-identity">
                  <span className="panel-miniature" aria-hidden="true"><i /><i /><i /><i /></span>
                  <div className="panel-card-head"><span>Panel {String(index + 1).padStart(2, "0")}</span><small>{device.serial_masked}</small></div>
                </div>
                <div className="panel-live-reading">
                  <span><i className={device.state === "healthy" ? "healthy" : "watch"} />{device.power_w == null ? "Silent now" : "Live"}</span>
                  <strong>{power(device.power_w)}</strong>
                </div>
              </div>
              <PanelSparkline points={panelSeries?.points ?? []} start={history?.start ?? null} end={history?.end ?? null} />
              <PanelYieldMeter
                relativeYield={panelSeries?.relative_yield ?? null}
                comparisonMinutes={panelSeries?.comparison_minutes ?? 0}
                observedWh={panelSeries?.observed_wh ?? 0}
                medianWh={panelSeries?.median_wh ?? 0}
              />
              <div className="panel-device-facts">
                <span><small>Lifetime energy</small><strong>{device.energy_kwh == null ? "Not reported" : energy(device.energy_kwh)}</strong></span>
                <span><small>Microinverter heat-sink</small><strong>{device.temperature_c == null ? "Not reported" : `${device.temperature_c.toFixed(0)}°C`}</strong></span>
              </div>
              <div className="panel-meta"><span>Device-reported telemetry</span><span>{device.model || "Microinverter"}</span></div>
            </article>
          );
        })}
      </div>
      <FleetHealthDashboard
        showDevices
      />
      {!devices.length && <section className="glass-card empty-state"><PanelsIcon /><h2>No inverter data yet</h2><p>Panel cards will appear after authenticated discovery finds inverter objects.</p></section>}
    </div>
  );
}

function SystemVitals({ snapshot }: { snapshot: Snapshot }) {
  const [lifetimeUnit, setLifetimeUnit] = useState<"kWh" | "MWh">("kWh");
  const thermalChannels = snapshot.inverters.filter((device) => device.temperature_c != null);
  const temperatures = thermalChannels.map((device) => device.temperature_c as number).sort((left, right) => left - right);
  const maximumTemperature = temperatures.length ? temperatures[temperatures.length - 1] : null;
  const medianTemperature = temperatures.length
    ? temperatures.length % 2
      ? temperatures[Math.floor(temperatures.length / 2)]
      : (temperatures[temperatures.length / 2 - 1] + temperatures[temperatures.length / 2]) / 2
    : null;
  const storage = snapshot.storage;
  const lifetimeValue = snapshot.energy.solar_kwh == null
    ? "—"
    : lifetimeUnit === "kWh"
      ? energy(snapshot.energy.solar_kwh)
      : `${(snapshot.energy.solar_kwh / 1000).toFixed(snapshot.energy.solar_kwh >= 10_000 ? 2 : 3)} MWh`;
  return (
    <section className={`system-vitals glass-card ${storage.detected ? "has-storage" : "no-storage"}`}>
      <div className="system-vitals-heading">
        <div><p className="eyebrow">System vitals</p><h2>Production, temperature & storage</h2></div>
        <span className="subtle">Device reported · read only</span>
      </div>
      {storage.detected && (
        <div className="system-vitals-art" aria-hidden="true">
          <img src="/assets/system-vitals-cutaway.png" alt="" />
        </div>
      )}
      <div className="system-vitals-grid">
        <article className="vital-card lifetime-vital">
          <span>System lifetime production</span>
          <div className="lifetime-value-row">
            <strong>{lifetimeValue}</strong>
            {snapshot.energy.solar_kwh != null && (
              <button
                className="energy-unit-toggle"
                type="button"
                onClick={() => setLifetimeUnit((unit) => unit === "kWh" ? "MWh" : "kWh")}
                aria-label={`Show lifetime energy in ${lifetimeUnit === "kWh" ? "megawatt-hours" : "kilowatt-hours"}`}
                title={`Show in ${lifetimeUnit === "kWh" ? "MWh" : "kWh"}`}
              >
                {lifetimeUnit === "kWh" ? "MWh" : "kWh"}
              </button>
            )}
          </div>
          <p>{snapshot.energy.solar_kwh == null ? "The gateway did not report a system lifetime counter." : "Total solar energy reported by the gateway."}</p>
        </article>
        <article className="vital-card thermal-vital">
          <span>Microinverter heat-sinks</span>
          <strong>{maximumTemperature == null ? "Not reported" : `${maximumTemperature.toFixed(0)}°C max`}</strong>
          <p>{medianTemperature == null ? "No temperature readings yet." : `${medianTemperature.toFixed(0)}°C median across reporting channels.`}</p>
          <small>{thermalChannels.length} of {snapshot.inverters.length} reporting</small>
        </article>
        <article className={`vital-card storage-vital ${storage.detected ? "" : "empty-storage"}`}>
          <span>Battery storage</span>
          <strong>{storage.detected ? (storage.state_of_charge_percent == null ? "Detected" : `${storage.state_of_charge_percent.toFixed(0)}% charged`) : "No battery reported"}</strong>
          {storage.detected && <>
            <p>{storage.state || "Operating state unavailable"}</p>
            {storage.state_of_charge_percent != null && <div className="charge-track" aria-hidden="true">
              <i style={{ width: `${Math.min(100, Math.max(0, storage.state_of_charge_percent))}%` }} />
            </div>}
          </>}
          {storage.detected && (
            <small>{[
                storage.power_w == null ? null : `${storage.power_w < 0 ? "−" : ""}${power(Math.abs(storage.power_w))} power`,
                storage.energy_kwh == null ? null : `${energy(storage.energy_kwh)} stored`,
                storage.backup_minutes == null ? null : `${Math.round(storage.backup_minutes)} min backup`,
              ].filter(Boolean).join(" · ") || "Additional battery values were not reported."}</small>
          )}
          {!storage.detected && <img className="storage-empty-art" src="/assets/system-vitals-no-battery.png" alt="" aria-hidden="true" />}
        </article>
      </div>
    </section>
  );
}

function PanelSparkline({
  points,
  start,
  end,
}: {
  points: PanelHistory["devices"][number]["points"];
  start: string | null;
  end: string | null;
}) {
  const [activePointIndex, setActivePointIndex] = useState<number | null>(null);
  if (!points.length || !start || !end) {
    return <div className="panel-sparkline empty"><span>No individual samples yet</span></div>;
  }
  const orderedPoints = [...points].sort(
    (left, right) => new Date(left.timestamp).getTime() - new Date(right.timestamp).getTime(),
  );
  const startMs = new Date(start).getTime();
  const endMs = new Date(end).getTime();
  const maximum = Math.max(1, ...orderedPoints.flatMap((point) => [point.power_w, point.median_w ?? 0]));
  const pointPosition = (point: (typeof orderedPoints)[number]) => {
    const timestamp = new Date(point.timestamp).getTime();
    return {
      x: Math.max(0, Math.min(100, ((timestamp - startMs) / Math.max(1, endMs - startMs)) * 100)),
      y: 42 - (Math.max(0, point.power_w) / maximum) * 36,
    };
  };
  const selectNearestPoint = (clientX: number, element: HTMLElement) => {
    const bounds = element.getBoundingClientRect();
    const ratio = Math.max(0, Math.min(1, (clientX - bounds.left) / Math.max(1, bounds.width)));
    const targetTimestamp = startMs + ratio * Math.max(1, endMs - startMs);
    let nearestIndex = 0;
    let nearestDistance = Number.POSITIVE_INFINITY;
    orderedPoints.forEach((point, index) => {
      const distance = Math.abs(new Date(point.timestamp).getTime() - targetTimestamp);
      if (distance < nearestDistance) {
        nearestDistance = distance;
        nearestIndex = index;
      }
    });
    setActivePointIndex(nearestIndex);
  };
  const paths = (field: "power_w" | "median_w") => {
    const segments: string[] = [];
    let path = "";
    let previous = 0;
    for (const point of orderedPoints) {
      const value = point[field];
      if (value == null) continue;
      const timestamp = new Date(point.timestamp).getTime();
      const x = Math.max(0, Math.min(100, ((timestamp - startMs) / Math.max(1, endMs - startMs)) * 100));
      const y = 42 - (Math.max(0, value) / maximum) * 36;
      if (!path || timestamp - previous > 150_000) {
        if (path) segments.push(path);
        path = `M ${x.toFixed(2)} ${y.toFixed(2)}`;
      } else {
        path += ` L ${x.toFixed(2)} ${y.toFixed(2)}`;
      }
      previous = timestamp;
    }
    if (path) segments.push(path);
    return segments;
  };
  const activePoint = activePointIndex == null ? null : orderedPoints[activePointIndex];
  const activePosition = activePoint ? pointPosition(activePoint) : null;
  const activeTime = activePoint
    ? new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit" }).format(new Date(activePoint.timestamp))
    : "";
  const tooltipEdge = !activePosition
    ? ""
    : activePosition.x < 14
      ? " edge-left"
      : activePosition.x > 86
        ? " edge-right"
        : "";
  const tooltipVertical = activePosition && activePosition.y < 13 ? " below" : "";
  return (
    <div className="panel-sparkline">
      <div
        className="panel-sparkline-chart"
        aria-label="Interactive panel output chart. Move across the curve or use the arrow keys to inspect time and wattage."
        {...chartControls(orderedPoints.length, selectNearestPoint, setActivePointIndex)}
      >
        <svg viewBox="0 0 100 46" preserveAspectRatio="none" role="img" aria-label="Panel output compared with the household panel median over the last 24 hours">
          <line className="grid-line" x1="0" y1="24" x2="100" y2="24" />
          <line x1="0" y1="42" x2="100" y2="42" />
          {paths("median_w").map((path, index) => <path className="median-line" d={path} key={`median-${index}`} />)}
          {paths("power_w").map((path, index) => <path className="panel-line" d={path} key={`panel-${index}`} />)}
          {activePosition && (
            <>
              <line className="panel-hover-crosshair" x1={activePosition.x} y1="4" x2={activePosition.x} y2="42" />
              <ellipse className="panel-hover-point" cx={activePosition.x} cy={activePosition.y} rx=".7" ry="1.5" />
            </>
          )}
        </svg>
        {activePoint && activePosition && (
          <div
            className={`panel-hover-tooltip${tooltipEdge}${tooltipVertical}`}
            style={{ left: `${activePosition.x}%`, top: `${(activePosition.y / 46) * 100}%` }}
            role="status"
          >
            <strong>{Math.round(activePoint.power_w).toLocaleString()} W</strong>
            <span>{activeTime}</span>
          </div>
        )}
      </div>
      <div className="panel-time-axis"><span>24h ago</span><span>12h</span><span>Now</span></div>
      <div className="panel-chart-legend"><span><i className="panel" />This panel</span><span><i className="median" />Median panel</span><small>Observed data only</small></div>
    </div>
  );
}

function PanelYieldMeter({
  relativeYield,
  comparisonMinutes,
  observedWh,
  medianWh,
}: {
  relativeYield: number | null;
  comparisonMinutes: number;
  observedWh: number;
  medianWh: number;
}) {
  const segmentCount = 15;
  if (relativeYield == null || comparisonMinutes === 0) {
    return (
      <div className="yield-meter unavailable">
        <div className="yield-meter-heading"><span>Relative yield<small>Integrated over 24h</small></span><strong>—</strong></div>
        <div className="yield-segments">{Array.from({ length: segmentCount }, (_, index) => <i className={index === 7 ? "median-mark" : ""} key={index} />)}</div>
        <p>No overlapping daytime panel and median samples yet.</p>
      </div>
    );
  }
  const normalized = Math.max(0, Math.min(1, (relativeYield - 0.5) / 1));
  const activeSegments = Math.round(normalized * segmentCount);
  const percent = Math.round(relativeYield * 100);
  const delta = percent - 100;
  const tone = relativeYield < 0.85 ? "low" : relativeYield < 0.95 ? "watch" : relativeYield > 1.05 ? "high" : "normal";
  const comparison = Math.abs(delta) <= 2
    ? "Tracking the household median"
    : `${Math.abs(delta)}% ${delta < 0 ? "less" : "more"} energy than the median`;
  const diagnostic = relativeYield < 0.9 ? "Check for recurring shade, debris or a panel issue." : "";
  return (
    <div className={`yield-meter ${tone}`}>
      <div className="yield-meter-heading">
        <span>Relative yield<small>Integrated over 24h</small></span>
        <strong>{percent}%</strong>
      </div>
      <div className="yield-segments" aria-label={`${percent}% relative yield; 100% matches the panel median`}>
        {Array.from({ length: segmentCount }, (_, index) => <i className={`${index < activeSegments ? "active" : ""} ${index === 7 ? "median-mark" : ""}`} key={index} />)}
      </div>
      <div className="yield-scale"><span>50%</span><b>100% median</b><span>150%</span></div>
      <p><strong>{comparison}.</strong>{diagnostic && ` ${diagnostic}`}</p>
      <small>{collectionDuration(comparisonMinutes)} compared · {(observedWh / 1000).toFixed(2)} vs {(medianWh / 1000).toFixed(2)} kWh median</small>
    </div>
  );
}

function RemoteHousehold({ session, householdName }: { session: RemoteSession; householdName: string }) {
  return (
    <div className="section-page household-layout">
      <section className="household-hero glass-card">
        <span className="access-orb viewer"><HouseholdIcon /></span>
        <div>
          <p className="eyebrow">Remote household access</p>
          <h2>{householdName}</h2>
          <p>You are viewing the host through Tailscale. This browser is read-only and cannot rename the household, invite people, approve requests, or change collection settings.</p>
        </div>
        <span className="access-role">Remote viewer</span>
      </section>
      <section className="access-section glass-card remote-identity-card">
        <div className="card-heading"><div><p className="eyebrow">Authenticated identity</p><h2>{session.display_name || session.login}</h2></div><span className="cloud-state connected">Approved</span></div>
        <div className="remote-status-grid">
          <div><small>Signed in as</small><strong>{session.login}</strong></div>
          <div><small>Household role</small><strong>{session.role === "owner" ? "Owner identity · remote view" : "Approved viewer"}</strong></div>
          <div><small>Permissions</small><strong>Solar data only</strong></div>
          <div><small>Administration</small><strong>Host computer only</strong></div>
        </div>
      </section>
    </div>
  );
}

function Household({
  access,
  onRefresh,
}: {
  access: HouseholdAccess | null;
  onRefresh: () => Promise<unknown>;
}) {
  const [working, setWorking] = useState("");
  const [message, setMessage] = useState("");
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteName, setInviteName] = useState("");
  const [ownerEmail, setOwnerEmail] = useState("");
  const [ownerName, setOwnerName] = useState("");
  const [remoteUrl, setRemoteUrl] = useState("");
  const [householdName, setHouseholdName] = useState("");
  const [nameSaveState, setNameSaveState] = useState<"idle" | "saved" | "error">("idle");
  const [tailscaleApiToken, setTailscaleApiToken] = useState("");
  const [tailscaleShareUrl, setTailscaleShareUrl] = useState("");
  const [emailDraft, setEmailDraft] = useState<EmailDraft | null>(null);
  const [copiedInviteId, setCopiedInviteId] = useState("");

  useEffect(() => {
    if (access?.household_name) setHouseholdName(access.household_name);
  }, [access?.household_name]);

  async function decide(requestId: string, approve: boolean) {
    setWorking(requestId);
    setMessage("");
    try {
      if (approve) await api.approveHouseholdRequest(requestId);
      else await api.denyHouseholdRequest(requestId);
      await onRefresh();
      setMessage(approve ? "Dashboard approved with read-only access." : "Access request denied.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "The request could not be updated.");
    } finally {
      setWorking("");
    }
  }

  async function revoke(clientId: string, name: string) {
    if (!window.confirm(`Revoke ${name}'s access immediately?`)) return;
    setWorking(clientId);
    setMessage("");
    try {
      const result = await api.revokeHouseholdMember(clientId);
      await onRefresh();
      setMessage(result.network_review_required
        ? `${name}'s HelioSlate access was revoked immediately. Review the accepted device share in Tailscale to remove its remaining network path.`
        : `${name}'s HelioSlate access and private invitation were revoked.`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "The device could not be revoked.");
    } finally {
      setWorking("");
    }
  }

  async function enableRemote() {
    setWorking("remote");
    setMessage("");
    try {
      const status = await api.enableRemoteAccess(
        ownerEmail.trim() || undefined,
        ownerName.trim() || undefined,
        remoteUrl.trim() || undefined,
      );
      await onRefresh();
      setMessage(`Private remote access is active at ${status.remote_url}.`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Remote access could not be enabled.");
    } finally {
      setWorking("");
    }
  }

  async function enableOnboardingFunnel() {
    setWorking("funnel");
    setMessage("");
    try {
      const result = await api.enableOnboardingFunnel();
      if (result.enabled) {
        await onRefresh();
        setMessage(`Your household invitation website is live at ${result.url}. New invitations will use it automatically.`);
      } else if (result.approval_url) {
        window.open(result.approval_url, "_blank", "noopener,noreferrer");
        setMessage("Approve Tailscale Funnel in the page that opened, return here, then press Finish Funnel setup.");
      } else {
        setMessage(result.detail || "Tailscale Funnel is not active yet. Check Tailscale, then try again.");
      }
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "The household invitation website could not be enabled.");
    } finally {
      setWorking("");
    }
  }

  async function disableOnboardingFunnel() {
    setWorking("funnel");
    setMessage("");
    try {
      await api.disableOnboardingFunnel();
      await onRefresh();
      setMessage("The public invitation website is off. Your private dashboard is still available to approved viewers.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "The household invitation website could not be disabled.");
    } finally {
      setWorking("");
    }
  }

  async function createInvite() {
    if (!inviteEmail.trim()) return;
    setWorking("invite");
    setMessage("");
    try {
      const result = await api.createHouseholdInvitation(
        inviteEmail.trim(),
        inviteName.trim() || null,
        tailscaleShareUrl.trim() || undefined,
      );
      await onRefresh();
      setMessage(`Invitation created for ${inviteEmail}. Choose where to open the ready-to-send draft.`);
      setEmailDraft({
        ...result.email_draft,
        mailtoUrl: result.mailto_url || `mailto:${encodeURIComponent(result.email_draft.to)}`,
      });
      setInviteEmail("");
      setInviteName("");
      setTailscaleShareUrl("");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "The invitation could not be created.");
    } finally {
      setWorking("");
    }
  }

  async function configureTailscaleToken() {
    if (!tailscaleApiToken.trim()) return;
    setWorking("tailscale-token");
    setMessage("");
    try {
      await api.configureTailscaleInvites(tailscaleApiToken.trim());
      setTailscaleApiToken("");
      await onRefresh();
      setMessage("Automatic Tailscale invitations are ready until this access token expires.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "The Tailscale access token could not be configured.");
    } finally {
      setWorking("");
    }
  }

  async function removeOldTailscaleOAuth() {
    setWorking("remove-oauth");
    setMessage("");
    try {
      await api.removeTailscaleIntegration();
      await onRefresh();
      setMessage("The old OAuth credential was removed from HelioSlate. Private remote access remains active.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "The old OAuth credential could not be removed.");
    } finally {
      setWorking("");
    }
  }

  function openEmailDraft(provider: "gmail" | "outlook" | "yahoo" | "default") {
    openMailDraft(emailDraft, provider);
  }

  async function copyEmailDraft() {
    if (!emailDraft) return;
    await navigator.clipboard.writeText(
      `To: ${emailDraft.to}\nSubject: ${emailDraft.subject}\n\n${emailDraft.body}`,
    );
    setMessage("Complete invitation copied. Paste it into any email or messaging app.");
  }

  async function copyInviteLink(invitationId: string, onboardingUrl: string) {
    try {
      await navigator.clipboard.writeText(onboardingUrl);
      setCopiedInviteId(invitationId);
      window.setTimeout(() => {
        setCopiedInviteId((current) => current === invitationId ? "" : current);
      }, 1_900);
    } catch {
      setMessage("The link could not be copied automatically. Open the QR code or copy the invitation from your browser.");
    }
  }



  async function cancelInvitation(invitationId: string) {
    setWorking(invitationId);
    setMessage("");
    try {
      const result = await api.cancelHouseholdInvitation(invitationId);
      await onRefresh();
      setMessage(result.network_revoked
        ? "Invitation cancelled and its private Tailscale share was revoked."
        : "Invitation cancelled in HelioSlate. Review Tailscale shares if it had already been accepted.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "The invitation could not be cancelled.");
    } finally {
      setWorking("");
    }
  }

  async function renameHousehold() {
    if (!householdName.trim()) return;
    setWorking("household-name");
    setMessage("");
    setNameSaveState("idle");
    try {
      await api.renameHousehold(householdName.trim());
      await onRefresh();
      setMessage("Household name updated.");
      setNameSaveState("saved");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "The household name could not be updated.");
      setNameSaveState("error");
    } finally {
      setWorking("");
    }
  }

  if (!access) {
    return <div className="section-page"><section className="glass-card empty-state"><HouseholdIcon /><h2>Loading household access…</h2></section></div>;
  }

  if (access.mode === "client") {
    return (
      <div className="section-page household-layout">
        <section className="household-hero glass-card">
          <span className="access-orb viewer"><HouseholdIcon /></span>
          <div><p className="eyebrow">Read-only household</p><h2>{access.household_name}</h2><p>This computer can view approved solar data but cannot change the host, invite devices, or approve access.</p></div>
          <span className="access-role">Paired viewer</span>
        </section>
      </div>
    );
  }

  const remote = "installed" in access.remote ? access.remote : null;
  const lanMembers = access.members.filter((member) => member.source === "lan");
  const remoteMembers = access.members.filter((member) => member.source === "remote");
  const dashboardCount = access.dashboard_sessions.length + lanMembers.length;
  const activeDashboardCount = access.dashboard_sessions.filter((session) => session.active).length
    + lanMembers.filter((member) => member.last_used_at && Date.now() - new Date(member.last_used_at).getTime() <= 300_000).length;

  return (
    <div className="section-page household-layout">
      <section className="household-hero glass-card">
        <span className="access-orb owner"><HouseholdIcon /></span>
        <div>
          <p className="eyebrow">Private household</p>
          <div className="household-name-editor">
            <input aria-label="Household name" value={householdName} maxLength={80} onChange={(event) => { setHouseholdName(event.target.value); setNameSaveState("idle"); }} />
            <button className={`save-action-button compact ${nameSaveState === "saved" ? "saved" : ""}`} disabled={working === "household-name" || !householdName.trim() || householdName.trim() === access.household_name} onClick={renameHousehold}>{working === "household-name" ? "Saving…" : nameSaveState === "saved" ? "Name saved ✓" : "Save name"}</button>
          </div>
          <span className={`save-feedback name ${nameSaveState}`} role="status" aria-live="polite">{nameSaveState === "saved" ? "Saved. This name now appears on every approved dashboard." : nameSaveState === "error" ? "The name could not be saved." : ""}</span>
          <p>This computer records your solar data in the background. Only viewers you approve can see it.</p>
        </div>
        <span className="access-role owner">Owner &amp; host</span>
      </section>

      {(remoteMembers.length > 0 || access.integrations?.email_configured) && (
        <ViewerUpdates members={remoteMembers} enabled={Boolean(remote?.enabled && remote.remote_url && access.owner)}
          integrations={access.integrations} onRefresh={onRefresh} working={working}
          onRevoke={revoke} timeAgo={timeAgo} />
      )}

      <section className="access-section glass-card remote-access-card">
        <div className="card-heading">
          <div><p className="eyebrow">Private remote access</p><h2>{remote?.enabled ? "Connected securely" : "Connect Tailscale"}</h2></div>
          <span className={`cloud-state ${remote?.enabled ? "connected" : ""}`}>
            {remote?.enabled ? "Active" : remote?.signed_in ? "Ready" : "Sign-in needed"}
          </span>
        </div>
        <div className="remote-status-grid">
          <div><small>Tailscale</small><strong>{remote?.installed ? remote.backend_state : "Not installed"}</strong></div>
          <div><small>Owner account</small><strong>{access.owner?.login || remote?.login || "Not bound"}</strong></div>
          <div><small>Private address</small><strong>{remote?.remote_url || "Available after sign-in"}</strong></div>
          <div><small>Exposure</small><strong>Private network only</strong></div>
        </div>
        {!remote?.enabled ? (
          <div className="remote-setup">
            {(!remote?.signed_in || !remote?.remote_url) && (
              <div className="invite-fields remote-owner-fields">
                {!remote?.signed_in && <label>Owner Google email<input type="email" value={ownerEmail} placeholder="owner@example.com" onChange={(event) => setOwnerEmail(event.target.value)} /></label>}
                {!remote?.signed_in && <label>Owner name<input value={ownerName} placeholder="Household owner" onChange={(event) => setOwnerName(event.target.value)} /></label>}
                {!remote?.remote_url && <label>Private HTTPS address<input value={remoteUrl} placeholder="https://this-pc.example.ts.net" onChange={(event) => setRemoteUrl(event.target.value)} /></label>}
              </div>
            )}
            <p className="serve-instruction">After enabling HTTPS in Tailscale, run this once from an Administrator terminal: <code>{remote?.serve_command}</code></p>
            <div className="remote-enable-actions">
              <button className="primary-button approve" disabled={working === "remote" || ((!remote?.signed_in && !ownerEmail.trim()) || (!remote?.remote_url && !remoteUrl.trim()))} onClick={enableRemote}>
                {working === "remote" ? "Saving..." : "I configured Tailscale — enable portal"}
              </button>
              <button className="secondary-button" onClick={() => window.open(remote?.admin_dns_url, "_blank", "noopener,noreferrer")}>Tailscale HTTPS settings</button>
            </div>
          </div>
        ) : (
          <div className="remote-link-ready">
            <img src="/api/v1/remote/qr" alt="QR code for the private HelioSlate address" />
            <p className="remote-url-help">Family members open <code>{remote.remote_url}</code> after accepting your Tailscale machine share. Scan this code from a phone that has Tailscale enabled.</p>
          </div>
        )}
      </section>

      {remote?.enabled && (
        <section className="access-section glass-card invite-automation-card">
          <div className="card-heading">
            <div><p className="eyebrow">Invitation delivery</p><h2>Secure onboarding setup</h2></div>
            <span className={`cloud-state ${access.integrations?.tailscale_invitation_configured ? "connected" : ""}`}>
              {access.integrations?.tailscale_invitation_configured ? "Automatic ready" : "Manual link mode"}
            </span>
          </div>
          <div className={`funnel-hosting-card ${remote.funnel_enabled ? "live" : ""}`}>
            <span className="funnel-hosting-mark">{remote.funnel_enabled ? "LIVE" : "HOSTED HERE"}</span>
            <div className="funnel-hosting-copy">
              <strong>{remote.funnel_enabled ? "This computer hosts its own invitation website" : "Give this household its own invitation website"}</strong>
              {remote.funnel_enabled ? (
                <p>Public instructions are available at <code>{remote.onboarding_url}</code>. The address uses this computer’s Tailscale name; solar data and owner controls remain private.</p>
              ) : (
                <p>HelioSlate will expose only the small setup helper through Tailscale Funnel on port 8443. Your dashboard remains private on port 443. This replaces the temporary development-hosted helper.</p>
              )}
            </div>
            {!remote.funnel_enabled ? (
              <button className="primary-button approve funnel-enable-button" disabled={working === "funnel"} onClick={enableOnboardingFunnel}>
                {working === "funnel" ? "Talking to Tailscale…" : "Enable household website"}
              </button>
            ) : (
              <button className="secondary-button funnel-enable-button" disabled={working === "funnel"} onClick={disableOnboardingFunnel}>
                {working === "funnel" ? "Turning off…" : "Disable public helper"}
              </button>
            )}
          </div>
          <div className="onboarding-explainer">
            <span className="onboarding-explainer-mark">PRIVATE LINK</span>
            <div>
              <strong>A secure bridge to your household dashboard</strong>
              <p>HelioSlate creates one private Tailscale device share for each invitation. Accepting the share only reaches the waiting room—you still approve read-only solar-data access separately.</p>
            </div>
          </div>
          {access.integrations?.tailscale_auth_method !== "api_token" ? (
            <div className="oauth-setup">
              {access.integrations?.tailscale_auth_method === "oauth" && (
                <div className="retired-credential-note">
                  <span>OLD SETUP</span>
                  <div>
                    <strong>Your previous OAuth setup is no longer needed</strong>
                    <p>You can delete <b>HelioSlate host invitation automation</b> from Tailscale Trust credentials, then remove HelioSlate's stored copy here. This will not turn off private remote access.</p>
                  </div>
                  <div className="retired-credential-actions">
                    <button className="secondary-button" onClick={() => window.open("https://console.tailscale.com/admin/settings/trust-credentials", "_blank", "noopener,noreferrer")}>Open Trust credentials</button>
                    <button className="secondary-button" disabled={working === "remove-oauth"} onClick={removeOldTailscaleOAuth}>{working === "remove-oauth" ? "Removing…" : "Remove old setup"}</button>
                  </div>
                </div>
              )}
              <div className="oauth-guide-heading">
                <div>
                  <span>Optional automatic invitation setup</span>
                  <small>Skip this if you prefer to paste a share link for each invitation</small>
                </div>
                <span className="one-time-badge">1–90 DAYS</span>
              </div>
              <ol className="oauth-steps">
                <li>
                  <span className="oauth-step-number">1</span>
                  <div><strong>Open API access tokens</strong><p>In Tailscale, go to <b>Settings → Keys</b>, then under <b>API access tokens</b> click <b>Generate access token</b>.</p></div>
                </li>
                <li>
                  <span className="oauth-step-number">2</span>
                  <div><strong>Choose an expiration</strong><p>Tailscale permits 1–90 days. Name it <code>HelioSlate invitation automation</code>, generate it, and copy it while it is visible.</p></div>
                </li>
                <li>
                  <span className="oauth-step-number">3</span>
                  <div><strong>Connect it below</strong><p>HelioSlate validates the token, stores it in Windows Credential Manager—not its files—and uses it only for device-share invitations and revocation.</p></div>
                </li>
              </ol>
              <div className="integration-setup">
                <label>Tailscale API access token
                  <input type="password" autoComplete="off" value={tailscaleApiToken} placeholder="Shown once by Tailscale" onChange={(event) => setTailscaleApiToken(event.target.value)} />
                </label>
                <button className="secondary-button" onClick={() => window.open("https://console.tailscale.com/admin/settings/keys", "_blank", "noopener,noreferrer")}>Open Tailscale Keys</button>
                <button className="primary-button approve" disabled={working === "tailscale-token" || !tailscaleApiToken.trim()} onClick={configureTailscaleToken}>{working === "tailscale-token" ? "Checking…" : "Enable automatic invites"}</button>
              </div>
            </div>
          ) : (
            <div className="integration-ready"><span>✓ Automatic Tailscale invitations enabled</span><small>The user-owned access token is stored outside HelioSlate files. HelioSlate will ask for a replacement after it expires.</small></div>
          )}
          <div className="draft-delivery-note">
            <span className="draft-delivery-mark">NO EMAIL PASSWORD</span>
            <div><strong>You stay in control of Send</strong><p>HelioSlate prepares the invitation. After creating it below, choose your email provider, review the populated draft, and press Send yourself.</p></div>
          </div>

        </section>
      )}

      {remote?.enabled && (
        <section className="access-section glass-card invite-card">
          <div className="card-heading">
            <div><p className="eyebrow">Invite by email</p><h2>Add a household viewer</h2></div>
            <span className="subtle">Two owner gates</span>
          </div>
          <p>Create the private connection and send one guided onboarding message. The recipient remains blocked until you approve their actual signed-in identity.</p>
          <div className="invite-fields">
            <label>Recipient email<input type="email" value={inviteEmail} placeholder="family@example.com" onChange={(event) => setInviteEmail(event.target.value)} /></label>
            <label>Name (optional)<input value={inviteName} placeholder="Family member" onChange={(event) => setInviteName(event.target.value)} /></label>
            {!access.integrations?.tailscale_invitation_configured && (
              <label>Tailscale machine share link
                <input type="url" value={tailscaleShareUrl} placeholder="https://login.tailscale.com/admin/invite/…" onChange={(event) => setTailscaleShareUrl(event.target.value)} />
              </label>
            )}
            <button className="primary-button approve" disabled={working === "invite" || !inviteEmail.trim() || (!access.integrations?.tailscale_invitation_configured && !tailscaleShareUrl.trim()) || !access.integrations?.onboarding_configured} onClick={createInvite}>
              {working === "invite"
                ? "Creating secure invite…"
                : !access.integrations?.tailscale_invitation_configured && !tailscaleShareUrl.trim()
                  ? "Paste Tailscale share link"
                  : "Create secure invitation"}
            </button>
          </div>
          {!access.integrations?.tailscale_invitation_configured && (
            <p className="invite-prerequisite">
              No API token is required: open <button className="inline-link-button" onClick={() => window.open("https://console.tailscale.com/admin/machines", "_blank", "noopener,noreferrer")}>Tailscale Machines</button>, open this host's <b>Share</b> dialog, choose <b>Copy invite link</b>, and paste it above. The recipient does not need Tailscale installed yet.
            </p>
          )}
          {emailDraft && (
            <div className="draft-delivery-panel" role="status">
              <div className="draft-delivery-heading">
                <div><span className="draft-ready-dot" /><strong>Invitation ready for {emailDraft.to}</strong></div>
                <small>Nothing has been sent yet. Choose a provider and review the draft.</small>
              </div>
              <div className="email-provider-grid">
                <button className="email-provider gmail" onClick={() => openEmailDraft("gmail")}><span>G</span>Open in Gmail</button>
                <button className="email-provider outlook" onClick={() => openEmailDraft("outlook")}><span>O</span>Open in Outlook</button>
                <button className="email-provider yahoo" onClick={() => openEmailDraft("yahoo")}><span>Y!</span>Open in Yahoo Mail</button>
                <button className="email-provider default-mail" onClick={() => openEmailDraft("default")}><span>@</span>Default mail app</button>
                <button className="email-provider copy-draft" onClick={copyEmailDraft}><span>⧉</span>Copy invitation</button>
              </div>
            </div>
          )}
          {!!access.invitations.length && (
            <div className="pending-invites">
              {access.invitations.map((invitation) => (
                <article className="pending-invite" key={invitation.id}>
                  {invitation.onboarding_url && <img src={`/api/v1/household/invitations/${invitation.id}/qr`} alt={`Onboarding QR for ${invitation.email}`} />}
                  <span><strong>{invitation.email}</strong><small>{invitation.email_status === "sent" ? "Email sent · waiting for sign-in" : "Email draft ready · waiting for sign-in"}</small></span>
                  {invitation.onboarding_url && (
                    <span className="invite-copy-action">
                      {copiedInviteId === invitation.id && (
                        <span className="copy-confirmation" role="status">
                          <span aria-hidden="true">✓</span>
                          Copied!
                        </span>
                      )}
                      <button
                        className={`secondary-button invite-copy-button ${copiedInviteId === invitation.id ? "copied" : ""}`}
                        onClick={() => copyInviteLink(invitation.id, invitation.onboarding_url || "")}
                      >
                        {copiedInviteId === invitation.id ? "Copied" : "Copy link"}
                      </button>
                    </span>
                  )}
                  <button className="text-danger" disabled={working === invitation.id} onClick={() => cancelInvitation(invitation.id)}>Cancel</button>
                </article>
              ))}
            </div>
          )}
        </section>
      )}

      <section className="access-section glass-card">
        <div className="card-heading">
          <div><p className="eyebrow">Owner review</p><h2>Access requests</h2></div>
          <span className="subtle">{access.requests.length} pending</span>
        </div>
        {access.requests.length ? (
          <div className="access-list">
            {access.requests.map((request) => (
              <article className="access-row request" key={request.id}>
                <span className="device-avatar"><HouseholdIcon /></span>
                <div>
                  <strong>{request.display_name || request.client_name || request.login}</strong>
                  <small>{request.source === "remote" ? `Authenticated as ${request.login}` : `LAN dashboard requested ${timeAgo(request.created_at)}`}</small>
                  {request.source === "remote" && request.invited_email && !request.email_match && (
                    <small className="identity-warning">Invited as {request.invited_email}; signed in as {request.login}</small>
                  )}
                </div>
                <div className="access-actions">
                  <button className="secondary-button deny" disabled={working === request.id} onClick={() => decide(request.id, false)}>Deny</button>
                  <button className="primary-button approve" disabled={working === request.id} onClick={() => decide(request.id, true)}>Approve read-only</button>
                </div>
              </article>
            ))}
          </div>
        ) : (
          <div className="access-empty"><HouseholdIcon /><strong>No requests waiting</strong><small>Remote requests appear after an invited person signs in; LAN requests appear after a valid temporary pairing code.</small></div>
        )}
      </section>

      <section className="access-section glass-card">
        <div className="card-heading">
          <div><p className="eyebrow">Recently seen devices</p><h2>Connected dashboards</h2></div>
          <span className="subtle">{activeDashboardCount} active · {dashboardCount} known</span>
        </div>
        {dashboardCount ? (
          <div className="access-list">
            {access.dashboard_sessions.map((session) => (
              <article className="access-row" key={`remote-session-${session.id}`}>
                <span className="device-avatar approved"><HouseholdIcon /></span>
                <div>
                  <strong>{session.device_label.replaceAll(" - ", " · ")}</strong>
                  <small>{session.role === "owner" ? "Owner" : session.display_name || session.login} · {session.active ? "Seen just now" : `Last seen ${timeAgo(session.last_seen_at)}`}</small>
                </div>
                <span className={`member-source ${session.active ? "active" : ""}`}>{session.active ? "Online" : "Tailscale"}</span>
              </article>
            ))}
            {lanMembers.map((member) => (
              <article className="access-row" key={`lan-member-${member.id}`}>
                <span className="device-avatar approved"><HouseholdIcon /></span>
                <div>
                  <strong>{member.name || member.display_name || "Paired Windows dashboard"}</strong>
                  <small>{member.last_used_at ? `Last connected ${timeAgo(member.last_used_at)}` : "Approved LAN dashboard"}</small>
                </div>
                <span className="member-source">LAN</span>
                <button className="text-danger" disabled={working === member.id} onClick={() => revoke(member.id, member.display_name || member.name || member.login || "viewer")}>Revoke</button>
              </article>
            ))}
          </div>
        ) : (
          <div className="access-empty"><HouseholdIcon /><strong>No dashboards have connected yet</strong><small>Open the private HelioSlate link from an approved phone, tablet, or computer, or pair a Windows dashboard from System.</small></div>
        )}
      </section>



      {!!access.audit.length && (
        <section className="access-section glass-card audit-card">
          <div className="card-heading"><div><p className="eyebrow">Security record</p><h2>Recent access activity</h2></div></div>
          <div className="audit-list">
            {access.audit.slice(0, 8).map((event) => (
              <div key={event.id}><strong>{event.event.replaceAll("_", " ")}</strong><span>{event.subject || event.actor}</span><small>{timeAgo(event.created_at)}</small></div>
            ))}
          </div>
        </section>
      )}
      {message && <p className="access-message">{message}</p>}
    </div>
  );
}

function System({ snapshot, nodeStatus, remote }: { snapshot: Snapshot; nodeStatus: NodeStatus | null; remote: boolean }) {
  const rows = [
    ["Gateway", snapshot.gateway.model],
    ["Firmware", snapshot.gateway.firmware ?? "Unknown"],
    ["Hardware", snapshot.gateway.hardware_revision ?? "Unknown"],
    ["PVS address", snapshot.gateway.address],
    ["Certificate", snapshot.gateway.fingerprint_suffix ?? "Not trusted"],
    ["API mode", snapshot.connection.mode],
    ["Authenticated", snapshot.gateway.authenticated ? "Yes" : "No"],
    ["Meters reporting", String(snapshot.meters.length)],
    ["Inverters reporting", String(snapshot.inverters.length)],
    ["Last success", timeAgo(snapshot.connection.last_success_at)],
  ];
  return (
    <div className="section-page system-layout">
      <section className="system-status glass-card"><span className={`system-ring ${snapshot.connection.state}`}><SunIcon /></span><div><p className="eyebrow">{remote ? "Remote host state" : "Collection state"}</p><h2>{snapshot.connection.message}</h2><p>{snapshot.connection.latency_ms ? `${Math.round(snapshot.connection.latency_ms)} ms round trip` : "Waiting for a live gateway round trip"}</p></div></section>
      <section className="system-table glass-card">
        <h2>Gateway details</h2>
        {rows.map(([label, value]) => <div key={label}><span>{label}</span><strong>{value}</strong></div>)}
      </section>
      <section className="network-card glass-card">
        <div>
          <div aria-hidden="true" className="network-path"><PanelsIcon /><i /><HomeIcon /><i /><OverviewIcon /></div>
          <p className="eyebrow">HelioSlate network</p>
          <h2>{remote ? "Remote read-only browser" : nodeStatus?.mode === "client" ? "Paired dashboard" : "Host server running"}</h2>
          <p>
            {remote
              ? `Viewing ${nodeStatus?.server_name || "the household host"} securely through Tailscale. Administrative controls remain on the host computer.`
              : nodeStatus?.mode === "client"
              ? `Reading securely from ${nodeStatus.remote_server_url ?? "the paired host"}.`
              : "This computer owns collection. It keeps recording in the background after dashboard tabs close."}
          </p>
        </div>
        {nodeStatus?.mode === "host" && (
          <div className="network-guidance">
            <strong>Household viewing</strong>
            <span>Private links, invitations, viewer approvals, and revocation are managed from Household Access.</span>
            <small>Family phones and computers use a browser; they do not install a second HelioSlate collector.</small>
          </div>
        )}
      </section>
    </div>
  );
}
