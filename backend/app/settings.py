"""Everything that changes between machines comes from environment variables, with local defaults."""
import os
from dataclasses import dataclass, field
from pathlib import Path

from discovery.config import PATHS, load_config


def _origins() -> tuple[str, ...]:
    raw = os.environ.get("DISCOVERY_CORS_ORIGINS", "http://localhost:3300,http://127.0.0.1:3300")
    return tuple(o.strip() for o in raw.split(",") if o.strip())


@dataclass(frozen=True)
class Settings:
    # what `python -m discovery index` wrote; in Docker a mounted volume
    index_dir: Path = Path(os.environ.get("DISCOVERY_INDEX_DIR", PATHS["index"]))
    # the cleaned corpus: repository details (name, description, stars, README) for the results
    corpus_path: Path = Path(os.environ.get("DISCOVERY_CORPUS", PATHS["processed"] / "corpus.parquet"))
    # the method a search uses when it names none (config.yaml: ranking.default_method)
    default_method: str = os.environ.get("DISCOVERY_DEFAULT_METHOD", load_config()["ranking"]["default_method"])
    # 0 skips the semantic model at startup (lexical methods only, starts in a second)
    semantic: bool = os.environ.get("DISCOVERY_SEMANTIC", "1") != "0"
    max_k: int = int(os.environ.get("DISCOVERY_MAX_K", "50"))
    cors_origins: tuple[str, ...] = field(default_factory=_origins)
    # V2 admin: PostgreSQL (docker compose service "db"); unset = no admin, search only
    database_url: str | None = os.environ.get("DATABASE_URL") or None
    # versioned indexes (v1/, v2/ … and active.json); when active.json exists, search serves that version
    indexes_dir: Path = Path(os.environ.get("DISCOVERY_INDEXES_DIR", PATHS["index"].parent / "indexes"))
    snapshots_dir: Path = Path(os.environ.get("DISCOVERY_SNAPSHOTS_DIR", PATHS["index"].parent / "snapshots"))
