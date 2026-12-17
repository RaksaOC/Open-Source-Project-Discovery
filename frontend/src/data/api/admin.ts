/* The admin adapter: FastAPI's /api/admin/* (backend/app/admin/api.py), reached through Next's /api rewrite.
   The DTO types mirror the backend's response models; the mappers turn them into src/domain/admin.ts. */
import type {
  Check, CorpusSummary, Job, JobStatus, Page, PipelineSummary, ReleaseSummary, Repo, RepoDetail, Run, Slice, Snapshot, Version,
} from "@/domain/admin";
import type { AdminServices } from "@/services/ports";
import { linkView, relatedView, type LinkDto, type RelatedDto } from ".";
import { get, send } from "./http";

// ---- what the API sends ---------------------------------------------------------------------
type Iso = string;
interface SliceDto {
  id: number; domain: string; framework: string; name: string; other: boolean; min_stars: number; quota: number;
  status: Slice["status"]; github_total: number | null; kept: number; thin: boolean; last_discovered_at: Iso | null; search_query: string;
}
interface CorpusDto {
  repos: number; excluded: number; dropped: number; multi_slice: number; thin: number; paused: number;
  domains: string[]; frameworks: string[]; slices: SliceDto[];
}
interface RepoDto {
  full_name: string; status: Repo["status"]; stars: number; language: string; description: string; pushed_at: string;
  last_fetched_at: Iso | null; updated_at: Iso | null; slices: string[]; drop_reason: string | null;
}
interface RepoDetailDto extends RepoDto {
  url: string; forks: number; license: string; topics: string[]; technologies: string[]; links: LinkDto | null; related: RelatedDto[];
}
interface PageDto<T> { total: number; offset: number; items: T[] }
interface RunDto {
  id: number; kind: Run["kind"]; label: string; status: Run["status"]; started_at: Iso; finished_at: Iso | null;
  counts: Partial<Record<JobStatus, number>>; total: number; finished: number;
}
interface JobDto {
  id: number; run_id: number | null; type: Job["type"]; target: string; status: JobStatus; attempts: number;
  error: string | null; result: Record<string, unknown>; updated_at: Iso | null;
}
interface WorkerDto { name: string; online: boolean; seen_at: Iso; job: { id: number; type: Job["type"]; target: string } | null; quota: Record<string, number | null> }
interface PipelineDto { worker: WorkerDto | null; counts: Partial<Record<JobStatus, number>>; runs: RunDto[] }
interface VersionDto {
  name: string; status: Version["status"]; corpus_count: number | null; methods: string[]; built_at: Iso | null;
  build_seconds: number | null; published_at: Iso | null; error: string | null;
  validation: { passed?: boolean; checks?: Check[]; note?: string; agreement?: { with: string; top10: number | null } };
}
interface SnapshotDto { id: string; created_at: Iso; repo_count: number; slice_count: number; index_version: string | null; size: number; note: string }
interface ReleaseDto { active: string | null; pending: ReleaseSummary["pending"]; versions: VersionDto[]; snapshots: SnapshotDto[] }
interface StartedDto { run_id: number }
interface AxisChangeDto { slices: number; dropped: number }

// ---- mappers --------------------------------------------------------------------------------
const date = (s: Iso) => new Date(s);
const maybeDate = (s: Iso | null) => (s ? new Date(s) : null);

const slice = (s: SliceDto): Slice => ({
  id: s.id, domain: s.domain, framework: s.framework, name: s.name, other: s.other, minStars: s.min_stars, quota: s.quota,
  status: s.status, githubTotal: s.github_total, kept: s.kept, thin: s.thin, lastDiscoveredAt: maybeDate(s.last_discovered_at),
  searchQuery: s.search_query,
});

const repo = (r: RepoDto): Repo => ({
  fullName: r.full_name, status: r.status, stars: r.stars, language: r.language, description: r.description === "not specified" ? "" : r.description,
  pushedAt: r.pushed_at, lastFetchedAt: maybeDate(r.last_fetched_at), updatedAt: maybeDate(r.updated_at), slices: r.slices, dropReason: r.drop_reason,
});

const repoDetail = (r: RepoDetailDto): RepoDetail => ({
  ...repo(r), url: r.url, forks: r.forks, license: r.license, topics: r.topics, technologies: r.technologies,
  links: linkView(r.links), related: r.related.map(relatedView),
});

const run = (r: RunDto): Run => ({
  id: r.id, kind: r.kind, label: r.label, status: r.status, startedAt: date(r.started_at), finishedAt: maybeDate(r.finished_at),
  counts: r.counts, total: r.total, finished: r.finished,
});

const job = (j: JobDto): Job => ({
  id: j.id, runId: j.run_id, type: j.type, target: j.target, status: j.status, attempts: j.attempts, error: j.error,
  result: j.result, updatedAt: maybeDate(j.updated_at),
});

