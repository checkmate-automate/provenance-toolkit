"""Value-level relations that survive a change of representation.

residual.py and channel.py compare printed text within one base. That misses a value
printed in decimal in one document and hex in another, the same value with different zero
padding, a value whose bytes were written in the opposite order, and simple arithmetic
relations between values of different printed length. Everything here works on integers
and declared widths, and each finding carries a conservative null probability.

Stages:
  equal-value   same integer, different printed form (cross-base or re-padded)
  transform     b == T(a) for T in a small fixed set of representation transforms
  int-near      |a - b| <= max_diff for any pair, any printed length or base
  multiple      b == k * a for 2 <= k <= max_multiple
  shared-delta  the same XOR mask or integer offset separates two or more disjoint pairs
"""
from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass

from . import nullmodel


@dataclass(frozen=True)
class Found:
    kind: str
    left: object
    right: object
    detail: str
    bits: float


def _byte_reverse(o):
    n = (o.bits + 7) // 8
    return int.from_bytes(o.value.to_bytes(n, "big")[::-1], "big") if n > 1 else None


def _nibble_reverse(o):
    return int(o.hexstr[::-1], 16)


def _word_swap(size):
    def f(o):
        n = (o.bits + 7) // 8
        if n % size or n // size < 2:
            return None
        raw = o.value.to_bytes(n, "big")
        return int.from_bytes(b"".join(raw[i:i + size][::-1] for i in range(0, n, size)), "big")
    return f


def _word_order(size):
    def f(o):
        n = (o.bits + 7) // 8
        if n % size or n // size < 2:
            return None
        raw = o.value.to_bytes(n, "big")
        words = [raw[i:i + size] for i in range(0, n, size)]
        return int.from_bytes(b"".join(reversed(words)), "big")
    return f


def _complement(o):
    return o.value ^ ((1 << o.bits) - 1)


def _digit_reverse(o):
    return int(o.decstr[::-1]) if o.base == 10 and not o.decstr.endswith("0") else None


TRANSFORMS = (
    ("byte-reverse", _byte_reverse),
    ("nibble-reverse", _nibble_reverse),
    ("swap bytes in 32-bit words", _word_swap(4)),
    ("swap bytes in 64-bit words", _word_swap(8)),
    ("reverse 32-bit word order", _word_order(4)),
    ("reverse 64-bit word order", _word_order(8)),
    ("bitwise complement", _complement),
    ("decimal digits reversed", _digit_reverse),
)

MIN_BITS = 64      # values narrower than this are too easy to hit by chance


