"""The worker: takes jobs off the queue and runs them.  python -m app.admin worker

  discover  split the slice's search by star range until each piece has ≤ 1,000 results, list them, keep the
            repositories the slice already has, sample new ones up to its quota, queue a fetch for each new or
            stale one (GitHub pushed since our copy)
  fetch     README, languages and contributors (3 core requests), cleaned by V1's rules, upserted by GitHub id
  build     export the corpus, build indexes/vN beside the live version, validate it (ready or failed)

A failed job goes back to the queue (1, then 4 minutes later) and fails for good after 3 tries. A job whose worker
dies goes back to pending after the lease (domain.LEASE). Run several workers if you like: SKIP LOCKED keeps them apart.
"""
from __future__ import annotations

import json
import math
import random
import socket
import os
import threading
import time
import traceback
from pathlib import Path

import numpy as np

from discovery.graph.build import merge_links, read_links, repo_links
from discovery.preprocess.pipeline import _flatten, clean_records, removed_by

from . import domain as d
from .db import utcnow
from .ports import Corpus, GitHub, IndexFiles, Queue, Releases, State
from .services import WORKER_KEY

PER_QUERY_CAP = 1000          # GitHub search returns at most 1,000 results per query
MAX_PIECES = 30               # a huge "other" topic (250k repos) would need hundreds of pieces; we sample 30 star ranges
LEXICAL = ["boolean", "tfidf", "bm25"]


def _plain(v):
    """numpy values from the cleaning frame -> JSON-safe Python."""
    if isinstance(v, np.ndarray):
        return [_plain(x) for x in v.tolist()]
    if isinstance(v, np.generic):
        return v.item()
    if isinstance(v, list):
        return [_plain(x) for x in v]
    if isinstance(v, dict):
        return {k: _plain(x) for k, x in v.items()}
    return v


