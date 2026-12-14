"use client";

import { useEffect, useState } from "react";
import type { Health as HealthBody } from "@/domain/search";
import { liveServices } from "@/services";

export type Health = { state: "checking" } | { state: "online"; data: HealthBody } | { state: "offline" };

/** Polls the live API's health so the UI can show whether search is up (and which methods can run). */
export function useHealth(intervalMs = 10_000): Health {
  const [health, setHealth] = useState<Health>({ state: "checking" });
  useEffect(() => {
    let alive = true;
    const check = () =>
      liveServices.health
        .check()
        .then((data) => alive && setHealth({ state: "online", data }))
        .catch(() => alive && setHealth({ state: "offline" }));
    check();
    const id = window.setInterval(check, intervalMs);
    return () => {
      alive = false;
      window.clearInterval(id);
    };
  }, [intervalMs]);
  return health;
}
