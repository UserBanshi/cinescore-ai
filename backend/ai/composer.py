"""Composer agent: generates compose(ctx, cue) via OpenRouter and self-heals syntax/QA errors."""
from __future__ import annotations

import json
from typing import Any, Dict, Optional, Tuple

from ..llm_client import (
    OpenRouterClient, OpenRouterDailyLimitError, OpenRouterRequestBudgetError,
    extract_python_code, parse_json_relaxed,
)
from ..music.flp_engine import CueSpec
from ..music.music_dsl import CompositionContext, execute_composition_code
from ..music.score_plan import ScorePlan
from .prompts import build_composer_system_prompt, build_composer_user_prompt


def request_score_plan(
    client: OpenRouterClient,
    ctx: CompositionContext,
    previous_plan: Optional[ScorePlan] = None,
    issues: Optional[list[str]] = None,
) -> tuple[ScorePlan, str, str]:
    schema = ScorePlan.model_json_schema()
    scene = {
        "duration_sec": ctx.duration_sec,
        "loop": ctx.is_loop,
        "director_note": ctx.director_note,
        "summary": ctx.scene_summary,
        "genre": ctx.genre_aesthetic,
        "arc": ctx.emotional_arc,
        "direction": ctx.musical_direction,
        "phrases": ctx.spotting_plan,
        "hitpoints": ctx.hitpoints,
        "speech": ctx.speech_segments,
    }
    prompt = (
        "Write one original instrumental cue plan for this scene. Think in musical phrases. "
        "Start exactly at 0, select 2–5 strictly increasing phrase starts before the clip ends. "
        "Allow room for a motif in the main phrases; a brief final release can be short. Use energy 1–5 to distinguish "
        "the opening, payoff and release. `chords` contains diatonic triad roots as degrees 1–7. "
        "`motif` contains 3–5 melodic scale degrees and at least two unique degrees. Choose a real variation "
        "and a cadence that serves the scene. The renderer places accents, swells and pauses from the scene "
        "at the exact timestamps; express contrasting texture and density in your phrases. "
        "For a loop, leave the last harmony compatible with the beginning. Return one JSON object.\n\n"
        f"Scene: {json.dumps(scene, ensure_ascii=False)}\n"
        f"Schema: {json.dumps(schema, ensure_ascii=False)}"
    )
    if previous_plan is not None:
        prompt += (
            "\nRevise this plan to address only the phrasing, orchestration or energy near the reported times. "
            "Preserve the theme unless a motif check failed.\n"
            f"Previous plan: {previous_plan.model_dump_json()}\nChecks: {json.dumps(issues, ensure_ascii=False)}"
        )

    failures = []
    for model in client.models_for_role("score_plan"):
        if client.request_budget is not None and client.request_attempts >= client.request_budget:
            break
        response_format = (
            {"type": "json_schema", "json_schema": {"name": "film_score", "strict": True, "schema": schema}}
            if model == "nvidia/nemotron-3.5-super-vl:free" else {"type": "json_object"}
        )
        try:
            raw, thinking, used_model, _ = client.chat_text(
                role="score_plan", prompt=prompt, model_override=model,
                response_format=response_format, max_tokens=2600, temperature=0.25,
            )
            plan = ScorePlan.model_validate(parse_json_relaxed(raw))
            plan.validate_scene(ctx.duration_sec)
            return plan, used_model, thinking[:1200]
        except (OpenRouterDailyLimitError, OpenRouterRequestBudgetError):
            raise
        except (RuntimeError, ValueError) as exc:
            if "OpenRouter error 401" in str(exc) or "OpenRouter error 402" in str(exc):
                raise
            failures.append(f"{model}: {exc}")
    if failures:
        raise RuntimeError("Invalid OpenRouter score plan: " + " | ".join(failures))
    raise OpenRouterRequestBudgetError("No OpenRouter requests left for the score plan")


def compose_soundtrack(
    client: OpenRouterClient,
    scene_analysis: Dict[str, Any],
    is_loop: bool = False,
    slug: str = "cinescore_cue",
    revision_feedback: Optional[Dict[str, Any]] = None,
    previous_code: Optional[str] = None,
    max_repair_attempts: int = 2,
) -> Tuple[str, CueSpec, str, str]:
    """
    Generate and validate a multi-track FL Studio composition script.
    Returns: (python_code, CueSpec, model_used, reasoning_summary)
    """
    system_prompt = build_composer_system_prompt()
    user_prompt = build_composer_user_prompt(
        scene_analysis=scene_analysis,
        revision_feedback=revision_feedback,
        previous_code=previous_code,
    )

    raw_text, thinking, model_used, _ = client.chat_text(
        role="composer",
        prompt=user_prompt,
        system=system_prompt,
        temperature=0.42 if revision_feedback is None else 0.35,
        max_tokens=10240,
        json_mode=False,
    )
    code = extract_python_code(raw_text)
    original_model = model_used
    ctx = CompositionContext(scene_analysis, is_loop=is_loop)

    last_err: Optional[Exception] = None
    for attempt in range(max_repair_attempts + 1):
        try:
            cue_spec = execute_composition_code(code, ctx, slug=slug)
            return code, cue_spec, model_used, thinking[:1200]
        except Exception as exc:
            import traceback
            tb_lines = traceback.format_exc().splitlines()[-6:]
            tb_short = "\n".join(tb_lines)
            last_err = exc
            if attempt >= max_repair_attempts:
                break
            repair_prompt = f"""The following `compose(ctx, cue)` script failed validation/execution with error:
ERROR: {type(exc).__name__}: {exc}
TRACEBACK:
{tb_short}

Fix the bug while preserving the full musical arrangement and exact telemetry alignment (`ctx.duration_sec={ctx.duration_sec}`).
Return ONLY the corrected ```python``` code block with `def compose(ctx, cue):` and NO imports.

```python
{code}
```"""
            rep_text, _, rep_model, _ = client.chat_text(
                role="code_repair",
                prompt=repair_prompt,
                system=system_prompt,
                temperature=0.15,
                max_tokens=8192,
                json_mode=False,
                model_override=original_model if attempt else None,
            )
            repaired = extract_python_code(rep_text)
            if "def compose(" in repaired:
                code = repaired
                model_used = f"{model_used} -> repaired:{rep_model}"

    raise RuntimeError(f"Composer failed after {max_repair_attempts} repairs: {last_err}\nLast code:\n{code[:1000]}")
