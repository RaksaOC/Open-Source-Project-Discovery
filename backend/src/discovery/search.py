"""The only place the app touches the search indexes: build them once, save them, load them, search them.

    python -m discovery index                       # corpus.parquet -> data/index/ (every method)
    engine = SearchEngine.load()                    # what the API does at startup
    engine.search("inventory nestjs postgresql", method="hybrid", k=10)

Each method is the class its notebook built and checked (07 Boolean, 08 TF-IDF, 09 BM25, 10.1 semantic,
10.2 hybrid), with the settings under `ranking:` in config/config.yaml. Nothing here changes how a method
ranks, so the API returns the same top 10 as the notebooks.

On disk (data/index/):
  manifest.json          what was built, from which corpus, with which settings
  ids.json               full_name per row, in corpus order (every method's row order)
  boolean.pkl tfidf.pkl bm25.pkl
  semantic.faiss semantic.npz   the vectors and their owners; the model reloads by name from the local cache
Hybrid has no files of its own: it fuses BM25 and semantic at query time.
"""

from __future__ import annotations

import json
import pickle
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from discovery.config import PATHS, load_config
from discovery.preprocess.text import tokenize
from discovery.rank.base import SearchMethod

METHODS = ("boolean", "tfidf", "bm25", "semantic", "hybrid")
LEXICAL = ("boolean", "tfidf", "bm25")
FORMAT = 1  # bump when the files change shape; load() refuses older indexes


class IndexMissing(FileNotFoundError):
    """No usable index in the folder: run `python -m discovery index`."""


class MethodUnavailable(LookupError):
    """The method wasn't built (semantic needs its model) or isn't a method."""


@dataclass(frozen=True)
class Match:
    """One ranked repository and why it is there."""

    doc_id: str                                    # full_name
    score: float                                   # the method's own score (only comparable within a method)
    terms: list[str]                               # query words found in its name, description, topics or README
    ranks: dict[str, int | None] = field(default_factory=dict)   # hybrid: rank in the BM25 and semantic lists


def ranking_settings() -> dict:
    return load_config()["ranking"]


# ---- building -------------------------------------------------------------------------------------
def _build_semantic(corpus: pd.DataFrame, s: dict) -> SearchMethod:
    from discovery.rank.embeddings import EmbeddingRanker
    return EmbeddingRanker(s["model"], max_chars=s["max_chars"], readme_chunks=s["readme_chunks"]).fit(corpus)


def _hybrid(bm25: SearchMethod, semantic: SearchMethod, ids: list[str], s: dict) -> SearchMethod:
    from discovery.rank.hybrid import HybridRanker
    h = HybridRanker(bm25, semantic, mode=s["mode"], alpha=s["alpha"], c=s["c"], depth=s["depth"])
    return h.fit(pd.DataFrame({"full_name": ids}), refit=False)       # components are already fitted


