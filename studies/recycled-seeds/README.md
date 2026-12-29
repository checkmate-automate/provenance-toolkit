# Recycled Seeds · documentary reconciliation

The study compares the supplied December 2026 HTML manuscript with the author's 108-row role ledger and three source tables. Run from the checkout root with Python 3.11 or later.

```sh
python -m provenance validate studies/recycled-seeds
python -m provenance run studies/recycled-seeds
```

Open build/recycled-seeds/report.html. For a one-page summary add --pdf with the optional ReportLab dependency installed. These are local author-supplied research materials. No permission to redistribute the manuscript or source tables is implied.

## Evidence and correction

Section 2's first row should say **38**. The graph package README groups the 38 OpenSSL and SEC 2 roles and four normal-basis roles into a single standards subtotal of 42. The manuscript presents the four as a separate row. Using 42 in the first row counts them twice.

| Source | Paper | Ledger |
|---|---:|---:|
| OpenSSL 3.5.5 with SEC 2 supplement | 42 | 38 |
| X9.62 normal basis | 4 | 4 |
| Certicom Challenge | 66 | 66 |
| Sum of source rows | 112 | 108 |

The paper's total row of 108 is correct. One known manuscript discrepancy is expected for this edition. It is distinct from observation-level review flags.

The 108 roles are 60 curve assignments (E), 24 first-point assignments (P) and 24 second-point assignments (Q). All 102 distinct values are compared as 20-byte strings. Four same-role pairs agree with the names in section 3.1. Two cross-role pairs agree with the literal values in section 3.3. These checks establish seed identities only.

## Source trail

The data directory contains only four table files from Original files/Certicom_Provenance_Graph.zip inside Cryptography_Research_Complete (10).zip. The inner ZIP SHA-256 is 9a43fa6850fc1cfc115c0d92d9ac922e5061b830764117e4290c16ec0c93f331. The standalone seeds.csv in the outer archive is byte-identical. File digests are pinned in study.json. No executable from these archives is used.

- standards_openssl.csv includes controls outside the manuscript scope. Select sec*, prime*, c2* and wap-* names. Collapse identical parameter records and group by the complete recorded parameter tuple excluding the seed. This yields 65 names, 57 domains and 37 domains with an explicit Seed field. [SEC 2 version 1.0 §3.4.3](https://www.secg.org/SEC2-Ver-1.0.pdf#page=34) supplies the missing sect163r2 field, giving 38. Its literal is transcribed in provenance/ledger.py.
- normal_basis.tsv contributes four further E records.
- challenge.tsv contributes 18 E records plus P and Q for each of the 24 challenges. On 22 December 2026 two values in its published Qx column were corrected against the Certicom challenge list: ECC2-89 (one dropped E, now 01BE721F8E3B6DBEE40DCE98) and ECC2-109 (one dropped B, now 02DC77273A0B4961A85C6B12027B). The archive copy has odd-length hex strings in both places. That column is not used by the ledger checks. The pinned digest in study.json was updated; the other three files are unchanged from the archive.
- seeds.csv is matched one-to-one by identifier, source and value against those records. Alias labels are checked separately. No input columns are interpreted as code.

The CSV exports reconciliation.csv and identities.csv and matching SQLite tables preserve both the source breakdown and the exact row references. Counts reported by the manuscript remain in sources.csv and comparisons.csv. The consistency check is against supplied transcriptions. No claims about parameter generation, security or the other research experiments are reproduced by this adapter.
