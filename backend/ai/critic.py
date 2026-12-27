"""Independent Dual-Model Critic: Audio-Listening Ear (or Librosa Spectral Ear on Free Tier) + Cross-Modal Vision Judge."""
from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..config import get_ffmpeg_exe
from ..llm_client import OpenRouterClient, parse_json_relaxed
from ..music.audio_qa import build_local_musical_ear_report
from ..music.flp_engine import CueSpec
from ..music.music_dsl import (
    CompositionContext,
    audit_compose_arrangement,
)
from ..music.score_plan import release_windows, scoring_events
from .prompts import (
    AUDIO_CRITIC_SYSTEM_PROMPT,
    AUDIO_CRITIC_USER_PROMPT,
    JUDGE_CRITIC_SYSTEM_PROMPT,
)

QUALITY_TARGET = 9.0
RUBRIC_NAMES = (
    "mood_alignment", "narrative_arc_and_sync", "micro_freeze_and_kinetics",
    "acoustic_and_speech_space", "musicality_and_motif", "production_and_mix",
)


def evaluate_local_take(
    scene_analysis: Dict[str, Any],
    audio_qa: Dict[str, Any],
    audio_wav_path: Path,
    cue_spec: CueSpec,
    take_num: int,
) -> Dict[str, Any]:
    """Use scored events and the rendered signal to compare plans with the same scene."""
    ctx = CompositionContext(scene_analysis, is_loop=cue_spec.is_loop)
    notes = [
        (ctx.beat_to_sec(note.start_beat, cue_spec.bpm), ctx.beat_to_sec(note.start_beat + note.duration_beats, cue_spec.bpm))
        for track in cue_spec.tracks for note in track.notes
    ]
    levels = {round(event["time_sec"], 3): event for event in audio_qa["hitpoint_levels"]}
    releases = dict(release_windows(ctx))
    issues, suggestions, event_results = [], [], []
    for at, gesture in scoring_events(ctx):
        level = levels.get(round(at, 3), {})
        before = level.get("before_dbfs")
        measured = level.get("release_dbfs" if gesture == "release" else "attack_dbfs")
        delta = round(measured - before, 1) if before is not None and measured is not None else None
        if gesture == "release":
            end = releases[at]
            aligned = not any(start < end - 0.012 and finish > at + 0.026 for start, finish in notes)
            audible = delta is None or end - at < 0.40 or delta <= -3 or (measured is not None and measured <= -44)
        else:
            aligned = any(abs(start - at) <= 0.025 for start, _ in notes)
            if gesture == "swell":
                aligned = aligned and (at < 0.16 or any(at - 1.25 <= start < at - 0.025 for start, _ in notes))
            audible = delta is None or delta >= (2.5 if gesture == "accent" else 1.5)
        event_results.append({"time_sec": at, "gesture": gesture, "midi_aligned": aligned, "level_delta_db": delta,
                              "audible_contrast": audible})
        if not aligned:
            issues.append(f"{at:.2f} с: партия не исполняет {gesture} в точке монтажа.")
        if not audible:
            suggestions.append(f"{at:.2f} с: усилить контраст {gesture} (изменение {delta:+.1f} дБ).")

    arrangement = audit_compose_arrangement(cue_spec, ctx)
    motif_notes = next(
        (track.notes for track in cue_spec.tracks
         if any(k in track.name.lower() for k in ("motif", "lead", "cello", "melody"))),
        [],
    )
    motif_present = len({note.midi_note for note in motif_notes}) > 1 and len(motif_notes) >= 3
    if not motif_present:
        issues.append("Мотив не читается в MIDI-партии.")
    if audio_qa["rms_db"] <= -60 or audio_qa["clipped_samples"] > 10:
        issues.append("Рендер почти бесшумен или содержит клиппинг.")
    true_peak = audio_qa.get("final_mix", {}).get("true_peak_dbtp")
    if true_peak is not None and true_peak >= 0:
        issues.append(f"Пик итогового MP4 выше допустимого уровня ({true_peak:+.1f} dBTP).")

    vision_fallback = "fallback" in str(scene_analysis.get("layer4_semantic", {}).get("_model_used", "")).lower()
    if vision_fallback:
        suggestions.append("Vision-анализ сцены был недоступен (локальный фолбэк по L1–L3).")
    timing = sum(0.7 * event["midi_aligned"] + 0.3 * event["audible_contrast"] for event in event_results)
    rubrics = {
        "planned_sync": round(10 * timing / len(event_results), 2) if event_results else 7.0,
        "motif_present": 10.0 if motif_present else 0.0,
        "signal_integrity": max(0.0, 10.0 - 2.5 * len(audio_qa["warnings"])),
    }
    score = round(0.6 * rubrics["planned_sync"] + 0.2 * (rubrics["motif_present"] + rubrics["signal_integrity"]), 2)
    if vision_fallback and not event_results:
        score = min(score, 7.8)
    passed = not issues and not suggestions and not vision_fallback
    return {
        "take": take_num,
        "audio_ear_report": build_local_musical_ear_report(audio_wav_path, audio_qa),
        "judge_verdict": {
            "_model_used": "local_score_checks",
            "rubrics": rubrics,
            "critical_issues": issues,
            "revision_instructions": {"summary": " ".join(suggestions)},
            "suggestions": suggestions,
            "event_checks": event_results,
            "arrangement_audit": arrangement,
            "overall_score": score,
            "passed": passed,
        },
        "overall_score": score,
        "passed": passed,
    }


