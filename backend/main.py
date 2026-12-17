"""Open Source Project Discovery Engine API.

run:   uvicorn main:app --reload --port 8100        (from backend/, with src/ on the path: `pip install -e .`)
needs: data/processed/corpus.parquet (python -m discovery preprocess)
       data/index/                   (python -m discovery index; --no-semantic for Boolean, TF-IDF and BM25 only)
   or  data/indexes/active.json      a published version (V2 admin); then search serves data/indexes/vN/

Layers (same as every route: api -> services -> engine + repositories):
  app/api.py           HTTP: routes, status codes, error messages
  app/services.py      what the app does: search, the method list, health
  app/domain.py        the shapes the API returns and the rules that don't need HTTP or files
  app/repositories.py  the only code that reads the corpus file
  discovery/search.py  the only code that touches the search indexes (the notebooks' method classes)
  app/admin/           V2 admin (/api/admin/*), same layers: api -> services -> domain + ports <- adapters
"""
import logging
import pickle
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.admin.api import router as admin_router
from app.api import router
from app.repositories import RepoRepository
from app.services import BrowseService, HealthService, LinkService, MethodCatalog, SearchService
from app.settings import Settings
from discovery.preprocess.text import tokenize
from discovery.search import SearchEngine

log = logging.getLogger("discovery")


def _serve(app: FastAPI, settings: Settings, engine: SearchEngine | None, repos: RepoRepository | None,
           version: str | None) -> None:
    """Load the index and corpus (unless given) and swap in the search services. Requests in flight keep the old
    ones; the next request gets the new ones (dependencies read app.state each time)."""
    errors: dict[str, str] = {}
    index_dir, corpus_path = settings.index_dir, settings.corpus_path
    if version is not None:
        index_dir = settings.indexes_dir / version
        corpus_path = index_dir / "corpus.parquet"
    if engine is None:
        try:
            engine = SearchEngine.load(index_dir, semantic=settings.semantic)
            log.info("index %s loaded: %s", version or index_dir, ", ".join(engine.available))
        except (OSError, ValueError, KeyError, EOFError, pickle.UnpicklingError) as e:  # still starts; /api/health says why
            errors["index"] = str(e)
            log.error("index not loaded: %s", e)
    try:
        tokenize("warm up")       # loads the stop words and WordNet now: otherwise the first searches all wait for it
    except LookupError as e:      # NLTK data not downloaded: the first search reports it, as before
        log.error("text processing not ready: %s", e)
    if repos is None:
        try:
            repos = RepoRepository(corpus_path)
        except (OSError, ValueError, KeyError) as e:
            errors["corpus"] = str(e)
            log.error("corpus not loaded: %s", e)
    catalog = MethodCatalog(engine, settings.default_method)
    s = app.state
    s.links = links = LinkService(engine, repos)
    s.catalog, s.search = catalog, SearchService(engine, repos, catalog, settings.max_k, links)
    s.browse = BrowseService(repos, links)
    s.health = HealthService(engine, repos, catalog, errors, version)


def _active(indexes_dir: Path) -> str | None:
    from app.admin.files import FsIndexFiles
    return FsIndexFiles(indexes_dir, {}).active() if (indexes_dir / "active.json").exists() else None


def create_app(settings: Settings | None = None, engine: SearchEngine | None = None,
               repos: RepoRepository | None = None) -> FastAPI:
    """engine / repos: pass ready ones (tests); otherwise they load from settings at startup."""
    settings = settings or Settings()

    def reload(version: str) -> None:
        """After a publish or rollback: load the new version in the background, then swap (no downtime)."""
        threading.Thread(target=_serve, args=(app, settings, None, None, version), daemon=True).start()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        given = engine is not None or repos is not None
        _serve(app, settings, engine, repos, None if given else _active(settings.indexes_dir))
        app.state.admin = None
        if settings.database_url:
            from app.admin.container import build_admin
            from app.admin.db import migrate
            app.state.admin = build_admin(settings, on_publish=reload)
            migrate(app.state.admin.engine)
        yield
        if app.state.admin is not None:
            app.state.admin.engine.dispose()

    app = FastAPI(title="Open Source Project Discovery Engine", version="2.0.0",
                  description="Find GitHub repositories by what you want to build.", lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins),
                       allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["*"])
    app.include_router(router)
    app.include_router(admin_router)
    return app


app = create_app()
