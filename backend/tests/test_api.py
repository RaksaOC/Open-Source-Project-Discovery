"""The API end to end on a tiny corpus: the real method classes, built in memory, served through the real routes.
Only BM25 is wired in so far; the other four are reported as unavailable. When you wire in a method, add it to
the lists below (the health methods, the parametrized search and the round trip)."""
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.domain import pick_default, snippet
from app.repositories import RepoRepository
from app.settings import Settings
from discovery.search import SearchEngine
from main import create_app

ROWS = [
    ("acme/stockroom", "Inventory management for small shops", ("inventory management system with nestjs and postgresql. "
     "Track stock across warehouses and print reports."), ["inventory", "nestjs"], 40),
    ("acme/pos", "Point of sale app", "A simple point of sale app built with react and express for a small shop.", ["pos"], 12),
    ("acme/school", "School management in Laravel", "Manage students, attendance and grades with laravel.", [], 7),
    ("acme/chat", "Chat app", "Real-time chat application using flutter and firebase for mobile phones.", ["flutter"], 3),
]

TECH = {"acme/stockroom": ["nestjs", "postgresql"], "acme/pos": ["react", "express"], "acme/school": ["laravel"],
        "acme/chat": ["flutter"]}
LANG = {"acme/school": "PHP", "acme/chat": "not specified"}


@pytest.fixture(scope="module")
def corpus(tmp_path_factory):
    df = pd.DataFrame([{
        "full_name": n, "url": f"https://github.com/{n}", "name": n.split("/")[1], "description": d, "readme": r,
        "topics": t, "language": LANG.get(n, "TypeScript"), "technologies": TECH[n], "complexity": "not specified",
        "license": "MIT", "stars": s, "forks": 1, "pushed_at": "2026-01-01T00:00:00Z"} for n, d, r, t, s in ROWS])
    path = tmp_path_factory.mktemp("data") / "corpus.parquet"
    df.to_parquet(path)
    return df, path


@pytest.fixture(scope="module")
def client(corpus, tmp_path_factory):
    df, path = corpus
    index = tmp_path_factory.mktemp("index")
    SearchEngine.build(df, semantic=False, log=lambda _: None).save(index)
    app = create_app(Settings(index_dir=index, corpus_path=path, semantic=False, database_url=None,
                              indexes_dir=index.parent / "no-indexes"))
    with TestClient(app) as c:
        yield c


def test_health_reports_what_is_loaded(client):
    h = client.get("/api/health").json()
    assert h["ok"] and h["index_ready"] and h["corpus_size"] == 4
    assert h["methods"] == ["boolean", "tfidf", "bm25"]
    assert h["default_method"] == "bm25"            # hybrid preferred, not built -> BM25
    assert "hybrid" in h["errors"]


def test_methods_list_every_method_with_its_state(client):
    ms = {m["id"]: m for m in client.get("/api/methods").json()}
    assert list(ms) == ["hybrid", "bm25", "semantic", "tfidf", "boolean"]
    assert ms["bm25"]["available"] and ms["bm25"]["settings"]["k1"] == 1.5
    assert not ms["hybrid"]["available"] and ms["hybrid"]["reason"]


@pytest.mark.parametrize("method", ["boolean", "tfidf", "bm25"])
def test_search_finds_the_inventory_repo(client, method):
    r = client.get("/api/search", params={"q": "inventory nestjs postgresql", "method": method}).json()
    assert r["method"] == method and r["terms"] == ["inventory", "nestjs", "postgresql"]
    top = r["results"][0]
    assert top["full_name"] == "acme/stockroom" and top["rank"] == 1
    assert top["matched"] == ["inventory", "nestjs", "postgresql"]
    assert "inventory" in top["snippet"].lower() and top["stars"] == 40


def test_search_uses_the_default_method(client):
    assert client.get("/api/search", params={"q": "point of sale react"}).json()["method"] == "bm25"


def test_unavailable_method_is_503(client):
    res = client.get("/api/search", params={"q": "chat flutter", "method": "hybrid"})
    assert res.status_code == 503 and "Hybrid" in res.json()["detail"]


def test_stop_word_query_is_422(client):
    assert client.get("/api/search", params={"q": "the and of"}).status_code == 422


def test_bad_method_and_k_are_422(client):
    assert client.get("/api/search", params={"q": "chat", "method": "magic"}).status_code == 422
    assert client.get("/api/search", params={"q": "chat", "k": 500}).status_code == 422


def test_missing_index_still_starts(corpus, tmp_path):
    app = create_app(Settings(index_dir=tmp_path, corpus_path=corpus[1], semantic=False, database_url=None,
                              indexes_dir=tmp_path / "no-indexes"))
    with TestClient(app) as c:
        h = c.get("/api/health").json()
        assert not h["ok"] and "index" in h["errors"]
        assert c.get("/api/search", params={"q": "chat"}).status_code == 503


def test_engine_round_trip_keeps_the_ranking(corpus, tmp_path):
    df, _ = corpus
    built = SearchEngine.build(df, semantic=False, log=lambda _: None)
    loaded = SearchEngine.load(built.save(tmp_path), semantic=False)
    for m in ("boolean", "tfidf", "bm25"):
        assert built.search("school laravel", m, 4) == loaded.search("school laravel", m, 4)


def test_domain_rules():
    assert pick_default("hybrid", ["bm25", "hybrid"]) == "hybrid"
    assert pick_default("hybrid", ["tfidf", "bm25"]) == "bm25"
    assert pick_default("hybrid", []) is None
    text = "Welcome to this project, it is great. It tracks inventory for warehouses and shops."
    assert snippet(text, ["inventory"]).startswith("It tracks inventory")
    assert snippet("", ["x"]) == ""


