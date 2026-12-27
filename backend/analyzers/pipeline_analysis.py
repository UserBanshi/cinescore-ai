"""Unified 4-Layer Video Analysis Pipeline (Visual + Kinetic + Acoustic + Semantic Director)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from ..llm_client import OpenRouterClient
from .acoustic_layer import analyze_acoustic_layer
from .kinetic_layer import analyze_kinetic_layer
from .semantic_layer import analyze_semantic_layer
from .video_utils import extract_segment, select_smart_keyframes
from .visual_layer import analyze_visual_layer


def run_4layer_analysis(
    video_path: Path,
    start_sec: float,
    end_sec: float,
    run_dir: Path,
    client: Optional[OpenRouterClient] = None,
    director_note: str = "",
    skip_vision: bool = False,
    emit: Optional[Callable[[str, Dict[str, Any]], None]] = None,
) -> Dict[str, Any]:
    """Execute segment extraction + all 4 telemetry layers and persist scene_analysis.json."""
    run_dir.mkdir(parents=True, exist_ok=True)
    seg_dir = run_dir / "segment"
    kf_dir = run_dir / "keyframes"
    seg_mp4 = seg_dir / "segment.mp4"
    seg_wav = seg_dir / "original_audio.wav"

    def _log(stage: str, payload: Dict[str, Any]) -> None:
        if emit:
            emit(stage, payload)

    _log("extracting_segment", {"start_sec": start_sec, "end_sec": end_sec})
    seg_info = extract_segment(video_path, start_sec, end_sec, seg_mp4, seg_wav)
    dur = seg_info["duration_sec"]

    _log("analyzing_layer1_visual", {"duration_sec": dur})
    visual_data = analyze_visual_layer(seg_mp4, sample_fps=4.0)

    _log("analyzing_layer2_kinetic", {"duration_sec": dur})
    kinetic_data = analyze_kinetic_layer(seg_mp4, sample_fps=6.0)

    _log("analyzing_layer3_acoustic", {"has_audio": seg_info["has_audio"]})
    acoustic_data = analyze_acoustic_layer(
        Path(seg_info["segment_wav"]) if seg_info["segment_wav"] else None,
        duration_sec=dur,
        kinetic_data=kinetic_data,
    )

    keyframes = select_smart_keyframes(seg_mp4, visual_data, kinetic_data, kf_dir, max_frames=8)

    if skip_vision:
        semantic_data = {
            "scene_summary": "Vision skipped (local telemetry-only dry run).",
            "genre_aesthetic": "cinematic",
            "keyframe_notes": [],
            "central_conflict": "Derived from L1-L3 telemetry",
            "emotional_arc": {
                "start": visual_data["visual_pressure_delta"]["trajectory"],
                "turning_point": "mid-scene",
                "climax": "late-scene",
                "end": "resolution",
            },
            "hitpoints": [
                {
                    "time_sec": mf["start_sec"],
                    "type": "micro_freeze",
                    "description": "Detected optical flow micro-freeze",
                    "musical_cue": "Drop mids/highs to sub-bass drone",
                }
                for mf in kinetic_data.get("micro_freezes", [])
            ],
            "musical_direction": {
                "primary_mood": "atmospheric tension",
                "key": "D minor",
                "bpm": 76,
                "time_sig": "4/4",
                "instrumentation_concept": "Sub bass, cello, brittle piano, atmospheric pad",
                "sonic_texture": "dark chamber room",
            },
            "_model_used": "skipped",
        }
    else:
        if client is None:
            client = OpenRouterClient()
        _log("analyzing_layer4_semantic", {"keyframes": len(keyframes)})
        try:
            semantic_data = analyze_semantic_layer(
                client=client,
                keyframes=keyframes,
                visual_data=visual_data,
                kinetic_data=kinetic_data,
                acoustic_data=acoustic_data,
                duration_sec=dur,
                director_note=director_note,
            )
        except Exception as exc:
            _log("layer4_semantic_fallback", {"error": str(exc)[:240]})
            cuts = kinetic_data.get("cut_timestamps", []) or []
            freezes = kinetic_data.get("micro_freezes", []) or []
            hitpoints = [
                {
                    "time_sec": mf["start_sec"],
                    "type": "micro_freeze",
                    "gesture": "release",
                    "description": "Detected optical flow micro-freeze",
                    "musical_cue": "Soften texture into held breath",
                }
                for mf in freezes[:4]
            ] + [
                {
                    "time_sec": float(ct),
                    "type": "cut",
                    "gesture": "transition",
                    "description": "Detected shot cut",
                    "musical_cue": "Shift harmony or register",
                }
                for ct in cuts[:4]
            ]
            hitpoints.sort(key=lambda h: float(h["time_sec"]))
            semantic_data = {
                "scene_summary": director_note or "Scene derived from local L1-L3 visual, kinetic, and acoustic telemetry (vision API unavailable).",
                "genre_aesthetic": "organic_cinematic",
                "keyframe_notes": [],
                "central_conflict": "Derived from L1-L3 telemetry",
                "emotional_arc": {
                    "start": visual_data["visual_pressure_delta"]["trajectory"],
                    "turning_point": f"{dur * 0.35:.1f}s",
                    "climax": f"{dur * 0.72:.1f}s",
                    "end": "resolution",
                },
                "spotting_plan": [
                    {"start_sec": 0.0, "label": "Act I — Opening"},
                    {"start_sec": round(dur * 0.32, 2), "label": "Act II — Build"},
                    {"start_sec": round(dur * 0.72, 2), "label": "Act III — Climax & Release"},
                ],
                "hitpoints": hitpoints,
                "musical_direction": {
                    "primary_mood": (visual_data.get("mood_tags") or ["atmospheric"])[0],
                    "key": "E minor",
                    "bpm": 72,
                    "time_sig": "4/4",
                    "instrumentation_concept": "Live multi-sampled acoustic guitars, upright bass, solo cello, dark piano",
                    "sonic_texture": "intimate warm hall",
                },
                "_model_used": f"local_telemetry_fallback ({type(exc).__name__})",
            }

    analysis = {
        "segment": seg_info,
        "director_note": director_note,
        "layer1_visual": visual_data,
        "layer2_kinetic": kinetic_data,
        "layer3_acoustic": acoustic_data,
        "keyframes": keyframes,
        "layer4_semantic": semantic_data,
    }
    (run_dir / "scene_analysis.json").write_text(
        json.dumps(analysis, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    _log("analysis_complete", {
        "duration_sec": dur,
        "trajectory": visual_data["visual_pressure_delta"]["trajectory"],
        "micro_freezes": len(kinetic_data["micro_freezes"]),
        "acoustic_mode": acoustic_data["mode"],
    })
    return analysis
