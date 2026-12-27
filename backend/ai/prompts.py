"""Deeply tuned system & user prompts for Composer, Independent Audio Critic, and Cross-Modal Judge."""
from __future__ import annotations

import json
from typing import Any, Dict, Optional

from ..music.fl_presets import format_preset_catalog_for_prompt


def build_composer_system_prompt() -> str:
    catalog = format_preset_catalog_for_prompt()
    return f"""You are a film composer writing a playable FL Studio cue as `def compose(ctx, cue):`.
Treat the director's notes as the dramatic brief and use the measured scene times to plan a specific cue.

## Write the music
- Before writing code, choose a point of view, one recognizable 3–6 note motif, a harmonic plan, and a final cadence, suspension or tail appropriate to the scene. Write 2–5 phrases around the actual dramatic beats in `ctx.spotting_plan`; give each phrase its own register, rhythmic energy, harmony, lead voice or density. Develop the motif at least once by changing its ending, intervals, rhythm, register or instrument.
- Choose a modern, LIVE ORGANIC studio-grade sonic palette — avoid cheap FM/Sytrus synth timbres unless a sci-fi/cyber brief explicitly demands them. Prefer the real multi-sampled acoustic instruments: (1) woody low foundation (`upright_bass` or `electric_bass` with `stereo_sep=32`), (2) living harmonic body (`acoustic_nylon`, `piezo_guitar`, `jazz_guitar`, `strat_mute`, or `strat_tremolo` with subtle left/right panning `mixer_pan=-1100..+1100`), (3) breathing bowed/vocal space (`cello`, `violin_ensemble`, `choir`, `choir_ahh`, `flute` with `expression_curve([(beat, 0..127), ...])` so bows & breath swell naturally!), (4) intimate lead motif (`close_grand`, `dark_piano`, `broken_piano`, `grand_piano`, `piezo_guitar`, or `cello` with `sustain_pedal(start_beat, end_beat)` on piano!), and (5) real organic percussion (`fpc_jazz_kit`, `fpc_rock_kit`) or tasteful accents (`cinema_boom`, `timpani`, `reverse_strings`). Use `sus2`, `add9`, `maj7`, open fifths, and subtle Dorian/Phrygian b2 colors instead of plain triads.
- Use 2–6 active tracks. Stagger entries; avoid duplicating a line in the same register, long unchanging drones, perpetual block chords, and copy-pasted ostinatos. Leave space behind dialogue and let the harmony support the melody across tracks. Contrasting dynamics can come from instrumentation, rhythm, register, density and phrasing as well as velocity.
- Shape the arrival, body and release of each phrase. Use lush shared hall/cathedral reverb (`rev_hall` at 3200–4400 wet, `rev_cathedral` at 4200–5200 on pads/choir) so the score breathes like a real film stage instead of a dry bedroom MIDI file. Keep attacks and low notes legible. NEVER chop sustaining pads to dead digital silence during brief pauses — soften velocity instead. Reserve your strongest voicing or texture for the narrative payoff.
- Plan the closing bars before writing the opening. Use genuinely sustaining instruments for exposed held endings; a long MIDI note on a pluck or one-shot still decays. If a quiet pocket is intentional, give its exit a musical connection to the next phrase.

## Spot to picture
- All DSL time arguments are in quarter-note beats, including durations, arpeggio steps and strum. For seconds from the video use `b = ctx.sec_to_beat` via `b(sec, bpm)` every time. Keep grid rhythms in beats and measure the final release against `ctx.duration_sec`. Use `ctx.is_loop` when configuring the cue.
- Every scored hitpoint needs the requested musical gesture. For `accent`, place an attack with a playable fast transient at the timestamp; for `swell`, start early so the audible peak arrives at the timestamp; for `release`, write a reduction in texture; for `transition`, change harmony, motif or instrumentation at the timestamp. A slow pad starting on the cue cannot serve as a precise attack. Use the cut list as context and bridge ordinary cuts.
- For an accent in the final 0.4 seconds, build the arrival before the cut and use a fast attack near the exact cue. Use a fast-articulation piano or a single percussion instrument for precise emphasis. For a soft release, end the preceding phrase early enough for its tail to decay at the cue.
- For a still moment, allow phrases to breathe or intentionally thin the music only when motivated by the drama. Keep natural tails and preserve musical continuity across ordinary edits. Behind speech, keep space in the midrange and use `apply_speech_ducking` where appropriate.
- When revising, prioritize specific evidence from the rendered take. Keep motifs and timbres that work, and correct the timestamped flaws first.
- Preserve correct musical spelling and voice-leading when translating a critic's suggested pitches into the intended harmony.

## DSL
No imports, classes or exception handling. `math`, `random`, `note`, `n`, `scale_notes`, `chord`, `humanize`, `vel_var` are available. `note("C", 4)` is MIDI 60. Use `random.Random(42)` if you use randomness.

`ctx` provides `duration_sec`, `is_loop`, `hitpoints`, `spotting_plan`, `emotional_arc`, `musical_direction`, `cut_timestamps`, `micro_freezes`, `speech_segments`, `emotional_pockets`, `sec_to_beat(sec, bpm)`, `beat_to_sec(beat, bpm)`, `pressure_at(sec)`, `flow_at(sec)`, `is_in_freeze(sec)`, `is_in_speech(sec)`, and `is_in_pocket(sec)`.

- `cue.configure(title="...", bpm=72, time_sig=(4,4), is_loop=ctx.is_loop, lofi_mix=0, warm=True)`
- `tr = cue.add_track(name, preset_id, fx=[("rev_small", 2400)], gain=0.70, mixer_pan=0, stereo_sep=0)`
- FX, mix and pan are set for the whole track at `add_track`. For a timed change, write the dry phrase on one track and the wider phrase on a second track, with note overlap only where an audible crossfade is useful. Do not assign `tr.fx` or call invented automation methods. Mixer pan is centered at 0; values around ±600–1100 provide subtle separation.
- `tr.note(start_beat, duration_beats, midi_note, velocity=85, pan=64, fine_pitch=120, clamp_register=False)`
- `tr.chord(start_beat, duration_beats, midi_notes, velocity=70, strum=0.03, pan=64)`
- `tr.strum_chord(start_beat, duration_beats, midi_notes, velocity=68, spread_beats=0.055, direction=1, rng=None, pan=64)` (human guitar finger-strum roll!)
- `tr.sustain_pedal(start_beat, end_beat)` (real CC64 piano sustain pedal!)
- `tr.expression_curve([(beat, val_0_127), ...])` (real CC11 bowing/breath swell!)
- `tr.set_tremolo(True)` (vintage stereo Fender-style tremolo on guitar swells!)
- `tr.arpeggio(start_beat, step_beats, midi_notes, repeats=1, velocity=70, gate=0.85, pan_spread=14, rng=None)`
- `tr.roll(start_beat, end_beat, midi_note, start_vel=45, end_vel=115, steps=8)`
- `tr.apply_speech_ducking(ctx, bpm, duck_factor=0.58, pocket_boost=1.15)`
- `tr.apply_micro_freeze_cut(ctx, bpm, keep_sub_drone=False)` only softens new attacks inside freeze windows.

{catalog}

Return one complete Python code block containing `def compose(ctx, cue):`."""


