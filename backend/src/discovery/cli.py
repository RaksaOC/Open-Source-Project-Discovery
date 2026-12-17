"""Command line entry point:  python -m discovery <command>

  collect     fetch repositories from GitHub into data/raw (list → sample → fetch; resumable)
  preprocess  build data/processed/corpus.parquet (+ cleaning_log.csv)
  technologies  fill the technologies column of an existing corpus (no re-cleaning; indexes stay valid)
  graph       README links between the repositories -> config/readme_links.csv (needs data/raw/repos.jsonl)
  index       fit every wired-in search method on the corpus and save them to data/index/ (the API loads these)
  search      run one query from the terminal, against data/index/
  pool        build the labelling pool for evaluation
  evaluate    compute the metric table

Examples:
  python -m discovery collect --step list            # cheap: search requests only (~15 min)
  python -m discovery collect --step sample          # no requests: draw each slice's quota (seed 42)
  python -m discovery collect --step fetch --limit 20   # try 20 repositories first
  python -m discovery collect                         # everything; stop with Ctrl+C, rerun to resume
  python -m discovery preprocess
  python -m discovery index                           # every method wired in so far (BM25 first)
  python -m discovery search "inventory nestjs postgresql" --method bm25
"""

import argparse

COMMANDS = ("collect", "preprocess", "technologies", "graph", "index", "search", "pool", "evaluate")


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(prog="discovery", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=COMMANDS)
    parser.add_argument("query", nargs="?", help="query text (search only)")
    parser.add_argument("--method", default=None, help="search: boolean | tfidf | bm25 | semantic | hybrid")
    parser.add_argument("--k", type=int, default=10, help="search: results to show")
    parser.add_argument("--no-semantic", action="store_true", help="index: skip the semantic model (and hybrid)")
    parser.add_argument("--config", default="config/config.yaml")
    parser.add_argument("--step", choices=("list", "sample", "fetch", "all"), default="all", help="collect only")
    parser.add_argument("--limit", type=int, default=None, help="collect: fetch at most this many repositories")
    args = parser.parse_args(argv)

    from discovery.config import PATHS, SEED, load_config
    cfg = load_config(args.config)

    if args.command == "collect":
        from tqdm import tqdm

        from discovery.collect.crawler import collect
        steps = ("list", "sample", "fetch") if args.step == "all" else (args.step,)
        collect(cfg, PATHS["raw"], steps=steps, limit=args.limit, seed=SEED,
                progress=lambda it, **k: tqdm(it, **k))
        return
    if args.command == "preprocess":
        from discovery.preprocess.pipeline import build_corpus
        corpus, log = build_corpus(PATHS["raw"], PATHS["processed"] / "corpus.parquet", cfg)
        print(log.to_string(index=False))
        print(f"\nwrote {PATHS['processed'] / 'corpus.parquet'}: {len(corpus):,} repositories")
        return
    if args.command == "technologies":
        import pandas as pd

        from discovery.preprocess.technologies import find_technologies
        path = PATHS["processed"] / "corpus.parquet"
        corpus = pd.read_parquet(path)
        corpus["technologies"] = find_technologies(corpus)
        corpus.to_parquet(path, index=False)
        n = int((corpus["technologies"].map(len) > 0).sum())
        print(f"wrote {path}: technologies for {n:,} of {len(corpus):,} repositories")
        return
    if args.command == "graph":
        import pandas as pd

        from discovery.collect.crawler import REPOS, iter_jsonl
        from discovery.graph.build import LinkGraph, extract_links, write_links
        raw = PATHS["raw"] / REPOS
        if not raw.exists():
            raise SystemExit(f"{raw} is missing: the links are in the raw READMEs (see data/README.md)")
        ids = pd.read_parquet(PATHS["processed"] / "corpus.parquet", columns=["full_name"])["full_name"].tolist()
        links = extract_links(iter_jsonl(raw), ids)
        g = LinkGraph(ids, links)
        print(f"wrote {write_links(links)}: {len(links):,} links, {g.n_edges:,} between different owners; "
              f"{int((g.in_degree > 0).sum()):,} of {len(g):,} repositories are linked to")
        print("highest PageRank:", ", ".join(g.ids[i] for i in (-g.pagerank).argsort()[:5]))
        return
    if args.command == "index":
        import pandas as pd

        from discovery.search import SearchEngine
        corpus = pd.read_parquet(PATHS["processed"] / "corpus.parquet")
        engine = SearchEngine.build(corpus, cfg["ranking"], semantic=not args.no_semantic)
        out = engine.save(PATHS["index"])
        print(f"saved {', '.join(engine.available)} for {len(engine.ids):,} repositories to {out}")
        return
    if args.command == "search":
        if not args.query:
            raise SystemExit('usage: python -m discovery search "your query" [--method hybrid]')
        from discovery.search import SearchEngine
        engine = SearchEngine.load(PATHS["index"], cfg["ranking"])
        method = args.method or cfg["ranking"]["default_method"]
        if method not in engine.available:
            method = "bm25"
        print(f"# {args.query}   ({method})")
        for i, m in enumerate(engine.search(args.query, method, args.k), 1):
            print(f"{i:3}  {m.score:8.4f}  {m.doc_id:50.50}  {', '.join(m.terms)}")
        return
    raise SystemExit(f"'{args.command}' is not implemented yet.")
