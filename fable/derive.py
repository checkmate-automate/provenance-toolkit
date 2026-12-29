"""Derivation search: is any value in the corpus a known function of another value?

Unlike provenance/forward.py, which verifies one *declared* procedure per case, this module
searches: every candidate input is pushed through every procedure in the library and the
outputs are looked up against every other value in the corpus (and against curve
parameter tuples). A hit means "value Y is procedure(X)" with a null probability of
roughly 2**-width(Y); independent random values essentially never produce hits.

Procedure library (each is an ASSUMPTION about a public procedure, written from the
descriptions in ANSI X9.62-1998 Annex A.3.3 / SEC 1 as they are commonly described; the
only verification performed here is that the implementation reproduces published values in
the repository's own tables):

  x962-prime   W = SHA-1 chain from SEED (first block keeps the rightmost v-1 bits);
               accepted if b^2 * W == a^3 (mod p) for a parameter tuple (p, a, b), or if
               W equals a published value.
  x962-binary  Same chain with the first block keeping the rightmost v bits; accepted if
               W equals a parameter b or any published value of the same field size.
  sha1 / sha256 of the raw bytes of X, or of X's decimal/hex ASCII text; accepted if the
               digest or one of its left/right truncations equals a corpus value.
               Hashes: SHA-1, SHA-2 family, MD5. Inputs also include the upper-case hex
               text, the bytes reversed, the value advanced by a small counter, and the
               digest itself (the hash applied twice).
  mod-order    X mod n for any curve order n in the parameter tables.
  truncate     low or high w bits of X for any width w present in the corpus.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass

from . import nullmodel


@dataclass(frozen=True)
class Derivation:
    procedure: str
    source: object       # label of the input observation
    target: object       # label of the output observation or parameter tuple
    detail: str
    bits: float


def _sha1(b: bytes) -> bytes:
    return hashlib.sha1(b).digest()


def x962_chain(seed: bytes, t: int, binary: bool) -> int:
    """SHA-1 expansion of SEED to t bits (binary) or t-1 bits (prime), as described above."""
    s = (t - 1) // 160
    v = t - 160 * s
    keep = v if binary else v - 1
    w = int.from_bytes(_sha1(seed), "big") & ((1 << keep) - 1)
    z = int.from_bytes(seed, "big")
    g = len(seed) * 8
    for i in range(1, s + 1):
        block = ((z + i) % (1 << g)).to_bytes(len(seed), "big")
        w = (w << 160) | int.from_bytes(_sha1(block), "big")
    return w


def _label(o):
    return o.key if hasattr(o, "key") else o


DEGENERATE_BITS = 32


def degenerate(o):
    """A value such as 0, 1 or a small cofactor printed at full field width. Its declared
    width says nothing about how surprising it is to hit, so it is neither a source nor a
    target for derivations (a Koblitz curve's a = 0 satisfies X mod n == 0 for every X)."""
    return o.value.bit_length() < DEGENERATE_BITS


HASHES = ("sha1", "sha256", "md5", "sha224", "sha384", "sha512")


def search(observations, params=(), widths=None, hash_names=HASHES, counters=(1, 2, 3, -1)):
    """Return Derivation objects for every procedural relation found in the corpus."""
    index = {}
    for o in observations:
        index.setdefault(o.value, []).append(o)
    widths = sorted(widths or {o.bits for o in observations})
    results = []
    tested = 0

    def lookup(proc, src, value, detail, bits):
        nonlocal tested
        tested += 1
        for tgt in index.get(value, ()):
            if tgt is src or tgt.value == src.value or degenerate(tgt):
                continue
            results.append(Derivation(proc, _label(src), _label(tgt), detail, bits))

    for o in observations:
        if o.base != 16 or degenerate(o):
            continue
        seed = o.value.to_bytes((o.bits + 7) // 8, "big")
        # X9.62 chains against every parameter tuple whose field size is plausible
        for cp in params:
            if cp.bits < 8:
                continue
            w = x962_chain(seed, cp.bits, cp.binary)
            tested += 1
            if cp.binary:
                if cp.b is not None and w == cp.b and cp.b != o.value:
                    results.append(Derivation("x962-binary", _label(o), (cp.document, cp.name, "b"),
                                              f"b == SHA-1 chain of seed, m={cp.bits}",
                                              nullmodel.bits_of(nullmodel.p_exact(cp.bits))))
            else:
                if cp.p and cp.a is not None and cp.b is not None and w != 0:
                    if (cp.b * cp.b * w - cp.a ** 3) % cp.p == 0:
                        results.append(Derivation("x962-prime", _label(o), (cp.document, cp.name, "b"),
                                                  f"b^2*r == a^3 mod p with r = SHA-1 chain, t={cp.bits}",
                                                  nullmodel.bits_of(1.0 / cp.p)))
                r = cp.extra.get("r")
                if r is not None and w == r:
                    results.append(Derivation("x962-prime", _label(o), (cp.document, cp.name, "r"),
                                              f"published r == SHA-1 chain of seed, t={cp.bits}",
                                              nullmodel.bits_of(nullmodel.p_exact(cp.bits - 1))))
            for role in ("Px", "Qx"):
                x = cp.extra.get(role)
                if x is not None and w == x and x != o.value:
                    results.append(Derivation("x962-" + ("binary" if cp.binary else "prime"), _label(o),
                                              (cp.document, cp.name, role),
                                              f"{role} == SHA-1 chain of seed, {cp.bits} bits",
                                              nullmodel.bits_of(nullmodel.p_exact(cp.bits - 1))))
        # Also look the chain outputs up against *observations* of each width
        # A hex literal of width w may print a field element of m in (w-7 .. w] bits (padding
        # to whole hex digits or bytes), so the chain is tried at each of those field sizes.
        for w0 in widths:
            if w0 < 64:
                continue
            for t in range(max(64, w0 - 7), w0 + 1):
                for binary in (True, False):
                    w = x962_chain(seed, t, binary)
                    lookup("x962-" + ("binary" if binary else "prime"), o, w,
                           f"SHA-1 chain of seed to {t} bits", nullmodel.bits_of(nullmodel.p_exact(t - 1)))
    # Generic hash-of-value and truncations
    for o in observations:
        if degenerate(o):
            continue
        raw = o.value.to_bytes(max(1, (o.bits + 7) // 8), "big")
        inputs = [("bytes", raw), ("dec-ascii", o.decstr.encode()), ("hex-ascii", o.hexstr.encode()),
                  ("HEX-ascii", o.hexstr.upper().encode()), ("bytes reversed", raw[::-1])]
        for c in counters:      # the value advanced as a counter before hashing
            if o.value + c in index:
                continue        # that neighbour is itself in the corpus: its own derivation says it
            inputs.append((f"bytes{c:+d}", ((o.value + c) % (1 << (8 * len(raw)))).to_bytes(len(raw), "big")))
        for hname in hash_names:
            dbits = hashlib.new(hname).digest_size * 8
            twice = [(f"{hname}(bytes)", hashlib.new(hname, raw).digest())]   # hash applied twice
            for enc, data in inputs + twice:
                digest = int.from_bytes(hashlib.new(hname, data).digest(), "big")
                lookup(f"{hname}({enc})", o, digest, "full digest", nullmodel.bits_of(nullmodel.p_exact(dbits)))
                for w in widths:
                    if 32 <= w < dbits:
                        lookup(f"{hname}({enc})[low {w}]", o, digest & ((1 << w) - 1), f"low {w} bits",
                               nullmodel.bits_of(nullmodel.p_exact(w)))
                        lookup(f"{hname}({enc})[high {w}]", o, digest >> (dbits - w), f"high {w} bits",
                               nullmodel.bits_of(nullmodel.p_exact(w)))
        for cp in params:
            if cp.order and o.value >= cp.order:
                lookup("mod-order", o, o.value % cp.order, f"X mod n({cp.name})",
                       nullmodel.bits_of(nullmodel.p_exact(cp.order.bit_length())))
        for w in widths:
            if 32 <= w < o.bits:
                lookup(f"truncate[low {w}]", o, o.value & ((1 << w) - 1), f"low {w} bits of X",
                       nullmodel.bits_of(nullmodel.p_exact(w)))
                lookup(f"truncate[high {w}]", o, o.value >> (o.bits - w), f"high {w} bits of X",
                       nullmodel.bits_of(nullmodel.p_exact(w)))
    # de-duplicate: one derivation per (source, target), keeping the most surprising
    best = {}
    for d in results:
        k = (d.source, d.target)
        if k not in best or d.bits > best[k].bits:
            best[k] = d
    return list(best.values()), tested
