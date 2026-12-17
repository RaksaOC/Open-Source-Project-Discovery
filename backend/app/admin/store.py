"""SQL adapters for the Corpus, Queue, Releases and State ports (PostgreSQL in Docker, SQLite in tests).

The only code that writes SQL. Each method is one short transaction and returns domain objects.
"""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime

import pandas as pd
from sqlalchemy import and_, delete, exists, func, insert, or_, select, update
from sqlalchemy.engine import Connection, Engine

from discovery.preprocess.pipeline import CORPUS_COLUMNS

from . import domain as d
from .db import aware, crawl_jobs, crawl_runs, index_versions, kv, readme_links, repositories, repository_slices, slices, snapshots, utcnow

R, S, RS, J, RUN, V = repositories, slices, repository_slices, crawl_jobs, crawl_runs, index_versions
DOC_FIELDS = [c for c in CORPUS_COLUMNS if c not in ("found_by", "selected_by")]


def pg_safe(v):
    """PostgreSQL text can't hold NUL bytes (a few READMEs have them): drop them, in nested values too."""
    if isinstance(v, str):
        return v.replace("\x00", "")
    if isinstance(v, list):
        return [pg_safe(x) for x in v]
    if isinstance(v, dict):
        return {pg_safe(k): pg_safe(x) for k, x in v.items()}
    return v


def _slice_key(domain: str, framework: str) -> str:
    return f"{domain}|{framework}"


