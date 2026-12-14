"""Repositories: the only code that reads the corpus file. They take ids and return plain records."""
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

COLUMNS = ["full_name", "url", "description", "readme", "topics", "language", "technologies", "complexity",
           "license", "stars", "forks", "pushed_at"]


class CorpusMissing(FileNotFoundError):
    pass


@dataclass(frozen=True)
class RepoRecord:
    full_name: str
    url: str
    description: str
    readme: str
    topics: list[str]
    language: str
    technologies: list[str]
    complexity: str
    license: str
    stars: int
    forks: int
    pushed_at: str


def _list(v) -> list[str]:
    return [] if v is None else [str(x) for x in v]


class RepoRepository:
    """data/processed/corpus.parquet, loaded once, looked up by full_name."""

    def __init__(self, path: Path):
        if not Path(path).exists():
            raise CorpusMissing(f"{path} is missing: run `python -m discovery preprocess`")
        df = pd.read_parquet(path, columns=COLUMNS)
        self._rows: dict[str, RepoRecord] = {
            r.full_name: RepoRecord(
                full_name=r.full_name, url=r.url, description=r.description or "", readme=r.readme or "",
                topics=_list(r.topics), language=r.language or "", technologies=_list(r.technologies),
                complexity=r.complexity or "not specified", license=r.license or "not specified",
                stars=int(r.stars), forks=int(r.forks), pushed_at=str(r.pushed_at or ""))
            for r in df.itertuples(index=False)}
        self._by_stars: list[RepoRecord] | None = None

    def __len__(self) -> int:
        return len(self._rows)

    def by_stars(self) -> list[RepoRecord]:
        """Every repository, most stars first (ties by name), sorted once."""
        if self._by_stars is None:
            self._by_stars = sorted(self._rows.values(), key=lambda r: (-r.stars, r.full_name.lower()))
        return self._by_stars

    def get_many(self, ids: list[str]) -> dict[str, RepoRecord]:
        return {d: self._rows[d] for d in ids if d in self._rows}
