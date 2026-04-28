from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Literal, Mapping, Optional


@dataclass
class FieldSpec:
    side: str
    x: int
    y: int
    key: str
    case: Optional[str] = None
    tracking: float = 0.0
    anti_alias: bool = True
    font_size: Optional[float] = None
    leading: Optional[float] = None
    max_width: Optional[int] = None


@dataclass
class SmartObjectSpec:
    side: str
    x: int
    y: int
    width: int
    height: int
    key: str
    mask: Optional[str] = None
    opacity: float = 1.0
    ghost: bool = False
    grayscale: bool = True


Symbology = Literal["pdf417", "code128"]
BarcodeSource = Literal["generate", "upload"]


@dataclass
class BarcodeSlotSpec:
    id: str
    side: str
    x: int
    y: int
    width: int
    height: int
    symbology: Symbology = "pdf417"
    source: BarcodeSource = "upload"
    """generate: build from payload; upload: use provided image keyed by slot id."""
    field_key: Optional[str] = None
    """For code128 generate: payload key containing the raw string."""


@dataclass
class StateProfile:
    schema_version: int
    code: str
    backgrounds: Dict[str, str]
    font: str
    fields: Dict[str, FieldSpec]
    portraits: Dict[str, SmartObjectSpec]
    barcodes: List[BarcodeSlotSpec]


def _field_from_dict(key: str, side: str, d: Mapping[str, Any]) -> FieldSpec:
    return FieldSpec(
        side=side,
        key=key,
        x=int(d["x"]),
        y=int(d["y"]),
        case=d.get("case"),
        tracking=float(d.get("tracking", 0)),
        anti_alias=bool(d.get("anti_alias", True)),
        font_size=(float(d["font_size"]) if d.get("font_size") is not None else None),
        leading=(float(d["leading"]) if d.get("leading") is not None else None),
        max_width=(int(d["max_width"]) if d.get("max_width") is not None else None),
    )


def _smart_from_dict(key: str, side: str, d: Mapping[str, Any]) -> SmartObjectSpec:
    return SmartObjectSpec(
        side=side,
        key=key,
        x=int(d["x"]),
        y=int(d["y"]),
        width=int(d["width"]),
        height=int(d["height"]),
        mask=d.get("mask"),
        opacity=float(d.get("opacity", 1.0)),
        ghost=bool(d.get("ghost", False)),
        grayscale=bool(d.get("grayscale", True)),
    )


def _barcode_slot_from_dict(side: str, d: Mapping[str, Any]) -> BarcodeSlotSpec:
    sym = str(d.get("symbology", "pdf417")).lower()
    if sym not in ("pdf417", "code128"):
        raise ValueError(f"Invalid symbology '{sym}'")
    src = str(d.get("source", "upload")).lower()
    if src not in ("generate", "upload"):
        raise ValueError(f"Invalid barcode source '{src}'")
    return BarcodeSlotSpec(
        id=str(d.get("id", "BARCODE")),
        side=side,
        x=int(d["x"]),
        y=int(d["y"]),
        width=int(d["width"]),
        height=int(d["height"]),
        symbology=sym,  # type: ignore[arg-type]
        source=src,  # type: ignore[arg-type]
        field_key=d.get("field_key"),
    )


def _legacy_barcode_to_slot(side: str, d: Mapping[str, Any]) -> BarcodeSlotSpec:
    return BarcodeSlotSpec(
        id="PDF417",
        side=side,
        x=int(d["x"]),
        y=int(d["y"]),
        width=int(d["width"]),
        height=int(d["height"]),
        symbology="pdf417",
        source="generate",
        field_key=str(d.get("field_key", "PDF417")),
    )


def _normalize_legacy_profile(code: str, blob: Mapping[str, Any]) -> Mapping[str, Any]:
    """Allow v1 profile format while promoting to v2 shape."""
    if "sides" in blob:
        return blob
    background = str(blob["background"])
    return {
        "schema_version": 2,
        "font": blob["font"],
        "sides": {
            "front": {
                "background": background,
                "fields": blob.get("fields", {}),
                "portraits": blob.get("portraits", {}),
            },
            "back": {
                "background": background,
                "fields": {},
                "portraits": {},
            },
        },
    }


def load_states(path: str | Path, *, strict: bool = True) -> Dict[str, StateProfile]:
    raw = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    out: Dict[str, StateProfile] = {}
    for code, blob in raw.items():
        normalized = _normalize_legacy_profile(code, blob)
        sides = normalized.get("sides", {})
        backgrounds: Dict[str, str] = {}
        fields: Dict[str, FieldSpec] = {}
        portraits: Dict[str, SmartObjectSpec] = {}
        barcodes: List[BarcodeSlotSpec] = []
        for side, section in sides.items():
            if side not in ("front", "back"):
                if strict:
                    raise ValueError(f"{code}: invalid side '{side}'")
                continue
            backgrounds[side] = str(section["background"])
            for key, spec in section.get("fields", {}).items():
                fields[f"{side}:{key}"] = _field_from_dict(key, side, spec)
            for key, spec in section.get("portraits", {}).items():
                portraits[f"{side}:{key}"] = _smart_from_dict(key, side, spec)
            for b in section.get("barcodes", []) or []:
                barcodes.append(_barcode_slot_from_dict(side, b))
            if section.get("barcode"):
                barcodes.append(_legacy_barcode_to_slot(side, section["barcode"]))

        if strict:
            if "front" not in backgrounds or "back" not in backgrounds:
                raise ValueError(f"{code}: both front and back backgrounds are required")
            if "font" not in normalized:
                raise ValueError(f"{code}: font is required")

        out[code] = StateProfile(
            schema_version=int(normalized.get("schema_version", 2)),
            code=code,
            backgrounds=backgrounds,
            font=str(normalized["font"]),
            fields=fields,
            portraits=portraits,
            barcodes=barcodes,
        )
    return out


def validate_states(path: str | Path) -> None:
    load_states(path, strict=True)
