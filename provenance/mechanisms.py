"""Generation-mechanism tests for a single value or a corpus.

Where the documentary checks in :mod:`provenance.core` establish *relationships*
between published values, this module asks a different question: *how was a value
generated?* Each test returns a verdict -- ``fit``, ``excluded`` or
``inconclusive`` -- with a reproducible witness. Stdlib only.

The battery is the one developed for the B-163 (sect163r2) seed study:

* ``drand48`` family -- ``lrand48`` (31-bit words), ``mrand48`` (32-bit words)
  and the prime-curve pipeline ``lrand48() >> 23`` (20 bytes, recovered by LLL);
* a *general* LCG test that solves the multiplier and increment from the value
  itself, covering every linear congruential generator at once;
* corpus-relative tests -- exact reuse, per-block increment, whole-integer
  offset, shared 32-bit blocks and the nearest Hamming neighbour;
* the ``MinghuaQu`` marker / flank check used by the recycling corpus.

Feedback generators (glibc ``random()``, Mersenne Twister) and hashes of an
unknown input are reported as ``inconclusive``: a single value does not carry
enough output to confirm or refute them.
"""
from dataclasses import dataclass, asdict
from fractions import Fraction as Fr
import csv
import datetime as dt
import hashlib

# drand48 / lrand48 constants: state = (A*state + C) mod 2**48
M48 = 1 << 48
A48 = 0x5DEECE66D
C48 = 0xB
AINV48 = pow(A48, -1, M48)
SRAND48_MARKER = 0x330E          # srand48 fixes the low 16 bits of the state
MARKER = b"MinghuaQu"            # Certicom seed marker


@dataclass(frozen=True)
class Result:
    name: str
    verdict: str                 # "fit" | "excluded" | "inconclusive" | "present" | "absent"
    witness: str = ""
    detail: dict | None = None


# --------------------------------------------------------------------------- #
# value helpers
# --------------------------------------------------------------------------- #
def to_int(value):
    """Accept an int, a 0x/bare hex string, or a decimal string."""
    if isinstance(value, int):
        return value
    s = value.strip()
    if s.lower().startswith("0x"):
        return int(s, 16)
    if all(c in "0123456789abcdefABCDEF" for c in s) and any(c in "abcdefABCDEF" for c in s):
        return int(s, 16)
    try:
        return int(s)
    except ValueError:
        return int(s, 16)


def words(v, obits, nbits=160):
    n = nbits // obits
    return [(v >> (obits * (n - 1 - i))) & ((1 << obits) - 1) for i in range(n)]


# --------------------------------------------------------------------------- #
# drand48 family
# --------------------------------------------------------------------------- #
def _step(s):
    return (A48 * s + C48) % M48


def _back(s):
    return (AINV48 * ((s - C48) % M48)) % M48


def _recover_shift(ws, shift):
    """If ws are successive (state >> shift) outputs, return the state that
    produced ws[0]; brute-force the ``shift`` hidden low bits."""
    w0 = ws[0]
    for guess in range(1 << shift):
        s = (w0 << shift) | guess
        ok = True
        for w in ws[1:]:
            s = _step(s)
            if (s >> shift) != w:
                ok = False
                break
        if ok:
            return (w0 << shift) | guess
    return None


def _timestamp(state1, max_back=1_000_000):
    """Step back from a recovered state to an srand48 seeding state."""
    s = state1
    for i in range(1, max_back + 1):
        s = _back(s)
        if (s & 0xFFFF) == SRAND48_MARKER:
            t = s >> 16
            for scale, label in ((1, "raw"), (2, "clock-doubled"), (0.5, "clock-halved")):
                v = int(t * scale)
                try:
                    year = dt.datetime.fromtimestamp(v, dt.timezone.utc).year
                except (OSError, ValueError, OverflowError):
                    continue
                if 1990 <= year <= 2005:
                    iso = dt.datetime.fromtimestamp(v, dt.timezone.utc).date().isoformat()
                    return dict(back=i, seedval=t, label=label, unix=v, date=iso)
    return None


