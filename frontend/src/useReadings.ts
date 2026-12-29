import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "./api";

// Each dashboard owns its readings. Share a pending request across tab changes,
// retain the last result in memory, and never overlap refreshes on a slow host.
export function useReadings<T>(
  read: (signal: AbortSignal) => Promise<T>, enabled = true, interval = 30_000,
) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const last = useRef(0);
  const running = useRef<AbortController | null>(null);
  const refresh = useCallback(async () => {
    if (running.current) return;
    const controller = new AbortController();
    running.current = controller;
    const timeout = window.setTimeout(() => controller.abort(), 20_000);
    try {
      const result = await read(controller.signal);
      if (running.current !== controller) return;
      last.current = Date.now();
      setData(result);
      setError(null);
    } catch (reason) {
      if (running.current !== controller) return;
      last.current = Date.now() - interval + (reason instanceof ApiError && reason.status === 429 ? 60_000 : 5_000);
      setError(reason instanceof Error ? reason.message : "Couldn’t load readings.");
    } finally {
      window.clearTimeout(timeout);
      if (running.current === controller) running.current = null;
    }
  }, [read, interval]);

  useEffect(() => () => {
    running.current?.abort();
    running.current = null;
  }, [read]);

  useEffect(() => {
    if (!enabled) return;
    const check = () => {
      if (!document.hidden && (!last.current || Date.now() - last.current >= interval)) void refresh();
    };
    check();
    const timer = window.setInterval(check, Math.min(5000, interval));
    document.addEventListener("visibilitychange", check);
    window.addEventListener("online", check);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", check);
      window.removeEventListener("online", check);
    };
  }, [enabled, refresh, interval]);
  const replace = useCallback((next: T) => {
    running.current?.abort();
    running.current = null;
    last.current = Date.now();
    setData(next);
    setError(null);
  }, []);
  return { data, error, refresh, replace };
}
