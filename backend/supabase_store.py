"""Backend-only Supabase PostgREST client for CineScore AI.

Uses SUPABASE_SERVICE_ROLE_KEY strictly on the server side. Never expose
Supabase credentials to frontend clients.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import httpx

from .config import SUPABASE_SERVICE_ROLE_KEY, SUPABASE_URL

logger = logging.getLogger("cinescore.supabase")

_TIMEOUT = 10.0


def is_configured() -> bool:
    return bool(SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY)


def _headers(prefer: str = "return=representation") -> Dict[str, str]:
    return {
        "apikey": SUPABASE_SERVICE_ROLE_KEY,
        "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}",
        "Content-Type": "application/json",
        "Prefer": prefer,
    }


def _url(table: str) -> str:
    return f"{SUPABASE_URL.rstrip('/')}/rest/v1/{table}"


def upsert_video(entry: Dict[str, Any]) -> None:
    if not is_configured():
        return
    video_id = entry.get("video_id")
    if not video_id:
        return
    row = {
        "video_id": video_id,
        "filename": entry.get("filename") or video_id,
        "source": "sample" if entry.get("source") == "sample" else "upload",
        "duration_sec": entry.get("duration_sec"),
        "width": entry.get("width"),
        "height": entry.get("height"),
        "fps": entry.get("fps"),
        "has_audio": bool(entry.get("has_audio", False)),
        "meta": {
            k: v
            for k, v in entry.items()
            if k not in ("video_id", "filename", "source", "duration_sec", "width", "height", "fps", "has_audio")
        },
    }
    try:
        with httpx.Client(timeout=_TIMEOUT) as client:
            r = client.post(
                _url("cinescore_videos"),
                params={"on_conflict": "video_id"},
                headers=_headers("resolution=merge-duplicates,return=minimal"),
                json=row,
            )
            if r.status_code >= 400:
                logger.warning("Supabase upsert_video failed (%s): %s", r.status_code, r.text[:200])
    except Exception as exc:
        logger.warning("Supabase upsert_video error: %s", exc)


def upsert_job(job_state: Dict[str, Any], video_id: Optional[str] = None) -> None:
    if not is_configured():
        return
    job_id = job_state.get("job_id")
    if not job_id:
        return
    best_num = job_state.get("best_take")
    takes = job_state.get("takes") or []
    best_t = next((t for t in takes if t.get("take") == best_num), None)
    best_score = best_t.get("overall_score") if isinstance(best_t, dict) else None

    row = {
        "job_id": job_id,
        "video_id": video_id,
        "video_name": job_state.get("video_name"),
        "status": job_state.get("status") or "running",
        "stage": job_state.get("stage") or "analysis",
        "start_sec": float(job_state.get("start_sec") or 0.0),
        "end_sec": float(job_state.get("end_sec") or 0.0),
        "max_rounds": int(job_state.get("max_rounds") or 3),
        "is_loop": bool(job_state.get("is_loop", False)),
        "director_note": str(job_state.get("director_note") or ""),
        "style_preset": str(job_state.get("style_preset") or "auto"),
        "density": str(job_state.get("density") or "minimal"),
        "lead_voice": str(job_state.get("lead_voice") or "auto"),
        "bpm_override": job_state.get("bpm_override"),
        "keep_source_audio": bool(job_state.get("keep_source_audio", False)),
        "profile": job_state.get("profile"),
        "best_take": best_num,
        "best_score": best_score,
        "quality_passed": bool(job_state.get("quality_passed", False)),
        "elapsed_sec": job_state.get("elapsed_sec"),
        "error": job_state.get("error"),
        "payload": job_state,
    }
    try:
        with httpx.Client(timeout=_TIMEOUT) as client:
            r = client.post(
                _url("cinescore_jobs"),
                params={"on_conflict": "job_id"},
                headers=_headers("resolution=merge-duplicates,return=minimal"),
                json=row,
            )
            if r.status_code >= 400:
                logger.warning("Supabase upsert_job failed (%s): %s", r.status_code, r.text[:200])
    except Exception as exc:
        logger.warning("Supabase upsert_job error: %s", exc)


def list_jobs(limit: int = 25) -> Optional[List[Dict[str, Any]]]:
    if not is_configured():
        return None
    try:
        with httpx.Client(timeout=_TIMEOUT) as client:
            r = client.get(
                _url("cinescore_jobs"),
                params={
                    "select": "job_id,status,stage,video_name,start_sec,end_sec,best_take,best_score,created_at,profile",
                    "order": "created_at.desc",
                    "limit": str(max(1, min(limit, 100))),
                },
                headers=_headers("return=representation"),
            )
            if r.status_code >= 400:
                return None
            return r.json()
    except Exception:
        return None


def get_job(job_id: str) -> Optional[Dict[str, Any]]:
    if not is_configured():
        return None
    try:
        with httpx.Client(timeout=_TIMEOUT) as client:
            r = client.get(
                _url("cinescore_jobs"),
                params={"job_id": f"eq.{job_id}", "select": "payload", "limit": "1"},
                headers=_headers("return=representation"),
            )
            if r.status_code >= 400:
                return None
            rows = r.json()
            if rows and isinstance(rows[0], dict) and rows[0].get("payload"):
                return rows[0]["payload"]
            return None
    except Exception:
        return None


def ping() -> bool:
    if not is_configured():
        return False
    try:
        with httpx.Client(timeout=5.0) as client:
            r = client.get(
                _url("cinescore_jobs"),
                params={"select": "job_id", "limit": "1"},
                headers=_headers("return=representation"),
            )
            return r.status_code < 400
    except Exception:
        return False
