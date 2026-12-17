"""The link graph: link extraction, PageRank and HITS against networkx and by hand, popularity re-ranking."""
import networkx as nx
import numpy as np
import pytest

from discovery.graph.build import LinkGraph, extract_links, merge_links, read_links, repo_links, write_links
from discovery.graph.centrality import hits, pagerank
from discovery.rank.popularity import log_scale, popularity_scores, rerank

# the small site of the lecture: 7 pages, 6 links, one of the pages is never linked to
PAGES = ["w/home", "x/news", "y/programs", "z/computing", "a/ai", "b/data", "c/lab"]
SITE = [("w/home", "x/news"), ("w/home", "y/programs"), ("y/programs", "z/computing"), ("z/computing", "a/ai"),
        ("z/computing", "b/data"), ("a/ai", "c/lab")]


def test_links_are_normalised():
    text = ("See [x](https://github.com/Acme/Stock.git), http://www.github.com/acme/stock/tree/main/docs#usage, "
            "git@github.com/other/pos?tab=readme and https://github.com/last/one.")
    assert repo_links(text) == {"acme/stock", "other/pos", "last/one"}
    assert repo_links("https://gist.github.com/me/123 https://raw.github.com/me/repo https://github.com/topics") == set()
    assert repo_links("") == repo_links(None) == set()


def test_extract_keeps_links_between_corpus_repositories():
    records = [{"full_name": "a/one", "readme": "github.com/B/Two github.com/b/two.git github.com/a/one github.com/x/out"},
               {"full_name": "b/Two", "readme": None}, {"full_name": "not/kept", "readme": "github.com/a/one"}]
    assert extract_links(records, ["a/one", "b/Two"]) == [("a/one", "b/Two")]


def test_graph_drops_self_same_owner_and_unknown():
    g = LinkGraph(["a/1", "a/2", "b/1"], [("a/1", "a/1"), ("a/1", "a/2"), ("a/1", "B/1"), ("a/1", "b/1"), ("a/1", "z/9")])
    assert g.links() == [("a/1", "b/1")]
    assert LinkGraph(["a/1", "a/2"], [("a/1", "a/2")], same_owner=True).n_edges == 1


def test_degrees_match_the_lecture_table():
    g = LinkGraph(PAGES, SITE)
    assert g.in_degree.tolist() == [0, 1, 1, 1, 1, 1, 1]
    assert g.out_degree.tolist() == [2, 0, 1, 2, 1, 0, 0]


def _random_graph(n=200, m=900, seed=42):
    rng = np.random.default_rng(seed)
    e = np.unique(np.column_stack([rng.integers(0, n // 2, m), rng.integers(0, n, m)]), axis=0)   # half have no out-link
    e = e[e[:, 0] != e[:, 1]]
    g = nx.DiGraph()
    g.add_nodes_from(range(n))
    g.add_edges_from(e.tolist())
    return n, e[:, 0], e[:, 1], g


def test_pagerank_equals_networkx():
    n, src, dst, g = _random_graph()
    r, steps = pagerank(n, src, dst)
    want = nx.pagerank(g, alpha=0.85, tol=1e-12, max_iter=500)
    assert np.allclose(r, [want[i] for i in range(n)], atol=1e-8)
    assert r.sum() == pytest.approx(1) and 1 < steps < 200


def test_hits_equals_networkx():
    n, src, dst, g = _random_graph()
    h, a, _ = hits(n, src, dst)
    want_h, want_a = nx.hits(g, max_iter=2000, tol=1e-12)
    assert np.allclose(h, [want_h[i] for i in range(n)], atol=1e-6)
    assert np.allclose(a, [want_a[i] for i in range(n)], atol=1e-6)


def test_pagerank_by_hand():
    # two repositories link to the third, which links nowhere: r3 = 0.05 + 0.85 * (r1 + r2 + r3 / 3), r1 = r2
    r, _ = pagerank(3, np.array([0, 1]), np.array([2, 2]))
    assert r[0] == pytest.approx(r[1]) and r[2] == pytest.approx(0.05 + 0.85 * (2 * r[0] + r[2] / 3))


def test_no_links_at_all():
    g = LinkGraph(["a/1", "b/1"], [])
    assert g.pagerank.tolist() == [0.5, 0.5] and g.hubs.tolist() == [0, 0] and g.ranks["pagerank"].tolist() == [0, 0]
    assert g.related("a/1") == [] and g.cited_by("nobody/here") == []
    assert len(LinkGraph([], []).pagerank) == 0


def test_hub_and_authority_are_different_things():
    ids = ["l/list", "m/list", "x/tool", "y/tool", "z/alone"]
    g = LinkGraph(ids, [("l/list", "x/tool"), ("l/list", "y/tool"), ("m/list", "x/tool")])
    assert g.ranks["hub"].tolist() == [1, 2, 0, 0, 0] and g.ranks["authority"].tolist() == [0, 0, 1, 2, 0]
    assert g.cited_by("X/Tool") == ["l/list", "m/list"] and g.links_to("l/list") == ["x/tool", "y/tool"]


def test_related_prefers_direct_links_then_short_lists():
    ids = ["l/short", "l2/long", "a/me", "b/near", "c/far", "d/far", "e/far"]
    g = LinkGraph(ids, [("l/short", "a/me"), ("l/short", "b/near"),
                        *[("l2/long", x) for x in ("a/me", "c/far", "d/far", "e/far")]])
    assert g.related("a/me", 3) == ["l/short", "l2/long", "b/near"]


def test_merge_replaces_refetched_sources(tmp_path):
    merged = merge_links([("a/1", "b/1"), ("c/1", "b/1")], {"A/1": ["d/1"]})
    assert merged == [("A/1", "d/1"), ("c/1", "b/1")]
    assert read_links(write_links(merged, tmp_path / "l.csv")) == merged
    assert read_links(tmp_path / "none.csv") == []


def test_popularity_scale_and_rerank():
    assert log_scale([0, 9, 99]).tolist() == pytest.approx([0, 0.5, 1]) and log_scale([3, 3]).tolist() == [0, 0]
    p = popularity_scores([0, 99], [0, 9], [0.1, 0.4], {"stars": 0.4, "forks": 0.2, "pagerank": 0.4})
    assert p.tolist() == pytest.approx([0, 1])
    with pytest.raises(ValueError):
        popularity_scores([1], [1], [1], {"stars": 0})
    found = [{"doc_id": "a", "score": 10.0}, {"doc_id": "b", "score": 9.5}, {"doc_id": "c", "score": 2.0}]
    assert [h["doc_id"] for h in rerank(found, {"b": 1.0, "c": 1.0}, 0.8)] == ["b", "a", "c"]      # c stays last
    assert [h["doc_id"] for h in rerank(found, {"c": 1.0}, 1.0)] == ["a", "b", "c"]
    assert rerank([], {}) == []
