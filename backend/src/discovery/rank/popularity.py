"""Popularity: stars, forks and PageRank in one 0..1 score, and the optional re-ranking that uses it.

    popularity = 0.4 * stars + 0.2 * forks + 0.4 * pagerank        each log-scaled to 0..1 first
    final      = 0.8 * relevance + 0.2 * popularity                 relevance = score / the best score

Log scale, because all three are very skewed: without it one repository with 500,000 stars would be 1 and
everything else 0. The weights are in config/config.yaml (`popularity:`), measured in notebooks/11-link-graph.ipynb.
"""

from __future__ import annotations

import numpy as np

from discovery.rank.base import Hit


def log_scale(values) -> np.ndarray:
    """Non-negative values -> 0..1 on a log scale (all equal -> all 0)."""
    x = np.log1p(np.maximum(np.asarray(values, dtype=float), 0))
    lo, hi = (x.min(), x.max()) if len(x) else (0.0, 0.0)
    return (x - lo) / (hi - lo) if hi > lo else np.zeros_like(x)


def popularity_scores(stars, forks, pagerank, weights: dict[str, float]) -> np.ndarray:
    """One score per repository, in corpus order. PageRank counts as "times the lowest score", so a repository
    nobody links to gets 0 from it."""
    pr = np.asarray(pagerank, dtype=float)
    pr = pr / pr.min() - 1 if len(pr) and pr.min() > 0 else pr
    total = sum(weights.values())
    if total <= 0:
        raise ValueError("popularity weights must add up to more than 0")
    return (weights.get("stars", 0) * log_scale(stars) + weights.get("forks", 0) * log_scale(forks)
            + weights.get("pagerank", 0) * log_scale(pr)) / total


def rerank(hits: list[Hit], popularity: dict[str, float], relevance_weight: float = 0.8) -> list[Hit]:
    """Re-order one result list: final = w * relevance + (1 - w) * popularity. Ties keep the original order."""
    if not 0 <= relevance_weight <= 1:
        raise ValueError("relevance_weight must be in [0, 1]")
    top = max((h["score"] for h in hits), default=0.0)
    if top <= 0:
        return list(hits)
    w = relevance_weight
    scored = [{"doc_id": h["doc_id"], "score": w * h["score"] / top + (1 - w) * popularity.get(h["doc_id"], 0.0)}
              for h in hits]
    return sorted(scored, key=lambda h: -h["score"])