# ---- corpus ------------------------------------------------------------------------------------------
class SqlCorpus:
    def __init__(self, engine: Engine):
        self.engine = engine

    # slices ----------------------------------------------------------------------------------------
    def _slice_rows(self, c: Connection, where=None) -> list[d.Slice]:
        kept = (select(RS.c.slice_id, func.count().label("n")).join(R, R.c.id == RS.c.repository_id)
                .where(R.c.status == "ok").group_by(RS.c.slice_id).subquery())
        q = select(S, func.coalesce(kept.c.n, 0).label("kept")).outerjoin(kept, kept.c.slice_id == S.c.id)
        if where is not None:
            q = q.where(where)
        return [d.Slice(id=r.id, domain=r.domain, framework=r.framework, min_stars=r.min_stars, quota=r.quota,
                        status=r.status, github_total=r.github_total, kept=r.kept,
                        last_discovered_at=aware(r.last_discovered_at))
                for r in c.execute(q.order_by(S.c.id))]

    def slices(self) -> list[d.Slice]:
        with self.engine.connect() as c:
            return self._slice_rows(c)

    def slice(self, slice_id: int) -> d.Slice | None:
        with self.engine.connect() as c:
            rows = self._slice_rows(c, S.c.id == slice_id)
        return rows[0] if rows else None

    def find_slice(self, domain: str, framework: str) -> d.Slice | None:
        with self.engine.connect() as c:
            rows = self._slice_rows(c, and_(S.c.domain == domain, S.c.framework == framework))
        return rows[0] if rows else None

    def add_slice(self, domain: str, framework: str, min_stars: int, quota: int) -> d.Slice:
        with self.engine.begin() as c:
            new_id = c.execute(insert(S).values(domain=domain, framework=framework, min_stars=min_stars, quota=quota,
                                                status="active", pieces=[]).returning(S.c.id)).scalar_one()
        return self.slice(new_id)  # type: ignore[return-value]

    def update_slice(self, slice_id: int, **fields) -> d.Slice:
        with self.engine.begin() as c:
            c.execute(update(S).where(S.c.id == slice_id).values(**fields))
        return self.slice(slice_id)  # type: ignore[return-value]

    def record_discovery(self, slice_id: int, github_total: int, pieces: list) -> None:
        self.update_slice(slice_id, github_total=github_total, pieces=pieces, last_discovered_at=utcnow())

    def rename_slices(self, renames: dict[int, tuple[str, str]]) -> None:
        """All in one transaction: the unique (domain, framework) constraint is checked by the service first."""
        with self.engine.begin() as c:
            for sid, (dom, fw) in renames.items():
                c.execute(update(S).where(S.c.id == sid).values(domain=dom, framework=fw))

    def delete_slices(self, slice_ids: list[int]) -> int:
        """Delete the slices (their links go with them). Repositories that no other slice found are dropped, so
        they leave search at the next release; a later discovery may bring them back."""
        if not slice_ids:
            return 0
        now = utcnow()
        with self.engine.begin() as c:
            linked = select(RS.c.repository_id).where(RS.c.slice_id.in_(slice_ids))
            elsewhere = select(RS.c.repository_id).where(RS.c.slice_id.not_in(slice_ids))
            orphans = c.execute(select(R.c.id).where(and_(R.c.id.in_(linked), R.c.id.not_in(elsewhere),
                                                          R.c.status == "ok"))).scalars().all()
            if orphans:
                c.execute(update(R).where(R.c.id.in_(orphans))
                          .values(status="dropped", drop_reason=d.ORPHANED, updated_at=now))
            c.execute(delete(RS).where(RS.c.slice_id.in_(slice_ids)))
            c.execute(delete(S).where(S.c.id.in_(slice_ids)))
        return len(orphans)

    # repositories ----------------------------------------------------------------------------------
    def counts(self) -> dict[str, int]:
        with self.engine.connect() as c:
            by = dict(c.execute(select(R.c.status, func.count()).group_by(R.c.status)).all())
            multi = (select(RS.c.repository_id).join(R, R.c.id == RS.c.repository_id).where(R.c.status == "ok")
                     .group_by(RS.c.repository_id).having(func.count() > 1).subquery())
            n_multi = c.execute(select(func.count()).select_from(multi)).scalar_one()
        return {"ok": by.get("ok", 0), "excluded": by.get("excluded", 0), "dropped": by.get("dropped", 0),
                "multi_slice": n_multi}

    def _names_of(self, c: Connection, repo_ids: list[int]) -> dict[int, list[str]]:
        out: dict[int, list[str]] = defaultdict(list)
        if repo_ids:
            q = (select(RS.c.repository_id, S.c.domain, S.c.framework).join(S, S.c.id == RS.c.slice_id)
                 .where(RS.c.repository_id.in_(repo_ids)).order_by(S.c.id))
            for rid, dom, fw in c.execute(q):
                out[rid].append(fw if dom == d.OTHER else f"{dom} × {fw}")
        return out

    @staticmethod
    def _repo(r, names: list[str]) -> d.Repo:
        return d.Repo(full_name=r.full_name, status=r.status, stars=r.stars, language=r.language,
                      description=r.description, pushed_at=r.pushed_at, last_fetched_at=aware(r.last_fetched_at),
                      updated_at=aware(r.updated_at), slices=names, drop_reason=r.drop_reason)

    def repos(self, q: str, status: str | None, slice_id: int | None, offset: int, limit: int) -> tuple[int, list[d.Repo]]:
        cols = [R.c.id, R.c.full_name, R.c.status, R.c.stars, R.c.language, R.c.description, R.c.pushed_at,
                R.c.last_fetched_at, R.c.updated_at, R.c.drop_reason]
        conds = []
        if q.strip():
            like = f"%{q.strip().lower()}%"
            conds.append(or_(func.lower(R.c.full_name).like(like), func.lower(R.c.description).like(like)))
        if status:
            conds.append(R.c.status == status)
        if slice_id is not None:
            conds.append(exists().where(and_(RS.c.repository_id == R.c.id, RS.c.slice_id == slice_id)))
        where = and_(*conds) if conds else None
        with self.engine.connect() as c:
            total = c.execute(select(func.count()).select_from(R).where(where) if where is not None
                              else select(func.count()).select_from(R)).scalar_one()
            sel = select(*cols)
            if where is not None:
                sel = sel.where(where)
            rows = c.execute(sel.order_by(R.c.stars.desc(), R.c.full_name).offset(offset).limit(limit)).all()
            names = self._names_of(c, [r.id for r in rows])
        return total, [self._repo(r, names.get(r.id, [])) for r in rows]

    def repo(self, full_name: str) -> d.Repo | None:
        with self.engine.connect() as c:
            r = c.execute(select(R).where(R.c.full_name == full_name)).first()
            return None if r is None else self._repo(r, self._names_of(c, [r.id]).get(r.id, []))

    def repo_detail(self, full_name: str) -> d.RepoDetail | None:
        with self.engine.connect() as c:
            r = c.execute(select(R).where(R.c.full_name == full_name)).first()
            if r is None:
                return None
            return d.RepoDetail(repo=self._repo(r, self._names_of(c, [r.id]).get(r.id, [])), url=r.url, forks=r.forks,
                                license=r.license, topics=list(r.topics or []), technologies=list(r.technologies or []))

    def known(self, items: list[tuple[int | None, str]]) -> dict[str, tuple[str, str]]:
        """Which of these search results we already have (by GitHub id, else by name): name -> (status, pushed_at)."""
        if not items:
            return {}
        ids = [i for i, _ in items if i is not None]
        names = [n for _, n in items]
        with self.engine.connect() as c:
            rows = c.execute(select(R.c.github_id, R.c.full_name, R.c.status, R.c.pushed_at, R.c.drop_reason)
                             .where(or_(R.c.github_id.in_(ids), R.c.full_name.in_(names)))).all()
        by_id = {r.github_id: r for r in rows if r.github_id is not None}
        by_name = {r.full_name: r for r in rows}
        out = {}
        for gid, name in items:
            r = by_id.get(gid) or by_name.get(name)
            if r is not None:
                orphaned = r.status == "dropped" and r.drop_reason == d.ORPHANED
                out[name] = ("orphaned" if orphaned else r.status, r.pushed_at)
        return out

    def _find(self, c: Connection, github_id: int | None, full_name: str):
        if github_id is not None:
            r = c.execute(select(R).where(R.c.github_id == github_id)).first()
            if r is not None:
                return r
        return c.execute(select(R).where(R.c.full_name == full_name)).first()

    def upsert(self, doc: dict, github_id: int | None, status: str, drop_reason: str | None = None) -> bool:
        """Insert or update one repository (matched by GitHub id, then name). True when what search reads changed."""
        now = utcnow()
        doc = pg_safe(doc)
        values = {k: doc[k] for k in DOC_FIELDS if k in doc}
        values.update(status=status, drop_reason=drop_reason, last_fetched_at=now,
                      content_hash=d.content_hash(doc) if status == "ok" else "")
        if github_id is not None:
            values["github_id"] = github_id
        with self.engine.begin() as c:
            old = self._find(c, github_id, doc["full_name"])
            if old is None:
                c.execute(insert(R).values(**values, added_at=now, updated_at=now))
                return status == "ok"
            changed = old.content_hash != values["content_hash"] or old.status != status
            if changed:
                values["updated_at"] = now
            if old.status == "excluded":                # an admin's exclusion sticks across refetches
                values["status"], values["drop_reason"] = "excluded", old.drop_reason
            c.execute(update(R).where(R.c.id == old.id).values(**values))
            return changed and values["status"] == "ok"

    def link(self, full_name: str, slice_id: int) -> None:
        with self.engine.begin() as c:
            rid = c.execute(select(R.c.id).where(R.c.full_name == full_name)).scalar_one_or_none()
            if rid is None:
                return
            seen = c.execute(select(RS.c.slice_id).where(and_(RS.c.repository_id == rid, RS.c.slice_id == slice_id))).first()
            if seen is None:
                c.execute(insert(RS).values(repository_id=rid, slice_id=slice_id, first_seen_at=utcnow()))

    def set_links(self, full_name: str, targets: list[str]) -> None:
        with self.engine.begin() as c:
            c.execute(delete(readme_links).where(readme_links.c.full_name == full_name))
            c.execute(insert(readme_links).values(full_name=full_name, targets=targets, fetched_at=utcnow()))

    def links(self) -> dict[str, list[str]]:
        with self.engine.connect() as c:
            return {r.full_name: list(r.targets) for r in c.execute(select(readme_links))}

    def slice_members(self, slice_id: int) -> set[str]:
        with self.engine.connect() as c:
            return set(c.execute(select(R.c.full_name).join(RS, RS.c.repository_id == R.c.id)
                                 .where(and_(RS.c.slice_id == slice_id, R.c.status == "ok"))).scalars())

    def set_status(self, full_name: str, status: str) -> None:
        with self.engine.begin() as c:
            c.execute(update(R).where(R.c.full_name == full_name)
                      .values(status=status, drop_reason=None if status == "ok" else "excluded by an admin",
                              updated_at=utcnow()))

    def changed_since(self, when: datetime | None) -> dict[str, int]:
        """What the next index build would change, compared with an index built at `when`."""
        with self.engine.connect() as c:
            if when is None:
                n = c.execute(select(func.count()).select_from(R).where(R.c.status == "ok")).scalar_one()
                return {"added": n, "updated": 0, "removed": 0}
            count = lambda *w: c.execute(select(func.count()).select_from(R).where(and_(*w))).scalar_one()
            return {"added": count(R.c.status == "ok", R.c.added_at > when),
                    "updated": count(R.c.status == "ok", R.c.added_at <= when, R.c.updated_at > when),
                    "removed": count(R.c.status != "ok", R.c.added_at <= when, R.c.updated_at > when)}

    def export(self) -> pd.DataFrame:
        """Every ok repository as a corpus.parquet frame (V1's columns, V1's order: oldest row first)."""
        with self.engine.connect() as c:
            rows = c.execute(select(R.c.id, *[R.c[k] for k in DOC_FIELDS]).where(R.c.status == "ok").order_by(R.c.id)).all()
            keys: dict[int, list[str]] = defaultdict(list)
            for rid, dom, fw in c.execute(select(RS.c.repository_id, S.c.domain, S.c.framework)
                                          .join(S, S.c.id == RS.c.slice_id).order_by(S.c.id)):
                keys[rid].append(_slice_key(dom, fw))
        df = pd.DataFrame([dict(r._mapping) for r in rows], columns=["id", *DOC_FIELDS])
        df["languages"] = df["languages"].map(lambda v: json.dumps(v or {}))
        df["found_by"] = df["selected_by"] = df["id"].map(lambda i: keys.get(i, []))
        return df[CORPUS_COLUMNS].reset_index(drop=True)