def search(observations, max_diff=4096, max_multiple=16, max_delta_values=1500):
    """Return (list of Found, hypotheses tested)."""
    # declared width and actual magnitude must both be wide: 0 or 1 printed at field width
    # is a degenerate value, not a 160-bit draw
    obs = [o for o in observations if o.bits >= MIN_BITS and o.value.bit_length() >= MIN_BITS]
    by_value = {}
    for o in obs:
        by_value.setdefault(o.value, []).append(o)
    out, tested = [], 0

    # equal-value: same integer under a different printed form
    for v, group in by_value.items():
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                a, b = group[i], group[j]
                if a.text == b.text and a.base == b.base:
                    continue          # identical print: residual.py reports this
                how = "decimal vs hex" if a.base != b.base else "different zero padding"
                out.append(Found("equal-value", a.key, b.key, f"same integer, {how}",
                                 nullmodel.bits_of(nullmodel.p_exact(min(a.bits, b.bits)))))
    tested += len(obs) * (len(obs) - 1) // 2

    # transforms: T(a) == b
    for o in obs:
        for name, fn in TRANSFORMS:
            t = fn(o)
            tested += 1
            if t is None or t == o.value:
                continue      # palindromic under T: not evidence
            for tgt in by_value.get(t, ()):
                if tgt is o:
                    continue
                out.append(Found("transform", o.key, tgt.key, f"right == {name} of left",
                                 nullmodel.bits_of(nullmodel.p_exact(min(o.bits, tgt.bits)))))

    # transforms with transcription errors: T(a) is close to b but not equal. Candidates
    # share a 10-character run with the transformed text; kept when the agreement is far
    # outside the null (see residual.pairwise for the same adaptive rule).
    grams = {}
    for o in obs:
        h = o.hexstr
        for j in range(len(h) - 9):
            grams.setdefault(h[j:j + 10], set()).add(o)
    for o in obs:
        width = len(o.hexstr)
        for name, fn in TRANSFORMS:
            t = fn(o)
            if t is None or t == o.value or name == "decimal digits reversed":
                continue
            th = format(t, f"0{width}x")
            cands = set()
            for j in range(len(th) - 9):
                cands.update(grams.get(th[j:j + 10], ()))
            for tgt in cands:
                if tgt is o or tgt.value == t or len(tgt.hexstr) != width:
                    continue
                # Score only positions the transform actually moved. Padding and other
                # characters that T leaves in place say nothing about T.
                moved = [i for i in range(width) if th[i] != o.hexstr[i]]
                h = sum(th[i] != tgt.hexstr[i] for i in moved)
                if len(moved) < 20 or h * 5 > len(moved) * 3:
                    continue
                bits = nullmodel.bits_of(nullmodel.p_hamming_hex(len(moved), h))
                if bits >= 40:
                    out.append(Found("transform", o.key, tgt.key,
                                     f"right is {name} of left with {h} of {len(moved)} moved chars differing",
                                     bits))

    # shared delta: two disjoint pairs of values separated by the same XOR mask or the same
    # integer offset. One pair proves nothing (any two values have some difference); the
    # same unexplained difference twice does. Distinct values only, same declared width.
    by_width = {}
    for v, group in by_value.items():
        by_width.setdefault(group[0].bits, []).append(v)
    for width, vals in by_width.items():
        if not 3 < len(vals) <= max_delta_values:
            continue
        n_pairs = len(vals) * (len(vals) - 1) // 2
        tested += n_pairs
        delta_bits = nullmodel.bits_of(min(1.0, n_pairs / 2.0 ** width))   # a second pair hits a given delta
        for label, op in (("XOR mask", lambda x, y: x ^ y), ("offset", lambda x, y: y - x)):
            seen = {}
            vs = sorted(vals)
            for i in range(len(vs)):
                for j in range(i + 1, len(vs)):
                    d = op(vs[i], vs[j])
                    if label == "offset" and d <= max_diff:
                        continue          # neighbours are reported as int-near
                    seen.setdefault(d, []).append((vs[i], vs[j]))
            families = []
            for d, prs in seen.items():
                if len(prs) < 2 or len({x for pr in prs for x in pr}) < 2 * len(prs):
                    continue              # needs disjoint pairs
                # a ^ b == c ^ d also holds whenever a is close to c and b is close to d
                # (two unrelated near-neighbour pairs). That is already reported as
                # int-near or hamming and is not evidence of a shared mask, so every
                # pair of pairs must be far apart on both sides.
                if any(bin(p1[0] ^ p2[0]).count("1") < 32 or bin(p1[1] ^ p2[1]).count("1") < 32
                       or bin(p1[0] ^ p2[1]).count("1") < 32 or bin(p1[1] ^ p2[0]).count("1") < 32
                       for i, p1 in enumerate(prs) for p2 in prs[i + 1:]):
                    continue
                if bin(d).count("1") < 32 and label == "XOR mask":
                    continue              # a low-weight mask is a near pair, reported elsewhere
                families.append((d, prs))
            # A mask shared by k pairs also makes smaller "cross" families among the same
            # values (a0^b1 == a1^b0). Each value is reported only in its largest family.
            largest = {}
            for d, prs in families:
                for pr in prs:
                    for x in pr:
                        largest[x] = max(largest.get(x, 0), len(prs))
            for d, prs in families:
                shown = format(d, "x")
                for x, y in prs:
                    if len(prs) < largest[x] or len(prs) < largest[y]:
                        continue
                    for a in by_value[x]:
                        for b in by_value[y]:
                            out.append(Found("shared-delta", a.key, b.key,
                                             f"{label} {shown[:16]}{'...' if len(shown) > 16 else ''} "
                                             f"separates {len(prs)} disjoint pairs", delta_bits))

    # int-near across any printed form: neighbours in sorted order
    values = sorted(by_value)
    for i, v in enumerate(values):
        j = i + 1
        while j < len(values) and values[j] - v <= max_diff:
            d = values[j] - v
            for a in by_value[v]:
                for b in by_value[values[j]]:
                    width = min(a.bits, b.bits)
                    out.append(Found("int-near", a.key, b.key, f"integer difference {d}",
                                     nullmodel.bits_of(nullmodel.p_int_near(width, d))))
            j += 1
    tested += len(obs) * (len(obs) - 1) // 2

    # small multiples: b == k * a
    for v in values:
        for k in range(2, max_multiple + 1):
            tested += 1
            i = bisect_left(values, k * v)
            if i < len(values) and values[i] == k * v:
                for a in by_value[v]:
                    for b in by_value[k * v]:
                        out.append(Found("multiple", a.key, b.key, f"right == {k} * left",
                                         nullmodel.bits_of(nullmodel.p_exact(min(a.bits, b.bits)))))
    return out, max(1, tested)
