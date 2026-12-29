#!/usr/bin/env python3
"""
provenance_scan.py - produce standardized-curve constants and run the full
cryptographic-provenance battery over them. Standard library only.

It answers, for every curve it can load:
  * is the 160-bit SHA-1 SEED the output of a C PRNG (lrand48 / mrand48 /
    the prime-curve lrand48>>23 pipeline) or any LCG, and when was it seeded;
  * do several seeds come from one srand48 run (common-origin streams);
  * is the curve coefficient b (or the base-point x) a nothing-up-my-sleeve
    constant (frac of sqrt/cbrt, sin), a hash of the other parameters, or a
    low-discriminant CM curve.

Sources (pick any; all optional):
  --curves-dir DIR   a clone of https://github.com/J08nY/std-curves (its
                     curves/ folder) -> harvests p,a,b,G,order and any seed
  --clone            git clone std-curves into ./std-curves first
  --seeds CSV        a CSV with columns id,seed (hex) -> seed battery + streams
                     (e.g. your own seeds.csv)

Examples:
  python3 provenance_scan.py --clone
  python3 provenance_scan.py --curves-dir std-curves/curves --seeds seeds.csv
  python3 provenance_scan.py --seeds seeds.csv --fast          # skip slow LLL
  python3 provenance_scan.py --curves-dir std-curves/curves --counters 1000000

Outputs all_seeds.csv and all_constants.csv, and prints every HIT.
"""
import argparse, csv, glob, hashlib, json, math, os, subprocess, sys
from fractions import Fraction as Fr
from math import isqrt, gcd

# ---------------------------------------------------------------- drand48 ----
M48, A48, C48 = 1 << 48, 0x5DEECE66D, 0xB
AINV48 = pow(A48, -1, M48)
MARK = 0x330E
_step = lambda s: (A48 * s + C48) % M48
_back = lambda s: (AINV48 * ((s - C48) % M48)) % M48


