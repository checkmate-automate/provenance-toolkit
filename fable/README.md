# fable: generator-model provenance for published numeric values

Target: 1,000,000x better than the current package (goal, not a measured result).
What has been measured is in "Benchmark" below; the gap to the target is stated there.

`fable/` is a self-contained redesign of provenance detection for values such as
elliptic-curve seeds, example scalars and test vectors. It runs on Python 3.11 with the
standard library only, reads the repository's study tables read-only and writes only into
`fable/out/`.

```sh
python -m fable run              # analyse studies/recycled-seeds and recycled-secrets -> fable/out/
python -m fable bench            # planted benchmark, fable vs exact+substring baseline -> fable/out/benchmark.md
python -m unittest discover -s fable/tests
```

## The idea, and how it differs in kind

The existing `provenance` package asks: *is the same literal printed in two places?* It
joins on exact integers, aligns decimal substrings, and verifies declared forward
procedures case by case. All of that treats a value as an opaque string.

`fable` asks instead: *could these values have come out of the same generating process?*
A value is modelled as `generator(state)`; the evidence sought is structure that
independent uniform draws cannot share, whether or not any literal repeats:

1. **Generator template (motif.py).** Explain-excise-repeat: find the most surprising
   shared run across distinct values under a binomial null, mask it from every carrier,
   repeat. On the real seeds this discovers `4d696e676875615175` (ASCII `MinghuaQu`) in 87
   of 156 distinct hex values with no prior hint, and the per-value *residual* and *offset*
   after excision. Residuals are the generator's state; the motif is its fingerprint.
2. **Residual relations (residual.py).** Residuals are compared for small Hamming distance,
   small integer difference (counter adjacency) and collinear chains of shared runs
   (copy with insertions). Example: `sect131r1` and `sect131r2` have the motif at offsets
   0 and 11 and residuals that differ by exactly 1; `ECC2-79:P` and `ECC2K-95:P` differ by
   7. No literal is shared, so no identity join can see this.
3. **Derivation search (derive.py).** A generalisation of `provenance/forward.py`: instead
   of verifying one declared procedure per case, every value is pushed through a library of
   procedures (X9.62 Annex A.3.3 SHA-1 chain for prime and binary fields, SHA-1/SHA-256
   of bytes or text, truncations, reduction mod a curve order) and the outputs are looked up
   against every other value and parameter tuple. Cross-document derivations fall out, for
   example the Certicom challenge seed for `ECC2-353` deriving the OpenSSL `c2tnb359v1`
   coefficient `b`.
4. **Transcription channel and splits (channel.py).** For near-equal pairs the edit script
   is computed in decimal and in hex; the representation in which the difference is simple
   is the channel the value travelled through. Groups of three or more near-equal
   occurrences are aligned to a medoid and each edit operation is treated as a character;
   a split (some documents carry it, others do not) is a parsimony-informative variant.
   Direction is not inferred; document years, when given, name the earliest dated carrier
   on each side under an explicit assumption.
5. **One null model (nullmodel.py).** Every finding carries `bits = -log2 P(relation
   between two independent uniform values)`, all probabilities are conservative upper
   bounds, and `log2(number of hypotheses tested)` is subtracted before flagging at 16
   bits. Values equal to a published domain parameter are tagged *public*; shared public
   constants are citations and are never flagged.
6. **Texture (texture.py).** An exact Stirling-number test for values that use
   implausibly few distinct digits. An annotation only.

7. **Value-level relations across representations (relate.py).** Works on integers, so it
   sees what text comparison cannot: the same value printed in decimal in one document and
   hex in another, or re-padded; a value whose bytes were written in the opposite order,
   swapped within 32- or 64-bit words, nibble-reversed or complemented, with or without
   transcription errors on top; neighbours and small multiples regardless of printed form;
   and a *shared delta*, where the same unknown XOR mask or integer offset separates two or
   more disjoint pairs. One pair with a mask proves nothing; the same mask twice does.
8. **Mathematical constants (constants.py).** The fractional digits of pi, e, the golden
   ratio and the square and cube roots of the first 16 primes are computed with integer
   arithmetic, in hex and decimal. A value that reproduces a long run of one of them is
   explained by the constant, with no second occurrence needed. No pairwise method can
   make that finding. None of the values in the two shipped studies matches a constant.
9. **Motif groups (pipeline.py).** A motif carried by more than eight values is reported
   once as a group, with the documents it spans. The pairs it implies are flagged only
   when the motif alone is long enough to link two values at the corpus's pair count, and
   never for padding-like motifs. On the real seed tables the `MinghuaQu` motif is one
   group of 93 occurrences across three sources.

Corruption tolerance is set by surprise, not by a fixed cap: an equal-length pair is kept
whenever its agreement is far outside the null (residual.py), and near pairs allow up to
twelve edits with candidates admitted by two shared short runs (channel.py).

## Assumptions

- Null model: independent uniform values of their declared width. Real generators are not
  uniform, so the bit scores are evidence against independence, not against every
  alternative.
