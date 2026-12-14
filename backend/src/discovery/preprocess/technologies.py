"""Find the technologies a repository uses (Phase 6): frameworks, libraries, databases and tools.

    from discovery.preprocess.technologies import load_dictionary, extract_technologies
    extract_technologies("REST API built with NestJS and Postgres", ["inventory"], load_dictionary())
    # ['nestjs', 'postgresql']

The names come from config/technologies.yaml (canonical name -> aliases). Rules:
  * programming languages (Python, TypeScript, …) are left out: GitHub's `language` field already gives
    the main language, so the Technology and Language filters stay different;
  * topics are tags, so any alias there counts;
  * in the description and README, everyday words that are also tech names ("next", "node", "express",
    "go", "nest", "rails") only count when written as a name in mid-sentence ("built with Express"),
    or in their unambiguous forms (next.js, node.js, expressjs, ruby on rails);
  * the result is in order of first appearance: topics, then description, then README.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from discovery.config import BACKEND

LANGUAGES = frozenset({"typescript", "javascript", "python", "java", "php", "csharp", "go"})
AMBIGUOUS = frozenset({"next", "node", "express", "nest", "rails", "ror", "ts", "js", "pg", "go"})


def load_dictionary(path: str | Path = "config/technologies.yaml") -> dict[str, list[str]]:
    """Canonical name -> lowercase aliases (the canonical name itself counts as an alias)."""
    import yaml

    p = Path(path)
    with open(p if p.is_absolute() else BACKEND / p, encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}
    return {str(c).lower(): sorted({str(c).lower(), *(str(a).lower() for a in aliases or [])}) for c, aliases in raw.items()}


def _alt(aliases) -> str:
    # longest first, so "ruby on rails" wins over "rails" and "node.js" over "node"
    return "|".join(re.escape(a) for a in sorted(aliases, key=len, reverse=True))


# a name is not part of a longer word, path or version: "express" not in "expression", "next" not in
# "next-auth" or "Next/prev"
_L, _R = r"(?<![\w.#+/-])", r"(?![\w#+/]|[.-]\w)"


@lru_cache(maxsize=8)
def _matchers(key: tuple[tuple[str, tuple[str, ...]], ...]):
    alias_to = {a: c for c, aliases in key for a in aliases}
    safe = [a for a in alias_to if a not in AMBIGUOUS]
    named = [a for a in alias_to if a in AMBIGUOUS and a.isalpha() and len(a) > 2]
    text = re.compile(_L + "(" + _alt(safe) + ")" + _R) if safe else None
    # a capitalised everyday word after a lowercase word or comma: "built with Express", "runs on Node"
    proper = re.compile(r"(?<=[a-z,] )(" + _alt(a.capitalize() for a in named) + ")" + _R) if named else None
    return alias_to, text, proper


def extract_technologies(text: str, topics: list[str], dictionary: dict[str, list[str]], readme: str = "") -> list[str]:
    """Canonical technology names found in the topics, `text` (the description) and the README."""
    key = tuple((c, tuple(a)) for c, a in dictionary.items() if c not in LANGUAGES)
    alias_to, plain, proper = _matchers(key)
    found: list[str] = []

    def add(alias: str) -> None:
        c = alias_to.get(alias.lower())
        if c and c not in found:
            found.append(c)

    for t in topics or []:
        t = t.lower()
        add(t)
        if plain:                                  # "spring-boot-api", "nestjs-postgres" style topics
            for m in plain.finditer(t.replace("-", " ")):
                add(m.group(1))
    for chunk in (text or "", readme or ""):
        hits = []
        if plain:
            hits += [(m.start(), m.group(1)) for m in plain.finditer(chunk.lower())]
        if proper:
            hits += [(m.start(), m.group(1)) for m in proper.finditer(chunk)]
        for _, a in sorted(hits):
            add(a)
    return found


def find_technologies(corpus, dictionary: dict[str, list[str]] | None = None) -> list[list[str]]:
    """extract_technologies for every row of a corpus (description, topics, readme columns); ~3 s for 8k repos."""
    d = dictionary or load_dictionary()
    return [extract_technologies("" if desc == "not specified" else desc, list(topics), d, readme)
            for desc, topics, readme in zip(corpus["description"], corpus["topics"], corpus["readme"])]
