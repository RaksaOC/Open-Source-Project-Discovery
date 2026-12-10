"""Open Source Project Discovery Engine API.

run:   uvicorn main:app --reload --port 8100        (from backend/, with src/ on the path: `pip install -e .`)
needs: data/processed/corpus.parquet (python -m discovery preprocess)
       data/index/                   (python -m discovery index; --no-semantic for Boolean, TF-IDF and BM25 only)

Layers (same as every route: api -> services -> engine + repositories):
  app/api.py           HTTP: routes, status codes, error messages
  app/services.py      what the app does: search, the method list, health
  app/domain.py        the shapes the API returns and the rules that don't need HTTP or files
  app/repositories.py  the only code that reads the corpus file
  discovery/search.py  the only code that touches the search indexes (the notebooks' method classes)
"""
import logging
import pickle
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import router
from app.repositories import RepoRepository
from app.services import BrowseService, HealthService, MethodCatalog, SearchService
from app.settings import Settings
from discovery.search import SearchEngine

log = logging.getLogger("discovery")


def create_app(settings: Settings | None = None, engine: SearchEngine | None = None,
               repos: RepoRepository | None = None) -> FastAPI:
    """engine / repos: pass ready ones (tests); otherwise they load from settings at startup."""
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        s, errors = app.state, {}
        eng, rep = engine, repos
        if eng is None:
            try:
                eng = SearchEngine.load(settings.index_dir, semantic=settings.semantic)
                log.info("index loaded: %s", ", ".join(eng.available))
            except (OSError, ValueError, KeyError, EOFError, pickle.UnpicklingError) as e:  # still starts; /api/health says why
                errors["index"] = str(e)
                log.error("index not loaded: %s", e)
        if rep is None:
            try:
                rep = RepoRepository(settings.corpus_path)
            except (OSError, ValueError, KeyError) as e:
                errors["corpus"] = str(e)
                log.error("corpus not loaded: %s", e)
        s.catalog = MethodCatalog(eng, settings.default_method)
        s.search = SearchService(eng, rep, s.catalog, settings.max_k)
        s.browse = BrowseService(rep)
        s.health = HealthService(eng, rep, s.catalog, errors)
        yield

    app = FastAPI(title="Open Source Project Discovery Engine", version="1.0.0",
                  description="Find GitHub repositories by what you want to build.", lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins), allow_methods=["GET"],
                       allow_headers=["*"])
    app.include_router(router)
    return app


app = create_app()