class SearchEngine:
    def __init__(self, methods: dict[str, SearchMethod], ids: list[str], manifest: dict,
                 errors: dict[str, str] | None = None):
        self.methods, self.ids, self.manifest = methods, ids, manifest
        self.errors = errors or {}                 # method -> why it isn't available
        self._row = {d: i for i, d in enumerate(ids)}

    # build + save ---------------------------------------------------------------------------------
    @classmethod
    def build(cls, corpus: pd.DataFrame, settings: dict | None = None, semantic: bool = True,
              log: Callable[[str], None] = print) -> SearchEngine:
        """Fit every method on the corpus. semantic=False skips the model (and so hybrid)."""
        from discovery.index.boolean import BooleanSearch
        from discovery.rank.bm25 import BM25Ranker
        from discovery.rank.tfidf import TfidfRanker

        s = settings or ranking_settings()
        ids = corpus["full_name"].tolist()
        makers = {
            "boolean": lambda: BooleanSearch(operator=s["boolean"]["operator"]).fit(corpus),
            "tfidf": lambda: TfidfRanker(sublinear_tf=s["tfidf"]["sublinear_tf"]).fit(corpus),
            "bm25": lambda: BM25Ranker(**s["bm25"]).fit(corpus),
        }
        if semantic:
            makers["semantic"] = lambda: _build_semantic(corpus, s["semantic"])
        methods, seconds = {}, {}
        for name, make in makers.items():
            t0 = time.perf_counter()
            methods[name] = make()
            seconds[name] = round(time.perf_counter() - t0, 1)
            log(f"{name:9} built in {seconds[name]:.1f} s")
        if "semantic" in methods:
            methods["hybrid"] = _hybrid(methods["bm25"], methods["semantic"], ids, s["hybrid"])
        manifest = {"format": FORMAT, "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "corpus_rows": len(ids), "methods": {m: methods[m].params() for m in methods},
                    "build_seconds": seconds}
        errors = {} if semantic else {m: "skipped at build time (--no-semantic)" for m in ("semantic", "hybrid")}
        return cls(methods, ids, manifest, errors)

    def save(self, index_dir: str | Path | None = None) -> Path:
        out = Path(index_dir or PATHS["index"])
        out.mkdir(parents=True, exist_ok=True)
        (out / "ids.json").write_text(json.dumps(self.ids))
        for name in LEXICAL:
            with open(out / f"{name}.pkl", "wb") as f:
                pickle.dump(self.methods[name], f, protocol=pickle.HIGHEST_PROTOCOL)
        sem = self.methods.get("semantic")
        if sem is not None:
            import faiss
            faiss.write_index(sem._index, str(out / "semantic.faiss"))
            np.savez(out / "semantic.npz", owners=sem._owners)
        for stale in ([] if sem is not None else ["semantic.faiss", "semantic.npz"]):
            (out / stale).unlink(missing_ok=True)
        (out / "manifest.json").write_text(json.dumps(self.manifest, indent=2))   # last: marks the index complete
        return out

    # load -----------------------------------------------------------------------------------------
    @classmethod
    def load(cls, index_dir: str | Path | None = None, settings: dict | None = None,
             semantic: bool = True) -> SearchEngine:
        """Read a saved index. Lexical methods must be there; semantic (and hybrid) load when their files
        and the model are available locally, and otherwise are reported in `errors`."""
        src = Path(index_dir or PATHS["index"])
        meta = src / "manifest.json"
        if not meta.exists():
            raise IndexMissing(f"{meta} is missing: run `python -m discovery index` first")
        manifest = json.loads(meta.read_text())
        if manifest.get("format") != FORMAT:
            raise IndexMissing(f"{src} was built by an older version: run `python -m discovery index` again")
        ids = json.loads((src / "ids.json").read_text())
        methods: dict[str, SearchMethod] = {}
        for name in LEXICAL:
            with open(src / f"{name}.pkl", "rb") as f:
                methods[name] = pickle.load(f)
        errors: dict[str, str] = {}
        s = settings or ranking_settings()
        if not semantic:
            errors = {m: "turned off" for m in ("semantic", "hybrid")}
        elif not (src / "semantic.faiss").exists():
            errors = {m: "not built: run `python -m discovery index` with the semantic model" for m in ("semantic", "hybrid")}
        else:
            try:
                methods["semantic"] = cls._load_semantic(src, ids, manifest["methods"]["semantic"])
                methods["hybrid"] = _hybrid(methods["bm25"], methods["semantic"], ids, s["hybrid"])
            except (OSError, ImportError, ValueError, RuntimeError, KeyError) as e:   # model not cached, no faiss…: lexical still works
                errors = {m: f"semantic index didn't load: {e}" for m in ("semantic", "hybrid")}
        return cls(methods, ids, manifest, errors)

    @staticmethod
    def _load_semantic(src: Path, ids: list[str], p: dict) -> SearchMethod:
        """EmbeddingRanker without re-embedding: its FAISS index and owners from disk, the model by name.
        local_files_only: a restart never downloads anything; `discovery index` is the step that may."""
        import faiss
        from sentence_transformers import SentenceTransformer

        from discovery.rank.embeddings import EmbeddingRanker
        r = EmbeddingRanker(p["model"], max_chars=p["max_chars_per_chunk"], readme_chunks=p["readme_chunks"])
        r._model = SentenceTransformer(p["model"], local_files_only=True)
        r._index = faiss.read_index(str(src / "semantic.faiss"))
        r._owners = np.load(src / "semantic.npz")["owners"]
        r._ids = list(ids)
        return r

    # search ---------------------------------------------------------------------------------------
    @property
    def available(self) -> list[str]:
        return [m for m in METHODS if m in self.methods]

    def search(self, query: str, method: str = "bm25", k: int = 10) -> list[Match]:
        if method not in self.methods:
            raise MethodUnavailable(self.errors.get(method, f"unknown method {method!r}"))
        if method == "hybrid":
            hits, ranks = self._hybrid_hits(query, k)
        else:
            hits, ranks = self.methods[method].search(query, k), None
        terms = list(dict.fromkeys(tokenize(query)))
        return [Match(h["doc_id"], float(h["score"]), self.matched_terms(terms, h["doc_id"]),
                      ranks[h["doc_id"]] if ranks else {}) for h in hits]

    def _hybrid_hits(self, query: str, k: int):
        """HybridRanker.search, keeping each component's list so the UI can say where a result came from."""
        h = self.methods["hybrid"]
        lists = h.lists(query)
        fused = h.fuse(lists)
        end = len(self.ids)
        best = sorted(fused, key=lambda d: (-fused[d], self._row.get(d, end), d))[:k]   # same order as HybridRanker
        pos = [{x["doc_id"]: i + 1 for i, x in enumerate(lst)} for lst in lists]
        ranks = {d: {"bm25": pos[0].get(d), "semantic": pos[1].get(d)} for d in best}
        return [{"doc_id": d, "score": float(fused[d])} for d in best], ranks

    def matched_terms(self, terms: list[str], doc_id: str) -> list[str]:
        """Query words (after tokenize) that the repository contains, from the Boolean index's postings."""
        row = self._row.get(doc_id)
        index = self.methods["boolean"].index
        return [t for t in terms if row is not None and row in index.rows(t)]
