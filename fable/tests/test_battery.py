"""Independent battery: planted cases with known answers, run through the whole pipeline.

Written separately from the detectors' own unit tests. Every positive case is repeated
over several seeds and must be found every time; every control must stay silent.
"""
import hashlib
import random
import unittest

from fable import constants, pipeline
from fable.corpus import Corpus, dec_obs, hex_obs

DOCS = ["Doc A", "Doc B", "Doc C", "Doc D"]
SEEDS = range(5)
HEX = "0123456789abcdef"


def rhex(rng, bits=160):
    return format(rng.getrandbits(bits), f"0{bits // 4}x")


def substitute(s, rng, n, alphabet=HEX):
    s = list(s)
    for i in rng.sample(range(len(s)), n):
        s[i] = rng.choice([c for c in alphabet if c != s[i]])
    return "".join(s)


def flagged(obs):
    return pipeline.analyse(Corpus(observations=obs, params=[])).flagged_pairs(cross_document_only=True)


def filler(rng, n=40):
    """Unrelated values, so each case is found among noise and pays a realistic correction."""
    return [hex_obs(rng.choice(DOCS), f"noise {i}", "r", rhex(rng)) for i in range(n)]


class Planted(unittest.TestCase):
    def check(self, make):
        for s in SEEDS:
            rng = random.Random(7000 + s)
            a, b = make(rng)
            got = flagged([a, b] + filler(rng))
            with self.subTest(seed=s):
                self.assertIn(frozenset((a.key, b.key)), got)
                self.assertEqual(len(got), 1, "only the planted pair may be flagged")

    def test_exact_copy_hex(self):
        self.check(lambda r: (lambda v: (hex_obs("Doc A", "1", "x", v), hex_obs("Doc B", "2", "x", v)))(rhex(r)))

    def test_exact_copy_decimal(self):
        self.check(lambda r: (lambda v: (dec_obs("Doc A", "1", "x", v), dec_obs("Doc B", "2", "x", v)))(
            str(r.getrandbits(160))))

    def test_same_value_decimal_in_one_document_hex_in_another(self):
        def make(r):
            n = r.getrandbits(160)
            return dec_obs("Doc A", "1", "x", str(n)), hex_obs("Doc B", "2", "x", format(n, "040x"))
        self.check(make)

    def test_same_value_with_different_zero_padding(self):
        def make(r):
            n = r.getrandbits(150)
            return hex_obs("Doc A", "1", "x", format(n, "040x")), hex_obs("Doc B", "2", "x", format(n, "048x"))
        self.check(make)

    def test_substitutions_light_and_heavy(self):
        for n in (1, 3, 8, 12):
            with self.subTest(substitutions=n):
                self.check(lambda r, n=n: (lambda v: (hex_obs("Doc A", "1", "x", v),
                                                     hex_obs("Doc B", "2", "x", substitute(v, r, n))))(rhex(r)))

    def test_decimal_substitutions_heavy(self):
        def make(r):
            v = str(r.getrandbits(160)).zfill(48)[:48].replace(" ", "1")
            v = ("1" + v[1:]) if v[0] == "0" else v
            w = substitute(v, r, 8, "0123456789")
            w = ("1" + w[1:]) if w[0] == "0" else w
            return dec_obs("Doc A", "1", "x", v), dec_obs("Doc B", "2", "x", w)
        self.check(make)

    def test_deletion(self):
        def make(r):
            v = rhex(r)
            i = r.randrange(1, len(v) - 1)
            return hex_obs("Doc A", "1", "x", v), hex_obs("Doc B", "2", "x", v[:i] + v[i + 1:])
        self.check(make)

    def test_adjacent_transposition(self):
        def make(r):
            v = rhex(r)
            i = next(i for i in range(5, len(v) - 1) if v[i] != v[i + 1])
            return hex_obs("Doc A", "1", "x", v), hex_obs("Doc B", "2", "x", v[:i] + v[i + 1] + v[i] + v[i + 2:])
        self.check(make)

    def test_byte_reversed(self):
        def make(r):
            v = rhex(r)
            return hex_obs("Doc A", "1", "x", v), hex_obs("Doc B", "2", "x", bytes.fromhex(v)[::-1].hex())
        self.check(make)

    def test_bytes_swapped_within_32_bit_words(self):
        def make(r):
            raw = bytes.fromhex(rhex(r))
            w = b"".join(raw[i:i + 4][::-1] for i in range(0, 20, 4))
            return hex_obs("Doc A", "1", "x", raw.hex()), hex_obs("Doc B", "2", "x", w.hex())
        self.check(make)

    def test_counter_neighbours_and_far_neighbours(self):
        for step in (1, 1000):
            def make(r, step=step):
                n = r.getrandbits(160)
                return hex_obs("Doc A", "1", "x", format(n, "040x")), hex_obs("Doc B", "2", "x", format(n + step, "040x"))
            with self.subTest(step=step):
                self.check(make)

    def test_neighbours_printed_in_different_bases(self):
        def make(r):
            n = r.getrandbits(160)
            return dec_obs("Doc A", "1", "x", str(n)), hex_obs("Doc B", "2", "x", format(n + 3, "040x"))
        self.check(make)

    def test_small_multiple(self):
        def make(r):
            n = r.getrandbits(156)
            return hex_obs("Doc A", "1", "x", format(n, "040x")), hex_obs("Doc B", "2", "x", format(3 * n, "040x"))
        self.check(make)

    def test_embedded_block(self):
        def make(r):
            blk = rhex(r)
            return (hex_obs("Doc A", "1", "x", rhex(r, 80) + blk),
                    hex_obs("Doc B", "2", "x", blk + rhex(r)))
        self.check(make)

    def test_hash_derivations(self):
        for name in ("sha1", "sha256"):
            def make(r, name=name):
                seed = r.getrandbits(160).to_bytes(20, "big")
                d = hashlib.new(name, seed).digest()[:20]
                return hex_obs("Doc A", "1", "seed", seed.hex()), hex_obs("Doc B", "2", "out", d.hex())
            with self.subTest(hash=name):
                self.check(make)


