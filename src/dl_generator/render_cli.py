from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict

from PIL import Image

from dl_generator.config import load_states
from dl_generator.renderer import render_state_card


def _read_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Render front/back card images from state profile + payload JSON.")
    parser.add_argument("--states", type=Path, required=True, help="Path to states JSON profile file")
    parser.add_argument("--state", required=True, help="State code (e.g. AL)")
    parser.add_argument("--assets-root", type=Path, required=True, help="Root folder containing backgrounds, fonts, masks")
    parser.add_argument("--payload", type=Path, required=True, help="Input JSON with text fields")
    parser.add_argument("--out-dir", type=Path, required=True, help="Output directory for rendered images")
    parser.add_argument("--portrait", type=Path, help="Optional portrait path")
    parser.add_argument("--barcode-payload", type=Path, help="Optional barcode payload JSON for PDF417 generate slots")
    parser.add_argument(
        "--pdf417-image",
        type=Path,
        help="Optional PNG/JPG to paste for barcode slot id PDF417 (when profile uses source=upload)",
    )
    parser.add_argument(
        "--code128-image",
        type=Path,
        help="Optional PNG/JPG to paste for barcode slot id CODE128 (when profile uses source=upload)",
    )
    args = parser.parse_args()

    states = load_states(args.states)
    code = args.state.upper()
    if code not in states:
        raise ValueError(f"State '{code}' not found in {args.states}")

    payload = _read_json(args.payload)
    barcode_payload = _read_json(args.barcode_payload) if args.barcode_payload else payload

    profile = states[code]
    barcode_images: Dict[str, Image.Image] = {}
    if args.pdf417_image:
        barcode_images["PDF417"] = Image.open(args.pdf417_image).convert("RGBA")
    if args.code128_image:
        barcode_images["CODE128"] = Image.open(args.code128_image).convert("RGBA")

    # Legacy convenience: if profile expects generated PDF417 but no slot images, still generate one image for all pdf417 generate slots via renderer loop; upload dict can be empty.

    rendered = render_state_card(
        assets_root=args.assets_root,
        profile=profile,
        values={k: str(v) for k, v in payload.items()},
        portrait_path=args.portrait,
        barcode_images=barcode_images or None,
        barcode_payload=barcode_payload,
    )

    args.out_dir.mkdir(parents=True, exist_ok=True)
    out_front = args.out_dir / f"{code.lower()}_front_render.png"
    out_back = args.out_dir / f"{code.lower()}_back_render.png"
    rendered["front"].save(out_front)
    rendered["back"].save(out_back)

    print(
        json.dumps(
            {
                "ok": True,
                "state": code,
                "wrote": [str(out_front), str(out_back)],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
