"""HTTP layer: routes, status codes and error messages. All work happens in services.py.

Routes are plain `def`, so FastAPI runs them in a thread pool and a semantic query doesn't block the server.
"""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from .domain import BrowseResponse, BrowseSort, Health, Method, MethodInfo, SearchResponse
from .services import (
    BrowseService,
    CorpusUnavailable,
    EmptyQuery,
    HealthService,
    IndexUnavailable,
    MethodCatalog,
    MethodUnavailable,
    SearchService,
)

router = APIRouter(prefix="/api")


# dependencies: the services are built once at startup (main.py) and kept on app.state
def searcher(request: Request) -> SearchService:
    return request.app.state.search


def catalog(request: Request) -> MethodCatalog:
    return request.app.state.catalog


def browser(request: Request) -> BrowseService:
    return request.app.state.browse


def health_service(request: Request) -> HealthService:
    return request.app.state.health


NO_INDEX = HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                         "The search index isn't loaded on the server. Run `python -m discovery index`, then restart.")


@router.get("/health")
def health(svc: Annotated[HealthService, Depends(health_service)]) -> Health:
    """ok is true only when the API can search (the Docker health check uses it)."""
    return svc.check()


@router.get("/methods")
def methods(svc: Annotated[MethodCatalog, Depends(catalog)]) -> list[MethodInfo]:
    return svc.list()


@router.get("/search")
def search(
    svc: Annotated[SearchService, Depends(searcher)],
    q: Annotated[str, Query(min_length=1, max_length=300, description="What you want to build, in your own words")],
    method: Method | None = None,
    k: Annotated[int, Query(ge=1, le=50)] = 10,
    popular: Annotated[bool, Query(description="mix in stars, forks and PageRank (20% of the score)")] = False,
) -> SearchResponse:
    try:
        return svc.search(q, method, k, popular)
    except IndexUnavailable:
        raise NO_INDEX
    except MethodUnavailable as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e))
    except EmptyQuery as e:
        raise HTTPException(422, str(e))


@router.get("/repos")
def repos(
    svc: Annotated[BrowseService, Depends(browser)],
    tech: Annotated[list[str] | None, Query(description="must use every one of these (canonical names)")] = None,
    lang: Annotated[list[str] | None, Query(description="main language is any of these")] = None,
    min_stars: Annotated[int, Query(ge=0)] = 0,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 24,
    sort: Annotated[BrowseSort, Query(description="most stars, highest PageRank or best hubs (HITS)")] = "stars",
) -> BrowseResponse:
    """The whole corpus, most stars first unless `sort` says otherwise: what the app shows when the search box is empty."""
    try:
        return svc.browse(tech or [], lang or [], min_stars, offset, limit, sort)
    except CorpusUnavailable:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "The corpus isn't loaded on the server. Run `python -m discovery preprocess`, then restart.")
