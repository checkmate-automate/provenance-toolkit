import io
import json
import shutil
import sqlite3
import unittest
from contextlib import redirect_stdout, closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree

from provenance.core import Record, analyse, load
from provenance.__main__ import create, run
from provenance.figures import figures
from provenance.secrets import reproduce
from provenance.replay import verify

STUDY = Path(__file__).resolve().parents[1]/"studies"/"recycled-secrets"


class StudyTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_snapshot(self):
        _, records, extra = load(STUDY)
        analysis = analyse(records)
        self.assertEqual(len(records),150)
        self.assertEqual(analysis["metrics"]["Distinct values"],18)
        self.assertEqual(len(analysis["review"]),40)
        self.assertEqual([records[i["id"]-1].location for i in extra["review"]],
                         ["Annex J / text line 13733","Annex J / text line 14076"])
        self.assertEqual(extra["metrics"]["GEC 2 equal pairs"],26)
        self.assertEqual(extra["metrics"]["X9.63 mentions"],114)
        self.assertEqual(extra["metrics"]["ISO identities"],4)

    def test_missing_and_bad_values(self):
        for bad in ("", "01", "-1", "5.0", "١٢", "1E8"):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                Record("A","1","x",bad).validate()
        with self.assertRaisesRegex(ValueError,"mismatch"):
            Record("A","1","x","15","10").validate()

    def test_duplicate(self):
        create(self.root/"demo")
        (self.root/"demo/records.csv").write_text("document,location,role,decimal\n"+"A,1,r,10\n"*2)
        with self.assertRaisesRegex(ValueError,"Duplicate"):
            load(self.root/"demo")

    def test_independent_csv(self):
        csvfile = self.root/"input.csv"
        n = str(10**82+7)
        csvfile.write_text("document,location,role,decimal,hex\n"
                           f"A,1,alpha,{n},\nA,2,beta,{n},\nB,1,,{n},\nB,2,<x>,10,0A\n")
        path = self.root/"demo"
        create(path,csvfile)
        out = self.root/"out"
        with redirect_stdout(io.StringIO()):
            data = run(path,out)
            run(path,out)
        self.assertEqual(data["metrics"]["Equal pairs of occurrences"],3)
        self.assertEqual(data["links"],[{"left":"A","right":"B","values":1}])
        with closing(sqlite3.connect(out/"evidence.sqlite")) as db:
            self.assertEqual(db.execute("SELECT decimal FROM observations WHERE id=1").fetchone()[0],n)
            self.assertEqual(db.execute("SELECT id FROM review").fetchone()[0],3)
        self.assertIn("&lt;x&gt;",(out/"report.html").read_text(encoding="utf8"))

    def test_count_regression(self):
        path = self.root/"demo"
        create(path)
        (path/"records.csv").write_text("document,location,role,decimal\nA,1,r,10\n")
        config = {"format":"csv-v1","title":"Example","expected":{"Distinct values":2}}
        (path/"study.json").write_text(json.dumps(config))
        with self.assertRaisesRegex(ValueError,"Expected Distinct values"):
            run(path,self.root/"output")
        self.assertFalse((self.root/"output").exists())

    def test_output_protection(self):
        path = self.root/"demo"
        create(path)
        (path/"records.csv").write_text("document,location,role,decimal\nA,1,r,10\n")
        existing = self.root/"existing"
        existing.mkdir()
        with self.assertRaises(ValueError):
            run(path,existing)

    def test_changed_snapshot_rejected(self):
        path = self.root/"copy"
        shutil.copytree(STUDY,path)
        (path/"snapshot/code/verify_points.py").write_text("pass")
        with self.assertRaisesRegex(ValueError,"Snapshot mismatch"):
            verify(path)
        (path/"manifest.json").write_text("{}")
        with self.assertRaisesRegex(ValueError,"manifest"):
            verify(path)

    def test_figure_data_and_svg(self):
        _, records, _ = load(STUDY)
        result = analyse(records)
        files = verify(STUDY)
        outputs = {f"code/{Path(name).stem}.py":data.decode()
                   for name,data in files.items() if name.startswith("results/")}
        outputs["audit/check.py"] = files["audit/check.txt"].decode()
        with patch("provenance.replay.replay",return_value=outputs):
            reproduce(STUDY,result)
        charts = figures(result)
        self.assertEqual(len(charts),3)
        for chart in charts:
            ElementTree.fromstring(chart.svg())
        self.assertEqual(sum(c for n,c in result["distribution"] if n<=6),147)
        self.assertEqual(result["metrics"]["Signature equations"],6)
        self.assertEqual(result["metrics"]["Public points"],24)
        for group in result["alignments"]:
            for row in group:
                self.assertIn("".join(row).replace("-",""),{r.decimal for r in records})


if __name__ == "__main__":
    unittest.main()