def test_repository_skips_unknown_ids(corpus):
    repos = RepoRepository(corpus[1])
    assert list(repos.get_many(["acme/pos", "nobody/else"])) == ["acme/pos"]


def test_browse_lists_the_corpus_by_stars(client):
    r = client.get("/api/repos").json()
    assert r["total"] == 4 and [x["full_name"] for x in r["items"]] == ["acme/stockroom", "acme/pos", "acme/school", "acme/chat"]
    assert "score" not in r["items"][0]
    assert dict(r["technologies"])["nestjs"] == 1
    assert dict(r["languages"]) == {"TypeScript": 2, "PHP": 1}       # "not specified" is not a language


def test_browse_filters_and_pages(client):
    r = client.get("/api/repos", params={"tech": ["react", "express"]}).json()
    assert [x["full_name"] for x in r["items"]] == ["acme/pos"]
    r = client.get("/api/repos", params={"lang": ["PHP", "TypeScript"], "min_stars": 10}).json()
    assert [x["full_name"] for x in r["items"]] == ["acme/stockroom", "acme/pos"]
    r = client.get("/api/repos", params={"offset": 1, "limit": 2}).json()
    assert r["total"] == 4 and [x["full_name"] for x in r["items"]] == ["acme/pos", "acme/school"]
    r = client.get("/api/repos", params={"tech": "django"}).json()
    assert r["total"] == 0 and dict(r["technologies"]) == {"django": 0}   # a chosen filter stays visible
    assert client.get("/api/repos", params={"limit": 0}).status_code == 422


# ---- link graph and popularity ------------------------------------------------------------------------
@pytest.fixture(scope="module")
def linked(corpus, tmp_path_factory):
    """The same corpus with three README links: chat is the most linked-to, stockroom links the most."""
    df, path = corpus
    df = df.assign(full_name=["a/stockroom", "b/pos", "c/school", "d/chat"])
    path = tmp_path_factory.mktemp("linked") / "corpus.parquet"
    df.to_parquet(path)
    links = [("a/stockroom", "d/chat"), ("b/pos", "d/chat"), ("a/stockroom", "c/school")]
    index = tmp_path_factory.mktemp("linked-index")
    SearchEngine.build(df, semantic=False, log=lambda _: None, links=links).save(index)
    app = create_app(Settings(index_dir=index, corpus_path=path, semantic=False, database_url=None,
                              indexes_dir=index.parent / "no-indexes"))
    with TestClient(app) as c:
        yield c


def test_results_say_who_links_to_them(linked):
    r = linked.get("/api/search", params={"q": "chat flutter", "method": "bm25"}).json()
    top = r["results"][0]
    assert not r["popular"] and top["popularity"] is None
    assert top["links"] == {"cited_by": 2, "links_to": 0, "pagerank_rank": 1, "authority_rank": 1, "hub_rank": None,
                            "cited_by_top": ["a/stockroom", "b/pos"]}
    assert {x["full_name"] for x in top["related"]} == {"a/stockroom", "b/pos", "c/school"}


def test_popular_changes_the_score_not_the_matches(linked):
    q = {"q": "app small shop management", "method": "bm25"}
    plain = linked.get("/api/search", params=q).json()["results"]
    mixed = linked.get("/api/search", params=q | {"popular": True}).json()
    assert mixed["popular"] and {r["full_name"] for r in mixed["results"]} == {r["full_name"] for r in plain}
    assert all(0 <= r["popularity"] <= 1 and 0 <= r["score"] <= 1 for r in mixed["results"])
    scores = [r["score"] for r in mixed["results"]]
    assert scores == sorted(scores, reverse=True) and [r["rank"] for r in mixed["results"]] == list(range(1, len(plain) + 1))


def test_browse_sorts_by_the_graph(linked):
    names = lambda **p: [x["full_name"] for x in linked.get("/api/repos", params=p).json()["items"]]
    assert names() == ["a/stockroom", "b/pos", "c/school", "d/chat"]                 # stars
    assert names(sort="pagerank") == ["d/chat", "c/school"]                           # only repositories with links
    assert names(sort="hubs") == ["a/stockroom", "b/pos"]
    assert names(sort="hubs", lang="TypeScript", min_stars=20) == ["a/stockroom"]
    assert linked.get("/api/repos", params={"sort": "magic"}).status_code == 422


def test_index_without_links_uses_the_saved_ones(client, linked, corpus, tmp_path):
    built = SearchEngine.build(corpus[0], semantic=False, log=lambda _: None, links=[("acme/pos", "x/y")])
    assert built.manifest["graph"] == {"links": 0}
    out = built.save(tmp_path)
    (out / "links.csv").unlink()                                                      # an index from before the graph
    assert SearchEngine.load(out, semantic=False).graph.n_edges == 0                  # none of these repositories is in it
    assert client.get("/api/search", params={"q": "chat"}).json()["results"][0]["links"] is None


def test_words_are_loaded_before_the_first_search(corpus, tmp_path):
    from discovery.preprocess import text
    text._lemma.cache_clear()              # words other tests already looked up
    text._lemmatizer.cache_clear()
    with TestClient(create_app(Settings(index_dir=tmp_path, corpus_path=corpus[1], semantic=False, database_url=None,
                                        indexes_dir=tmp_path / "no-indexes"))):
        assert text._lemmatizer.cache_info().currsize == 1
