"""PageRank and HITS by power iteration, on a graph given as two arrays: edge i goes src[i] -> dst[i].

Written by us and checked against networkx (tests/test_graph.py). Both stop when a round changes the scores by
less than `tol` in total, and return how many rounds that took.
"""

from __future__ import annotations

import numpy as np

DAMPING = 0.85      # the usual value (Brin & Page 1998): follow a link 85% of the time, jump anywhere 15%


def pagerank(n: int, src: np.ndarray, dst: np.ndarray, damping: float = DAMPING, tol: float = 1e-10,
             max_iter: int = 200) -> tuple[np.ndarray, int]:
    """The chance that a reader who keeps following links is on each repository. Sums to 1.

    PR(p) = (1 - d) / n  +  d * ( sum over q -> p of PR(q) / out(q)  +  dangling / n )

    Dangling nodes (no outgoing link: most READMEs) would leak score, so theirs is shared by everyone."""
    if n == 0:
        return np.zeros(0), 0
    out = np.bincount(src, minlength=n)
    dangling = out == 0
    r = np.full(n, 1 / n)
    for step in range(1, max_iter + 1):
        flow = np.bincount(dst, weights=r[src] / out[src], minlength=n)
        new = (1 - damping) / n + damping * (flow + r[dangling].sum() / n)
        if np.abs(new - r).sum() < tol:
            return new, step
        r = new
    return r, max_iter


def hits(n: int, src: np.ndarray, dst: np.ndarray, tol: float = 1e-10,
         max_iter: int = 1000) -> tuple[np.ndarray, np.ndarray, int]:
    """(hubs, authorities, rounds), each summing to 1 (Kleinberg 1999).

    authority(p) = sum of hub(q) over q -> p          good lists link to it
    hub(p)       = sum of authority(q) over p -> q    it links to good repositories"""
    if len(src) == 0:
        return np.zeros(n), np.zeros(n), 0
    h = np.full(n, 1 / n)
    a = np.zeros(n)
    for step in range(1, max_iter + 1):
        a = np.bincount(dst, weights=h[src], minlength=n)
        a /= a.sum()
        new = np.bincount(src, weights=a[dst], minlength=n)
        new /= new.sum()
        if np.abs(new - h).sum() < tol:
            return new, a, step
        h = new
    return h, a, max_iter
