from __future__ import annotations

import json
import shutil
from io import BytesIO
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.templating import Jinja2Templates
from PIL import Image
from starlette.requests import Request

from dl_generator.candidates import draft_profile_from_candidates, extract_template_candidates
from dl_generator.config import load_states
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

    return {
        "ok": True,
        "session_id": sid,
        "state": code,
        "next_url": f"/app/{sid}",
        "candidates_summary": {
            "text_layers": len(candidates.get("text_layers", [])),
            "smart_objects": len(candidates.get("smart_objects", [])),
        },
    }


@app.get("/app/{session_id}", response_class=HTMLResponse)
def app_session(request: Request, session_id: str) -> Any:
    data = SESSIONS.get(session_id)
    if not data:
        raise HTTPException(status_code=404, detail="Unknown session")
    return templates.TemplateResponse(
        request,
        "session.html",
        {
            "request": request,
            "session_id": session_id,
            "state": data.state_code,
            "candidates": data.candidates,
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
