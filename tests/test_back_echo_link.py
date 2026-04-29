import unittest

from dl_generator.field_classifier import (
    classify_pipeline,
    default_dictionary_path,
    default_zones_path,
    load_field_dictionary,
    load_zones,
)


def _label(cid, text, x, y, w, side="front", group="Dont touch"):
    return {
        "id": cid,
        "kind": "TypeLayer",
        "layer_name": text,
        "text_preview": text,
        "bbox": {"x": x, "y": y, "w": w, "h": 20},
        "side": side,
        "layer_path": ["Root", side.capitalize() + " Side", group, text],
        "visible": True,
    }


def _value(cid, text, x, y, w, side="front", group="Data"):
    return {
        "id": cid,
        "kind": "TypeLayer",
        "layer_name": text,
        "text_preview": text,
        "bbox": {"x": x, "y": y, "w": w, "h": 22},
        "side": side,
        "layer_path": ["Root", side.capitalize() + " Side", group, text],
        "visible": True,
    }


def _back_inline(cid, text, x=400, y=400, w=300, group="Texts"):
    return {
        "id": cid,
        "kind": "TypeLayer",
        "layer_name": text,
        "text_preview": text,
        "bbox": {"x": x, "y": y, "w": w, "h": 22},
        "side": "back",
        "layer_path": ["Root", "Reverse Side", group, text],
        "visible": True,
    }


class BackEchoLinkageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dictionary = load_field_dictionary(default_dictionary_path())
        cls.zones = load_zones(default_zones_path())

    def _run(self, cands, state="TX"):
        return classify_pipeline(
            cands,
            state_code=state,
            dictionary=self.dictionary,
            zones=self.zones,
        )

    def test_tx_back_dob_links_to_front(self):
        cands = [
            _label("L1", "3. DOB:", 200, 200, 80),
            _value("V1", "02/26/1970", 290, 200, 130),
            _back_inline("B1", "DOB: 02/26/1970"),
        ]
        cls = self._run(cands)
        m = {c["id"]: x for c, x in zip(cands, cls)}
        self.assertEqual(m["V1"]["canonical_key"], "DOB")
        self.assertEqual(m["B1"]["canonical_key"], "DOB")
        self.assertEqual(m["B1"]["classification"], "editable")
        self.assertEqual(m["B1"]["linked_to_canonical"], "DOB")
        self.assertEqual(m["B1"]["inline_prefix"], "DOB:")

    def test_al_back_class_links_to_front(self):
        cands = [
            _label("L1", "9. Class:", 200, 340, 90),
            _value("V1", "D", 300, 340, 30),
            _back_inline("B1", "CLASS: D-Regular Operators License"),
        ]
        cls = self._run(cands, state="AL")
        m = {c["id"]: x for c, x in zip(cands, cls)}
        self.assertEqual(m["V1"]["canonical_key"], "CLASS")
        self.assertEqual(m["B1"]["canonical_key"], "CLASS")
        self.assertEqual(m["B1"]["linked_to_canonical"], "CLASS")
        self.assertEqual(m["B1"]["inline_prefix"], "CLASS:")


if __name__ == "__main__":
    unittest.main()
