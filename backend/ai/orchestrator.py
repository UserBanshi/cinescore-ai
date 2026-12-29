"""Closed-Loop CineScore AI Orchestrator: 4-Layer Analysis -> Compose -> FL Render -> Dual Critic -> Refine."""
from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from ..analyzers.pipeline_analysis import run_4layer_analysis
from ..llm_client import OpenRouterClient
from ..music.audio_qa import analyze_rendered_audio, measure_mix_loudness, render_alignment_chart, render_spectrogram_chart
from ..music.flp_engine import build_cue_pack, render_flp_to_audio, sync_and_mux_media
from ..music.music_dsl import CompositionContext
from ..music.score_plan import ScorePlan, compile_score_plan
from .composer import compose_soundtrack, request_score_plan
from .critic import QUALITY_TARGET, evaluate_local_take, run_independent_critic


def run_scoring_job(
    job_id: str,
    video_path: Path,
    start_sec: float,
    end_sec: float,
    run_dir: Path,
    max_rounds: int = 3,
    is_loop: bool = False,
    director_note: str = "",
    style_preset: str = "auto",
    density: str = "minimal",
    lead_voice: str = "auto",
    bpm_override: Optional[float] = None,
    keep_source_audio: bool = False,
    api_key: Optional[str] = None,
    profile: Optional[str] = None,
    emit: Optional[Callable[[str, Dict[str, Any]], None]] = None,
) -> Dict[str, Any]:
    """Execute full end-to-end scoring pipeline and persist job.json + final artifacts."""
    t0 = time.time()
    run_dir.mkdir(parents=True, exist_ok=True)
    job_json_path = run_dir / "job.json"

    def _emit(event: str, data: Dict[str, Any]) -> None:
        if emit:
            emit(event, data)

    client = OpenRouterClient(api_key=api_key, profile=profile)
    free = client.profile == "openrouter_free"
    if free:
        client.request_budget = 3
        client.max_retries = 1
    quality_target = None if free else QUALITY_TARGET
    max_rounds = max(1, min(3 if free else 4, int(max_rounds)))

    job_state: Dict[str, Any] = {
        "job_id": job_id,
        "status": "running",
        "stage": "analysis",
        "video_name": video_path.name,
        "start_sec": start_sec,
        "end_sec": end_sec,
        "max_rounds": max_rounds,
        "quality_target": quality_target,
        "is_loop": is_loop,
        "director_note": director_note,
        "style_preset": style_preset,
        "density": density,
        "lead_voice": lead_voice,
        "bpm_override": bpm_override,
        "keep_source_audio": keep_source_audio,
        "profile": client.profile,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "takes": [],
        "best_take": None,
        "usage": {},
        "error": None,
    }

    def _save_state() -> None:
        job_state["usage"] = client.usage.snapshot()
        if free:
            job_state["usage"]["request_attempts"] = client.request_attempts
        job_state["elapsed_sec"] = round(time.time() - t0, 2)
        job_json_path.write_text(json.dumps(job_state, ensure_ascii=False, indent=2), encoding="utf-8")

    best_take: Optional[Dict[str, Any]] = None

    def _publish_best_take() -> Dict[str, Any]:
        if best_take:
            best_num = best_take["take"]
            final_dir = run_dir / "final"
            final_dir.mkdir(parents=True, exist_ok=True)
            src_dir = run_dir / f"take_{best_num}"
            for fname in (
                "scored_video.mp4", "soundtrack_synced.wav", "soundtrack_synced.mp3",
                "project.flp", "score.mid", "presets.zip", "alignment_chart.png", "spectrogram.png",
                "compose.py", "score_plan.json",
            ):
                if (src_dir / fname).exists():
                    shutil.copy2(src_dir / fname, final_dir / fname)

        job_state["quality_passed"] = bool(best_take and best_take["passed"])
        job_state["status"] = "completed"
        job_state["stage"] = "completed"
        _save_state()
        _emit("completed", {
            "job_id": job_id,
            "best_take": job_state["best_take"],
            "best_score": best_take["overall_score"] if best_take else 0.0,
            "quality_passed": job_state["quality_passed"],
            "quality_target": quality_target,
            "refinement_error": job_state.get("refinement_error"),
            "usage": job_state["usage"],
        })
        return job_state

    _save_state()

    try:
        _emit("stage", {"stage": "analysis", "message": "Running 4-Layer Multimodal Video Analysis..."})
        analysis = run_4layer_analysis(
            video_path=video_path,
            start_sec=start_sec,
            end_sec=end_sec,
            run_dir=run_dir,
            client=client,
            director_note=director_note,
            skip_vision=False,
            emit=lambda s, p: _emit("progress", {"substage": s, **p}),
        )
        job_state["analysis"] = analysis
        job_state["start_sec"] = analysis["segment"]["start_sec"]
        job_state["end_sec"] = analysis["segment"]["end_sec"]
        _save_state()
        _emit("analysis_ready", {
            "duration_sec": analysis["segment"]["duration_sec"],
            "trajectory": analysis["layer1_visual"]["visual_pressure_delta"]["trajectory"],
            "micro_freezes": len(analysis["layer2_kinetic"]["micro_freezes"]),
            "acoustic_mode": analysis["layer3_acoustic"]["mode"],
            "genre_aesthetic": analysis["layer4_semantic"].get("genre_aesthetic"),
        })

        seg_mp4 = Path(analysis["segment"]["segment_mp4"])
        seg_dur = float(analysis["segment"]["duration_sec"])
        acoustic = analysis["layer3_acoustic"]
        hitpoints = analysis["layer4_semantic"].get("hitpoints", [])

        revision_feedback: Optional[Dict[str, Any]] = None
        previous_code: Optional[str] = None
        ctx = CompositionContext(analysis, is_loop=is_loop)
        if free:
            job_state["stage"] = "planning_score"
            _save_state()
            _emit("stage", {"stage": "compose", "message": "Requesting a musical plan through OpenRouter Free..."})
            plan, comp_model, comp_thinking = request_score_plan(client, ctx)

        for take_num in range(1, max_rounds + 1):
            take_dir = run_dir / f"take_{take_num}"
            take_dir.mkdir(parents=True, exist_ok=True)
            job_state["stage"] = f"composing_take_{take_num}"
            _save_state()

            _emit("stage", {
                "stage": "compose",
                "take": take_num,
                "message": f"Take {take_num}/{max_rounds}: Composing multi-track FL Studio score...",
            })
            slug = f"{job_id}_take{take_num}"
            if free:
                if take_num == 3:
                    assert best_take is not None
                    verdict = best_take["critic"]["judge_verdict"]
                    previous_plan = ScorePlan.model_validate_json((run_dir / best_take["artifacts"]["score_plan"]).read_text(encoding="utf-8"))
                    plan, comp_model, comp_thinking = request_score_plan(
                        client, ctx, previous_plan, verdict["critical_issues"] + verdict["suggestions"],
                    )
                variant = take_num - 1 if take_num < 3 else best_take["arrangement_variant"]
                cue_spec = compile_score_plan(plan, ctx, slug, variant)
                artifact_type, artifact_name = "score_plan", "score_plan.json"
                (take_dir / artifact_name).write_text(plan.model_dump_json(indent=2), encoding="utf-8")
            else:
                if os.environ.get("CINESCORE_LOCAL_COMPOSER", "0").strip() == "1" or (style_preset and style_preset != "auto"):
                    from ..music.organic_composer import compose_organic_score
                    cue_spec = compose_organic_score(
                        analysis,
                        is_loop=is_loop,
                        slug=slug,
                        seed=2135 + take_num,
                        style_preset=style_preset,
                        density=density,
                        lead_voice=lead_voice,
                        bpm_override=bpm_override,
                    )
                    code = "# Generated by CineScore AI Local Studio Organic Composer\n"
                    comp_model = f"local_organic_composer:{style_preset}/{density}"
                    comp_thinking = "Live multi-sampled acoustic arrangement driven by explicit user style/density/voice controls."
                else:
                    try:
                        code, cue_spec, comp_model, comp_thinking = compose_soundtrack(
                            client=client,
                            scene_analysis=analysis,
                            is_loop=is_loop,
                            slug=slug,
                            revision_feedback=revision_feedback,
                            previous_code=previous_code,
                        )
                    except Exception as llm_exc:
                        from ..music.organic_composer import compose_organic_score
                        cue_spec = compose_organic_score(
                            analysis,
                            is_loop=is_loop,
                            slug=slug,
                            seed=2135 + take_num,
                            style_preset=style_preset,
                            density=density,
                            lead_voice=lead_voice,
                            bpm_override=bpm_override,
                        )
                        code = f"# Fallback to Local Studio Organic Composer after LLM error: {llm_exc}\n"
                        comp_model = f"local_organic_composer:{style_preset}/{density} (fallback)"
                        comp_thinking = "LLM unavailable/timed out; used deterministic live acoustic studio composer."
                artifact_type, artifact_name = "compose_py", "compose.py"
                (take_dir / artifact_name).write_text(code, encoding="utf-8")

            pack = build_cue_pack(cue_spec, take_dir)
            want_fl = os.environ.get("CINESCORE_RENDERER", "organic").strip().lower() == "fl_studio"
            use_organic = (not want_fl) or (pack.get("flp") is None)
            if use_organic:
                from ..music.organic_renderer import has_fl_samples, render_cue_to_audio
                render_label = (
                    "real multi-sampled live acoustic"
                    if has_fl_samples()
                    else "standalone acoustic synth (no FL Studio required)"
                )
            else:
                render_label = "native FL Studio"
            _emit("stage", {
                "stage": "fl_render",
                "take": take_num,
                "message": f"Take {take_num}/{max_rounds}: Rendering {render_label} audio...",
            })
            if use_organic:
                rendered = render_cue_to_audio(cue_spec, take_dir)
            else:
                try:
                    rendered = render_flp_to_audio(pack["flp"], take_dir)
                except FileNotFoundError:
                    from ..music.organic_renderer import render_cue_to_audio
                    use_organic = True
                    rendered = render_cue_to_audio(cue_spec, take_dir)
            muxed = sync_and_mux_media(
                rendered["raw_wav"],
                seg_mp4,
                seg_dur,
                take_dir,
                has_source_audio=bool(keep_source_audio and acoustic["has_audio"]),
                speech_segments=acoustic["speech_segments"] if keep_source_audio else [],
                last_hitpoint_sec=max((event["time_sec"] for event in hitpoints), default=None),
                is_loop=is_loop,
                already_mastered=use_organic,
            )

            _emit("stage", {
                "stage": "audio_qa",
                "take": take_num,
                "message": f"Take {take_num}/{max_rounds}: Running DSP Audio QA & Alignment Chart...",
            })
            audio_qa = analyze_rendered_audio(muxed["synced_wav"], analysis)
            if free:
                audio_qa["final_mix"] = measure_mix_loudness(muxed["scored_mp4"])
            chart_png = take_dir / "alignment_chart.png"
            spec_png = take_dir / "spectrogram.png"
            render_alignment_chart(
                analysis,
                audio_qa,
                chart_png,
                title=f"Take {take_num} — {cue_spec.title} ({cue_spec.bpm:.0f} BPM)",
            )
            render_spectrogram_chart(muxed["synced_wav"], spec_png)
            (take_dir / "audio_qa.json").write_text(json.dumps(audio_qa, indent=2), encoding="utf-8")

            _emit("stage", {
                "stage": "critic",
                "take": take_num,
                "message": f"Take {take_num}/{max_rounds}: " + (
                    "Checking musical hitpoints and signal locally..." if free else "Independent Audio Ear & Cross-Modal Critic evaluating..."
                ),
            })
            if free:
                critic_res = evaluate_local_take(analysis, audio_qa, muxed["synced_wav"], cue_spec, take_num)
            else:
                try:
                    critic_res = run_independent_critic(
                        client=client,
                        scene_analysis=analysis,
                        audio_qa=audio_qa,
                        audio_mp3_path=muxed["synced_mp3"],
                        audio_wav_path=muxed["synced_wav"],
                        alignment_chart_png=chart_png,
                        spectrogram_png=spec_png,
                        composer_code=code,
                        cue_spec=cue_spec,
                        take_num=take_num,
                    )
                except Exception as critic_exc:
                    critic_res = evaluate_local_take(analysis, audio_qa, muxed["synced_wav"], cue_spec, take_num)
                    critic_res["judge_verdict"]["_fallback_reason"] = str(critic_exc)[:240]
            (take_dir / "critic.json").write_text(json.dumps(critic_res, ensure_ascii=False, indent=2), encoding="utf-8")

            take_record: Dict[str, Any] = {
                "take": take_num,
                "title": cue_spec.title,
                "bpm": cue_spec.bpm,
                "time_sig": f"{cue_spec.time_sig_num}/{cue_spec.time_sig_den}",
                "tracks": [t.name for t in cue_spec.tracks],
                "composer_model": comp_model,
                "composer_thinking": comp_thinking,
                "audio_qa": {k: v for k, v in audio_qa.items() if k != "timeline"},
                "audio_timeline": audio_qa.get("timeline", []),
                "critic": critic_res,
                "overall_score": critic_res["overall_score"],
                "passed": critic_res["passed"],
                "artifacts": {
                    "scored_mp4": f"take_{take_num}/scored_video.mp4",
                    "soundtrack_wav": f"take_{take_num}/soundtrack_synced.wav",
                    "soundtrack_mp3": f"take_{take_num}/soundtrack_synced.mp3",
                    **({"project_flp": f"take_{take_num}/project.flp"} if pack.get("flp") else {}),
                    "score_mid": f"take_{take_num}/score.mid",
                    "presets_zip": f"take_{take_num}/presets.zip",
                    "alignment_chart": f"take_{take_num}/alignment_chart.png",
                    "spectrogram": f"take_{take_num}/spectrogram.png",
                    artifact_type: f"take_{take_num}/{artifact_name}",
                },
            }
            if free:
                take_record["arrangement_variant"] = variant
            job_state["takes"].append(take_record)

            if best_take is None or (take_record["passed"], take_record["overall_score"]) > (
                best_take["passed"], best_take["overall_score"]
            ):
                best_take = take_record
                job_state["best_take"] = take_num

            _save_state()
            _emit("take_evaluated", {
                "take": take_num,
                "overall_score": critic_res["overall_score"],
                "passed": critic_res["passed"],
                "rubrics": critic_res["judge_verdict"].get("rubrics", {}),
                "perceived_mood": critic_res["audio_ear_report"].get("perceived_mood", ""),
                "scored_mp4": take_record["artifacts"]["scored_mp4"],
            })

            if free:
                if take_num >= 2 and (best_take["passed"] or client.request_attempts >= client.request_budget):
                    break
                continue

            if critic_res["passed"]:
                break

            revision_base = best_take or take_record
            base_critic = revision_base["critic"]
            previous_code = (run_dir / revision_base["artifacts"]["compose_py"]).read_text(encoding="utf-8")
            revision_feedback = {
                "reference_take": revision_base["take"],
                "overall_score": base_critic["overall_score"],
                "rubrics": base_critic["judge_verdict"].get("rubrics", {}),
                "critical_issues": base_critic["judge_verdict"].get("critical_issues", []),
                "revision_instructions": base_critic["judge_verdict"].get("revision_instructions", {}),
                "audio_evaluation": base_critic["audio_ear_report"],
                "dsp_audio_qa": revision_base["audio_qa"],
            }
            if revision_base["take"] != take_num:
                revision_feedback["issues_in_lower_scoring_revision"] = critic_res["judge_verdict"]["critical_issues"]

        return _publish_best_take()

    except Exception as exc:
        if best_take is not None and job_state["stage"] != "completed":
            job_state["refinement_error"] = f"{type(exc).__name__}: {exc}"
            return _publish_best_take()
        job_state["status"] = "failed"
        job_state["stage"] = "failed"
        job_state["error"] = f"{type(exc).__name__}: {exc}"
        _save_state()
        _emit("error", {"error": job_state["error"]})
        raise
