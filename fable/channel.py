"""Transcription channel inference and shared-error phylogeny.

When two printed values are nearly but not exactly equal, the *representation in which the
difference is simple* tells you how the value travelled. A single inserted digit in the
decimal text corresponds to a scrambled hex string, and vice versa. So for each near pair
we compute the edit script in every representation and report the channel with the lowest
cost, with the null probability of two independent values landing within that edit distance.

For clusters of three or more near-equal occurrences we treat each edit operation relative
to a medoid as a character and report operations shared by two or more documents. A shared
derived error (present in several documents, absent elsewhere) is evidence that those
documents share a transcription lineage, independent of which literal is "correct".
Direction is NOT inferred from the edits. If document dates are supplied, the report names
the earliest dated carrier of each shared error under the stated assumption that the dates
are publication dates and that copying moved forward in time.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations

from . import nullmodel


@dataclass(frozen=True)
class NearPair:
    left: object
    right: object
    channel: str          # "decimal" or "hex"
    distance: int
    script: tuple         # edit operations in the winning channel
    other_distance: int   # distance in the losing channel
    bits: float


def edit_script(a: str, b: str, band: int = 12):
    """Levenshtein distance and one optimal script (ops as (kind, pos_in_a, char))."""
    la, lb = len(a), len(b)
    if abs(la - lb) > band:
        return abs(la - lb) + min(la, lb), ()
    INF = 10 ** 9
    prev = list(range(lb + 1))
    back = [[None] * (lb + 1) for _ in range(la + 1)]
    for j in range(1, lb + 1):
        back[0][j] = "ins"
    for i in range(1, la + 1):
        cur = [INF] * (lb + 1)
        cur[0] = i
        back[i][0] = "del"
        lo, hi = max(1, i - band), min(lb, i + band)
        for j in range(lo, hi + 1):
            sub = prev[j - 1] + (a[i - 1] != b[j - 1])
            dele = prev[j] + 1
            ins = cur[j - 1] + 1
            best = min(sub, dele, ins)
            cur[j] = best
            back[i][j] = "sub" if best == sub else ("del" if best == dele else "ins")
        prev = cur
    dist = prev[lb]
    if dist >= INF:
        return abs(la - lb) + min(la, lb), ()
    ops, i, j = [], la, lb
    while i > 0 or j > 0:
        move = back[i][j]
        if move == "sub":
            if a[i - 1] != b[j - 1]:
                ops.append(("sub", i - 1, b[j - 1]))
            i -= 1; j -= 1
        elif move == "del":
            ops.append(("del", i - 1, a[i - 1]))
            i -= 1
        else:
            ops.append(("ins", i, b[j - 1]))
            j -= 1
    return dist, tuple(reversed(ops))


def _candidates(obs, k=10, k_short=6, short_hits=2):
    """Pairs worth running the DP on: one shared k-gram, or several shared short grams.

    The second rule admits heavily corrupted copies, where no run of k characters survives
    but two or more shorter runs do. Short grams shared by many values are skipped.
    """
    index, short = {}, {}
    for i, o in enumerate(obs):
        for rep in (o.decstr, o.hexstr):
            for j in range(len(rep) - k + 1):
                index.setdefault(rep[j:j + k], set()).add(i)
            for j in range(len(rep) - k_short + 1):
                short.setdefault(rep[j:j + k_short], set()).add(i)
    pairs = set()
    for ids in index.values():
        if 1 < len(ids) <= 64:
            pairs.update(combinations(sorted(ids), 2))
    counts = {}
    for ids in short.values():
        if 1 < len(ids) <= 16:
            for pr in combinations(sorted(ids), 2):
                counts[pr] = counts.get(pr, 0) + 1
    pairs.update(pr for pr, c in counts.items() if c >= short_hits)
    return sorted(pairs)


def near_pairs(obs, max_distance=12, min_bits=0.0):
    out = []
    for i, j in _candidates(obs):
        a, b = obs[i], obs[j]
        if a.value == b.value:
            continue
        dd, sd = edit_script(a.decstr, b.decstr)
        dh, sh = edit_script(a.hexstr, b.hexstr)
        if min(dd, dh) > max_distance:
            continue
        if dd <= dh:
            L = min(len(a.decstr), len(b.decstr))
            p = nullmodel.p_edit_within(L, dd, 10)
            np_ = NearPair(a, b, "decimal", dd, sd, dh, nullmodel.bits_of(p))
        else:
            L = min(len(a.hexstr), len(b.hexstr))
            p = nullmodel.p_edit_within(L, dh, 16)
            np_ = NearPair(a, b, "hex", dh, sh, dd, nullmodel.bits_of(p))
        if np_.bits >= min_bits:
            out.append(np_)
    return out


@dataclass
class Lineage:
    members: list                # observations
    medoid: object
    channel: str
    splits: list                 # dicts: op, with_op, without_op, earliest_with, earliest_without


def lineages(pairs, dates=None):
    """Group near pairs (and exact duplicates passed in as pairs) into lineages.

    Within a lineage every member is aligned to a medoid. Each edit operation is a
    character; a *split* is an operation carried by some documents and absent from others.
    The side with two or more documents shares a variant that the other side lacks: a
    parsimony-informative character. Which side is the error is not decided here; if dates
    are given, the earliest dated document on each side is named under the stated
    assumption that the dates are publication years.
    """
    dates = dates or {}
    adj = {}
    for p in pairs:
        adj.setdefault(p.left, set()).add(p.right)
        adj.setdefault(p.right, set()).add(p.left)
    seen, result = set(), []
    for start in adj:
        if start in seen:
            continue
        stack, comp = [start], []
        while stack:
            x = stack.pop()
            if x in seen:
                continue
            seen.add(x)
            comp.append(x)
            stack.extend(adj[x])
        if len(comp) < 3:
            continue
        channel = "decimal" if sum(p.channel == "decimal" for p in pairs
                                   if p.left in comp) * 2 >= len(comp) else "hex"
        rep = (lambda o: o.decstr) if channel == "decimal" else (lambda o: o.hexstr)

        def total(m):
            return sum(edit_script(rep(m), rep(o))[0] for o in comp if o is not m)
        medoid = min(comp, key=total)
        docs_all = sorted({o.document for o in comp})
        ops = {}
        for o in comp:
            if o is medoid:
                continue
            for op in edit_script(rep(medoid), rep(o))[1]:
                ops.setdefault(op, set()).add(o.document)
        splits = []
        for op, with_op in ops.items():
            without = [d for d in docs_all if d not in with_op]
            if not without or max(len(with_op), len(without)) < 2:
                continue
            def earliest(side):
                dated = [(dates[d], d) for d in side if d in dates]
                return min(dated) if dated else None
            splits.append(dict(op=op, with_op=sorted(with_op), without_op=without,
                               earliest_with=earliest(with_op), earliest_without=earliest(without)))
        result.append(Lineage(sorted(comp, key=lambda o: o.key), medoid, channel, splits))
    return result
