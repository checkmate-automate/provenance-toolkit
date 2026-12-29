"""Predict and seal first. Only the scoring phase opens the reference archive."""
import csv
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from .archive import PIN

CODE = Path(__file__).resolve().parent


def stamp():
    return datetime.now(timezone.utc).isoformat()


def save(path, value):
    with path.open("xb") as f:
        f.write((json.dumps(value, indent=2, sort_keys=True) + "\n").encode())
    return sha256(path.read_bytes()).hexdigest()


def commit(study, out):
    inputs = json.loads((study/"blind-inputs.json").read_text(encoding="utf-8-sig"))
    hashes = {}
    with TemporaryDirectory() as folder:
        for name in ("blind_worker.py", "cofactor.py"):
            data = (CODE/name).read_bytes()
            hashes[name] = sha256(data).hexdigest()
            (Path(folder)/name).write_bytes(data)
        run = subprocess.run([sys.executable, "-I", "-S", "-B", "blind_worker.py"],
                             cwd=folder, input=json.dumps(inputs), text=True,
                             capture_output=True, timeout=30)
        if run.returncode:
            raise ValueError("Blind prediction failed. " + run.stderr[-400:])
    out.mkdir(parents=True, exist_ok=False)
    hashes["inputs.json"] = save(out/"inputs.json", inputs)
    hashes["predictions.json"] = save(out/"predictions.json", json.loads(run.stdout))
    return save(out/"commitment.json", dict(committed_utc=stamp(), sha256=hashes))


def score(study, out, receipt):
    manifest = (out/"commitment.json").read_bytes()
    if sha256(manifest).hexdigest() != receipt:
        raise ValueError("Commitment changed")
    hashes = json.loads(manifest)["sha256"]

    def verified(name):
        data = (out/name).read_bytes()
        if sha256(data).hexdigest() != hashes[name]:
            raise ValueError("Changed after commitment: " + name)
        return json.loads(data)

    inputs = verified("inputs.json")
    predictions = verified("predictions.json")
    opened = stamp()
    data = (study/"archive.json").read_bytes()
    if sha256(data).hexdigest() != PIN:
        raise ValueError("Archive checksum mismatch")
    cases = {r["name"]:r for r in json.loads(data) if "answer" not in r}
    if set(cases) != set(predictions) or len(cases) != 14:
        raise ValueError("Archive cohort mismatch")
    rows = []
    summary = []
    for source in inputs:
        name = source["name"]
        ref = cases[name]
        if any(ref[k] != v for k,v in source.items()):
            raise ValueError("Input source mismatch for " + name)
        fields = {"P_x","Q_x"}
        if "p" in ref:
            fields.add("r")
        else:
            fields.update(("U_x","V_x","P_y","Q_y"))
            if ref["seedE"] != "NO":
                fields.add("b")
        if set(predictions[name]) != fields or fields.intersection(source):
            raise ValueError("Invalid target coverage for " + name)
        part = []
        for field in sorted(fields):
            pair = predictions[name][field]
            expected = ref[field].lower()
            part.append(dict(challenge=name, field=field, expected=expected,
                             printed=pair["printed"], paper=pair["paper"],
                             printed_match=int(pair["printed"],16)==int(expected,16),
                             paper_match=int(pair["paper"],16)==int(expected,16)))
        rows.extend(part)
        summary.append((name, len(part), sum(r["printed_match"] for r in part),
                        sum(r["paper_match"] for r in part)))
    if len(rows) != 74:
        raise ValueError("Prediction count mismatch")
    with (out/"scores.csv").open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    total = tuple(sum(t[i] for t in summary) for i in (1,2,3))
    lines = ["# Certicom archive | Blind forward verification", "",
             "The 14 entries without a published answer in section 6.1 of the 2009 report. "
             "The prediction process received generation inputs only. The source data and "
             "the correction were known from earlier work. This is a retrospective replay.", "",
             "| Challenge | Fields | Printed matches | Paper matches |",
             "|---|---:|---:|---:|"]
    for name, n, printed, paper in summary + [("Total", *total)]:
        lines.append(f"| {name} | {n} | {printed} | {paper} |")
    lines += ["", "## Reading the comparison", "",
              "Both variants were fixed before scoring. Printed uses the curve seed for later "
              "prime point blocks. Paper uses the point seed throughout. Fields are compared as integers.",
              "", "The targets are five b values, five r values, 28 initial x values and 36 final "
              "binary coordinates. Binary inputs include the published starting y values. "
              "Koblitz b is fixed at one. Prime y values, orders and challenge solutions are excluded.",
              "", "## Audit trail", "",
              "Local UTC commitment time " + json.loads(manifest)["committed_utc"],
              "", "Reference opened at " + opened, "", "Commitment SHA-256 `" + receipt + "`",
              "", "Reference SHA-256 `" + PIN + "`",
              "", "The timestamps come from the local clock. No external timestamp service was used.",
              "", "[Inputs](inputs.json) | [Predictions](predictions.json) | [Commitment](commitment.json) | [Scores](scores.csv)",
              "", "[Curves List](https://certicom.com/en/curves-list) | [2009 report](https://www.certicom.com/content/dam/certicom/images/pdfs/challenge-2009.pdf)", ""]
    (out/"report.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"{total[0]} fields. Printed {total[1]} matches. Paper {total[2]} matches.")
    print((out/"report.md").resolve())
    return total[0] == total[2]


def run(study, out=None):
    if out is None:
        out = Path("build")/"blind-certicom"/datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    receipt = commit(study, out)
    print("Committed SHA-256", receipt, flush=True)
    return score(study, out, receipt)
