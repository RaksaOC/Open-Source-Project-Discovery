"""The V2 admin end to end on SQLite with a fake GitHub: seed V1, add a slice, discover, fetch, build a version,
validate, publish, roll back, snapshot. The queue rules (retries, stale jobs) are checked on their own."""
from __future__ import annotations

import json
import zipfile
from datetime import timedelta

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from app.admin import domain as d
from app.admin.container import build_admin
from app.admin.db import crawl_jobs, make_engine, migrate, utcnow
from app.admin.seed import plan_slices, seed
from app.settings import Settings
from discovery.search import SearchEngine
from main import create_app

WORDS = ("This project is a small and simple application that you can run on your own machine. It shows how "
         "the parts fit together and how the data moves from the form to the database and back again. ")


def readme(topic: str) -> str:
    return f"# {topic}\n\n{topic} built for learning. " + WORDS * 2


V1 = [("acme/stockroom", "Inventory management with nestjs", ["inventory management|nestjs"], 40),
      ("acme/pos", "Point of sale with react and express", ["point of sale|express"], 12),
      ("acme/school", "School management in laravel", ["school management|laravel"], 7)]

PLAN = '''piece_id,domain,framework,stars_lo,stars_hi,created,count,take,query
p000,inventory management,nestjs,5,,,43,43,"x"
p001,point of sale,express,5,,,40,30,"x"
p002,school management,laravel,5,,,20,20,"x"
p003,other,,5,,,300,10,"""game"" archived:false"
'''


def item(name: str, stars: int, gid: int, pushed: str = "2026-11-01T00:00:00Z") -> dict:
    return {"id": gid, "full_name": name, "name": name.split("/")[1], "html_url": f"https://github.com/{name}",
            "description": f"{name.split('/')[1]} recipe planner app", "topics": ["recipes"], "language": "Python",
            "stargazers_count": stars, "forks_count": 1, "open_issues_count": 0, "license": {"spdx_id": "MIT"},
            "created_at": "2025-01-01T00:00:00Z", "pushed_at": pushed, "fork": False, "archived": False}


class FakeGitHub:
    """Search answers from a fixed list of repositories, filtered by the query's star range."""

    def __init__(self, repos: list[dict]):
        self.repos, self.calls = repos, {"count": 0, "search": 0, "details": 0}

    def _in(self, query: str) -> list[dict]:
        star = query.rsplit("stars:", 1)[1]
        lo, hi = (int(star[2:]), None) if star.startswith(">=") else map(int, star.split(".."))
        return [r for r in self.repos if r["stargazers_count"] >= lo and (hi is None or r["stargazers_count"] <= hi)]

    def count(self, query):
        self.calls["count"] += 1
        return len(self._in(query))

    def search(self, query):
        self.calls["search"] += 1
        return iter(self._in(query)[:1000])

    def details(self, full_name):
        self.calls["details"] += 1
        text = "" if full_name.endswith("/empty") else readme(full_name.split("/")[1] + " recipe planner")
        return {"readme": text, "languages": {"Python": 100}, "contributors": [{"login": "a", "type": "User"}]}

    def item(self, full_name):
        return next((r for r in self.repos if r["full_name"] == full_name), None)

    def quota(self):
        return {"search": 29, "core": 4999}


@pytest.fixture
def env(tmp_path):
    data = tmp_path / "data"
    rows = [{"full_name": n, "url": f"https://github.com/{n}", "name": n.split("/")[1], "description": desc,
             "readme": readme(desc), "topics": [], "languages": json.dumps({"TypeScript": 10}), "language": "TypeScript",
             "technologies": [], "complexity": "not specified", "stars": s, "forks": 1, "open_issues": 0,
             "license": "MIT", "created_at": "2024-01-01T00:00:00Z", "pushed_at": "2026-01-01T00:00:00Z",
             "contributors": ["a"], "found_by": sel, "selected_by": sel, "readme_raw_chars": 500,
             "english_share": 0.4, "words": 80} for n, desc, sel, s in V1]
    (data / "processed").mkdir(parents=True)
    corpus_path = data / "processed" / "corpus.parquet"
    pd.DataFrame(rows).to_parquet(corpus_path)
    SearchEngine.build(pd.DataFrame(rows), semantic=False, log=lambda _: None).save(data / "index")
    plan = tmp_path / "slices.csv"
    plan.write_text(PLAN)
    settings = Settings(index_dir=data / "index", corpus_path=corpus_path, semantic=False,
                        database_url=f"sqlite:///{tmp_path / 'admin.db'}", indexes_dir=data / "indexes",
                        snapshots_dir=data / "snapshots")
    admin = build_admin(settings)
    migrate(admin.engine)
    seed(admin, corpus_path, data / "index", plan, log=lambda _: None)
    gh = FakeGitHub([item(f"cook/r{i}", 5 + i * 30, 1000 + i) for i in range(40)]
                    + [item("cook/empty", 9, 999)])
    worker = admin.worker(gh, log=lambda _: None, queries=["recipe planner", "inventory nestjs", "school laravel"])
    return settings, admin, worker, gh


