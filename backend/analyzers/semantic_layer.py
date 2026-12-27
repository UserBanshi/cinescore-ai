"""Layer 4: Semantic Layer — Multimodal Vision Director's Checklist (OpenRouter Vision)."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Dict, List

from ..config import RUNS_DIR
from ..llm_client import OpenRouterClient, parse_json_relaxed


DIRECTOR_SYSTEM_PROMPT = """You are an elite Film Director & Music Supervisor (Spotting Session).
You receive timestamped keyframes from a film/game scene along with quantitative telemetry from 3 signal layers:
1. Visual-Color Layer (HSV, color temperature, chiaroscuro contrast, Visual Pressure Curve + start-to-end delta).
2. Kinetic Layer (Optical Flow, camera shake, shot cuts, Micro-Freeze `sudden_tension` timestamps).
3. Acoustic Layer (RMS, VAD Speech segments, Emotional Pockets, or Silent Film mode).

Your job is NOT to say generic things like "a person walks down a street".
You must connect the numbers to the DRAMATIC TRUTH of what is happening on screen, filling out the Director's Checklist:
- Facial expression & body language (tense, bewildered, predatory, serene, exhausted, triumphant).
- Shot type & spatial psychology (extreme close-up = intimacy/psychological pressure; wide shot = isolation/scale; POV = immediate vulnerability).
- Central conflict / dramatic stakes (what threatens the character, what are they waiting for, or what inner emotion dominates).
- Exact timestamped musical hitpoints (sudden cuts, freezes, impacts, mood breaks).
- Actionable musical direction (genre/style, key, mode, BPM, time signature, instrumentation palette, texture).

CRITICAL: Match the REAL mood of the video. Do NOT force horror on a calm/warm/scenic or upbeat action video, and do NOT force cheerful music on a bleak/claustrophobic horror scene.
Return STRICT JSON ONLY."""


def analyze_semantic_layer(
    client: OpenRouterClient,
    keyframes: List[Dict[str, Any]],
    visual_data: Dict[str, Any],
    kinetic_data: Dict[str, Any],
    acoustic_data: Dict[str, Any],
    duration_sec: float,
    director_note: str = "",
) -> Dict[str, Any]:
    """Run Layer 4 Vision Director analysis on stamped keyframes + Layers 1-3 telemetry."""
    stamped_paths = [Path(kf["stamped_path"]) for kf in keyframes if Path(kf["stamped_path"]).exists()]
    if not stamped_paths:
        raise RuntimeError("No stamped keyframes available for Layer 4 semantic analysis.")

    telemetry_summary = {
        "duration_sec": round(duration_sec, 2),
        "keyframe_timestamps_sec": [kf["t"] for kf in keyframes],
        "layer1_visual": {
            "averages": visual_data.get("averages"),
            "visual_pressure_delta": visual_data.get("visual_pressure_delta"),
            "palettes": visual_data.get("palettes"),
            "mood_tags": visual_data.get("mood_tags"),
        },
        "layer2_kinetic": {
            "avg_flow": kinetic_data.get("avg_flow"),
            "peak_flow": kinetic_data.get("peak_flow"),
            "camera_shake": kinetic_data.get("camera_shake"),
            "cut_timestamps": kinetic_data.get("cut_timestamps"),
            "cuts_per_10s": kinetic_data.get("cuts_per_10s"),
            "editing_pace": kinetic_data.get("editing_pace"),
            "micro_freezes": kinetic_data.get("micro_freezes"),
        },
        "layer3_acoustic": {
            "has_audio": acoustic_data.get("has_audio"),
            "mode": acoustic_data.get("mode"),
            "speech_segments": acoustic_data.get("speech_segments"),
            "emotional_pockets": acoustic_data.get("emotional_pockets"),
        },
        "user_director_note": director_note or "None",
    }

    prompt = f"""Analyze these {len(stamped_paths)} chronological keyframes (timestamps stamped at top-left) together with the quantitative 3-layer telemetry below:

```json
{json.dumps(telemetry_summary, ensure_ascii=False, indent=2)}
```

