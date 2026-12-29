"""Replay only the integrity-checked public Recycled Seeds fixtures."""
from collections import defaultdict
import csv
from pathlib import Path

from .core import load
from .forward import compute

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "studies/recycled-seeds"


# FIPS 186-4, D.1.3.1.2 through D.1.3.5.2, normal basis b.
NIST_B = {
    "sect163r2": "6645f3cacf1638e139c6cd13ef61734fbc9e3d9fb",
    "sect233r1": "1a003e0962d4f9a8e407c904a9538163adb825212600c7752ad52233279",
    "sect283r1": "157261b894739fb5a13503f55f0b3f10c5601166633102201138cc180c0206bdafbc951",
    "sect409r1": "124d0651c3d3772f7f5a1fe6e715559e2129bdfa04d52f7b6ac7c532cf0ed06f610072d88ad2fdcc50c6fde72843670f8b3742a",
    "sect571r1": "3762d0d47116006179da35688eeaccf591a5cdea75000118d9608c59132d43426101a1dfb3774115f586623f75f00001ce611983c1275fa31f5bc9f4be1a0f467f01ca885c74777",
}


def tables(name):
    with (STUDY / "data" / name).open(encoding="utf-8-sig") as source:
        next(source)
        return {row[0]: row for row in csv.reader(source, delimiter="|")}


def verify():
    _, records, _ = load(STUDY)
    standard = defaultdict(dict)
    with (STUDY / "data/standards_openssl.csv").open(encoding="utf-8-sig") as source:
        for item in csv.DictReader(source):
            standard[item["curve"]][item["parameter"]] = int(item["hex"], 16)
    normal = tables("normal_basis.tsv")
    challenge = tables("challenge.tsv")
    with (STUDY / "data/seeds.csv").open(encoding="utf-8-sig") as source:
        ledger = {row["id"]: row for row in csv.DictReader(source)}

    for record in records:
        name, role = record.location, record.role
        key = f"{name}:{role}"
        row = ledger[key]
        prime = row["kind"] == "prime"
        bits = int(row["bits"])
        seed = int(record.decimal)
        point = role != "E"
        clarification = point and prime and bits > 160

        def replay(printed):
            # Certicom Algorithms 2, 4, 6 and 8. Preserve all 20 input bytes.
            value = 0
            for i in range((bits + 159) // 160):
                base = int(challenge[name][2], 16) if printed and clarification and i else seed
                message = ((base + i) % (1 << 160)).to_bytes(20, "big")
                result, _, _ = compute("SHA-1", {"message": message.hex()}, {"digest": None})
                value = (value << 160) | int.from_bytes(result["digest"], "big")
            return value & ((1 << (bits - int(prime))) - 1)

        actual = replay(False)
        field = "r" if prime else "b"
        note = ""
        final_x = ""
        if name in challenge:
            data = challenge[name]
            group = "Challenge points" if point else "Challenge curves"
            expected = int(data[{"E": 3, "P": 5, "Q": 7}[role]], 16)
            if point:
                field = ("Ux" if role == "P" else "Vx") if not prime else role + "x"
                final_x = int(data[8 if role == "P" else 9], 16)
            if clarification:
                note = "Paper footnote 1, point seed throughout"
        elif name in normal:
            group = "Normal basis"
            expected = int(normal[name][3], 16)
        elif name in NIST_B:
            group = "NIST binary standards"
            expected = int(NIST_B[name], 16)
            note = f"FIPS 186-4 D.1.3.{list(NIST_B).index(name)+1}.2 normal basis b"
        elif prime:
            group = "Prime standards"
            params = standard[name]
            p = params["Prime"]
            field = "r*b^2 mod p vs a^3 mod p"
            expected = pow(params["A"], 3, p)
            actual = actual * pow(params["B"], 2, p) % p
            note = "Coefficient relation only"
        else:
            group = "Binary standards"
            expected = standard[name]["B"]
        if name == "sect163r1":
            actual = int(f"{actual:0163b}"[::-1], 2)
            note = "Paper documents reversed 163-bit b"
        direct = replay(True) if clarification else actual
        yield dict(id=key, group=group, field=field, bits=bits, seed=row["seed"],
                   expected_hex=f"{expected:x}", computed_hex=f"{actual:x}",
                   printed_match=direct == expected, paper_match=actual == expected,
                   equals_final_x=actual == final_x if point else "", note=note,
                   source=record.source)


def main():
    rows = list(verify())
    dest = ROOT / "build/recycled-seeds-forward"
    dest.mkdir(parents=True, exist_ok=True)
    with (dest / "checks.csv").open("w", newline="", encoding="utf-8") as out:
        writer = csv.DictWriter(out, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    lines = ["# Recycled Seeds | Forward verification", "",
             "One check per published seed assignment. Both columns use the paper’s "
             "163-bit reversal for sect163r1 and NIST normal-basis values for the five B curves. "
             "Only the continuation rule for prime points differs.", "",
             "| Target | Checks | Printed rule | Paper rule |",
             "|---|---:|---:|---:|"]
    for group in [*dict.fromkeys(r["group"] for r in rows), "Total"]:
        part = [r for r in rows if group == "Total" or r["group"] == group]
        lines.append(f"| {group} | {len(part)} | {sum(r['printed_match'] for r in part)} "
                     f"| {sum(r['paper_match'] for r in part)} |")
    lines += ["", "## Reading the results", "",
              "- The 16 prime standards check r times b squared against a cubed modulo p. "
              "This verifies consistency without choosing a unique b.",
              "- The other 44 curve checks compare b or r directly. "
              "The five NIST comparisons use published normal-basis encodings directly. "
              "No basis conversion was tested.",
              "- The 48 point checks compare the first x-coordinate specified by the fixture. "
              "Only the 18 prime x values also match final published x. The 30 binary "
              "checks stop at Ux or Vx before cofactor multiplication. "
              "Orders, y-coordinates and complete curves were outside this run.",
              "- Printed Algorithms 7 and 8 use seedE for continuation. Paper footnote 1 "
              "uses the point seed throughout. Results differ for " +
              ", ".join(r["id"] for r in rows if r["printed_match"] != r["paper_match"]) + ".",
              "", "## Sources and replay", "",
              "[Certicom ECC Challenge, Algorithms 2, 4, 6–8](https://www.certicom.com/content/dam/certicom/images/pdfs/cert_ecc_challenge.pdf) · "
              "[NIST FIPS 186-4, Appendix D.1.3](https://nvlpubs.nist.gov/nistpubs/fips/nist.fips.186-4.pdf) · "
              "[Study data](../../studies/recycled-seeds/data/) · [Row results](checks.csv)",
              "", "From the Provenance root run `python -m provenance.seed_conformance`.", ""]
    (dest / "report.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[:12]))


if __name__ == "__main__":
    main()
