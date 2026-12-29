import csv
import unittest
from collections import Counter

from provenance.binary_points import STUDY, _check, checks, verify


class BinaryPointsTests(unittest.TestCase):
    def test_all_coordinates(self):
        rows = list(checks())
        self.assertEqual(Counter(r["cofactor"] for r in rows), {2: 20, 4: 8, 76: 2})
        self.assertTrue(all(r["x_match"] and r["y_match"] for r in rows))

    def test_wrong_y_detected_independently(self):
        with (STUDY / "binary_points.csv").open(encoding="utf-8-sig") as source:
            row = next(csv.DictReader(source))
        replay = next(r for r in verify() if r["id"] == row["name"] + ":P")
        row["P_y"] = format(int(row["P_y"], 16) ^ 1, "X")
        result = _check(row, "U", "P", replay)
        self.assertTrue(result["x_match"])
        self.assertFalse(result["y_match"])
