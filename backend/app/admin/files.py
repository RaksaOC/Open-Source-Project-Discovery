"""File adapters: versioned index folders and snapshot zips.

  data/indexes/
    active.json          {"version": "v3"}: what search serves; replaced atomically on publish and rollback
    v1/ v2/ v3/          each a full V1 index (manifest.json, ids.json, *.pkl, semantic.*) plus the corpus.parquet
                         it was built from, so a version is self-contained and rollback needs nothing else
  data/snapshots/
    corpus-v1.zip        corpus.parquet, slices.json, meta.json, the eval queries and labels, optionally index/
"""
from __future__ import annotations

import json
import shutil
import zipfile
from pathlib import Path

import pandas as pd

from discovery.search import SearchEngine

ACTIVE = "active.json"


class FsIndexFiles:
    def __init__(self, root: Path, ranking: dict):
        self.root, self.ranking = Path(root), ranking
        self.root.mkdir(parents=True, exist_ok=True)

    def path(self, name: str) -> Path:
        return self.root / name

    def active(self) -> str | None:
        f = self.root / ACTIVE
        if not f.exists():
            return None
        name = json.loads(f.read_text()).get("version")
        return name if name and (self.path(name) / "manifest.json").exists() else None

    def set_active(self, name: str) -> None:
        tmp = self.root / (ACTIVE + ".tmp")
        tmp.write_text(json.dumps({"version": name}))
        tmp.replace(self.root / ACTIVE)            # atomic: a reader sees the old or the new pointer, never half

    def build(self, name: str, corpus: pd.DataFrame, semantic: bool, log, links=None) -> dict:
        out = self.path(name)
        if out.exists():
            shutil.rmtree(out)
        out.mkdir(parents=True)
        corpus.to_parquet(out / "corpus.parquet", index=False)
        engine = SearchEngine.build(corpus, self.ranking, semantic=semantic, log=log, links=links)
        engine.save(out)                           # manifest.json is written last: marks the folder complete
        return engine.manifest

    def _engine(self, name: str, semantic: bool) -> SearchEngine:
        return SearchEngine.load(self.path(name), self.ranking, semantic=semantic)

    def smoke(self, name: str, queries: list[str], semantic: bool) -> dict[str, float]:
        engine = self._engine(name, semantic)
        return {m: sum(bool(engine.search(q, m, 10)) for q in queries) / max(1, len(queries)) for m in engine.available}

    def overlap(self, a: str, b: str, queries: list[str], method: str) -> float | None:
        """Mean share of the top 10 two versions have in common (how much a rebuild moves the results)."""
        try:
            ea, eb = self._engine(a, method in ("semantic", "hybrid")), self._engine(b, method in ("semantic", "hybrid"))
        except FileNotFoundError:
            return None
        if method not in ea.available or method not in eb.available or not queries:
            return None
        shares = []
        for q in queries:
            ta = {m.doc_id for m in ea.search(q, method, 10)}
            tb = {m.doc_id for m in eb.search(q, method, 10)}
            shares.append(len(ta & tb) / 10)
        return sum(shares) / len(shares)

    def remove(self, name: str) -> None:
        shutil.rmtree(self.path(name), ignore_errors=True)


class FsSnapshotFiles:
    def __init__(self, root: Path, eval_dir: Path):
        self.root, self.eval_dir = Path(root), Path(eval_dir)
        self.root.mkdir(parents=True, exist_ok=True)

    def path(self, snap_id: str) -> Path:
        return self.root / f"{snap_id}.zip"

    def write(self, snap_id: str, corpus: pd.DataFrame, slices: list[dict], meta: dict, index_dir: Path | None) -> int:
        out, tmp = self.path(snap_id), self.root / f"{snap_id}.zip.tmp"
        parquet = self.root / f"{snap_id}.parquet.tmp"
        corpus.to_parquet(parquet, index=False)
        try:
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
                z.write(parquet, f"{snap_id}/corpus.parquet")
                z.writestr(f"{snap_id}/slices.json", json.dumps(slices, indent=2))
                z.writestr(f"{snap_id}/meta.json", json.dumps(meta, indent=2, default=str))
                for f in ("queries.json", "qrels.csv"):
                    if (self.eval_dir / f).exists():
                        z.write(self.eval_dir / f, f"{snap_id}/eval/{f}")
                if index_dir is not None:
                    for f in sorted(index_dir.iterdir()):
                        if f.is_file() and f.name != "corpus.parquet":
                            z.write(f, f"{snap_id}/index/{f.name}")
            tmp.replace(out)
        finally:
            parquet.unlink(missing_ok=True)
            tmp.unlink(missing_ok=True)
        return out.stat().st_size
