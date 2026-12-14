"""Domain: the shapes the API returns and the rules that don't depend on HTTP or on files.

The frontend has the same shapes in src/domain/search.ts (and maps them in src/data/api/). Keep them in step.
"""
import re
from typing import Literal

from pydantic import BaseModel

Method = Literal["boolean", "tfidf", "bm25", "semantic", "hybrid"]
METHOD_ORDER: list[Method] = ["hybrid", "bm25", "semantic", "tfidf", "boolean"]   # the frontend's tab order
FALLBACK_METHOD: Method = "bm25"   # used when the preferred default (hybrid) isn't loaded


class Health(BaseModel):
    ok: bool                       # the API can search: index loaded
    index_ready: bool
    methods: list[Method]          # the methods that can answer right now
    default_method: Method | None
    corpus_size: int
    built_at: str | None           # when the index was built
    errors: dict[str, str]         # what is missing and how to fix it (index, semantic, ...)
    index_version: str | None = None   # the published version (data/indexes/active.json); None: the V1 folder


class MethodInfo(BaseModel):
    id: Method
    title: str
    description: str
    available: bool
    reason: str | None             # why it isn't available
    settings: dict


class Result(BaseModel):
    rank: int
    full_name: str
    url: str
    description: str
    snippet: str                   # one README sentence, preferably one with a query word
    topics: list[str]
    language: str
    technologies: list[str]
    complexity: str
    license: str
    stars: int
    forks: int
    pushed_at: str
    score: float                   # the method's own score: only comparable within one method
    matched: list[str]             # query words found in the repository
    ranks: dict[str, int | None]   # hybrid: rank in the BM25 and semantic top 50 (None = not in it)


class SearchResponse(BaseModel):
    query: str
    method: Method
    terms: list[str]               # the query after the shared tokenizer: what every method actually matches
    results: list[Result]
    took_ms: float



class RepoCard(BaseModel):
    """A repository with no score: what browsing the corpus (no query) returns."""
    full_name: str
    url: str
    description: str
    snippet: str                   # the README's first sentence
    topics: list[str]
    language: str
    technologies: list[str]
    complexity: str
    license: str
    stars: int
    forks: int
    pushed_at: str


class BrowseResponse(BaseModel):
    total: int                     # repositories that pass the filters
    offset: int
    items: list[RepoCard]          # most stars first
    technologies: list[tuple[str, int]]   # every technology in the filtered set, with its count
    languages: list[tuple[str, int]]      # every language, counted with the other filters applied


def pick_default(preferred: str, available: list[str]) -> Method | None:
    """The configured default if it loaded, else BM25, else whatever there is."""
    for m in (preferred, FALLBACK_METHOD, *METHOD_ORDER):
        if m in available:
            return m  # type: ignore[return-value]
    return None


_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")


def snippet(readme: str, words: list[str], max_chars: int = 220) -> str:
    """The first README sentence that holds a matched word (else the first sentence), cut at max_chars."""
    sentences = [s.strip() for s in _SENTENCE.split(readme or "") if len(s.strip()) > 20]
    if not sentences:
        return ""
    lower = [w.lower() for w in words]
    best = next((s for s in sentences if any(w in s.lower() for w in lower)), sentences[0])
    return best if len(best) <= max_chars else best[: max_chars - 1].rsplit(" ", 1)[0] + "…"