def drain(worker) -> int:
    n = 0
    while worker.run_once():
        n += 1
    return n


def test_plan_becomes_slices(tmp_path):
    (tmp_path / "p.csv").write_text(PLAN)
    rows, keys = plan_slices(tmp_path / "p.csv")
    assert [(r["domain"], r["framework"], r["quota"]) for r in rows][-1] == ("other", "game", 10)
    assert keys["other|p003"] == ("other", "game")


def test_seed_loads_v1(env):
    _, admin, _, _ = env
    o = admin.corpus.overview()
    assert o["counts"]["ok"] == 3 and len(o["slices"]) == 4
    assert {s.name: s.kept for s in o["slices"]}["inventory management × nestjs"] == 1
    assert admin.indexes.active() == "v1"
    assert admin.release.overview()["pending"] == {"added": 0, "updated": 0, "removed": 0}


def test_slice_rules(env):
    _, admin, _, _ = env
    with pytest.raises(Exception, match="already exists"):
        admin.corpus.add_slice("Inventory  Management", "NestJS", 5, 10, discover=False)
    with pytest.raises(Exception, match="quota"):
        admin.corpus.add_slice("recipes", "flask", 5, 0, discover=False)
    s, run = admin.corpus.add_slice("Recipe Planner", "Flask", 5, 12, discover=False)
    assert (s.domain, s.framework, run) == ("recipe planner", "flask", None)
    assert d.search_query(s, ["name", "readme"]) == '"recipe planner" flask archived:false fork:false in:name,readme stars:>=5'


def test_star_split_keeps_every_piece_under_the_cap(env, monkeypatch):
    _, admin, worker, gh = env
    monkeypatch.setattr("app.admin.worker.PER_QUERY_CAP", 8)
    s, _ = admin.corpus.add_slice("recipe planner", "flask", 5, 12, discover=False)
    pieces = worker.pieces(s)
    assert sum(n for *_, n in pieces) == 41 and all(n <= 8 for *_, n in pieces)
    assert pieces[0][0] == 5 and all(a[1] + 1 == b[0] for a, b in zip(pieces, pieces[1:]))   # no gaps


def test_add_slice_discover_fetch_build_publish_rollback(env):
    settings, admin, worker, gh = env
    s, run = admin.corpus.add_slice("recipe planner", "flask", 5, 12, discover=True)
    assert drain(worker) == 1 + 12                                     # one discovery, then a fetch per sampled repo
    runs = admin.pipeline.runs()
    assert runs[0].id == run and runs[0].status == "done" and runs[0].counts == {"done": 13}
    kept = admin.corpus_store.slice(s.id).kept
    dropped = admin.corpus_store.counts()["dropped"]
    assert kept + dropped == 12 and admin.corpus_store.slice(s.id).github_total == 41
    assert admin.release.overview()["pending"]["added"] == kept

    # discovering again: nothing new to fetch (all kept ones are fresh)
    admin.corpus.discover([s.id])
    assert drain(worker) == 1 and gh.calls["details"] == 12

    v, _ = admin.release.build(semantic=False)
    with pytest.raises(Exception, match="already being built"):
        admin.release.build(semantic=False)
    drain(worker)
    v2 = admin.releases.version(v.name)
    assert v2.status == "ready" and v2.corpus_count == 3 + kept and v2.validation["passed"]
    assert v2.validation["agreement"]["with"] == "v1"

    with TestClient(create_app(settings)) as c:
        assert c.get("/api/health").json()["index_version"] == "v1"
        assert c.post(f"/api/admin/versions/{v.name}/publish").json()["status"] == "active"
        assert admin.indexes.active() == v.name
        rel = c.get("/api/admin/release").json()
        assert rel["active"] == v.name and rel["pending"] == {"added": 0, "updated": 0, "removed": 0}
        assert [x["status"] for x in rel["versions"]] == ["active", "ready"]
        assert c.post("/api/admin/versions/v1/publish").json()["status"] == "active"     # rollback
        assert c.post("/api/admin/versions/v1/publish").status_code == 409

        snap = c.post("/api/admin/snapshots", json={"note": "test", "include_indexes": True}).json()
        assert snap["id"] == "corpus-v1" and snap["repo_count"] == 3 + kept
        z = c.get(f"/api/admin/snapshots/{snap['id']}/download")
        assert z.status_code == 200
        names = zipfile.ZipFile(__import__("io").BytesIO(z.content)).namelist()
        assert "corpus-v1/corpus.parquet" in names and "corpus-v1/index/manifest.json" in names


