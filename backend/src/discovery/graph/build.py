"""The link graph of the corpus: a repository points to every other repository its README links to.

    links = extract_links(records, ids)        # raw READMEs -> [(source, target)], both in the corpus
    graph = LinkGraph(ids, links)              # nodes in corpus order, edges as row numbers
    graph.cited_by("vuejs/awesome-vue")        # who links to it, most important first

It is a small web graph (lecture "Web Crawling and the Web Graph"): a node is a repository, an edge is a link.
  normalise      github.com/Owner/Name.git, /tree/main/docs, ?tab=readme and #usage are all the node owner/name
  self-links     dropped: a README linking to its own issues is not a vote
  same owner     dropped: a vote for your own other project is not independent (Kleinberg's "intrinsic" links)
  duplicates     one edge, however often the README repeats the link
  unfetched      a link to a repository outside the corpus has no node: we never saw its README

The links come from the RAW READMEs, because cleaning removes link addresses. They are kept in
config/readme_links.csv (like slices.csv, a frozen input), so an index needs no rebuild to get its graph.
"""

from __future__ import annotations

import csv
import re
from collections.abc import Iterable
from functools import cached_property
from pathlib import Path

import numpy as np

from discovery.config import BACKEND
from discovery.graph.centrality import hits, pagerank

LINKS_FILE = BACKEND / "config" / "readme_links.csv"

# owner/name right after the host; "gist.github.com" and "raw.github.com" are other sites, not repositories
_REPO_URL = re.compile(r"(?<![\w.-])(?:www\.)?github\.com/([A-Za-z0-9](?:[A-Za-z0-9-]*))/([\w.-]+)", re.IGNORECASE)

Link = tuple[str, str]


def repo_links(readme_raw: str) -> set[str]:
    """Every repository a raw README links to, as lowercase "owner/name" (GitHub names ignore case)."""
    out = set()
    for owner, name in _REPO_URL.findall(readme_raw or ""):
        name = name.rstrip(".")                                   # the full stop that ends a sentence
        name = name[:-4] if name.lower().endswith(".git") else name
        if name:
            out.add(f"{owner}/{name}".lower())
    return out


def extract_links(records: Iterable[dict], ids: Iterable[str]) -> list[Link]:
    """(source, target) for every link between two corpus repositories, from raw records (repos.jsonl)."""
    canon = {d.lower(): d for d in ids}
    links = set()
    for rec in records:
        src = canon.get(rec["full_name"].lower())
        if src is not None:
            links |= {(src, canon[t]) for t in repo_links(rec.get("readme") or "") if t in canon and canon[t] != src}
    return sorted(links)


def read_links(path: str | Path = LINKS_FILE) -> list[Link]:
    """The saved links, or [] when there is no file (then every graph score is simply empty)."""
    path = Path(path)
    if not path.exists():
        return []
    with open(path, encoding="utf-8", newline="") as f:
        return [(r["source"], r["target"]) for r in csv.DictReader(f)]


def write_links(links: Iterable[Link], path: str | Path = LINKS_FILE) -> Path:
    path = Path(path)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["source", "target"])
        w.writerows(sorted(set(links)))
    return path


def merge_links(saved: Iterable[Link], fresh: dict[str, Iterable[str]]) -> list[Link]:
    """Saved links, with every repository in `fresh` (source -> targets) replaced by what it links to now."""
    newer = {s.lower() for s in fresh}
    kept = {(s, t) for s, t in saved if s.lower() not in newer}
    return sorted(kept | {(s, t) for s, targets in fresh.items() for t in targets})


def _owner(full_name: str) -> str:
    return full_name.split("/")[0].lower()


