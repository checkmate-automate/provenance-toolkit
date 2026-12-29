"""Digits of mathematical constants as a provenance source ("nothing up my sleeve").

A published value that reproduces a long run of the digits of pi, e, the golden ratio, or
the square or cube root of a small prime was not drawn at random and was not copied from
another document in the corpus: its source is the constant. Finding that explains a value
without any second occurrence, which no pairwise comparison can do.

Everything is computed here with integer arithmetic (no tables are embedded), so the only
assumption is the arithmetic itself. The fractional part of each constant is expanded in
hex and in decimal; observed values are scanned for runs that occur in an expansion.

Null: for a k-character run, P(some window of the value equals some window of some
expansion) <= windows_in_value * total_expansion_windows / alphabet**k.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from math import isqrt

from . import nullmodel

PRIMES = (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53)
LONG_DIGITS = 2048      # hex or decimal digits kept for pi, e, phi, sqrt(2), sqrt(3)
SHORT_DIGITS = 256      # for the other roots
K = {16: 12, 10: 14}    # seed length for the index


@dataclass(frozen=True)
class ConstantHit:
    key: object
    constant: str
    base: int
    offset_in_value: int
    offset_in_constant: int      # digits after the point
    length: int
    bits: float


def _icbrt(n):
    x = 1 << ((n.bit_length() + 2) // 3)
    while True:
        y = (2 * x + n // (x * x)) // 3
        if y >= x:
            return x
        x = y


def _atan_inv(x, one):
    """atan(1/x) scaled by `one`, by the alternating series."""
    total = term = one // x
    x2, n, sign = x * x, 3, -1
    while term:
        term //= x2
        total += sign * (term // n)
        sign, n = -sign, n + 2
    return total


def _frac_digits(scaled_fraction, base, digits):
    """Digits of an integer that already equals frac * base**digits."""
    if base == 16:
        return format(scaled_fraction, f"0{digits}x")
    return str(scaled_fraction).zfill(digits)


@lru_cache(maxsize=None)
def expansions(base):
    """{name: digit string of the fractional part} in the given base."""
    out = {}
    guard = 16

    def scale(d):
        return base ** (d + guard)

    def finish(value_scaled, d):
        one = scale(d)
        return _frac_digits((value_scaled % one) // base ** guard, base, d)

    d = LONG_DIGITS
    one = scale(d)
    out["pi"] = finish(4 * (4 * _atan_inv(5, one) - _atan_inv(239, one)), d)
    e, term, n = 0, one, 0
    while term:
        e += term
        n += 1
        term //= n
    out["e"] = finish(e, d)
    out["golden ratio"] = finish((one + isqrt(5 * one * one)) // 2, d)
    for p in PRIMES:
        dd = LONG_DIGITS if p in (2, 3) else SHORT_DIGITS
        o = scale(dd)
        out[f"sqrt({p})"] = finish(isqrt(p * o * o), dd)
        out[f"cbrt({p})"] = finish(_icbrt(p * o * o * o), dd)
    return out


@lru_cache(maxsize=None)
def _index(base):
    k = K[base]
    idx, windows = {}, 0
    for name, digits in expansions(base).items():
        for i in range(len(digits) - k + 1):
            idx.setdefault(digits[i:i + k], (name, i))
            windows += 1
    return idx, windows


def search(observations):
    """Return (hits, hypotheses). One hit per observation: its longest run in any constant."""
    hits = []
    for o in observations:
        best = None
        for base, text in ((16, o.hexstr), (10, o.decstr)):
            if base != o.base and o.base == 16 and base == 10:
                continue      # a hex literal is scanned in hex only; decimals in both
            idx, windows = _index(base)
            k = K[base]
            exp = expansions(base)
            i = 0
            while i <= len(text) - k:
                hit = idx.get(text[i:i + k])
                if hit is None:
                    i += 1
                    continue
                name, j = hit
                digits = exp[name]
                n = k
                while i + n < len(text) and j + n < len(digits) and text[i + n] == digits[j + n]:
                    n += 1
                p = min(1.0, max(1, len(text) - n + 1) * windows / float(base) ** n)
                h = ConstantHit(o.key, name, base, i, j, n, nullmodel.bits_of(p))
                if best is None or h.bits > best.bits:
                    best = h
                i += n
        if best is not None:
            hits.append(best)
    return hits, max(1, len(observations))
