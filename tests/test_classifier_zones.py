import unittest

from dl_generator.field_classifier import (
    classify_pipeline,
    default_dictionary_path,
    default_zones_path,
    load_field_dictionary,
    load_zones,
)


# Reference card pixel size used to derive normalized coordinates.
W = 1000
H = 600


def _cand(cid, text, *, x, y, w=120, h=22, side="front", group="UnknownGroup"):
    return {
        "id": cid,
        "kind": "TypeLayer",
        "layer_name": text,
        "text_preview": text,
        "bbox": {"x": x, "y": y, "w": w, "h": h},
        "side": side,
        "layer_path": ["Root", "Front Side", group, text],
        "visible": True,
    }


class ZoneInferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dictionary = load_field_dictionary(default_dictionary_path())
        cls.zones = load_zones(default_zones_path())
        cls.side_dim = {"front": (W, H), "back": (W, H)}

    def _run(self, cands, state="AL"):
        return classify_pipeline(
            cands,
            state_code=state,
            dictionary=self.dictionary,
            zones=self.zones,
            side_dimensions=self.side_dim,
        )

    def test_unlabeled_lastname_in_lastname_zone(self):
        # AAMVA LN zone roughly (0.33, 0.22, 0.62, 0.06) -> (330..950, 132..168) px.
        cands = [_cand("c1", "HEPBURN", x=380, y=140, w=200, h=22)]
        cls = self._run(cands)
        self.assertEqual(cls[0]["canonical_key"], "LN")
        self.assertEqual(cls[0]["classification"], "editable")

    def test_unlabeled_dob_in_dob_zone(self):
        # AAMVA DOB zone roughly (0.33, 0.48, 0.22, 0.06) -> (330..550, 288..324) px.
        cands = [_cand("c1", "10/05/2002", x=350, y=295, w=170, h=22)]
        cls = self._run(cands)
        self.assertEqual(cls[0]["canonical_key"], "DOB")

    def test_unlabeled_height_in_height_zone(self):
        # HGT zone (0.42, 0.70, 0.11, 0.06) -> (420..530, 420..456) px.
        cands = [_cand("c1", "5-07", x=440, y=425, w=80, h=22)]
        cls = self._run(cands)
        self.assertEqual(cls[0]["canonical_key"], "HGT")

    def test_unlabeled_eye_in_eye_zone(self):
        # EYE zone (0.66, 0.70, 0.11, 0.06) -> (660..770, 420..456) px.
        cands = [_cand("c1", "BRO", x=680, y=425, w=60, h=22)]
        cls = self._run(cands)
        self.assertEqual(cls[0]["canonical_key"], "EYE")

    def test_unlabeled_sex_in_sex_zone(self):
        # SEX zone (0.33, 0.70, 0.08, 0.06) -> (330..410, 420..456) px.
        cands = [_cand("c1", "M", x=350, y=425, w=30, h=22)]
        cls = self._run(cands)
        self.assertEqual(cls[0]["canonical_key"], "SEX")


if __name__ == "__main__":
    unittest.main()