def icbrt(n):
    if n < 2:
        return max(n, 0)
    x = 1 << ((n.bit_length() + 2) // 3)
    while True:
        y = (2 * x + n // (x * x)) // 3
        if y >= x:
            break
        x = y
    while x * x * x > n:
        x -= 1
    while (x + 1) ** 3 <= n:
        x += 1
    return x


def words(v, obits, nbits=160):
    n = nbits // obits
    return [(v >> (obits * (n - 1 - i))) & ((1 << obits) - 1) for i in range(n)]


def _recover_shift(ws, shift):
    w0 = ws[0]
    for g in range(1 << shift):
        s = (w0 << shift) | g
        ok = True
        for w in ws[1:]:
            s = _step(s)
            if (s >> shift) != w:
                ok = False
                break
        if ok:
            return (w0 << shift) | g
    return None


def _timestamp(state1, max_back=1_000_000):
    s = state1
    for i in range(1, max_back + 1):
        s = _back(s)
        if (s & 0xFFFF) == MARK:
            t = s >> 16
            for sc, lab in ((1, "raw"), (2, "x2"), (0.5, "/2")):
                v = int(t * sc)
                try:
                    y = __import__("datetime").datetime.fromtimestamp(
                        v, __import__("datetime").timezone.utc)
                except (OSError, ValueError, OverflowError):
                    continue
                if 1990 <= y.year <= 2005:
                    return f"{y.date()} ({lab})"
    return None


def test_lrand48(v):
    for order in ("BE", "LE"):
        ws = words(v, 32)
        if order == "LE":
            ws = ws[::-1]
        if any(w >= (1 << 31) for w in ws):
            continue
        s = _recover_shift(ws, 17)
        if s is not None:
            return f"lrand48 {order} srand48~{_timestamp(s)}", s
    return None, None


def test_mrand48(v):
    for order in ("BE", "LE"):
        ws = words(v, 32)
        if order == "LE":
            ws = ws[::-1]
        s = _recover_shift(ws, 16)
        if s is not None:
            return f"mrand48 {order}"
    return None


# ---- prime pipeline (lrand48>>23, 20 bytes) via LLL ----
def _lll(B, delta=Fr(99, 100)):
    B = [list(map(int, r)) for r in B]
    n = len(B)

    def gso():
        Bs, mu = [], [[Fr(0)] * n for _ in range(n)]
        for i in range(n):
            bi = [Fr(x) for x in B[i]]
            for j in range(i):
                d = sum(Bs[j][k] * Bs[j][k] for k in range(len(B[i])))
                mu[i][j] = sum(Fr(B[i][k]) * Bs[j][k] for k in range(len(B[i]))) / d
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
        if sum(Bs[k][t] ** 2 for t in range(len(Bs[k]))) >= \
           (delta - mu[k][k - 1] ** 2) * sum(Bs[k - 1][t] ** 2 for t in range(len(Bs[k - 1]))):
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
            d = sum(Bs[j][k] * Bs[j][k] for k in range(len(B[i])))
            mu[i][j] = sum(Fr(B[i][k]) * Bs[j][k] for k in range(len(B[i]))) / d
            bi = [bi[k] - mu[i][j] * Bs[j][k] for k in range(len(bi))]
        Bs.append(bi)
    b = [Fr(x) for x in target]
    for i in range(n - 1, -1, -1):
        ci = round(sum(b[k] * Bs[i][k] for k in range(len(b))) / sum(Bs[i][k] ** 2 for k in range(len(b))))
        b = [b[k] - ci * B[i][k] for k in range(len(b))]
    return [int(target[k] - b[k]) for k in range(len(target))]


def test_prime_pipeline(v, nsamp=10):
    sb = v.to_bytes(20, "big")
    Ai, Bi = [1], [0]
    for i in range(1, 20):
        Ai.append((A48 * Ai[-1]) % M48)
        Bi.append((A48 * Bi[-1] + C48) % M48)
    for order in ("BE", "LE"):
        h = list(sb) if order == "BE" else list(sb)[::-1]
        cs = [(h[i] * (1 << 40) - (Ai[i] * h[0] * (1 << 40)) % M48 - Bi[i]) % M48 for i in range(1, nsamp)]
        m = nsamp - 1
        basis = [[0] * (m + 1) for _ in range(m)]
        for i in range(m):
            basis[i][i] = M48
        basis.append([Ai[i + 1] for i in range(m)] + [1])
        tgt = [cs[i] + (1 << 39) for i in range(m)] + [0]
        l0 = _babai(_lll(basis), tgt)[-1] & ((1 << 40) - 1)
        s = (h[0] << 40) | l0
        out = []
        for _ in range(20):
            out.append(s >> 40)
            s = _step(s)
        if out == h:
            s0 = (h[0] << 40) | l0
            return f"prime-pipeline {order} srand48~{_timestamp(s0)}"
    return None


# ---------------------------------------------------- general LCG / NUMS ----
def general_lcg(v, nbits):
    for obits in (32, 16):
        if nbits % obits:
            continue
        ws = words(v, obits, nbits)
        if len(ws) < 4:
            continue
        for order, W in (("BE", ws), ("LE", ws[::-1])):
            if len(set(W)) <= 2:          # constant / near-constant: degenerate
                continue
            m = 1 << obits
            try:
                inv = pow((W[1] - W[0]) % m, -1, m)
            except ValueError:
                continue
            a = ((W[2] - W[1]) % m * inv) % m
            c = (W[1] - a * W[0]) % m
            if a in (0, 1):               # a=0 constant, a=1 mere arithmetic run
                continue
            if all((a * W[i] + c) % m == W[i + 1] for i in range(len(W) - 1)):
                return f"LCG {obits}b {order} a={a:#x} c={c:#x}"
    return None


def nums(v, bits, kmax=4000):
    for k in range(2, kmax):
        if isqrt(k << (2 * bits)) - (isqrt(k) << bits) == v:
            return f"frac(sqrt({k}))"
        if icbrt(k << (3 * bits)) - (icbrt(k) << bits) == v:
            return f"frac(cbrt({k}))"
    return None


def sin_probe(v, bits, kmax=400):
    scale = 1 << bits
    for k in range(1, kmax):
        if int(scale * abs(math.sin(k))) == v:
            return f"floor(2^{bits}*|sin({k})|)"
    return None


def _algs(d):
    o = {a: hashlib.new(a, d).digest() for a in
         ("md5", "sha1", "sha224", "sha256", "sha384", "sha512")}
    for extra in ("sha3_256", "streebog256"):
        try:
            o[extra] = hashlib.new(extra, d).digest()
        except Exception:
            pass
    return o


def hash_params(v, nbytes, params, names):
    tgt = v.to_bytes(nbytes, "big")
    cands = [s.encode() for s in names]
    for pv in params:
        if pv is None:
            continue
        nb = (pv.bit_length() + 7) // 8
        cands += [pv.to_bytes(nb, "big"), hex(pv)[2:].encode(),
                  hex(pv)[2:].upper().encode(), str(pv).encode()]
    for d in cands:
        for al, dg in _algs(d).items():
            if tgt in (dg, dg[:nbytes], dg[-nbytes:]):
                return f"{al}({d[:28]!r})"
    return None


def hash_counter(v, nbytes, limit):
    tgt = v.to_bytes(nbytes, "big")
    for i in range(limit):
        if hashlib.sha256(str(i).encode()).digest()[:nbytes] == tgt:
            return f"sha256(str {i})"
        if hashlib.sha256(i.to_bytes(8, "big")).digest()[:nbytes] == tgt:
            return f"sha256(u64 {i})"
    return None


def cm_discriminant(p, n):
    t = p + 1 - n
    sf = abs(t * t - 4 * p)
    f = 2
    while f < 10 ** 5 and f * f <= sf:
        while sf % (f * f) == 0:
            sf //= f * f
        f += 1
    return sf


# ------------------------------------------------------------- streams ------
def streams(seed_corpus, max_steps=2_000_000):
    rec = []
    for cid, v in seed_corpus:
        for order in ("BE", "LE"):
            ws = words(v, 32)
            if order == "LE":
                ws = ws[::-1]
            if any(w >= (1 << 31) for w in ws):
                continue
            s = _recover_shift(ws, 17)
            if s is not None:
                rec.append((cid, s))
                break
    anchor = {}
    for cid, s in rec:
        st = s
        for _ in range(5):
            anchor[st] = cid
            st = _step(st)
    parent = {cid: cid for cid, _ in rec}
    find = lambda x: x if parent[x] == x else find(parent[x])
    for cid, s in rec:
        st = s
        for _ in range(max_steps):
            st = _step(st)
            h = anchor.get(st)
            if h is not None and h != cid:
                parent[find(cid)] = find(h)
                break
    comps = {}
    for cid, _ in rec:
        comps.setdefault(find(cid), []).append(cid)
    dates = {cid: _timestamp(s) for cid, s in rec}
    return rec, [m for m in comps.values() if len(m) > 1], dates


# ------------------------------------------------------------- loading ------
def _h(x):
    if isinstance(x, dict):
        x = x.get("raw") or x.get("x") or x.get("p") or x.get("poly")
    if isinstance(x, str):
        return x[2:] if x.lower().startswith("0x") else x
    return ""


def load_curves(curves_dir):
    out = []
    for path in sorted(glob.glob(os.path.join(curves_dir, "*.json"))):
        try:
            doc = json.load(open(path, encoding="utf-8"))
        except Exception:
            continue
        cat = os.path.basename(path)[:-5]
        for c in doc.get("curves", []):
            field = c.get("field", {}) or {}
            g = c.get("generator", {}) or {}
            ptype = (field.get("type") or "").lower()
            out.append(dict(
                id=f"{cat}:{c.get('name')}", prime=("binary" not in ptype),
                p=_h(field.get("p")), a=_h(c.get("a")), b=_h(c.get("b")),
                gx=_h(g.get("x")), gy=_h(g.get("y")),
                order=_h(c.get("order")), seed=_h(c.get("seed"))))
    return out


def as_int(hexstr):
    return int(hexstr, 16) if hexstr else None


# --------------------------------------------------------------- main -------
def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--curves-dir")
    ap.add_argument("--clone", action="store_true")
    ap.add_argument("--seeds")
    ap.add_argument("--fast", action="store_true", help="skip slow LLL prime-seed recovery")
    ap.add_argument("--counters", type=int, default=0, help="brute-force hash(counter) bound")
    ap.add_argument("--max-steps", type=int, default=2_000_000, help="stream reach bound")
    args = ap.parse_args()

    if args.clone and not args.curves_dir:
        if not os.path.isdir("std-curves"):
            subprocess.run(["git", "clone", "--depth", "1",
                            "https://github.com/J08nY/std-curves"], check=True)
        args.curves_dir = "std-curves/curves"

    seed_corpus = []          # (id, int) for 160-bit seeds
    curves = []
    if args.curves_dir:
        curves = load_curves(args.curves_dir)
        with open("all_constants.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["id", "p", "a", "b", "gx", "gy", "order", "seed"])
            for c in curves:
                w.writerow([c["id"], c["p"], c["a"], c["b"], c["gx"], c["gy"], c["order"], c["seed"]])
        for c in curves:
            if c["seed"] and len(c["seed"]) == 40:
                seed_corpus.append((c["id"], int(c["seed"], 16)))
        print(f"loaded {len(curves)} curves -> all_constants.csv")

    if args.seeds:
        with open(args.seeds, encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                h = (row.get("seed") or "").strip()
                if len(h) == 40:
                    seed_corpus.append((row.get("id", "?"), int(h, 16)))

    # de-dup seeds by id
    seen = {}
    for cid, v in seed_corpus:
        seen.setdefault(cid, v)
    seed_corpus = list(seen.items())
    if seed_corpus:
        with open("all_seeds.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["id", "seed"])
            for cid, v in seed_corpus:
                w.writerow([cid, f"{v:040x}"])
        print(f"{len(seed_corpus)} 160-bit seeds -> all_seeds.csv")

    hits = []

    # ---- seed battery ----
    for cid, v in seed_corpus:
        r, _ = test_lrand48(v)
        r = r or test_mrand48(v) or (None if args.fast else test_prime_pipeline(v)) \
            or general_lcg(v, 160)
        if r:
            hits.append(("SEED", cid, r))

    # ---- common-origin streams ----
    if seed_corpus:
        rec, strms, dates = streams(seed_corpus, args.max_steps)
        if rec:
            print(f"\nlrand48/prime-recoverable seeds: {len(rec)}")
            for cid, _ in rec:
                print(f"    {cid}  srand48~{dates[cid]}")
        for s in strms:
            hits.append(("STREAM", "+".join(s), "one srand48 run"))

    # ---- seedless constant battery (prime curves) ----
    for c in curves:
        if not c["prime"] or not c["b"] or not c["p"]:
            continue
        p, a, b = as_int(c["p"]), as_int(c["a"]), as_int(c["b"])
        n, gx = as_int(c["order"]), as_int(c["gx"])
        bits = p.bit_length()
        nbytes = (bits + 7) // 8
        for label, val in (("b", b), ("Gx", gx)):
            if val is None:
                continue
            r = (general_lcg(val, ((bits + 31) // 32) * 32) or nums(val, bits)
                 or sin_probe(val, bits)
                 or hash_params(val, nbytes, [p, a, n], [c["id"].split(":")[-1]])
                 or (hash_counter(val, nbytes, args.counters) if args.counters else None))
            if r:
                hits.append(("CONST", f"{c['id']} {label}", r))
        if n:
            d = cm_discriminant(p, n)
            if d < 10 ** 9:
                hits.append(("CM", c["id"], f"low-discriminant CM |D|={d}"))

    # ---- report ----
    print("\n" + "=" * 60)
    if hits:
        print(f"{len(hits)} HIT(S):")
        for kind, who, what in hits:
            print(f"  [{kind}] {who}: {what}")
    else:
        print("no provenance structure found in any loaded value")
    print("=" * 60)


if __name__ == "__main__":
    main()
