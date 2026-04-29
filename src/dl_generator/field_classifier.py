from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Literal, Mapping, Optional, Sequence, Tuple

ClassificationKind = Literal["editable", "partial", "static", "toggleable", "unknown"]


@dataclass
class FieldDictionary:
    canonical_keys: Dict[str, Any]
    label_aliases: Dict[str, str]
    static_phrases: List[str]
    static_phrase_state_overrides: Dict[str, List[str]]
    value_patterns: Dict[str, str]
    toggleable_icons: Dict[str, List[str]]
    smart_object_patterns: Dict[str, List[str]]
    barcode_smart_object_patterns: Dict[str, List[str]]
    label_only_tokens: List[str]
    state_specific_field_aliases: Dict[str, Dict[str, str]]
    aamva_numbered_aliases: Dict[str, str]
    static_parent_groups: List[str]
    value_parent_groups: List[str]


def load_field_dictionary(path: str | Path) -> FieldDictionary:
    raw = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    return FieldDictionary(
        canonical_keys=raw.get("canonical_keys", {}),
        label_aliases={k.lower(): v for k, v in raw.get("label_aliases", {}).items()},
        static_phrases=[s.lower() for s in raw.get("static_phrases", [])],
        static_phrase_state_overrides={
            k.upper(): [x.lower() for x in v] for k, v in raw.get("static_phrase_state_overrides", {}).items()
        },
        value_patterns=raw.get("value_patterns", {}),
        toggleable_icons={k: [x.lower() for x in v] for k, v in raw.get("toggleable_icons", {}).items()},
        smart_object_patterns={
            k: [x.lower() for x in v] for k, v in raw.get("smart_object_patterns", {}).items()
        },
        barcode_smart_object_patterns={
            k: [x.lower() for x in v] for k, v in raw.get("barcode_smart_object_patterns", {}).items()
        },
        label_only_tokens=[s.lower() for s in raw.get("label_only_tokens", [])],
        state_specific_field_aliases={
            k.upper(): {kk.lower(): vv for kk, vv in v.items()}
            for k, v in raw.get("state_specific_field_aliases", {}).items()
        },
        aamva_numbered_aliases={k.lower(): v for k, v in raw.get("aamva_numbered_aliases", {}).items()},
        static_parent_groups=[s.lower() for s in raw.get("static_parent_groups", [])],
        value_parent_groups=[s.lower() for s in raw.get("value_parent_groups", [])],
    )


def default_dictionary_path() -> Path:
    return Path(__file__).resolve().parents[2] / "data" / "dl_field_dictionary.json"


def default_zones_path() -> Path:
    return Path(__file__).resolve().parents[2] / "data" / "aamva_zones.json"


def load_zones(path: str | Path) -> Dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


# ---------- helpers ----------

_NUMBERED_PREFIX_RE = re.compile(r"^\s*(\d+[a-z]?)\.?\s+")
_NUMBERED_SOLO_RE = re.compile(r"^\s*(\d+[a-z]?)\.?\s*$")
_INLINE_PAIR_RE = re.compile(r"^\s*([A-Za-z][A-Za-z0-9. \-/]{0,40}?)\s*:\s*(\S.*)$")


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def _strip_trailing_colon(s: str) -> str:
    return re.sub(r":\s*$", "", s).strip()


def _matches_any(patterns: Iterable[str], target: str) -> Optional[str]:
    t = (target or "").lower()
    for p in patterns:
        if p and p in t:
            return p
    return None


def _path_blob(layer_path: Sequence[str]) -> str:
    return " / ".join(layer_path).lower()


def _ancestor_blob(layer_path: Sequence[str]) -> str:
    """Lower-cased blob of all ancestor names (excluding the leaf layer name)."""
    if len(layer_path) <= 1:
        return ""
    return " / ".join(layer_path[:-1]).lower()


def _text_has_repeat_microprint(text: str) -> bool:
    t = re.sub(r"\s+", "", (text or "").upper())
    if len(t) < 30:
        return False
    for n in (4, 5, 6, 7):
        if len(t) >= n * 4:
            token = t[:n]
            if token and token * 3 in t:
                return True
    return False


def _is_static_phrase(text: str, state_code: str, dictionary: FieldDictionary) -> Optional[str]:
    t = _norm(text)
    if not t:
        return None
    m = _matches_any(dictionary.static_phrases, t)
    if m:
        return m
    state_phrases = dictionary.static_phrase_state_overrides.get(state_code.upper(), [])
    return _matches_any(state_phrases, t)


def _label_for_key(key: Optional[str], dictionary: FieldDictionary) -> str:
    if not key:
        return "Unknown"
    blob = dictionary.canonical_keys.get(key, {})
    return str(blob.get("label", key))


def _numbered_canonical(text: str, dictionary: FieldDictionary) -> Optional[str]:
    """Match either '<num>.' alone or '<num>. <rest>' and look up the AAMVA alias."""
    m = _NUMBERED_PREFIX_RE.match(text or "") or _NUMBERED_SOLO_RE.match(text or "")
    if not m:
        return None
    return dictionary.aamva_numbered_aliases.get(m.group(1).lower())


