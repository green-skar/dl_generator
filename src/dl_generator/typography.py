from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

from PIL import Image, ImageDraw, ImageFont


def tracking_ps_to_px(tracking_per_1000_em: float, font_size_px: float) -> float:
    """Photoshop tracking is 1/1000 em; convert to extra pixels per character gap."""
    em = float(font_size_px)
    return (tracking_per_1000_em / 1000.0) * em


def draw_text_tracked(
    draw: ImageDraw.ImageDraw,
    xy: Tuple[float, float],
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    fill,
    tracking_per_1000_em: float = 0.0,
    font_size_px: float | None = None,
) -> float:
    """
    Draw text with Photoshop-style per-glyph tracking using font.getlength.
    Returns the x position after the last glyph (useful for tight bounds checks).
    """
    x0, y = xy
    x = float(x0)
    size = float(font_size_px) if font_size_px is not None else float(getattr(font, "size", 0) or 0)
    if size <= 0:
        size = float(font.size) if hasattr(font, "size") else 12.0
    extra = tracking_ps_to_px(tracking_per_1000_em, size)
    for ch in text:
        draw.text((x, y), ch, font=font, fill=fill)
        x += float(font.getlength(ch)) + extra
    return x


@dataclass
class TextFitResult:
    font_size: float
    tracking_per_1000_em: float
    width_px: float


def best_fit_text(
    text: str,
    font_path: str,
    max_width_px: float,
    start_size: float = 36.0,
    min_size: float = 8.0,
    start_tracking: float = 0.0,
    min_tracking: float = -80.0,
) -> TextFitResult:
    """
    Reduce tracking first, then font size, until the tracked width fits max_width_px.
    Coarse search suitable for batch templates; refine with binary search if needed.
    """
    if max_width_px <= 0:
        raise ValueError("max_width_px must be positive")

    size = start_size
    tracking = start_tracking

    def width_for(size_px: float, track: float) -> float:
        font = ImageFont.truetype(font_path, int(max(1, round(size_px))))
        x = 0.0
        for ch in text:
            x += float(font.getlength(ch)) + tracking_ps_to_px(track, size_px)
        return x

    while tracking > min_tracking and width_for(size, tracking) > max_width_px:
        tracking -= 5.0

    while size > min_size and width_for(size, tracking) > max_width_px:
        size -= 0.5

    return TextFitResult(font_size=size, tracking_per_1000_em=tracking, width_px=width_for(size, tracking))


def draw_barcode_safe_text(
    image: Image.Image,
    xy: Tuple[int, int],
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    fill: int = 0,
) -> None:
    """Rasterize text with mode '1' mask for maximum edge sharpness (DLN-style fields)."""
    core = font.getmask(text, mode="1")
    mask = Image.new("L", core.size)
    mask.im = core  # bind ImagingCore for paste-compatible alpha plane
    x, y = xy
    w, h = mask.size
    if image.mode == "RGBA":
        ink = (fill, fill, fill, 255) if isinstance(fill, int) else fill
    elif image.mode == "RGB":
        ink = (fill, fill, fill) if isinstance(fill, int) else fill
    else:
        ink = fill
    image.paste(ink, (x, y, x + w, y + h), mask)
