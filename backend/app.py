"""CineScore AI — FastAPI Studio Server (Upload, Segment Trimmer, SSE Job Runner, Downloads)."""
from __future__ import annotations

import json
import mimetypes
import queue
import shutil
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .ai.orchestrator import run_scoring_job
from .analyzers.video_utils import generate_filmstrip, probe_video
from .config import (
    ALLOWED_ORIGINS,
    ALLOW_RUNTIME_KEY_UPDATE,
    FL_EXE,
    FL_PATCHES_DIR,
    FRONTEND_DIR,
    MAX_UPLOAD_MB,
    RUNS_DIR,
    SAMPLES_DIR,
    SERVE_FRONTEND,
    UPLOADS_DIR,
    get_public_config,
    save_runtime_config,
)
from . import supabase_store

app = FastAPI(
    title="CineScore AI Studio API",
    version="1.0.0",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)

if SERVE_FRONTEND and FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


_JOB_LOCK = threading.Lock()
_JOB_EVENT_HISTORY: Dict[str, List[Dict[str, Any]]] = {}
_JOB_SUBSCRIBERS: Dict[str, List[queue.Queue]] = {}


def _resolve_video_path(video_id: str) -> Path:
    if video_id.startswith("sample_"):
        name = video_id[len("sample_") :]
        p = (SAMPLES_DIR / name).resolve()
        if p.parent == SAMPLES_DIR.resolve() and p.exists():
            return p
    elif video_id.startswith("upload_"):
        name = video_id[len("upload_") :]
        p = (UPLOADS_DIR / name).resolve()
        if p.parent == UPLOADS_DIR.resolve() and p.exists():
            return p
    raise HTTPException(status_code=404, detail=f"Video not found: {video_id}")


def _video_entry(video_id: str, path: Path) -> Dict[str, Any]:
    cache_dir = RUNS_DIR / "_cache" / video_id
    cache_dir.mkdir(parents=True, exist_ok=True)
    meta_file = cache_dir / "meta.json"
    if meta_file.exists():
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
    else:
        meta = probe_video(path)
        meta_file.write_text(json.dumps(meta, indent=2), encoding="utf-8")

    thumbs = generate_filmstrip(path, cache_dir / "filmstrip", count=12)
    return {
        "video_id": video_id,
        "filename": path.name,
        "source": "sample" if video_id.startswith("sample_") else "upload",
        "stream_url": f"/api/video/{video_id}",
        "filmstrip_urls": [f"/api/video/{video_id}/filmstrip/{t}" for t in thumbs],
        **meta,
    }


def _emit_job_event(job_id: str, event_type: str, data: Dict[str, Any]) -> None:
    msg = {"event": event_type, "data": data, "ts": round(time.time(), 3)}
    with _JOB_LOCK:
        _JOB_EVENT_HISTORY.setdefault(job_id, []).append(msg)
        subs = list(_JOB_SUBSCRIBERS.get(job_id, []))
    for q in subs:
        q.put(msg)


def _range_file_response(file_path: Path, request: Request) -> StreamingResponse | FileResponse:
    if not file_path.exists() or not file_path.is_file():
        raise HTTPException(status_code=404, detail="File not found")

    mime, _ = mimetypes.guess_type(str(file_path))
    media_type = mime or "application/octet-stream"
    file_size = file_path.stat().st_size
    range_header = request.headers.get("range")

    if not range_header:
        return FileResponse(path=str(file_path), media_type=media_type)

    try:
        unit, rng = range_header.strip().split("=", 1)
        if unit != "bytes":
            raise ValueError
        start_str, end_str = rng.split("-", 1)
        start = int(start_str) if start_str else 0
        end = int(end_str) if end_str else file_size - 1
        start = max(0, min(start, file_size - 1))
        end = max(start, min(end, file_size - 1))
    except Exception:
        return FileResponse(path=str(file_path), media_type=media_type)

    chunk_len = end - start + 1

    def iter_file():
        with open(file_path, "rb") as f:
            f.seek(start)
            remaining = chunk_len
            while remaining > 0:
                buf = f.read(min(65536, remaining))
                if not buf:
                    break
                remaining -= len(buf)
                yield buf

    headers = {
        "Content-Range": f"bytes {start}-{end}/{file_size}",
        "Accept-Ranges": "bytes",
        "Content-Length": str(chunk_len),
    }
    return StreamingResponse(iter_file(), status_code=206, media_type=media_type, headers=headers)


