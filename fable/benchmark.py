"""Planted benchmark: fable versus an exact-match-plus-substring baseline.

Each repetition builds a synthetic corpus of six documents with:
  positives  exact copies; copies with 1-2 decimal digit errors; copies with one hex digit
             changed; X9.62-style seed -> b derivations; SHA-1 derivations; truncations;
             one counter chain (shared motif at varying offsets, residual advancing by small
             steps).
  negatives  independent uniform values (hex and decimal) across documents; public domain
             parameters cited by several documents.
Pairs that are neither planted positives nor labelled negatives (for example two members of
the same counter chain compared with a random value) are ignored when scoring.

Precision = TP / (TP + FP over labelled negatives); recall = TP / planted positives.

The public constants are the secp112r1 parameters as recorded in the repository's own table
studies/recycled-seeds/data/standards_openssl.csv (p, a, b, order), copied here as literals.
"""
from __future__ import annotations

import random
from itertools import combinations
from pathlib import Path

from . import baseline, derive, pipeline
from .corpus import Corpus, CurveParams, Observation, dec_obs, hex_obs

SECP112R1 = dict(p=0xdb7c2abf62e35e668076bead208b, a=0xdb7c2abf62e35e668076bead2088,
                 b=0x659ef8ba043916eede8911702b22, order=0xdb7c2abf62e35e7628dfac6561c5)
DOCS = ["Doc A", "Doc B", "Doc C", "Doc D", "Doc E", "Doc F"]


def _hex(rng, bits):
    return format(rng.getrandbits(bits), f"0{bits // 4}x")


def _dec_error(rng, s, edits):
    s = list(s)
    for _ in range(edits):
        i = rng.randrange(1, len(s))
        if rng.random() < 0.5:
            s[i] = rng.choice([d for d in "0123456789" if d != s[i]])
        else:
            s.insert(i, rng.choice("0123456789"))
    return "".join(s)


def build(rng, n_random_hex=40, n_random_dec=20):
    obs, positives, negatives = [], set(), []
    counter = [0]

    def loc():
        counter[0] += 1
        return f"item {counter[0]}"

    def add(o):
        obs.append(o)
        return o.key

    # negatives: independent uniform values
    neg_keys = []
    for _ in range(n_random_hex):
        neg_keys.append(add(hex_obs(rng.choice(DOCS), loc(), "rand", _hex(rng, 160))))
    for _ in range(n_random_dec):
        neg_keys.append(add(dec_obs(rng.choice(DOCS), loc(), "rand", str(rng.getrandbits(160)))))
    # negatives: public constants cited in three documents each
    pub_keys = []
    for name, v in SECP112R1.items():
        for d in rng.sample(DOCS, 3):
            pub_keys.append(add(hex_obs(d, loc(), name, format(v, "x"))))
    params = [CurveParams("secp112r1", "SEC 2", 112, False, **SECP112R1)]
    # positives
    for _ in range(5):                       # exact copies
        v = str(rng.getrandbits(160))
        a, b = rng.sample(DOCS, 2)
        positives.add(frozenset((add(dec_obs(a, loc(), "d", v)), add(dec_obs(b, loc(), "d", v)))))
    for edits in (1, 2, 1, 2, 1):            # decimal transcription errors
        v = str(rng.getrandbits(160))
        a, b = rng.sample(DOCS, 2)
        positives.add(frozenset((add(dec_obs(a, loc(), "k", v)),
                                 add(dec_obs(b, loc(), "k", _dec_error(rng, v, edits))))))
    for _ in range(3):                       # one hex digit changed
        v = _hex(rng, 160)
        i = rng.randrange(len(v))
        w = v[:i] + rng.choice([c for c in "0123456789abcdef" if c != v[i]]) + v[i + 1:]
        a, b = rng.sample(DOCS, 2)
        positives.add(frozenset((add(hex_obs(a, loc(), "seed", v)), add(hex_obs(b, loc(), "seed", w)))))
    for m in (163, 163, 233, 283):           # X9.62-style binary-field derivation seed -> b
        seed = _hex(rng, 160)
        b = derive.x962_chain(bytes.fromhex(seed), m, True)
        a, d = rng.sample(DOCS, 2)
        positives.add(frozenset((add(hex_obs(a, loc(), "seed", seed)),
                                 add(hex_obs(d, loc(), "b", format(b, f"0{(m + 3) // 4}x"))))))
    for _ in range(3):                       # SHA-1 of the raw bytes
        x = _hex(rng, 160)
        y = derive.hashlib.sha1(bytes.fromhex(x)).hexdigest()
        a, d = rng.sample(DOCS, 2)
        positives.add(frozenset((add(hex_obs(a, loc(), "x", x)), add(hex_obs(d, loc(), "h", y)))))
    for _ in range(2):                       # low 128 bits
        x = _hex(rng, 256)
        a, d = rng.sample(DOCS, 2)
        positives.add(frozenset((add(hex_obs(a, loc(), "x", x)), add(hex_obs(d, loc(), "t", x[-32:])))))
    # counter chain: motif at varying offsets, residual advancing by 1..5
    motif = _hex(rng, 72)
    base = rng.getrandbits(88)
    chain_keys = []
    for i in range(6):
        base += rng.randrange(1, 6)
        res = format(base, "022x")
        off = rng.randrange(0, 23)
        chain_keys.append(add(hex_obs(rng.choice(DOCS), loc(), "seed", res[:off] + motif + res[off:])))
    for a, b in combinations(chain_keys, 2):
        positives.add(frozenset((a, b)))
    # harder cases added after an independent battery found gaps
    for _ in range(2):                       # bytes written in the opposite order
        x = _hex(rng, 160)
        a, d = rng.sample(DOCS, 2)
        positives.add(frozenset((add(hex_obs(a, loc(), "x", x)),
                                 add(hex_obs(d, loc(), "x", bytes.fromhex(x)[::-1].hex())))))
    for _ in range(2):                       # decimal in one document, padded hex in another
        n = rng.getrandbits(150)
        a, d = rng.sample(DOCS, 2)
        positives.add(frozenset((add(dec_obs(a, loc(), "x", str(n))),
                                 add(hex_obs(d, loc(), "x", format(n, "040x"))))))
    for _ in range(2):                       # eight of forty hex digits corrupted
        x = _hex(rng, 160)
        y = list(x)
        for i in rng.sample(range(len(y)), 8):
            y[i] = rng.choice([c for c in "0123456789abcdef" if c != y[i]])
        a, d = rng.sample(DOCS, 2)
        positives.add(frozenset((add(hex_obs(a, loc(), "x", x)), add(hex_obs(d, loc(), "x", "".join(y))))))
    for step in (3, 900):                    # neighbours printed in different bases
        n = rng.getrandbits(160)
        a, d = rng.sample(DOCS, 2)
        positives.add(frozenset((add(dec_obs(a, loc(), "x", str(n))),
                                 add(hex_obs(d, loc(), "x", format(n + step, "040x"))))))
    tag = _hex(rng, 96)                      # one tag shared by twelve otherwise random values
    tag_keys = [add(hex_obs(DOCS[i % len(DOCS)], loc(), "tagged",
                            _hex(rng, 4 * rng.randrange(4, 20)) + tag + _hex(rng, 4 * rng.randrange(4, 20))))
                for i in range(12)]
    for a, b in combinations(tag_keys, 2):
        positives.add(frozenset((a, b)))
    # only cross-document pairs are scored (the baseline never links within a document)
    by_key = {o.key: o for o in obs}
    positives = {p for p in positives if len({by_key[k].document for k in p}) == 2}
    # labelled negative pairs: random-random and public-public (across documents)
    for a, b in combinations(neg_keys, 2):
        if by_key[a].document != by_key[b].document:
            negatives.append(frozenset((a, b)))
    for a, b in combinations(pub_keys, 2):
        if by_key[a].document != by_key[b].document:
            negatives.append(frozenset((a, b)))
    # random values versus everything planted are also labelled negatives
    planted = {k for p in positives for k in p}
    for a in neg_keys:
        for b in planted:
            if by_key[a].document != by_key[b].document:
                negatives.append(frozenset((a, b)))
    return Corpus(obs, params), positives, set(negatives)


