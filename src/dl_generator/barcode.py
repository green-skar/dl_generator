from __future__ import annotations

from io import BytesIO
from typing import Mapping

from PIL import Image


def _payload_to_text(payload: Mapping[str, str]) -> str:
    # AAMVA integration point: replace with strict subfile formatter.
    return "\n".join(f"{k}:{v}" for k, v in payload.items())


def render_pdf417_png(
    payload: Mapping[str, str],
    *,
    width_px: int = 900,
    height_px: int = 220,
) -> Image.Image:
    """
    Render PDF417 from payload using pdf417gen and return an RGBA image.
    This is an integration baseline; enforce state-specific AAMVA rules upstream.
    """
    try:
        import pdf417gen
    except ImportError as exc:  # pragma: no cover - runtime dependency guard
        raise ImportError("pdf417gen is required for barcode rendering. Install via pip install pdf417gen") from exc

    text = _payload_to_text(payload)
    codes = pdf417gen.encode(text, columns=9, security_level=5)
    pil = pdf417gen.render_image(codes, scale=3, ratio=3, padding=8)
    return pil.convert("RGBA").resize((width_px, height_px), Image.Resampling.NEAREST)


def render_code128_png(
    data: str,
    *,
    width_px: int = 280,
    height_px: int = 80,
) -> Image.Image:
    """Render Code128 from a single string payload (generate path)."""
    try:
        from barcode import Code128  # type: ignore
        from barcode.writer import ImageWriter  # type: ignore
    except ImportError as exc:  # pragma: no cover
        raise ImportError("python-barcode is required for Code128. pip install python-barcode") from exc

    writer = ImageWriter()
    buf = BytesIO()
    Code128(data, writer=writer).write(buf)
    buf.seek(0)
    im = Image.open(buf).convert("RGBA")
    return im.resize((width_px, height_px), Image.Resampling.NEAREST)
