from __future__ import annotations

from pathlib import Path
from typing import Dict, Mapping, Optional

from PIL import Image, ImageDraw, ImageFont

from dl_generator.barcode import render_code128_png, render_pdf417_png
from dl_generator.composition import ghost_portrait, replace_smart_object
from dl_generator.config import BarcodeSlotSpec, FieldSpec, StateProfile
from dl_generator.typography import best_fit_text, draw_barcode_safe_text, draw_text_tracked


def _apply_case(text: str, case: Optional[str]) -> str:
    if case == "upper":
        return text.upper()
    if case == "lower":
        return text.lower()
    return text


def _load_font(font_path: Path, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    try:
        return ImageFont.truetype(str(font_path), size=max(1, size))
    except OSError:
        return ImageFont.load_default()


def _paste_barcode(base: Image.Image, slot: BarcodeSlotSpec, img: Image.Image) -> None:
    resized = img.convert("RGBA").resize((slot.width, slot.height), Image.Resampling.NEAREST)
    base.paste(resized, (slot.x, slot.y), resized)


def render_state_side(
    assets_root: Path,
    profile: StateProfile,
    side: str,
    values: Mapping[str, str],
    portrait_path: Optional[Path] = None,
    *,
    barcode_images: Optional[Dict[str, Image.Image]] = None,
    barcode_payload: Optional[Mapping[str, str]] = None,
    base_image: Optional[Image.Image] = None,
) -> Image.Image:
    """
    Compose a card from a StateProfile, string field values, and optional portrait.
    Paths in profile (background, font, portrait masks) resolve under assets_root.
    """
    if base_image is not None:
        base = base_image.convert("RGBA")
    else:
        if side not in profile.backgrounds:
            raise ValueError(f"Profile '{profile.code}' missing background for side '{side}'")
        base = Image.open(assets_root / profile.backgrounds[side]).convert("RGBA")
    barcode_images = barcode_images or {}

    if portrait_path is not None:
        for _, box in profile.portraits.items():
            if box.side != side:
                continue
            target = (box.x, box.y, box.width, box.height)
            mask_resolved = (assets_root / box.mask) if box.mask else None
            mask_path = mask_resolved if mask_resolved and mask_resolved.exists() else None
            if box.ghost:
                src_img = ghost_portrait(portrait_path, opacity=box.opacity, grayscale=box.grayscale)
                replace_smart_object(base, src_img, target, mask_path=mask_path, opacity=1.0)
            else:
                replace_smart_object(
                    base,
                    portrait_path,
                    target,
                    mask_path=mask_path,
                    opacity=box.opacity,
                )

    draw = ImageDraw.Draw(base)
    for _, spec in profile.fields.items():
        if spec.side != side:
            continue
        # Resolve the value: linked-to-canonical wins, then explicit key, then
        # canonical-key fallback (e.g. 'DOB' looking up payload['DOB']).
        raw: Optional[str] = None
        if spec.linked_to_canonical:
            raw = values.get(spec.linked_to_canonical)
        if raw is None:
            raw = values.get(spec.key)
        if raw is None and spec.linked_to_canonical:
            # Back-echo linkage: even with no payload, render the prefix so the
            # template's static label is preserved when the value is missing.
            raw = ""
        if raw is None:
            continue
        text = _apply_case(str(raw), spec.case)
        if spec.inline_prefix:
            text = f"{spec.inline_prefix} {text}".rstrip()
        size = int(spec.font_size) if spec.font_size is not None else 24
        font_path = assets_root / profile.font
        if spec.max_width:
            fit = best_fit_text(
                text,
                str(font_path),
                max_width_px=float(spec.max_width),
                start_size=float(size),
                start_tracking=float(spec.tracking),
            )
            size = int(max(1, round(fit.font_size)))
            tracking = fit.tracking_per_1000_em
        else:
            tracking = spec.tracking
        font = _load_font(font_path, size)
        if not spec.anti_alias:
            draw_barcode_safe_text(base, (spec.x, spec.y), text, font=font, fill=0)
        else:
            draw_text_tracked(
                draw,
                (float(spec.x), float(spec.y)),
                text,
                font=font,
                fill=(0, 0, 0, 255),
                tracking_per_1000_em=tracking,
                font_size_px=float(size),
            )

    payload = dict(barcode_payload or {})

    for slot in profile.barcodes:
        if slot.side != side:
            continue
        img: Optional[Image.Image] = None
        # Always honor an uploaded slot image first, even when the slot source
        # is configured as "generate". This prevents hard failures when
        # generated input is missing but the user provided an override image.
        img = barcode_images.get(slot.id)
        if img is None and slot.symbology == "pdf417":
            img = barcode_images.get("PDF417")
        if img is None and slot.symbology == "code128":
            img = barcode_images.get("CODE128")

        if img is None and slot.source == "upload":
            img = barcode_images.get(slot.id)
        elif img is None and slot.source == "generate":
            if slot.symbology == "pdf417":
                img = render_pdf417_png(payload, width_px=slot.width, height_px=slot.height)
            elif slot.symbology == "code128":
                fk = slot.field_key or slot.id
                raw_code128 = str(values.get(fk) or values.get("CODE128") or values.get("BARCODE_CODE128") or "").strip()
                if raw_code128:
                    img = render_code128_png(raw_code128, width_px=slot.width, height_px=slot.height)
        if img is not None:
            _paste_barcode(base, slot, img)

    return base


def render_state_card(
    assets_root: Path,
    profile: StateProfile,
    values: Mapping[str, str],
    portrait_path: Optional[Path] = None,
    *,
    barcode_images: Optional[Dict[str, Image.Image]] = None,
    barcode_payload: Optional[Mapping[str, str]] = None,
    base_images: Optional[Dict[str, Image.Image]] = None,
) -> Dict[str, Image.Image]:
    """Render both sides for a profile and return a side->image mapping."""
    return {
        "front": render_state_side(
            assets_root,
            profile,
            "front",
            values,
            portrait_path,
            barcode_images=barcode_images,
            barcode_payload=barcode_payload,
            base_image=(base_images or {}).get("front"),
        ),
        "back": render_state_side(
            assets_root,
            profile,
            "back",
            values,
            portrait_path,
            barcode_images=barcode_images,
            barcode_payload=barcode_payload,
            base_image=(base_images or {}).get("back"),
        ),
    }
