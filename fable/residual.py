"""Relations between generator residuals: near-collisions that identity matching cannot see.

Two values drawn independently and uniformly have no structure in common. Two values
produced by one procedure that advanced a counter, flipped a nibble or re-inserted a motif
at a new offset will have residuals that are *almost* equal: small Hamming distance in the
printed alphabet, or a small integer difference. Each relation is reported with the null
probability of seeing it between two independent values of the same width.

Inputs are (label, string) pairs where the string is already excised (see motif.py) or raw.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations

from . import nullmodel


@dataclass(frozen=True)
class Relation:
    kind: str          # "equal", "hamming", "int-near", "substring"
    left: object
    right: object
    detail: str
    bits: float        # raw surprise, before family-wise adjustment


def _hamming(a, b):
    return sum(x != y for x, y in zip(a, b))


def longest_common_run(a: str, b: str) -> int:
    best = 0
    prev = [0] * (len(b) + 1)
    for i in range(1, len(a) + 1):
        cur = [0] * (len(b) + 1)
        for j in range(1, len(b) + 1):
            if a[i - 1] == b[j - 1]:
                cur[j] = prev[j - 1] + 1
                if cur[j] > best:
                    best = cur[j]
        prev = cur
    return best


def chain(a: str, b: str, anchor=6, max_gap=8, min_segments=2):
    """Collinear chain of shared runs: a copy with a few insertions/deletions in between.

    Returns (matched_chars, segments, gaps) for the best chain with at least
    `min_segments` runs, where consecutive runs are in order in both strings and separated
    by at most `max_gap` characters on either side; or None.
    """
    pos = {}
    for j in range(len(b) - anchor + 1):
        pos.setdefault(b[j:j + anchor], []).append(j)
    # maximal diagonal runs
    runs = {}
    for i in range(len(a) - anchor + 1):
        for j in pos.get(a[i:i + anchor], ()):
            d = i - j
            if d in runs and runs[d][-1][0] + runs[d][-1][2] >= i:
                si, sj, ln = runs[d][-1]
                runs[d][-1] = (si, sj, max(ln, i + anchor - si))
            else:
                runs.setdefault(d, []).append((i, j, anchor))
    segs = sorted(r for rs in runs.values() for r in rs)
    if len(segs) < min_segments:
        return None
    # longest chain by matched length (DP over segments ordered by start in a)
    best_len = [s[2] for s in segs]
    back = [None] * len(segs)
    for x in range(len(segs)):
        i1, j1, l1 = segs[x]
        for y in range(x):
            i0, j0, l0 = segs[y]
            ga, gb = i1 - (i0 + l0), j1 - (j0 + l0)
            if 0 <= ga <= max_gap and 0 <= gb <= max_gap and best_len[y] + l1 > best_len[x]:
                best_len[x] = best_len[y] + l1
                back[x] = y
    x = max(range(len(segs)), key=lambda k: best_len[k])
    path = []
    while x is not None:
        path.append(segs[x])
        x = back[x]
    path.reverse()
    if len(path) < min_segments:
        return None
    gaps = len(path) - 1
    return best_len[max(range(len(segs)), key=lambda k: best_len[k])], path, gaps


def p_chain(len_a, len_b, matched, gaps, max_gap, alphabet):
    """Union bound: choose the anchor placement, then each gap's two lengths."""
    placements = max(1, len_a) * max(1, len_b) * (2 * max_gap + 1) ** (2 * gaps)
    return min(1.0, placements / float(alphabet) ** matched)


