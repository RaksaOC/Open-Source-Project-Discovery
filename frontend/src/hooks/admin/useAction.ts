"use client";

import { useCallback, useState } from "react";
import { errorMessage } from "@/services";

export type Notice = { kind: "ok" | "bad"; text: string } | null;

/** Runs one admin action at a time: which one is busy, and a short notice of how it went. */
export function useAction() {
  const [busy, setBusy] = useState<string | null>(null);
  const [notice, setNotice] = useState<Notice>(null);

  const run = useCallback(async <T,>(id: string, action: () => Promise<T>, done?: (r: T) => string, after?: () => void) => {
    setBusy(id);
    setNotice(null);
    try {
      const r = await action();
      if (done) setNotice({ kind: "ok", text: done(r) });
      after?.();
      return r;
    } catch (e) {
      setNotice({ kind: "bad", text: errorMessage(e) });
      return undefined;
    } finally {
      setBusy(null);
    }
  }, []);

  return { busy, notice, run, clear: () => setNotice(null) };
}
