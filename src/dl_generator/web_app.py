from __future__ import annotations

import json
import shutil
from io import BytesIO
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.templating import Jinja2Templates
from PIL import Image
from psd_tools import PSDImage
from starlette.requests import Request

from dl_generator.candidates import draft_profile_from_candidates, extract_template_candidates
from dl_generator.config import load_states
from dl_generator.field_classifier import default_dictionary_path, load_field_dictionary
from dl_generator.psd_scanner import scan_psd_master
from dl_generator.renderer import render_state_card

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

app = FastAPI(title="DL Generator", version="0.2.0")


@dataclass
class SessionData:
    session_id: str
    workdir: Path
    state_code: str
    candidates: Dict[str, Any]


SESSIONS: Dict[str, SessionData] = {}
MAX_SESSIONS = 40


def _prune_sessions() -> None:
    while len(SESSIONS) > MAX_SESSIONS:
        oldest = next(iter(SESSIONS))
        data = SESSIONS.pop(oldest)
        shutil.rmtree(data.workdir, ignore_errors=True)


def _classification_path(workdir: Path) -> Path:
    return workdir / "classification.json"


def _load_classification(workdir: Path, candidates: Dict[str, Any]) -> Dict[str, Any]:
    p = _classification_path(workdir)
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    entries: List[Dict[str, Any]] = []
    for c in candidates.get("candidates", []):
        cls = c.get("classification", {})
        entries.append(
            {
                "id": c.get("id"),
                "classification": cls.get("classification", "unknown"),
                "canonical_key": cls.get("canonical_key"),
                "label": cls.get("label") or c.get("layer_name"),
                "placeholder": cls.get("placeholder") or c.get("text_preview", ""),
                "paired_with": cls.get("paired_with"),
                "inline_prefix": cls.get("inline_prefix"),
                "inline_value": cls.get("inline_value"),
                "inline_split_disabled": False,
                "linked_to_canonical": cls.get("linked_to_canonical"),
                "link_unlinked": False,
                "group_id": cls.get("group_id"),
                "group_role": c.get("group_role"),
                "reason": cls.get("reason", ""),
                "confidence": cls.get("confidence", 0.0),
                "side": c.get("side", "front"),
                "kind": c.get("kind"),
                "layer_name": c.get("layer_name"),
                "suggested_field_key": c.get("suggested_field_key"),
                "suggested_portrait_key": c.get("suggested_portrait_key"),
                "layer_path": c.get("layer_path", []),
                "bbox": c.get("bbox", {}),
                "visible": bool(c.get("visible", True)),
            }
        )
    blob = {"items": entries}
    p.write_text(json.dumps(blob, indent=2), encoding="utf-8")
    return blob


