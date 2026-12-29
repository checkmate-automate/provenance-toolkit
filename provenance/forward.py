"""Forward known-answer checks on public inputs, one declared procedure per case."""
from collections import Counter
import hashlib
import hmac
import json
import re

from .core import Record

STATES = ("Reproduced", "Contradicted", "Underspecified", "Unverified")
HASHES = {"SHA-1": "sha1", "SHA-256": "sha256", "SHA-384": "sha384", "SHA-512": "sha512"}
LIMIT = 1024  # output bytes per field, bounded for decimal record export


def unique_fields(items):
    obj = {}
    for name, value in items:
        if name in obj:
            raise ValueError(f"Duplicate JSON field {name}")
        obj[name] = value
    return obj


def octets(value, label):
    if not isinstance(value, str) or not re.fullmatch(r"(?:[0-9a-fA-F]{2})*", value):
        raise ValueError(f"{label} must contain complete hexadecimal bytes")
    return bytes.fromhex(value)


def hkdf(algorithm, inputs):
    """RFC 5869 sections 2.2 and 2.3, including explicit default salt."""
    size = hashlib.new(algorithm).digest_size
    length = inputs["length"]
    if type(length) is not int or not 1 <= length <= min(LIMIT, 255*size):
        raise ValueError("Invalid HKDF length for this study format")
    salt = bytes(size) if inputs["salt"] is None else octets(inputs["salt"], "salt")
    info = octets(inputs["info"], "info")
    prk = hmac.digest(salt, octets(inputs["ikm"], "ikm"), algorithm)
    output = bytearray()
    block = b""
    for i in range(1, (length+size-1)//size + 1):
        block = hmac.digest(prk, block + info + bytes([i]), algorithm)
        output.extend(block)
    return {"PRK":prk, "OKM":bytes(output[:length])}


def compute(procedure, inputs, expected):
    is_kdf = procedure.startswith("HKDF-")
    algorithm = HASHES.get(procedure.removeprefix("HKDF-"))
    if not algorithm:
        return {}, "Unverified", "Procedure is not supported"
    keys = {"ikm","salt","info","length"} if is_kdf else {"message"}
    fields = {"PRK","OKM"} if is_kdf else {"digest"}
    if set(inputs)-keys or set(expected)-fields:
        raise ValueError(f"Unexpected field for {procedure}")
    missing = sorted(keys-inputs.keys())
    if missing:
        return {}, "Underspecified", "Missing " + ", ".join(missing)
    if is_kdf:
        return hkdf(algorithm, inputs), "", ""
    message = octets(inputs["message"], "message")
    return {"digest":hashlib.new(algorithm, message).digest()}, "", ""


def read(study):
    cases = json.loads((study/"vectors.json").read_text(encoding="utf-8-sig"),
                       object_pairs_hook=unique_fields)
    if not isinstance(cases, list) or not cases:
        raise ValueError("vectors.json must be a nonempty array")
    records, checks, review = [], [], []
    seen = set()
    for i, case in enumerate(cases):
        ref = f"vectors.json#/{i}"
        if not isinstance(case,dict) or set(case)!={"document","location","procedure","inputs","expected"}:
            raise ValueError(f"{ref}: invalid case fields")
        doc, loc, proc = (case[k] for k in ("document","location","procedure"))
        if not all(isinstance(v,str) and v.strip() for v in (doc,loc,proc)):
            raise ValueError(f"{ref}: empty or invalid identifier")
        if (doc,loc) in seen:
            raise ValueError(f"{ref}: duplicate document/location")
        seen.add((doc,loc))
        inputs, expected = case["inputs"],case["expected"]
        if not isinstance(inputs,dict) or not isinstance(expected,dict) or not expected:
            raise ValueError(f"{ref}: provide inputs and at least one expected output")
        actual, fallback, detail = compute(proc, inputs, expected)
        for field,value in expected.items():
            target = octets(value,field)
            if not 1 <= len(target) <= LIMIT or not field.strip():
                raise ValueError(f"{ref}: invalid output size or name")
            records.append(Record(doc, loc, field, str(int.from_bytes(target,"big")),target.hex(),ref))
            status, reason = fallback, detail
            got = actual.get(field)
            if got is not None:
                status = "Reproduced" if hmac.compare_digest(target,got) else "Contradicted"
                reason = "Exact byte match" if status=="Reproduced" else "Output differs"
            checks.append(dict(id=len(records), document=doc, location=loc, procedure=proc,
                               field=field, status=status, expected=target.hex(),
                               actual=got.hex() if got is not None else "",
                               inputs=json.dumps(inputs,sort_keys=True), detail=reason))
            if status!="Reproduced":
                review.append(dict(id=len(records),reason=status+": "+reason))
    counts = Counter(row["status"] for row in checks)
    metrics = {"Cases":len(cases), **{name:counts[name] for name in STATES}}
    return records, dict(forward=checks, metrics=metrics, review=review)
