"""Command line: `python -m fable run [--out DIR]` and `python -m fable bench [--out DIR]`.

Reads the study tables read-only and writes only into fable/out/ (or --out).
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent


def cmd_run(args):
    from . import corpus, pipeline
    t0 = time.time()
    c = corpus.load_all(REPO)
    res = pipeline.analyse(c, threshold=args.threshold)
    report = pipeline.write_report(res, c, args.out)
    flagged = [r for r in res.relations if r["flagged"] and not r["public"]]
    ders = [d for d in res.derivations if d["flagged"]]
    print(f"observations={len(c.observations)} flagged_relations={len(flagged)} "
          f"derivations={len(ders)} lineages={len(res.lineages)} seconds={time.time() - t0:.1f}")
    print(f"report: {report}")


def cmd_bench(args):
    from . import benchmark
    summary = benchmark.run(seeds=range(args.repeats), out_dir=args.out)
    print(summary)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="fable")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="analyse the repository's study tables")
    r.add_argument("--out", default=str(HERE / "out"))
    r.add_argument("--threshold", type=float, default=16.0)
    r.set_defaults(fn=cmd_run)
    b = sub.add_parser("bench", help="planted benchmark: fable vs exact+substring baseline")
    b.add_argument("--out", default=str(HERE / "out"))
    b.add_argument("--repeats", type=int, default=5)
    b.set_defaults(fn=cmd_bench)
    args = ap.parse_args(argv)
    out = Path(args.out).resolve()
    for forbidden in ("studies", "build", "provenance", "tests"):
        if (REPO / forbidden) in out.parents or out == REPO / forbidden:
            sys.exit(f"refusing to write into {out}")
    args.fn(args)


if __name__ == "__main__":
    main()
