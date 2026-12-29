"""Offline End-to-End Smoke Test: Video L1-L3 -> Music DSL -> FL Studio 21 -> Audio QA -> Chart -> Muxed MP4."""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.analyzers.pipeline_analysis import run_4layer_analysis
from backend.config import FL_EXE
from backend.music.audio_qa import analyze_rendered_audio, render_alignment_chart
from backend.music.flp_engine import build_cue_pack, render_flp_to_audio, sync_and_mux_media
from backend.music.music_dsl import CompositionContext, execute_composition_code
from backend.music.organic_renderer import render_cue_to_audio

SAMPLE_CODE = """
def compose(ctx, cue):
    bpm = 72.0
    cue.configure(
        title="Smoke Test — POV Elimination",
        bpm=bpm,
        time_sig=(4, 4),
        is_loop=False,
        lofi_mix=2000,
        warm=True,
    )
    total_beats = ctx.sec_to_beat(ctx.duration_sec, bpm)

    t_sub = cue.add_track("Abyss_Sub", "depthcore", fx=["eq_master_cut"])
    t_pad = cue.add_track("Ceiling_Void", "ogun_crypt", fx=["rev_cathedral"], stereo_sep=-2400)
    t_str = cue.add_track("Drag_Strings", "total_brokeness", fx=["rev_cathedral", "delay_diffused"], stereo_sep=-2000)
    t_box = cue.add_track("Jester_Box", "dx10_music_box", fx=["delay_tape", "rev_small"])
    t_sfx = cue.add_track("Impact_Crack", "crack_sfx", fx=["rev_small"])

    # Foundation sub drone following visual pressure
    t_sub.note(0.0, total_beats * 0.45, note("D", 1), velocity=82)
    t_sub.note(total_beats * 0.45, total_beats * 0.55, note("G#", 0) + 12, velocity=108)

    # Pad swells across scene
    t_pad.note(0.5, total_beats * 0.5, note("D", 3), velocity=68)
    t_pad.note(total_beats * 0.55, total_beats * 0.42, note("Eb", 3), velocity=86)

    # Ascending chromatic drag into the climax freeze
    for i in range(10):
        bt = i * (total_beats * 0.72 / 10.0)
        t_str.note(bt, 1.4, note("D", 4) + i, velocity=56 + i * 5, pan=44 if i % 2 == 0 else 84)

    # Cut non-sub layers during micro-freeze sudden_tension
    t_pad.apply_micro_freeze_cut(ctx, bpm, keep_sub_drone=False)
    t_str.apply_micro_freeze_cut(ctx, bpm, keep_sub_drone=False)

    # Impact hit right after micro-freeze or at 8.1s
    hit_beat = ctx.sec_to_beat(8.2, bpm)
    t_sfx.note(hit_beat, 0.6, note("C", 4), velocity=115)

    # Mocking aftermath music box notes
    motif = [note("D", 6), note("F", 6), note("E", 6), note("C#", 6), note("D", 6)]
    for k, p in enumerate(motif):
        bt = hit_beat + 0.6 + k * 0.55
        if bt < total_beats - 0.3:
            t_box.note(bt, 0.8, p, velocity=76 - k * 6, fine_pitch=116 + (k % 2) * 6)
"""


def main():
    root = Path(__file__).resolve().parent.parent
    sample = root / "samples" / "film_sintel_dragon.mp4"
    out_dir = root / "runs" / "_smoke_local"

    print("1) Running 4-layer local analysis (skip_vision=True)...")
    analysis = run_4layer_analysis(sample, 0.0, 999.0, out_dir, skip_vision=True)

    print("2) Executing Music DSL + Static QA...")
    ctx = CompositionContext(analysis, is_loop=False)
    cue_spec = execute_composition_code(SAMPLE_CODE, ctx, slug="smoke_take1")

    take_dir = out_dir / "take_1"
    print("3) Building .mid (and .flp/.fst bundle if FL Studio is installed)...")
    pack = build_cue_pack(cue_spec, take_dir)

    want_fl = os.environ.get("CINESCORE_RENDERER", "organic").strip().lower() == "fl_studio"
    if want_fl and pack.get("flp") and FL_EXE.exists():
        print("4) Rendering natively via FL Studio FL64.exe...")
        rendered = render_flp_to_audio(pack["flp"], take_dir)
    else:
        print("4) Rendering via organic renderer (FL multi-samples or standalone synth)...")
        rendered = render_cue_to_audio(cue_spec, take_dir)

    print("5) Syncing audio + muxing scored_video.mp4...")
    muxed = sync_and_mux_media(
        rendered["raw_wav"],
        Path(analysis["segment"]["segment_mp4"]),
        analysis["segment"]["duration_sec"],
        take_dir,
        already_mastered=rendered.get("engine", "").startswith("organic"),
    )

    print("6) Running DSP Audio QA + Alignment Chart PNG...")
    qa = analyze_rendered_audio(muxed["synced_wav"], analysis)
    chart = render_alignment_chart(analysis, qa, take_dir / "alignment_chart.png")

    print("\n=== SMOKE TEST RESULT ===")
    print("  FLP:", pack["flp"])
    print("  MID:", pack["mid"])
    print("  ZIP:", pack["presets_zip"])
    print("  WAV:", muxed["synced_wav"])
    print("  MP3:", muxed["synced_mp3"])
    print("  MP4:", muxed["scored_mp4"])
    print("  Chart:", chart)
    print("  Audio QA:", {k: v for k, v in qa.items() if k != "timeline"})


if __name__ == "__main__":
    main()