class ConfigUpdateReq(BaseModel):
    api_key: Optional[str] = None
    model_profile: Optional[str] = None


class CreateJobReq(BaseModel):
    video_id: str
    start_sec: float = Field(0.0, ge=0.0)
    end_sec: float = Field(0.0, ge=0.0)
    max_rounds: int = Field(3, ge=1, le=4)
    is_loop: bool = False
    director_note: str = ""
    style_preset: str = "auto"
    density: str = "minimal"
    lead_voice: str = "auto"
    bpm_override: Optional[float] = Field(None, ge=0.0, le=160.0)
    keep_source_audio: bool = False
    model_profile: Optional[str] = None


@app.get("/api/health")
def api_health() -> Dict[str, Any]:
    inst_dir = FL_PATCHES_DIR / "Packs" / "Instruments"
    samples_ready = inst_dir.exists() and any(inst_dir.rglob("*.wav"))
    return {
        "status": "ok",
        "supabase_configured": supabase_store.is_configured(),
        "supabase_ok": supabase_store.ping(),
        "samples_ready": samples_ready,
        "fl_studio_installed": FL_EXE.exists(),
        "renderer_mode": "fl_multisample" if samples_ready else "standalone_synth",
    }


@app.get("/favicon.svg", include_in_schema=False)
def favicon_svg():
    icon = FRONTEND_DIR / "favicon.svg"
    if not icon.exists():
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(str(icon), media_type="image/svg+xml")


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    if not SERVE_FRONTEND:
        raise HTTPException(status_code=404, detail="Frontend is served separately")
    idx_file = FRONTEND_DIR / "index.html"
    if not idx_file.exists():
        return HTMLResponse("<h1>CineScore AI Frontend missing</h1>", status_code=500)
    return HTMLResponse(idx_file.read_text(encoding="utf-8"))


@app.get("/api/config")
def api_get_config() -> Dict[str, Any]:
    return get_public_config()


@app.post("/api/config")
def api_update_config(req: ConfigUpdateReq) -> Dict[str, Any]:
    if req.api_key and not ALLOW_RUNTIME_KEY_UPDATE:
        raise HTTPException(status_code=403, detail="API keys are managed strictly on the server.")
    return save_runtime_config(api_key=req.api_key if ALLOW_RUNTIME_KEY_UPDATE else None, profile=req.model_profile)


@app.get("/api/samples")
def api_list_samples() -> Dict[str, Any]:
    items = []
    for p in sorted(SAMPLES_DIR.glob("*.mp4")):
        items.append(_video_entry(f"sample_{p.name}", p))
    for p in sorted(UPLOADS_DIR.glob("*.mp4")):
        items.append(_video_entry(f"upload_{p.name}", p))
    return {"videos": items}