class SecondRound(unittest.TestCase):
    """Cases the first rebuilt version missed in a stress probe."""

    def found(self, make, noise=40):
        for s in SEEDS:
            rng = random.Random(7500 + s)
            pairs = make(rng)
            obs = [o for pr in pairs for o in pr] + filler(rng, noise)
            got = flagged(obs)
            with self.subTest(seed=s):
                self.assertEqual(got, {frozenset((a.key, b.key)) for a, b in pairs})

    def test_byte_reversed_copy_with_an_error(self):
        def make(r):
            v = rhex(r)
            return [(hex_obs("Doc A", "1", "x", v),
                     hex_obs("Doc B", "2", "x", substitute(bytes.fromhex(v)[::-1].hex(), r, 2)))]
        self.found(make)

    def test_more_hashes_double_hash_and_counter_before_hash(self):
        def digest(kind, raw):
            if kind == "double":
                return hashlib.sha1(hashlib.sha1(raw).digest()).digest()
            if kind == "counter":
                return hashlib.sha1((int.from_bytes(raw, "big") + 1).to_bytes(20, "big")).digest()
            return hashlib.new(kind, raw).digest()
        for kind in ("md5", "sha512", "sha384", "double", "counter"):
            def make(r, kind=kind):
                raw = r.getrandbits(156).to_bytes(20, "big")
                return [(hex_obs("Doc A", "1", "seed", raw.hex()), hex_obs("Doc B", "2", "out", digest(kind, raw).hex()))]
            with self.subTest(kind=kind):
                self.found(make)

    def test_same_unknown_xor_mask_across_three_pairs(self):
        def make(r):
            mask = r.getrandbits(160)
            out = []
            for i in range(3):
                n = r.getrandbits(160)
                out.append((hex_obs("Doc A", f"a{i}", "x", format(n, "040x")),
                            hex_obs("Doc B", f"b{i}", "x", format(n ^ mask, "040x"))))
            return out
        self.found(make)

    def test_same_unknown_offset_across_two_pairs(self):
        def make(r):
            off = r.getrandbits(150)
            out = []
            for i in range(2):
                n = r.getrandbits(158)
                out.append((hex_obs("Doc A", f"a{i}", "x", format(n, "040x")),
                            hex_obs("Doc B", f"b{i}", "x", format(n + off, "040x"))))
            return out
        self.found(make)

    def test_one_pair_with_a_mask_is_not_evidence(self):
        rng = random.Random(11)
        n, mask = rng.getrandbits(160), rng.getrandbits(160)
        obs = [hex_obs("Doc A", "1", "x", format(n, "040x")), hex_obs("Doc B", "2", "x", format(n ^ mask, "040x"))]
        self.assertEqual(flagged(obs + filler(rng)), set())


    def test_two_unrelated_neighbour_pairs_are_not_a_shared_mask(self):
        # found on the real seed tables: (x, x^1) and (y, y^1) trivially satisfy x^y == (x^1)^(y^1)
        rng = random.Random(12)
        x, y = rng.getrandbits(160) | 1, rng.getrandbits(160) | 1
        obs = [hex_obs("Doc A", "1", "x", format(x, "040x")), hex_obs("Doc A", "2", "x", format(x ^ 1, "040x")),
               hex_obs("Doc B", "3", "x", format(y, "040x")), hex_obs("Doc B", "4", "x", format(y ^ 1, "040x"))]
        res = pipeline.analyse(Corpus(observations=obs + filler(rng), params=[]))
        self.assertEqual([r for r in res.relations if r["kind"] == "shared-delta"], [])
        self.assertEqual(res.flagged_pairs(cross_document_only=True), set())