def test_excluded_repo_stays_excluded_and_leaves_the_build(env):
    _, admin, worker, _ = env
    admin.corpus.set_excluded("acme/pos", True)
    assert admin.corpus_store.counts()["excluded"] == 1
    assert admin.release.overview()["pending"]["removed"] == 1
    assert "acme/pos" not in set(admin.corpus_store.export()["full_name"])
    admin.corpus.set_excluded("acme/pos", False)
    assert admin.corpus_store.repo("acme/pos").status == "ok"


def test_queue_retries_then_fails_and_requeues_stale_jobs(env):
    _, admin, worker, gh = env
    q = admin.queue
    run = q.start_run("refetch", "t")
    q.enqueue(run, [{"type": "fetch", "target": "acme/stockroom", "payload": {}}])
    gh.item = lambda name: (_ for _ in ()).throw(RuntimeError("GitHub 502"))
    assert worker.run_once()
    job = q.jobs(None, run, 0, 5)[1][0]
    assert (job.status, job.attempts) == ("pending", 1) and "502" in job.error
    assert not worker.run_once()                                      # waiting out the back-off
    for _ in range(2):
        with admin.engine.begin() as c:
            c.execute(update(crawl_jobs).values(scheduled_at=utcnow() - timedelta(seconds=1)))
        worker.run_once()
    job = q.jobs(None, run, 0, 5)[1][0]
    assert (job.status, job.attempts) == ("failed", 3)
    assert admin.pipeline.runs()[0].status == "done"
    admin.pipeline.retry(job.id)
    assert q.jobs("pending", run, 0, 5)[0] == 1

    taken = q.claim("w1")
    with admin.engine.begin() as c:
        c.execute(update(crawl_jobs).values(heartbeat_at=utcnow() - d.LEASE - timedelta(minutes=1)))
    assert q.requeue_stale() == 1 and q.claim("w2").id == taken.id


def test_admin_routes(env):
    settings, admin, worker, _ = env
    with TestClient(create_app(settings)) as c:
        corpus = c.get("/api/admin/corpus").json()
        assert corpus["repos"] == 3 and corpus["domains"] == ["inventory management", "point of sale", "school management"]
        r = c.post("/api/admin/slices", json={"domain": "recipe planner", "framework": "flask", "quota": 5})
        assert r.status_code == 201 and r.json()["name"] == "recipe planner × flask"
        # the GitHub search discovery runs for the slice, so the admin can open it on github.com
        assert r.json()["search_query"].startswith('"recipe planner" flask archived:false fork:false in:')
        assert all(s["search_query"] for s in c.get("/api/admin/corpus").json()["slices"])
        sid0 = corpus["slices"][0]["id"]
        kept = c.get("/api/admin/repos", params={"slice_id": sid0, "status": "ok"}).json()
        assert kept["total"] == corpus["slices"][0]["kept"]                   # what the slice sheet lists
        assert c.post("/api/admin/slices", json={"domain": "recipe planner", "framework": "flask"}).status_code == 409
        sid = r.json()["id"]
        assert c.patch(f"/api/admin/slices/{sid}", json={"status": "paused"}).json()["status"] == "paused"
        p = c.get("/api/admin/pipeline").json()
        assert p["runs"][0]["label"] == "Discover recipe planner × flask" and p["counts"] == {"pending": 1}
        jobs = c.get("/api/admin/jobs", params={"status": "pending"}).json()
        assert jobs["total"] == 1
        assert c.post(f"/api/admin/jobs/{jobs['items'][0]['id']}/cancel").status_code == 204
        repos = c.get("/api/admin/repos", params={"q": "school"}).json()
        assert repos["total"] == 1 and repos["items"][0]["slices"] == ["school management × laravel"]
        detail = c.get("/api/admin/repos/acme/school").json()                 # what the side panel shows
        assert detail["slices"] == ["school management × laravel"] and detail["forks"] == 1 and detail["license"] == "MIT"
        assert detail["url"] == "https://github.com/acme/school" and detail["links"] is None and detail["related"] == []
        assert c.get("/api/admin/repos/no/body").status_code == 404
        assert c.patch("/api/admin/repos/acme/school", json={"excluded": True}).json()["status"] == "excluded"
        assert c.post("/api/admin/repos/acme/school/refetch").status_code == 202
        assert c.get("/api/admin/snapshots/nope/download").status_code == 404