def pairwise(items, alphabet=16, max_hamming=4, max_int_diff=256, min_substring=14,
             max_pairs=2_000_000, chain_anchor=6, chain_min_matched=20,
             adaptive_hamming=False, adaptive_min_bits=40.0):
    """items: list of (label, string). Returns Relation objects, one per pair at most.

    With adaptive_hamming the fixed cap on differing positions is replaced by a surprise
    floor: an equal-length pair is kept whenever the null probability of agreeing in that
    many positions is below 2**-adaptive_min_bits. Two random hex strings agree in about
    one position in sixteen, so a copy with a third of its digits corrupted still stands
    far outside the null.
    """
    rels = []
    strings = [(lab, s) for lab, s in items if s]
    if len(strings) * (len(strings) - 1) // 2 > max_pairs:
        raise ValueError("Too many pairs for the residual stage")
    bits_per_char = 4 if alphabet == 16 else nullmodel.math.log2(alphabet)
    # k-gram index for the substring test, so it is not O(n^2 * L^2)
    index, anchors = {}, {}
    for i, (lab, s) in enumerate(strings):
        for j in range(len(s) - min_substring + 1):
            index.setdefault(s[j:j + min_substring], set()).add(i)
        for j in range(len(s) - chain_anchor + 1):
            anchors.setdefault(s[j:j + chain_anchor], set()).add(i)
    shared, anchored = {}, {}
    for g, ids in index.items():
        if len(ids) > 1:
            for a, b in combinations(sorted(ids), 2):
                shared.setdefault((a, b), set()).add(g)
    for g, ids in anchors.items():
        if 1 < len(ids) <= 32:
            for a, b in combinations(sorted(ids), 2):
                anchored[(a, b)] = anchored.get((a, b), 0) + 1
    for i, j in combinations(range(len(strings)), 2):
        (la, a), (lb, b) = strings[i], strings[j]
        if a == b:
            rels.append(Relation("equal", la, lb, f"identical residual of {len(a)} chars",
                                 nullmodel.bits_of(nullmodel.p_exact(int(len(a) * bits_per_char)))))
            continue
        best = None
        if len(a) == len(b):
            h = _hamming(a, b)
            if h <= max_hamming or (adaptive_hamming and h * 5 <= len(a) * 3):
                p = (nullmodel.p_hamming_hex(len(a), h) if alphabet == 16
                     else nullmodel.p_hamming_dec(len(a), h))
                if h <= max_hamming or nullmodel.bits_of(p) >= adaptive_min_bits:
                    best = Relation("hamming", la, lb, f"{h} of {len(a)} chars differ", nullmodel.bits_of(p))
            d = abs(int(a, alphabet) - int(b, alphabet))
            if d <= max_int_diff:
                p = nullmodel.p_int_near(int(len(a) * bits_per_char), d)
                r = Relation("int-near", la, lb, f"integer difference {d}", nullmodel.bits_of(p))
                if best is None or r.bits > best.bits:
                    best = r
        if (i, j) in shared:
            # extend the longest shared k-gram to a maximal common substring
            k = min_substring
            g = next(iter(shared[(i, j)]))
            pa, pb = a.find(g), b.find(g)
            while pa > 0 and pb > 0 and a[pa - 1] == b[pb - 1]:
                pa -= 1; pb -= 1; k += 1
            while pa + k < len(a) and pb + k < len(b) and a[pa + k] == b[pb + k]:
                k += 1
            p = nullmodel.p_shared_substring(len(a), len(b), k, alphabet)
            r = Relation("substring", la, lb, f"shared run of {k} chars at offsets {pa}/{pb}",
                         nullmodel.bits_of(p))
            if best is None or r.bits > best.bits:
                best = r
        if anchored.get((i, j), 0) >= 2:
            c = chain(a, b, chain_anchor)
            if c and c[0] >= chain_min_matched:
                matched, path, gaps = c
                p = p_chain(len(a), len(b), matched, gaps, 8, alphabet)
                r = Relation("chain", la, lb,
                             f"{matched} chars in {len(path)} collinear runs with {gaps} gap(s): "
                             + " ".join(f"a[{i0}:{i0 + l0}]=b[{j0}:{j0 + l0}]" for i0, j0, l0 in path),
                             nullmodel.bits_of(p))
                if best is None or r.bits > best.bits:
                    best = r
        if best is not None:
            rels.append(best)
    return rels


def components(relations):
    """Connected components over relation endpoints: candidate lineages."""
    parent = {}

    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for r in relations:
        parent[find(r.left)] = find(r.right)
    groups = {}
    for r in relations:
        groups.setdefault(find(r.left), set()).update((r.left, r.right))
    return [sorted(g, key=str) for g in groups.values()]
