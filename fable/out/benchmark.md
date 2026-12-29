# Planted benchmark

Repetitions: 5; positives per run: 103; labelled negative pairs per run: 5435.

| method | precision | recall | TP | FP | FN | unlabelled predictions |
|---|---|---|---|---|---|---|
| fable | 1.000 | 1.000 | 103.2 | 0.0 | 0.0 | 0.0 |
| baseline (exact + 12-digit substring) | 0.354 | 0.180 | 18.6 | 33.8 | 84.6 | 0.0 |

Per-run detail (seed: fable / baseline):

- 0: fable P=1.000 R=1.000 (TP 103, FP 0); baseline P=0.382 R=0.204 (TP 21, FP 34)
- 1: fable P=1.000 R=1.000 (TP 104, FP 0); baseline P=0.347 R=0.163 (TP 17, FP 32)
- 2: fable P=1.000 R=1.000 (TP 101, FP 0); baseline P=0.364 R=0.198 (TP 20, FP 35)
- 3: fable P=1.000 R=1.000 (TP 104, FP 0); baseline P=0.358 R=0.183 (TP 19, FP 34)
- 4: fable P=1.000 R=1.000 (TP 104, FP 0); baseline P=0.320 R=0.154 (TP 16, FP 34)
