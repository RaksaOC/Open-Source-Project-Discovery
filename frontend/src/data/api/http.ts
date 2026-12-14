/* Thin fetch wrapper over the FastAPI backend (proxied at /api by next.config.ts). Every failure becomes a
   ServiceError, with the server's own message when it sent one. */
import { ServiceError } from "@/services/ports";

type Params = Record<string, string | number | boolean | string[] | null | undefined>;  // an array repeats the key (?tech=a&tech=b)

const OFFLINE = "Couldn't reach the API. Is the backend running?";

function query(params?: Params): string {
  const entries = Object.entries(params ?? {}).flatMap(([k, v]) =>
    v === undefined || v === null ? [] : Array.isArray(v) ? v.map((x) => [k, x]) : [[k, String(v)]],
  );
  return entries.length ? `?${new URLSearchParams(entries)}` : "";
}

async function call<T>(path: string, init: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, { cache: "no-store", ...init });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ServiceError("offline", OFFLINE);
  }
  const body = res.status === 204 ? null : await res.json().catch(() => null);
  if (res.ok) return body as T;
  const detail = typeof body?.detail === "string" ? body.detail : null;
  // the Next proxy answers 500 with no JSON when the backend is down
  if (res.status === 500 && !body) throw new ServiceError("offline", OFFLINE);
  if (res.status === 503) throw new ServiceError("unavailable", detail ?? "The API isn't ready yet.");
  if (res.status === 409) throw new ServiceError("conflict", detail ?? "That can't be done right now.");
  if (res.status === 404 || res.status === 422) throw new ServiceError("invalid", detail ?? "The API didn't accept that.");
  throw new ServiceError("server", detail ?? `The API answered HTTP ${res.status}.`);
}

export function get<T>(path: string, params?: Params, signal?: AbortSignal): Promise<T> {
  return call<T>(`${path}${query(params)}`, { signal });
}

export function send<T>(method: "POST" | "PATCH" | "DELETE", path: string, body?: unknown): Promise<T> {
  return call<T>(path, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}
