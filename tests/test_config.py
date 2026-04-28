import json
import tempfile
import unittest
from pathlib import Path

from dl_generator.config import load_states, validate_states


class ConfigTests(unittest.TestCase):
    def test_load_v2_schema(self) -> None:
        data = {
            "AL": {
                "schema_version": 2,
                "font": "Fonts/OCR-B.ttf",
                "sides": {
                    "front": {
                        "background": "al_front.png",
                        "fields": {"FN": {"x": 10, "y": 20}},
                        "portraits": {},
                    },
                    "back": {
                        "background": "al_back.png",
                        "fields": {},
                        "portraits": {},
                    },
                },
            }
        }
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "states.json"
            p.write_text(json.dumps(data), encoding="utf-8")
            states = load_states(p)
            self.assertIn("AL", states)
            self.assertEqual(states["AL"].backgrounds["front"], "al_front.png")
            self.assertEqual(len(states["AL"].barcodes), 0)

    def test_legacy_single_barcode_maps_to_slot(self) -> None:
        data = {
            "AL": {
                "schema_version": 2,
                "font": "Fonts/OCR-B.ttf",
                "sides": {
                    "front": {
                        "background": "al_front.png",
                        "barcode": {"x": 1, "y": 2, "width": 10, "height": 10, "field_key": "PDF417"},
                        "fields": {},
                        "portraits": {},
                    },
                    "back": {
                        "background": "al_back.png",
                        "fields": {},
                        "portraits": {},
                    },
                },
            }
        }
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "states.json"
            p.write_text(json.dumps(data), encoding="utf-8")
            states = load_states(p)
            ids = [b.id for b in states["AL"].barcodes]
            self.assertIn("PDF417", ids)

    def test_validate_fails_missing_back(self) -> None:
        data = {
            "AL": {
                "schema_version": 2,
                "font": "Fonts/OCR-B.ttf",
                "sides": {
                    "front": {
                        "background": "al_front.png",
                        "fields": {},
                        "portraits": {},
                    }
                },
            }
        }
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "states.json"
            p.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(ValueError):
                validate_states(p)


if __name__ == "__main__":
    unittest.main()
