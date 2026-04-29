import unittest

from dl_generator.field_classifier import classify_candidate, load_field_dictionary


class FieldClassifierTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dictionary = load_field_dictionary("data/dl_field_dictionary.json")

    def test_al_label_value_is_editable(self):
        cand = {
            "kind": "TypeLayer",
            "layer_name": "DOB text",
            "text_preview": "D.O.B. 05-04-1929",
            "bbox": {"x": 10, "y": 10, "w": 140, "h": 20},
            "side": "front",
        }
        out = classify_candidate(cand, state_code="AL", dictionary=self.dictionary)
        self.assertEqual(out["classification"], "editable")
        self.assertEqual(out["canonical_key"], "DOB")

    def test_tx_dln_label_variant(self):
        cand = {
            "kind": "TypeLayer",
            "layer_name": "DL#",
            "text_preview": "DL# 12345678",
            "bbox": {"x": 10, "y": 10, "w": 170, "h": 22},
            "side": "front",
        }
        out = classify_candidate(cand, state_code="TX", dictionary=self.dictionary)
        self.assertEqual(out["classification"], "editable")
        self.assertEqual(out["canonical_key"], "DLN")

    def test_microprint_is_static(self):
        cand = {
            "kind": "TypeLayer",
            "layer_name": "micro",
            "text_preview": "OFALABAMASTATEOFALABAMASTATEOFALABAMASTATEOFALABAMA",
            "bbox": {"x": 0, "y": 0, "w": 500, "h": 7},
            "side": "back",
        }
        out = classify_candidate(cand, state_code="AL", dictionary=self.dictionary)
        self.assertEqual(out["classification"], "static")

    def test_toggleable_heart(self):
        cand = {
            "kind": "PixelLayer",
            "layer_name": "Heart donor",
            "text_preview": "",
            "bbox": {"x": 0, "y": 0, "w": 30, "h": 30},
            "side": "front",
        }
        out = classify_candidate(cand, state_code="AL", dictionary=self.dictionary)
        self.assertEqual(out["classification"], "toggleable")


if __name__ == "__main__":
    unittest.main()