def test_admin_off_without_database(tmp_path):
    with TestClient(create_app(Settings(database_url=None, indexes_dir=tmp_path, index_dir=tmp_path,
                                        corpus_path=tmp_path / "x.parquet"))) as c:
        assert c.get("/api/admin/corpus").status_code == 503


def test_rename_and_delete_a_domain_or_framework(env):
    settings, admin, worker, _ = env
    svc = admin.corpus
    assert svc.rename_axis("framework", "laravel", "Laravel 11") == 1
    assert admin.corpus_store.find_slice("school management", "laravel 11") is not None
    svc.rename_axis("framework", "laravel 11", "express")                  # would clash only if the domain had express
    assert admin.corpus_store.find_slice("school management", "express") is not None
    with pytest.raises(Exception, match="already exists"):
        svc.rename_axis("domain", "school management", "point of sale")    # point of sale × express exists
    with pytest.raises(Exception, match="kept for unrelated"):
        svc.rename_axis("domain", "school management", "other")
    assert svc.rename_axis("topic", "game", "Games") == 1

    n, dropped = svc.delete_axis("domain", "school management")
    assert (n, dropped) == (1, 1)                                          # acme/school had no other slice
    school = admin.corpus_store.repo("acme/school")
    assert school.status == "dropped" and school.drop_reason == d.ORPHANED
    assert admin.release.overview()["pending"]["removed"] == 1
    assert admin.corpus_store.known([(None, "acme/school")]) == {"acme/school": ("orphaned", "2026-01-01T00:00:00Z")}

    with TestClient(create_app(settings)) as c:
        assert c.patch("/api/admin/axes/framework/nestjs", json={"name": "nest"}).json() == {"slices": 1, "dropped": 0}
        assert c.delete("/api/admin/axes/framework/nope").status_code == 404
        assert c.delete("/api/admin/axes/framework/nest").json() == {"slices": 1, "dropped": 1}
        assert c.get("/api/admin/corpus").json()["domains"] == ["point of sale"]


def test_add_a_domain_framework_or_topic(env):
    settings, admin, worker, _ = env
    svc = admin.corpus
    made, run = svc.add_axis("domain", "Recipe Planner", 5, 20, discover=True)
    assert sorted(s.name for s in made) == ["recipe planner × express", "recipe planner × laravel", "recipe planner × nestjs"]
    assert run is not None and admin.pipeline.runs()[0].counts == {"pending": 3}
    made, _ = svc.add_axis("framework", "flask", 5, 20, discover=False)
    assert len(made) == 4                                         # one per domain, the new one included
    assert len(svc.add_axis("topic", "weather app", 5, 20, discover=False)[0]) == 1
    with pytest.raises(Exception, match="already exists"):
        svc.add_axis("framework", "flask", 5, 20, discover=False)
    with pytest.raises(Exception, match="kept for unrelated"):
        svc.add_axis("domain", "other", 5, 20, discover=False)
    with TestClient(create_app(settings)) as c:
        r = c.post("/api/admin/axes", json={"axis": "framework", "name": "django", "discover": False})
        assert r.status_code == 201 and len(r.json()["slices"]) == 4 and r.json()["run_id"] is None


def test_fetched_readme_links_reach_the_next_version(env):
    settings, admin, worker, gh = env
    details = gh.details
    gh.details = lambda name: details(name) | {"readme": readme("recipe planner") + "\nSee https://github.com/Acme/Stockroom."}
    admin.corpus.add_slice("recipe planner", "flask", 5, 3, discover=True)
    drain(worker)
    assert admin.corpus_store.links() and all(t == ["acme/stockroom"] for t in admin.corpus_store.links().values())
    n = len(admin.corpus_store.links())
    admin.corpus_store.set_links("cook/r1", ["acme/pos"])                                   # a refetch replaces, not adds
    admin.corpus_store.set_links("cook/r1", [])
    assert admin.corpus_store.links()["cook/r1"] == []

    v, _ = admin.release.build(semantic=False)
    drain(worker)
    graph = SearchEngine.load(admin.indexes.path(v.name), semantic=False).graph
    ok = set(admin.corpus_store.export()["full_name"]) - {"cook/r1"}
    assert set(graph.cited_by("acme/stockroom")) == {s for s in admin.corpus_store.links() if s in ok} and n >= 1
