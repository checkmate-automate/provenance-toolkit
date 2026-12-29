"""Regression tests for the generation-mechanism battery.

The B-163 / B-233 expectations are the findings of the sect163r2 seed study:
B-233 is recoverable as a timestamp-seeded lrand48 run, while B-163 is excluded
from every mechanism a single 160-bit value can test.
"""
import unittest

from provenance import mechanisms as mech

B163 = 0x85E25BFE5C86226CDB12016F7553F9D0E693A268   # sect163r2 (NIST B-163)
B233 = 0x74D59FF07F6B413D0EA14B344B20A2DB049B50C3   # sect233r1 (NIST B-233)
SECT163R1 = 0x24B7B137C8A14D696E6768756151756FD0DA2E5C


def verdict(result_list, name):
    return next(t["verdict"] for t in result_list if t["name"].startswith(name))


class ControlB233(unittest.TestCase):
    def test_lrand48_fit_with_1998_timestamp(self):
        r = mech.test_lrand48(B233)
        self.assertEqual(r.verdict, "fit")
        self.assertIsNotNone(r.detail["timestamp"])
        self.assertEqual(r.detail["timestamp"]["date"][:4], "1998")


class TargetB163(unittest.TestCase):
    def setUp(self):
        self.p = mech.profile(B163)

    def test_excluded_everywhere(self):
        for name in ("lrand48", "mrand48", "prime pipeline", "general LCG"):
            self.assertEqual(verdict(self.p["tests"], name), "excluded", name)

    def test_summary(self):
        self.assertEqual(self.p["summary"], "excluded from every testable generation mechanism")

    def test_no_marker(self):
        self.assertEqual(verdict(self.p["tests"], "Certicom marker"), "absent")

    def test_corpus_excluded_against_r1_and_r2_siblings(self):
        corpus = [("sect163r1:E", SECT163R1), ("sect233r1:E", B233)]
        r = mech.test_corpus(B163, corpus)
        self.assertEqual(r.verdict, "excluded")
        self.assertIn("nearest", r.detail)


class PositiveControls(unittest.TestCase):
    def test_marker_present_on_r1(self):
        r = mech.test_marker(SECT163R1)
        self.assertEqual(r.verdict, "present")
        self.assertEqual(r.detail["offset"], 6)

    def test_general_lcg_recovers_known_generator(self):
        a, c, m = 1103515245, 12345, 1 << 32   # a classic 32-bit LCG
        s = 0xDEADBEEF
        ws = []
        for _ in range(5):
            ws.append(s)
            s = (a * s + c) % m
        value = 0
        for w in ws:
            value = (value << 32) | w
        r = mech.test_general_lcg(value)
        self.assertEqual(r.verdict, "fit")
        self.assertEqual(r.detail["a"], a)
        self.assertEqual(r.detail["c"], c)

    def test_prime_pipeline_recovers_srand48_stream(self):
        t = 891_200_000
        s = ((t & 0xFFFFFFFF) << 16) | mech.SRAND48_MARKER
        stream = []
        for _ in range(60):
            s = mech._step(s)
            stream.append((s >> 40) & 0xFF)
        k = 1
        seed = int.from_bytes(bytes(stream[20 * k:20 * k + 20]), "big")
        r = mech.test_prime_pipeline(seed)
        self.assertEqual(r.verdict, "fit")

    def test_lrand48_recovers_srand48_stream(self):
        t = 888_800_000
        s = ((t & 0xFFFFFFFF) << 16) | mech.SRAND48_MARKER
        ws = []
        for _ in range(5):
            s = mech._step(s)
            ws.append(s >> 17)           # lrand48 output
        value = 0
        for w in ws:
            value = (value << 32) | w
        r = mech.test_lrand48(value)
        self.assertEqual(r.verdict, "fit")


if __name__ == "__main__":
    unittest.main()
