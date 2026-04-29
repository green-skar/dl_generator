from __future__ import annotations

import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Tuple

from psd_tools import PSDImage

from dl_generator.field_classifier import (
    FieldDictionary,
    classify_pipeline,
    default_dictionary_path,
    default_zones_path,
    load_field_dictionary,
    load_zones,
)


_NUMBERED_PREFIX_RE = re.compile(r"^\s*\d+[a-z]?\.?\s+")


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


def _text_preview(layer: Any, max_len: int = 200) -> str:
    try:
        t = layer.text  # psd-tools TypeLayer
        if t:
            return str(t)[:max_len]
    except Exception:
        pass
    return ""


def _layer_path(layer: Any) -> List[str]:
    parts: List[str] = []
    cur: Any = layer
    while cur is not None:
        nm = str(getattr(cur, "name", "") or "")
        if nm:
            parts.append(nm)
        cur = getattr(cur, "parent", None)
    parts.reverse()
    return parts


def _looks_label_like(text: str, dictionary: FieldDictionary) -> bool:
    t = (text or "").strip()
    if not t:
        return False
    if t.endswith(":"):
        return True
    if _NUMBERED_PREFIX_RE.match(t):
        return True
    norm = re.sub(r"\s+", " ", t.lower())
    if norm in dictionary.label_aliases:
        return True
    if norm in dictionary.label_only_tokens:
        return True
    return False


def _looks_value_like(text: str, dictionary: FieldDictionary) -> bool:
    t = (text or "").strip()
    if not t:
        return False
    for rx in dictionary.value_patterns.values():
        try:
            if re.fullmatch(rx, t, re.IGNORECASE):
                return True
        except re.error:
            continue
    for spec in dictionary.canonical_keys.values():
        rx = spec.get("value_regex")
        if rx:
            try:
                if re.fullmatch(rx, t, re.IGNORECASE):
                    return True
            except re.error:
                continue
    return False


def _compute_group_roles(
    type_candidates: List[Dict[str, Any]], dictionary: FieldDictionary
) -> Dict[Tuple[str, ...], str]:
    """For each parent-path group, determine the dominant role of its TypeLayer children.

    Returns a map of (ancestor path tuple) -> "static" | "value".
    Groups with mixed/no signal are omitted so the classifier falls back to
    keyword matching of static_parent_groups / value_parent_groups.
    """
    counters: Dict[Tuple[str, ...], Counter] = defaultdict(Counter)
    for c in type_candidates:
        path = list(c.get("layer_path", []) or [])
        if len(path) <= 1:
            continue
        parent = tuple(path[:-1])
        text = str(c.get("text_preview", "") or "")
        if _looks_label_like(text, dictionary):
            counters[parent]["label"] += 1
        elif _looks_value_like(text, dictionary):
            counters[parent]["value"] += 1
        else:
            counters[parent]["other"] += 1

    roles: Dict[Tuple[str, ...], str] = {}
    for path, ctr in counters.items():
        labels = ctr["label"]
        values = ctr["value"]
        if labels >= 2 and labels >= 2 * max(values, 1):
            roles[path] = "static"
        elif values >= 2 and values >= 2 * max(labels, 1):
            roles[path] = "value"
    return roles


