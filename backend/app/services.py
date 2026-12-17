"""Services: what the app does. No HTTP and no file reading here; they use the engine, domain and repositories."""
import time
from collections import Counter
from dataclasses import replace
from functools import cached_property

from discovery.config import load_config
from discovery.graph.build import LinkGraph
from discovery.preprocess.text import tokenize
from discovery.rank.popularity import popularity_scores, rerank
from discovery.search import METHODS, Match, SearchEngine
from discovery.search import MethodUnavailable as EngineMethodUnavailable

from . import domain
from .domain import BrowseResponse, Health, LinkInfo, MethodInfo, RelatedRepo, RepoCard, Result, SearchResponse
from .repositories import RepoRepository

TITLES = {"boolean": "Boolean", "tfidf": "TF-IDF", "bm25": "BM25", "semantic": "Semantic", "hybrid": "Hybrid"}
DESCRIPTIONS = {  # what each method does, in one line (its settings come from the index manifest)
    "boolean": "Every query word must appear (AND); if too few repos match, the ones with the most words (OR).",
    "tfidf": "Rare words count more; cosine similarity between the query and each repo.",
    "bm25": "Like TF-IDF, but repeated words saturate and long READMEs are normalised.",
    "semantic": "Compares meaning with a sentence-embedding model: “stock tracker” finds “inventory”.",
    "hybrid": "0.4 × BM25 + 0.6 × semantic over each one's top 50: exact words plus meaning.",
}


NS = "not specified"


def domain_title(method: str) -> str:
    return TITLES.get(method, method)


class IndexUnavailable(Exception):
    pass


class MethodUnavailable(Exception):
    pass


class EmptyQuery(Exception):
    pass


class MethodCatalog:
    def __init__(self, engine: SearchEngine | None, default_method: str):
        self.engine, self.preferred = engine, default_method

    @property
    def available(self) -> list[str]:
        return self.engine.available if self.engine else []

    @property
    def default(self) -> domain.Method | None:
        return domain.pick_default(self.preferred, self.available)

    def list(self) -> list[MethodInfo]:
        built = self.engine.manifest.get("methods", {}) if self.engine else {}
        errors = self.engine.errors if self.engine else {}
        return [MethodInfo(id=m, title=TITLES[m], description=DESCRIPTIONS[m], available=m in self.available,
                           reason=None if m in self.available else errors.get(m, "the index isn't loaded"),
                           settings=built.get(m, {}))
                for m in domain.METHOD_ORDER]


class LinkService:
    """What the README link graph says about a repository: who links to it, its ranks and its neighbours."""

    def __init__(self, engine: SearchEngine | None, repos: RepoRepository | None):
        self.graph = engine.graph if engine else LinkGraph([], [])
        self.repos = repos

    def info(self, full_name: str) -> LinkInfo | None:
        g = self.graph
        i = g.row(full_name)
        if i is None or g.in_degree[i] + g.out_degree[i] == 0:
            return None
        rank = {name: int(r[i]) or None for name, r in g.ranks.items()}
        return LinkInfo(cited_by=int(g.in_degree[i]), links_to=int(g.out_degree[i]), pagerank_rank=rank["pagerank"],
                        authority_rank=rank["authority"], hub_rank=rank["hub"], cited_by_top=g.cited_by(full_name, 3))

    def related(self, full_name: str, k: int = 4) -> list[RelatedRepo]:
        names = self.graph.related(full_name, k)
        found = self.repos.get_many(names) if self.repos else {}
        return [RelatedRepo(full_name=r.full_name, url=r.url, stars=r.stars,
                            description="" if r.description == NS else r.description)
                for r in (found[n] for n in names if n in found)]

    def order(self, sort: domain.BrowseSort) -> dict[str, int]:
        """Place per repository for a browse sort; repositories without one are left out."""
        ranks = self.graph.ranks["pagerank" if sort == "pagerank" else "hub"]
        return {d: int(r) for d, r in zip(self.graph.ids, ranks) if r}