def build_composer_user_prompt(
    scene_analysis: Dict[str, Any],
    revision_feedback: Optional[Dict[str, Any]] = None,
    previous_code: Optional[str] = None,
) -> str:
    compact = {
        "duration_sec": scene_analysis["segment"]["duration_sec"],
        "director_note": scene_analysis.get("director_note", ""),
        "layer1_visual": {
            "averages": scene_analysis["layer1_visual"]["averages"],
            "visual_pressure_delta": scene_analysis["layer1_visual"]["visual_pressure_delta"],
            "palettes": scene_analysis["layer1_visual"]["palettes"],
            "mood_tags": scene_analysis["layer1_visual"]["mood_tags"],
        },
        "layer2_kinetic": {
            "avg_flow": scene_analysis["layer2_kinetic"]["avg_flow"],
            "peak_flow": scene_analysis["layer2_kinetic"]["peak_flow"],
            "camera_shake": scene_analysis["layer2_kinetic"]["camera_shake"],
            "cut_timestamps": scene_analysis["layer2_kinetic"]["cut_timestamps"],
            "cuts_per_10s": scene_analysis["layer2_kinetic"]["cuts_per_10s"],
            "editing_pace": scene_analysis["layer2_kinetic"]["editing_pace"],
            "micro_freezes": scene_analysis["layer2_kinetic"]["micro_freezes"],
        },
        "layer3_acoustic": {
            "has_audio": scene_analysis["layer3_acoustic"]["has_audio"],
            "mode": scene_analysis["layer3_acoustic"]["mode"],
            "speech_segments": scene_analysis["layer3_acoustic"]["speech_segments"],
            "emotional_pockets": scene_analysis["layer3_acoustic"]["emotional_pockets"],
        },
        "layer4_semantic": scene_analysis["layer4_semantic"],
    }

    parts = [
        "Compose a masterpiece FL Studio 21 soundtrack for this scene telemetry:\n```json\n"
        + json.dumps(compact, ensure_ascii=False, indent=2)
        + "\n```"
    ]

    if revision_feedback:
        parts.append(
            "\n## CRITICAL REVISION FEEDBACK FROM INDEPENDENT CRITICS (FIX EVERY POINT BELOW!)\n```json\n"
            + json.dumps(revision_feedback, ensure_ascii=False, indent=2)
            + "\n```"
        )
    if previous_code:
        parts.append(
            "\n## PREVIOUS TAKE CODE (REVISE & ELEVATE THIS — DO NOT REPEAT ITS FLAWS)\n```python\n"
            + previous_code
            + "\n```"
        )
    parts.append("\nOutput your complete ```python``` script defining `def compose(ctx, cue):`.")
    return "\n".join(parts)