def extract_template_candidates_from_psd(psd: PSDImage) -> Dict[str, Any]:
    """
    Identify editable Type layers and Smart Object portrait placeholders for form/profile building.

    Runs the 6-pass classifier so each candidate has classification metadata
    (paired_with, inline_prefix, linked_to_canonical, etc.) ready for the UI.
    """
    used_keys: set[str] = set()
    candidates: List[Dict[str, Any]] = []
    text_layers: List[Dict[str, Any]] = []
    smart_objects: List[Dict[str, Any]] = []
    dictionary = load_field_dictionary(default_dictionary_path())
    try:
        zones = load_zones(default_zones_path())
    except FileNotFoundError:
        zones = None

    for layer in psd.descendants():
        kind = type(layer).__name__
        bbox = getattr(layer, "bbox", None)
        if bbox is None:
            continue
        left, top, right, bottom = bbox
        w, h = int(right - left), int(bottom - top)
        if w <= 0 or h <= 0:
            continue

        path = _layer_path(layer)
        common = {
            "kind": kind,
            "side": _infer_side_from_ancestors(layer),
            "bbox": {"x": int(left), "y": int(top), "w": w, "h": h},
            "visible": bool(getattr(layer, "visible", True)),
            "engine_dict": {},
            "layer_path": path,
        }

        if kind == "TypeLayer":
            name = str(getattr(layer, "name", "") or "")
            key = _slug_key(name, used_keys)
            engine = getattr(layer, "engine_dict", None) or {}
            candidate = {
                **common,
                "id": f"cand_{len(candidates)+1}",
                "layer_name": name,
                "suggested_field_key": key,
                "text_preview": _text_preview(layer),
                "engine_dict": engine if isinstance(engine, dict) else {},
            }
            text_layers.append(candidate)
            candidates.append(candidate)
        elif kind == "SmartObjectLayer":
            name = str(getattr(layer, "name", "") or "")
            key = _slug_key(f"PHOTO_{name}", used_keys)
            candidate = {
                **common,
                "id": f"cand_{len(candidates)+1}",
                "layer_name": name,
                "suggested_portrait_key": key,
                "text_preview": "",
            }
            smart_objects.append(candidate)
            candidates.append(candidate)
        elif kind in ("ShapeLayer", "PixelLayer"):
            name = str(getattr(layer, "name", "") or "")
            candidate = {
                **common,
                "id": f"cand_{len(candidates)+1}",
                "layer_name": name,
                "text_preview": "",
            }
            candidates.append(candidate)

    # Compute group roles from all type candidates.
    group_roles = _compute_group_roles(text_layers, dictionary)
    for c in candidates:
        path = tuple(c.get("layer_path", []) or [])
        if len(path) > 1:
            parent_path = path[:-1]
            role = group_roles.get(parent_path)
            if role:
                c["group_role"] = role

    signature_boxes = [c["bbox"] for c in candidates if "signature" in str(c.get("layer_name", "")).lower()]

    classifications = classify_pipeline(
        candidates,
        state_code="GEN",
        dictionary=dictionary,
        zones=zones,
        signature_anchor_boxes=signature_boxes,
    )
    for c, cls in zip(candidates, classifications):
        c["classification"] = cls

    grouped: Dict[str, List[str]] = {}
    pairing: Dict[str, str] = {}
    for c in candidates:
        cls = c.get("classification", {}) or {}
        gid = cls.get("group_id")
        if gid:
            grouped.setdefault(str(gid), []).append(c["id"])
        partner = cls.get("paired_with")
        if partner:
            pairing[c["id"]] = partner

    return {
        "candidates": candidates,
        "text_layers": text_layers,
        "smart_objects": smart_objects,
        "groups": grouped,
        "group_roles": {"/".join(k): v for k, v in group_roles.items()},
        "pairing": pairing,
        "notes": (
            "Map suggested_field_key into states.json sides[].fields; portrait keys into "
            "sides[].portraits. classification.paired_with links static labels to their "
            "value siblings; classification.inline_prefix marks inline LABEL: VALUE splits; "
            "classification.linked_to_canonical marks back-side echoes."
        ),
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
        cls = row.get("classification", {}) or {}
        # Skip pure static text in the draft profile so the template doesn't
        # try to overwrite labels.
        if cls.get("classification") == "static":
            continue
        side = row.get("side", "front")
        key = row["suggested_field_key"]
        bb = row["bbox"]
        spec: Dict[str, Any] = {
            "x": bb["x"],
            "y": bb["y"],
            "font_size": 18,
            "tracking": 0,
            "anti_alias": True,
        }
        prefix = cls.get("inline_prefix")
        if prefix:
            spec["inline_prefix"] = prefix
        linked = cls.get("linked_to_canonical")
        if linked:
            spec["linked_to_canonical"] = linked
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
