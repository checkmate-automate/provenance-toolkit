# Case study 03 | Certicom ECC Challenge archive

Run `python -m provenance run studies/certicom-archive --pdf` from the project root. Omit the PDF option if ReportLab is unavailable. Python 3.11+ and OpenSSL 3 libcrypto with binary curve support are required. The study uses the adjacent Recycled Seeds fixtures and runs offline.

## Evidence

[Certicom Curves List](https://certicom.com/en/curves-list) supplies 15 binary and nine prime challenges. [The 2009 report](https://www.certicom.com/content/dam/certicom/images/pdfs/challenge-2009.pdf) supplies the ten dated answers in section 6.1. The remaining 14 have no answer in that section. This is a historical snapshot. Dates and solver attribution have no independent verification here.

The pinned JSON removes grouping spaces and uses hex for numerical fields except field degree m and polynomial exponents. ECCp-109's answer was printed in decimal. Unlabelled prime x and y pairs follow their preceding seed. ECC2K-163 repeats a = 1 where b would appear. The fixture interprets this as b = 1. The 15 binary starting points per role use the published choice of y.

## What the results mean

- The 66 seed checks cover 18 curve outputs and 48 starting x values. Eight prime point checks use the point-seed continuation documented in Recycled Seeds footnote 1. Literal Algorithms 7 and 8 differ on those eight. Six Koblitz curves carry no curve seed.
- The 30 binary cofactor checks compare both final coordinates. Prime h is 1. Prime y values are supplied and validated on the curve. The nine prime coefficient equations check consistency without choosing a unique b.
- OpenSSL validates both points on each curve and verifies that the published n sends each to infinity. This is a necessary condition, with no primality or whole-curve point count claim. All 48 expected encodings are 00, explaining the generic equality count.
- The ten known answers are checked against both coordinates of Q in uncompressed point encoding. The run does not infer missing answers.
- These 163 checks share inputs. They are reproducible comparisons, not independent statistical observations. Recycled Seeds and this study draw on the same original publication.

## Blind forward verification

Run `python -m provenance blind studies/certicom-archive` from the checkout. Results go in a new timestamped directory under `build/blind-certicom`. Use `--out` to specify a new directory. Existing runs are never overwritten.

The mode covers the 14 entries without an answer in section 6.1. A separate isolated Python interpreter receives only the pinned blind-inputs.json data on stdin. Its temporary directory contains the worker and public cofactor arithmetic. A Python audit hook blocks opens during prediction. This guards against accidental reads, not malicious code. The parent writes the predictions, records a local UTC timestamp and prints the SHA-256 commitment before opening archive.json. Save the printed digest separately for later auditing.

Both variants are predeclared. The paper interpretation is the primary score. The printed interpretation is a comparison and its discrepancies do not cause an error exit. Each result file shows both. Numeric comparisons ignore leading zero padding. Inputs contain the published auxiliary binary y values. Prime y values and unknown challenge answers are outside the prediction set. This is a retrospective check of a known corpus. No new solutions are inferred.
