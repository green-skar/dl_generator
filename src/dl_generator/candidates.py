from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List

from psd_tools import PSDImage


def _slug_key(name: str, used: set[str]) -> str:
    base = re.sub(r"[^a-zA-Z0-9]+", "_", (name or "FIELD").strip()).strip("_").upper() or "FIELD"
    base = base[:48]
    key = base
    n = 2
    while key in used:
        key = f"{base}_{n}"
        n += 1
    used.add(key)
    return key


def _infer_side_from_ancestors(layer: Any) -> str:
    names: List[str] = []
    cur: Any = layer
    while cur is not None:
        nm = str(getattr(cur, "name", "") or "")
        if nm:
            names.append(nm)
        cur = getattr(cur, "parent", None)
    blob = " ".join(names).lower()
    if any(k in blob for k in ("back", "reverse", "reverce", "rear", "verso")):
        return "back"
    if any(k in blob for k in ("front", "face", "obverse")):
        return "front"
    return "front"


def _text_preview(layer: Any, max_len: int = 120) -> str:
    try:
        t = layer.text  # psd-tools TypeLayer
        if t:
            return str(t)[:max_len]
    except Exception:
        pass
    return ""


def extract_template_candidates_from_psd(psd: PSDImage) -> Dict[str, Any]:
    """
    Identify editable Type layers and Smart Object portrait placeholders for form/profile building.
    """
    used_keys: set[str] = set()
    text_layers: List[Dict[str, Any]] = []
    smart_objects: List[Dict[str, Any]] = []

    for layer in psd.descendants():
        kind = type(layer).__name__
        bbox = getattr(layer, "bbox", None)
        if bbox is None:
            continue
        left, top, right, bottom = bbox
        w, h = int(right - left), int(bottom - top)
        if w <= 0 or h <= 0:
            continue

        if kind == "TypeLayer":
            name = str(getattr(layer, "name", "") or "")
            key = _slug_key(name, used_keys)
            engine = getattr(layer, "engine_dict", None) or {}
            text_layers.append(
                {
                    "layer_name": name,
                    "suggested_field_key": key,
                    "side": _infer_side_from_ancestors(layer),
                    "bbox": {"x": int(left), "y": int(top), "w": w, "h": h},
                    "visible": bool(getattr(layer, "visible", True)),
                    "text_preview": _text_preview(layer),
                    "engine_dict": engine if isinstance(engine, dict) else {},
                }
            )
        elif kind == "SmartObjectLayer":
            name = str(getattr(layer, "name", "") or "")
            key = _slug_key(f"PHOTO_{name}", used_keys)
            smart_objects.append(
                {
                    "layer_name": name,
                    "suggested_portrait_key": key,
                    "side": _infer_side_from_ancestors(layer),
                    "bbox": {"x": int(left), "y": int(top), "w": w, "h": h},
                    "visible": bool(getattr(layer, "visible", True)),
                }
            )

    return {
        "text_layers": text_layers,
        "smart_objects": smart_objects,
        "notes": "Map suggested_field_key into states.json sides[].fields; portrait keys into sides[].portraits.",
    }


def extract_template_candidates(psd_path: Path) -> Dict[str, Any]:
    psd = PSDImage.open(psd_path)
    return extract_template_candidates_from_psd(psd)


def draft_profile_from_candidates(
    state_code: str,
    candidates: Dict[str, Any],
    *,
    default_font: str = "Fonts/OCR-B.ttf",
    front_background: str,
    back_background: str,
) -> Dict[str, Any]:
    """Build a starter v2 profile JSON from scan candidates (requires backgrounds exist in assets)."""
    fields_front: Dict[str, Any] = {}
    fields_back: Dict[str, Any] = {}
    portraits_front: Dict[str, Any] = {}
    portraits_back: Dict[str, Any] = {}

    for row in candidates.get("text_layers", []):
        side = row.get("side", "front")
        key = row["suggested_field_key"]
        bb = row["bbox"]
        spec = {
            "x": bb["x"],
            "y": bb["y"],
            "font_size": 18,
            "tracking": 0,
            "anti_alias": True,
        }
        if side == "back":
            fields_back[key] = spec
        else:
            fields_front[key] = spec

    for row in candidates.get("smart_objects", []):
        side = row.get("side", "front")
        key = row["suggested_portrait_key"]
        bb = row["bbox"]
        spec = {
            "x": bb["x"],
            "y": bb["y"],
            "width": bb["w"],
            "height": bb["h"],
            "opacity": 1.0,
            "ghost": False,
        }
        if side == "back":
            portraits_back[key] = spec
        else:
            portraits_front[key] = spec

    return {
        state_code.upper(): {
            "schema_version": 2,
            "font": default_font,
            "sides": {
                "front": {
                    "background": front_background,
                    "fields": fields_front,
                    "portraits": portraits_front,
                    "barcodes": [
                        {
                            "id": "PDF417",
                            "symbology": "pdf417",
                            "source": "generate",
                            "x": 100,
                            "y": 400,
                            "width": 300,
                            "height": 100,
                            "field_key": "PDF417",
                        },
                        {
                            "id": "CODE128",
                            "symbology": "code128",
                            "source": "generate",
                            "x": 100,
                            "y": 520,
                            "width": 280,
                            "height": 80,
                            "field_key": "CODE128",
                        },
                    ],
                },
                "back": {
                    "background": back_background,
                    "fields": fields_back,
                    "portraits": portraits_back,
                    "barcodes": [],
                },
            },
        }
    }
