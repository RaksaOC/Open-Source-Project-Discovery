/* Ports: what the UI needs from "the backend", as interfaces. Components and hooks only use these,
   so the preview data (src/data/mock) and the real API (src/data/api) are interchangeable. */
import type {
  Axis, CorpusSummary, Job, JobQuery, NewAxis, NewSlice, Page, PipelineSummary, ReleaseSummary, Repo, RepoDetail, RepoQuery, Slice, SliceStatus, Snapshot, Version,
} from "@/domain/admin";
import type { BrowseQuery, BrowseView, DataSource, Health, Method, MethodStatus, ResultView, SearchView } from "@/domain/search";

export interface SearchService {
  search(query: string, method: Method, opts?: { signal?: AbortSignal; popular?: boolean }): Promise<SearchView>;
  /** A repository outside the current results (preview "Related projects"); undefined when the source can't. */
  repo(fullName: string): ResultView | undefined;
}

/** The corpus with no query (empty search box): filtered and sorted, a page at a time. */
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

/* ---- admin (/admin): live backend only, no preview data ---- */

/** Corpus screen: slices and the repositories they found. */
export interface CorpusAdmin {
  summary(): Promise<CorpusSummary>;
  addSlice(s: NewSlice): Promise<Slice>;
  updateSlice(id: number, patch: { quota?: number; minStars?: number; status?: SliceStatus }): Promise<Slice>;
  discover(sliceIds: number[] | null): Promise<number>; // the run id
  /** A new domain (a slice per framework), framework (a slice per domain) or other topic (one slice). */
  addAxis(a: NewAxis): Promise<{ slices: Slice[]; runId: number | null }>;
  /** Rename a domain, framework or topic in every slice that uses it; returns the slices changed. */
  renameAxis(axis: Axis, name: string, newName: string): Promise<number>;
  /** Delete every slice that uses it; repos no other slice found leave search at the next release. */
  deleteAxis(axis: Axis, name: string): Promise<{ slices: number; dropped: number }>;
  repos(q: RepoQuery, opts?: { signal?: AbortSignal }): Promise<Page<Repo>>;
  repo(fullName: string, opts?: { signal?: AbortSignal }): Promise<RepoDetail>;
  setExcluded(fullName: string, excluded: boolean): Promise<Repo>;
  refetch(fullName: string): Promise<number>;
}

/** Pipeline screen: the worker, runs and the job queue. */
export interface PipelineAdmin {
  summary(): Promise<PipelineSummary>;
  jobs(q: JobQuery, opts?: { signal?: AbortSignal }): Promise<Page<Job>>;
  retry(jobId: number): Promise<void>;
  cancel(jobId: number): Promise<void>;
  cancelRun(runId: number): Promise<void>;
}

/** Release screen: index versions and snapshots. */
export interface ReleaseAdmin {
  summary(): Promise<ReleaseSummary>;
  build(semantic: boolean): Promise<number>;
  publish(name: string): Promise<Version>;
  snapshot(note: string, includeIndexes: boolean): Promise<Snapshot>;
}

export interface AdminServices {
  corpus: CorpusAdmin;
  pipeline: PipelineAdmin;
  release: ReleaseAdmin;
}

/** Every adapter throws this, so the UI can show one kind of error. */
export type ErrorKind = "offline" | "invalid" | "unavailable" | "conflict" | "server";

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
