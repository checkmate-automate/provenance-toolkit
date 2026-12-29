"""Per-value generator texture: does a printed value look like a uniform draw at all?

Exact test on the number of distinct digits used. For a uniform string of length L over an
alphabet of size A, P(at most k distinct symbols) = sum_{j<=k} C(A,j) * j! * S(L,j) / A**L,
with S the Stirling numbers of the second kind. A value that uses very few distinct digits
over many positions is unlikely to be a uniform draw; several such values with the same
texture are consistent with (not proof of) one generation habit, for example typing.

This is a weak signal on its own and the pipeline uses it only as an annotation.
"""
from __future__ import annotations

import math
from functools import lru_cache

from . import nullmodel


@lru_cache(maxsize=None)
def stirling2(n: int, k: int) -> int:
    if n == k:
        return 1
    if k == 0 or k > n:
        return 0
    return k * stirling2(n - 1, k) + stirling2(n - 1, k - 1)


def p_at_most_k_symbols(length: int, k: int, alphabet: int) -> float:
    if length == 0:
        return 1.0
    total = 0
    for j in range(1, min(k, alphabet) + 1):
        total += math.comb(alphabet, j) * math.factorial(j) * stirling2(length, j)
    return min(1.0, total / float(alphabet) ** length)


def texture(text: str, alphabet: int):
    """Return (distinct symbols, length, surprise bits of using so few symbols)."""
    body = text.lstrip("0") or "0"
    k = len(set(body))
    p = p_at_most_k_symbols(len(body), k, alphabet)
    return k, len(body), nullmodel.bits_of(p)
