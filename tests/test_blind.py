from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
from provenance import blind


class BlindTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.study = Path("studies/certicom-archive")
        self.out = self.root/"sealed"
        self.source = self.root/"blind-inputs.json"
        self.source.write_bytes((self.study/self.source.name).read_bytes())

    def test_without_reference(self):
        receipt = blind.commit(self.root, self.out)
        self.assertFalse((self.root/"archive.json").exists())
        predictions = json.loads((self.out/"predictions.json").read_bytes())
        self.assertEqual(sum(map(len,predictions.values())),74)
        differences = {(name,k) for name, fields in predictions.items()
                       for k,v in fields.items() if v["paper"] != v["printed"]}
        self.assertEqual(differences, {(f"ECCp-{n}",axis) for n in (163,191,239,359)
                                       for axis in ("P_x","Q_x")})
        self.assertTrue(blind.score(self.study,self.out,receipt))

    def test_tamper_detected_before_reveal(self):
        receipt = blind.commit(self.root, self.out)
        (self.out/"predictions.json").write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError,"Changed after commitment"):
            blind.score(self.root,self.out,receipt)

    def test_extra_input_refused(self):
        inputs = json.loads(self.source.read_text(encoding="utf-8-sig"))
        inputs[0]["P_x"] = "00"
        self.source.write_text(json.dumps(inputs),encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"fixture has changed"):
            blind.commit(self.root,self.out)
        self.assertFalse(self.out.exists())
