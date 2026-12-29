"""Unsupervised motif discovery and excision: infer the template of a generator.

If a set of values was produced by one procedure that embeds a fixed byte string (a tag,
a name, a counter prefix) at varying offsets, then the literal values can all differ while
sharing one motif. We discover such motifs without being told them: count, for each k-gram,
how many *distinct* values contain it, and keep k-grams whose count is far above the
binomial expectation under the uniform null. Motifs are then extended to maximal length and
excised from every value that carries them, leaving a *residual* and an *offset*. Residuals
are what later stages compare: the motif explains the shared part, the residual exposes
the generator's state (for example a counter).

This deliberately uses substring statistics as an *intermediate* step to fit a generator
model, not as the final evidence of a link.
"""
from __future__ import annotations

from dataclasses import dataclass
from . import nullmodel


@dataclass(frozen=True)
class Motif:
    text: str
    carriers: int        # distinct values containing it
    bits: float          # surprise of the carrier count under the uniform null
    alphabet: int


@dataclass(frozen=True)
class Excision:
    residual: str
    offset: int | None   # character offset of the motif, or None if absent
    motif: str | None


def _best_gram(strings, alphabet, k_min, k_max, min_carriers, min_bits):
    """The single most surprising k-gram over all k, or None."""
    n = len(strings)
    mean_len = sum(len(s) for s in strings) / n
    best = None
    for k in range(k_min, k_max + 1):
        counts = {}
        for s in strings:
            seen = set()
            for i in range(len(s) - k + 1):
                g = s[i:i + k]
                if "|" in g or g in seen:
                    continue
                seen.add(g)
                counts[g] = counts.get(g, 0) + 1
        passed = False
        for g, c in counts.items():
            if c < min_carriers:
                continue
            b = nullmodel.bits_motif_count(n, max(0.0, mean_len - k + 1), k, alphabet, c)
            b = nullmodel.adjusted(b, len(counts))   # distinct k-grams tested
            if b >= min_bits:
                passed = True
                if best is None or (b, len(g)) > (best.bits, len(best.text)):
                    best = Motif(g, c, b, alphabet)
        if not passed and k > k_min:
            break
    return best


def discover(strings, alphabet=16, k_min=6, k_max=96, min_carriers=2, min_bits=24.0, max_motifs=64):
    """Explain-excise-repeat: find the most surprising shared run, mask it out of every
    carrier, and repeat on the masked strings until nothing passes the threshold.

    Masking (with a separator that no k-gram may span) means later motifs are never
    shifted copies or chance extensions of an earlier one. Returned in discovery order,
    which is descending surprise.
    """
    strings = list(dict.fromkeys(s for s in strings if s))
    if len(strings) < min_carriers:
        return []
    found = []
    work = list(strings)
    while len(found) < max_motifs:
        m = _best_gram(work, alphabet, k_min, k_max, min_carriers, min_bits)
        if m is None:
            break
        found.append(m)
        work = [s.replace(m.text, "|") for s in work]
    return found


def excise(s: str, motifs) -> Excision:
    """Remove the first (most surprising) motif present in s."""
    for m in motifs:
        i = s.find(m.text)
        if i >= 0:
            return Excision(s[:i] + s[i + len(m.text):], i, m.text)
    return Excision(s, None, None)
