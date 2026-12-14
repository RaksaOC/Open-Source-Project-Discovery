/* Ports: what the UI needs from "the backend", as interfaces. Components and hooks only use these,
   so the preview data (src/data/mock) and the real API (src/data/api) are interchangeable. */
import type { BrowseQuery, BrowseView, DataSource, Health, Method, MethodStatus, ResultView, SearchView } from "@/domain/search";

export interface SearchService {
  search(query: string, method: Method, opts?: { signal?: AbortSignal }): Promise<SearchView>;
  /** A repository outside the current results (preview "Related projects"); undefined when the source can't. */
  repo(fullName: string): ResultView | undefined;
}

/** The corpus with no query (empty search box): filtered, most stars first, a page at a time. */
export interface BrowseService {
  browse(query: BrowseQuery, opts?: { signal?: AbortSignal }): Promise<BrowseView>;
}

export interface MethodCatalog {
  list(): Promise<MethodStatus[]>;
}

export interface HealthService {
  check(): Promise<Health>;
}

export interface Services {
  source: DataSource;
  search: SearchService;
  browse: BrowseService;
  methods: MethodCatalog;
  health: HealthService;
}

/** Every adapter throws this, so the UI can show one kind of error. */
export type ErrorKind = "offline" | "invalid" | "unavailable" | "server";

export class ServiceError extends Error {
  constructor(
    public kind: ErrorKind,
    message: string,
  ) {
    super(message);
    this.name = "ServiceError";
  }
}

export function errorMessage(e: unknown): string {
  if (e instanceof ServiceError) return e.message;
  return "Something went wrong. Try again.";
}
