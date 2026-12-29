"""Surprise scores under one explicit null model.

Null: every observed value is an independent uniform draw over its declared width (hex) or
over integers of its bit length (decimal). Every relation detector reports the probability
that two such independent values would exhibit the relation, as `bits = -log2(p)`, and the
pipeline subtracts log2(number of hypotheses tested) before thresholding. A relation is
"flagged" only when the adjusted surprise exceeds THRESHOLD_BITS, i.e. the family-wise
chance of one false alarm under the null is at most 2**-THRESHOLD_BITS.

Every probability here is an upper bound (conservative), never an estimate.
"""
from __future__ import annotations

import math

THRESHOLD_BITS = 16.0


BITS_CAP = 4096.0


def bits_of(p: float) -> float:
    if p <= 0:
        return BITS_CAP
    if p >= 1:
        return 0.0
    return min(BITS_CAP, -math.log2(p))


def p_exact(bits: int) -> float:
    return 2.0 ** -max(1, bits)


def p_hamming_hex(length: int, h: int) -> float:
    """P(two uniform hex strings of this length differ in <= h positions)."""
    total = sum(math.comb(length, i) * 15 ** i for i in range(min(h, length) + 1))
    return min(1.0, total / 16 ** length)


def p_hamming_dec(length: int, h: int) -> float:
    total = sum(math.comb(length, i) * 9 ** i for i in range(min(h, length) + 1))
    return min(1.0, total / 10 ** length)


def p_int_near(bits: int, diff: int) -> float:
    """P(|a-b| <= diff) for independent uniform values of this width (upper bound)."""
    return min(1.0, (2 * diff + 1) / 2.0 ** max(1, bits))


def p_shared_substring(len_a: int, len_b: int, k: int, alphabet: int) -> float:
    """Union bound: P(some k-window of a equals some k-window of b)."""
    windows = max(0, len_a - k + 1) * max(0, len_b - k + 1)
    return min(1.0, windows / float(alphabet) ** k)


def p_edit_within(length: int, d: int, alphabet: int) -> float:
    """Upper bound on P(edit distance <= d) between a fixed string and a uniform string.

    The number of strings within distance d of a fixed string of length L is at most
    sum_{i<=d} ((L+d) * (alphabet+2))**i  (choose position, then one of alphabet
    substitutions, alphabet insertions or a deletion). Divide by alphabet**L.
    """
    if d <= 0:
        return 1.0 / float(alphabet) ** length
    per = (length + d) * (alphabet + 2)
    count = sum(per ** i for i in range(d + 1))
    return min(1.0, count / float(alphabet) ** length)


def bits_motif_count(n_values: int, mean_windows: float, k: int, alphabet: int, observed: int) -> float:
    """Surprise (bits) of at least `observed` of n values containing one given k-gram.

    Union bound on the binomial upper tail, computed in log space so that very small
    probabilities do not underflow: P <= C(n, c) * q**c with q = P(one value contains it).
    """
    if observed <= 0:
        return 0.0
    log_q = min(0.0, math.log2(max(mean_windows, 1e-300)) - k * math.log2(alphabet))
    log_p = math.log2(math.comb(n_values, observed)) + observed * log_q
    return min(BITS_CAP, max(0.0, -log_p))


def adjusted(bits: float, hypotheses: int) -> float:
    return bits - math.log2(max(1, hypotheses))
