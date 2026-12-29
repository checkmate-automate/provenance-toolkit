"""Explicit study formats. Manifests cannot supply arbitrary Python entry points."""
from dataclasses import dataclass
from typing import Callable
from .core import read_csv
from . import secrets, seeds, ledger, forward, archive


@dataclass(frozen=True)
class Format:
    primary: str
    read: Callable
    replay: Callable | None = None
    fixed_width: bool = False


FORMATS = {
    "certicom-archive-v1": Format("archive.json", archive.read, fixed_width=True),
    "mechanism-v1": Format("vectors.json", forward.read, fixed_width=True),
    "recycled-seeds-ledger-v1": Format("manuscript.html", ledger.read, fixed_width=True),
    "csv-v1": Format("records.csv", lambda path: (read_csv(path/"records.csv"), {})),
    "recycled-secrets-v1": Format("manifest.json", secrets.read, secrets.reproduce),
    "recycled-seeds-html-v1": Format("manuscript.html", seeds.read, fixed_width=True),
}
