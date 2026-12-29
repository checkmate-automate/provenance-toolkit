"""Orchestration: corpus -> generator model -> relations -> derivations -> lineages -> report.

All evidence carries a surprise in bits under the null model in nullmodel.py and is flagged
only after the family-wise adjustment. Values that equal a published domain parameter are
tagged `public`; a shared public constant is a citation, not evidence of copying, and such
pairs are never flagged.
"""
from __future__ import annotations

import csv
import json
import math
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from . import channel, constants, derive, motif, nullmodel, relate, residual, texture


@dataclass
class Result:
    relations: list = field(default_factory=list)     # dicts
    derivations: list = field(default_factory=list)   # dicts
    motifs: dict = field(default_factory=dict)        # alphabet -> [Motif]
    excisions: dict = field(default_factory=dict)     # key -> Excision
    near_pairs: list = field(default_factory=list)    # channel.NearPair
    lineages: list = field(default_factory=list)      # channel.Lineage
    public: set = field(default_factory=set)          # observation keys
    textures: dict = field(default_factory=dict)      # key -> (k, L, bits)
    hypotheses: dict = field(default_factory=dict)
    threshold: float = nullmodel.THRESHOLD_BITS
    groups: list = field(default_factory=list)        # dicts: motifs with many carriers
    group_pairs: set = field(default_factory=set)     # frozenset pairs implied by a group
    constants: list = field(default_factory=list)     # dicts: runs of a mathematical constant

    def flagged_pairs(self, cross_document_only=False, include_groups=True):
        """Pairs with flagged evidence. A motif shared by many values is reported once as
        a group; the pairs it implies are included here unless include_groups is False."""
        pairs = set()
        if include_groups:
            for pr in self.group_pairs:
                a, b = tuple(pr)
                if not (cross_document_only and a[0] == b[0]):
                    pairs.add(pr)
        for r in self.relations + self.derivations:
            if r["flagged"] and not r["public"]:
                if cross_document_only and r["left"][0] == r["right"][0]:
                    continue
                pairs.add(frozenset((tuple(r["left"]), tuple(r["right"]))))
        return pairs


def public_values(corpus):
    vals = set()
    for cp in corpus.params:
        for v in (cp.p, cp.a, cp.b, cp.order):
            if v is not None:
                vals.add(v)
        for k, v in cp.extra.items():
            if k == "Seed" or k in ("Px", "Qx", "r"):
                continue       # seeds and seed-derived x-coordinates are the objects of study
            vals.add(int(v, 16) if isinstance(v, str) else v)
    for o in corpus.observations:
        if o.role in ("n", "p", "order", "Order", "Prime"):
            vals.add(o.value)
    return {o.key for o in corpus.observations if o.value in vals}


def _rel_dict(kind, left, right, detail, bits, hyps, public, threshold, stage):
    adj = nullmodel.adjusted(bits, hyps)
    return dict(stage=stage, kind=kind, left=left, right=right, detail=detail,
                bits=round(bits, 1), adjusted=round(adj, 1), flagged=bool(adj >= threshold),
                public=public, same_document=left[0] == right[0])


def _merge(best, pk, d):
    """Keep the most surprising relation per pair, noting the others in its detail."""
    cur = best.get(pk)
    if cur is None:
        best[pk] = d
    elif d["adjusted"] > cur["adjusted"]:
        d["detail"] += f"; also {cur['stage']}/{cur['kind']}: {cur['detail']}"
        best[pk] = d
    else:
        cur["detail"] += f"; also {d['stage']}/{d['kind']}: {d['detail']}"


