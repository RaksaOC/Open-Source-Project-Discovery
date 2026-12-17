"""Admin HTTP layer: /api/admin/*. Routes, request and response shapes, status codes. All work is in services.py.

No login yet: run it locally only. The frontend's DTOs (src/data/api/admin.ts) mirror the response models here.
"""
from __future__ import annotations

from datetime import datetime
from functools import lru_cache
from typing import Annotated, Generic, Literal, TypeVar

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.domain import LinkInfo, RelatedRepo

from . import domain as d
from .services import Conflict, CorpusService, Invalid, NotFound, PipelineService, ReleaseService

router = APIRouter(prefix="/api/admin", tags=["admin"])


# ---- response shapes ---------------------------------------------------------------------------------
class SliceOut(BaseModel):
    id: int
    domain: str
    framework: str
    name: str
    other: bool
    min_stars: int
    quota: int
    status: str
    github_total: int | None
    kept: int
    thin: bool
    last_discovered_at: datetime | None
    search_query: str                   # the GitHub search discovery runs for this slice


class CorpusOut(BaseModel):
    repos: int
    excluded: int
    dropped: int
    multi_slice: int
    thin: int
    paused: int
    domains: list[str]
    frameworks: list[str]
    slices: list[SliceOut]


class RepoOut(BaseModel):
    full_name: str
    status: str
    stars: int
    language: str
    description: str
    pushed_at: str
    last_fetched_at: datetime | None
    updated_at: datetime | None
    slices: list[str]
    drop_reason: str | None


class RepoDetailOut(RepoOut):
    url: str
    forks: int
    license: str
    topics: list[str]
    technologies: list[str]
    links: LinkInfo | None              # from the live index; none when no README link touches it
    related: list[RelatedRepo]


T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    total: int
    offset: int
    items: list[T]


class RunOut(BaseModel):
    id: int
    kind: str
    label: str
    status: str
    started_at: datetime
    finished_at: datetime | None
    counts: dict[str, int]
    total: int
    finished: int


class JobOut(BaseModel):
    id: int
    run_id: int | None
    type: str
    target: str
    status: str
    attempts: int
    error: str | None
    result: dict
    updated_at: datetime | None


class WorkerOut(BaseModel):
    name: str
    online: bool
    seen_at: datetime
    job: dict | None
    quota: dict


class PipelineOut(BaseModel):
    worker: WorkerOut | None
    counts: dict[str, int]
    runs: list[RunOut]


class VersionOut(BaseModel):
    name: str
    status: str
    corpus_count: int | None
    methods: list[str]
    built_at: datetime | None
    build_seconds: float | None
    validation: dict
    published_at: datetime | None
    error: str | None


class SnapshotOut(BaseModel):
    id: str
    created_at: datetime
    repo_count: int
    slice_count: int
    index_version: str | None
    size: int
    note: str


class ReleaseOut(BaseModel):
    active: str | None
    pending: dict[str, int]          # repositories added / updated / removed since the active version was built
    versions: list[VersionOut]
    snapshots: list[SnapshotOut]


class Started(BaseModel):
    run_id: int


# ---- request shapes ----------------------------------------------------------------------------------
class NewSlice(BaseModel):
    domain: str = Field(max_length=120)
    framework: str = Field(max_length=120)
    min_stars: int = 5
    quota: int = 50
    discover: bool = True


class SlicePatch(BaseModel):
    quota: int | None = None
    min_stars: int | None = None
    status: Literal["active", "paused"] | None = None


class Discover(BaseModel):
    slice_ids: list[int] | None = None    # none: every active slice


class NewAxis(BaseModel):
    axis: d.Axis
    name: str = Field(max_length=120)
    min_stars: int = 5
    quota: int = 50                   # per slice
    discover: bool = True


class AxisAdded(BaseModel):
    slices: list[SliceOut]
    run_id: int | None


class AxisPatch(BaseModel):
    name: str = Field(max_length=120)


class AxisChange(BaseModel):
    slices: int                       # slices renamed or deleted
    dropped: int = 0                  # repositories that left the corpus with them (delete only)


class RepoPatch(BaseModel):
    excluded: bool


class Build(BaseModel):
    semantic: bool = True


class NewSnapshot(BaseModel):
    note: str = Field(default="", max_length=300)
    include_indexes: bool = False


# ---- mapping -----------------------------------------------------------------------------------------
@lru_cache(maxsize=1)
def _search_in() -> list[str]:
    """Where discovery searches on GitHub (collection.search_in), so the admin can open the same search."""
    from discovery.config import load_config
    return load_config().get("collection", {}).get("search_in", ["name", "description", "topics", "readme"])


