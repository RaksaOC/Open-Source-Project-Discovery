/* Thin fetch wrapper over the FastAPI backend (proxied at /api by next.config.ts). Every failure becomes a
   ServiceError, with the server's own message when it sent one. */
import { ServiceError } from "@/services/ports";

type Params = Record<string, string | number | boolean | string[] | undefined>;  // an array repeats the key (?tech=a&tech=b)

export async function get<T>(path: string, params?: Params, signal?: AbortSignal): Promise<T> {
  const entries = Object.entries(params ?? {}).flatMap(([k, v]) =>
    v === undefined ? [] : Array.isArray(v) ? v.map((x) => [k, x]) : [[k, String(v)]],
  );
  const qs = entries.length ? `?${new URLSearchParams(entries)}` : "";
  let res: Response;
  try {
    res = await fetch(`/api${path}${qs}`, { cache: "no-store", signal });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ServiceError("offline", "Couldn't reach the search API. Is the backend running (port 8100)?");
  }
  const body = await res.json().catch(() => null);
  if (res.ok) return body as T;
  const detail = typeof body?.detail === "string" ? body.detail : null;
  // the Next proxy answers 500 with no JSON when the backend is down
  if (res.status === 500 && !body) throw new ServiceError("offline", "Couldn't reach the search API. Is the backend running (port 8100)?");
  if (res.status === 503) throw new ServiceError("unavailable", detail ?? "The search API isn't ready yet.");
  if (res.status === 422) throw new ServiceError("invalid", detail ?? "The API didn't accept that query.");
  throw new ServiceError("server", detail ?? `The search API answered HTTP ${res.status}.`);
}
