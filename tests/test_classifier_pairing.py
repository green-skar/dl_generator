import unittest

from dl_generator.field_classifier import (
    classify_pipeline,
    default_dictionary_path,
    default_zones_path,
    load_field_dictionary,
    load_zones,
)


def _make_label(cid: str, text: str, x: int, y: int, w: int, h: int = 20, side: str = "front", group: str = "Dont touch"):
    return {
        "id": cid,
        "kind": "TypeLayer",
        "layer_name": text,
        "text_preview": text,
        "bbox": {"x": x, "y": y, "w": w, "h": h},
        "side": side,
        "layer_path": ["Root", side.capitalize() + " Side", group, text],
        "visible": True,
    }


def _make_value(cid: str, text: str, x: int, y: int, w: int, h: int = 22, side: str = "front", group: str = "Data"):
    return {
        "id": cid,
        "kind": "TypeLayer",
        "layer_name": text,
        "text_preview": text,
        "bbox": {"x": x, "y": y, "w": w, "h": h},
        "side": side,
        "layer_path": ["Root", side.capitalize() + " Side", group, text],
        "visible": True,
    }


class GeometricPairingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dictionary = load_field_dictionary(default_dictionary_path())
        cls.zones = load_zones(default_zones_path())

    def _run(self, candidates, state_code="TX"):
        return classify_pipeline(
            candidates,
            state_code=state_code,
            dictionary=self.dictionary,
            zones=self.zones,
        )

    def _by_id(self, candidates, classifications):
        return {c["id"]: cls for c, cls in zip(candidates, classifications)}

    def test_dob_label_value_pair(self):
        cands = [
            _make_label("L1", "3. DOB:", 200, 200, 80),
            _make_value("V1", "02/26/1970", 300, 200, 130),
        ]
        cls = self._run(cands)
        m = self._by_id(cands, cls)
        self.assertEqual(m["L1"]["classification"], "static")
        self.assertEqual(m["L1"]["canonical_key"], "DOB")
        self.assertEqual(m["V1"]["classification"], "editable")
        self.assertEqual(m["V1"]["canonical_key"], "DOB")
        self.assertEqual(m["V1"]["paired_with"], "L1")

    def test_height_pair(self):
        cands = [
            _make_label("L1", "16. Hgt:", 200, 250, 80),
            _make_value("V1", "5'-05\"", 290, 250, 80),
        ]
        cls = self._run(cands)
        m = self._by_id(cands, cls)
        self.assertEqual(m["V1"]["canonical_key"], "HGT")
        self.assertEqual(m["V1"]["classification"], "editable")
        self.assertEqual(m["V1"]["paired_with"], "L1")

    def test_sex_pair(self):
        cands = [
            _make_label("L1", "15. Sex:", 200, 280, 70),
            _make_value("V1", "F", 280, 280, 30),
        ]
        cls = self._run(cands)
        m = self._by_id(cands, cls)
        self.assertEqual(m["V1"]["canonical_key"], "SEX")
        self.assertEqual(m["V1"]["classification"], "editable")

    def test_eye_pair(self):
        cands = [
            _make_label("L1", "18. Eyes:", 200, 310, 90),
            _make_value("V1", "BRO", 300, 310, 50),
        ]
        cls = self._run(cands)
        m = self._by_id(cands, cls)
        self.assertEqual(m["V1"]["canonical_key"], "EYE")

    def test_class_pair(self):
        cands = [
            _make_label("L1", "9. Class:", 200, 340, 90),
            _make_value("V1", "C", 300, 340, 30),
        ]
        cls = self._run(cands)
        m = self._by_id(cands, cls)
        self.assertEqual(m["V1"]["canonical_key"], "CLASS")
        self.assertEqual(m["V1"]["classification"], "editable")

    def test_numbered_only_label_pairs_with_name(self):
        cands = [
            _make_label("L1", "1.", 200, 100, 30),
            _make_value("V1", "thomas", 240, 100, 100),
            _make_label("L2", "2.", 200, 130, 30),
            _make_value("V2", "kathy", 240, 130, 100),
        ]
        cls = self._run(cands)
        m = self._by_id(cands, cls)
        self.assertEqual(m["V1"]["canonical_key"], "LN")
        self.assertEqual(m["V2"]["canonical_key"], "FN")

    def test_address_long_line(self):
        cands = [
            _make_label("L1", "8.", 200, 380, 30),
            _make_value("V1", "821 N Martin Luther King Dr Liberty, TX 77575", 240, 380, 460),
        ]
        cls = self._run(cands)
        m = self._by_id(cands, cls)
        self.assertEqual(m["V1"]["canonical_key"], "ADDR1")
        self.assertEqual(m["V1"]["classification"], "editable")

    def test_dd_is_not_signature(self):
        cands = [
            _make_label("L1", "5. DD:", 200, 410, 70),
            _make_value("V1", "35838232126640572484", 280, 410, 280),
        ]
        cls = self._run(cands)
        m = self._by_id(cands, cls)
        self.assertEqual(m["V1"]["canonical_key"], "DD")
        self.assertEqual(m["V1"]["classification"], "editable")
        self.assertNotEqual(m["V1"]["canonical_key"], "SIGNATURE_TEXT")

    def test_pdf417_smart_object(self):
        cand = {
            "id": "S1",
            "kind": "SmartObjectLayer",
            "layer_name": "PDF417_BarcodePlaceholder",
            "text_preview": "",
            "bbox": {"x": 10, "y": 10, "w": 400, "h": 200},
            "side": "back",
            "layer_path": ["Root", "Back Side", "Barcode", "PDF417_BarcodePlaceholder"],
        }
        cls = self._run([cand])
        self.assertEqual(cls[0]["classification"], "editable")
        self.assertEqual(cls[0]["canonical_key"], "BARCODE_PDF417")


if __name__ == "__main__":
    unittest.main()