# ---- queue -------------------------------------------------------------------------------------------
def _job(r) -> d.Job:
    return d.Job(id=r.id, run_id=r.run_id, type=r.type, target=r.target, payload=r.payload or {}, status=r.status,
                 attempts=r.attempts, error=r.error, result=r.result or {}, updated_at=aware(r.updated_at))


class SqlQueue:
    def __init__(self, engine: Engine):
        self.engine = engine

    def start_run(self, kind: str, label: str) -> int:
        with self.engine.begin() as c:
            return c.execute(insert(RUN).values(kind=kind, label=label[:300], status="running", started_at=utcnow())
                             .returning(RUN.c.id)).scalar_one()

    def enqueue(self, run_id: int | None, jobs: list[dict]) -> int:
        """jobs: {type, target, payload?, priority?}. Nothing is added to a cancelled run."""
        if not jobs:
            return 0
        now = utcnow()
        with self.engine.begin() as c:
            if run_id is not None:
                st = c.execute(select(RUN.c.status).where(RUN.c.id == run_id)).scalar_one()
                if st == "cancelled":
                    return 0
                c.execute(update(RUN).where(RUN.c.id == run_id).values(status="running", finished_at=None))
            c.execute(insert(J), [{"run_id": run_id, "type": j["type"], "target": j["target"][:300],
                                   "payload": j.get("payload", {}), "priority": j.get("priority", 5),
                                   "status": "pending", "attempts": 0, "scheduled_at": now, "created_at": now,
                                   "updated_at": now, "result": {}} for j in jobs])
        return len(jobs)

    def claim(self, worker: str) -> d.Job | None:
        """Take the next due job. FOR UPDATE SKIP LOCKED: two workers never get the same job, and neither waits."""
        now = utcnow()
        with self.engine.begin() as c:
            row = c.execute(select(J.c.id).where(and_(J.c.status == "pending", J.c.scheduled_at <= now))
                            .order_by(J.c.priority, J.c.id).limit(1).with_for_update(skip_locked=True)).first()
            if row is None:
                return None
            c.execute(update(J).where(J.c.id == row.id).values(status="running", attempts=J.c.attempts + 1,
                                                               locked_by=worker, heartbeat_at=now, updated_at=now))
            return _job(c.execute(select(J).where(J.c.id == row.id)).one())

    def heartbeat(self, job_id: int) -> None:
        with self.engine.begin() as c:
            c.execute(update(J).where(J.c.id == job_id).values(heartbeat_at=utcnow()))

    def _close_run(self, c: Connection, run_id: int | None) -> None:
        if run_id is None:
            return
        counts = dict(c.execute(select(J.c.status, func.count()).where(J.c.run_id == run_id).group_by(J.c.status)).all())
        if d.run_finished(counts):
            c.execute(update(RUN).where(and_(RUN.c.id == run_id, RUN.c.status == "running"))
                      .values(status="done", finished_at=utcnow()))

    def finish(self, job_id: int, result: dict) -> None:
        with self.engine.begin() as c:
            c.execute(update(J).where(J.c.id == job_id).values(status="done", result=result, error=None, locked_by=None,
                                                               updated_at=utcnow()))
            self._close_run(c, c.execute(select(J.c.run_id).where(J.c.id == job_id)).scalar_one())

    def fail(self, job_id: int, error: str) -> None:
        """Back to the queue after 1, 4 … minutes, or failed for good after MAX_ATTEMPTS tries."""
        now = utcnow()
        with self.engine.begin() as c:
            job = c.execute(select(J.c.attempts, J.c.run_id).where(J.c.id == job_id)).one()
            delay = d.retry_delay(job.attempts)
            values = {"error": error[:2000], "locked_by": None, "updated_at": now}
            if delay is None:
                values["status"] = "failed"
            else:
                values.update(status="pending", scheduled_at=now + delay)
            c.execute(update(J).where(J.c.id == job_id).values(**values))
            self._close_run(c, job.run_id)

    def requeue_stale(self) -> int:
        """Jobs left running by a worker that crashed (no heartbeat for LEASE) go back to pending."""
        cutoff = utcnow() - d.LEASE
        with self.engine.begin() as c:
            return c.execute(update(J).where(and_(J.c.status == "running", J.c.heartbeat_at < cutoff))
                             .values(status="pending", locked_by=None, error="worker stopped; requeued",
                                     updated_at=utcnow())).rowcount

    def runs(self, limit: int = 20) -> list[d.Run]:
        with self.engine.connect() as c:
            rows = c.execute(select(RUN).order_by(RUN.c.id.desc()).limit(limit)).all()
            counts: dict[int, dict[str, int]] = defaultdict(dict)
            if rows:
                for rid, st, n in c.execute(select(J.c.run_id, J.c.status, func.count())
                                            .where(J.c.run_id.in_([r.id for r in rows])).group_by(J.c.run_id, J.c.status)):
                    counts[rid][st] = n
        return [d.Run(id=r.id, kind=r.kind, label=r.label, status=r.status, started_at=aware(r.started_at),
                      finished_at=aware(r.finished_at), counts=counts.get(r.id, {})) for r in rows]

    def jobs(self, status: str | None, run_id: int | None, offset: int, limit: int) -> tuple[int, list[d.Job]]:
        conds = [c for c in (J.c.status == status if status else None, J.c.run_id == run_id if run_id else None)
                 if c is not None]
        where = and_(*conds) if conds else True
        with self.engine.connect() as c:
            total = c.execute(select(func.count()).select_from(J).where(where)).scalar_one()
            rows = c.execute(select(J).where(where).order_by(J.c.id.desc()).offset(offset).limit(limit)).all()
        return total, [_job(r) for r in rows]

    def job_counts(self) -> dict[str, int]:
        with self.engine.connect() as c:
            return dict(c.execute(select(J.c.status, func.count()).group_by(J.c.status)).all())

    def retry(self, job_id: int) -> bool:
        now = utcnow()
        with self.engine.begin() as c:
            run_id = c.execute(select(J.c.run_id).where(and_(J.c.id == job_id, J.c.status.in_(["failed", "cancelled"])))
                               ).scalar_one_or_none()
            n = c.execute(update(J).where(and_(J.c.id == job_id, J.c.status.in_(["failed", "cancelled"])))
                          .values(status="pending", attempts=0, error=None, scheduled_at=now, updated_at=now)).rowcount
            if n and run_id is not None:
                c.execute(update(RUN).where(RUN.c.id == run_id).values(status="running", finished_at=None))
        return bool(n)

    def cancel(self, job_id: int) -> bool:
        with self.engine.begin() as c:
            n = c.execute(update(J).where(and_(J.c.id == job_id, J.c.status == "pending"))
                          .values(status="cancelled", updated_at=utcnow())).rowcount
            if n:
                self._close_run(c, c.execute(select(J.c.run_id).where(J.c.id == job_id)).scalar_one())
        return bool(n)

    def cancel_run(self, run_id: int) -> int:
        """Pending jobs are cancelled; a job already running finishes, but adds nothing more to the run."""
        now = utcnow()
        with self.engine.begin() as c:
            n = c.execute(update(J).where(and_(J.c.run_id == run_id, J.c.status == "pending"))
                          .values(status="cancelled", updated_at=now)).rowcount
            c.execute(update(RUN).where(and_(RUN.c.id == run_id, RUN.c.status == "running"))
                      .values(status="cancelled", finished_at=now))
        return n

    def has_open(self, job_type: str, target: str) -> bool:
        with self.engine.connect() as c:
            return c.execute(select(J.c.id).where(and_(J.c.type == job_type, J.c.target == target,
                                                       J.c.status.in_(["pending", "running"]))).limit(1)).first() is not None


