import unittest
from unittest.mock import patch

from provenance.seed_conformance import verify


class SeedConformanceTests(unittest.TestCase):
    def test_published_targets(self):
        rows = list(verify())
        self.assertEqual(len(rows), 108)
        self.assertEqual(len({r["id"] for r in rows}), 108)
        self.assertEqual(sum(r["paper_match"] for r in rows), 108)
        self.assertEqual(sum(r["equals_final_x"] is True for r in rows), 18)
        self.assertEqual({r["id"] for r in rows if not r["printed_match"]},
                         {f"ECCp-{m}:{role}" for m in (163, 191, 239, 359) for role in "PQ"})

    def test_incorrect_digest_is_detected(self):
        with patch("provenance.seed_conformance.compute",
                   return_value=({"digest": bytes(20)}, "", "")):
            self.assertFalse(any(row["paper_match"] for row in verify()))