class SearchService:
    POOL = 100    # with popularity: how many results the method gives before the re-ranking

    def __init__(self, engine: SearchEngine | None, repos: RepoRepository | None, catalog: MethodCatalog, max_k: int,
                 links: LinkService | None = None):
        self.engine, self.repos, self.catalog, self.max_k = engine, repos, catalog, max_k
        self.links = links or LinkService(engine, repos)
        self.mix = load_config()["popularity"]

    @cached_property
    def popularity(self) -> dict[str, float]:
        """Stars, forks and PageRank of every repository as one 0..1 score."""
        ids = self.engine.ids
        found = self.repos.get_many(ids)
        count = lambda field: [getattr(found[d], field) if d in found else 0 for d in ids]
        scores = popularity_scores(count("stars"), count("forks"), self.engine.graph.pagerank, self.mix["weights"])
        return dict(zip(ids, scores.tolist()))

    def _matches(self, q: str, method: str, k: int, popular: bool) -> list[Match]:
        if not popular:
            return self.engine.search(q, method, k)
        found = {m.doc_id: m for m in self.engine.search(q, method, self.POOL)}
        mixed = rerank([{"doc_id": m.doc_id, "score": m.score} for m in found.values()], self.popularity,
                       self.mix["relevance_weight"])
        return [replace(found[h["doc_id"]], score=h["score"]) for h in mixed[:k]]

    def search(self, query: str, method: str | None = None, k: int = 10, popular: bool = False) -> SearchResponse:
        if self.engine is None or self.repos is None:
            raise IndexUnavailable
        q = query.strip()
        terms = list(dict.fromkeys(tokenize(q)))
        if not terms:
            raise EmptyQuery("Every word in that query is a stop word. Try naming what you want to build.")
        method = method or self.catalog.default
        if method not in METHODS:
            raise MethodUnavailable(f"Unknown method {method!r}.")
        t0 = time.perf_counter()
        try:
            matches = self._matches(q, method, min(k, self.max_k), popular)
        except EngineMethodUnavailable as e:
            raise MethodUnavailable(f"{domain_title(method)} isn't available: {e}") from e
        repos = self.repos.get_many([m.doc_id for m in matches])
        results = []
        for m in matches:
            r = repos.get(m.doc_id)
            if r is None:  # index built from another corpus: skip rather than invent details
                continue
            results.append(Result(
                rank=len(results) + 1, full_name=r.full_name, url=r.url,
                description="" if r.description == "not specified" else r.description,
                snippet=domain.snippet(r.readme, m.terms), topics=r.topics, language=r.language,
                technologies=r.technologies, complexity=r.complexity, license=r.license, stars=r.stars,
                forks=r.forks, pushed_at=r.pushed_at, score=round(m.score, 6), matched=m.terms, ranks=m.ranks,
                links=self.links.info(r.full_name), related=self.links.related(r.full_name),
                popularity=round(self.popularity[r.full_name], 4) if popular else None))
        return SearchResponse(query=q, method=method, terms=terms, results=results, popular=popular,
                              took_ms=round((time.perf_counter() - t0) * 1000, 2))


class CorpusUnavailable(Exception):
    pass


class BrowseService:
    """The corpus without a query: filter by technology (all of them), language (any of them) and stars."""

    def __init__(self, repos: RepoRepository | None, links: LinkService | None = None):
        self.repos = repos
        self.links = links or LinkService(None, repos)

    def browse(self, techs: list[str], langs: list[str], min_stars: int = 0, offset: int = 0,
               limit: int = 24, sort: domain.BrowseSort = "stars") -> BrowseResponse:
        if self.repos is None:
            raise CorpusUnavailable
        rows = [r for r in self.repos.by_stars() if r.stars >= min_stars]
        if sort != "stars":                                # only what the graph can rank; stars break no ties here
            place = self.links.order(sort)
            rows = sorted((r for r in rows if r.full_name in place), key=lambda r: place[r.full_name])
        has_techs = [r for r in rows if all(t in r.technologies for t in techs)]
        hits = [r for r in has_techs if not langs or r.language in langs]
        # facets: technologies narrow the current set; languages are counted before the language filter (any-of)
        tech_n = Counter(t for r in hits for t in r.technologies)
        lang_n = Counter(r.language for r in has_techs if r.language and r.language != NS)
        for t in techs:
            tech_n.setdefault(t, 0)
        for lang in langs:
            lang_n.setdefault(lang, 0)
        order = lambda c: sorted(c.items(), key=lambda kv: (-kv[1], kv[0].lower()))
        items = [RepoCard(full_name=r.full_name, url=r.url, description="" if r.description == NS else r.description,
                          snippet=domain.snippet(r.readme, []), topics=r.topics, language=r.language,
                          technologies=r.technologies, complexity=r.complexity, license=r.license, stars=r.stars,
                          forks=r.forks, pushed_at=r.pushed_at, links=self.links.info(r.full_name),
                          related=self.links.related(r.full_name))
                 for r in hits[offset:offset + limit]]
        return BrowseResponse(total=len(hits), offset=offset, items=items, technologies=order(tech_n),
                              languages=order(lang_n))


class HealthService:
    def __init__(self, engine: SearchEngine | None, repos: RepoRepository | None, catalog: MethodCatalog,
                 load_errors: dict[str, str], version: str | None = None):
        self.engine, self.repos, self.catalog, self.load_errors = engine, repos, catalog, load_errors
        self.version = version

    def check(self) -> Health:
        ready = self.engine is not None and self.repos is not None
        errors = dict(self.load_errors)
        if self.engine:
            errors.update(self.engine.errors)
        return Health(ok=ready, index_ready=self.engine is not None, methods=self.catalog.available,
                      default_method=self.catalog.default, corpus_size=len(self.repos) if self.repos else 0,
                      built_at=self.engine.manifest.get("built_at") if self.engine else None, errors=errors,
                      index_version=self.version)
