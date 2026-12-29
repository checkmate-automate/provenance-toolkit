import csv
import hashlib
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from provenance.core import load
from provenance.forward import read

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT/"studies"/"forward-verification"


class ForwardTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.study = self.root/"case"
        self.study.mkdir()
        (self.study/"study.json").write_text(json.dumps(
            {"title":"Public examples","format":"mechanism-v1"}))
        self.cases = json.loads((FIXTURE/"vectors.json").read_text(encoding="utf8"))

    def save(self, cases):
        (self.study/"vectors.json").write_text(json.dumps(cases))

    def execute(self):
        return subprocess.run([sys.executable,"-m","provenance","run",str(self.study),
                               "--out",str(self.root/"report")],cwd=ROOT,
                              capture_output=True,text=True)

    def test_complete_reference(self):
        _,records,extra = load(FIXTURE)
        self.assertEqual(len(records),18)
        self.assertEqual(extra["metrics"]["Cases"],11)
        self.assertEqual(extra["metrics"]["Reproduced"],18)
        self.assertEqual(extra["review"],[])
        self.assertEqual([v["location"] for v in self.cases[4:]],
                         [f"A.{n}" for n in range(1,8)])
        self.assertTrue(all(v["actual"]==v["expected"] for v in extra["forward"]))

    def test_digest_fields_trace_to_published_snapshot(self):
        path = ROOT/"studies/recycled-secrets/snapshot/data/x962_annexJ.csv"
        with path.open(newline="") as f:
            source = {r["example"]:int(r["e"]) for r in csv.DictReader(f)}
        self.assertEqual(source,{v["location"]:int(v["expected"]["digest"],16)
                                 for v in self.cases[:4]})

    def test_changed_expected_extract_cannot_change_expansion(self):
        case = self.cases[4]
        case["expected"]["PRK"]="00"*32
        self.save([case])
        p = self.execute()
        self.assertEqual(p.returncode,2,p.stderr)
        out = self.root/"report"
        with closing(sqlite3.connect(out/"evidence.sqlite")) as db:
            self.assertEqual(db.execute("SELECT field,status FROM forward ORDER BY id").fetchall(),
                             [("PRK","Contradicted"),("OKM","Reproduced")])
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(),[])
        self.assertIn("Contradicted",(out/"report.html").read_text(encoding="utf8"))
        self.assertTrue((out/"forward.csv").is_file())

    def test_missing_not_empty_or_default(self):
        case = self.cases[-1]
        self.assertIsNone(case["inputs"].pop("salt"))
        self.save([case])
        self.assertEqual(self.execute().returncode,3)
        self.assertEqual(read(self.study)[1]["metrics"]["Underspecified"],2)

    def test_unknown_procedure_is_never_executed(self):
        case = self.cases[0]
        case["procedure"]="unsupported"
        self.save([case])
        _,extra=read(self.study)
        self.assertEqual(extra["forward"][0]["status"],"Unverified")
        self.assertEqual(extra["forward"][0]["actual"],"")

    def test_all_digest_widths_and_empty_input(self):
        for name in ["SHA-1","SHA-256","SHA-384","SHA-512"]:
            case=self.cases[0]
            case.update(procedure=name,inputs={"message":""},
                        expected={"digest":hashlib.new(name.lower().replace("-","")).hexdigest()})
            self.save([case])
            self.assertEqual(read(self.study)[1]["metrics"]["Reproduced"],1)

    def test_reject_malformed_and_duplicate_fields(self):
        case=self.cases[0]
        for bad in ["0","zz","00 01",None,42]:
            case["inputs"]["message"]=bad
            self.save([case])
            with self.assertRaises(ValueError):
                read(self.study)
        (self.study/"vectors.json").write_text('[{"a":1,"a":2}]')
        with self.assertRaisesRegex(ValueError,"Duplicate"):
            read(self.study)

    def test_reject_lengths_and_extra_parameters(self):
        case=self.cases[4]
        for n in [0,-1,True,1.5,1025,"42"]:
            case["inputs"]["length"]=n
            self.save([case])
            with self.assertRaises(ValueError):
                read(self.study)
        self.cases[0]["inputs"]["extra"]="01"
        self.save(self.cases[:1])
        with self.assertRaises(ValueError):
            read(self.study)

    def test_invalid_input_preserves_report(self):
        self.save(self.cases[:1])
        self.assertEqual(self.execute().returncode,0)
        report=self.root/"report"/"evidence.json"
        old=report.read_bytes()
        self.save([])
        self.assertEqual(self.execute().returncode,1)
        self.assertEqual(report.read_bytes(),old)
