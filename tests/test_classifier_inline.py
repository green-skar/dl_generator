import unittest

from dl_generator.field_classifier import (
    classify_pipeline,
    default_dictionary_path,
    default_zones_path,
    load_field_dictionary,
    load_zones,
)


def _cand(cid, text, x=400, y=400, w=300, h=22, side="back", group="Texts"):
    return {
        "id": cid,
        "kind": "TypeLayer",
        "layer_name": text,
        "text_preview": text,
        "bbox": {"x": x, "y": y, "w": w, "h": h},
        "side": side,
        "layer_path": ["Root", "Reverse Side", group, text],
        "visible": True,
    }


class InlineSplitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dictionary = load_field_dictionary(default_dictionary_path())
        cls.zones = load_zones(default_zones_path())

    def _run(self, cands, state="TX"):
        return classify_pipeline(
            cands, state_code=state, dictionary=self.dictionary, zones=self.zones
        )

    def test_rest_inline_split(self):
        cands = [_cand("c1", "REST: NONE")]
        cls = self._run(cands)
        self.assertEqual(cls[0]["classification"], "editable")
        self.assertEqual(cls[0]["canonical_key"], "REST")
        self.assertEqual(cls[0]["inline_prefix"], "REST:")
        self.assertEqual(cls[0]["inline_value"], "NONE")

    def test_class_inline_split(self):
        cands = [_cand("c1", "CLASS: D-Single or comb veh < 26,001 lbs.")]
        cls = self._run(cands)
        self.assertEqual(cls[0]["classification"], "editable")
        self.assertEqual(cls[0]["canonical_key"], "CLASS")
        self.assertEqual(cls[0]["inline_prefix"], "CLASS:")
        self.assertTrue(cls[0]["inline_value"].startswith("D-Single"))

    def test_directive_to_physician_is_static(self):
        cands = [
            _cand(
                "c1",
                "Directive to Physician has been files at Tel #",
                x=10,
                y=400,
                w=600,
                h=14,
            )
        ]
        cls = self._run(cands)
        self.assertEqual(cls[0]["classification"], "static")

    def test_endorsement_inline_split(self):
        cands = [_cand("c1", "END: NONE")]
        cls = self._run(cands)
        self.assertEqual(cls[0]["canonical_key"], "END")
        self.assertEqual(cls[0]["inline_prefix"], "END:")


if __name__ == "__main__":
    unittest.main()
