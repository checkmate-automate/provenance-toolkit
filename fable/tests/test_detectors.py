"""Unit tests for the detectors on controlled synthetic data."""
import hashlib
import random
import unittest

from fable import channel, derive, motif, nullmodel, residual, texture
from fable.corpus import Corpus, CurveParams, dec_obs, hex_obs
from fable import pipeline


def rand_hex(rng, bits=160):
    return format(rng.getrandbits(bits), f"0{bits // 4}x")


class NullModel(unittest.TestCase):
    def test_bounds_are_probabilities_and_monotone(self):
        self.assertLessEqual(nullmodel.p_hamming_hex(40, 1), nullmodel.p_hamming_hex(40, 2))
        self.assertAlmostEqual(nullmodel.p_hamming_hex(40, 0), 16 ** -40)
        self.assertLess(nullmodel.p_int_near(88, 1), 2 ** -85)
        self.assertEqual(nullmodel.p_edit_within(10, 0, 10), 1e-10)
        self.assertGreater(nullmodel.p_edit_within(10, 2, 10), nullmodel.p_edit_within(10, 1, 10))

    def test_motif_bits_no_underflow(self):
        b = nullmodel.bits_motif_count(100, 20, 18, 16, 87)
        self.assertGreater(b, 1000)
        self.assertLessEqual(b, nullmodel.BITS_CAP)

    def test_adjustment(self):
        self.assertAlmostEqual(nullmodel.adjusted(40, 1024), 30)


class Motif(unittest.TestCase):
    def test_discovers_planted_motif_and_excises_it(self):
        rng = random.Random(1)
        tag = "4d696e676875615175"
        strings = []
        for _ in range(30):
            res = rand_hex(rng, 88)
            off = rng.randrange(0, 23)
            strings.append(res[:off] + tag + res[off:])
        strings += [rand_hex(rng) for _ in range(30)]
        found = motif.discover(strings)
        self.assertTrue(found)
        self.assertEqual(found[0].text, tag)
        self.assertEqual(found[0].carriers, 30)
        ex = motif.excise(strings[0], found)
        self.assertEqual(len(ex.residual), 22)
        self.assertNotIn(tag, ex.residual)

    def test_random_strings_have_no_motif(self):
        rng = random.Random(2)
        self.assertEqual(motif.discover([rand_hex(rng) for _ in range(120)]), [])


class Residual(unittest.TestCase):
    def test_counter_chain_detected(self):
        items = [("a", "985bd3adbada21b43a97e2"), ("b", "985bd3adbada21b43a97e3"), ("c", "985bd3adbada21b43a97f1")]
        rels = residual.pairwise(items)
        kinds = {frozenset((r.left, r.right)): r for r in rels}
        self.assertEqual(kinds[frozenset("ab")].kind, "int-near")
        self.assertGreater(kinds[frozenset("ab")].bits, 80)
        self.assertEqual(len(residual.components(rels)), 1)

    def test_hamming_detected(self):
        a = "37a5b90ad52727640cfca6"
        b = "17a5b90ad52727640cfca6"
        rels = residual.pairwise([("a", a), ("b", b)])
        self.assertIn(rels[0].kind, ("hamming", "substring"))   # both apply; the stronger wins
        self.assertGreater(rels[0].bits, 70)
        only = residual.pairwise([("a", a), ("b", b)], min_substring=40)
        self.assertEqual(only[0].kind, "hamming")

    def test_chain_with_insertion(self):
        core = "3212300012030439187146164646146646466749494799"
        a = "127555219111" + core
        b = "145642755521911534651" + core[:8] + "7534" + core[8:] + "0"
        rels = residual.pairwise([("a", a), ("b", b)], alphabet=10)
        self.assertEqual(rels[0].kind, "chain")
        self.assertIn("gap", rels[0].detail)
        self.assertGreater(rels[0].bits, 100)

    def test_independent_values_not_related(self):
        rng = random.Random(3)
        items = [(i, rand_hex(rng)) for i in range(150)]
        rels = residual.pairwise(items)
        self.assertEqual([r for r in rels if nullmodel.adjusted(r.bits, 11175) >= 16], [])


