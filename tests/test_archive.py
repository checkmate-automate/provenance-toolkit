import unittest
from collections import Counter
from pathlib import Path
from provenance.core import load


class ArchiveTest(unittest.TestCase):
    def test_2009_snapshot(self):
        _, records, extra = load(Path("studies/certicom-archive"))
        self.assertEqual(len({r.location for r in records}), 24)
        self.assertEqual(extra["review"], [])
        rows = extra["forward"]
        self.assertEqual(Counter(r["procedure"] for r in rows),
                         {"Seed replay":66, "Cofactor":30, "Published n":48,
                          "Published answer":10, "Prime relation":9})
        answers = [r for r in rows if r["procedure"] == "Published answer"]
        self.assertEqual(sum(r["location"].startswith("ECCp") for r in answers), 4)
        self.assertTrue(all(r["actual"].startswith("04") for r in answers))
        self.assertEqual(sum("footnote" in r["detail"] for r in rows), 8)
        self.assertEqual(sum(r["actual"] == "00" for r in rows), 48)