# ---- releases ----------------------------------------------------------------------------------------
def _version(r) -> d.Version:
    return d.Version(name=d.version_name(r.id), status=r.status, corpus_count=r.corpus_count, methods=r.methods or [],
                     built_at=aware(r.built_at), build_seconds=r.build_seconds, validation=r.validation or {},
                     published_at=aware(r.published_at), error=r.error)


class SqlReleases:
    def __init__(self, engine: Engine):
        self.engine = engine

    def versions(self) -> list[d.Version]:
        with self.engine.connect() as c:
            return [_version(r) for r in c.execute(select(V).order_by(V.c.id.desc()))]

    def version(self, name: str) -> d.Version | None:
        with self.engine.connect() as c:
            r = c.execute(select(V).where(V.c.id == d.version_number(name))).first()
        return None if r is None else _version(r)

    def new_version(self, semantic: bool, settings: dict) -> d.Version:
        with self.engine.begin() as c:
            n = (c.execute(select(func.max(V.c.id))).scalar() or 0) + 1
            c.execute(insert(V).values(id=n, status="queued", semantic=semantic, settings=settings, methods=[],
                                       validation={}, created_at=utcnow()))
        return self.version(d.version_name(n))  # type: ignore[return-value]

    def update_version(self, name: str, **fields) -> None:
        with self.engine.begin() as c:
            c.execute(update(V).where(V.c.id == d.version_number(name)).values(**fields))

    def activate(self, name: str) -> None:
        with self.engine.begin() as c:
            c.execute(update(V).where(V.c.status == "active").values(status="ready"))
            c.execute(update(V).where(V.c.id == d.version_number(name)).values(status="active", published_at=utcnow()))

    def snapshots(self) -> list[d.Snapshot]:
        with self.engine.connect() as c:
            rows = c.execute(select(snapshots).order_by(snapshots.c.created_at.desc())).all()
        return [d.Snapshot(id=r.id, created_at=aware(r.created_at), repo_count=r.repo_count, slice_count=r.slice_count,
                           index_version=r.index_version, size=r.size, note=r.note) for r in rows]

    def next_snapshot_id(self) -> str:
        with self.engine.connect() as c:
            ids = c.execute(select(snapshots.c.id)).scalars().all()
        nums = [int(i.rsplit("v", 1)[1]) for i in ids if i.rsplit("v", 1)[-1].isdigit()]
        return d.snapshot_name(max(nums, default=0) + 1)

    def add_snapshot(self, snap: d.Snapshot) -> None:
        with self.engine.begin() as c:
            c.execute(insert(snapshots).values(id=snap.id, created_at=snap.created_at, repo_count=snap.repo_count,
                                               slice_count=snap.slice_count, index_version=snap.index_version,
                                               size=snap.size, note=snap.note))


class SqlState:
    def __init__(self, engine: Engine):
        self.engine = engine

    def get(self, key: str) -> tuple[dict, datetime] | None:
        with self.engine.connect() as c:
            r = c.execute(select(kv.c.value, kv.c.updated_at).where(kv.c.key == key)).first()
        return None if r is None else (r.value, aware(r.updated_at))

    def put(self, key: str, value: dict) -> None:
        with self.engine.begin() as c:
            c.execute(delete(kv).where(kv.c.key == key))
            c.execute(insert(kv).values(key=key, value=value, updated_at=utcnow()))
