"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { errorMessage } from "@/services";

export type Resource<T> = { data: T | null; error: string | null; loading: boolean; reload: () => void };

/** Loads `load()` now, again whenever `key` changes, and every `pollMs` while the tab is visible.
    Keeps the last good data on screen while it refreshes or when a refresh fails. */
export function useResource<T>(load: (signal: AbortSignal) => Promise<T>, key: string, pollMs = 0): Resource<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [tick, setTick] = useState(0);
  const loadRef = useRef(load);
  loadRef.current = load;

  useEffect(() => {
    const ctl = new AbortController();
    setLoading(true);
    loadRef.current(ctl.signal)
      .then((d) => {
        setData(d);
        setError(null);
      })
      .catch((e) => {
        if ((e as Error).name !== "AbortError") setError(errorMessage(e));
      })
      .finally(() => !ctl.signal.aborted && setLoading(false));
    return () => ctl.abort();
  }, [key, tick]);

  useEffect(() => {
    if (!pollMs) return;
    const id = window.setInterval(() => document.visibilityState === "visible" && setTick((t) => t + 1), pollMs);
    return () => window.clearInterval(id);
  }, [pollMs]);

  const reload = useCallback(() => setTick((t) => t + 1), []);
  return { data, error, loading, reload };
}
