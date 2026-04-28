from __future__ import annotations

import argparse
import json
from pathlib import Path

from dl_generator.psd_scanner import scan_psd_master


def main() -> None:
    parser = argparse.ArgumentParser(description="Scan a master PSD into flat background + engine JSON.")
    parser.add_argument("psd", type=Path, help="Path to master .psd")
    parser.add_argument("--out-dir", type=Path, required=True, help="Output directory for assets + JSON")
    parser.add_argument("--state", required=True, help="Two-letter state code for filenames")
    parser.add_argument(
        "--side",
        choices=["front", "back", "auto", "both"],
        default="auto",
        help="Which card side to export. 'both' exports front and back scan JSON/images.",
    )
    parser.add_argument("--front-layer-name", help="Optional exact top-level layer/group name for front side.")
    parser.add_argument("--back-layer-name", help="Optional exact top-level layer/group name for back side.")
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    sides = ["front", "back"] if args.side == "both" else [args.side]
    results = []
    for side in sides:
        result = scan_psd_master(
            args.psd,
            args.out_dir,
            args.state.upper(),
            side=side,
            front_layer_name=args.front_layer_name,
            back_layer_name=args.back_layer_name,
        )
        (args.out_dir / f"{args.state.lower()}_{side}_scan.json").write_text(
            json.dumps(result, indent=2),
            encoding="utf-8",
        )
        results.append({"side": side, "background": result["background"], "scan_json": f"{args.state.lower()}_{side}_scan.json"})
    print(json.dumps({"ok": True, "wrote": str(args.out_dir), "results": results}, indent=2))


if __name__ == "__main__":
    main()