Select 2–5 narrative phrases and only the genuinely scoreable hitpoints, using timestamps relative to the start of this clip. Optical-flow pauses and shot cuts are candidates, not instructions. Prioritize a meaningful turning point or payoff and describe what the music should do there. Match the pace and ending to the picture; a softer resolution can be the climax. Do not invent timing beyond the available visual evidence.

Return a single JSON object with this schema:
{{
  "scene_summary": "2-3 vivid sentences describing the narrative & emotional truth of the scene",
  "genre_aesthetic": "e.g. PS1 psychological chamber horror / warm coastal ambient / kinetic cyber-action / melancholic indie drama",
  "keyframe_notes": [
    {{
      "t": 0.15,
      "shot_type": "close_up | medium | wide | pov | over_shoulder | extreme_wide",
      "shot_psychology": "what the framing communicates emotionally",
      "expression_and_body_language": "specific physical/facial/postural cues or environmental stillness",
      "action_and_conflict": "what is happening or threatening in this moment"
    }}
  ],
  "central_conflict": "core dramatic tension or emotional theme",
  "emotional_arc": {{
    "start": "opening emotional state (0% - 25%)",
    "turning_point": "where mood shifts, freezes, or escalates (with approx timestamp)",
    "climax": "peak dramatic moment (with timestamp)",
    "end": "closing emotional residue"
  }},
  "spotting_plan": [
    {{"start_sec": 0.0, "dramatic_function": "e.g. anticipation", "musical_change": "specific plan for harmony, density, pulse, motif and orchestration"}}
  ],
  "hitpoints": [
    {{
      "time_sec": 3.5,
      "type": "micro_freeze | impact | mood_break | emotional_swell | cut",
      "gesture": "accent | swell | release | transition",
      "description": "what visually happens at this exact second",
      "musical_cue": "exact scoring action (e.g. cut pads to sub-bass drone / hit crack+timpani / swell cello)"
    }}
  ],
  "musical_direction": {{
    "primary_mood": "1-3 words",
    "key": "e.g. D minor | C major | F# Phrygian | A Dorian",
    "bpm": 72,
    "time_sig": "4/4 or 3/4",
    "instrumentation_concept": "specific orchestral/synth/acoustic palette suited to the visual aesthetic",
    "sonic_texture": "production aesthetic (e.g. intimate dry room + tape flutter / lush wide hall / punchy tight action)"
  }}
}}"""

    cache_path = None
    if client.profile == "openrouter_free":
        cache_key = hashlib.sha256(json.dumps(
            [client.base_url, client.models_for_role("director_vision"), DIRECTOR_SYSTEM_PROMPT, prompt],
            ensure_ascii=False,
        ).encode("utf-8"))
        for path in stamped_paths:
            cache_key.update(hashlib.sha256(path.read_bytes()).digest())
        cache_path = RUNS_DIR / "_cache" / f"director_{cache_key.hexdigest()}.json"
        try:
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            if isinstance(cached, dict) and cached.get("_model_used"):
                return cached
        except (OSError, ValueError):
            pass

    raw_text, _thinking, used_model, _usage = client.chat_vision(
        role="director_vision",
        image_paths=stamped_paths,
        prompt=prompt,
        system=DIRECTOR_SYSTEM_PROMPT,
        temperature=0.25,
        max_tokens=4096,
        json_mode=True,
    )
    parsed = parse_json_relaxed(raw_text)
    for field, time_key in (("hitpoints", "time_sec"), ("spotting_plan", "start_sec")):
        events = {}
        for event in parsed.get(field) or []:
            if not isinstance(event, dict):
                continue
            try:
                at = float(event[time_key])
            except (KeyError, TypeError, ValueError):
                continue
            if math.isfinite(at) and 0 <= at < duration_sec:
                at = min(round(at, 3), duration_sec - 0.001)
                events.setdefault(at, {**event, time_key: at})
        parsed[field] = [events[at] for at in sorted(events)]
    parsed["_model_used"] = used_model
    if cache_path is not None:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=cache_path.parent, delete=False) as handle:
            tmp_path = Path(handle.name)
            json.dump(parsed, handle, ensure_ascii=False)
        try:
            tmp_path.replace(cache_path)
        finally:
            tmp_path.unlink(missing_ok=True)
    return parsed
