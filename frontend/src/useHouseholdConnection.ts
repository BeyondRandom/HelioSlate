import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError, PrivateNetworkUnavailableError } from "./api";
import type { RemoteSession, Snapshot } from "./types";
import { dashboardUpdatePath } from "./viewerUpdates";

const RETRY_DELAY = 5_000;
const RETRY_LIMIT = 10;
const CHECK_TIMEOUT = 12_000;

export type ConnectionFailure = "unreachable" | "identity" | "busy" | "readings" | "server";

export function classifyFailure(error: unknown, readingSnapshot: boolean): ConnectionFailure {
  if (error instanceof ApiError) {
    if (error.status === 401 || error.status === 403) return "identity";
    if (error.status === 429) return "busy";
  }
  if (error instanceof PrivateNetworkUnavailableError || (error instanceof Error && error.name === "AbortError")) {
    return "unreachable";
  }
  return readingSnapshot ? "readings" : "server";
}

type Connection = {
  session: RemoteSession | null;
  initialSnapshot: Snapshot | null;
  failure: ConnectionFailure | null;
  checking: boolean;
  paused: boolean;
  retrying?: boolean;
  reading?: boolean;
};

const initial: Connection = {
  session: null, initialSnapshot: null, failure: null, checking: false, paused: false,
};

// One serialized check owns startup, revalidation and recovery. Timers on a
// suspended Home Screen app may never run, so returning can restart a stopped check.
export function useHouseholdConnection() {
  const [connection, setConnection] = useState(initial);
  const restart = useRef(() => {});
  const reconnect = useCallback(() => restart.current(), []);

  useEffect(() => {
    let timer: number | undefined;
    let controller: AbortController | undefined;
    let failures = 0;
    let current = initial;
    let previousSession: RemoteSession | null = null;

    function update(next: Connection) {
      current = next;
      setConnection(current);
    }

    async function check(manual = false) {
      window.clearTimeout(timer);
      controller?.abort();
      controller = new AbortController();
      const request = controller;
      const timeout = window.setTimeout(() => request.abort(), CHECK_TIMEOUT);
      // A background poll must never disable the user's Reconnect button.
      if (manual) update({ ...current, checking: true, paused: false });
      let readingSnapshot = false;
      let delay = RETRY_DELAY;
      try {
        const session = await api.remoteSession(request.signal);
        if (controller !== request) return;
        // Keep the last successful check through a network outage. A newly
        // opened page already has the latest assets and takes its own baseline.
        const updatePath = dashboardUpdatePath(previousSession, session, window.location.pathname);
        previousSession = session;
        if (updatePath) {
          window.location.replace(updatePath);
          return;
        }
        let snapshot: Snapshot | null = null;
        if (session.status === "approved") {
          // Keep normal polling cheap. The existing stream supplies live readings.
          const sameViewer = current.session?.remote === session.remote && current.session.login === session.login;
          readingSnapshot = true;
          if (!current.initialSnapshot) update({ ...current, reading: true });
          snapshot = sameViewer && current.initialSnapshot && !current.retrying
            ? current.initialSnapshot : await api.snapshot(request.signal);
        }
        if (controller !== request) return;
        failures = 0;
        update({ ...initial, session, initialSnapshot: snapshot });
      } catch (error) {
        if (controller !== request) return;
        const failure = classifyFailure(error, readingSnapshot);
        failures += 1;
        if (failure === "busy") delay = 60_000;
        // One intermittent network failure should not tear down the live
        // stream and force another cold launch. Never defer an access denial.
        if (failures === 1 && current.initialSnapshot && !current.retrying
            && (failure === "unreachable" || failure === "server")) {
          update({ ...current, checking: false, retrying: true });
          delay = 1200;
        } else {
          update({ ...initial, failure, paused: failures >= RETRY_LIMIT });
        }
      } finally {
        window.clearTimeout(timeout);
      }
      controller = undefined;
      if (!current.paused) timer = window.setTimeout(check, delay);
    }

    function restartCheck(manual: boolean) {
      failures = 0;
      void check(manual);
    }
    restart.current = () => restartCheck(true);
    function resume() {
      if (!document.hidden && !current.checking && (!current.initialSnapshot || current.session?.remote)) {
        restartCheck(false);
      }
    }
    function pageRestored(event: PageTransitionEvent) {
      if (event.persisted) resume();
    }
    void check();
    window.addEventListener("online", resume);
    window.addEventListener("pageshow", pageRestored);
    document.addEventListener("visibilitychange", resume);
    return () => {
      restart.current = () => {};
      window.clearTimeout(timer);
      controller?.abort();
      controller = undefined;
      window.removeEventListener("online", resume);
      window.removeEventListener("pageshow", pageRestored);
      document.removeEventListener("visibilitychange", resume);
    };
  }, []);

  return { ...connection, reconnect };
}