def _test_shift(value, shift, name, note):
    for order in ("BE", "LE"):
        ws = words(value, 32 if shift == 16 else 32)  # 5 x 32-bit words
        if order == "LE":
            ws = ws[::-1]
        if shift == 17 and any(w >= (1 << 31) for w in ws):
            continue  # a 31-bit lrand48 output can never set the top bit
        state = _recover_shift(ws, shift)
        if state is not None:
            ts = _timestamp(state)
            w = f"state=0x{state:012X} ({order})"
            if ts:
                w += f", srand48 ~{ts['date']} ({ts['label']})"
            return Result(name, "fit", w, dict(order=order, state=state, timestamp=ts))
    return Result(name, "excluded", note)


def test_lrand48(value):
    return _test_shift(value, 17, "lrand48 (31-bit words)",
                       "not five consecutive lrand48 outputs (either byte order)")


def test_mrand48(value):
    return _test_shift(value, 16, "mrand48 (32-bit words)",
                       "not five consecutive mrand48 outputs (either byte order)")


# --------------------------------------------------------------------------- #
# prime-curve pipeline: 20 bytes, each = lrand48() >> 23 == state >> 40 (LLL)
# --------------------------------------------------------------------------- #
def _lll(B, delta=Fr(99, 100)):
    B = [list(map(int, r)) for r in B]
    n = len(B)

    def gso():
        Bs, mu = [], [[Fr(0)] * n for _ in range(n)]
        for i in range(n):
            bi = [Fr(x) for x in B[i]]
            for j in range(i):
                denom = sum(Bs[j][k] * Bs[j][k] for k in range(len(B[i])))
                mu[i][j] = sum(Fr(B[i][k]) * Bs[j][k] for k in range(len(B[i]))) / denom
                bi = [bi[k] - mu[i][j] * Bs[j][k] for k in range(len(bi))]
            Bs.append(bi)
        return Bs, mu

    Bs, mu = gso()
    k = 1
    while k < n:
        for j in range(k - 1, -1, -1):
            if abs(mu[k][j]) > Fr(1, 2):
                q = round(mu[k][j])
                B[k] = [B[k][t] - q * B[j][t] for t in range(len(B[k]))]
                Bs, mu = gso()
        lhs = sum(Bs[k][t] * Bs[k][t] for t in range(len(Bs[k])))
        rhs = (delta - mu[k][k - 1] ** 2) * sum(Bs[k - 1][t] * Bs[k - 1][t] for t in range(len(Bs[k - 1])))
        if lhs >= rhs:
            k += 1
        else:
            B[k], B[k - 1] = B[k - 1], B[k]
            Bs, mu = gso()
            k = max(k - 1, 1)
    return B


def _babai(B, target):
    n = len(B)
    Bs, mu = [], [[Fr(0)] * n for _ in range(n)]
    for i in range(n):
        bi = [Fr(x) for x in B[i]]
        for j in range(i):
            denom = sum(Bs[j][k] * Bs[j][k] for k in range(len(B[i])))
            mu[i][j] = sum(Fr(B[i][k]) * Bs[j][k] for k in range(len(B[i]))) / denom
            bi = [bi[k] - mu[i][j] * Bs[j][k] for k in range(len(bi))]
        Bs.append(bi)
    b = [Fr(x) for x in target]
    for i in range(n - 1, -1, -1):
        ci = round(sum(b[k] * Bs[i][k] for k in range(len(b))) / sum(Bs[i][k] * Bs[i][k] for k in range(len(b))))
        b = [b[k] - ci * B[i][k] for k in range(len(b))]
    return [int(target[k] - b[k]) for k in range(len(target))]