def slice_out(s: d.Slice) -> SliceOut:
    return SliceOut(id=s.id, domain=s.domain, framework=s.framework, name=s.name, other=s.is_other,
                    min_stars=s.min_stars, quota=s.quota, status=s.status, github_total=s.github_total, kept=s.kept,
                    thin=s.thin, last_discovered_at=s.last_discovered_at, search_query=d.search_query(s, _search_in()))


def run_out(r: d.Run) -> RunOut:
    return RunOut(id=r.id, kind=r.kind, label=r.label, status=r.status, started_at=r.started_at,
                  finished_at=r.finished_at, counts=r.counts, total=r.total, finished=r.finished_jobs)


def job_out(j: d.Job) -> JobOut:
    return JobOut(id=j.id, run_id=j.run_id, type=j.type, target=j.target, status=j.status, attempts=j.attempts,
                  error=j.error, result=j.result, updated_at=j.updated_at)


# ---- dependencies and errors -------------------------------------------------------------------------
def _admin(request: Request):
    admin = getattr(request.app.state, "admin", None)
    if admin is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "The admin needs a database: set DATABASE_URL, run `python -m app.admin migrate`, restart.")
    return admin


def corpus_svc(request: Request) -> CorpusService:
    return _admin(request).corpus


def pipeline_svc(request: Request) -> PipelineService:
    return _admin(request).pipeline


def release_svc(request: Request) -> ReleaseService:
    return _admin(request).release


def _http(e: Exception) -> HTTPException:
    code = {NotFound: 404, Conflict: 409, Invalid: 422}[type(e)]
    return HTTPException(code, str(e))


CorpusDep = Annotated[CorpusService, Depends(corpus_svc)]
PipelineDep = Annotated[PipelineService, Depends(pipeline_svc)]
ReleaseDep = Annotated[ReleaseService, Depends(release_svc)]


# ---- corpus ------------------------------------------------------------------------------------------
@router.get("/corpus")
def corpus(svc: CorpusDep) -> CorpusOut:
    o = svc.overview()
    c = o["counts"]
    return CorpusOut(repos=c["ok"], excluded=c["excluded"], dropped=c["dropped"], multi_slice=c["multi_slice"],
                     thin=o["thin"], paused=o["paused"], domains=o["domains"], frameworks=o["frameworks"],
                     slices=[slice_out(s) for s in o["slices"]])


@router.post("/slices", status_code=201)
def add_slice(svc: CorpusDep, body: NewSlice) -> SliceOut:
    try:
        s, _ = svc.add_slice(body.domain, body.framework, body.min_stars, body.quota, body.discover)
    except (Invalid, Conflict) as e:
        raise _http(e)
    return slice_out(s)


@router.patch("/slices/{slice_id}")
def update_slice(svc: CorpusDep, slice_id: int, body: SlicePatch) -> SliceOut:
    try:
        return slice_out(svc.update_slice(slice_id, body.quota, body.min_stars, body.status))
    except (NotFound, Invalid) as e:
        raise _http(e)


@router.post("/axes", status_code=201)
def add_axis(svc: CorpusDep, body: NewAxis) -> AxisAdded:
    """A new domain (a slice per framework), framework (a slice per domain) or other topic (one slice)."""
    try:
        made, run = svc.add_axis(body.axis, body.name, body.min_stars, body.quota, body.discover)
    except (Invalid, Conflict) as e:
        raise _http(e)
    return AxisAdded(slices=[slice_out(s) for s in made], run_id=run)


@router.patch("/axes/{axis}/{name}")
def rename_axis(svc: CorpusDep, axis: d.Axis, name: str, body: AxisPatch) -> AxisChange:
    """Rename a domain, framework or other topic everywhere it is used."""
    try:
        return AxisChange(slices=svc.rename_axis(axis, name, body.name))
    except (NotFound, Invalid, Conflict) as e:
        raise _http(e)


@router.delete("/axes/{axis}/{name}")
def delete_axis(svc: CorpusDep, axis: d.Axis, name: str) -> AxisChange:
    """Delete every slice of a domain, framework or other topic."""
    try:
        n, dropped = svc.delete_axis(axis, name)
    except NotFound as e:
        raise _http(e)
    return AxisChange(slices=n, dropped=dropped)


@router.post("/discover", status_code=202)
def discover(svc: CorpusDep, body: Discover) -> Started:
    try:
        return Started(run_id=svc.discover(body.slice_ids))
    except Conflict as e:
        raise _http(e)


