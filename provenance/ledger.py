"""Reconcile documentary roles with exact public values. No archive code runs."""
import csv
from collections import Counter, defaultdict
from itertools import combinations
from math import comb
from .core import Record, rows
from . import seeds

SUPPLEMENT = "85e25bfe5c86226cdb12016f7553f9d0e693a268"  # SEC 2 v1.0 section 3.4.3
OPEN = "OpenSSL 3.5.5 / SEC 2 v1 supplemental B-163"
ONB = "X9.62-1998 Annex J.4"
CHALLENGE = "Certicom Curves List"


def standards(folder):
    fields = defaultdict(dict)
    refs = {}
    for line, row in rows(folder/"standards_openssl.csv"):
        name, field, val = row["curve"], row["parameter"], row["hex"].lower()
        if not name.startswith(("sec", "prime", "c2", "wap-")):
            continue
        if fields[name].setdefault(field, val) != val:
            raise ValueError(f"Conflicting OpenSSL rows for {name} {field}")
        refs.setdefault((name,field), f"standards_openssl.csv:{line}")
    domains = defaultdict(list)
    for name, values in fields.items():
        domain = tuple(sorted((k,v) for k,v in values.items() if k!="Seed"))
        domains[domain].append(name)
    result = {}
    for names in domains.values():
        matches = {fields[n]["Seed"] for n in names if "Seed" in fields[n]}
        if "sect163r2" in names:
            matches.add(SUPPLEMENT)
        if not matches:
            continue
        if len(matches)!=1:
            raise ValueError(f"Inconsistent seed fields for {names}")
        name = names[0]
        ref = next((refs[n,"Seed"] for n in names if (n,"Seed") in refs), "SEC 2 v1.0 section 3.4.3")
        result[name+":E"] = (OPEN, matches.pop(), ref, set(names[1:]))
    return result, {"Standard names":len(fields),"Standard domains":len(domains)}


def source_index(folder):
    index, metrics = standards(folder)
    for filename, source, cols in [("normal_basis.tsv",ONB,{"E":2}),
                                    ("challenge.tsv",CHALLENGE,{"E":2,"P":4,"Q":6})]:
        with (folder/filename).open(encoding="utf8",newline="") as f:
            reader = csv.reader(f,delimiter="|")
            header = next(reader,[])
            for ln,row in enumerate(reader,2):
                if len(row)!=len(header) or len(row)<=max(cols.values()):
                    raise ValueError(f"Malformed {filename}:{ln}")
                for role,col in cols.items():
                    key = row[0]+":"+role
                    if row[col]=="-" and role=="E" and source==CHALLENGE:
                        continue
                    if key in index:
                        raise ValueError(f"Duplicate source entry {key}")
                    index[key]=(source,row[col].lower(),f"{filename}:{ln}",set())
    return index,metrics


def read(study):
    printed, info = seeds.read(study)
    folder = study/"data"
    remaining,metrics = source_index(folder)
    records, lookup = [], {}
    for line,row in rows(folder/"seeds.csv"):
        key = row["id"]
        if key not in remaining:
            raise ValueError(f"Unmatched or duplicate ledger role {key}")
        source, value, ref, aliases = remaining.pop(key)
        if source!=row["source"] or value!=row["seed"].lower() or len(value)!=40:
            raise ValueError(f"Source mismatch for {key} at {ref}")
        if aliases!=set(filter(None,row["aliases"].split(";"))):
            raise ValueError(f"Alias disagreement at {key}")
        name,role = key.split(":")
        records.append(Record(source,name,role,str(int(value,16)),value,
                              f"seeds.csv:{line} via {ref}"))
        lookup[key] = value
    if remaining:
        raise ValueError(f"Missing ledger role {next(iter(remaining))}")
    for r in printed:
        if lookup[r.location+":"+r.role[-1]]!=r.hex.lower():
            raise ValueError(f"Literal disagrees with section 3.3 at {r.location}")
    for a in info["aliases"]:
        if lookup[a["standard"]+":E"]!=lookup[a["challenge"]+":E"]:
            raise ValueError(f"Section 3.1 identity mismatch for {a['standard']}")
    counts=Counter(r.document for r in records)
    reconciliation=[]
    for source,row in zip((OPEN,ONB,CHALLENGE),info["sources"],strict=True):
        reconciliation.append(dict(source=source,printed=row["roles"],ledger=counts[source],
                                   difference=row["roles"]-counts[source]))
    matches = []
    for a,b in combinations(records,2):
        if a.hex==b.hex:
            matches.append(dict(first=a.location+":"+a.role,second=b.location+":"+b.role,
                                relationship="same role" if a.role==b.role else "different roles",
                                first_source=a.source,second_source=b.source))
    metrics.update({"Source matches":len(records),"Unordered pairs":comb(len(records),2)})
    info.update(metrics=metrics, reconciliation=reconciliation, identities=matches)
    for label,actual,key in [("Ledger roles",len(records),"roles"),
                             ("Distinct ledger values",len(set(lookup.values())),"distinct"),
                             ("Ledger pairs",comb(len(records),2),"pairs"),
                             ("Equal ledger pairs",len(matches),"equal")]:
        stated=info["reported"][key]
        info["comparisons"].append(dict(label=label,expression="ledger",computed=actual,
             stated=stated,reference="2, 3",status="agrees" if actual==stated else "review"))
    return records,info