def _apply_quality_gate(verdict: Dict[str, Any], audio_qa: Dict[str, Any]) -> None:
    rubrics = verdict["rubrics"]
    scores = [float(rubrics[name]) for name in RUBRIC_NAMES]
    if not all(math.isfinite(score) and 0 <= score <= 10 for score in scores):
        raise ValueError("Critic rubric scores must be between 0 and 10")
    issues = verdict["critical_issues"]
    if not isinstance(issues, list) or not all(isinstance(issue, str) for issue in issues):
        raise ValueError("Critic critical_issues must be a list of strings")
    technical_issues = []
    if audio_qa.get("rms_db", -120) <= -60:
        technical_issues.append("The rendered cue is effectively silent.")
    if audio_qa.get("clipped_samples", 0) > 10:
        technical_issues.append("Clipped samples in the rendered waveform.")
    score = sum(scores) / len(scores)
    verdict["rubrics"] = dict(zip(RUBRIC_NAMES, scores))
    verdict["overall_score"] = round(score, 2)
    verdict["critical_issues"] = technical_issues + issues
    verdict["passed"] = score >= QUALITY_TARGET and min(scores) >= 7.5 and not verdict["critical_issues"]


def _transcode_16k_wav(src_audio: Path) -> Path:
    wav_16k = src_audio.with_name(f"{src_audio.stem}_16k.wav")
    if wav_16k.exists():
        return wav_16k
    subprocess.run(
        [get_ffmpeg_exe(), "-y", "-i", str(src_audio), "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav_16k)],
        capture_output=True, text=True, timeout=30, check=True,
    )
    return wav_16k


def run_audio_listener_critic(
    client: OpenRouterClient,
    audio_mp3_path: Path,
    audio_wav_path: Optional[Path] = None,
    audio_qa: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Listen to rendered MP3 via OpenRouter audio model when funded profile is active;
    on free tier (OpenRouter requires >=$0.50 balance for input_audio) or 402, use enriched Librosa Spectral Ear.
    """
    if client.profile != "openrouter_free":
        try:
            raw_text, _thinking, used_model, _ = client.chat_audio(
                role="audio_critic",
                audio_path=audio_mp3_path,
                prompt=AUDIO_CRITIC_USER_PROMPT,
                system=AUDIO_CRITIC_SYSTEM_PROMPT,
                temperature=0.2,
                max_tokens=2048,
                json_mode=True,
            )
            report = parse_json_relaxed(raw_text)
            report["_model_used"] = used_model
            report["_audio_format"] = "mp3"
            return report
        except Exception as err:
            if "402" not in str(err):
                try:
                    wav_16k = _transcode_16k_wav(audio_mp3_path)
                    raw_text, _thinking, used_model, _ = client.chat_audio(
                        role="audio_critic",
                        audio_path=wav_16k,
                        prompt=AUDIO_CRITIC_USER_PROMPT,
                        system=AUDIO_CRITIC_SYSTEM_PROMPT,
                        temperature=0.2,
                        max_tokens=2048,
                        json_mode=True,
                    )
                    report = parse_json_relaxed(raw_text)
                    report["_model_used"] = used_model
                    report["_audio_format"] = "wav_16k"
                    return report
                except Exception:
                    pass

    if audio_wav_path and audio_wav_path.exists() and audio_qa is not None:
        return build_local_musical_ear_report(audio_wav_path, audio_qa)

    return {
        "perceived_mood": "Evaluated via DSP & Spectrogram",
        "perceived_genre": "FL Studio Native",
        "audible_instruments": [],
        "emotional_arc_heard": {"start": "N/A", "middle": "N/A", "end": "N/A"},
        "mix_and_dynamics_notes": "See DSP QA & Spectrogram PNG",
        "flaws_heard": [],
        "cinematic_quality_0_to_10": None,
        "_model_used": "dsp_fallback",
    }


def run_cross_modal_judge(
    client: OpenRouterClient,
    scene_analysis: Dict[str, Any],
    audio_qa: Dict[str, Any],
    audio_ear_report: Dict[str, Any],
    alignment_chart_png: Path,
    spectrogram_png: Optional[Path],
    composer_code: str,
    cue_spec: CueSpec,
    take_num: int,
) -> Dict[str, Any]:
    """
    Independent Vision+Reasoning Judge compares:
      - Keyframes from the original video
      - Alignment Diagnostic Chart PNG (4-layer telemetry vs rendered audio bands)
      - Log-Mel Spectrogram + Chromagram PNG (harmonic movement, timbre, impacts)
      - Audio-Listener / Librosa Spectral Ear Report
      - Quantitative DSP Audio QA
      - Composer Python script
    """
    image_paths: List[Path] = [
        Path(kf["stamped_path"])
        for kf in scene_analysis.get("keyframes", [])
        if Path(kf["stamped_path"]).exists()
    ]
    n_kf = len(image_paths)
    if alignment_chart_png.exists():
        image_paths.append(alignment_chart_png)
    if spectrogram_png and spectrogram_png.exists():
        image_paths.append(spectrogram_png)

    compact_scene = {
        "duration_sec": scene_analysis["segment"]["duration_sec"],
        "director_note": scene_analysis.get("director_note", ""),
        "visual_averages": scene_analysis["layer1_visual"]["averages"],
        "visual_pressure_delta": scene_analysis["layer1_visual"]["visual_pressure_delta"],
        "kinetic": {
            "avg_flow": scene_analysis["layer2_kinetic"]["avg_flow"],
            "peak_flow": scene_analysis["layer2_kinetic"]["peak_flow"],
            "cut_timestamps": scene_analysis["layer2_kinetic"]["cut_timestamps"],
            "editing_pace": scene_analysis["layer2_kinetic"]["editing_pace"],
            "micro_freezes": scene_analysis["layer2_kinetic"]["micro_freezes"],
        },
        "acoustic": {
            "has_audio": scene_analysis["layer3_acoustic"]["has_audio"],
            "mode": scene_analysis["layer3_acoustic"]["mode"],
            "speech_segments": scene_analysis["layer3_acoustic"]["speech_segments"],
            "emotional_pockets": scene_analysis["layer3_acoustic"]["emotional_pockets"],
        },
        "director_checklist": scene_analysis["layer4_semantic"],
    }

    compact_qa = {k: v for k, v in audio_qa.items() if k != "timeline"}

    ctx = CompositionContext(scene_analysis, is_loop=cue_spec.is_loop)
    arrangement_audit = audit_compose_arrangement(cue_spec, ctx)

    prompt = f"""Evaluate Take #{take_num}.
Images attached in order:
- First {n_kf} images: chronological video keyframes (with timestamps).
- Next image: 4-Layer Telemetry vs Rendered Audio Alignment Chart PNG.
- Final image (if present): Log-Mel Spectrogram & Chromagram PNG of the rendered FL Studio WAV.

### 1. SCENE ANALYSIS & DIRECTOR'S CHECKLIST
```json
{json.dumps(compact_scene, ensure_ascii=False, indent=2)}
```

### 2. AUDIO EAR REPORT (Independent Listener / Spectral Ear)
```json
{json.dumps(audio_ear_report, ensure_ascii=False, indent=2)}
```

### 3. QUANTITATIVE DSP AUDIO QA
```json
{json.dumps(compact_qa, ensure_ascii=False, indent=2)}
```

### 4. RENDERED ARRANGEMENT: MIDI EVENTS (attacks here may precede audible peaks)
```json
{json.dumps(arrangement_audit, ensure_ascii=False, indent=2)}
```

### 5. COMPOSER SCRIPT (for surgical revision targeting if needed)
```python
{composer_code}
```

Return a single JSON object with EXACTLY this schema:
{{
  "rubrics": {{
    "mood_alignment": <number>,
    "narrative_arc_and_sync": <number>,
    "micro_freeze_and_kinetics": <number>,
    "acoustic_and_speech_space": <number>,
    "musicality_and_motif": <number>,
    "production_and_mix": <number>
  }},
  "strengths": ["2-3 concrete strengths"],
  "critical_issues": ["material faults only; use an empty list if there are none"],
  "revision_instructions": {{
    "summary": "1-2 sentence directive for the next take",
    "timing_and_sync_fixes": ["exact timestamps/beats to fix"],
    "orchestration_and_harmony_fixes": ["specific preset, register, motif, or chord improvements"],
    "mix_and_dynamics_fixes": ["channel_vol / mixer_vol / reverb / ducking / freeze-cut fixes"]
  }}
}}
Replace every <number> placeholder with your own numeric assessment before returning JSON."""

    validation_error = ""
    for _ in range(2):
        raw_text, _thinking, used_model, _ = client.chat_vision(
            role="judge_critic",
            image_paths=image_paths,
            prompt=prompt + validation_error,
            system=JUDGE_CRITIC_SYSTEM_PROMPT,
            temperature=0.1,
            max_tokens=4096,
            json_mode=True,
        )
        try:
            verdict = parse_json_relaxed(raw_text)
            _apply_quality_gate(verdict, audio_qa)
            break
        except (KeyError, TypeError, ValueError) as exc:
            validation_error = (
                f"\nYour previous response failed validation ({type(exc).__name__}). "
                f"Use every rubric key exactly as shown: {', '.join(RUBRIC_NAMES)}. "
                "Return all six numeric scores and critical_issues as an array, even if it is empty."
            )
    else:
        raise ValueError(f"{used_model} did not return a valid six-rubric scorecard after two attempts")
    verdict["arrangement_audit"] = arrangement_audit
    verdict["_model_used"] = used_model
    return verdict


def run_independent_critic(
    client: OpenRouterClient,
    scene_analysis: Dict[str, Any],
    audio_qa: Dict[str, Any],
    audio_mp3_path: Path,
    audio_wav_path: Optional[Path],
    alignment_chart_png: Path,
    spectrogram_png: Optional[Path],
    composer_code: str,
    cue_spec: CueSpec,
    take_num: int,
) -> Dict[str, Any]:
    """Run audio ear + cross-modal Vision Judge and return unified evaluation."""
    ear_report = run_audio_listener_critic(
        client=client,
        audio_mp3_path=audio_mp3_path,
        audio_wav_path=audio_wav_path,
        audio_qa=audio_qa,
    )
    judge_verdict = run_cross_modal_judge(
        client=client,
        scene_analysis=scene_analysis,
        audio_qa=audio_qa,
        audio_ear_report=ear_report,
        alignment_chart_png=alignment_chart_png,
        spectrogram_png=spectrogram_png,
        composer_code=composer_code,
        cue_spec=cue_spec,
        take_num=take_num,
    )
    return {
        "take": take_num,
        "audio_ear_report": ear_report,
        "judge_verdict": judge_verdict,
        "overall_score": judge_verdict["overall_score"],
        "passed": judge_verdict["passed"],
    }