def _collect_form_entries(classification: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Collect form-input entries from the saved classification.

    - Drops static layers (they are not user-editable).
    - For inline LABEL: VALUE splits, the prefix is stored alongside so the
      session form can render it as a fixed label.
    - Back-side fields linked to a front canonical key are hidden by default
      (they auto-populate from the front input). The reviewer can opt back
      in via the "unlink" checkbox in /review.
    """
    out: List[Dict[str, Any]] = []
    for row in classification.get("items", []):
        cls = row.get("classification")
        if cls not in ("editable", "partial", "toggleable"):
            continue
        canonical = row.get("canonical_key")
        side = row.get("side", "front")
        linked_to = row.get("linked_to_canonical")
        link_unlinked = bool(row.get("link_unlinked"))
        # Hide back-side echoes by default; when explicitly unlinked, expose
        # them as standalone inputs.
        hidden = bool(linked_to) and side == "back" and not link_unlinked

        input_type = "text"
        key = row.get("suggested_field_key") or canonical or row.get("id")
        if canonical == "PHOTO" or "portrait" in str(row.get("layer_name", "")).lower():
            input_type = "image"
            key = row.get("suggested_portrait_key") or row.get("id")
        if canonical == "SIGNATURE_IMAGE":
            input_type = "image"
            key = row.get("suggested_portrait_key") or row.get("id")
        if canonical in ("BARCODE_PDF417", "BARCODE_CODE128"):
            input_type = "image"
            key = canonical
        if cls == "toggleable":
            input_type = "checkbox"
            key = canonical or row.get("id")

        inline_prefix = row.get("inline_prefix")
        inline_split_disabled = bool(row.get("inline_split_disabled"))
        if inline_split_disabled:
            inline_prefix = None
        out.append(
            {
                "id": row.get("id"),
                "side": side,
                "classification": cls,
                "label": row.get("label") or row.get("layer_name"),
                "placeholder": row.get("placeholder") or "",
                "key": key,
                "input_type": input_type,
                "canonical_key": canonical,
                "group_id": row.get("group_id"),
                "visible": bool(row.get("visible", True)),
                "inline_prefix": inline_prefix,
                "linked_to_canonical": linked_to,
                "hidden": hidden,
            }
        )
    return out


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


def _compose_with_toggles(psd_path: Path, side: str, toggle_layer_paths_off: List[List[str]]) -> Image.Image:
    psd = PSDImage.open(psd_path)
    for layer in psd:
        n = str(getattr(layer, "name", "")).lower()
        if side == "front" and any(x in n for x in ("back", "reverse", "reverce", "rear", "verso")):
            try:
                layer.visible = False
            except Exception:
                pass
        if side == "back" and any(x in n for x in ("front", "face", "obverse")):
            try:
                layer.visible = False
            except Exception:
                pass
    off_set = {tuple(p) for p in toggle_layer_paths_off}
    for layer in psd.descendants():
        if tuple(_layer_path(layer)) in off_set:
            try:
                layer.visible = False
            except Exception:
                pass
    return psd.composite().convert("RGBA")


@app.get("/", response_class=HTMLResponse)
def home(request: Request) -> Any:
    # Starlette API: TemplateResponse(request, name, context)
    return templates.TemplateResponse(request, "home.html", {"request": request})


@app.post("/api/scan")
async def api_scan(
    psd: UploadFile = File(...),
    state: str = Form("AL"),
    front_layer_name: Optional[str] = Form(None),
    back_layer_name: Optional[str] = Form(None),
) -> Any:
    code = state.strip().upper() or "AL"
    sid = uuid.uuid4().hex
    root = Path(tempfile.gettempdir()) / "dl_generator_web" / sid
    root.mkdir(parents=True, exist_ok=True)
    psd_path = root / "template.psd"
    psd_bytes = await psd.read()
    psd_path.write_bytes(psd_bytes)

    export_dir = root / "export"
    export_dir.mkdir(parents=True, exist_ok=True)

    candidates = extract_template_candidates(psd_path)
    # Reclassify with target state dictionary context for better suggestions.
    dict_obj = load_field_dictionary(default_dictionary_path())
    for cand in candidates.get("candidates", []):
        # retain existing candidate-level classification, but enrich label aliases by state in review defaults
        if "classification" in cand:
            cand["classification"]["state"] = code

    scan_psd_master(
        psd_path,
        export_dir,
        code,
        side="front",
        front_layer_name=front_layer_name,
        back_layer_name=back_layer_name,
    )
    scan_psd_master(
        psd_path,
        export_dir,
        code,
        side="back",
        front_layer_name=front_layer_name,
        back_layer_name=back_layer_name,
    )

    front_bg = f"export/{code.lower()}_front.png"
    back_bg = f"export/{code.lower()}_back.png"
    draft = draft_profile_from_candidates(
        code,
        candidates,
        front_background=front_bg,
        back_background=back_bg,
    )
    (root / "states.json").write_text(json.dumps(draft, indent=2), encoding="utf-8")

    _prune_sessions()
    SESSIONS[sid] = SessionData(session_id=sid, workdir=root, state_code=code, candidates=candidates)
    _load_classification(root, candidates)

    return {
        "ok": True,
        "session_id": sid,
        "state": code,
        "next_url": f"/review/{sid}",
        "candidates_summary": {
            "candidates": len(candidates.get("candidates", [])),
            "text_layers": len(candidates.get("text_layers", [])),
            "smart_objects": len(candidates.get("smart_objects", [])),
        },
    }


@app.get("/review/{session_id}", response_class=HTMLResponse)
def review_session(request: Request, session_id: str) -> Any:
    data = SESSIONS.get(session_id)
    if not data:
        raise HTTPException(status_code=404, detail="Unknown session")
    classification = _load_classification(data.workdir, data.candidates)
    return templates.TemplateResponse(
        request,
        "review.html",
        {
            "request": request,
            "session_id": session_id,
            "state": data.state_code,
            "items": classification.get("items", []),
        },
    )


@app.post("/api/session/{session_id}/classification")
async def save_classification(session_id: str, classification_json: str = Form(...)) -> Any:
    data = SESSIONS.get(session_id)
    if not data:
        raise HTTPException(status_code=404, detail="Unknown session")
    try:
        payload = json.loads(classification_json)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid classification_json: {exc}") from exc
    if not isinstance(payload, dict) or "items" not in payload:
        raise HTTPException(status_code=400, detail="classification_json must be object with items[]")
    existing = _load_classification(data.workdir, data.candidates)
    by_id = {str(x.get("id")): x for x in existing.get("items", [])}
    merged: List[Dict[str, Any]] = []
    for row in payload.get("items", []):
        rid = str(row.get("id"))
        base = dict(by_id.get(rid, {}))
        base["id"] = rid
        base["classification"] = row.get("classification", base.get("classification", "unknown"))
        base["canonical_key"] = row.get("canonical_key", base.get("canonical_key"))
        base["label"] = row.get("label", base.get("label", ""))
        base["placeholder"] = row.get("placeholder", base.get("placeholder", ""))
        if "inline_split_disabled" in row:
            base["inline_split_disabled"] = bool(row.get("inline_split_disabled"))
        if "link_unlinked" in row:
            base["link_unlinked"] = bool(row.get("link_unlinked"))
        merged.append(base)
    _classification_path(data.workdir).write_text(json.dumps({"items": merged}, indent=2), encoding="utf-8")
    return {"ok": True, "next_url": f"/app/{session_id}"}


@app.get("/app/{session_id}", response_class=HTMLResponse)
def app_session(request: Request, session_id: str) -> Any:
    data = SESSIONS.get(session_id)
    if not data:
        raise HTTPException(status_code=404, detail="Unknown session")
    classification = _load_classification(data.workdir, data.candidates)
    form_entries = _collect_form_entries(classification)
    return templates.TemplateResponse(
        request,
        "session.html",
        {
            "request": request,
            "session_id": session_id,
            "state": data.state_code,
            "candidates": data.candidates,
            "form_entries": form_entries,
        },
    )


@app.get("/api/session/{session_id}/candidates")
def api_candidates(session_id: str) -> Any:
    data = SESSIONS.get(session_id)
    if not data:
        raise HTTPException(status_code=404, detail="Unknown session")
    return data.candidates


@app.get("/api/session/{session_id}/states.json")
def api_states_file(session_id: str) -> FileResponse:
    data = SESSIONS.get(session_id)
    if not data:
        raise HTTPException(status_code=404, detail="Unknown session")
    path = data.workdir / "states.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="states.json missing")
    return FileResponse(path, filename="states.json", media_type="application/json")


@app.post("/api/session/{session_id}/render")
async def api_render(
    session_id: str,
    fields_json: str = Form(...),
    barcode_payload_json: Optional[str] = Form(None),
    portrait: Optional[UploadFile] = File(None),
    pdf417: Optional[UploadFile] = File(None),
    code128: Optional[UploadFile] = File(None),
    toggles_json: Optional[str] = Form(None),
) -> Any:
    data = SESSIONS.get(session_id)
    if not data:
        raise HTTPException(status_code=404, detail="Unknown session")

    try:
        fields = json.loads(fields_json)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid fields_json: {exc}") from exc

    barcode_payload: Dict[str, str] = {}
    if barcode_payload_json:
        try:
            raw = json.loads(barcode_payload_json)
            barcode_payload = {str(k): str(v) for k, v in raw.items()}
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid barcode_payload_json: {exc}") from exc

    portrait_path: Optional[Path] = None
    if portrait and portrait.filename:
        dest = data.workdir / "upload_portrait.png"
        dest.write_bytes(await portrait.read())
        portrait_path = dest

    barcode_images: Dict[str, Image.Image] = {}
    if pdf417 and pdf417.filename:
        img = Image.open(BytesIO(await pdf417.read())).convert("RGBA")
        barcode_images["PDF417"] = img
    if code128 and code128.filename:
        img = Image.open(BytesIO(await code128.read())).convert("RGBA")
        barcode_images["CODE128"] = img

    toggles: Dict[str, bool] = {}
    if toggles_json:
        try:
            raw_t = json.loads(toggles_json)
            if isinstance(raw_t, dict):
                toggles = {str(k): bool(v) for k, v in raw_t.items()}
        except json.JSONDecodeError:
            toggles = {}

    classification = _load_classification(data.workdir, data.candidates)
    toggle_off_paths: List[List[str]] = []
    for row in classification.get("items", []):
        if row.get("classification") != "toggleable":
            continue
        key = str(row.get("canonical_key") or row.get("id"))
        default_visible = bool(row.get("visible", True))
        selected = toggles.get(key, default_visible)
        if not selected:
            toggle_off_paths.append(list(row.get("layer_path", [])))

    psd_path = data.workdir / "template.psd"
    front_dynamic = _compose_with_toggles(psd_path, "front", toggle_off_paths)
    back_dynamic = _compose_with_toggles(psd_path, "back", toggle_off_paths)

    states = load_states(data.workdir / "states.json")
    profile = states[data.state_code]
    out_dir = data.workdir / "out"
    out_dir.mkdir(parents=True, exist_ok=True)

    bp = barcode_payload if barcode_payload else {str(k): str(v) for k, v in fields.items()}
    rendered = render_state_card(
        assets_root=data.workdir,
        profile=profile,
        values={str(k): str(v) for k, v in fields.items()},
        portrait_path=portrait_path,
        barcode_images=barcode_images or None,
        barcode_payload=bp,
        base_images={"front": front_dynamic, "back": back_dynamic},
    )
    front_path = out_dir / "front_render.png"
    back_path = out_dir / "back_render.png"
    rendered["front"].save(front_path)
    rendered["back"].save(back_path)

    return {
        "ok": True,
        "downloads": {
            "front": f"/api/session/{session_id}/download/front_render.png",
            "back": f"/api/session/{session_id}/download/back_render.png",
        },
    }


@app.get("/api/session/{session_id}/download/{filename}")
def api_download(session_id: str, filename: str) -> FileResponse:
    data = SESSIONS.get(session_id)
    if not data:
        raise HTTPException(status_code=404, detail="Unknown session")
    if filename not in ("front_render.png", "back_render.png"):
        raise HTTPException(status_code=400, detail="Invalid filename")
    path = data.workdir / "out" / filename
    if not path.exists():
        raise HTTPException(status_code=404, detail="File not generated yet")
    return FileResponse(path, filename=filename)


def run() -> None:
    import uvicorn

    uvicorn.run("dl_generator.web_app:app", host="127.0.0.1", port=8765, reload=False)
