/* Admin domain: the shapes the three admin screens show, and the rules about them. No fetch, no React.
   Mirrors backend/app/admin/domain.py; src/data/api/admin.ts maps the API's JSON into these. */

import type { LinkView, RelatedRepo } from "./search";

export const THIN = 20; // a slice with fewer repositories than this needs a bigger quota or a lower star limit

export type SliceStatus = "active" | "paused";
/** What a slice is made of: its domain, its framework, or (for an "other" slice) its topic. */
export type Axis = "domain" | "framework" | "topic";
export type RepoStatus = "ok" | "excluded" | "dropped";
export type JobStatus = "pending" | "running" | "done" | "failed" | "cancelled";
export type JobType = "discover" | "fetch" | "build";
export type RunStatus = "running" | "done" | "cancelled";
export type VersionStatus = "queued" | "building" | "ready" | "active" | "failed";

// ---- corpus -----------------------------------------------------------------------------------
export interface Slice {
  id: number;
  domain: string;
  framework: string;
  name: string;
  other: boolean; // an unrelated topic, outside the domain × framework matrix
  minStars: number;
  quota: number;
  status: SliceStatus;
  githubTotal: number | null;
  kept: number;
  thin: boolean;
  lastDiscoveredAt: Date | null;
  searchQuery: string; // the GitHub search discovery runs for this slice
}

export interface CorpusSummary {
  repos: number;
  excluded: number;
  dropped: number;
  multiSlice: number;
  thin: number;
  paused: number;
  domains: string[];
  frameworks: string[];
  slices: Slice[];
}

export interface Repo {
  fullName: string;
  status: RepoStatus;
  stars: number;
  language: string;
  description: string;
  pushedAt: string;
  lastFetchedAt: Date | null;
  updatedAt: Date | null;
  slices: string[];
  dropReason: string | null;
}

/** What the side panel shows beyond the table row. */
export interface RepoDetail extends Repo {
  url: string;
  forks: number;
  license: string;
  topics: string[];
  technologies: string[];
  links: LinkView | null;
  related: RelatedRepo[];
}

export interface Page<T> {
  total: number;
  offset: number;
  items: T[];
}

export interface RepoQuery {
  q: string;
  status: RepoStatus | null;
  sliceId: number | null;
  offset: number;
  limit: number;
}

export interface NewAxis {
  axis: Axis;
  name: string;
  minStars: number;
  quota: number; // per slice
  discover: boolean;
}

/** The same search on github.com, to see what discovery sees. */
export const githubSearchUrl = (query: string) => `https://github.com/search?q=${encodeURIComponent(query)}&type=repositories`;

export const AXIS_LABEL: Record<Axis, string> = { domain: "Domain", framework: "Framework", topic: "Topic" };

/** How many slices adding this domain, framework or topic makes: a grid row, a column, or one. */
export function slicesFor(c: CorpusSummary, axis: Axis): number {
  return axis === "domain" ? c.frameworks.length : axis === "framework" ? c.domains.length : 1;
}

export interface NewSlice {
  domain: string;
  framework: string;
  minStars: number;
  quota: number;
  discover: boolean;
}

/** The domain × framework grid: rows are domains, cells the slice (or none). */
export function sliceMatrix(c: CorpusSummary): { domain: string; cells: (Slice | null)[] }[] {
  const at = new Map(c.slices.filter((s) => !s.other).map((s) => [`${s.domain}|${s.framework}`, s]));
  return c.domains.map((domain) => ({ domain, cells: c.frameworks.map((f) => at.get(`${domain}|${f}`) ?? null) }));
}

export const otherSlices = (c: CorpusSummary) => c.slices.filter((s) => s.other);

export interface AxisItem {
  name: string;
  slices: number;
  kept: number; // repositories kept, summed over its slices (a repo in two slices counts twice)
  thin: number;
}

