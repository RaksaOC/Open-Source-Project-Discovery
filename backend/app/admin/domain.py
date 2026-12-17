"""Admin domain: what the corpus, the pipeline and a release are, and the rules about them.

No database, HTTP, GitHub or files here. The services use these rules; the adapters store these shapes.

  Corpus    slices (domain × framework searches) and the repositories they found
  Pipeline  runs of jobs (discover a slice, fetch a repository, build an index) taken by a worker
  Release   index versions (built beside the live one, validated, then published) and frozen snapshots
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Literal

OTHER = "other"            # slices of unrelated topics (≈10% of the corpus), outside the domain × framework matrix
THIN = 20                  # a slice with fewer repositories kept than this needs a bigger quota or a lower star limit

ORPHANED = "its slices were removed"   # drop reason when a deleted domain/framework leaves a repo with no slice

SliceStatus = Literal["active", "paused"]
Axis = Literal["domain", "framework", "topic"]     # topic: the framework of an "other" slice
RepoStatus = Literal["ok", "excluded", "dropped"]       # dropped: a cleaning rule removed it (kept so it isn't refetched)
JobType = Literal["discover", "fetch", "build"]
JobStatus = Literal["pending", "running", "done", "failed", "cancelled"]
RunKind = Literal["discover", "refetch", "build"]
RunStatus = Literal["running", "done", "cancelled"]
VersionStatus = Literal["queued", "building", "ready", "active", "failed"]


# ---- corpus ------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Slice:
    id: int
    domain: str
    framework: str
    min_stars: int
    quota: int                      # repositories to sample from what the search finds
    status: SliceStatus
    github_total: int | None        # results GitHub reported at the last discovery
    kept: int                       # repositories of this slice in the corpus (status ok)
    last_discovered_at: datetime | None

    @property
    def is_other(self) -> bool:
        return self.domain == OTHER

    @property
    def thin(self) -> bool:
        return self.kept < THIN

    @property
    def name(self) -> str:
        return self.framework if self.is_other else f"{self.domain} × {self.framework}"


@dataclass(frozen=True)
class Repo:
    full_name: str
    status: RepoStatus
    stars: int
    language: str
    description: str
    pushed_at: str
    last_fetched_at: datetime | None
    updated_at: datetime | None     # when its content last changed in the corpus
    slices: list[str]
    drop_reason: str | None = None


@dataclass(frozen=True)
class RepoDetail:
    """One repository with what its panel shows beyond the table row."""
    repo: Repo
    url: str
    forks: int
    license: str
    topics: list[str]
    technologies: list[str]


def on_axis(s: Slice, axis: Axis, name: str) -> bool:
    """Does the slice use this domain, framework or other-topic? (Frameworks and topics never mix.)"""
    if axis == "domain":
        return s.domain == name and not s.is_other
    if axis == "framework":
        return s.framework == name and not s.is_other
    return s.is_other and s.framework == name


def renamed(s: Slice, axis: Axis, new: str) -> tuple[str, str]:
    """(domain, framework) of the slice after renaming its domain, framework or topic to `new`."""
    return (new, s.framework) if axis == "domain" else (s.domain, new)


def norm(name: str) -> str:
    """Domains and frameworks are compared lower-case with single spaces."""
    return " ".join(name.strip().lower().split())


def search_query(slice_: Slice | tuple[str, str, int], search_in: list[str],
                 stars: tuple[int, int | None] | None = None) -> str:
    """The GitHub search for a slice, as the V1 plan wrote it (config/slices.csv), optionally for a star range."""
    domain, framework, min_stars = (slice_.domain, slice_.framework, slice_.min_stars) if isinstance(slice_, Slice) \
        else slice_
    lo, hi = stars or (min_stars, None)
    head = f'"{framework}"' if domain == OTHER else f'"{domain}" {framework}'
    star = f"stars:>={lo}" if hi is None else f"stars:{lo}..{hi}"
    return f"{head} archived:false fork:false in:{','.join(search_in)} {star}"


def content_hash(doc: dict) -> str:
    """What the search methods read: when this changes, the next index build has something new."""
    part = {k: doc.get(k) for k in ("description", "readme", "topics", "technologies", "language")}
    return hashlib.sha1(json.dumps(part, sort_keys=True, default=str).encode()).hexdigest()


def is_stale(our_pushed_at: str | None, github_pushed_at: str | None) -> bool:
    """GitHub has a newer push than the copy we fetched (ISO timestamps compare as text)."""
    return bool(github_pushed_at) and (not our_pushed_at or github_pushed_at > our_pushed_at)


# ---- pipeline ----------------------------------------------------------------------------------------
MAX_ATTEMPTS = 3
LEASE = timedelta(minutes=30)       # a running job whose worker went quiet this long goes back to the queue


@dataclass(frozen=True)
class Job:
    id: int
    run_id: int | None
    type: JobType
    target: str
    payload: dict
    status: JobStatus
    attempts: int
    error: str | None
    result: dict
    updated_at: datetime | None


@dataclass(frozen=True)
class Run:
    id: int
    kind: RunKind
    label: str
    status: RunStatus
    started_at: datetime
    finished_at: datetime | None
    counts: dict[str, int] = field(default_factory=dict)   # jobs per status

    @property
    def total(self) -> int:
        return sum(self.counts.values())

    @property
    def finished_jobs(self) -> int:
        return sum(self.counts.get(s, 0) for s in ("done", "failed", "cancelled"))


def retry_delay(attempts: int) -> timedelta | None:
    """After a failed attempt: wait 1, 4, … minutes, or None when the job has used its tries and fails for good."""
    return None if attempts >= MAX_ATTEMPTS else timedelta(minutes=4 ** (attempts - 1))


def run_finished(counts: dict[str, int]) -> bool:
    return counts.get("pending", 0) == 0 and counts.get("running", 0) == 0


# ---- release -----------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Version:
    name: str                       # v1, v2, …
    status: VersionStatus
    corpus_count: int | None
    methods: list[str]
    built_at: datetime | None
    build_seconds: float | None
    validation: dict
    published_at: datetime | None
    error: str | None


def version_name(n: int) -> str:
    return f"v{n}"


def version_number(name: str) -> int:
    return int(name.lstrip("v"))


def can_publish(v: Version) -> bool:
    """Only a built, validated version that isn't live can go live (this is also how a rollback works)."""
    return v.status == "ready"


MIN_ANSWERED = 0.8                  # share of smoke queries every method must answer


def validate(exported: int, indexed: int, answered: dict[str, float], required: list[str]) -> dict:
    """The checks before a version may be published. answered: method -> share of smoke queries with results."""
    checks = [
        {"name": "Every repository indexed", "ok": indexed == exported, "detail": f"{indexed:,} of {exported:,}"},
        *({"name": f"{m} loads", "ok": m in answered, "detail": "" if m in answered else "not built"} for m in required),
        *({"name": f"{m} answers the smoke queries", "ok": share >= MIN_ANSWERED,
           "detail": f"{share:.0%} answered"} for m, share in answered.items()),
    ]
    return {"passed": all(c["ok"] for c in checks), "checks": checks}


@dataclass(frozen=True)
class Snapshot:
    id: str                         # corpus-v1, corpus-v2, …
    created_at: datetime
    repo_count: int
    slice_count: int
    index_version: str | None       # the active index when it was taken
    size: int                       # bytes of the zip
    note: str


def snapshot_name(n: int) -> str:
    return f"corpus-v{n}"