def analyse(corpus, threshold=nullmodel.THRESHOLD_BITS, motifs=True, min_motif_bits=24.0,
            max_pair_motif_carriers=8):
    res = Result(threshold=threshold)
    obs = corpus.observations
    res.public = public_values(corpus)
    by_key = {o.key: o for o in obs}
    hexes = [o for o in obs if o.base == 16]
    decs = [o for o in obs if o.base == 10]

    # 1. Generator template: motif discovery and excision (hex and decimal separately)
    for alphabet, group, k_min, k_max in ((16, hexes, 6, 24), (10, decs, 8, 30)):
        if not group:
            continue
        strings = [o.text if alphabet == 16 else o.decstr for o in group]
        found = motif.discover(strings, alphabet, k_min, k_max, min_bits=min_motif_bits) if motifs else []
        res.motifs[alphabet] = found
        for o, s in zip(group, strings):
            res.excisions[o.key] = motif.excise(s, found)

    # 2. Residual relations: compare raw strings and excised residuals, keep the best per pair
    best = {}
    for alphabet, group in ((16, hexes), (10, decs)):
        if len(group) < 2:
            continue
        hyps = math.comb(len(group), 2) * 2
        res.hypotheses[f"pairs-{alphabet}"] = hyps
        raw = [(o.key, o.text if alphabet == 16 else o.decstr) for o in group]
        exc = [(o.key, res.excisions[o.key].residual) for o in group]
        for stage, items in (("raw", raw), ("residual", exc)):
            for r in residual.pairwise(items, alphabet=alphabet, adaptive_hamming=stage == "residual"):
                if stage == "raw" and r.kind == "substring":
                    continue   # shared runs in raw text are the motif stage's job
                pk = frozenset((r.left, r.right))
                pub = r.left in res.public and r.right in res.public
                d = _rel_dict(r.kind, r.left, r.right, r.detail, r.bits, hyps, pub, threshold, stage)
                if stage == "residual":
                    ea, eb = res.excisions[r.left], res.excisions[r.right]
                    d["detail"] += f"; motif offsets {ea.offset}/{eb.offset}"
                _merge(best, pk, d)
    # Small motifs (few carriers) are tight lineages and yield pair relations; motifs with
    # many carriers are generator fingerprints and are reported as a group only.
    for alphabet, found in res.motifs.items():
        for m in found:
            carriers = [k for k, e in res.excisions.items() if e.motif == m.text or
                        m.text in (by_key[k].text if alphabet == 16 else by_key[k].decstr)]
            carriers = [k for k in carriers if by_key[k].base == (16 if alphabet == 16 else 10)]
            if len(carriers) > max_pair_motif_carriers:
                # Reported once as a group. The pairs it implies are flagged only when the
                # motif alone is long enough to link two values at the corpus's pair count,
                # and never for padding-like motifs (one or two distinct symbols).
                n_all = sum(1 for o in obs if o.base == (16 if alphabet == 16 else 10))
                pair_hyps = max(1, math.comb(n_all, 2))
                lens = sorted(len(by_key[k].text if alphabet == 16 else by_key[k].decstr) for k in carriers)
                p = nullmodel.p_shared_substring(lens[-1], lens[-1], len(m.text), alphabet)
                pair_adj = nullmodel.adjusted(nullmodel.bits_of(p), pair_hyps)
                padding = len(set(m.text)) <= 2
                live = [k for k in carriers if k not in res.public]
                implies = bool(pair_adj >= threshold and not padding and m.bits >= threshold)
                if implies:
                    for i in range(len(live)):
                        for j in range(i + 1, len(live)):
                            res.group_pairs.add(frozenset((live[i], live[j])))
                res.groups.append(dict(
                    motif=m.text, alphabet=alphabet, carriers=sorted(carriers, key=str),
                    documents=sorted({k[0] for k in carriers}), bits=round(m.bits, 1),
                    pair_adjusted=round(pair_adj, 1), padding=padding, pairs_implied=implies,
                    flagged=bool(m.bits >= threshold and not padding)))
                continue
            for i in range(len(carriers)):
                for j in range(i + 1, len(carriers)):
                    a, b = carriers[i], carriers[j]
                    pk = frozenset((a, b))
                    pub = a in res.public and b in res.public
                    d = _rel_dict("motif", a, b, f"shared motif `{m.text}` ({len(carriers)} carriers)",
                                  m.bits, 1, pub, threshold, "motif")
                    _merge(best, pk, d)
    # 2b. Value-level relations across representations (cross-base, padding, byte order,
    # arithmetic). These use integers, so they see what the text stages cannot.
    found, tested = relate.search(obs)
    res.hypotheses["value-relations"] = tested
    for r in found:
        pub = r.left in res.public and r.right in res.public
        _merge(best, frozenset((r.left, r.right)),
               _rel_dict(r.kind, r.left, r.right, r.detail, r.bits, tested, pub, threshold, "value"))
    # Channel note for decimal text relations: how much do the hex forms share?
    for d in best.values():
        a, b = by_key[d["left"]], by_key[d["right"]]
        if a.base == 10 and b.base == 10 and d["kind"] in ("motif", "chain", "substring"):
            d["detail"] += f"; hex forms share at most {residual.longest_common_run(a.hexstr, b.hexstr)} chars (decimal channel)"
    res.relations = sorted(best.values(), key=lambda d: -d["adjusted"])

    # 3. Derivation search
    ders, tested = derive.search(obs, corpus.params)
    res.hypotheses["derivations"] = tested
    for d in ders:
        pub = d.source in res.public and d.target in res.public
        res.derivations.append(_rel_dict(d.procedure, d.source, d.target, d.detail, d.bits,
                                         tested, pub, threshold, "derivation"))
    res.derivations.sort(key=lambda d: -d["adjusted"])

    # 4. Transcription channel and lineages
    pairs = channel.near_pairs(obs)
    hyps = math.comb(len(obs), 2) * 2
    res.hypotheses["near-pairs"] = hyps
    kept = []
    for p in pairs:
        pub = p.left.key in res.public and p.right.key in res.public
        d = _rel_dict(f"near-{p.channel}", p.left.key, p.right.key,
                      f"edit distance {p.distance} in {p.channel} (vs {p.other_distance}); ops {list(p.script)}",
                      p.bits, hyps, pub, threshold, "channel")
        if d["flagged"]:
            kept.append(p)
        _merge(best, frozenset((p.left.key, p.right.key)), d)
    res.relations = sorted(best.values(), key=lambda d: -d["adjusted"])
    # exact duplicates join the lineage graph as zero-distance pairs
    by_value = {}
    for o in obs:
        by_value.setdefault(o.value, []).append(o)
    for group in by_value.values():
        for i in range(1, len(group)):
            if group[0].key not in res.public:
                kept.append(channel.NearPair(group[0], group[i], "hex" if group[0].base == 16 else "decimal",
                                             0, (), 0, nullmodel.BITS_CAP))
    res.lineages = channel.lineages(kept, corpus.dates)

    # 5. Mathematical constants: a value explained by pi, e, a root, with no second occurrence
    hits, tested = constants.search(obs)
    res.hypotheses["constants"] = tested
    for h in hits:
        adj = nullmodel.adjusted(h.bits, tested)
        res.constants.append(dict(key=h.key, constant=h.constant, base=h.base, length=h.length,
                                  offset_in_value=h.offset_in_value, offset_in_constant=h.offset_in_constant,
                                  bits=round(h.bits, 1), adjusted=round(adj, 1), flagged=bool(adj >= threshold)))
    res.constants.sort(key=lambda d: -d["adjusted"])

    # 6. Texture annotation
    for o in obs:
        res.textures[o.key] = texture.texture(o.text, o.base)
    return res