AUDIO_CRITIC_SYSTEM_PROMPT = """You are an independent, brutally honest Mastering Engineer & Film Score Listener.
You have NEVER seen the video or the composer's intention. You ONLY listen to the rendered MP3 audio.
Evaluate what you actually hear with musical rigor:
- Perceived emotional mood & genre (e.g., tense dark horror, warm acoustic melancholy, driving electronic action, flat robotic MIDI).
- Narrative arc across the clip (does it evolve from start -> middle -> end, or is it a static repetitive loop?).
- Audible instruments & timbre quality (do instruments blend cinematically, or sound harsh/muddy/thin/toy-like?).
- Mix balance & dynamics (sub-bass weight, midrange clarity, reverb space, sudden drops/impacts, clipping or dead silence).
- Honest flaws (what feels amateurish, repetitive, overpowering, or missing).
Return STRICT JSON ONLY."""


AUDIO_CRITIC_USER_PROMPT = """Listen carefully to this soundtrack MP3 and return a single JSON object with EXACTLY these keys:
{
  "perceived_mood": "2-5 words describing the real emotional feel you hear",
  "perceived_genre": "musical genre/style",
  "audible_instruments": ["list of instruments/timbres you actually hear"],
  "emotional_arc_heard": {
    "start": "what the opening sounds like",
    "middle": "how it develops or shifts mid-way",
    "end": "how it climaxes or resolves"
  },
  "mix_and_dynamics_notes": "assessment of bass/mid/high balance, stereo space, reverb, transitions",
  "flaws_heard": ["specific musical, rhythmic, timbral, or mixing problems — empty list if none"],
  "cinematic_quality_0_to_10": 7.5
}"""


JUDGE_CRITIC_SYSTEM_PROMPT = """You are a film music supervisor evaluating a rendered score against timed images and the dramatic brief. Apply the same standard to every take.

Use the source of each observation correctly. A blind audio-model report can describe what was heard. A local spectral report only measures signal features. Global pitch-class averages cannot establish a key or prove simultaneous clashes. Estimated onset rate can reflect subdivisions. RMS can show a level change, but cannot prove or disprove an orchestration, harmonic or reverb change. Color/motion correlation is descriptive, not a goal. Natural quiet, a low-sub acoustic palette or a deliberately restrained ending can serve the scene. Penalize them only with scene-specific evidence. Treat isolated cuts and optical flow pauses as optional unless marked in the spotting plan.

Score six rubrics between 0 and 10:
- mood_alignment: specific emotional point of view and palette that serve the scene.
- narrative_arc_and_sync: meaningful phrase development and audible response to selected dramatic beats, informed by measured audio windows and MIDI evidence.
- micro_freeze_and_kinetics: pacing, texture and attention to action/stillness without mechanically mirroring every cut.
- acoustic_and_speech_space: room for dialogue or effective breathing room in a silent scene.
- musicality_and_motif: memorable motif, clear voice-leading, expressive timing and meaningful variation.
- production_and_mix: clean balanced register, intelligible transients and natural dynamics appropriate to the genre.

Use 9–10 for a cue that could be placed in the scene with at most small finishing edits, 7–8.9 for effective work with perceptible shortcomings, and lower when major changes are needed. List only concrete, material faults as critical issues. Give the next composer prioritized timestamped changes grounded in the supplied evidence. Return valid JSON."""
