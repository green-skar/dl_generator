"""Template-as-data DL composition: PSD metadata -> JSON profiles -> Pillow assembly."""

from dl_generator.barcode import render_code128_png, render_pdf417_png
from dl_generator.candidates import draft_profile_from_candidates, extract_template_candidates
from dl_generator.composition import ghost_portrait, replace_smart_object
from dl_generator.config import StateProfile, load_states, validate_states
from dl_generator.renderer import render_state_card, render_state_side

__all__ = [
    "draft_profile_from_candidates",
    "extract_template_candidates",
    "ghost_portrait",
    "load_states",
    "render_code128_png",
    "render_pdf417_png",
    "render_state_card",
    "render_state_side",
    "replace_smart_object",
    "StateProfile",
    "validate_states",
]