def key_str(k):
    return " / ".join(str(x) for x in k)


def write_report(res, corpus, out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with (out / "relations.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["stage", "kind", "left", "right", "bits", "adjusted", "flagged", "public", "same_document", "detail"])
        for r in res.relations:
            w.writerow([r["stage"], r["kind"], key_str(r["left"]), key_str(r["right"]), r["bits"],
                        r["adjusted"], r["flagged"], r["public"], r["same_document"], r["detail"]])
    with (out / "derivations.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["procedure", "source", "target", "bits", "adjusted", "flagged", "detail"])
        for d in res.derivations:
            w.writerow([d["kind"], key_str(d["left"]), key_str(d["right"]), d["bits"], d["adjusted"],
                        d["flagged"], d["detail"]])
    motifs = {str(a): [dict(text=m.text, carriers=m.carriers, bits=round(m.bits, 1)) for m in ms]
              for a, ms in res.motifs.items()}
    lineages = []
    for L in res.lineages:
        lineages.append(dict(channel=L.channel, medoid=key_str(L.medoid.key),
                             members=[key_str(o.key) for o in L.members],
                             splits=[dict(op=list(sp["op"]), with_op=sp["with_op"], without_op=sp["without_op"],
                                          earliest_with=sp["earliest_with"], earliest_without=sp["earliest_without"])
                                     for sp in L.splits]))
    groups = [dict(g, carriers=[key_str(k) for k in g["carriers"]]) for g in res.groups]
    consts = [dict(c, key=key_str(c["key"])) for c in res.constants]
    (out / "lineages.json").write_text(json.dumps(dict(motifs=motifs, groups=groups, constants=consts,
                                                       lineages=lineages, hypotheses=res.hypotheses),
                                                  indent=1), encoding="utf-8")
    lines = ["# fable run report", "",
             f"Observations: {len(corpus.observations)}; parameter tuples: {len(corpus.params)}; "
             f"public-constant observations: {len(res.public)}.",
             f"Threshold: adjusted surprise >= {res.threshold} bits. Hypotheses: {res.hypotheses}.", ""]
    lines.append("## Discovered motifs (generator template)")
    for a, ms in res.motifs.items():
        for m in ms[:10]:
            ascii_ = ""
            if a == 16 and len(m.text) % 2 == 0:
                try:
                    txt = bytes.fromhex(m.text).decode("ascii")
                    if txt.isprintable():
                        ascii_ = f" (ASCII {txt!r})"
                except (ValueError, UnicodeDecodeError):
                    pass
            lines.append(f"- base {a}: `{m.text}`{ascii_} in {m.carriers} distinct values, {m.bits:.0f} bits")
    lines += ["", f"## Motif groups ({len(res.groups)}): one generator fingerprint shared by many values", ""]
    for g in res.groups:
        lines.append(f"- base {g['alphabet']}: `{g['motif']}` in {len(g['carriers'])} occurrences across "
                     f"{len(g['documents'])} document(s) {g['documents']}, {g['bits']:.0f} bits; "
                     + ("padding-like, not treated as a link" if g["padding"] else
                        f"pairs implied: {g['pairs_implied']} (per-pair adjusted {g['pair_adjusted']} bits)"))
    lines += ["", f"Pairs implied by motif groups: {len(res.group_pairs)}.", ""]
    flagged_consts = [c for c in res.constants if c["flagged"]]
    lines += [f"## Values reproducing a mathematical constant ({len(flagged_consts)})", ""]
    for c in flagged_consts:
        lines.append(f"- {key_str(c['key'])}: {c['length']} base-{c['base']} digits of {c['constant']} "
                     f"from fractional digit {c['offset_in_constant']}, {c['adjusted']} bits")
    kinds = Counter(r["kind"] for r in res.relations if r["flagged"] and not r["public"])
    lines += ["", f"## Flagged relations ({sum(kinds.values())}) by kind: {dict(kinds)}", ""]
    for r in res.relations:
        if r["flagged"] and not r["public"]:
            lines.append(f"- [{r['stage']}/{r['kind']}, {r['adjusted']} bits] {key_str(r['left'])} <> "
                         f"{key_str(r['right'])}: {r['detail']}")
    procs = Counter(d["kind"] for d in res.derivations if d["flagged"])
    lines += ["", f"## Derivations ({sum(procs.values())}) by procedure: {dict(procs)}", ""]
    for d in res.derivations:
        if d["flagged"]:
            lines.append(f"- [{d['kind']}, {d['adjusted']} bits] {key_str(d['left'])} -> {key_str(d['right'])}: {d['detail']}")
    lines += ["", f"## Lineages with informative splits ({len(res.lineages)})", ""]
    for L in lineages:
        lines.append(f"- {L['channel']} lineage around {L['medoid']}: {len(L['members'])} members")
        for e in L["splits"]:
            lines.append(f"  - split on {e['op']}: with {e['with_op']} (earliest dated {e['earliest_with']}) vs "
                         f"without {e['without_op']} (earliest dated {e['earliest_without']}); "
                         "dates are assumed publication years and do not fix direction")
    pub_pairs = sum(1 for r in res.relations if r["public"] and r["adjusted"] >= res.threshold)
    lines += ["", f"Relations between public constants suppressed as citations: {pub_pairs}.",
              "", "## Texture (values using suspiciously few distinct symbols, >= 20 bits)", ""]
    for k, (ks, L_, b) in sorted(res.textures.items(), key=lambda kv: -kv[1][2]):
        if b >= 20:
            lines.append(f"- {key_str(k)}: {ks} distinct symbols over {L_} positions, {b:.0f} bits")
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out / "report.md"