def _canonical_for_label(text: str, state_code: str, dictionary: FieldDictionary) -> Optional[str]:
    """Try to map a label-like string to a canonical key.

    Tries (in order): full normalized match, AAMVA numbered prefix match,
    state-specific aliases, generic aliases (full and prefix), the left side of
    a colon, then word-token fallback.
    """
    t = _norm(text)
    if not t:
        return None
    state_alias = dictionary.state_specific_field_aliases.get(state_code.upper(), {})

    # Full string
    if t in state_alias:
        return state_alias[t]
    if t in dictionary.label_aliases:
        return dictionary.label_aliases[t]

    # Strip trailing colon and try again
    bare = _strip_trailing_colon(t)
    if bare != t:
        if bare in state_alias:
            return state_alias[bare]
        if bare in dictionary.label_aliases:
            return dictionary.label_aliases[bare]

    # AAMVA-numbered prefix (e.g. "3. DOB:" or "16. Hgt:")
    numbered = _numbered_canonical(t, dictionary)

    # Strip "<num>. " prefix and inspect remainder
    after_numbered = _NUMBERED_PREFIX_RE.sub("", t).strip()
    after_numbered_bare = _strip_trailing_colon(after_numbered)
    if after_numbered_bare:
        if after_numbered_bare in state_alias:
            return state_alias[after_numbered_bare]
        if after_numbered_bare in dictionary.label_aliases:
            return dictionary.label_aliases[after_numbered_bare]

    # Prefix of normalized text matches an alias key followed by space
    for k, v in state_alias.items():
        if t.startswith(f"{k} ") or t == k:
            return v
    for k, v in dictionary.label_aliases.items():
        if t.startswith(f"{k} ") or t == k:
            return v

    # "LABEL: ..." prefix
    if ":" in t:
        left = _norm(t.split(":", 1)[0])
        if left in state_alias:
            return state_alias[left]
        if left in dictionary.label_aliases:
            return dictionary.label_aliases[left]

    # Token fallback
    toks = [x for x in re.split(r"[^a-z0-9#]+", t) if x]
    for token in toks:
        if token in state_alias:
            return state_alias[token]
        if token in dictionary.label_aliases:
            return dictionary.label_aliases[token]

    return numbered


_VALUE_KEY_ORDER = [
    # Try the most specific patterns first so e.g. "BRO" matches EYE before
    # being swallowed by the broad FN/LN regex.
    "DOB",
    "ISS",
    "EXP",
    "ZIP",
    "SEX",
    "EYE",
    "HAIR",
    "CLASS",
    "REST",
    "END",
    "HGT",
    "WGT",
    "STATE",
    "DD",
    "DLN",
    "REV",
    "ADDR1",
    "ADDR2",
    "CITY",
    "FULL_NAME",
    "LN",
    "FN",
    "MN",
]


def _try_value_regex(text: str, dictionary: FieldDictionary) -> Optional[str]:
    t = (text or "").strip()
    if not t:
        return None
    seen: set[str] = set()

    def _try_key(key: str) -> Optional[str]:
        if key in seen:
            return None
        seen.add(key)
        spec = dictionary.canonical_keys.get(key, {})
        rx = spec.get("value_regex")
        if rx and re.fullmatch(rx, t, re.IGNORECASE):
            return key
        return None

    for key in _VALUE_KEY_ORDER:
        k = _try_key(key)
        if k:
            return k
    # Fall back to remaining canonical keys (alphabetical) for completeness.
    for key in dictionary.canonical_keys.keys():
        k = _try_key(key)
        if k:
            return k
    # Generic value-pattern families (fallback)
    for k, rx in dictionary.value_patterns.items():
        try:
            if re.fullmatch(rx, t, re.IGNORECASE):
                if "DOB" in k or "DATE" in k or "ISO_DATE" in k:
                    return "DOB"
                if "HEIGHT" in k:
                    return "HGT"
                if "WEIGHT" in k:
                    return "WGT"
                if "DLN" in k:
                    return "DLN"
                if "EYE" in k:
                    return "EYE"
                if "HAIR" in k:
                    return "HAIR"
                if "SEX" in k:
                    return "SEX"
                if "ZIP" in k:
                    return "ZIP"
                if "ADDRESS" in k:
                    return "ADDR1"
                if "REV_STAMP" in k:
                    return "REV"
                if "DOC_DISCRIMINATOR" in k:
                    return "DD"
                if "MICROPRINT" in k:
                    return None
        except re.error:
            continue
    return None


def _is_label_text_shape(text: str) -> bool:
    """Heuristic: short, likely-label string (<= 40 chars, ends with colon, or numbered)."""
    t = (text or "").strip()
    if not t:
        return False
    if len(t) > 40:
        return False
    if t.endswith(":"):
        return True
    if _NUMBERED_PREFIX_RE.match(t) or _NUMBERED_SOLO_RE.match(t):
        return True
    return False