class Derive(unittest.TestCase):
    def test_x962_chain_reproduces_secp112r1_b_from_its_seed(self):
        # values as recorded in studies/recycled-seeds/data/standards_openssl.csv
        p = 0xdb7c2abf62e35e668076bead208b
        a = 0xdb7c2abf62e35e668076bead2088
        b = 0x659ef8ba043916eede8911702b22
        seed = bytes.fromhex("00f50b028e4d696e676875615175290472783fb1")
        r = derive.x962_chain(seed, p.bit_length(), False)
        self.assertEqual((b * b * r - a ** 3) % p, 0)

    def test_search_finds_binary_derivation_and_hash(self):
        rng = random.Random(4)
        seed = rand_hex(rng)
        bval = derive.x962_chain(bytes.fromhex(seed), 163, True)
        x = rand_hex(rng)
        h = hashlib.sha1(bytes.fromhex(x)).hexdigest()
        obs = [hex_obs("A", "1", "seed", seed), hex_obs("B", "2", "b", format(bval, "042x")),
               hex_obs("C", "3", "x", x), hex_obs("D", "4", "h", h)]
        obs += [hex_obs("E", str(i), "r", rand_hex(rng)) for i in range(20)]
        found, tested = derive.search(obs)
        pairs = {(d.source[0], d.target[0]) for d in found}
        self.assertIn(("A", "B"), pairs)
        self.assertIn(("C", "D"), pairs)
        self.assertEqual(len(found), 2)

    def test_random_values_produce_no_derivation(self):
        rng = random.Random(5)
        obs = [hex_obs("E", str(i), "r", rand_hex(rng)) for i in range(60)]
        obs += [dec_obs("F", str(i), "d", str(rng.getrandbits(160))) for i in range(20)]
        found, _ = derive.search(obs, [CurveParams("c", "S", 112, False, p=(1 << 112) - 159, a=3, b=7, order=(1 << 112) - 1)])
        self.assertEqual(found, [])


class Channel(unittest.TestCase):
    def test_edit_script_and_channel(self):
        d, ops = channel.edit_script("12345", "12845")
        self.assertEqual((d, ops), (1, (("sub", 2, "8"),)))
        v = 123456789012345678901234567890123456789012345678
        a = dec_obs("A", "1", "d", str(v))
        b = dec_obs("B", "1", "d", str(v)[:20] + "7" + str(v)[20:])
        pairs = channel.near_pairs([a, b])
        self.assertEqual(len(pairs), 1)
        self.assertEqual(pairs[0].channel, "decimal")
        self.assertEqual(pairs[0].distance, 1)
        self.assertGreater(pairs[0].other_distance, 10)

    def test_shared_error_lineage(self):
        v = str(2 ** 157 + 12345678901234567890123)
        good = dec_obs("Origin", "1", "d", v)
        err = v[:10] + "9" + v[11:]
        c1 = dec_obs("Copy 1", "1", "d", err)
        c2 = dec_obs("Copy 2", "1", "d", err[:30] + "4" + err[31:])
        pairs = channel.near_pairs([good, c1, c2])
        lins = channel.lineages(pairs, {"Origin": 1998, "Copy 1": 1999, "Copy 2": 2001})
        self.assertEqual(len(lins), 1)
        sides = {tuple(sp["with_op"]) for sp in lins[0].splits} | {tuple(sp["without_op"]) for sp in lins[0].splits}
        self.assertIn(("Copy 1", "Copy 2"), sides)
        sp = next(sp for sp in lins[0].splits if ("Copy 1", "Copy 2") in (tuple(sp["with_op"]), tuple(sp["without_op"])))
        self.assertIn((1999, "Copy 1"), (sp["earliest_with"], sp["earliest_without"]))


class Texture(unittest.TestCase):
    def test_few_symbols_is_surprising(self):
        k, L, bits = texture.texture("6140507067065001063065065565667405560006161556565665656654", 10)
        self.assertEqual(k, 7)
        self.assertGreater(bits, 15)
        rng = random.Random(6)
        _, _, b2 = texture.texture(str(rng.getrandbits(190)), 10)
        self.assertLess(b2, 10)


class Pipeline(unittest.TestCase):
    def test_public_constants_are_citations_not_links(self):
        n = 0xdb7c2abf62e35e7628dfac6561c5
        obs = [hex_obs(d, "1", "order", format(n, "x")) for d in ("A", "B", "C")]
        rng = random.Random(7)
        obs += [hex_obs("D", str(i), "r", rand_hex(rng)) for i in range(10)]
        c = Corpus(obs, [CurveParams("c", "S", 112, False, order=n)])
        res = pipeline.analyse(c)
        self.assertEqual(res.flagged_pairs(), set())
        self.assertEqual(len(res.public), 3)

    def test_independent_corpus_yields_nothing(self):
        rng = random.Random(8)
        obs = [hex_obs(rng.choice("ABCD"), str(i), "r", rand_hex(rng)) for i in range(80)]
        obs += [dec_obs(rng.choice("ABCD"), "d" + str(i), "d", str(rng.getrandbits(160))) for i in range(40)]
        res = pipeline.analyse(Corpus(obs, []))
        self.assertEqual(res.flagged_pairs(), set())
        self.assertEqual([d for d in res.derivations if d["flagged"]], [])
        self.assertEqual(res.lineages, [])


if __name__ == "__main__":
    unittest.main()