def _solve_prime(seed_bytes, order="BE", nsamp=10):
    bs = list(seed_bytes) if order == "BE" else list(seed_bytes)[::-1]
    h = bs
    Ai, Bi = [1], [0]
    for i in range(1, 20):
        Ai.append((A48 * Ai[-1]) % M48)
        Bi.append((A48 * Bi[-1] + C48) % M48)
    cs = [(h[i] * (1 << 40) - (Ai[i] * h[0] * (1 << 40)) % M48 - Bi[i]) % M48 for i in range(1, nsamp)]
    m = nsamp - 1
    basis = [[0] * (m + 1) for _ in range(m)]
    for i in range(m):
        basis[i][i] = M48
    basis.append([Ai[i + 1] for i in range(m)] + [1])
    target = [cs[i] + (1 << 39) for i in range(m)] + [0]
    v = _babai(_lll(basis), target)
    l0 = v[-1] & ((1 << 40) - 1)
    s0 = (h[0] << 40) | l0
    s, out = s0, []
    for _ in range(20):
        out.append(s >> 40)
        s = _step(s)
    return s0 if out == h else None


def test_prime_pipeline(value):
    seed = value.to_bytes(20, "big")
    for order in ("BE", "LE"):
        state = _solve_prime(seed, order)
        if state is not None:
            ts = _timestamp(state)
            w = f"state=0x{state:012X} ({order})"
            if ts:
                w += f", srand48 ~{ts['date']} ({ts['label']})"
            return Result("prime pipeline (lrand48>>23)", "fit", w, dict(order=order, state=state))
    return Result("prime pipeline (lrand48>>23)", "excluded",
                  "not twenty consecutive lrand48()>>23 bytes (either byte order)")


# --------------------------------------------------------------------------- #
# general LCG: solve a, c from the value's own words
# --------------------------------------------------------------------------- #
def test_general_lcg(value):
    for obits in (32, 16):
        for order in ("BE", "LE"):
            ws = words(value, obits)
            if order == "LE":
                ws = ws[::-1]
            if len(ws) < 4:
                continue
            m = 1 << obits
            d1 = (ws[1] - ws[0]) % m
            try:
                inv = pow(d1, -1, m)
            except ValueError:
                continue
            a = ((ws[2] - ws[1]) % m * inv) % m
            c = (ws[1] - a * ws[0]) % m
            if all((a * ws[i] + c) % m == ws[i + 1] for i in range(len(ws) - 1)):
                return Result("general LCG", "fit",
                              f"{obits}-bit, {order}: a=0x{a:0{obits // 4}x} c=0x{c:0{obits // 4}x}",
                              dict(obits=obits, order=order, a=a, c=c))
    return Result("general LCG", "excluded",
                  "not consecutive states of any 32-bit or 16-bit LCG (either byte order)")


# --------------------------------------------------------------------------- #
# marker / corpus
# --------------------------------------------------------------------------- #
def test_marker(value):
    b = value.to_bytes(20, "big")
    idx = b.find(MARKER)
    if idx < 0:
        return Result("Certicom marker", "absent", "no 'MinghuaQu' marker in the seed")
    flank = (b[:idx] + b[idx + len(MARKER):]).hex()
    return Result("Certicom marker", "present",
                  f"marker at byte {idx}; flank {flank}", dict(offset=idx, flank=flank))


def _blocks(v):
    return [(v >> (32 * (4 - i))) & 0xFFFFFFFF for i in range(5)]


def _signed32(d):
    d &= 0xFFFFFFFF
    return d - (1 << 32) if d > (1 << 31) else d


