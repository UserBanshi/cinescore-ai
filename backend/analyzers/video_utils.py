"""Video probing, FFmpeg segment extraction, filmstrip thumbnails, and smart keyframe selection."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np

from ..config import get_ffmpeg_exe


def _imwrite_unicode(path: Path, frame: np.ndarray, quality: int = 88) -> bool:
    """Write image safely to paths containing non-ASCII/Cyrillic characters on Windows."""
    ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok or buf is None:
        return False
    Path(path).write_bytes(buf.tobytes())
    return True


def probe_video(video_path: Path) -> Dict[str, Any]:
    """Probe video metadata (width, height, fps, duration, has_audio) using OpenCV + FFmpeg."""
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video file: {video_path}")
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 24.0)
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
    cap.release()

    duration = (frame_count / fps) if (fps > 0 and frame_count > 0) else 0.0

    ffmpeg = get_ffmpeg_exe()
    res = subprocess.run([ffmpeg, "-i", str(video_path)], capture_output=True, text=True, timeout=20)
    has_audio = "Audio:" in (res.stderr or "")

    return {
        "width": width,
        "height": height,
        "fps": round(fps, 3),
        "frame_count": frame_count,
        "duration_sec": round(duration, 3),
        "has_audio": has_audio,
    }


def extract_segment(
    video_path: Path,
    start_sec: float,
    end_sec: float,
    out_mp4: Path,
    out_wav: Optional[Path] = None,
) -> Dict[str, Any]:
    """Extract [start_sec, end_sec] as browser-playable H.264 MP4 and optional 22.05kHz mono WAV."""
    meta = probe_video(video_path)
    total_dur = meta["duration_sec"]
    s = max(0.0, float(start_sec))
    e = float(end_sec) if end_sec > 0 else total_dur
    e = min(total_dur, max(s + 1.0, e))
    seg_dur = round(e - s, 3)

    ffmpeg = get_ffmpeg_exe()
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    is_full_mp4 = video_path.suffix.lower() == ".mp4" and s <= 0.15 and abs(seg_dur - total_dur) <= 0.6
    copied_ok = False
    if is_full_mp4:
        cmd_copy = [
            ffmpeg, "-y",
            "-i", str(video_path),
            "-map", "0:v:0", "-map", "0:a:0?",
            "-c", "copy",
            "-movflags", "+faststart",
            str(out_mp4),
        ]
        rc = subprocess.run(cmd_copy, capture_output=True, text=True, timeout=120)
        if rc.returncode == 0 and out_mp4.exists() and out_mp4.stat().st_size > 1000:
            copied_ok = True

    if not copied_ok:
        cmd_v = [
            ffmpeg, "-y",
            "-ss", f"{s:.3f}",
            "-t", f"{seg_dur:.3f}",
            "-i", str(video_path),
            "-map", "0:v:0", "-map", "0:a:0?", "-c:a", "aac", "-b:a", "192k",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            str(out_mp4),
        ]
        re_timeout = max(240, int(seg_dur * 3.5))
        rv = subprocess.run(cmd_v, capture_output=True, text=True, timeout=re_timeout)
        if rv.returncode != 0 or not out_mp4.exists():
            raise RuntimeError(f"FFmpeg segment extract failed: {rv.stderr[:400]}")

    has_audio_extracted = False
    if meta["has_audio"] and out_wav is not None:
        cmd_a = [
            ffmpeg, "-y",
            "-ss", f"{s:.3f}",
            "-t", f"{seg_dur:.3f}",
            "-i", str(video_path),
            "-vn",
            "-ac", "1", "-ar", "22050", "-c:a", "pcm_s16le",
            str(out_wav),
        ]
        ra = subprocess.run(cmd_a, capture_output=True, text=True, timeout=120)
        if ra.returncode == 0 and out_wav.exists() and out_wav.stat().st_size > 200:
            has_audio_extracted = True

    seg_meta = probe_video(out_mp4)
    return {
        "segment_mp4": str(out_mp4),
        "segment_wav": str(out_wav) if has_audio_extracted and out_wav else None,
        "start_sec": round(s, 3),
        "end_sec": round(s + seg_meta["duration_sec"], 3),
        "duration_sec": seg_meta["duration_sec"],
        "width": seg_meta["width"],
        "height": seg_meta["height"],
        "fps": seg_meta["fps"],
        "has_audio": has_audio_extracted,
    }


def generate_filmstrip(video_path: Path, out_dir: Path, count: int = 12) -> List[str]:
    """Generate evenly spaced JPEG thumbnails for Web UI timeline scrubber."""
    out_dir.mkdir(parents=True, exist_ok=True)
    existing = sorted(out_dir.glob("thumb_*.jpg"))
    if len(existing) >= count:
        return [p.name for p in existing[:count]]

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return []
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    if total <= 0:
        cap.release()
        return []

    names: List[str] = []
    indices = np.linspace(0, max(0, total - 1), count, dtype=int)
    for i, fidx in enumerate(indices):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(fidx))
        ok, frame = cap.read()
        if not ok or frame is None:
            continue
        h, w = frame.shape[:2]
        tw = 180
        th = max(60, int(round(h * (tw / max(1, w)))))
        small = cv2.resize(frame, (tw, th), interpolation=cv2.INTER_AREA)
        fname = f"thumb_{i:02d}.jpg"
        if _imwrite_unicode(out_dir / fname, small, quality=80):
            names.append(fname)
    cap.release()
    return names


def select_smart_keyframes(
    segment_mp4: Path,
    visual_data: Dict[str, Any],
    kinetic_data: Dict[str, Any],
    out_dir: Path,
    max_frames: int = 6,
) -> List[Dict[str, Any]]:
    """
    Pick informative keyframes (start, end, micro-freeze, peak motion, max pressure shift, cuts)
    and write both clean JPEGs (Web UI) and timestamp-watermarked JPEGs (Vision LLM).
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(str(segment_mp4))
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open segment for keyframes: {segment_mp4}")

    fps = float(cap.get(cv2.CAP_PROP_FPS) or 24.0)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 1)
    dur = total_frames / max(1.0, fps)

    candidates: List[Tuple[float, str]] = [
        (0.15 if dur > 0.5 else 0.0, "scene_start"),
        (max(0.0, dur - 0.2), "scene_end"),
    ]

    vis_tl = visual_data.get("timeline", [])
    cuts = kinetic_data.get("cut_timestamps", [])
    if len(vis_tl) >= 2:
        best_jump = 0.0
        best_t = None
        for i in range(1, len(vis_tl)):
            db = abs(float(vis_tl[i].get("brightness", 0)) - float(vis_tl[i - 1].get("brightness", 0)))
            dt_temp = abs(float(vis_tl[i].get("temperature", 0)) - float(vis_tl[i - 1].get("temperature", 0)))
            score = db + 0.5 * dt_temp
            if score > best_jump:
                best_jump = score
                best_t = float(vis_tl[i]["t"])
        if best_t is not None and best_jump >= 0.18:
            snapped = min(cuts, key=lambda c: abs(c - best_t)) if cuts else best_t
            if cuts and abs(snapped - best_t) <= 0.45:
                best_t = float(snapped)
            visual_data.setdefault("visual_pressure_delta", {})["major_switch_sec"] = round(best_t, 2)
            candidates.append((min(dur - 0.1, best_t + 0.08), "major_scene_switch"))

    flow_tl = kinetic_data.get("timeline", [])
    action_frames = [point for point in flow_tl if not point.get("is_cut")]
    if action_frames:
        peak_pt = max(action_frames, key=lambda x: x["flow"])
        candidates.append((peak_pt["t"], "peak_motion"))

    for mf in kinetic_data.get("micro_freezes", [])[:2]:
        candidates.append((mf["start_sec"] + 0.1, "micro_freeze_sudden_tension"))

    min_gap = max(0.8, dur / (max_frames + 1.5))
    selected: List[Tuple[float, str]] = []
    for t, reason in candidates:
        t = max(0.0, min(dur - 0.05, t))
        if all(abs(t - st) >= min_gap * 0.75 for st, _ in selected):
            selected.append((t, reason))

    remaining = [(min(dur - 0.15, ct + 0.2), "shot_cut") for ct in cuts]
    remaining.extend((float(t), "narrative_beat") for t in np.linspace(0.1 * dur, 0.9 * dur, max_frames))
    while remaining and len(selected) < max_frames:
        best_idx = max(range(len(remaining)), key=lambda i: min(abs(remaining[i][0] - st) for st, _ in selected))
        t, reason = remaining.pop(best_idx)
        if all(abs(t - st) >= min_gap * 0.70 for st, _ in selected):
            selected.append((t, reason))

    selected.sort(key=lambda x: x[0])
    selected = selected[:max_frames]

    keyframes: List[Dict[str, Any]] = []
    for idx, (t, reason) in enumerate(selected):
        f_idx = max(0, min(total_frames - 1, int(round(t * fps))))
        cap.set(cv2.CAP_PROP_POS_FRAMES, f_idx)
        ok, frame = cap.read()
        if not ok or frame is None:
            continue
        t = f_idx / fps

        h, w = frame.shape[:2]
        if w > 640:
            nh = int(round(h * (640 / w)))
            frame = cv2.resize(frame, (640, nh), interpolation=cv2.INTER_AREA)

        clean_path = out_dir / f"kf_{idx:02d}_clean.jpg"
        stamped_path = out_dir / f"kf_{idx:02d}_stamped.jpg"
        _imwrite_unicode(clean_path, frame, quality=88)

        stamped = frame.copy()
        label = f"t={t:.2f}s | {reason}"
        cv2.rectangle(stamped, (6, 6), (12 + len(label) * 9, 30), (10, 12, 18), -1)
        cv2.putText(
            stamped, label, (10, 23), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (245, 200, 75), 1, cv2.LINE_AA
        )
        _imwrite_unicode(stamped_path, stamped, quality=88)

        keyframes.append({
            "index": idx,
            "t": round(t, 2),
            "reason": reason,
            "clean_file": clean_path.name,
            "clean_path": str(clean_path),
            "stamped_path": str(stamped_path),
        })

    cap.release()
    return keyframes
