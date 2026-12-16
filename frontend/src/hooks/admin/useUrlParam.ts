"use client";

import { useCallback, useSyncExternalStore } from "react";

/* Admin view state in the address bar, as the search page keeps ?q=…&m=…: the open slice, the repository search,
   filters, page and run, so a refresh, a shared link or Back/Forward shows the same view. */

const CHANGE = "admin-url-change";

function subscribe(cb: () => void) {
  window.addEventListener("popstate", cb);
  window.addEventListener(CHANGE, cb);
  return () => {
    window.removeEventListener("popstate", cb);
    window.removeEventListener(CHANGE, cb);
  };
}

/** Sets or clears (null or "") several params at once. Replaces the history entry unless `push`: typing and
    filters replace it, as on search; opening a sheet pushes, so Back closes it. */
export function writeParams(patch: Record<string, string | number | null>, push = false) {
  const u = new URL(window.location.href);
  for (const [k, v] of Object.entries(patch)) {
    if (v === null || v === "") u.searchParams.delete(k);
    else u.searchParams.set(k, String(v));
  }
  const next = u.pathname + u.search + u.hash;
  if (next === window.location.pathname + window.location.search + window.location.hash) return;
  if (push) window.history.pushState(null, "", next);
  else window.history.replaceState(null, "", next);
  window.dispatchEvent(new Event(CHANGE));
}

/** One param's current value (null when absent, and on the server). */
export function useUrlParam(name: string): string | null {
  return useSyncExternalStore(
    subscribe,
    () => new URLSearchParams(window.location.search).get(name),
    () => null,
  );
}

/** A whole number param, at least `min` (anything else reads as `fallback`). */
export function useUrlInt(name: string, fallback: number | null, min = 1): number | null {
  const raw = useUrlParam(name);
  const n = raw === null ? NaN : Number(raw);
  return Number.isInteger(n) && n >= min ? n : fallback;
}

/** A param limited to `options` (anything else reads as the first). */
export function useUrlChoice<T extends string>(name: string, options: readonly T[]): T {
  const raw = useUrlParam(name);
  return options.includes(raw as T) ? (raw as T) : options[0];
}

/** A sheet named by a param: pushed on open so Back closes it; Close steps back when this page pushed it,
    otherwise (opened from a link) just clears the param. */
export function useUrlSheet(name: string) {
  const value = useUrlParam(name);
  const open = useCallback((v: string | number) => {
    writeParams({ [name]: v }, new URLSearchParams(window.location.search).get(name) === null);
    sessionStorage.setItem(`sheet:${name}`, window.location.href);
  }, [name]);
  const close = useCallback(() => {
    const pushedHere = sessionStorage.getItem(`sheet:${name}`) === window.location.href && window.history.length > 1;
    sessionStorage.removeItem(`sheet:${name}`);
    if (pushedHere) window.history.back();
    else writeParams({ [name]: null });
  }, [name]);
  return { value, open, close };
}