/** Every domain, framework or other topic with its slices: what the "Domains and frameworks" sheet lists. */
export function axisItems(c: CorpusSummary, axis: Axis): AxisItem[] {
  const names = axis === "domain" ? c.domains : axis === "framework" ? c.frameworks : otherSlices(c).map((s) => s.framework);
  return names.map((name) => {
    const ss = c.slices.filter((s) => (axis === "topic" ? s.other && s.framework === name : !s.other && s[axis] === name));
    return { name, slices: ss.length, kept: ss.reduce((n, s) => n + s.kept, 0), thin: ss.filter((s) => s.thin && s.status === "active").length };
  });
}

/** What the Discover sheet targets: a domain (or "other"), a framework (or topic), or both; "" means all. */
export function matchSlices(c: CorpusSummary, domain: string, framework: string): Slice[] {
  return c.slices.filter(
    (s) =>
      (domain === "" || (domain === OTHER ? s.other : !s.other && s.domain === domain)) &&
      (framework === "" || s.framework === framework),
  );
}

export const OTHER = "other";

// ---- pipeline ---------------------------------------------------------------------------------
export interface Run {
  id: number;
  kind: "discover" | "refetch" | "build";
  label: string;
  status: RunStatus;
  startedAt: Date;
  finishedAt: Date | null;
  counts: Partial<Record<JobStatus, number>>;
  total: number;
  finished: number;
}

export interface Job {
  id: number;
  runId: number | null;
  type: JobType;
  target: string;
  status: JobStatus;
  attempts: number;
  error: string | null;
  result: Record<string, unknown>;
  updatedAt: Date | null;
}

export interface WorkerStatus {
  name: string;
  online: boolean;
  seenAt: Date;
  job: { id: number; type: JobType; target: string } | null;
  quota: { search?: number | null; core?: number | null };
}

export interface PipelineSummary {
  worker: WorkerStatus | null;
  counts: Partial<Record<JobStatus, number>>;
  runs: Run[];
}

export interface JobQuery {
  status: JobStatus | null;
  runId: number | null;
  offset: number;
  limit: number;
}

export const MAX_ATTEMPTS = 3;

export const runProgress = (r: Run) => (r.total ? r.finished / r.total : 0);

/** What a job's result says, in a few words. */
export function jobSummary(j: Job): string {
  const r = j.result as Record<string, number | string | boolean | undefined>;
  if (j.status !== "done") return "";
  if (j.type === "discover") {
    if (r.skipped) return String(r.skipped);
    return `${r.found ?? 0} found · ${r.queued ?? 0} to fetch · ${r.linked ?? 0} linked`;
  }
  if (j.type === "fetch") {
    if (r.status === "dropped") return `dropped: ${r.reason}`;
    if (r.status === "gone") return "gone from GitHub";
    return r.changed ? "added or changed" : "no change";
  }
  return r.passed ? `${r.repos} repos · passed` : `${r.repos} repos · failed checks`;
}

// ---- release ----------------------------------------------------------------------------------
export interface Check {
  name: string;
  ok: boolean;
  detail: string;
}

export interface Version {
  name: string;
  status: VersionStatus;
  corpusCount: number | null;
  methods: string[];
  builtAt: Date | null;
  buildSeconds: number | null;
  passed: boolean | null;
  checks: Check[];
  note: string | null;
  agreement: { with: string; top10: number | null } | null; // top-10 overlap with the version that was live
  publishedAt: Date | null;
  error: string | null;
}

export interface Snapshot {
  id: string;
  createdAt: Date;
  repoCount: number;
  sliceCount: number;
  indexVersion: string | null;
  size: number;
  note: string;
  downloadUrl: string;
}

export interface ReleaseSummary {
  active: string | null;
  pending: { added: number; updated: number; removed: number };
  versions: Version[];
  snapshots: Snapshot[];
}

/** Publish a new ready version, roll back to one that was live before, or nothing. */
export function versionAction(v: Version): "publish" | "rollback" | null {
  if (v.status !== "ready") return null;
  return v.publishedAt ? "rollback" : "publish";
}

export const pendingTotal = (p: ReleaseSummary["pending"]) => p.added + p.updated + p.removed;
