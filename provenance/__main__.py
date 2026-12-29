"""Command line entry point."""
import argparse
import csv
import hashlib
import json
import platform
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from subprocess import TimeoutExpired
from . import __version__
from .core import load, read_csv, analyse
from .report import render
from .storage import store
from .studies import FORMATS


def create(path, source=None):
    if source:
        read_csv(source)
    path.mkdir(parents=True,exist_ok=False)
    config = {"format":"csv-v1","title":path.name.replace("-"," ").title()}
    (path/"study.json").write_text(json.dumps(config,indent=2)+"\n",encoding="utf8")
    if source:
        shutil.copyfile(source,path/"records.csv")
    else:
        (path/"records.csv").write_text("document,location,role,decimal,hex\n",encoding="utf8")


def run(study, out, pdf=False):
    config, records, extra = load(study)
    adapter = FORMATS[config["format"]]
    result = analyse(records, fixed_width=adapter.fixed_width)
    result["metrics"].update(extra.get("metrics",{}))
    result["review"].extend(extra.get("review",[]))
    result.update({k:v for k,v in extra.items() if k not in ("metrics","review")})
    if "comparisons" in result:
        result["metrics"]["Count discrepancies"] = sum(
            r["status"]=="review" for r in result["comparisons"])
    if "aliases" in result:
        result["metrics"]["Named alias pairs"] = len(result["aliases"])
    primary = adapter.primary
    expected = config.get("expected", {})
    if not isinstance(expected, dict):
        raise ValueError("expected must map metric names to counts")
    result["metadata"] = dict(config, python=platform.python_version(), version=__version__,
                              sha256=hashlib.sha256((study/primary).read_bytes()).hexdigest())
    if adapter.replay:
        print("Replaying the pinned study in a temporary directory...",flush=True)
        adapter.replay(study,result)
    actual = {**result["metrics"], "Review rows":len(result["review"])}
    for name, count in expected.items():
        if type(count) is not int or name not in actual or actual[name] != count:
            raise ValueError(f"Expected {name} = {count}, got {actual.get(name, 'unknown metric')}")
    if out.is_symlink():
        raise ValueError("Use a dedicated output directory")
    out = out.resolve()
    if out == study.resolve() or out in study.resolve().parents or study.resolve() in out.parents:
        raise ValueError("Keep output separate from the input study")
    out.parent.mkdir(parents=True,exist_ok=True)
    marker = ".provenance-output"
    if out.exists() and not (out/marker).is_file():
        raise ValueError("Output exists without a Provenance marker. Choose a new --out folder.")
    if out.exists():
        allowed = {"evidence.json", "evidence.sqlite", "report.pdf", "report.html",
                   "report.md", "report.tex", "links.csv", "review.csv", "records.csv",
                   "forward.csv", "reconciliation.csv", "identities.csv", "comparisons.csv", "aliases.csv", "sources.csv", "figure1.svg", "figure2.svg", "figure3.svg", marker}
        allowed.update("checks/" + Path(n).stem + ".txt" for n in result.get("checks", []))
        for path in out.rglob("*"):
            if path.is_symlink() or (path.is_file() and path.relative_to(out).as_posix() not in allowed):
                raise ValueError(f"Unrecognised file in output folder: {path}")
    with TemporaryDirectory(dir=out.parent) as temp:
        new = Path(temp)/"new"
        new.mkdir()
        store(new,result)
        render(new,result,pdf)
        (new/marker).write_text("Generated output. Keep personal files elsewhere.\n")
        previous = Path(temp)/"previous"
        if out.exists():
            out.rename(previous)
        try:
            new.rename(out)
        except OSError:
            if previous.exists():
                previous.rename(out)
            raise
    for name,value in result["metrics"].items():
        print(f"{name:34} {value:>5}")
    if result.get("checks"):
        print(f'{len(result["checks"])} archived outputs matched.')
    if result["review"]:
        print(f'{len(result["review"])} observations need review.')
    if result.get("comparisons") and not result.get("reconciliation"):
        print("Manuscript checks only. Full corpus unavailable.")
    for item in result.get("comparisons",[]):
        if item["status"]=="review":
            print(f'REVIEW: {item["label"]}: {item["computed"]} vs {item["stated"]} reported')
    print(out/"report.html")
    return result


def cli():
    parser = argparse.ArgumentParser(prog="provenance",description=__doc__)
    sub = parser.add_subparsers(dest="command",required=True)
    for action in ("init","import","validate","run","report","blind"):
        p = sub.add_parser(action)
        p.add_argument("study",type=Path)
        if action=="import":
            p.add_argument("csv",type=Path)
        if action == "blind":
            p.add_argument("--out",type=Path)
        if action in ("run","report"):
            p.add_argument("--out",type=Path)
            p.add_argument("--pdf",action="store_true")
    mp = sub.add_parser("mechanism")
    mp.add_argument("value")
    mp.add_argument("--corpus",type=Path)
    mp.add_argument("--id")
    mp.add_argument("--json",action="store_true")
    args = parser.parse_args()
    try:
        if args.command in ("init","import"):
            create(args.study,getattr(args,"csv",None))
            print("Created",args.study)
        elif args.command=="blind":
            from . import blind
            if not blind.run(args.study,args.out):
                parser.exit(2,"Paper predictions differed from the reference.\n")
        elif args.command=="mechanism":
            from . import mechanisms
            corpus = mechanisms.load_corpus(args.corpus) if args.corpus else None
            result = mechanisms.profile(args.value, corpus, target_id=args.id)
            print(json.dumps(result,indent=2) if args.json else mechanisms.format_profile(result))
        elif args.command=="validate":
            config, records, extra = load(args.study)
            analyse(records, fixed_width=FORMATS[config["format"]].fixed_width)
            print(f'{config["title"]}: validated {len(records)} source records.')
        else:
            result = run(args.study,args.out or Path("build")/args.study.name,args.pdf)
            if "forward" in result:
                if result["metrics"]["Contradicted"]:
                    parser.exit(2,"Forward verification found mismatched outputs. See the report.\n")
                if result["review"]:
                    parser.exit(3,"Some outputs remain unchecked. See the report.\n")
    except (ValueError,KeyError,TypeError,OSError,csv.Error,ImportError,TimeoutExpired) as exc:
        parser.exit(1,f"provenance: {exc}\n")


if __name__ == "__main__":
    cli()