def _bbox_center(bb: Mapping[str, Any]) -> Tuple[float, float]:
    x = float(bb.get("x", 0))
    y = float(bb.get("y", 0))
    w = float(bb.get("w", 0))
    h = float(bb.get("h", 0))
    return (x + w / 2.0, y + h / 2.0)


# ---------- pass 1: smart objects, shapes, pixel layers, etc. ----------


def _classify_smart_object(cand: Mapping[str, Any], dictionary: FieldDictionary) -> Dict[str, Any]:
    name = str(cand.get("layer_name", "") or "").lower()
    side = str(cand.get("side", "front"))
    base = {
        "classification": "unknown",
        "canonical_key": None,
        "label": "Unknown Smart Object",
        "placeholder": "",
        "paired_with": None,
        "inline_prefix": None,
        "inline_value": None,
        "linked_to_canonical": None,
        "confidence": 0.35,
        "reason": "smart-object without known pattern",
        "group_id": None,
        "side": side,
    }
    # Barcode placeholders take priority so they don't get consumed by
    # generic "image/photo" patterns.
    for key, pats in dictionary.barcode_smart_object_patterns.items():
        if _matches_any(pats, name):
            return {
                **base,
                "classification": "editable",
                "canonical_key": key,
                "label": _label_for_key(key, dictionary),
                "confidence": 0.97,
                "reason": f"barcode smart-object pattern: {key}",
            }
    if _matches_any(dictionary.smart_object_patterns.get("SIGNATURE_IMAGE", []), name):
        return {
            **base,
            "classification": "partial",
            "canonical_key": "SIGNATURE_IMAGE",
            "label": _label_for_key("SIGNATURE_IMAGE", dictionary),
            "confidence": 0.95,
            "reason": "smart-object signature pattern",
            "group_id": "signature",
        }
    if _matches_any(dictionary.smart_object_patterns.get("PHOTO", []), name):
        return {
            **base,
            "classification": "editable",
            "canonical_key": "PHOTO",
            "label": _label_for_key("PHOTO", dictionary),
            "confidence": 0.96,
            "reason": "smart-object photo pattern",
        }
    return base


def _classify_shape_or_pixel(cand: Mapping[str, Any], dictionary: FieldDictionary) -> Dict[str, Any]:
    name = str(cand.get("layer_name", "") or "").lower()
    side = str(cand.get("side", "front"))
    base = {
        "classification": "static",
        "canonical_key": None,
        "label": "Static Graphic",
        "placeholder": "",
        "paired_with": None,
        "inline_prefix": None,
        "inline_value": None,
        "linked_to_canonical": None,
        "confidence": 0.8,
        "reason": "non-text, non-smart layer",
        "group_id": None,
        "side": side,
    }
    for key, pats in dictionary.toggleable_icons.items():
        if _matches_any(pats, name):
            return {
                **base,
                "classification": "toggleable",
                "canonical_key": key,
                "label": _label_for_key(key, dictionary),
                "confidence": 0.88,
                "reason": f"toggleable icon match: {key}",
            }
    return base


# ---------- legacy single-candidate API (used by unit tests for simple cases) ----------


