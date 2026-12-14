"""Admin commands (from backend/, with DATABASE_URL set):

  python -m app.admin migrate                 create the tables
  python -m app.admin seed                    load V1: slices, corpus, index v1 (see seed.py)
  python -m app.admin seed --snapshot         … and freeze it as corpus-v1
  python -m app.admin worker                  take jobs until Ctrl+C (needs GITHUB_TOKEN in backend/.env)
  python -m app.admin worker --once           run the jobs that are due, then stop
"""
from __future__ import annotations

import argparse
import signal
import threading
from pathlib import Path

from discovery.config import BACKEND

from .container import build_admin
from .db import migrate


def main(argv=None) -> None:
    from app.settings import Settings

    p = argparse.ArgumentParser(prog="python -m app.admin", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=("migrate", "seed", "worker"))
    p.add_argument("--corpus", type=Path, help="seed: corpus.parquet to load (default: DISCOVERY_CORPUS)")
    p.add_argument("--index", type=Path, help="seed: V1 index folder (default: DISCOVERY_INDEX_DIR)")
    p.add_argument("--snapshot", action="store_true", help="seed: also freeze the corpus as corpus-v1")
    p.add_argument("--once", action="store_true", help="worker: stop when nothing is due")
    args = p.parse_args(argv)

    settings = Settings()
    if not settings.database_url:
        raise SystemExit("Set DATABASE_URL (docker compose up -d db: postgresql://discovery:discovery@localhost:5433/discovery)")
    admin = build_admin(settings)
    migrate(admin.engine)
    if args.command == "migrate":
        print("tables ready")
    elif args.command == "seed":
        from .seed import seed
        seed(admin, args.corpus or settings.corpus_path, args.index or settings.index_dir, BACKEND / "config" / "slices.csv")
        if args.snapshot and not admin.releases.snapshots():
            s = admin.release.snapshot("V1 benchmark corpus", include_indexes=False)
            print(f"snapshot {s.id}: {s.repo_count:,} repositories, {s.size / 1e6:.1f} MB")
    else:
        from .github import RestGitHub
        w = admin.worker(RestGitHub.from_env(admin.config.get("collection", {})))
        if args.once:
            while w.run_once():
                pass
            return
        stop = threading.Event()
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda *_: stop.set())
        w.run(stop)


if __name__ == "__main__":
    main()