@router.get("/repos")
def repos(svc: CorpusDep, q: str = "", status_: Annotated[d.RepoStatus | None, Query(alias="status")] = None,
          slice_id: int | None = None, offset: Annotated[int, Query(ge=0)] = 0,
          limit: Annotated[int, Query(ge=1, le=100)] = 25) -> Page[RepoOut]:
    total, items = svc.repos(q, status_, slice_id, offset, limit)
    return Page(total=total, offset=offset, items=[RepoOut(**r.__dict__) for r in items])


@router.get("/repos/{owner}/{name}")
def repo(request: Request, svc: CorpusDep, owner: str, name: str) -> RepoDetailOut:
    try:
        x = svc.repo(f"{owner}/{name}")
    except NotFound as e:
        raise _http(e)
    graph = request.app.state.links
    return RepoDetailOut(**x.repo.__dict__, url=x.url, forks=x.forks, license=x.license, topics=x.topics,
                         technologies=x.technologies, links=graph.info(x.repo.full_name),
                         related=graph.related(x.repo.full_name))


@router.patch("/repos/{owner}/{name}")
def update_repo(svc: CorpusDep, owner: str, name: str, body: RepoPatch) -> RepoOut:
    try:
        return RepoOut(**svc.set_excluded(f"{owner}/{name}", body.excluded).__dict__)
    except NotFound as e:
        raise _http(e)


@router.post("/repos/{owner}/{name}/refetch", status_code=202)
def refetch(svc: CorpusDep, owner: str, name: str) -> Started:
    try:
        return Started(run_id=svc.refetch(f"{owner}/{name}"))
    except (NotFound, Conflict) as e:
        raise _http(e)


# ---- pipeline ----------------------------------------------------------------------------------------
@router.get("/pipeline")
def pipeline(svc: PipelineDep) -> PipelineOut:
    st = svc.status()
    return PipelineOut(worker=WorkerOut(**st["worker"]) if st["worker"] else None, counts=st["counts"],
                       runs=[run_out(r) for r in svc.runs()])


@router.get("/jobs")
def jobs(svc: PipelineDep, status_: Annotated[d.JobStatus | None, Query(alias="status")] = None,
         run_id: int | None = None, offset: Annotated[int, Query(ge=0)] = 0,
         limit: Annotated[int, Query(ge=1, le=100)] = 25) -> Page[JobOut]:
    total, items = svc.jobs(status_, run_id, offset, limit)
    return Page(total=total, offset=offset, items=[job_out(j) for j in items])


@router.post("/jobs/{job_id}/retry", status_code=204)
def retry(svc: PipelineDep, job_id: int) -> None:
    try:
        svc.retry(job_id)
    except Conflict as e:
        raise _http(e)


@router.post("/jobs/{job_id}/cancel", status_code=204)
def cancel(svc: PipelineDep, job_id: int) -> None:
    try:
        svc.cancel(job_id)
    except Conflict as e:
        raise _http(e)


@router.post("/runs/{run_id}/cancel", status_code=204)
def cancel_run(svc: PipelineDep, run_id: int) -> None:
    svc.cancel_run(run_id)


# ---- release -----------------------------------------------------------------------------------------
@router.get("/release")
def release(svc: ReleaseDep) -> ReleaseOut:
    o = svc.overview()
    return ReleaseOut(active=o["active"], pending=o["pending"], versions=[VersionOut(**v.__dict__) for v in o["versions"]],
                      snapshots=[SnapshotOut(**s.__dict__) for s in o["snapshots"]])


@router.post("/versions", status_code=202)
def build(svc: ReleaseDep, body: Build) -> Started:
    try:
        _, run = svc.build(body.semantic)
    except Conflict as e:
        raise _http(e)
    return Started(run_id=run)


@router.post("/versions/{name}/publish")
def publish(svc: ReleaseDep, name: str) -> VersionOut:
    try:
        return VersionOut(**svc.publish(name).__dict__)
    except (NotFound, Conflict) as e:
        raise _http(e)


@router.post("/snapshots", status_code=201)
def snapshot(svc: ReleaseDep, body: NewSnapshot) -> SnapshotOut:
    return SnapshotOut(**svc.snapshot(body.note, body.include_indexes).__dict__)


@router.get("/snapshots/{snap_id}/download")
def download(svc: ReleaseDep, snap_id: str) -> FileResponse:
    try:
        path = svc.snapshot_file(snap_id)
    except NotFound as e:
        raise _http(e)
    return FileResponse(path, media_type="application/zip", filename=path.name)
