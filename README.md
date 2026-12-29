# Provenance

An offline Python toolkit for checking and documenting the provenance of published worked examples. A study has a source catalogue, observations, validation rules and reproducible outputs. The included **Recycled Secrets** study runs from a pinned snapshot of [Ashok Monks' research package](https://github.com/checkmate-automate/recycled-scalars/tree/a029572d7497910349d6acd6316b1a5476d1a4a6).

## Run the reference study

From the project root with Python 3.11 or later, run the following commands. No install or network access is required for the core suite.

```sh
python -m provenance validate studies/recycled-secrets
python -m provenance run studies/recycled-secrets
python -m unittest discover -s tests -v
```

Open **build/recycled-secrets/report.html**. Expand any check to read its output or any review category to inspect the source rows. The full run takes about a minute on the development machine. Validation checks the manifest, schema and joins without executing the archived research scripts.

For PDF export, install the optional extra and use the PDF switch. The editable install also provides the `provenance` command. The studies live in the checkout and can be passed by absolute path.

```sh
python -m pip install -e ".[pdf]"
python -m provenance report studies/recycled-secrets --pdf
```

Both run and report recompute the study. Use `--out my-output` for a dedicated output directory. Generated folders are replaced on successful runs, including any previous PDF if the switch is omitted. Keep personal files elsewhere. A failed run leaves the previous successful report in place.

## What gets checked

| Evidence | Interpretation |
|---|---|
| Observed | Each value has a document, location, role, source row and exact decimal representation. |
| Verified | The suite checks hexadecimal equivalence, duplicate observation keys, expected counts, exact reuse and cross-document matches. |
| Inferred | The reference report labels interpretation separately. Shared source material does not establish copying direction. |
| Unresolved | Missing role labels and conflicting party labels remain visible for manual source review. |

The reference study contains **150 records**. Eight X9.62 entries, four ISO entries, 24 GEC 2 selections and 114 X9.63 mentions describe **18 distinct integers**. Mentions can repeat within one example. The 153 comparisons in Figure 2 use one pair per distinct integer combination. The 26 GEC 2 equal pairs use individual selections. These counts use different denominators.

The full reference run checks 38 file digests, executes 12 archived scripts and one supplementary audit in a temporary copy, and compares their text outputs after normalising line endings and trailing whitespace. It checks six public signature equations and reconstructs 24 public points. Three SVGs redraw the paper's alignments, distribution and documentary links from the study records and reproduced results. The original standards are not included. Review the [source limitations](studies/recycled-secrets/snapshot/SOURCES.md) before interpreting the results.

## Second study · Recycled Seeds

The [source reconciliation](studies/recycled-seeds/README.md) compares the manuscript with its role ledger and three documentary source tables. It runs separately from Recycled Secrets and executes no code from the supplied ZIP.

```sh
python -m provenance validate studies/recycled-seeds
python -m provenance run studies/recycled-seeds
```

Open build/recycled-seeds/report.html. All 108 roles match supplied source values, including one supplemental entry from SEC 2. The ledger has 102 distinct values and six exact pairs. Section 2's first row counts 42 instead of 38. The other four standards roles already have a separate row. See reconciliation.csv for the correction and identities.csv for exact row references.

The format registry in provenance/studies.py assigns each study an input parser, equality rule and optional fixed replay function. The second study preserves all 20 bytes of each value, including leading zeros. The standard CSV format compares integer values.

## Forward verification of public test vectors

```sh
python -m provenance run studies/forward-verification
```

[The mechanism-v1 adapter](studies/forward-verification/README.md) compares a declared transformation with published expected outputs. The example checks four X9.62 message representatives and both outputs of seven HKDF test cases. Inspect build/forward-verification/report.html or forward.csv. Use only public inputs because reports include the complete bytes. The adapter makes no inference about the origin of those inputs.

## Mechanism tests

The documentary studies above establish *relationships* between published values. The mechanism battery asks the complementary question — *how was a value generated?* — and reports, for one 160-bit seed, which generation mechanisms **fit** and which are **excluded**, each with a reproducible witness.

```sh
python -m provenance mechanism 74D59FF07F6B413D0EA14B344B20A2DB049B50C3
python -m provenance mechanism <seed-hex> --corpus studies/recycled-seeds/data/seeds.csv --id sect163r2:E
```

The first (NIST B-233) recovers as a timestamp-seeded `lrand48` run (~1998-04-17). The battery covers the `drand48` family (`lrand48`, `mrand48`, the `lrand48()>>23` prime pipeline recovered by LLL), a general LCG test that solves the multiplier and increment from the value itself, and — with `--corpus` — per-block increment, whole-integer offset and nearest-Hamming relations, plus the `MinghuaQu` marker check. Feedback generators (glibc `random()`, Mersenne Twister) and hashes of an unknown input are reported `inconclusive`: a single value carries too little output to test them. Stdlib only; add `--json` for machine-readable output. NIST B-163 (`sect163r2`) returns *excluded from every testable mechanism*, the result that regression test `tests/test_mechanisms.py` pins.

## Start another study

```sh
python -m provenance init studies/example
```

Edit the generated study.json and populate records.csv. Alternatively import a CSV into a new folder with `python -m provenance import studies/example my-records.csv`. The target must be new.

```csv
document,location,role,decimal,hex
Draft A,Annex 1,example,12345,3039
Edition B,Table 4,example,12345,0x3039
Edition B,Table 5,,42,2A
```

One row represents one occurrence. The document, location and role together identify it. The role column may be blank, which creates a review entry. Use canonical unsigned decimals with no leading zeros. The optional hex column accepts upper or lower case and an optional 0x prefix. Import long values into spreadsheets as text. Inspect untrusted CSVs as plain text before opening them in spreadsheet software.

```json
{
  "title": "Example editions",
  "format": "csv-v1",
  "documents": {"Draft A": "1998 draft", "Edition B": "1999 edition"},
  "expected": {"Distinct values": 2, "Review rows": 1}
}
```

The documents and expected fields are optional. When supplied, the document names must exactly match the CSV. Expected metric names match the report. A missing metric or different count fails the run. Run `python -m provenance run studies/example` to build the report. CSV studies use only the reusable documentary checks. They cannot specify executable code. The paper's specialised calculations stay in its own adapter.

## Evidence exports

- report.html is self-contained for offline viewing. Markdown and LaTeX summaries accompany it.
- records.csv, links.csv and review.csv contain observations, shared-value counts and open questions.
- evidence.json preserves the study configuration, runtime, input digest, observations, checks and group membership.
- evidence.sqlite stores text-form integers and joins observations to review entries by id.
- checks/ contains the 13 reproduced outputs for the reference study.

```sql
SELECT document, location, role, reason, source
FROM review JOIN observations USING (id)
ORDER BY id;
```

The pinned release is preserved under studies/recycled-secrets/snapshot with its original MIT licence and citation. The snapshot manifest is byte-sensitive. Do not edit it in place. Review new releases and update the fixed digest and adapter deliberately. Isolated Python mode and a temporary directory help reproducibility but are not a sandbox for untrusted scripts.

## Case study 03

[Certicom ECC Challenge archive](studies/certicom-archive/README.md) covers 24 challenges and ten published answers from 2009. Run `python -m provenance run studies/certicom-archive` with OpenSSL 3 supporting binary curves.
