"""Composition root: builds the admin's adapters and services from Settings. The only place that picks adapters."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy.engine import Engine

from discovery.config import PATHS, SEED, load_config

from .db import make_engine
from .files import FsIndexFiles, FsSnapshotFiles
from .ports import GitHub
from .services import CorpusService, PipelineService, ReleaseService
from .store import SqlCorpus, SqlQueue, SqlReleases, SqlState
from .worker import Worker, load_queries


@dataclass
class Admin:
    engine: Engine
    corpus_store: SqlCorpus
    queue: SqlQueue
    releases: SqlReleases
    state: SqlState
    indexes: FsIndexFiles
    snaps: FsSnapshotFiles
    corpus: CorpusService
    pipeline: PipelineService
    release: ReleaseService
    config: dict

    def worker(self, github: GitHub | None, log=print, queries: list[str] | None = None, **kw) -> Worker:
        return Worker(self.corpus_store, self.queue, self.releases, self.state, github, self.indexes, self.config,
                      load_queries(PATHS["eval"]) if queries is None else queries, seed=SEED, log=log, **kw)


def build_admin(settings, on_publish: Callable[[str], None] = lambda name: None, engine: Engine | None = None) -> Admin:
    config = load_config()
    engine = engine or make_engine(settings.database_url)
    corpus, queue, releases, state = SqlCorpus(engine), SqlQueue(engine), SqlReleases(engine), SqlState(engine)
    indexes = FsIndexFiles(settings.indexes_dir, config["ranking"])
    snaps = FsSnapshotFiles(settings.snapshots_dir, PATHS["eval"])
    return Admin(engine, corpus, queue, releases, state, indexes, snaps,
                 CorpusService(corpus, queue), PipelineService(queue, state),
                 ReleaseService(corpus, queue, releases, indexes, snaps, config["ranking"], config["preprocessing"],
                                on_publish),
                 config)
