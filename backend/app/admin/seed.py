"""Load V1 into the admin database (milestone M1): its slices, its 8,223 repositories and its index as v1.

  slices         config/slices.csv: one slice per domain × framework (pieces grouped), one per "other" topic
  repositories   data/processed/corpus.parquet, as cleaned by V1 (no GitHub id yet: the first refetch adds it)
  slice links    each repository's selected_by column
  index v1       data/index/ copied to data/indexes/v1 with its corpus, published (active.json)

Each step is skipped when it is already done, so running it twice changes nothing.
"""
from __future__ import annotations

import json
import re
import shutil
from datetime import datetime
from pathlib import Path

import pandas as pd
from sqlalchemy import func, insert, select

from discovery.collect.crawler import load_plan

from . import domain as d
from .container import Admin
from .db import index_versions, repositories, repository_slices, slices, utcnow
from .store import DOC_FIELDS, pg_safe

_QUOTED = re.compile(r'"([^"]+)"')


def plan_slices(plan_path: Path) -> tuple[list[dict], dict[str, tuple[str, str]]]:
    """Slices from the frozen V1 plan, and slice key (as in selected_by) -> (domain, framework)."""
    plan = load_plan(plan_path)
    out, keys = [], {}
    for key, g in plan.groupby("slice", sort=False):
        first = g.iloc[0]
        if first["domain"] == d.OTHER:
            topic = _QUOTED.match(first["query"]).group(1)
            domain, framework = d.OTHER, d.norm(topic)
        else:
            domain, framework = d.norm(first["domain"]), d.norm(first["framework"])
        keys[key] = (domain, framework)
        out.append({"domain": domain, "framework": framework, "min_stars": int(g["stars_lo"].astype(int).min()),
                    "quota": int(g["take"].sum()), "github_total": int(g["count"].sum()),
                    "pieces": [[int(r.stars_lo), int(r.stars_hi) if str(r.stars_hi).strip() else None, int(r["count"])]
                               for _, r in g.iterrows()]})
    return out, keys


def _list(v) -> list:
    return [] if v is None else [x.item() if hasattr(x, "item") else x for x in list(v)]


def seed(admin: Admin, corpus_path: Path, index_dir: Path, plan_path: Path, log=print) -> None:
    engine = admin.engine
    manifest = json.loads((index_dir / "manifest.json").read_text()) if (index_dir / "manifest.json").exists() else None
    built_at = datetime.fromisoformat(manifest["built_at"]) if manifest else utcnow()

    with engine.begin() as c:
        # slices
        if c.execute(select(func.count()).select_from(slices)).scalar_one() == 0:
            rows, keys = plan_slices(plan_path)
            c.execute(insert(slices), [{**r, "status": "active", "created_at": built_at, "last_discovered_at": built_at}
                                       for r in rows])
            log(f"slices: {len(rows)} from {plan_path.name}")
        else:
            _, keys = plan_slices(plan_path)
            log("slices: already there")
        slice_id = {(r.domain, r.framework): r.id for r in c.execute(select(slices.c.id, slices.c.domain, slices.c.framework))}

        # repositories and their slices
        if c.execute(select(func.count()).select_from(repositories)).scalar_one() == 0:
            df = pd.read_parquet(corpus_path)
            docs = []
            for r in df.to_dict("records"):
                doc = {k: r.get(k) for k in DOC_FIELDS}
                for k in ("topics", "technologies", "contributors"):
                    doc[k] = _list(doc[k])
                doc["languages"] = json.loads(doc["languages"]) if isinstance(doc["languages"], str) else (doc["languages"] or {})
                for k in ("stars", "forks", "open_issues", "readme_raw_chars", "words"):
                    doc[k] = int(doc[k] or 0)
                doc["english_share"] = float(doc["english_share"] or 0)
                doc = pg_safe(doc)
                doc.update(content_hash=d.content_hash(doc), status="ok", added_at=built_at, updated_at=built_at)
                docs.append(doc)
            for i in range(0, len(docs), 500):
                c.execute(insert(repositories), docs[i:i + 500])
            ids = dict(c.execute(select(repositories.c.full_name, repositories.c.id)).all())
            links = {(ids[r["full_name"]], slice_id[keys[k]]) for r in df[["full_name", "selected_by"]].to_dict("records")
                     for k in _list(r["selected_by"]) if k in keys}
            c.execute(insert(repository_slices), [{"repository_id": a, "slice_id": b, "first_seen_at": built_at}
                                                  for a, b in sorted(links)])
            log(f"repositories: {len(docs):,} from {corpus_path.name}, {len(links):,} slice links")
        else:
            log("repositories: already there")

        has_versions = c.execute(select(func.count()).select_from(index_versions)).scalar_one() > 0

    # index v1
    if has_versions:
        log("index versions: already there")
    elif manifest is None:
        log(f"index: none at {index_dir}; build v1 from the Release screen")
    else:
        out = admin.indexes.path("v1")
        out.mkdir(parents=True, exist_ok=True)
        for f in index_dir.iterdir():
            if f.is_file() and not f.name.startswith("."):
                shutil.copy2(f, out / f.name)
        shutil.copy2(corpus_path, out / "corpus.parquet")
        methods = set(manifest["methods"]) | ({"hybrid"} if "semantic" in manifest["methods"] else set())
        with engine.begin() as c:
            c.execute(insert(index_versions).values(
                id=1, status="active", semantic="semantic" in manifest["methods"], corpus_count=manifest["corpus_rows"],
                methods=sorted(methods, key=["hybrid", "bm25", "semantic", "tfidf", "boolean"].index),
                settings=manifest["methods"], build_seconds=round(sum(manifest.get("build_seconds", {}).values()), 1),
                validation={"passed": True, "checks": [], "note": "V1 baseline, imported"},
                created_at=built_at, built_at=built_at, published_at=built_at))
        admin.indexes.set_active("v1")
        log(f"index v1: copied from {index_dir} and published")