class MotifGroups(unittest.TestCase):
    def test_motif_shared_by_many_values_links_every_carrier(self):
        for n in (4, 8, 9, 12, 30):
            for s in range(3):
                rng = random.Random(8000 + s)
                tag = rhex(rng, 96)
                obs = [hex_obs(DOCS[i % 4], f"L{i}", "x",
                               rhex(rng, 4 * rng.randrange(4, 20)) + tag + rhex(rng, 4 * rng.randrange(4, 20)))
                       for i in range(n)]
                noise = filler(rng)
                got = flagged(obs + noise)
                want = {frozenset((a.key, b.key)) for i, a in enumerate(obs) for b in obs[i + 1:]
                        if a.document != b.document}
                with self.subTest(carriers=n, seed=s):
                    self.assertEqual(got, want)

    def test_group_is_reported_once_with_its_documents(self):
        rng = random.Random(1)
        tag = rhex(rng, 96)
        obs = [hex_obs(DOCS[i % 4], f"L{i}", "x", rhex(rng, 40) + tag + rhex(rng, 40)) for i in range(12)]
        res = pipeline.analyse(Corpus(observations=obs, params=[]))
        self.assertEqual(len(res.groups), 1)
        g = res.groups[0]
        self.assertEqual((g["motif"], len(g["carriers"]), g["documents"], g["flagged"]), (tag, 12, DOCS, True))

    def test_shared_zero_padding_is_not_a_link(self):
        rng = random.Random(2)
        obs = [hex_obs(DOCS[i % 4], f"L{i}", "x", "0" * 24 + rhex(rng)) for i in range(12)]
        res = pipeline.analyse(Corpus(observations=obs, params=[]))
        self.assertEqual(res.flagged_pairs(), set())


