"""Adapter for the frozen Recycled Secrets release. No generic pattern search."""
from collections import Counter
from math import comb
import re
from .core import Record, rows
from .replay import verify


def read(study):
    verify(study)
    data = study / "snapshot" / "data"

    def table(name):
        for line, row in rows(data / (name + ".csv")):
            yield f"{name}.csv:{line}", row

    records, original, gec, index = [], {}, [], {}
    for ref, r in table("x962_annexJ"):
        for role in ("d", "k"):
            original[r["example"],role] = r[role]
            records.append(Record("X9.62", r["example"], role, r[role], source=ref))
    for ref, r in table("iso14888_identities"):
        if original[r["x962_example"],r["x962_field"]] != r["value"]:
            raise ValueError(f"ISO mismatch at {ref}")
        records.append(Record("ISO 14888-3", "E.3 / " + r["x962_example"],
                              r["iso_role"], r["value"], source=ref))
    for ref, r in table("gec2_occurrences"):
        loc = f'{r["section"]} / {r["curve"]} / printed p. {r["printed_page"]}'
        records.append(Record("GEC 2", loc, r["role"], r["decimal"], r["hex"], ref))
        gec.append(r["decimal"])
    for ref, r in table("x963_reuse"):
        label = r["gec2_curve"] + " " + r["gec2_role"].replace("private key","priv").replace("second","2nd")
        if label in index or r["value"] not in gec:
            raise ValueError(f"Invalid reuse summary at {ref}")
        index[label] = (r,ref)
    hits, issues, lines = Counter(), [], set()
    for ref, r in table("x963_occurrences"):
        label = r["gec2_value"]
        summary, join = index[label]
        line = r["x963_text_line"]
        if line in lines or summary["representation"] != r["representation"]:
            raise ValueError(f"Invalid occurrence at {ref}")
        lines.add(line)
        hits[label] += 1
        role = r["role_label"]
        records.append(Record("X9.63", "Annex J / text line " + line, role,
                              summary["value"], source=ref + " via " + join))
        if "," in role and role.split(",")[-1] != summary["gec2_role"].replace("second ","")[0]:
            issues.append(dict(id=len(records),reason="Different party label across sources"))
    if hits != {k:int(v["x963_occurrences"]) for k,(v,_) in index.items()}:
        raise ValueError("X9.63 summary totals disagree with occurrence records")
    metrics = {
        "GEC 2 selections":len(gec),
        "GEC 2 equal pairs":sum(comb(n,2) for n in Counter(gec).values()),
        "ISO identities":sum(r.document=="ISO 14888-3" for r in records),
        "X9.63 shared values":len({v["value"] for v,_ in index.values()}),
        "X9.63 mentions":len(lines),
    }
    return records, dict(metrics=metrics, review=issues)


def reproduce(study, result):
    from .replay import replay
    outputs = replay(study)
    result["checks"] = list(outputs)
    result["outputs"] = outputs
    result["metrics"]["Signature equations"] = outputs["code/verify_signatures.py"].count("equation OK")
    points = re.search(r"(\d+) verified, 0 mismatched, 0 without", outputs["code/verify_points.py"])
    if not points:
        raise ValueError("Point verification incomplete")
    result["metrics"]["Public points"] = int(points[1])
    pairs = re.findall(r"\((\d+), (\d+)\)", outputs["audit/check.py"].splitlines()[1])
    result["distribution"] = [[int(n),int(c)] for n,c in pairs]
    if sum(c for n,c in result["distribution"]) != 153:
        raise ValueError("Incomplete Figure 2 counts")
    result["interpretation"] = ("The published alignments are consistent with shared decimal source "
                                "material. They do not establish authorship or copying direction.")
    result["alignments"] = []
    for role, cut, insertion in [("d",8,"7534"),("k",5,"672")]:
        values = [r["decimal"] for r in result["records"] if
                  (r["document"]=="X9.62" and r["location"] in ("J.2.1","J.2.2") and r["role"]==role)
                  or (r["document"]=="GEC 2" and r["location"].startswith("2.2 /")
                      and r["role"]==("dU" if role=="d" else "k"))]
        block = values[0][12:58 if role=="d" else 57]
        aligned = []
        for i, value in enumerate(values):
            middle = insertion if i==1 else ""
            left, right = value.split(block[:cut]+middle+block[cut:])
            aligned.append([left, block[:cut], middle or "-"*len(insertion), block[cut:], right])
        result["alignments"].append(aligned)