@app.post("/api/upload")
async def api_upload_video(file: UploadFile = File(...)) -> Dict[str, Any]:
    orig_name = Path(file.filename or "video.mp4").name
    safe_stem = "".join(c if c.isalnum() or c in "-_" else "_" for c in Path(orig_name).stem)[:40]
    ext = Path(orig_name).suffix.lower() or ".mp4"
    if ext not in (".mp4", ".mov", ".webm", ".mkv", ".avi"):
        raise HTTPException(status_code=400, detail="Unsupported video extension.")
    fname = f"{safe_stem}_{uuid.uuid4().hex[:6]}.mp4"
    dest = UPLOADS_DIR / fname

    tmp_raw = UPLOADS_DIR / f"_raw_{uuid.uuid4().hex[:6]}{ext}"
    max_bytes = MAX_UPLOAD_MB * 1024 * 1024
    written = 0
    try:
        with open(tmp_raw, "wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                written += len(chunk)
                if written > max_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f"Uploaded video exceeds the {MAX_UPLOAD_MB} MB limit.",
                    )
                out.write(chunk)
    except HTTPException:
        tmp_raw.unlink(missing_ok=True)
        raise

    if ext != ".mp4":
        import subprocess
        from .config import get_ffmpeg_exe
        res = subprocess.run(
            [
                get_ffmpeg_exe(), "-y", "-i", str(tmp_raw),
                "-c:v", "libx264", "-preset", "fast", "-crf", "21", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-movflags", "+faststart", str(dest),
            ],
            capture_output=True, text=True, timeout=120,
        )
        tmp_raw.unlink(missing_ok=True)
        if res.returncode != 0 or not dest.exists():
            raise HTTPException(status_code=400, detail=f"Video transcode failed: {res.stderr[:300]}")
    else:
        tmp_raw.rename(dest)

    entry = _video_entry(f"upload_{fname}", dest)
    supabase_store.upsert_video(entry)
    return entry


@app.get("/api/video/{video_id}")
def api_stream_video(video_id: str, request: Request):
    path = _resolve_video_path(video_id)
    return _range_file_response(path, request)


@app.get("/api/video/{video_id}/filmstrip/{thumb_name}")
def api_get_filmstrip_thumb(video_id: str, thumb_name: str):
    _resolve_video_path(video_id)
    safe = Path(thumb_name).name
    thumb_path = RUNS_DIR / "_cache" / video_id / "filmstrip" / safe
    if not thumb_path.exists():
        raise HTTPException(status_code=404, detail="Thumbnail not found")
    return FileResponse(str(thumb_path), media_type="image/jpeg")


@app.post("/api/jobs")
def api_create_job(req: CreateJobReq) -> Dict[str, Any]:
    import os
    cfg = get_public_config()
    local_only = os.environ.get("CINESCORE_LOCAL_COMPOSER", "0").strip() == "1"
    if not cfg["has_api_key"] and not local_only:
        provider = "NVIDIA NIM" if cfg.get("model_profile") == "nvidia_nim" else "OpenRouter"
        raise HTTPException(
            status_code=400,
            detail=f"{provider} API key is missing. Configure it in .env or Studio Settings first.",
        )
    video_path = _resolve_video_path(req.video_id)
    meta = probe_video(video_path)
    dur = float(meta["duration_sec"])
    s = max(0.0, min(req.start_sec, max(0.0, dur - 1.0)))
    e = float(req.end_sec) if req.end_sec > s + 0.5 else dur
    e = min(dur, e)

    job_id = f"job_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    run_dir = RUNS_DIR / job_id

    with _JOB_LOCK:
        _JOB_EVENT_HISTORY[job_id] = []
        _JOB_SUBSCRIBERS[job_id] = []

    def _worker():
        try:
            result = run_scoring_job(
                job_id=job_id,
                video_path=video_path,
                start_sec=s,
                end_sec=e,
                run_dir=run_dir,
                max_rounds=req.max_rounds,
                is_loop=req.is_loop,
                director_note=req.director_note,
                style_preset=req.style_preset,
                density=req.density,
                lead_voice=req.lead_voice,
                bpm_override=req.bpm_override,
                keep_source_audio=req.keep_source_audio,
                profile=req.model_profile,
                emit=lambda ev, payload: _emit_job_event(job_id, ev, payload),
            )
            supabase_store.upsert_job(result, video_id=req.video_id)
        except Exception as exc:
            _emit_job_event(job_id, "error", {"error": str(exc)})
            jf = run_dir / "job.json"
            if jf.exists():
                try:
                    supabase_store.upsert_job(json.loads(jf.read_text(encoding="utf-8")), video_id=req.video_id)
                except Exception:
                    pass

    t = threading.Thread(target=_worker, daemon=True)
    t.start()

    return {
        "job_id": job_id,
        "status": "running",
        "start_sec": round(s, 2),
        "end_sec": round(e, 2),
    }


