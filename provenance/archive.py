"""Third case study. Fixed 2009 archive and published known answers."""
from collections import Counter
import hashlib
import json

from .archive_openssl import library, public_checks
from .binary_points import _check
from .core import Record
from .forward import STATES
from .seed_conformance import verify

PIN = "2d9acac4a368d37a08852611c9054d02c48eed7ecce607c11397a247a6983ad8"


def read(study):
    data = (study / "archive.json").read_bytes()
    if hashlib.sha256(data).hexdigest() != PIN:
        raise ValueError("Expected the published Certicom archive snapshot")
    archive = json.loads(data)
    seeds = {r["id"]: r for r in verify() if r["id"].startswith("ECC")}
    lib = library()
    records, checks, review = [], [], []
    for index, row in enumerate(archive):
        name = row["name"]

        def add(procedure, field, expected, actual, detail):
            doc = "Report 6.1" if procedure == "Published answer" else "Curves List"
            status = "Reproduced" if expected == actual else "Contradicted"
            records.append(Record(doc, name, procedure + " " + field,
                                  str(int(expected, 16)), expected, f"archive.json#/{index}"))
            checks.append(dict(id=len(records), document=doc, location=name,
                               procedure=procedure, field=field, status=status,
                               expected=expected, actual=actual, inputs=json.dumps(row),
                               detail=detail))
            if expected != actual:
                review.append(dict(id=len(records), reason=procedure + " " + field))

        for role in "EPQ":
            if row["seed" + role] == "NO":
                continue
            entry = seeds.pop(name + ":" + role)
            if entry["seed"].upper() != row["seed" + role]:
                raise ValueError(f"Seed source disagreement for {name} {role}")
            field = (("r" if "p" in row else "b") if role == "E" else
                     (role if "p" in row else {"P":"U", "Q":"V"}[role]) + "_x")
            expected = row[field].lower()
            add("Seed replay", field, expected, entry["computed_hex"].zfill(len(expected)),
                entry["note"] or "Recycled Seeds forward adapter")
            if role != "E" and "m" in row:
                raw = {"P":"U", "Q":"V"}[role]
                result = _check(row, raw, role, entry)
                pair = lambda prefix: "".join(result[prefix + axis] for axis in "xy").lower()
                add("Cofactor", role, pair("published_"), pair("computed_"),
                    f"Both coordinates using published {raw}y")
        if "p" in row:
            p, a, b, r = (int(row[k], 16) for k in ("p", "a", "b", "r"))
            width = len(row["p"])
            add("Prime relation", "a,b", f"{pow(a,3,p):0{width}x}",
                f"{r*b*b%p:0{width}x}", "a cubed vs r times b squared modulo p")
        for check in public_checks(lib, row):
            add(*check)
    if seeds:
        raise ValueError("Incomplete archive")
    statuses = Counter(r["status"] for r in checks)
    metrics = {"Cases":len(archive), **{s:statuses[s] for s in STATES}}
    metrics.update(Counter(r["procedure"] for r in checks if r["status"] == "Reproduced"))
    return records, dict(metrics=metrics, forward=checks, review=review)
