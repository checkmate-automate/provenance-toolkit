"""Observations and curve-parameter contexts, loaded read-only from the repo's study tables.

An Observation is one printed numeric value: where it appeared, what it was called, and
the exact text form. The loaders here never execute anything from the study folders and
never write to them. Document dates are *assumptions* supplied by the caller (see
`DOCUMENT_DATES`), not facts read from the data.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Observation:
    document: str
    location: str
    role: str
    text: str            # exact printed form, lower-cased for hex
    base: int            # 10 or 16
    value: int
    bits: int            # declared width (hex: 4*len) or bit_length for decimals
    source: str = ""

    @property
    def key(self):
        return (self.document, self.location, self.role)

    @property
    def hexstr(self):
        """Fixed-width lower-case hex, preserving declared width."""
        width = max(1, (self.bits + 3) // 4)
        return format(self.value, f"0{width}x")

    @property
    def decstr(self):
        return str(self.value)


@dataclass
class CurveParams:
    """A domain-parameter tuple. Only fields present in the source table are filled."""
    name: str
    document: str
    bits: int                      # t for prime fields, m for binary fields
    binary: bool
    p: int | None = None           # prime field modulus
    a: int | None = None
    b: int | None = None
    order: int | None = None
    extra: dict = field(default_factory=dict)


@dataclass
class Corpus:
    observations: list
    params: list
    dates: dict = field(default_factory=dict)   # document -> year (assumption)

    def by_document(self):
        out = {}
        for o in self.observations:
            out.setdefault(o.document, []).append(o)
        return out


def hex_obs(document, location, role, text, source=""):
    t = text.strip().lower().removeprefix("0x")
    if not t or any(c not in "0123456789abcdef" for c in t):
        raise ValueError(f"Bad hex at {source}: {text!r}")
    return Observation(document, location, role, t, 16, int(t, 16), 4 * len(t), source)


def dec_obs(document, location, role, text, source=""):
    t = text.strip().replace(",", "")
    if not t.isdigit():
        raise ValueError(f"Bad decimal at {source}: {text!r}")
    v = int(t)
    return Observation(document, location, role, t, 10, v, max(1, v.bit_length()), source)


# Years below are assumptions taken from prose in the repo (SOURCES.md, the seeds README and
# manuscript), used only to orient lineage statements. They are not verified facts about
# the documents and the direction of copying does not follow from them alone.
DOCUMENT_DATES = {
    "X9.62": 1998, "ISO 14888-3": 1998, "GEC 2": 1999, "X9.63": 2001,
    "Certicom Curves List": 1997, "X9.62-1998 Annex J.4": 1998,
    "OpenSSL 3.5.5 / SEC 2 v1 supplemental B-163": 2000,
}


def _pipe_rows(path):
    with Path(path).open(encoding="utf-8", newline="") as f:
        header = None
        for n, line in enumerate(f, 1):
            line = line.rstrip("\r\n")
            if not line:
                continue
            cells = line.split("|")
            if line.startswith("#"):
                header = [c.strip("# ").strip() for c in cells]
                continue
            yield n, header, cells


def load_recycled_seeds(folder):
    """108 seed roles plus curve parameters from the four source tables."""
    folder = Path(folder)
    obs, params = [], []
    with (folder / "seeds.csv").open(encoding="utf-8-sig", newline="") as f:
        for n, r in enumerate(csv.DictReader(f), 2):
            name, role = r["id"].split(":")
            obs.append(hex_obs(r["source"], name, role, r["seed"], f"seeds.csv:{n}"))
    # OpenSSL parameter table -> CurveParams (seeds here duplicate seeds.csv; not re-added)
    table = {}
    with (folder / "standards_openssl.csv").open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            table.setdefault(r["curve"], {})[r["parameter"]] = r["hex"].lower()
    for name, fld in table.items():
        binary = "Polynomial" in fld
        if binary:
            bits = int(fld["Polynomial"], 16).bit_length() - 1
        elif "Prime" in fld:
            bits = int(fld["Prime"], 16).bit_length()
        else:
            continue
        params.append(CurveParams(name, "OpenSSL 3.5.5 / SEC 2 v1 supplemental B-163", bits, binary,
                                  p=None if binary else int(fld["Prime"], 16),
                                  a=int(fld["A"], 16) if "A" in fld else None,
                                  b=int(fld["B"], 16) if "B" in fld else None,
                                  order=int(fld["Order"], 16) if "Order" in fld else None,
                                  extra={k: v for k, v in fld.items() if k in ("gx", "gy", "Seed")}))
    # Challenge list: b (binary) or r (prime) plus raw x-coordinates, as published values
    for n, header, c in _pipe_rows(folder / "challenge.tsv"):
        name, bits = c[0], int(c[1])
        binary = name.startswith("ECC2")
        cp = CurveParams(name, "Certicom Curves List", bits, binary)
        if c[3] != "-" and c[2] != "-":
            if binary:
                cp.b = int(c[3], 16)
            else:
                cp.extra["r"] = int(c[3], 16)
        cp.extra["Px"] = int(c[5], 16)
        cp.extra["Qx"] = int(c[7], 16)
        obs.append(hex_obs("Certicom Curves List", name, "Px", c[5], f"challenge.tsv:{n}"))
        obs.append(hex_obs("Certicom Curves List", name, "Qx", c[7], f"challenge.tsv:{n}"))
        params.append(cp)
    for n, header, c in _pipe_rows(folder / "normal_basis.tsv"):
        cp = CurveParams(c[0], "X9.62-1998 Annex J.4", int(c[1]), True, b=int(c[3], 16))
        params.append(cp)
    return obs, params


def load_recycled_secrets(data):
    """Scalars from the pinned Recycled Secrets snapshot tables (read-only)."""
    data = Path(data)
    obs = []

    def reader(name):
        with (data / name).open(encoding="utf-8-sig", newline="") as f:
            yield from enumerate(csv.DictReader(f), 2)

    for n, r in reader("x962_annexJ.csv"):
        for role in ("d", "k", "r", "s"):
            obs.append(dec_obs("X9.62", r["example"], role, r[role], f"x962_annexJ.csv:{n}"))
        obs.append(dec_obs("X9.62", r["example"], "n", r["n"], f"x962_annexJ.csv:{n}"))
    for n, r in reader("iso14888_identities.csv"):
        obs.append(dec_obs("ISO 14888-3", "E.3 / " + r["x962_example"], r["iso_role"], r["value"],
                           f"iso14888_identities.csv:{n}"))
    for n, r in reader("gec2_occurrences.csv"):
        loc = f'{r["section"]} / {r["curve"]} / p. {r["printed_page"]}'
        obs.append(dec_obs("GEC 2", loc, r["role"], r["decimal"], f"gec2_occurrences.csv:{n}"))
    for n, r in reader("x963_reuse.csv"):
        obs.append(dec_obs("X9.63", "Annex J / " + r["gec2_curve"], r["gec2_role"], r["value"],
                           f"x963_reuse.csv:{n}"))
    for n, r in reader("rfc_scalars.csv"):
        doc = r["id"].split(":")[0]
        obs.append(dec_obs(doc, r["id"], r["id"].split(":")[-1], r["decimal"], f"rfc_scalars.csv:{n}"))
    return obs


def load_all(repo_root):
    root = Path(repo_root)
    seeds, params = load_recycled_seeds(root / "studies" / "recycled-seeds" / "data")
    secrets = load_recycled_secrets(root / "studies" / "recycled-secrets" / "snapshot" / "data")
    return Corpus(seeds + secrets, params, dict(DOCUMENT_DATES))