class Worker:
    def __init__(self, corpus: Corpus, queue: Queue, releases: Releases, state: State, github: GitHub | None,
                 indexes: IndexFiles, config: dict, queries: list[str], seed: int = 42, name: str | None = None,
                 stopwords: set[str] | None = None, log=print):
        self.corpus, self.queue, self.releases, self.state, self.github = corpus, queue, releases, state, github
        self.indexes, self.config, self.queries, self.seed = indexes, config, queries, seed
        self.name = name or f"{socket.gethostname()}:{os.getpid()}"
        self.search_in = config.get("collection", {}).get("search_in", ["name", "description", "topics", "readme"])
        self._stopwords, self.log = stopwords, log
        self.current: d.Job | None = None
        self._last_beat = 0.0

    # ---- loop --------------------------------------------------------------------------------------
    def run(self, stop: threading.Event | None = None, idle_s: float = 2.0) -> None:
        stop = stop or threading.Event()
        last_sweep = 0.0
        self.log(f"worker {self.name} started")
        while not stop.is_set():
            if time.monotonic() - last_sweep > 60:
                if n := self.queue.requeue_stale():
                    self.log(f"requeued {n} stale job(s)")
                last_sweep = time.monotonic()
            if not self.run_once():
                self.beat(force=True)
                stop.wait(idle_s)

    def run_once(self) -> bool:
        """Take and run one job. False when the queue had nothing due."""
        job = self.queue.claim(self.name)
        if job is None:
            return False
        self.current = job
        self.beat(force=True)
        self.log(f"#{job.id} {job.type} {job.target} (try {job.attempts})")
        try:
            result = {"discover": self.discover, "fetch": self.fetch, "build": self.build}[job.type](job)
            self.queue.finish(job.id, result)
            self.log(f"#{job.id} done {json.dumps(result)[:200]}")
        except Exception as e:  # noqa: BLE001  any failure is recorded on the job and retried
            msg = f"{type(e).__name__}: {e}"
            self.log(f"#{job.id} failed: {msg}\n{traceback.format_exc(limit=3)}")
            self.queue.fail(job.id, msg)
        finally:
            self.current = None
            self.beat(force=True)
        return True

    def beat(self, force: bool = False) -> None:
        """Heartbeat for the current job (keeps its lease) and for the Pipeline screen (worker online, quota)."""
        now = time.monotonic()
        if not force and now - self._last_beat < 5:
            return
        self._last_beat = now
        if self.current is not None:
            self.queue.heartbeat(self.current.id)
        job = None if self.current is None else {"id": self.current.id, "type": self.current.type,
                                                 "target": self.current.target}
        self.state.put(WORKER_KEY, {"name": self.name, "job": job,
                                    "quota": self.github.quota() if self.github else {}})

    def _gh(self) -> GitHub:
        if self.github is None:
            raise RuntimeError("no GitHub client: set GITHUB_TOKEN in backend/.env and restart the worker")
        return self.github

    # ---- discover ----------------------------------------------------------------------------------
    def pieces(self, s: d.Slice) -> list[tuple[int, int | None, int]]:
        """Star ranges of the slice's search with ≤ 1,000 results each: [(lo, hi or None, count)]."""
        gh = self._gh()

        def count(lo: int, hi: int | None) -> int:
            self.beat()
            return gh.count(d.search_query(s, self.search_in, (lo, hi)))

        def split(lo: int, hi: int | None, n: int) -> list[tuple[int, int | None, int]]:
            if n <= PER_QUERY_CAP or (hi is not None and hi <= lo):
                return [(lo, hi, n)] if n else []
            mid = max(lo * 4, lo + 20) if hi is None else max(lo, min(hi - 1, int(math.sqrt(max(lo, 1) * hi))))
            left = count(lo, mid)
            return split(lo, mid, left) + split(mid + 1, hi, n - left)

        return split(s.min_stars, None, count(s.min_stars, None))

    def discover(self, job: d.Job) -> dict:
        s = self.corpus.slice(job.payload["slice_id"])
        if s is None or s.status != "active":
            return {"skipped": "slice paused or removed"}
        gh = self._gh()
        pieces = self.pieces(s)
        total = sum(n for _, _, n in pieces)
        rng = random.Random(self.seed + s.id)
        listed = pieces if len(pieces) <= MAX_PIECES else sorted(rng.sample(pieces, MAX_PIECES))
        items: dict[str, dict] = {}
        for lo, hi, _ in listed:
            for it in gh.search(d.search_query(s, self.search_in, (lo, hi))):
                if not it.get("fork") and not it.get("archived"):
                    items.setdefault(it["full_name"], it)
            self.beat()
        known = self.corpus.known([(it.get("id"), name) for name, it in items.items()])
        members = self.corpus.slice_members(s.id)

        keep = sorted(n for n in items if n in members)                                   # already in this slice
        eligible = ("ok", "orphaned")                      # not excluded by an admin, not dropped by cleaning
        pool = sorted(n for n in items if n not in members and known.get(n, ("ok",))[0] in eligible)
        picked = rng.sample(pool, min(max(0, s.quota - len(keep)), len(pool)))            # V1's rule: uniform over what it found
        link = [n for n in picked if known.get(n, ("",))[0] == "ok"]                       # in the corpus already: no fetch
        fetch_new = [n for n in picked if known.get(n, ("",))[0] != "ok"]                  # new, or back after its slice went
        stale = [n for n in keep + link if d.is_stale(known[n][1] if n in known else None, items[n].get("pushed_at"))]
        for n in link:
            self.corpus.link(n, s.id)
        jobs = [{"type": "fetch", "target": n, "payload": {"item": items[n], "slice_id": s.id}, "priority": 5}
                for n in fetch_new + stale if not self.queue.has_open("fetch", n)]
        self.queue.enqueue(job.run_id, jobs)
        self.corpus.record_discovery(s.id, total, [[lo, hi, n] for lo, hi, n in pieces])
        return {"github_total": total, "pieces": len(pieces), "listed_pieces": len(listed), "found": len(items),
                "kept": len(keep), "linked": len(link), "new": len(fetch_new), "stale": len(stale),
                "queued": len(jobs)}

    # ---- fetch -------------------------------------------------------------------------------------
    @property
    def stopwords(self) -> set[str]:
        if self._stopwords is None:
            from nltk.corpus import stopwords
            self._stopwords = set(stopwords.words("english"))
        return self._stopwords

    def fetch(self, job: d.Job) -> dict:
        gh = self._gh()
        item = job.payload.get("item") or gh.item(job.target)
        if item is None:                                   # deleted, renamed away or blocked
            if self.corpus.repo(job.target) is not None:
                self.corpus.upsert({"full_name": job.target, "url": f"https://github.com/{job.target}",
                                    "name": job.target.split("/")[-1]}, None, "dropped", "gone from GitHub")
            return {"status": "gone"}
        name = item["full_name"]
        details = gh.details(name)
        self.beat()
        record = {"full_name": name, "search": item, **details, "found_by": [], "selected_by": []}
        cleaned, log = clean_records([record], self.config, self.stopwords)
        if cleaned.empty:
            reason = removed_by(log) or "removed by cleaning"
            self.corpus.upsert(_flatten(record), item.get("id"), "dropped", reason)
            return {"status": "dropped", "reason": reason}
        doc = {k: _plain(v) for k, v in cleaned.iloc[0].to_dict().items()}
        changed = self.corpus.upsert(doc, item.get("id"), "ok")
        self.corpus.set_links(name, sorted(repo_links(details.get("readme") or "")))     # cleaning drops them
        if slice_id := job.payload.get("slice_id"):
            self.corpus.link(name, slice_id)
        repo = self.corpus.repo(name)
        return {"status": repo.status if repo else "ok", "changed": changed, "stars": doc["stars"],
                "readme_chars": len(doc["readme"])}

    # ---- build -------------------------------------------------------------------------------------
    def build(self, job: d.Job) -> dict:
        name, semantic = job.target, bool(job.payload.get("semantic", True))
        self.releases.update_version(name, status="building", error=None)
        try:
            exported_at = utcnow()                     # built_at = the corpus moment it holds (changes after it are pending)
            corpus = self.corpus.export()
            if corpus.empty:
                raise RuntimeError("the corpus is empty")

            def log(msg: str) -> None:
                self.log(f"  {name}: {msg}")
                self.beat(force=True)

            links = merge_links(read_links(), self.corpus.links())     # V1's links, newer where we refetched
            manifest = self.indexes.build(name, corpus, semantic, log, links)
            answered = self.indexes.smoke(name, self.queries, semantic)
            required = LEXICAL + (["semantic", "hybrid"] if semantic else [])
            validation = d.validate(len(corpus), manifest["corpus_rows"], answered, required)
            active = self.indexes.active()
            if active and active != name:
                validation["agreement"] = {"with": active, "method": "bm25",
                                           "top10": self.indexes.overlap(active, name, self.queries, "bm25")}
            self.releases.update_version(
                name, status="ready" if validation["passed"] else "failed", corpus_count=len(corpus),
                methods=sorted(answered, key=["hybrid", "bm25", "semantic", "tfidf", "boolean"].index),
                settings=manifest["methods"], validation=validation, built_at=exported_at,
                build_seconds=round(sum(manifest.get("build_seconds", {}).values()), 1),
                error=None if validation["passed"] else "validation failed")
            return {"version": name, "repos": len(corpus), "passed": validation["passed"]}
        except Exception as e:
            self.releases.update_version(name, status="failed", error=f"{type(e).__name__}: {e}"[:2000])
            raise


def load_queries(eval_dir: Path) -> list[str]:
    f = Path(eval_dir) / "queries.json"
    return [q["query"] for q in json.loads(f.read_text())] if f.exists() else []