const version = (v: VersionDto): Version => ({
  name: v.name, status: v.status, corpusCount: v.corpus_count, methods: v.methods, builtAt: maybeDate(v.built_at),
  buildSeconds: v.build_seconds, passed: v.validation.passed ?? null, checks: v.validation.checks ?? [],
  note: v.validation.note ?? null, agreement: v.validation.agreement ?? null, publishedAt: maybeDate(v.published_at), error: v.error,
});

const snapshot = (s: SnapshotDto): Snapshot => ({
  id: s.id, createdAt: date(s.created_at), repoCount: s.repo_count, sliceCount: s.slice_count, indexVersion: s.index_version,
  size: s.size, note: s.note, downloadUrl: `/api/admin/snapshots/${encodeURIComponent(s.id)}/download`,
});

const page = <A, B>(p: PageDto<A>, f: (a: A) => B): Page<B> => ({ total: p.total, offset: p.offset, items: p.items.map(f) });
const repoPath = (fullName: string) => `/admin/repos/${fullName.split("/").map(encodeURIComponent).join("/")}`;

// ---- the services ---------------------------------------------------------------------------
export function createAdminServices(): AdminServices {
  return {
    corpus: {
      async summary(): Promise<CorpusSummary> {
        const c = await get<CorpusDto>("/admin/corpus");
        return { repos: c.repos, excluded: c.excluded, dropped: c.dropped, multiSlice: c.multi_slice, thin: c.thin, paused: c.paused,
          domains: c.domains, frameworks: c.frameworks, slices: c.slices.map(slice) };
      },
      addSlice: async (s) => slice(await send<SliceDto>("POST", "/admin/slices",
        { domain: s.domain, framework: s.framework, min_stars: s.minStars, quota: s.quota, discover: s.discover })),
      updateSlice: async (id, p) => slice(await send<SliceDto>("PATCH", `/admin/slices/${id}`,
        { quota: p.quota, min_stars: p.minStars, status: p.status })),
      async addAxis(a) {
        const r = await send<{ slices: SliceDto[]; run_id: number | null }>("POST", "/admin/axes",
          { axis: a.axis, name: a.name, min_stars: a.minStars, quota: a.quota, discover: a.discover });
        return { slices: r.slices.map(slice), runId: r.run_id };
      },
      renameAxis: async (axis, name, newName) =>
        (await send<AxisChangeDto>("PATCH", `/admin/axes/${axis}/${encodeURIComponent(name)}`, { name: newName })).slices,
      deleteAxis: (axis, name) => send<AxisChangeDto>("DELETE", `/admin/axes/${axis}/${encodeURIComponent(name)}`),
      discover: async (ids) => (await send<StartedDto>("POST", "/admin/discover", { slice_ids: ids })).run_id,
      repos: async (q, opts) => page(await get<PageDto<RepoDto>>("/admin/repos",
        { q: q.q, status: q.status, slice_id: q.sliceId, offset: q.offset, limit: q.limit }, opts?.signal), repo),
      repo: async (name, opts) => repoDetail(await get<RepoDetailDto>(repoPath(name), undefined, opts?.signal)),
      setExcluded: async (name, excluded) => repo(await send<RepoDto>("PATCH", repoPath(name), { excluded })),
      refetch: async (name) => (await send<StartedDto>("POST", `${repoPath(name)}/refetch`)).run_id,
    },
    pipeline: {
      async summary(): Promise<PipelineSummary> {
        const p = await get<PipelineDto>("/admin/pipeline");
        const w = p.worker;
        return { counts: p.counts, runs: p.runs.map(run),
          worker: w && { name: w.name, online: w.online, seenAt: date(w.seen_at), job: w.job, quota: w.quota } };
      },
      jobs: async (q, opts) => page(await get<PageDto<JobDto>>("/admin/jobs",
        { status: q.status, run_id: q.runId, offset: q.offset, limit: q.limit }, opts?.signal), job),
      retry: (id) => send<void>("POST", `/admin/jobs/${id}/retry`),
      cancel: (id) => send<void>("POST", `/admin/jobs/${id}/cancel`),
      cancelRun: (id) => send<void>("POST", `/admin/runs/${id}/cancel`),
    },
    release: {
      async summary(): Promise<ReleaseSummary> {
        const r = await get<ReleaseDto>("/admin/release");
        return { active: r.active, pending: r.pending, versions: r.versions.map(version), snapshots: r.snapshots.map(snapshot) };
      },
      build: async (semantic) => (await send<StartedDto>("POST", "/admin/versions", { semantic })).run_id,
      publish: async (name) => version(await send<VersionDto>("POST", `/admin/versions/${encodeURIComponent(name)}/publish`)),
      snapshot: async (note, includeIndexes) => snapshot(await send<SnapshotDto>("POST", "/admin/snapshots", { note, include_indexes: includeIndexes })),
    },
  };
}