def score(predicted, positives, negatives):
    tp = len(predicted & positives)
    fp = len(predicted & negatives)
    unl = len(predicted - positives - negatives)
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / len(positives) if positives else 1.0
    return dict(tp=tp, fp=fp, fn=len(positives) - tp, unlabelled=unl,
                precision=precision, recall=recall)


def run(seeds=range(5), out_dir=None, threshold=16.0):
    rows = []
    for s in seeds:
        rng = random.Random(1000 + s)
        corpus, pos, neg = build(rng)
        res = pipeline.analyse(corpus, threshold=threshold)
        f = score(res.flagged_pairs(cross_document_only=True), pos, neg)
        b = score(baseline.predict(corpus.observations), pos, neg)
        rows.append((s, f, b, len(pos), len(neg)))

    def mean(key, which):
        return sum(r[which][key] for r in rows) / len(rows)

    lines = ["# Planted benchmark", "",
             f"Repetitions: {len(rows)}; positives per run: {rows[0][3]}; labelled negative pairs per run: {rows[0][4]}.",
             "", "| method | precision | recall | TP | FP | FN | unlabelled predictions |", "|---|---|---|---|---|---|---|"]
    summary = {}
    for name, which in (("fable", 1), ("baseline (exact + 12-digit substring)", 2)):
        p, r = mean("precision", which), mean("recall", which)
        summary[name] = dict(precision=round(p, 3), recall=round(r, 3))
        lines.append(f"| {name} | {p:.3f} | {r:.3f} | {mean('tp', which):.1f} | {mean('fp', which):.1f} | "
                     f"{mean('fn', which):.1f} | {mean('unlabelled', which):.1f} |")
    lines += ["", "Per-run detail (seed: fable / baseline):", ""]
    for s, f, b, _, _ in rows:
        lines.append(f"- {s}: fable P={f['precision']:.3f} R={f['recall']:.3f} (TP {f['tp']}, FP {f['fp']}); "
                     f"baseline P={b['precision']:.3f} R={b['recall']:.3f} (TP {b['tp']}, FP {b['fp']})")
    text = "\n".join(lines) + "\n"
    if out_dir:
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        (out / "benchmark.md").write_text(text, encoding="utf-8")
    return summary