@app.get("/api/jobs")
def api_list_jobs() -> Dict[str, Any]:
    sb_jobs = supabase_store.list_jobs(limit=25)
    if sb_jobs is not None:
        return {"jobs": sb_jobs}
    jobs = []
    for p in sorted(RUNS_DIR.iterdir(), reverse=True):
        if not p.is_dir() or p.name.startswith("_"):
            continue
        jf = p / "job.json"
        if not jf.exists():
            continue
        try:
            d = json.loads(jf.read_text(encoding="utf-8"))
            best_num = d.get("best_take")
            best_t = next((t for t in d.get("takes", []) if t.get("take") == best_num), None)
            jobs.append({
                "job_id": d.get("job_id", p.name),
                "status": d.get("status"),
                "stage": d.get("stage"),
                "video_name": d.get("video_name"),
                "start_sec": d.get("start_sec"),
                "end_sec": d.get("end_sec"),
                "best_take": best_num,
                "best_score": best_t.get("overall_score") if best_t else None,
                "created_at": d.get("created_at"),
                "profile": d.get("profile"),
            })
        except Exception:
            continue
    return {"jobs": jobs[:25]}


@app.get("/api/jobs/{job_id}")
def api_get_job(job_id: str) -> JSONResponse:
    safe_id = Path(job_id).name
    jf = RUNS_DIR / safe_id / "job.json"
    if jf.exists():
        return JSONResponse(json.loads(jf.read_text(encoding="utf-8")))
    sb_job = supabase_store.get_job(safe_id)
    if sb_job is not None:
        return JSONResponse(sb_job)
    raise HTTPException(status_code=404, detail="Job not found")


@app.get("/api/jobs/{job_id}/events")
def api_job_events(job_id: str):
    safe_id = Path(job_id).name
    q: queue.Queue = queue.Queue()
    with _JOB_LOCK:
        history = list(_JOB_EVENT_HISTORY.get(safe_id, []))
        _JOB_SUBSCRIBERS.setdefault(safe_id, []).append(q)

    def stream():
        try:
            for item in history:
                yield f"event: {item['event']}\ndata: {json.dumps(item['data'], ensure_ascii=False)}\n\n"
                if item["event"] in ("completed", "error"):
                    return
            while True:
                try:
                    item = q.get(timeout=15.0)
                    yield f"event: {item['event']}\ndata: {json.dumps(item['data'], ensure_ascii=False)}\n\n"
                    if item["event"] in ("completed", "error"):
                        return
                except queue.Empty:
                    yield ": keepalive\n\n"
        finally:
            with _JOB_LOCK:
                subs = _JOB_SUBSCRIBERS.get(safe_id, [])
                if q in subs:
                    subs.remove(q)

    return StreamingResponse(stream(), media_type="text/event-stream")


@app.get("/api/jobs/{job_id}/artifact/{relpath:path}")
def api_get_artifact(job_id: str, relpath: str, request: Request):
    safe_id = Path(job_id).name
    run_dir = (RUNS_DIR / safe_id).resolve()
    target = (run_dir / relpath).resolve()
    if not target.is_relative_to(run_dir) or not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="Artifact not found")

    if target.suffix.lower() in (".mp4", ".wav", ".mp3"):
        return _range_file_response(target, request)

    download_name = target.name if target.suffix.lower() in (".flp", ".mid", ".zip") else None
    return FileResponse(
        path=str(target),
        filename=download_name,
    )
