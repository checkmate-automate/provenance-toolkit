"""Read-only checks against the repository's study tables (skipped if absent)."""
import csv
import unittest
from pathlib import Path

from fable import corpus, pipeline, benchmark

REPO = Path(__file__).resolve().parents[2]
SEEDS = REPO / "studies" / "recycled-seeds" / "data" / "seeds.csv"


@unittest.skipUnless(SEEDS.exists(), "study tables not present")
class RealData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.corpus = corpus.load_all(REPO)
        cls.res = pipeline.analyse(cls.corpus)

    def test_counts(self):
        self.assertEqual(sum(o.base == 16 for o in self.corpus.observations), 108 + 48)
        self.assertEqual(len({o.key for o in self.corpus.observations}), len(self.corpus.observations))

    def test_motif_is_discovered_unsupervised_and_matches_ledger_flanks(self):
        top = self.res.motifs[16][0]
        self.assertEqual(top.text, "4d696e676875615175")
        self.assertEqual(top.carriers, 87)
        # the ledger's own flank column (computed by the author) equals our residual
        with SEEDS.open(encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                if r["flank"]:
                    name, role = r["id"].split(":")
                    ex = self.res.excisions[(r["source"], name, role)]
                    self.assertEqual(ex.residual, r["flank"].lower(), r["id"])
                    self.assertEqual(ex.offset, int(r["marker_offset"]) // 4, r["id"])

    def test_counter_adjacency_found_that_exact_matching_cannot_see(self):
        rel = {frozenset((tuple(r["left"]), tuple(r["right"]))): r for r in self.res.relations}
        a = ("OpenSSL 3.5.5 / SEC 2 v1 supplemental B-163", "sect131r1", "E")
        b = ("OpenSSL 3.5.5 / SEC 2 v1 supplemental B-163", "sect131r2", "E")
        r = rel[frozenset((a, b))]
        self.assertTrue(r["flagged"])
        self.assertIn("integer difference 1", r["detail"])
        cross = rel[frozenset((("Certicom Curves List", "ECC2-79", "P"), ("Certicom Curves List", "ECC2K-95", "P")))]
        self.assertTrue(cross["flagged"])

    def test_seed_to_parameter_derivations(self):
        ders = [d for d in self.res.derivations if d["flagged"] and d["kind"].startswith("x962")]
        targets = {(d["left"][1], d["right"][1]) for d in ders}
        self.assertIn(("secp112r1", "secp112r1"), targets)
        self.assertIn(("ECC2-79", "ECC2-79"), {(d["left"][1], d["right"][1]) for d in self.res.derivations if d["flagged"]})
        # cross-document: the challenge seed derives the OpenSSL parameter and vice versa
        self.assertIn(("ECC2-353", "c2tnb359v1"), targets)
        self.assertGreaterEqual(len(ders), 100)

    def test_decimal_core_with_insertion_is_a_chain_in_the_decimal_channel(self):
        rel = {frozenset((tuple(r["left"]), tuple(r["right"]))): r for r in self.res.relations}
        r = rel[frozenset((("X9.62", "J.2.1", "d"), ("X9.62", "J.2.2", "d")))]
        self.assertTrue(r["flagged"])
        self.assertIn("chain", r["detail"])
        self.assertIn("decimal channel", r["detail"])

    def test_rfc_comparison_corpus_is_not_flagged(self):
        flagged = self.res.flagged_pairs()
        rfc = [p for p in flagged if any(k[0].startswith("RFC") for k in p)]
        self.assertEqual(rfc, [])


class Benchmark(unittest.TestCase):
    def test_benchmark_runs_and_beats_baseline(self):
        summary = benchmark.run(seeds=[0])
        f, b = summary["fable"], summary["baseline (exact + 12-digit substring)"]
        self.assertGreaterEqual(f["recall"], 0.9)
        self.assertGreaterEqual(f["precision"], 0.95)
        self.assertLess(b["recall"], f["recall"])


if __name__ == "__main__":
    unittest.main()
