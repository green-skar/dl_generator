from __future__ import annotations

from pathlib import Path
from typing import Tuple, Union

from PIL import Image, ImageChops, ImageOps

ImageSource = Union[str, Path, Image.Image]
Box = Tuple[int, int, int, int]  # x, y, width, height


def _load_rgba_image(src: ImageSource) -> Image.Image:
    if isinstance(src, Image.Image):
        img = src.copy()
    else:
        img = Image.open(src)
    return img.convert("RGBA")


def replace_smart_object(
    template: Image.Image,
    new_img: ImageSource,
    target_box: Box,
    mask_path: ImageSource | None = None,
    opacity: float = 1.0,
) -> Image.Image:
    """
    Simulates Photoshop Smart Object replacement: aspect-fill into target_box,
    optional luminance mask for soft edges / rounded corners, optional global opacity
    for ghost portraits.
    """
    if template.mode != "RGBA":
        template = template.convert("RGBA")

    new_img_rgba = _load_rgba_image(new_img)
    tx, ty, tw, th = target_box
    if tw <= 0 or th <= 0:
        raise ValueError("target_box width and height must be positive")

    fitted = ImageOps.fit(
        new_img_rgba,
        (tw, th),
        method=Image.Resampling.LANCZOS,
        centering=(0.5, 0.5),
    )

    if mask_path is not None:
        mask = Image.open(mask_path).convert("L").resize((tw, th), Image.Resampling.LANCZOS)
        alpha = fitted.getchannel("A")
        fitted.putalpha(ImageChops.multiply(alpha, mask))

    if opacity < 1.0:
        alpha = fitted.getchannel("A")
        scale = max(0.0, min(1.0, opacity))
        fitted.putalpha(alpha.point(lambda i: int(i * scale + 0.5)))

    template.paste(fitted, (tx, ty), fitted)
    return template


def ghost_portrait(
    portrait: ImageSource,
    opacity: float = 0.25,
    grayscale: bool = True,
) -> Image.Image:
    """Prepare a secondary 'ghost' portrait: optional grayscale + scaled alpha."""
    img = _load_rgba_image(portrait)
    if grayscale:
        r, g, b, a = img.split()
        gray_rgb = Image.merge("RGB", (r, g, b)).convert("L")
        img = Image.merge("RGBA", (gray_rgb, gray_rgb, gray_rgb, a))
    scale = max(0.0, min(1.0, opacity))
    a = img.getchannel("A")
    img.putalpha(a.point(lambda i: int(i * scale + 0.5)))
    return img
