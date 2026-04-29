import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

import dl_generator.web_app as web_app

try:
    from fastapi.testclient import TestClient
except Exception:  # pragma: no cover
    TestClient = None  # type: ignore


class ReviewFlowTests(unittest.TestCase):
    def test_review_to_render_flow(self):
        if TestClient is None:
            self.skipTest("fastapi testclient/httpx not installed")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            states = {
                "AL": {
                    "schema_version": 2,
                    "font": "f.ttf",
                    "sides": {
                        "front": {
                            "background": "unused_front.png",
                            "fields": {"FN": {"x": 10, "y": 10, "font_size": 16}},
                            "portraits": {},
                            "barcodes": [],
                        },
                        "back": {
                            "background": "unused_back.png",
                            "fields": {},
                            "portraits": {},
                            "barcodes": [],
                        },
                    },
                }
            }
            (root / "states.json").write_text(json.dumps(states), encoding="utf-8")
            (root / "f.ttf").write_bytes(b"")
            (root / "template.psd").write_bytes(b"psd")

            sid = "sess_test"
            web_app.SESSIONS[sid] = web_app.SessionData(
                session_id=sid,
                workdir=root,
                state_code="AL",
                candidates={
                    "candidates": [
                        {
                            "id": "cand_1",
                            "kind": "TypeLayer",
                            "layer_name": "First Name",
                            "suggested_field_key": "FN",
                            "side": "front",
                            "bbox": {"x": 10, "y": 10, "w": 100, "h": 20},
                            "visible": True,
                            "text_preview": "AUDREY",
                            "layer_path": ["Front Side", "Edit", "First Name"],
                            "classification": {
                                "classification": "editable",
                                "canonical_key": "FN",
                                "label": "First Name",
                                "placeholder": "AUDREY",
                                "confidence": 0.9,
                                "reason": "fixture",
                                "group_id": None,
                            },
                        }
                    ]
                },
            )

            old_compose = web_app._compose_with_toggles
            web_app._compose_with_toggles = lambda *args, **kwargs: Image.new("RGBA", (180, 100), (220, 220, 220, 255))
            try:
                client = TestClient(web_app.app)
                r1 = client.get(f"/review/{sid}")
                self.assertEqual(r1.status_code, 200)

                payload = {
                    "items": [
                        {
                            "id": "cand_1",
                            "classification": "editable",
                            "canonical_key": "FN",
                            "label": "First Name",
                            "placeholder": "AUDREY",
                        }
                    ]
                }
                r2 = client.post(f"/api/session/{sid}/classification", data={"classification_json": json.dumps(payload)})
                self.assertEqual(r2.status_code, 200)
                self.assertTrue(r2.json().get("ok"))

                r3 = client.get(f"/app/{sid}")
                self.assertEqual(r3.status_code, 200)

                r4 = client.post(
                    f"/api/session/{sid}/render",
                    data={"fields_json": json.dumps({"FN": "JANE"}), "barcode_payload_json": "{}", "toggles_json": "{}"},
                )
                self.assertEqual(r4.status_code, 200)
                body = r4.json()
                self.assertTrue(body.get("ok"))
            finally:
                web_app._compose_with_toggles = old_compose
                web_app.SESSIONS.pop(sid, None)


if __name__ == "__main__":
    unittest.main()
