"""Only the fixed, bundled Recycled Secrets snapshot can be replayed."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

LOCK = "91dbc4a6f4b02831cac966ccc62a1b94ef17f8474e6dfac9805cb1db918208d8"


def verify(study):
    lock = (study / "manifest.json").read_bytes()
    if sha256(lock).hexdigest() != LOCK:
        raise ValueError("Unexpected Recycled Secrets manifest")
    payload = {}
    for name, digest in json.loads(lock).items():
        data = (study / "snapshot" / name).read_bytes()
        if sha256(data).hexdigest() != digest:
            raise ValueError(f"Snapshot mismatch: {name}")
        payload[name] = data
    return payload


def replay(study):
    files = verify(study)
    with TemporaryDirectory(prefix="provenance-") as temp:
        root = Path(temp)
        for name, data in files.items():
            path = root / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(data)

        def check(name):
            reference = ("audit/check.txt" if name == "audit/check.py"
                         else "results/" + Path(name).stem + ".out")
            proc = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", name],
                                  cwd=root, text=True, encoding="utf8",
                                  capture_output=True, timeout=600)
            if proc.returncode or proc.stderr:
                raise ValueError(f"{name} failed: {proc.stderr[-800:]}")
            expected = files[reference].decode().replace("\r\n", "\n")
            if proc.stdout.rstrip() != expected.rstrip():
                raise ValueError(f"{name} differs from {reference}")
            return name, proc.stdout

        scripts = [n for n in files if n.startswith("code/") and n.endswith(".py")]
        with ThreadPoolExecutor(max_workers=3) as pool:
            return dict(pool.map(check, scripts + ["audit/check.py"]))