def classify_candidate(
    candidate: Mapping[str, Any],
    *,
    state_code: str,
    dictionary: FieldDictionary,
    signature_anchor_boxes: Optional[List[Mapping[str, int]]] = None,
) -> Dict[str, Any]:
    """Classify a single candidate without context. Used as a fast path; the
    full 6-pass pipeline is :func:`classify_pipeline`."""
    kind = str(candidate.get("kind", ""))
    side = str(candidate.get("side", "front"))
    text_preview = str(candidate.get("text_preview", "") or "")
    layer_name = str(candidate.get("layer_name", "") or "")
    bbox = candidate.get("bbox", {}) or {}
    h = int(bbox.get("h", 0) or 0)
    w = int(bbox.get("w", 0) or 0)

    if kind == "SmartObjectLayer":
        return _classify_smart_object(candidate, dictionary)
    if kind in ("ShapeLayer", "PixelLayer"):
        return _classify_shape_or_pixel(candidate, dictionary)
    if kind != "TypeLayer":
        return {
            "classification": "unknown",
            "canonical_key": None,
            "label": "Unknown Layer Type",
            "placeholder": "",
            "paired_with": None,
            "inline_prefix": None,
            "inline_value": None,
            "linked_to_canonical": None,
            "confidence": 0.2,
            "reason": f"unsupported kind {kind}",
            "group_id": None,
            "side": side,
        }

    base_out = {
        "paired_with": None,
        "inline_prefix": None,
        "inline_value": None,
        "linked_to_canonical": None,
        "group_id": None,
        "side": side,
    }

    # static phrase fast path
    m = _is_static_phrase(text_preview or layer_name, state_code, dictionary)
    if m:
        return {
            **base_out,
            "classification": "static",
            "canonical_key": None,
            "label": "Static Label",
            "placeholder": text_preview,
            "confidence": 0.94,
            "reason": f"matched static phrase '{m}'",
        }

    # microprint
    if (h <= 9 and w >= 120 and _text_has_repeat_microprint(text_preview)) or _text_has_repeat_microprint(layer_name):
        return {
            **base_out,
            "classification": "static",
            "canonical_key": None,
            "label": "Microprint/Background Text",
            "placeholder": text_preview,
            "confidence": 0.93,
            "reason": "microprint heuristic",
        }

    # inline label:value (e.g. "REST: NONE")
    inline_match = _INLINE_PAIR_RE.match(text_preview)
    if inline_match:
        prefix_raw = inline_match.group(1).strip()
        value_part = inline_match.group(2).strip()
        canonical = _canonical_for_label(prefix_raw, state_code, dictionary)
        if canonical:
            return {
                **base_out,
                "classification": "editable",
                "canonical_key": canonical,
                "label": _label_for_key(canonical, dictionary),
                "placeholder": value_part,
                "inline_prefix": f"{prefix_raw}:",
                "inline_value": value_part,
                "confidence": 0.86,
                "reason": f"inline label:value split via '{prefix_raw}:'",
            }

    canonical = _canonical_for_label(text_preview or layer_name, state_code, dictionary)

    # label-only tokens
    if canonical and _norm(text_preview) in dictionary.label_only_tokens:
        return {
            **base_out,
            "classification": "static",
            "canonical_key": canonical,
            "label": _label_for_key(canonical, dictionary),
            "placeholder": text_preview,
            "confidence": 0.88,
            "reason": "label-only token",
        }

    # signature-adjacent partial
    if signature_anchor_boxes:
        cx = int(bbox.get("x", 0)) + int(w / 2)
        cy = int(bbox.get("y", 0)) + int(h / 2)
        for sb in signature_anchor_boxes:
            sx = int(sb.get("x", 0))
            sy = int(sb.get("y", 0))
            sw = int(sb.get("w", 0))
            sh = int(sb.get("h", 0))
            if abs(cx - (sx + sw // 2)) <= max(150, sw) and abs(cy - (sy + sh // 2)) <= max(80, sh):
                if len((text_preview or "").strip()) > 0 and not canonical:
                    return {
                        **base_out,
                        "classification": "partial",
                        "canonical_key": "SIGNATURE_TEXT",
                        "label": _label_for_key("SIGNATURE_TEXT", dictionary),
                        "placeholder": text_preview,
                        "confidence": 0.75,
                        "reason": "near signature anchor box",
                        "group_id": "signature",
                    }

    if canonical:
        return {
            **base_out,
            "classification": "editable",
            "canonical_key": canonical,
            "label": _label_for_key(canonical, dictionary),
            "placeholder": text_preview.strip(),
            "confidence": 0.82,
            "reason": "matched canonical label/value",
        }

    value_key = _try_value_regex(text_preview, dictionary)
    if value_key:
        return {
            **base_out,
            "classification": "editable",
            "canonical_key": value_key,
            "label": _label_for_key(value_key, dictionary),
            "placeholder": text_preview.strip(),
            "confidence": 0.7,
            "reason": "value regex match",
        }

    return {
        **base_out,
        "classification": "unknown",
        "canonical_key": None,
        "label": "Unclassified Text",
        "placeholder": text_preview.strip(),
        "confidence": 0.3,
        "reason": "no rule matched",
    }


# ---------- 6-pass pipeline ----------


def _role_tags(
    cand: Mapping[str, Any], dictionary: FieldDictionary, state_code: str
) -> Dict[str, Any]:
    text = str(cand.get("text_preview", "") or "")
    layer_name = str(cand.get("layer_name", "") or "")
    layer_path = list(cand.get("layer_path", []) or [])

    is_label_like = False
    is_value_like = False
    is_inline_pair = False
    label_canonical: Optional[str] = None
    inline_prefix: Optional[str] = None
    inline_value: Optional[str] = None

    in_static_group = False
    in_value_group = False
    anc = _ancestor_blob(layer_path)
    for pat in dictionary.static_parent_groups:
        if pat and pat in anc:
            in_static_group = True
            break
    for pat in dictionary.value_parent_groups:
        if pat and pat in anc:
            in_value_group = True
            break

    # Inferred dominant role from sibling counts (set by candidates._compute_group_roles).
    group_role = str(cand.get("group_role") or "")
    if group_role == "static" and not in_value_group:
        in_static_group = True
    elif group_role == "value" and not in_static_group:
        in_value_group = True

    inline_match = _INLINE_PAIR_RE.match(text)
    if inline_match:
        prefix_raw = inline_match.group(1).strip()
        val_part = inline_match.group(2).strip()
        canonical_for_prefix = _canonical_for_label(prefix_raw, state_code, dictionary)
        if canonical_for_prefix:
            is_inline_pair = True
            label_canonical = canonical_for_prefix
            inline_prefix = f"{prefix_raw}:"
            inline_value = val_part

    if not is_inline_pair:
        # numbered prefix without value-after = label-like (e.g. "8.")
        numbered = _numbered_canonical(text, dictionary)
        canonical = _canonical_for_label(text or layer_name, state_code, dictionary)
        if numbered or canonical:
            label_canonical = canonical or numbered
        if _is_label_text_shape(text):
            is_label_like = True

    # value-regex hint
    value_canon = _try_value_regex(text, dictionary)

    if in_static_group:
        is_label_like = True
    if in_value_group:
        is_value_like = True
    if value_canon and not is_label_like:
        is_value_like = True

    return {
        "is_label_like": is_label_like,
        "is_value_like": is_value_like,
        "is_inline_pair": is_inline_pair,
        "in_static_group": in_static_group,
        "in_value_group": in_value_group,
        "label_canonical": label_canonical,
        "value_canonical": value_canon,
        "inline_prefix": inline_prefix,
        "inline_value": inline_value,
    }


def _find_partner_value(
    label: Mapping[str, Any], values: Sequence[Mapping[str, Any]]
) -> Tuple[Optional[Mapping[str, Any]], float, str]:
    lbb = label.get("bbox", {}) or {}
    lcx, lcy = _bbox_center(lbb)
    lh = max(1.0, float(lbb.get("h", 0) or 0))
    lw = max(1.0, float(lbb.get("w", 0) or 0))
    label_path_blob = _ancestor_blob(label.get("layer_path", []) or [])

    best: Optional[Mapping[str, Any]] = None
    best_score = float("inf")
    best_reason = ""

    for v in values:
        if v.get("id") == label.get("id"):
            continue
        if v.get("side") != label.get("side"):
            continue
        vbb = v.get("bbox", {}) or {}
        vcx, vcy = _bbox_center(vbb)
        vw = float(vbb.get("w", 0) or 0)
        vh = float(vbb.get("h", 0) or 0)
        v_path_blob = _ancestor_blob(v.get("layer_path", []) or [])

        # Right neighbour: roughly same vertical band, value to the right of label.
        if abs(vcy - lcy) <= max(0.6 * lh, 0.6 * vh, 6.0) and vcx > lcx:
            dx = max(0.0, float(vbb.get("x", 0) or 0) - (float(lbb.get("x", 0) or 0) + lw))
            score = dx + abs(vcy - lcy) * 0.25
            # reward sibling-group preference (label in static, value in value)
            if label_path_blob and v_path_blob and label_path_blob != v_path_blob:
                score -= 5.0
            if score < best_score:
                best = v
                best_score = score
                best_reason = "right-neighbour"

        # Below neighbour: horizontal overlap and value below label.
        l_left = float(lbb.get("x", 0) or 0)
        l_right = l_left + lw
        v_left = float(vbb.get("x", 0) or 0)
        v_right = v_left + vw
        horiz_overlap = max(0.0, min(l_right, v_right) - max(l_left, v_left))
        if vcy > lcy and horiz_overlap > 0:
            dy = vcy - lcy
            score = dy * 1.5 + abs(vcx - lcx) * 0.4 + 30.0  # penalty so right-neighbour wins
            if label_path_blob and v_path_blob and label_path_blob != v_path_blob:
                score -= 5.0
            if score < best_score:
                best = v
                best_score = score
                best_reason = "below-neighbour"

    return best, best_score, best_reason


def _normalize_bbox(
    bb: Mapping[str, Any], side_w: float, side_h: float
) -> Tuple[float, float, float, float]:
    if side_w <= 0 or side_h <= 0:
        return (0.0, 0.0, 0.0, 0.0)
    return (
        max(0.0, float(bb.get("x", 0) or 0)) / side_w,
        max(0.0, float(bb.get("y", 0) or 0)) / side_h,
        max(0.0, float(bb.get("w", 0) or 0)) / side_w,
        max(0.0, float(bb.get("h", 0) or 0)) / side_h,
    )


def _bbox_iou(a: Tuple[float, float, float, float], b: Tuple[float, float, float, float]) -> float:
    ax1, ay1, aw, ah = a
    ax2, ay2 = ax1 + aw, ay1 + ah
    bx1, by1, bw, bh = b
    bx2, by2 = bx1 + bw, by1 + bh
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    iw, ih = max(0.0, ix2 - ix1), max(0.0, iy2 - iy1)
    inter = iw * ih
    union = aw * ah + bw * bh - inter
    if union <= 0:
        return 0.0
    return inter / union


def _center_in_zone(point: Tuple[float, float], zone: Tuple[float, float, float, float]) -> bool:
    px, py = point
    zx, zy, zw, zh = zone
    return zx <= px <= zx + zw and zy <= py <= zy + zh


def classify_pipeline(
    candidates: Sequence[Mapping[str, Any]],
    *,
    state_code: str,
    dictionary: FieldDictionary,
    zones: Optional[Mapping[str, Any]] = None,
    side_dimensions: Optional[Mapping[str, Tuple[int, int]]] = None,
    signature_anchor_boxes: Optional[List[Mapping[str, int]]] = None,
) -> List[Dict[str, Any]]:
    """Run the 6-pass classifier on a full set of candidates.

    Returns a parallel list of classification dicts (same order as input).
    Each dict has at least: classification, canonical_key, label, placeholder,
    paired_with, inline_prefix, inline_value, linked_to_canonical, confidence,
    reason, group_id, side.
    """
    cands: List[Dict[str, Any]] = [dict(c) for c in candidates]
    n = len(cands)
    classifications: List[Dict[str, Any]] = [{} for _ in range(n)]

    # Pass 0: classify non-text layers immediately so they are excluded from
    # later passes that operate on TypeLayers.
    type_indices: List[int] = []
    for i, c in enumerate(cands):
        kind = str(c.get("kind", ""))
        if kind == "SmartObjectLayer":
            classifications[i] = _classify_smart_object(c, dictionary)
            continue
        if kind in ("ShapeLayer", "PixelLayer"):
            classifications[i] = _classify_shape_or_pixel(c, dictionary)
            continue
        if kind != "TypeLayer":
            classifications[i] = {
                "classification": "unknown",
                "canonical_key": None,
                "label": "Unknown Layer Type",
                "placeholder": "",
                "paired_with": None,
                "inline_prefix": None,
                "inline_value": None,
                "linked_to_canonical": None,
                "confidence": 0.2,
                "reason": f"unsupported kind {kind}",
                "group_id": None,
                "side": str(c.get("side", "front")),
            }
            continue
        type_indices.append(i)

    # Pass 1: tag roles for TypeLayers
    role_tags: Dict[int, Dict[str, Any]] = {}
    for i in type_indices:
        role_tags[i] = _role_tags(cands[i], dictionary, state_code)

    # Pass 2 + microprint/static-phrase + label-only initial classification.
    for i in type_indices:
        c = cands[i]
        text = str(c.get("text_preview", "") or "")
        layer_name = str(c.get("layer_name", "") or "")
        bbox = c.get("bbox", {}) or {}
        h = int(bbox.get("h", 0) or 0)
        w = int(bbox.get("w", 0) or 0)
        side = str(c.get("side", "front"))
        rt = role_tags[i]
        base = {
            "classification": "unknown",
            "canonical_key": None,
            "label": "Unclassified Text",
            "placeholder": text,
            "paired_with": None,
            "inline_prefix": None,
            "inline_value": None,
            "linked_to_canonical": None,
            "confidence": 0.3,
            "reason": "pending pass-3 pairing",
            "group_id": None,
            "side": side,
        }

        # Pass 4 (run early so inline pairs are settled before geometric pairing
        # and before static-phrase swallows a 'LABEL: VALUE' line whose value
        # half happens to contain a static phrase substring): inline LABEL: VALUE
        # split.
        if rt.get("is_inline_pair") and rt.get("label_canonical"):
            classifications[i] = {
                **base,
                "classification": "editable",
                "canonical_key": rt["label_canonical"],
                "label": _label_for_key(rt["label_canonical"], dictionary),
                "placeholder": rt.get("inline_value") or "",
                "inline_prefix": rt.get("inline_prefix"),
                "inline_value": rt.get("inline_value"),
                "confidence": 0.88,
                "reason": "inline LABEL: VALUE split",
            }
            continue

        # Static phrase (e.g. "TEXAS ROADSIDE ASSISTANCE: 1-800-...").
        m = _is_static_phrase(text or layer_name, state_code, dictionary)
        if m:
            classifications[i] = {
                **base,
                "classification": "static",
                "canonical_key": None,
                "label": "Static Label",
                "placeholder": text,
                "confidence": 0.94,
                "reason": f"matched static phrase '{m}'",
            }
            continue

        # Microprint
        if (h <= 9 and w >= 120 and _text_has_repeat_microprint(text)) or _text_has_repeat_microprint(layer_name):
            classifications[i] = {
                **base,
                "classification": "static",
                "canonical_key": None,
                "label": "Microprint/Background Text",
                "placeholder": text,
                "confidence": 0.93,
                "reason": "microprint heuristic",
            }
            continue

        # Pass 2: group constraint.
        if rt.get("in_static_group"):
            canonical = rt.get("label_canonical")
            classifications[i] = {
                **base,
                "classification": "static",
                "canonical_key": canonical,
                "label": _label_for_key(canonical, dictionary) if canonical else "Static Label",
                "placeholder": text,
                "confidence": 0.9,
                "reason": "in static parent group",
            }
            continue

        if rt.get("in_value_group"):
            canonical = rt.get("value_canonical") or rt.get("label_canonical")
            classifications[i] = {
                **base,
                "classification": "editable",
                "canonical_key": canonical,
                "label": _label_for_key(canonical, dictionary) if canonical else "Editable Field",
                "placeholder": text,
                "confidence": 0.78 if canonical else 0.6,
                "reason": "in value parent group",
            }
            continue

        # Label-only token (no group hint) -> static label, with canonical for pairing.
        canonical_label = rt.get("label_canonical")
        if canonical_label and _norm(text) in dictionary.label_only_tokens:
            classifications[i] = {
                **base,
                "classification": "static",
                "canonical_key": canonical_label,
                "label": _label_for_key(canonical_label, dictionary),
                "placeholder": text,
                "confidence": 0.85,
                "reason": "label-only token",
            }
            continue

        # If we have a numbered prefix with a known canonical AND the layer is short/label-shaped,
        # treat as static label so it can pair with a value.
        if canonical_label and rt.get("is_label_like") and not rt.get("is_value_like"):
            classifications[i] = {
                **base,
                "classification": "static",
                "canonical_key": canonical_label,
                "label": _label_for_key(canonical_label, dictionary),
                "placeholder": text,
                "confidence": 0.82,
                "reason": "label-shaped text with known alias",
            }
            continue

        # If we have a value regex but no group constraint, mark editable directly.
        # Skip ambiguous name-like canonicals (FN/MN/LN/FULL_NAME): their regex
        # matches almost any word, so we want a label or zone to disambiguate.
        if rt.get("value_canonical") and not rt.get("is_label_like"):
            vk = rt["value_canonical"]
            ambiguous = {"FN", "MN", "LN", "FULL_NAME", "REST", "END", "DLN"}
            if vk in ambiguous:
                # Stay in unknown so geometric pairing or AAMVA zones can claim it.
                pass
            else:
                classifications[i] = {
                    **base,
                    "classification": "editable",
                    "canonical_key": vk,
                    "label": _label_for_key(vk, dictionary),
                    "placeholder": text.strip(),
                    "confidence": 0.72,
                    "reason": "value regex match",
                }
                continue

        # If we have a label canonical without group constraints (e.g. "DOB" alone), mark static.
        if canonical_label:
            classifications[i] = {
                **base,
                "classification": "static",
                "canonical_key": canonical_label,
                "label": _label_for_key(canonical_label, dictionary),
                "placeholder": text,
                "confidence": 0.65,
                "reason": "matched alias without group",
            }
            continue

        classifications[i] = base

    # Pass 3: geometric pairing.
    # A label is any TypeLayer currently classified `static` with a canonical_key.
    # Candidate values are (value-group) editable, value-regex editable, or unknown TypeLayers.
    label_indices = [
        i for i in type_indices
        if classifications[i].get("classification") == "static"
        and classifications[i].get("canonical_key")
    ]
    value_pool_indices = [
        i for i in type_indices
        if classifications[i].get("classification") in ("editable", "unknown")
        and not role_tags[i].get("in_static_group")
    ]
    used_value_ids: set[str] = set()

    # Sort labels by canonical-key prevalence to give important labels first pick.
    def _label_priority(i: int) -> int:
        ck = classifications[i].get("canonical_key") or ""
        priority_keys = {"LN", "FN", "DOB", "DLN", "EXP", "ISS", "DD", "ADDR1", "CLASS", "REST", "END", "SEX", "HGT", "WGT", "EYE", "HAIR"}
        return 0 if ck in priority_keys else 1

    label_indices.sort(key=_label_priority)

    for li in label_indices:
        label = cands[li]
        canonical_key = classifications[li].get("canonical_key")
        if not canonical_key:
            continue
        partners = [
            cands[vi]
            for vi in value_pool_indices
            if cands[vi].get("id") not in used_value_ids
        ]
        partner, score, reason = _find_partner_value(label, partners)
        if partner is None:
            continue
        partner_id = partner.get("id")
        # Find partner index in classifications.
        try:
            pi = next(i for i in value_pool_indices if cands[i].get("id") == partner_id)
        except StopIteration:
            continue
        # Skip if partner already has a confidently-assigned canonical.
        existing = classifications[pi].get("canonical_key")
        existing_cls = classifications[pi].get("classification")
        if existing and existing_cls == "editable" and existing != canonical_key and classifications[pi].get("confidence", 0.0) >= 0.85:
            continue
        # Update partner -> editable with label's canonical.
        ptext = str(cands[pi].get("text_preview", "") or "")
        classifications[pi] = {
            **classifications[pi],
            "classification": "editable",
            "canonical_key": canonical_key,
            "label": _label_for_key(canonical_key, dictionary),
            "placeholder": ptext.strip(),
            "paired_with": label.get("id"),
            "confidence": max(classifications[pi].get("confidence", 0.0), 0.9),
            "reason": f"geometric pairing ({reason}) with label {label.get('id')}",
        }
        # Update label -> store paired_with.
        classifications[li] = {
            **classifications[li],
            "paired_with": partner.get("id"),
            "reason": classifications[li].get("reason", "")
            + f" | paired with {partner.get('id')}",
        }
        used_value_ids.add(partner_id)

    # Pass 5: AAMVA zone inference for unclassified / unknown values.
    if zones:
        if side_dimensions is None:
            # Compute crude side dimensions from candidate extents.
            side_dimensions = {}
            for side in ("front", "back"):
                xs = []
                ys = []
                for c in cands:
                    if str(c.get("side", "front")) != side:
                        continue
                    bb = c.get("bbox", {}) or {}
                    xs.append(int(bb.get("x", 0) or 0) + int(bb.get("w", 0) or 0))
                    ys.append(int(bb.get("y", 0) or 0) + int(bb.get("h", 0) or 0))
                side_dimensions[side] = (max(xs) if xs else 0, max(ys) if ys else 0)
        for i in type_indices:
            cls = classifications[i]
            if cls.get("classification") in ("static", "editable"):
                continue
            if cls.get("classification") not in ("unknown", "partial"):
                continue
            c = cands[i]
            side = str(c.get("side", "front"))
            zone_table = (zones.get(side) or {})
            sw, sh = side_dimensions.get(side, (0, 0))
            if not sw or not sh:
                continue
            bb = c.get("bbox", {}) or {}
            cand_norm = _normalize_bbox(bb, float(sw), float(sh))
            cx = cand_norm[0] + cand_norm[2] / 2.0
            cy = cand_norm[1] + cand_norm[3] / 2.0
            text = str(c.get("text_preview", "") or "")

            best_key: Optional[str] = None
            best_iou = 0.0
            for key, zone_info in zone_table.items():
                if not isinstance(zone_info, dict):
                    continue
                z = (
                    float(zone_info.get("x", 0)),
                    float(zone_info.get("y", 0)),
                    float(zone_info.get("w", 0)),
                    float(zone_info.get("h", 0)),
                )
                # Only consider this zone if the candidate's center is inside.
                if not _center_in_zone((cx, cy), z):
                    continue
                iou = _bbox_iou(cand_norm, z)
                if iou > best_iou:
                    best_iou = iou
                    best_key = key

            if not best_key:
                continue

            # Validate via canonical-key value regex when one exists.
            spec = dictionary.canonical_keys.get(best_key, {})
            rx = spec.get("value_regex")
            if rx:
                if not re.fullmatch(rx, text.strip(), re.IGNORECASE):
                    continue
            # Center-in-zone has already proved we're inside the zone box,
            # so we accept regardless of strict IoU. We still scale confidence
            # by IoU so good overlaps rate higher.
            confidence = 0.55 + min(0.25, best_iou * 1.0)
            classifications[i] = {
                **cls,
                "classification": "editable",
                "canonical_key": best_key,
                "label": _label_for_key(best_key, dictionary),
                "placeholder": text.strip(),
                "confidence": max(cls.get("confidence", 0.0), confidence),
                "reason": f"AAMVA zone inference {best_key} (IoU {best_iou:.2f})",
            }

    # Pass 6: back-side echo linkage.
    front_canon: Dict[str, int] = {}
    for i in type_indices:
        if str(cands[i].get("side", "front")) == "front":
            cls = classifications[i]
            ck = cls.get("canonical_key")
            if cls.get("classification") in ("editable", "partial") and ck:
                front_canon.setdefault(ck, i)
    for i in type_indices:
        if str(cands[i].get("side", "front")) != "back":
            continue
        cls = classifications[i]
        if cls.get("classification") not in ("editable", "partial"):
            continue
        ck = cls.get("canonical_key")
        if ck and ck in front_canon:
            classifications[i] = {
                **cls,
                "linked_to_canonical": ck,
                "reason": cls.get("reason", "") + f" | linked to front canonical {ck}",
            }

    # Pass 7 (signature-adjacent): only for still-unknown, still-text candidates,
    # so DD / numeric values are not vacuumed up by the signature heuristic.
    if signature_anchor_boxes:
        for i in type_indices:
            cls = classifications[i]
            if cls.get("classification") != "unknown":
                continue
            c = cands[i]
            bbox = c.get("bbox", {}) or {}
            cx = int(bbox.get("x", 0)) + int(bbox.get("w", 0) or 0) // 2
            cy = int(bbox.get("y", 0)) + int(bbox.get("h", 0) or 0) // 2
            text = str(c.get("text_preview", "") or "")
            for sb in signature_anchor_boxes:
                sx = int(sb.get("x", 0))
                sy = int(sb.get("y", 0))
                sw = int(sb.get("w", 0))
                sh = int(sb.get("h", 0))
                if abs(cx - (sx + sw // 2)) <= max(150, sw) and abs(cy - (sy + sh // 2)) <= max(80, sh):
                    if text.strip() and not re.fullmatch(r"\d{6,}", text.strip()):
                        classifications[i] = {
                            **cls,
                            "classification": "partial",
                            "canonical_key": "SIGNATURE_TEXT",
                            "label": _label_for_key("SIGNATURE_TEXT", dictionary),
                            "placeholder": text,
                            "confidence": max(cls.get("confidence", 0.0), 0.7),
                            "reason": "near signature anchor box",
                            "group_id": "signature",
                        }
                        break

    return classifications


__all__ = [
    "FieldDictionary",
    "load_field_dictionary",
    "default_dictionary_path",
    "default_zones_path",
    "load_zones",
    "classify_candidate",
    "classify_pipeline",
]
