from __future__ import annotations

import argparse
import json
from pathlib import Path

from dl_generator.config import validate_states


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate state profile JSON schema and required fields.")
    parser.add_argument("states", type=Path, help="Path to states JSON")
    args = parser.parse_args()

    validate_states(args.states)
    print(json.dumps({"ok": True, "validated": str(args.states)}, indent=2))


if __name__ == "__main__":
    main()
