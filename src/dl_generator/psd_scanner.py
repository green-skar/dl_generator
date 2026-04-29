from __future__ import annotations

import difflib
from pathlib import Path
from typing import Any, Dict, List, Literal

from psd_tools import PSDImage

from dl_generator.candidates import extract_template_candidates_from_psd

DEFAULT_SIDE_ALIASES: Dict[str, List[str]] = {
    "front": ["front", "face", "obverse", "side 1", "1"],
    "back": ["back", "reverse", "reverce", "rear", "verso", "side 2", "2"],
}


def _layer_meta(layer: Any) -> Dict[str, Any]:
    """Best-effort extraction of typography-related metadata from a PSD layer."""
    meta: Dict[str, Any] = {
        "name": getattr(layer, "name", None),
        "kind": type(layer).__name__,
        "visible": bool(getattr(layer, "visible", True)),
        "opacity": float(getattr(layer, "opacity", 255)) / 255.0,
    }
    bbox = getattr(layer, "bbox", None)
    if bbox is not None:
        left, top, right, bottom = bbox
        meta["bbox"] = {"x": int(left), "y": int(top), "w": int(right - left), "h": int(bottom - top)}
    engine = getattr(layer, "engine_dict", None) or {}
    if isinstance(engine, dict):
        meta["engine_dict"] = engine
    meta["layer_path"] = _layer_path(layer)
    return meta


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


def _is_side_named(name: str, side: Literal["front", "back"], aliases: Dict[str, List[str]]) -> bool:
    n = name.lower().strip()
    keys = aliases.get(side, [])
    if any(k in n for k in keys):
        return True
    # Fuzzy fallback to tolerate template typos.
    tokens = [t for t in n.replace("_", " ").replace("-", " ").split(" ") if t]
    for token in tokens:
        if difflib.get_close_matches(token, keys, n=1, cutoff=0.86):
            return True
    return False


def _pick_side_layer(psd: PSDImage, side: Literal["front", "back"], aliases: Dict[str, List[str]]) -> Any | None:
    """Pick a top-level group/layer whose name matches the requested side."""
    for layer in psd:
        name = str(getattr(layer, "name", "")).lower()
        if _is_side_named(name, side, aliases):
            return layer
    return None


def _set_side_visibility(
    psd: PSDImage,
    side: Literal["front", "back"],
    aliases: Dict[str, List[str]],
    *,
    explicit_front_name: str | None = None,
    explicit_back_name: str | None = None,
) -> tuple[bool, List[tuple[Any, bool]], Dict[str, List[str]]]:
    """
    Toggle top-level side groups to mirror Photoshop eye toggles:
    - target side groups -> visible
    - opposite side groups -> hidden
    Returns (did_apply, original_visibility_map, diagnostics).
    """
    originals: List[tuple[Any, bool]] = []
    applied = False
    shown: List[str] = []
    hidden: List[str] = []
    for layer in psd:
        name = str(getattr(layer, "name", ""))
        lower = name.lower().strip()
        is_front = lower == (explicit_front_name or "").lower().strip() or _is_side_named(name, "front", aliases)
        is_back = lower == (explicit_back_name or "").lower().strip() or _is_side_named(name, "back", aliases)
        if not (is_front or is_back):
            continue
        originals.append((layer, bool(getattr(layer, "visible", True))))
        if explicit_front_name and lower == explicit_front_name.lower().strip():
            show = side == "front"
        elif explicit_back_name and lower == explicit_back_name.lower().strip():
            show = side == "back"
        else:
            show = _is_side_named(name, side, aliases)
        try:
            layer.visible = show
            applied = True
            if show:
                shown.append(name)
            else:
                hidden.append(name)
        except Exception:
            # Some layer types may not allow visibility assignment.
            pass
    return applied, originals, {"shown_layers": shown, "hidden_layers": hidden}


def _restore_visibility(originals: List[tuple[Any, bool]]) -> None:
    for layer, was_visible in originals:
        try:
            layer.visible = was_visible
        except Exception:
            pass


def scan_psd_master(
    psd_path: Path,
    out_dir: Path,
    state_code: str,
    side: Literal["front", "back", "auto"] = "auto",
    *,
    front_layer_name: str | None = None,
    back_layer_name: str | None = None,
    side_aliases: Dict[str, List[str]] | None = None,
) -> Dict[str, Any]:
    """
    Open a PSD, export a flattened security background, and collect per-layer metadata.
    Editable text layers should be toggled off in the PSD before export, or split into
    a separate 'static' group — this v1 exports the full composite as the background.
    """
    psd = PSDImage.open(psd_path)
    aliases = side_aliases or DEFAULT_SIDE_ALIASES
    selected_side = side
    if side == "auto":
        selected_side = "front"
    layer = _pick_side_layer(psd, selected_side, aliases) if selected_side in ("front", "back") else None
    source = "full_document_composite"
    diagnostics: Dict[str, Any] = {"matched_layer": getattr(layer, "name", None)}
    if layer is not None:
        applied, originals, diag = _set_side_visibility(
            psd,
            selected_side,
            aliases,
            explicit_front_name=front_layer_name,
            explicit_back_name=back_layer_name,
        )
        try:
            if applied:
                composite = psd.composite()
                source = "document_composite_with_side_toggles"
            else:
                composite = layer.composite()
                source = "top_level_side_layer"
        finally:
            _restore_visibility(originals)
        diagnostics.update(diag)
    else:
        composite = psd.composite()
        diagnostics["warning"] = "No side layer matched aliases/overrides; used full document composite."
    bg_name = f"{state_code.lower()}_{selected_side}.png"
    bg_path = out_dir / bg_name
    composite.save(bg_path)

    layers: List[Dict[str, Any]] = []
    for layer in psd.descendants():
        layers.append(_layer_meta(layer))

    return {
        "state": state_code.upper(),
        "side": selected_side,
        "source": source,
        "background": bg_name,
        "background_path": str(bg_path.as_posix()),
        "template_psd_path": str(psd_path.as_posix()),
        "diagnostics": diagnostics,
        "layers": layers,
        "candidates": extract_template_candidates_from_psd(psd),
    }