class Constants(unittest.TestCase):
    def test_expansions_start_with_widely_published_digits(self):
        hx, dc = constants.expansions(16), constants.expansions(10)
        self.assertTrue(hx["pi"].startswith("243f6a8885a308d313198a2e03707344"))
        self.assertTrue(hx["e"].startswith("b7e151628aed2a6a"))
        self.assertTrue(hx["sqrt(2)"].startswith("6a09e667f3bcc908"))
        self.assertTrue(hx["golden ratio"].startswith("9e3779b97f4a7c15"))
        self.assertTrue(hx["cbrt(2)"].startswith("428a2f98"))
        self.assertTrue(dc["pi"].startswith("14159265358979323846264338327950288419716939937510"))
        self.assertTrue(dc["e"].startswith("71828182845904523536028747135266249775724709369995"))

    def test_value_cut_from_a_constant_is_explained_without_a_second_occurrence(self):
        hx = constants.expansions(16)
        rng = random.Random(3)
        obs = [hex_obs("Doc A", "1", "x", hx["pi"][500:540]),
               hex_obs("Doc B", "2", "x", "ab" + hx["sqrt(7)"][10:44] + "cd")] + filler(rng, 60)
        res = pipeline.analyse(Corpus(observations=obs, params=[]))
        hits = {c["key"]: c for c in res.constants if c["flagged"]}
        self.assertEqual(set(hits), {obs[0].key, obs[1].key})
        self.assertEqual((hits[obs[0].key]["constant"], hits[obs[0].key]["offset_in_constant"]), ("pi", 500))
        self.assertEqual(hits[obs[1].key]["constant"], "sqrt(7)")

    def test_random_values_match_no_constant(self):
        rng = random.Random(4)
        obs = filler(rng, 300) + [dec_obs("Doc A", f"d{i}", "r", str(rng.getrandbits(160))) for i in range(200)]
        hits, _ = constants.search(obs)
        self.assertEqual([h for h in hits if h.bits >= 16], [])


class Degenerate(unittest.TestCase):
    def test_zero_and_one_at_field_width_are_not_derivation_targets(self):
        # found on the Certicom challenge list: Koblitz curves print a = 0 and b = 1 at full
        # width, and every order n satisfies n mod n == 0, every value truncates to 0 or 1
        rng = random.Random(21)
        from fable.corpus import CurveParams
        obs, params = [], []
        for i in range(8):
            w = rng.choice((112, 160, 192, 256))
            n = rng.getrandbits(w) | (1 << (w - 1))
            obs += [hex_obs("Doc A", f"K{i}", "a", "0" * (w // 4)), hex_obs("Doc A", f"K{i}", "b", "0" * (w // 4 - 1) + "1"),
                    hex_obs("Doc B", f"K{i}", "n", format(n, f"0{w // 4}x"))]
            params.append(CurveParams(f"K{i}", "Doc A", w, True, a=0, b=1, order=n))
        obs += filler(rng, 40)
        res = pipeline.analyse(Corpus(observations=obs, params=params))
        self.assertEqual([d for d in res.derivations if d["flagged"]], [])
        self.assertEqual([r for r in res.relations if r["flagged"] and not r["public"]], [])


class Controls(unittest.TestCase):
    def test_independent_values_at_scale_flag_nothing(self):
        for s in range(3):
            rng = random.Random(9000 + s)
            obs = filler(rng, 400) + [dec_obs(rng.choice(DOCS), f"d{i}", "r", str(rng.getrandbits(160)))
                                      for i in range(200)]
            res = pipeline.analyse(Corpus(observations=obs, params=[]))
            with self.subTest(seed=s):
                self.assertEqual(res.flagged_pairs(), set())
                self.assertEqual([d for d in res.derivations if d["flagged"]], [])
                self.assertEqual([c for c in res.constants if c["flagged"]], [])
                self.assertEqual(res.groups, [])

    def test_mixed_widths_flag_nothing(self):
        rng = random.Random(5)
        obs = [hex_obs(rng.choice(DOCS), f"m{i}", "r", rhex(rng, rng.choice((112, 160, 192, 256, 384))))
               for i in range(300)]
        self.assertEqual(flagged(obs), set())

    def test_same_document_copy_is_not_cross_document(self):
        rng = random.Random(6)
        v = rhex(rng)
        self.assertEqual(flagged([hex_obs("Doc A", "1", "x", v), hex_obs("Doc A", "2", "x", v)]), set())


if __name__ == "__main__":
    unittest.main()
