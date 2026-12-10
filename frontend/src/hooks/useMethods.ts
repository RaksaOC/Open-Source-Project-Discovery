"use client";

import { useEffect, useState } from "react";
import type { DataSource, Method, MethodStatus } from "@/domain/search";
import { servicesFor } from "@/services";

/** Which methods the current source can run (live: semantic and hybrid need the model). Empty while loading
    or when the API is down: the tabs then stay enabled and a search explains what's wrong. */
export function useMethods(source: DataSource): Partial<Record<Method, MethodStatus>> {
  const [byId, setById] = useState<Partial<Record<Method, MethodStatus>>>({});
  useEffect(() => {
    let alive = true;
    setById({});
    servicesFor(source)
      .methods.list()
      .then((ms) => alive && setById(Object.fromEntries(ms.map((m) => [m.id, m]))))
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [source]);
  return byId;
}