- The X9.62 procedure is implemented from its common description (SHA-1 of SEED, then of
  SEED+i, keeping the rightmost v-1 bits for prime fields and v bits for binary fields).
  Its only verification is that it reproduces the `b`, `r`, `Px` and `Qx` values in the
  repository's own tables for all 24 challenge curves, all 18 prime-field OpenSSL entries
  (16 curves and two WTLS aliases) and 18 of 24 binary-field OpenSSL entries. The entries
  that do not reproduce under this implementation (`sect163r1`, `sect233r1`, `sect283r1`,
  `sect409r1`, `sect571r1`, the `wtls11` alias, and the SEC 2 supplemental `sect163r2`
  seed) are simply absent from `derivations.csv`; no interpretation is offered.
- Document years in `corpus.DOCUMENT_DATES` are taken from prose in the repository and are
  assumptions used only to orient lineage statements.
- Public constants in the benchmark are the `secp112r1` parameters as recorded in
  `studies/recycled-seeds/data/standards_openssl.csv`.

## What it can and cannot conclude

It can show that two printed values are related by a specific, reproducible structure
(shared template, adjacent generator state, a derivation, a shared edit) and quantify how
unlikely that is under independence. It cannot establish who copied from whom, when, or
why; it cannot distinguish a shared upstream source from direct copying; and it only finds
derivations that are in its procedure library.

## Benchmark

`python -m fable bench` plants, in six synthetic documents: exact copies, decimal copies
with 1-2 digit errors, hex copies with one digit changed, X9.62-style seed-to-b
derivations, SHA-1 derivations, truncations, a six-value counter chain with the motif at
varying offsets, byte-reversed copies, the same value in decimal and padded hex, copies
with eight of forty digits corrupted, neighbours printed in different bases, and one tag
shared by twelve otherwise random values. Negatives are independent uniform values and
public constants cited by several documents. Scoring is on cross-document pairs; precision
counts false positives on labelled negatives only. Five repetitions, seeds 1000-1004,
about 103 positives and 5,400 labelled negative pairs per run:

| method | precision | recall |
|---|---|---|
| fable | 1.000 | 1.000 |
| baseline (exact match + 12-digit shared decimal substring) | 0.354 | 0.180 |

Read plainly: this is not independent evidence. The benchmark was extended by the same
author, in the same session, to cover the cases the detectors were then built to find, and
about two thirds of the positives are pairs inside the one twelve-value tag group. A perfect
score here says the detectors do what they were built to do and stay silent on the planted
negatives. It is nowhere near a measurable "1,000,000x": the ratio of two recalls bounded
by 1.0 cannot express such a factor. The target remains a goal.

The more useful numbers are the limits, measured by a separate stress probe (ten seeds
each, 60 unrelated values as noise, no false flags in any run):

| planted case | found |
|---|---|
| 20 of 40 hex digits corrupted | 10/10 |
| 22 or more of 40 hex digits corrupted | 0/10 |
| one deleted digit plus 6 substitutions | 10/10 |
| one deleted digit plus 8 substitutions | 9/10 |
| byte-reversed with 4 substitutions | 10/10 |
| byte-reversed with 8 substitutions | 6/10 |
| 24-digit tag with 2 errors at different offsets | 8/10 |
| digest embedded inside a longer value | 0/10 |
| keyed hash (unknown prefix) | 0/10 |
| value squared modulo 2^160 | 0/10 |

Controls: 2,000 random hex values plus 500 random decimals produce no flagged pair, no
derivation, no constant and no group (29 seconds).

## Known failure modes

- Derivations outside the procedure library are invisible: keyed hashes, KDFs, point
  multiplication, modular squaring, a digest embedded in a longer value.
- A single pair related by an unknown mask or offset cannot be detected in principle; the
  shared-delta stage needs the same difference at least twice.
- Two unrelated near-neighbour pairs trivially share a mask. This appeared on the real
  seed tables during development and is now excluded, at the cost of ignoring masks or
  pairings where the values on one side are within 32 bits of each other.
- A transform is only recognised if it is in the fixed list in relate.py.
- Explain-excise is greedy: a motif with more carriers can win over a longer motif with
  fewer, splitting a shared core into pieces (visible on the X9.62 decimal cores).
- Residual comparison assumes one motif per value.
- Splits need three or more near-equal occurrences; a two-document copy with an error
  yields a channel but no lineage.
- The pair stages are quadratic: 2,500 values take about half a minute, and the
  shared-delta stage is skipped above 1,500 distinct values of one width.
- The hypothesis count is per stage, not global, and the null is independent uniform
  values. Real corpora are not uniform, so every new stage is a new way to be fooled; the
  real-data run should be read finding by finding.

## Files

`corpus.py` loaders; `nullmodel.py` probabilities; `motif.py`, `residual.py`,
`derive.py`, `channel.py`, `relate.py`, `constants.py`, `texture.py` detectors; `pipeline.py` orchestration and
report; `baseline.py` the comparison method; `benchmark.py` planted cases; `__main__.py`
the CLI; `tests/` unit tests, read-only real-data tests and `test_battery.py`, an independent
battery of planted cases and controls. Outputs in `out/`: `report.md`,
`relations.csv`, `derivations.csv`, `lineages.json`, `benchmark.md`.
