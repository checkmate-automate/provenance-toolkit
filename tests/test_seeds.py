import json
import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import closing, redirect_stdout
from unittest.mock import patch
from io import StringIO

from provenance.__main__ import run
from provenance.core import load, Record, analyse
from provenance.seeds import parse
from provenance.ledger import read
import shutil

STUDY = Path(__file__).resolve().parents[1]/"studies"/"recycled-seeds"


class ManuscriptTests(unittest.TestCase):
    def test_claims_and_records_are_distinct(self):
        records, extra = parse((STUDY/"manuscript.html").read_text(encoding="utf8"))
        self.assertEqual(len(records),4)
        self.assertEqual(len(extra["aliases"]),4)
        self.assertEqual(extra["reported"],dict(roles=108,distinct=102,pairs=5778,equal=6))
        checks = extra["comparisons"]
        self.assertEqual(len(checks),6)
        self.assertEqual([(v["computed"],v["stated"]) for v in checks if v["status"]=="review"],
                         [(112,108)])
        self.assertEqual([r.role for r in records],["curve E","point P"]*2)

    def test_table_changes_are_observed(self):
        text = (STUDY/"manuscript.html").read_text(encoding="utf8")
        _,extra = parse(text.replace("<td>42</td>","<td>38</td>"))
        self.assertEqual(extra["comparisons"][0]["status"],"agrees")

    def test_malformed_literal_rejected(self):
        text = (STUDY/"manuscript.html").read_text(encoding="utf8")
        with self.assertRaisesRegex(ValueError,"160-bit"):
            parse(text.replace("The seed 4d696e","The seed 696e"))

    def test_byte_identity_preserves_length(self):
        records = [Record("A","1","P","1","01"),Record("B","2","Q","1","0001")]
        self.assertEqual(len(analyse(records)["groups"]),1)
        self.assertEqual(len(analyse(records,fixed_width=True)["groups"]),0)

    def test_tampered_input(self):
        with TemporaryDirectory() as tmp:
            d=Path(tmp)
            (d/"study.json").write_bytes((STUDY/"study.json").read_bytes())
            (d/"manuscript.html").write_text("modified")
            with self.assertRaisesRegex(ValueError,"checksum"):
                load(d)

    def test_exports_no_script_execution(self):
        with TemporaryDirectory() as tmp, patch("subprocess.run") as proc, redirect_stdout(StringIO()):
            out=Path(tmp)/"results"
            run(STUDY,out)
            proc.assert_not_called()
            with closing(sqlite3.connect(out/"evidence.sqlite")) as db:
                self.assertEqual(db.execute("SELECT computed, stated FROM comparisons WHERE status='review'").fetchall(),[(112,108)])
                self.assertEqual(db.execute("SELECT COUNT(*) FROM checks").fetchone()[0],0)
                self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0],"ok")
            for name in ("report.md","report.tex","report.html"):
                text=(out/name).read_text(encoding="utf8")
                self.assertIn("112",text)
                self.assertIn("108",text)
            data=json.loads((out/"evidence.json").read_text(encoding="utf8"))
            self.assertEqual(data["metrics"]["Cross-role identities"],2)
            self.assertNotIn("outputs",data)


class LedgerTests(unittest.TestCase):
    def test_coverage(self):
        _,records,info=load(STUDY)
        self.assertEqual(len(records),108)
        self.assertEqual([x["ledger"] for x in info["reconciliation"]],[38,4,66])
        self.assertEqual([x["difference"] for x in info["reconciliation"]],[4,0,0])
        self.assertEqual(len(info["identities"]),6)
        self.assertEqual(sum(x["relationship"]=="different roles" for x in info["identities"]),2)
        self.assertEqual(len(set(r.hex for r in records)),102)
        self.assertTrue(all(len(r.hex)==40 for r in records))
        self.assertTrue(records[0].hex.startswith("00"))
        self.assertEqual([sum(r.role==k for r in records) for k in "EPQ"],[60,24,24])
        self.assertEqual(sum("SEC 2 v1.0" in r.source for r in records),1)

    def test_incomplete_ledger(self):
        with TemporaryDirectory() as tmp:
            d=Path(tmp)/"study"
            shutil.copytree(STUDY,d)
            p=d/"data/seeds.csv"
            p.write_bytes(b"".join(p.read_bytes().splitlines(True)[:-1]))
            with self.assertRaisesRegex(ValueError,"Input checksum"):
                load(d)
            with self.assertRaisesRegex(ValueError,"Missing ledger role"):
                read(d)

    def test_changed_literal(self):
        with TemporaryDirectory() as tmp:
            d=Path(tmp)/"study"
            shutil.copytree(STUDY,d)
            p=d/"data/seeds.csv"
            p.write_bytes(p.read_bytes().replace(b"00f50b02",b"00f50b03",1))
            with self.assertRaisesRegex(ValueError,"Source mismatch"):
                read(d)

    def test_report_totals(self):
        with TemporaryDirectory() as tmp,redirect_stdout(StringIO()):
            d=Path(tmp)/"output"
            run(STUDY,d)
            with closing(sqlite3.connect(d/"evidence.sqlite")) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM identities").fetchone()[0],6)
                self.assertEqual(db.execute("SELECT sum(ledger),sum(difference) FROM reconciliation").fetchone(),(108,4))
                self.assertEqual(db.execute("SELECT count(*) FROM observations").fetchone()[0],108)
            for name in ("report.html","report.md","report.tex"):
                content=(d/name).read_text(encoding="utf8")
                self.assertNotIn("dataset was unavailable",content)
                self.assertIn("38",content)
