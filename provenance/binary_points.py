"""Fixed public Certicom binary point verification, Algorithms 3â€“4."""
import csv
import hashlib
import io
from .seed_conformance import ROOT, STUDY, verify


def _check(row, raw, final, replay):
    from .cofactor import project
    name, m, h = row["name"], int(row["m"]), int(row["h"], 16)
    x = int(replay["computed_hex"], 16)
    if not (replay["paper_match"] and replay["seed"].upper() == row["seed" + final]
            and x == int(row[raw + "_x"], 16)):
        raise ValueError(f"{name} {raw} failed input validation")
    result = project(row, raw, x)
    check = dict(curve=name, point=final, field_bits=m, cofactor=h,
                 seed=replay["seed"], raw_x=row[raw+"_x"], published_raw_y=row[raw+"_y"])
    for axis, got in zip("xy", result):
        expected = row[final + "_" + axis]
        check["published_" + axis] = expected
        check["computed_" + axis] = f"{got:0{len(expected)}X}"
        check[axis + "_match"] = got == int(expected, 16)
    return check


def checks():
    entries = {r["id"]: r for r in verify() if r["id"].startswith("ECC2")
               and r["id"].endswith((":P", ":Q"))}
    data = (STUDY / "binary_points.csv").read_text(encoding="utf-8-sig").strip()
    digest = "7c93bd1b0234295534e84bd19519305eaf3dc77d0bbd638348384bcbec1d2996"
    if hashlib.sha256(data.encode()).hexdigest() != digest:
        raise ValueError("Binary point fixture checksum mismatch")
    with io.StringIO(data) as source:
        for row in csv.DictReader(source):
            for raw, final in (("U", "P"), ("V", "Q")):
                yield _check(row, raw, final, entries.pop(row["name"] + ":" + final))
    if entries:
        raise ValueError("Missing public point fixtures")


def main():
    rows = list(checks())
    dest = ROOT / "build/recycled-seeds-forward"
    dest.mkdir(parents=True, exist_ok=True)
    with (dest / "binary-points.csv").open("w", newline="", encoding="utf-8") as out:
        writer = csv.DictWriter(out, rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    failed = [r["curve"] + ":" + r["point"] for r in rows
              if not (r["x_match"] and r["y_match"])]
    print(len(rows), "points checked. Mismatches", failed)
    report = ["# Recycled Seeds | Binary Challenge points", "",
              f"{len(rows)-len(failed)} of {len(rows)} complete points matched. "
              "Each input and computed point passed the curve equation check.", "",
              "The forward adapter recomputed Ux and Vx from the published point seeds. "
              "Certicom supplies Uy and Vy to select the solution. We then computed "
              "P = hU and Q = hV and compared both coordinates independently.", "",
              "| Curve | Point | Cofactor | x | y |", "|---|---|---:|---|---|"]
    for r in rows:
        flags = ["Match" if r[k] else "Mismatch" for k in ("x_match", "y_match")]
        report.append(f"| {r['curve']} | {r['point']} | {r['cofactor']} | {flags[0]} | {flags[1]} |")
    report += ["", "## Source notes", "",
               "The [Curves List](https://certicom.com/en/curves-list) and "
               "[Challenge report](https://www.certicom.com/content/dam/certicom/images/pdfs/challenge-2009.pdf) "
               "list a = 1 twice for ECC2K-163. The fixture reads the second entry as b = 1. "
               "Both starting points and both computed points satisfy this equation. "
               "ECC2-353 uses hexadecimal 4C, or 76 in decimal.", "",
               "[Full results](binary-points.csv) Â· [Input table](../../studies/recycled-seeds/binary_points.csv)",
               "", "Replay from Provenance with `python -m provenance.binary_points`.", ""]
    (dest / "binary-points.md").write_text("\n".join(report), encoding="utf-8")
    if failed or len(rows) != 30:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