def test_corpus(value, corpus, max_block_delta=1 << 16, target_id=None):
    """corpus: list of (id, int160). Looks for a *derivational* edit relation --
    per-block increment, whole-integer offset or a uniform block increment --
    to some other value, and reports the nearest Hamming neighbour.

    Exact equality is *not* a mechanism finding: a value matching its own corpus
    row is self-reference, and genuine reuse between distinct published values is
    already surfaced by the documentary checks in :mod:`provenance.core`. Rows
    equal to the target (or sharing ``target_id``) are set aside and reported as
    context only.
    """
    if not corpus:
        return Result("corpus relation", "inconclusive", "no corpus supplied")
    tb = _blocks(value)
    identical = [cid for cid, s in corpus if s == value and cid != target_id]
    others = [(cid, s) for cid, s in corpus if s != value and cid != target_id]
    best = None   # (hamming, id)
    hits = []
    for cid, s in others:
        ham = bin(value ^ s).count("1")
        if best is None or ham < best[0]:
            best = (ham, cid)
        dl = [_signed32(tb[i] - b) for i, b in enumerate(_blocks(s))]
        eq = sum(1 for d in dl if d == 0)
        nz = [d for d in dl if d != 0]
        off = _signed32(value - s) if (value - s) & ~0xFFFFFFFF == 0 else None
        if eq >= 3 and all(abs(d) <= max_block_delta for d in nz):
            hits.append((cid, f"{5 - eq} block(s) differ by {nz}"))
        elif len(set(dl)) == 1 and abs(dl[0]) <= max_block_delta:
            hits.append((cid, f"uniform block increment {dl[0]:+d}"))
        elif off is not None and abs(off) <= max_block_delta:
            hits.append((cid, f"whole-integer offset {off:+d}"))
    context = f" ({len(identical)} identical corpus entr{'y' if len(identical)==1 else 'ies'}: "\
              f"{', '.join(identical)}; documentary, not generative)" if identical else ""
    if hits:
        return Result("corpus relation", "fit",
                      "; ".join(f"{cid}: {why}" for cid, why in hits[:4]) + context,
                      dict(hits=hits, identical=identical))
    detail = dict(nearest=best, identical=identical)
    where = f"nearest {best[1]} at {best[0]}/160 bits" if best else "corpus has no other values"
    return Result("corpus relation", "excluded",
                  f"no derivational edit relation; {where}{context}", detail)


# --------------------------------------------------------------------------- #
# profile
# --------------------------------------------------------------------------- #
def profile(value, corpus=None, target_id=None):
    v = to_int(value)
    if v.bit_length() > 160:
        raise ValueError("Mechanism tests target 160-bit seeds")
    tests = [test_lrand48(v), test_mrand48(v), test_prime_pipeline(v),
             test_general_lcg(v), test_marker(v)]
    if corpus is not None:
        tests.append(test_corpus(v, corpus, target_id=target_id))
    tests.append(Result("feedback PRNG / hash-of-input", "inconclusive",
                        "glibc random(), Mersenne Twister and hashes of an unknown input "
                        "cannot be tested from a single 160-bit value"))
    generative = [t for t in tests if t.name not in ("Certicom marker", "feedback PRNG / hash-of-input")]
    fits = [t for t in generative if t.verdict == "fit"]
    summary = ("fits: " + ", ".join(t.name for t in fits)) if fits else \
        "excluded from every testable generation mechanism"
    return dict(value=f"{v:040x}", bits=v.bit_length(), summary=summary,
                tests=[asdict(t) for t in tests])


def load_corpus(path, id_col="id", seed_col="seed"):
    """Read a seeds.csv-style file (id, seed-hex) into [(id, int160)]."""
    out = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            h = (row.get(seed_col) or "").strip()
            if len(h) == 40:
                out.append((row.get(id_col, "?"), int(h, 16)))
    return out


def format_profile(p):
    lines = [f"value 0x{p['value']}  ({p['bits']} bits)", ""]
    width = max(len(t["name"]) for t in p["tests"])
    for t in p["tests"]:
        line = f"  {t['name']:<{width}}  {t['verdict'].upper():<12}"
        if t["witness"]:
            line += t["witness"]
        lines.append(line)
    lines += ["", f"  => {p['summary']}"]
    return "\n".join(lines)
