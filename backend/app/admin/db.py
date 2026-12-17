"""The admin's PostgreSQL schema (SQLite in tests): the source of truth for the live corpus and the job queue.

Tables (V2 plan):
  slices               a domain × framework search (or an "other" topic), its quota and minimum stars
  repositories         one row per GitHub repository, cleaned by the same rules as V1 (preprocess/pipeline.py)
  repository_slices    which slices found which repository
  readme_links         the repositories a refetched README links to (older ones: config/readme_links.csv)
  crawl_runs           a batch of jobs started together (discover some slices, refetch a repo, build an index)
  crawl_jobs           the queue: workers take a pending job with SELECT … FOR UPDATE SKIP LOCKED
  index_versions       indexes/vN on disk: building, ready, active, failed
  snapshots            frozen corpus-vN zips for the benchmark
  kv                   small shared state (the worker's heartbeat and GitHub quota)

`python -m app.admin migrate` creates them (create_all: there is no migration history yet).
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
    create_engine,
    event,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import Engine

Json = JSON().with_variant(JSONB(), "postgresql")
Time = DateTime(timezone=True)

metadata = MetaData()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def aware(dt: datetime | None) -> datetime | None:
    """SQLite gives naive datetimes back; everything stored is UTC."""
    return dt if dt is None or dt.tzinfo else dt.replace(tzinfo=timezone.utc)


slices = Table(
    "slices", metadata,
    Column("id", Integer, primary_key=True),
    Column("domain", String(120), nullable=False),
    Column("framework", String(120), nullable=False),
    Column("min_stars", Integer, nullable=False, default=5),
    Column("quota", Integer, nullable=False, default=100),
    Column("status", String(10), nullable=False, default="active"),
    Column("github_total", Integer),
    Column("pieces", Json, nullable=False, default=list),      # star ranges of the last discovery: [[lo, hi|None, count]]
    Column("created_at", Time, nullable=False, default=utcnow),
    Column("last_discovered_at", Time),
    UniqueConstraint("domain", "framework", name="uq_slice"),
)

repositories = Table(
    "repositories", metadata,
    Column("id", Integer, primary_key=True),
    Column("github_id", BigInteger, unique=True),               # null for repos seeded from V1 until refetched
    Column("full_name", String(200), nullable=False, unique=True),
    Column("url", String(300), nullable=False),
    Column("name", String(200), nullable=False),
    Column("description", Text, nullable=False, default=""),
    Column("readme", Text, nullable=False, default=""),
    Column("topics", Json, nullable=False, default=list),
    Column("languages", Json, nullable=False, default=dict),
    Column("language", String(80), nullable=False, default="not specified"),
    Column("technologies", Json, nullable=False, default=list),
    Column("complexity", String(40), nullable=False, default="not specified"),
    Column("stars", Integer, nullable=False, default=0),
    Column("forks", Integer, nullable=False, default=0),
    Column("open_issues", Integer, nullable=False, default=0),
    Column("license", String(120), nullable=False, default="not specified"),
    Column("created_at", String(40), nullable=False, default=""),     # GitHub's ISO strings, as in corpus.parquet
    Column("pushed_at", String(40), nullable=False, default=""),
    Column("contributors", Json, nullable=False, default=list),
    Column("readme_raw_chars", Integer, nullable=False, default=0),
    Column("english_share", Float, nullable=False, default=0.0),
    Column("words", Integer, nullable=False, default=0),
    Column("content_hash", String(40), nullable=False, default=""),
    Column("status", String(10), nullable=False, default="ok"),
    Column("drop_reason", String(200)),
    Column("added_at", Time, nullable=False, default=utcnow),
    Column("last_fetched_at", Time),
    Column("updated_at", Time, nullable=False, default=utcnow),     # content (or status) last changed
    Index("ix_repo_status_stars", "status", "stars"),
)

repository_slices = Table(
    "repository_slices", metadata,
    Column("repository_id", Integer, ForeignKey("repositories.id", ondelete="CASCADE"), primary_key=True),
    Column("slice_id", Integer, ForeignKey("slices.id", ondelete="CASCADE"), primary_key=True),
    Column("first_seen_at", Time, nullable=False, default=utcnow),
)

readme_links = Table(
    "readme_links", metadata,
    Column("full_name", String(200), primary_key=True),
    Column("targets", Json, nullable=False, default=list),       # lowercase owner/name, in the corpus or not
    Column("fetched_at", Time, nullable=False, default=utcnow),
)

crawl_runs = Table(
    "crawl_runs", metadata,
    Column("id", Integer, primary_key=True),
    Column("kind", String(10), nullable=False),
    Column("label", String(300), nullable=False, default=""),
    Column("status", String(10), nullable=False, default="running"),
    Column("started_at", Time, nullable=False, default=utcnow),
    Column("finished_at", Time),
)

crawl_jobs = Table(
    "crawl_jobs", metadata,
    Column("id", Integer, primary_key=True),
    Column("run_id", Integer, ForeignKey("crawl_runs.id", ondelete="CASCADE")),
    Column("type", String(10), nullable=False),
    Column("target", String(300), nullable=False),
    Column("payload", Json, nullable=False, default=dict),
    Column("status", String(10), nullable=False, default="pending"),
    Column("priority", Integer, nullable=False, default=5),        # lower first: discover before fetch
    Column("attempts", Integer, nullable=False, default=0),
    Column("scheduled_at", Time, nullable=False, default=utcnow),
    Column("locked_by", String(80)),
    Column("heartbeat_at", Time),
    Column("error", Text),
    Column("result", Json, nullable=False, default=dict),
    Column("created_at", Time, nullable=False, default=utcnow),
    Column("updated_at", Time, nullable=False, default=utcnow),
    Index("ix_job_queue", "status", "priority", "scheduled_at"),
    Index("ix_job_run", "run_id", "status"),
)

index_versions = Table(
    "index_versions", metadata,
    Column("id", Integer, primary_key=True),                         # N in vN
    Column("status", String(10), nullable=False, default="queued"),
    Column("semantic", Boolean, nullable=False, default=True),
    Column("corpus_count", Integer),
    Column("methods", Json, nullable=False, default=list),
    Column("settings", Json, nullable=False, default=dict),
    Column("validation", Json, nullable=False, default=dict),
    Column("build_seconds", Float),
    Column("error", Text),
    Column("created_at", Time, nullable=False, default=utcnow),
    Column("built_at", Time),
    Column("published_at", Time),
)

snapshots = Table(
    "snapshots", metadata,
    Column("id", String(40), primary_key=True),
    Column("created_at", Time, nullable=False, default=utcnow),
    Column("repo_count", Integer, nullable=False),
    Column("slice_count", Integer, nullable=False),
    Column("index_version", String(20)),
    Column("size", BigInteger, nullable=False, default=0),
    Column("note", String(300), nullable=False, default=""),
)

kv = Table(
    "kv", metadata,
    Column("key", String(60), primary_key=True),
    Column("value", Json, nullable=False),
    Column("updated_at", Time, nullable=False, default=utcnow),
)


def make_engine(url: str) -> Engine:
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url.removeprefix("postgresql://")
    if url.startswith("sqlite"):
        engine = create_engine(url, connect_args={"check_same_thread": False})

        @event.listens_for(engine, "connect")
        def _fk(conn, _):          # SQLite ignores ON DELETE CASCADE unless asked
            conn.execute("PRAGMA foreign_keys=ON")
        return engine
    return create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=5)


def migrate(engine: Engine) -> None:
    metadata.create_all(engine)