class LinkGraph:
    """Directed graph over the corpus. Scores are arrays in corpus order, computed once when first needed."""

    def __init__(self, ids: list[str], links: Iterable[Link], same_owner: bool = False):
        self.ids = list(ids)
        self._row = {d.lower(): i for i, d in enumerate(self.ids)}
        edges = set()
        for s, t in links:
            a, b = self._row.get(s.lower()), self._row.get(t.lower())
            if a is None or b is None or a == b:
                continue                                          # outside this corpus version, or a self-link
            if not same_owner and _owner(self.ids[a]) == _owner(self.ids[b]):
                continue
            edges.add((a, b))
        e = np.array(sorted(edges), dtype=np.int64).reshape(-1, 2)
        self.src, self.dst = e[:, 0], e[:, 1]

    def __len__(self) -> int:
        return len(self.ids)

    @property
    def n_edges(self) -> int:
        return len(self.src)

    def links(self) -> list[Link]:
        return [(self.ids[a], self.ids[b]) for a, b in zip(self.src.tolist(), self.dst.tolist())]

    # ---- scores ------------------------------------------------------------------------------------
    @cached_property
    def in_degree(self) -> np.ndarray:
        return np.bincount(self.dst, minlength=len(self))

    @cached_property
    def out_degree(self) -> np.ndarray:
        return np.bincount(self.src, minlength=len(self))

    @cached_property
    def pagerank(self) -> np.ndarray:
        return pagerank(len(self), self.src, self.dst)[0]

    @cached_property
    def _hits(self) -> tuple[np.ndarray, np.ndarray]:
        return hits(len(self), self.src, self.dst)[:2]

    @cached_property
    def ranks(self) -> dict[str, np.ndarray]:
        """Place of each repository per score, 1 = best; 0 where the score says nothing (no link behind it)."""
        linked = {"pagerank": self.in_degree > 0, "authority": self.in_degree > 0, "hub": self.out_degree > 0}
        values = {"pagerank": self.pagerank, "authority": self.authorities, "hub": self.hubs}
        out = {}
        for name, v in values.items():
            place = np.empty(len(self), dtype=np.int64)
            place[np.lexsort((np.arange(len(self)), -v))] = np.arange(1, len(self) + 1)
            out[name] = np.where(linked[name], place, 0)
        return out

    @property
    def hubs(self) -> np.ndarray:
        """High for a README that links to good repositories: the curated lists."""
        return self._hits[0]

    @property
    def authorities(self) -> np.ndarray:
        """High for a repository that good lists link to."""
        return self._hits[1]

    # ---- neighbours --------------------------------------------------------------------------------
    @cached_property
    def _in(self) -> dict[int, list[int]]:
        return self._lists(self.dst, self.src)

    @cached_property
    def _out(self) -> dict[int, list[int]]:
        return self._lists(self.src, self.dst)

    @staticmethod
    def _lists(key: np.ndarray, value: np.ndarray) -> dict[int, list[int]]:
        out: dict[int, list[int]] = {}
        for k, v in zip(key.tolist(), value.tolist()):
            out.setdefault(k, []).append(v)
        return out

    def row(self, full_name: str) -> int | None:
        return self._row.get(full_name.lower())

    def _names(self, rows: Iterable[int], k: int | None) -> list[str]:
        best = sorted(rows, key=lambda i: (-self.pagerank[i], i))
        return [self.ids[i] for i in (best if k is None else best[:k])]

    def cited_by(self, full_name: str, k: int | None = None) -> list[str]:
        return self._names(self._in.get(self.row(full_name), []), k)

    def links_to(self, full_name: str, k: int | None = None) -> list[str]:
        return self._names(self._out.get(self.row(full_name), []), k)

    def related(self, full_name: str, k: int = 5) -> list[str]:
        """Repositories that belong together: linked directly (1 point), or listed side by side in the same
        README (co-citation). A README with many links says little about any pair, so it gives 1 / its links."""
        me = self.row(full_name)
        score: dict[int, float] = {}
        for i in {*self._in.get(me, []), *self._out.get(me, [])}:
            score[i] = 1.0
        for lister in self._in.get(me, []):
            for i in self._out[lister]:
                if i != me:
                    score[i] = score.get(i, 0.0) + 1 / len(self._out[lister])
        return [self.ids[i] for i in sorted(score, key=lambda i: (-score[i], -self.pagerank[i], i))[:k]]
