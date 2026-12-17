"""Admin services: what the three screens can see and do. No SQL, HTTP or files: only the ports and the domain.

  CorpusService     slices and repositories (add or pause a slice, start discovery, exclude or refetch a repo)
  PipelineService   the worker, runs and jobs (retry, cancel)
  ReleaseService    index versions (build, publish, roll back) and snapshots
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from pathlib import Path

from . import domain as d
from .db import utcnow
from .ports import Corpus, IndexFiles, Queue, Releases, SnapshotFiles, State


class NotFound(Exception):
    pass


class Conflict(Exception):
    pass


class Invalid(Exception):
    pass


WORKER_KEY = "worker"
WORKER_ONLINE = timedelta(seconds=45)      # the worker writes its heartbeat every few seconds


# ---- corpus ------------------------------------------------------------------------------------------
class CorpusService:
    def __init__(self, corpus: Corpus, queue: Queue):
        self.corpus, self.queue = corpus, queue

    def overview(self) -> dict:
        slices = self.corpus.slices()
        grid = [s for s in slices if not s.is_other]
        domains = sorted({s.domain for s in grid}, key=lambda x: [s.domain for s in grid].index(x))
        frameworks = sorted({s.framework for s in grid}, key=lambda x: [s.framework for s in grid].index(x))
        return {"counts": self.corpus.counts(), "slices": slices, "domains": domains, "frameworks": frameworks,
                "thin": sum(s.thin for s in slices if s.status == "active"),
                "paused": sum(s.status == "paused" for s in slices)}

    def add_slice(self, domain: str, framework: str, min_stars: int, quota: int, discover: bool) -> tuple[d.Slice, int | None]:
        domain, framework = d.norm(domain), d.norm(framework)
        if not framework:
            raise Invalid("Name a framework (or, for an other slice, a topic).")
        if not domain:
            raise Invalid("Name a domain, or use “other” for an unrelated topic.")
        if min_stars < 0 or not 1 <= quota <= 1000:
            raise Invalid("Stars must be 0 or more and the quota between 1 and 1,000.")
        if self.corpus.find_slice(domain, framework):
            raise Conflict(f"{domain} × {framework} already exists.")
        s = self.corpus.add_slice(domain, framework, min_stars, quota)
        return s, self.discover([s.id]) if discover else None

    def update_slice(self, slice_id: int, quota: int | None, min_stars: int | None, status: str | None) -> d.Slice:
        if self.corpus.slice(slice_id) is None:
            raise NotFound(f"No slice {slice_id}.")
        fields = {k: v for k, v in {"quota": quota, "min_stars": min_stars, "status": status}.items() if v is not None}
        if "quota" in fields and not 1 <= fields["quota"] <= 1000:
            raise Invalid("The quota must be between 1 and 1,000.")
        if "min_stars" in fields and fields["min_stars"] < 0:
            raise Invalid("Stars must be 0 or more.")
        return self.corpus.update_slice(slice_id, **fields)

    def add_axis(self, axis: d.Axis, name: str, min_stars: int, quota: int, discover: bool) -> tuple[list[d.Slice], int | None]:
        """A new domain (a grid row: one slice per framework), framework (a column: one per domain) or other
        topic (one slice). Returns the slices made and the discovery run, if started."""
        name = d.norm(name)
        if not name:
            raise Invalid("The name can't be empty.")
        if axis == "domain" and name == d.OTHER:
            raise Invalid("“other” is kept for unrelated topics.")
        if min_stars < 0 or not 1 <= quota <= 1000:
            raise Invalid("Stars must be 0 or more and the quota between 1 and 1,000.")
        grid = [s for s in self.corpus.slices() if not s.is_other]
        if axis == "topic":
            pairs = [(d.OTHER, name)]
        elif axis == "domain":
            pairs = [(name, f) for f in dict.fromkeys(s.framework for s in grid)]
        else:
            pairs = [(dom, name) for dom in dict.fromkeys(s.domain for s in grid)]
        if not pairs:
            raise Invalid(f"Add a {'framework' if axis == 'domain' else 'domain'} first: the grid is empty.")
        if any(self.corpus.find_slice(dom, fw) for dom, fw in pairs):
            raise Conflict(f"{name} already exists.")
        made = [self.corpus.add_slice(dom, fw, min_stars, quota) for dom, fw in pairs]
        return made, self.discover([s.id for s in made]) if discover else None

    def _axis(self, axis: d.Axis, name: str) -> list[d.Slice]:
        hits = [s for s in self.corpus.slices() if d.on_axis(s, axis, name)]
        if not hits:
            raise NotFound(f"No {axis} called {name}.")
        return hits

    def rename_axis(self, axis: d.Axis, name: str, new: str) -> int:
        """Rename a domain, framework or other topic in every slice that uses it. Returns the slices changed."""
        new = d.norm(new)
        if not new:
            raise Invalid("The name can't be empty.")
        if axis == "domain" and new == d.OTHER:
            raise Invalid("“other” is kept for unrelated topics.")
        hits = self._axis(axis, d.norm(name))
        if new == d.norm(name):
            return 0
        taken = {(s.domain, s.framework) for s in self.corpus.slices()} - {(s.domain, s.framework) for s in hits}
        renames = {s.id: d.renamed(s, axis, new) for s in hits}
        if clash := next((r for r in renames.values() if r in taken), None):
            raise Conflict(f"{clash[0]} × {clash[1]} already exists.")
        self.corpus.rename_slices(renames)
        return len(renames)

    def delete_axis(self, axis: d.Axis, name: str) -> tuple[int, int]:
        """Delete every slice that uses it. Returns (slices deleted, repositories dropped with them)."""
        hits = self._axis(axis, d.norm(name))
        return len(hits), self.corpus.delete_slices([s.id for s in hits])

    def discover(self, slice_ids: list[int] | None) -> int:
        """One run with a discovery job per slice (every active slice when none are named)."""
        chosen = [s for s in self.corpus.slices() if s.status == "active" and (slice_ids is None or s.id in slice_ids)]
        chosen = [s for s in chosen if not self.queue.has_open("discover", s.name)]
        if not chosen:
            raise Conflict("Nothing to discover: the slice is paused or already queued.")
        label = chosen[0].name if len(chosen) == 1 else f"{len(chosen)} slices"
        run = self.queue.start_run("discover", f"Discover {label}")
        self.queue.enqueue(run, [{"type": "discover", "target": s.name, "payload": {"slice_id": s.id}, "priority": 1}
                                 for s in chosen])
        return run

    def repo(self, full_name: str) -> d.RepoDetail:
        found = self.corpus.repo_detail(full_name)
        if found is None:
            raise NotFound(f"No repository called {full_name}.")
        return found

    def repos(self, q: str, status: str | None, slice_id: int | None, offset: int, limit: int):
        return self.corpus.repos(q, status, slice_id, offset, limit)

    def set_excluded(self, full_name: str, excluded: bool) -> d.Repo:
        repo = self.corpus.repo(full_name)
        if repo is None:
            raise NotFound(f"No repository {full_name}.")
        if excluded or repo.status == "excluded":
            self.corpus.set_status(full_name, "excluded" if excluded else "ok")
        return self.corpus.repo(full_name)  # type: ignore[return-value]

    def refetch(self, full_name: str) -> int:
        if self.corpus.repo(full_name) is None:
            raise NotFound(f"No repository {full_name}.")
        if self.queue.has_open("fetch", full_name):
            raise Conflict(f"{full_name} is already queued.")
        run = self.queue.start_run("refetch", f"Refetch {full_name}")
        self.queue.enqueue(run, [{"type": "fetch", "target": full_name, "payload": {"refresh": True}, "priority": 2}])
        return run


# ---- pipeline ----------------------------------------------------------------------------------------
class PipelineService:
    def __init__(self, queue: Queue, state: State):
        self.queue, self.state = queue, state

    def status(self) -> dict:
        beat = self.state.get(WORKER_KEY)
        worker = None
        if beat is not None:
            value, at = beat
            worker = {**value, "seen_at": at, "online": utcnow() - at < WORKER_ONLINE}
        return {"worker": worker, "counts": self.queue.job_counts()}

    def runs(self, limit: int = 15) -> list[d.Run]:
        return self.queue.runs(limit)

    def jobs(self, status: str | None, run_id: int | None, offset: int, limit: int):
        return self.queue.jobs(status, run_id, offset, limit)

    def retry(self, job_id: int) -> None:
        if not self.queue.retry(job_id):
            raise Conflict("Only a failed or cancelled job can be retried.")

    def cancel(self, job_id: int) -> None:
        if not self.queue.cancel(job_id):
            raise Conflict("Only a pending job can be cancelled.")

    def cancel_run(self, run_id: int) -> int:
        return self.queue.cancel_run(run_id)


# ---- release -----------------------------------------------------------------------------------------
class ReleaseService:
    def __init__(self, corpus: Corpus, queue: Queue, releases: Releases, indexes: IndexFiles,
                 snaps: SnapshotFiles, ranking: dict, preprocessing: dict,
                 on_publish: Callable[[str], None] = lambda name: None):
        self.corpus, self.queue, self.releases, self.indexes, self.snaps = corpus, queue, releases, indexes, snaps
        self.ranking, self.preprocessing, self.on_publish = ranking, preprocessing, on_publish

    def overview(self) -> dict:
        versions = self.releases.versions()
        active = next((v for v in versions if v.status == "active"), None)
        return {"versions": versions, "active": active.name if active else None,
                "pending": self.corpus.changed_since(active.built_at if active else None),
                "snapshots": self.releases.snapshots()}

    def build(self, semantic: bool) -> tuple[d.Version, int]:
        if any(v.status in ("queued", "building") for v in self.releases.versions()):
            raise Conflict("A version is already being built.")
        v = self.releases.new_version(semantic, self.ranking)
        run = self.queue.start_run("build", f"Build index {v.name}")
        self.queue.enqueue(run, [{"type": "build", "target": v.name, "payload": {"semantic": semantic}, "priority": 0}])
        return v, run

    def publish(self, name: str) -> d.Version:
        """Point search at a ready version: a new one, or an older one (a rollback). The old one stays ready."""
        v = self.releases.version(name)
        if v is None:
            raise NotFound(f"No index version {name}.")
        if not d.can_publish(v):
            raise Conflict(f"{name} is {v.status}: only a ready version can go live.")
        self.indexes.set_active(name)
        self.releases.activate(name)
        self.on_publish(name)
        return self.releases.version(name)  # type: ignore[return-value]

    def snapshot(self, note: str, include_indexes: bool) -> d.Snapshot:
        snap_id = self.releases.next_snapshot_id()
        corpus = self.corpus.export()
        slices = [{"domain": s.domain, "framework": s.framework, "min_stars": s.min_stars, "quota": s.quota,
                   "status": s.status, "kept": s.kept} for s in self.corpus.slices()]
        active = self.indexes.active()
        meta = {"id": snap_id, "created_at": utcnow(), "repositories": len(corpus), "slices": len(slices),
                "preprocessing": self.preprocessing, "ranking": self.ranking, "index_version": active, "note": note}
        index_dir = self.indexes.path(active) if include_indexes and active else None
        size = self.snaps.write(snap_id, corpus, slices, meta, index_dir)
        snap = d.Snapshot(id=snap_id, created_at=meta["created_at"], repo_count=len(corpus), slice_count=len(slices),
                          index_version=active, size=size, note=note.strip()[:300])
        self.releases.add_snapshot(snap)
        return snap

    def snapshot_file(self, snap_id: str) -> Path:
        path = self.snaps.path(snap_id)
        if snap_id not in {s.id for s in self.releases.snapshots()} or not path.exists():
            raise NotFound(f"No snapshot {snap_id}.")
        return path
