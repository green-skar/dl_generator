import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from dl_generator.config import load_states
from dl_generator.renderer import render_state_card


class GoldenRenderTests(unittest.TestCase):
    def test_render_produces_non_blank(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            front = Image.new("RGB", (120, 80), (200, 210, 220))
            back = Image.new("RGB", (120, 80), (30, 40, 50))
            front.save(root / "f.png")
            back.save(root / "b.png")
            font_rel = "f.ttf"
            # No real font: renderer falls back to default bitmap font.
            (root / "f.ttf").write_bytes(b"")

            data = {
                "XX": {
                    "schema_version": 2,
                    "font": font_rel,
                    "sides": {
                        "front": {
                            "background": "f.png",
                            "fields": {"T": {"x": 5, "y": 5, "font_size": 12}},
                            "portraits": {},
                            "barcodes": [],
                        },
                        "back": {
                            "background": "b.png",
                            "fields": {},
                            "portraits": {},
                            "barcodes": [],
                        },
                    },
                }
            }
            sp = root / "states.json"
            sp.write_text(json.dumps(data), encoding="utf-8")
            profile = load_states(sp)["XX"]
            out = render_state_card(root, profile, {"T": "Hi"}, barcode_payload={})
            extrema_f = out["front"].convert("L").getextrema()
            extrema_b = out["back"].convert("L").getextrema()
            self.assertNotEqual(extrema_f, (255, 255))
            self.assertNotEqual(extrema_b, (255, 255))
            # Toggle path smoke: dynamic base images passed in.
            dyn = {
                "front": Image.new("RGBA", (120, 80), (10, 10, 10, 255)),
                "back": Image.new("RGBA", (120, 80), (20, 20, 20, 255)),
            }
            out2 = render_state_card(root, profile, {"T": "Yo"}, barcode_payload={}, base_images=dyn)
            self.assertEqual(out2["front"].size, (120, 80))


if __name__ == "__main__":
    unittest.main()
