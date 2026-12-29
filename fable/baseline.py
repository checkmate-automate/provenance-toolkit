"""Baseline: what the current `provenance` package does, reduced to pair predictions.

Two occurrences are linked when their integer values are equal (core.analyse) or when they
share a long decimal substring (the "core" alignments of the Recycled Secrets study). No
null model, no derivations, no residuals. Used only for the benchmark comparison.
"""
from __future__ import annotations

from itertools import combinations


def predict(observations, min_substring=12):
    """Return a set of frozenset({key_a, key_b}) for linked cross-document occurrences."""
    links = set()
    by_value = {}
    for o in observations:
        by_value.setdefault(o.value, []).append(o)
    for group in by_value.values():
        for a, b in combinations(group, 2):
            if a.document != b.document:
                links.add(frozenset((a.key, b.key)))
    index = {}
    for o in observations:
        s = o.decstr
        for j in range(len(s) - min_substring + 1):
            index.setdefault(s[j:j + min_substring], set()).add(o)
    for group in index.values():
        if len(group) > 1:
            for a, b in combinations(sorted(group, key=lambda o: o.key), 2):
                if a.document != b.document and a.value != b.value:
                    links.add(frozenset((a.key, b.key)))
    return links
