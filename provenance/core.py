"""The public interchange format and checks shared across studies."""
import csv
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from itertools import combinations
import json
import math
from pathlib import Path
import re


@dataclass(frozen=True)
class Record:
    document: str
    location: str
    role: str
    decimal: str
    hex: str = ""
    source: str = ""

    def validate(self):
        if not self.document.strip() or not self.location.strip():
            raise ValueError(f"Missing document or location at {self.source}")
        if not re.fullmatch(r"0|[1-9][0-9]*", self.decimal):
            raise ValueError(f"Use canonical decimal strings at {self.source}")
        if self.hex and (not re.fullmatch(r"(?:0[xX])?[0-9a-fA-F]+", self.hex)
                         or int(self.hex, 16) != int(self.decimal)):
            raise ValueError(f"Decimal/hex mismatch at {self.source}")


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError(f"Missing or duplicate column headers in {path.name}")
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"Malformed row in {path.name}:{reader.line_num}")
            yield reader.line_num, row


def read_csv(path):
    records = []
    for line, row in rows(path):
        if set(row) - {"document","location","role","decimal","hex"}:
            raise ValueError("Unexpected column in study CSV")
        record = Record(row["document"], row["location"], row["role"],
                        row["decimal"], row.get("hex", ""), f"{path.name}:{line}")
        record.validate()
        records.append(record)
    if not records:
        raise ValueError("The study contains no observations")
    return records


def load(study):
    config = json.loads((study / "study.json").read_text(encoding="utf-8-sig"))
    if not isinstance(config, dict) or not isinstance(config.get("title"), str) or not config["title"].strip():
        raise ValueError("A study needs a title")
    from .studies import FORMATS
    from hashlib import sha256
    adapter = FORMATS.get(config.get("format"))
    if not adapter:
        raise ValueError("Unsupported study format")
    digest = sha256((study / adapter.primary).read_bytes()).hexdigest()
    if config.get("source_sha256",digest) != digest:
        raise ValueError("Study source checksum mismatch")
    if config["format"]=="recycled-seeds-ledger-v1":
        inputs = config.get("input_digests", {})
        if set(inputs)!={"standards_openssl.csv","normal_basis.tsv","challenge.tsv","seeds.csv"}:
            raise ValueError("Incomplete seed source manifest")
        for name,expected in inputs.items():
            if sha256((study/"data"/name).read_bytes()).hexdigest()!=expected:
                raise ValueError(f"Input checksum mismatch for {name}")
    records, extra = adapter.read(study)
    seen = set()
    for r in records:
        r.validate()
        key = (r.document, r.location, r.role)
        if key in seen:
            raise ValueError(f"Duplicate observation at {r.source}")
        seen.add(key)
    docs = config.get("documents", {})
    if docs and (not isinstance(docs, dict) or set(docs) != {r.document for r in records}):
        raise ValueError("Document catalogue does not match the records")
    return config, records, extra


def analyse(records, *, fixed_width=False):
    by_value = defaultdict(list)
    for i, item in enumerate(records, 1):
        if fixed_width and not item.hex:
            raise ValueError("A byte-string study requires hexadecimal literals")
        key = item.hex.lower().removeprefix("0x") if fixed_width else item.decimal
        by_value[key].append(i)
    edges = Counter()
    groups = []
    for ids in by_value.values():
        docs = sorted({records[i-1].document for i in ids})
        edges.update(combinations(docs, 2))
        if len(ids) > 1:
            groups.append(dict(ids=ids, documents=docs, pairs=math.comb(len(ids), 2)))
    metrics = {
        "Documents": len({r.document for r in records}),
        "Recorded occurrences": len(records),
        "Distinct values": len(by_value),
        "Repeated values": len(groups),
        "Equal pairs of occurrences": sum(g["pairs"] for g in groups),
        "Decimal and hex matches": sum(bool(r.hex) for r in records),
    }
    review = [{"id":i, "reason":"Missing role label"} for i,r in enumerate(records,1)
              if not r.role.strip()]
    metrics["Cross-role identities"] = sum(
        len({records[i-1].role for i in g["ids"] if records[i-1].role}) > 1 for g in groups)
    return dict(metrics=metrics, groups=groups, review=review,
                links=[dict(left=a,right=b,values=v) for (a,b),v in sorted(edges.items())],
                records=[dict(id=i,**asdict(r)) for i,r in enumerate(records,1)])
