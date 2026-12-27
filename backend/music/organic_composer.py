"""Studio-Grade Multi-Style Live Organic Film Composer for CineScore AI.

Driven by explicit user controls (`style_preset`, `density`, `lead_voice`, `bpm_override`)
so the user chooses the exact vibe, space, and instruments instead of guessing:
  - tlou_guitar_cello      : Gustavo Santaolalla / True Detective (sparse 6/8 fingerpicking + weeping cello)
  - sicario_minimal_dread  : Sicario / No Country (deep silence, low contrabass drone, floor-tom pulse, cold echoes)
  - noir_piano_rain        : Neo-Noir Chamber (lonely darkened piano + distant tremolo guitar + sparse strings)
  - tense_pulse_percussion : Covert Heist (live acoustic floor-toms/rims + muted guitar/bass stealth ostinato)
  - ambient_cinematic      : Deep Atmospheric Space (wide bowed strings, distant choir breath, sparse droplets)

ZERO cheap FM synths! Built around real multi-sampled FL Studio acoustic instruments,
restraint, silence, Act I -> Act II -> Act III harmonic evolution, and memorable motifs.
"""
from __future__ import annotations

import math
import random
from typing import Any, Dict, List, Optional, Tuple

from .flp_engine import CueSpec
from .music_dsl import CompositionContext, CueBuilder


STYLE_PRESETS = (
    "bass_to_strings_elegy",
    "tlou_guitar_cello",
    "sicario_minimal_dread",
    "noir_piano_rain",
    "tense_pulse_percussion",
    "ambient_cinematic",
)


def _wants_bass_to_strings_arc(text: str) -> bool:
    """Detect Russian/English director briefs asking for tense bass -> strings -> sad/grief arc."""
    t = text.lower()
    has_bass = any(k in t for k in ("бас", "басы", "низк", "bass", "contrabass", "дроун", "drone"))
    has_strings = any(k in t for k in ("струн", "скрип", "виолонч", "string", "cello", "violin"))
    has_sad = any(k in t for k in ("груст", "печал", "тоск", "драм", "тяжел", "sad", "grief", "melanchol", "elegy", "sopranos", "sorrow"))
    return (has_bass and has_strings) or (has_strings and has_sad and "гитар" not in t and "guitar" not in t)


def _resolve_style(analysis: Dict[str, Any], style_preset: str) -> str:
    sp = (style_preset or "auto").strip().lower()
    director_text = str(analysis.get("director_note", ""))
    if _wants_bass_to_strings_arc(director_text):
        return "bass_to_strings_elegy"
    if sp in STYLE_PRESETS:
        return sp
    text = " ".join([
        director_text,
        str(analysis.get("layer4_semantic", {}).get("genre_aesthetic", "")),
        str(analysis.get("layer4_semantic", {}).get("scene_summary", "")),
    ]).lower()
    if any(k in text for k in ("tlou", "last of us", "true detective", "santaolalla", "гитар", "guitar", "ronroco")):
        return "tlou_guitar_cello"
    if any(k in text for k in ("sicario", "no country", "минимал", "minimal", "тишин", "dread", "хоррор", "horror", "lab", "bunker")):
        return "sicario_minimal_dread"
    if any(k in text for k in ("барабан", "ударн", "drum", "percussion", "heist", "экшн", "action", "chase", "погон", "бой", "combat", "пульс", "pulse")):
        return "tense_pulse_percussion"
    if any(k in text for k in ("эмбиент", "ambient", "космос", "space", "хор", "choir", "лес", "forest", "озер", "lake", "meadow", "спокой", "calm")):
        return "ambient_cinematic"
    return "noir_piano_rain"


def _density_scale(density: str) -> float:
    d = (density or "minimal").strip().lower()
    return {"minimal": 0.65, "balanced": 1.0, "full": 1.28}.get(d, 0.85)


def _pick_lead_preset(lead_voice: str, default_id: str) -> str:
    lv = (lead_voice or "auto").strip().lower()
    return {
        "cello": "cello",
        "guitar": "piezo_guitar",
        "piano": "dark_piano",
        "choir": "choir",
    }.get(lv, default_id)


def _act_at(sec: float, dur: float) -> Tuple[int, float]:
    """Divide any clip into 3 natural dramatic acts (Act I 0-32%, Act II 32-72%, Act III 72-100%)."""
    f = max(0.0, min(1.0, sec / max(1.0, dur)))
    if f < 0.32:
        return 1, f / 0.32
    if f < 0.72:
        return 2, (f - 0.32) / 0.40
    return 3, (f - 0.72) / 0.28


def _add_composed_phrase(tr, bar_start_b: float, bar_len_b: float, notes_spec: List[Tuple[float, float, int, int]], rng: random.Random):
    """Place a lyrical, human-timed melodic phrase expressed as (frac_of_bar, dur_frac, midi, vel)."""
    for frac, dur_f, pitch, vel in notes_spec:
        if frac >= 0.99:
            continue
        st = bar_start_b + frac * bar_len_b + rng.uniform(-0.018, 0.022)
        dur = max(0.18, min(bar_len_b * 1.4, dur_f * bar_len_b))
        tr.note(max(0.0, st), dur, pitch, velocity=max(18, min(115, vel + rng.randint(-4, 4))))


def _compose_tlou_guitar_cello(
    ctx: CompositionContext, slug: str, rng: random.Random, density: str, lead_voice: str, bpm_override: Optional[float]
) -> CueSpec:
    bpm = float(bpm_override) if (bpm_override and bpm_override > 0) else 88.0
    sec_per_beat = 60.0 / bpm
    bar_beats = 3.0
    bar_sec = bar_beats * sec_per_beat
    dur = max(6.0, ctx.duration_sec)
    total_bars = max(4, math.ceil(dur / bar_sec))

    b = CueBuilder(ctx, slug=slug)
    b.configure(title="Dust & Strings (TLOU 6/8)", bpm=bpm, time_sig=(6, 8), is_loop=ctx.is_loop)

    t_bass = b.add_track("Acoustic Upright Bass", "upright_bass", gain=0.68, mixer_pan=0, stereo_sep=32)
    t_nylon = b.add_track("Classical Nylon Guitar", "acoustic_nylon", fx=[("rev_hall", 3400), ("delay_tape", 1400)], gain=0.96, mixer_pan=-1050, stereo_sep=-14)
    t_piezo = b.add_track("Piezo Open Harmonics", "piezo_guitar", fx=[("rev_hall", 3800), ("delay_diffused", 1800)], gain=0.72, mixer_pan=1100, stereo_sep=-18)
    lead_id = _pick_lead_preset(lead_voice, "cello")
    t_lead = b.add_track(f"Motif - {lead_id.title()}", lead_id, fx=[("rev_cathedral", 4200)], gain=0.96, mixer_pan=-240, stereo_sep=-14)
    t_trem = b.add_track("Distant Tremolo Swells", "strat_tremolo", fx=[("rev_cathedral", 4600)], gain=0.64, mixer_pan=1550, stereo_sep=-28)
    t_trem.set_tremolo(True)

    act1 = [
        (40, [40, 47, 52, 55, 52, 47], [52, 59, 64]),
        (40, [40, 47, 52, 54, 52, 47], [52, 54, 59]),
        (36, [48, 52, 55, 59, 55, 52], [52, 55, 59]),
        (38, [45, 50, 52, 57, 52, 50], [50, 57, 62]),
    ]
    act2 = [
        (33, [45, 52, 55, 60, 55, 52], [52, 57, 60]),
        (35, [47, 50, 54, 59, 54, 50], [54, 59, 62]),
        (36, [48, 55, 57, 60, 55, 52], [52, 55, 60]),
        (43, [43, 50, 55, 59, 62, 59], [55, 59, 62]),
    ]
    act3 = [
        (36, [48, 52, 55, 59, 62, 55], [52, 55, 59]),
        (38, [45, 50, 54, 57, 54, 50], [50, 54, 57]),
        (35, [47, 51, 54, 59, 54, 51], [51, 54, 59]),
        (40, [40, 47, 52, 55, 59, 55], [52, 59, 64]),
    ]

    theme_a = [
        [(0.0, 0.90, 55, 68), (0.92, 0.12, 54, 50)],
        [(0.0, 0.72, 52, 72), (0.76, 0.28, 55, 58)],
    ]
    theme_b = [
        [(0.0, 0.50, 59, 78), (0.52, 0.48, 57, 70)],
        [(0.0, 0.88, 55, 66)],
    ]
    theme_climax = [
        [(0.0, 0.52, 62, 86), (0.54, 0.46, 60, 80)],
        [(0.0, 0.60, 59, 82), (0.64, 0.34, 57, 72)],
    ]

    ds = _density_scale(density)
    lead_cc: List[Tuple[float, int]] = [(0.0, 26)]
    trem_cc: List[Tuple[float, int]] = [(0.0, 20)]
    accents_6 = [1.14, 0.70, 0.60, 0.96, 0.68, 0.58]

    for bar in range(total_bars):
        t_s = bar * bar_sec
        if t_s >= dur - 0.2:
            break
        act, af = _act_at(t_s, dur)
        bar_b = ctx.sec_to_beat(t_s, bpm)
        is_end = (bar >= total_bars - 2)
        prog = act1 if act == 1 else (act2 if act == 2 else act3)
        bass_n, arp, swell = prog[bar % len(prog)]
        if is_end:
            bass_n, arp, swell = act1[0]

        is_breath_bar = (density == "minimal" and bar in (8, 17, 29, 41) and not is_end)

        base_g = 58 if act == 1 else (68 if act == 2 else 74)
        if is_end:
            t_nylon.strum_chord(bar_b, min(bar_beats * 1.4, (dur - t_s) / sec_per_beat - 0.05), [40, 47, 52, 55, 59], velocity=58, spread_beats=0.09, rng=rng)
        elif not is_breath_bar:
            for i in range(6):
                if act == 1 and bar < 2 and i == 5:
                    continue
                if density == "minimal" and bar % 4 == 3 and i in (2, 5):
                    continue
                step_b = i * 0.5
                vel = int(round(base_g * accents_6[i] * (0.86 + 0.20 * af))) + rng.randint(-4, 4)
                ring = max(0.4, (3.0 - step_b) + 0.45)
                t_nylon.note(bar_b + step_b + rng.uniform(-0.02, 0.02), ring, arp[i], velocity=max(24, min(98, vel)))

        if bar >= 4 and (bar % 2 == 0 or act >= 2) and not is_breath_bar:
            bv = int(50 + (18 if act == 2 else 26 if act == 3 else 10))
            t_bass.note(bar_b + rng.uniform(-0.015, 0.015), bar_beats * 0.90, bass_n, velocity=bv if not is_end else 44)

        if not is_breath_bar and not is_end and ((act == 1 and bar >= 5 and bar % 3 == 0) or (act >= 2 and bar % 2 == 1 and ds >= 0.65)):
            chim = swell[-1] + (12 if act == 3 else 0)
            if chim > 76:
                chim -= 12
            t_piezo.note(bar_b + 1.5 + rng.uniform(-0.02, 0.02), 1.9, chim, velocity=int(48 + act * 6))
            if act >= 2 and density != "minimal":
                t_piezo.note(bar_b + 2.5, 1.0, swell[1], velocity=42)

        if bar >= 8 and not is_end and not is_breath_bar:
            if (bar % 4 in (0, 1)) or (act == 3 and bar % 4 in (2, 3)):
                if act == 1:
                    ph = theme_a[bar % 2]
                elif act == 2:
                    ph = (theme_a if (bar // 4) % 2 == 0 else theme_b)[bar % 2]
                else:
                    ph = theme_climax[bar % 2] if (bar // 4) % 2 == 0 else theme_b[bar % 2]
                shift = 12 if lead_id == "dark_piano" else 0
                ph_shifted = [(f, d, p + shift, int(v * (0.9 if act < 3 else 1.04))) for f, d, p, v in ph]
                _add_composed_phrase(t_lead, bar_b, bar_beats, ph_shifted, rng)
                lead_cc.append((bar_b + 0.3, 62 + act * 18))
                lead_cc.append((bar_b + bar_beats - 0.1, 36 + act * 12))
            else:
                lead_cc.append((bar_b + 1.5, 34))
        elif is_end:
            lead_cc.append((bar_b, 64))
            t_lead.note(bar_b, min(bar_beats * 1.4, (dur - t_s) / sec_per_beat - 0.1), 52 + (12 if lead_id == "dark_piano" else 0), velocity=54)
            lead_cc.append((bar_b + bar_beats * 1.2, 16))
        else:
            lead_cc.append((bar_b + 1.5, 22))

        if act >= 2 and bar % 4 == 0 and not is_breath_bar:
            t_trem.strum_chord(bar_b + 0.05, min(bar_beats * 2.8, (dur - t_s) / sec_per_beat - 0.1), swell, velocity=44 if act == 2 else 54, spread_beats=0.09, rng=rng)
            trem_cc.append((bar_b + 0.1, 34))
            trem_cc.append((bar_b + bar_beats * 1.4, 88 if act == 3 else 68))
            trem_cc.append((bar_b + bar_beats * 2.8, 30))

    t_lead.expression_curve(lead_cc)
    t_trem.expression_curve(trem_cc)
    return b.build_cue_spec()


def _compose_sicario_minimal_dread(
    ctx: CompositionContext, slug: str, rng: random.Random, density: str, lead_voice: str, bpm_override: Optional[float]
) -> CueSpec:
    bpm = float(bpm_override) if (bpm_override and bpm_override > 0) else 56.0
    sec_per_beat = 60.0 / bpm
    bar_beats = 4.0
    bar_sec = bar_beats * sec_per_beat
    dur = max(6.0, ctx.duration_sec)
    total_bars = max(4, math.ceil(dur / bar_sec))

    b = CueBuilder(ctx, slug=slug)
    b.configure(title="Dead Air (Sicario Minimal)", bpm=bpm, time_sig=(4, 4), is_loop=ctx.is_loop)

    t_bass = b.add_track("Low Contrabass Drone", "upright_bass", gain=0.80, mixer_pan=0, stereo_sep=32)
    t_str = b.add_track("Bowed Dread Strings", "violin_ensemble", fx=[("rev_cathedral", 5200)], gain=0.84, mixer_pan=-200, stereo_sep=-28)
    lead_id = _pick_lead_preset(lead_voice, "broken_piano")
    t_echo = b.add_track(f"Motif - Cold {lead_id.title()}", lead_id, fx=[("rev_cathedral", 5000), ("delay_diffused", 2400)], gain=0.88, mixer_pan=650, stereo_sep=-18)
    t_piezo = b.add_track("Metallic Piezo Wire", "piezo_guitar", fx=[("rev_cathedral", 4600), ("delay_diffused", 2200)], gain=0.68, mixer_pan=-980, stereo_sep=-18)
    t_tom = b.add_track("Heartbeat Floor Tom", "fpc_rock_kit", fx=[("rev_hall", 3400)], gain=0.72, mixer_pan=0, stereo_sep=10)

    drones = [
        (37, [49, 56], 61),
        (37, [49, 50, 56], 62),
        (38, [50, 56, 61], 68),
        (32, [44, 51, 56], 63),
    ]
    str_cc: List[Tuple[float, int]] = [(0.0, 20)]

    for bar in range(total_bars):
        t_s = bar * bar_sec
        if t_s >= dur - 0.25:
            break
        act, af = _act_at(t_s, dur)
        bar_b = ctx.sec_to_beat(t_s, bpm)
        is_end = (bar >= total_bars - 2)
        root, cluster, chime = drones[(bar // 2) % len(drones)]
        if is_end:
            root, cluster, chime = drones[0]

        if bar % 2 == 0 or act == 3:
            t_bass.note(bar_b, bar_beats * 1.65 if (bar % 2 == 0 and not is_end) else bar_beats * 0.92, root, velocity=int(56 + act * 14))

        if (act == 1 and bar >= 2 and bar % 2 == 0) or act >= 2:
            if not (density == "minimal" and bar % 4 == 3 and act < 3):
                for idx, n in enumerate(cluster):
                    t_str.note(bar_b + idx * 0.08, bar_beats * 0.96, n, velocity=int(36 + act * 11 - idx * 3))
                str_cc.append((bar_b + 0.1, 24))
                str_cc.append((bar_b + 2.0, int(48 + act * 22)))
                str_cc.append((bar_b + 3.8, 22 if not is_end else 12))
        else:
            str_cc.append((bar_b + 2.0, 18))

        if (bar % 2 == 1 or act == 3) and not is_end:
            t_echo.sustain_pedal(bar_b, bar_b + bar_beats - 0.1)
            pitch = chime + (12 if (act == 3 and bar % 2 == 0) else 0)
            if pitch > 76:
                pitch -= 12
            t_echo.note(bar_b + (1.5 if bar % 4 == 1 else 2.5) + rng.uniform(-0.03, 0.03), 2.4, pitch, velocity=int(48 + act * 10))
            if act >= 2 and density != "minimal":
                t_echo.note(bar_b + 0.5, 2.0, pitch - 1, velocity=44)

        if bar >= 3 and (bar % 3 == 0 or (act == 3 and bar % 2 == 1)) and not is_end:
            t_piezo.note(bar_b + 2.0 + rng.uniform(-0.02, 0.02), 2.2, chime - 12 if chime > 68 else chime, velocity=int(46 + act * 8))

        if act >= 2 and not is_end:
            beats = (0.0, 2.0) if act == 2 else (0.0, 1.5, 2.0, 3.0)
            for bt in beats:
                v_base = 52 if act == 2 else 74
                t_tom.note(bar_b + bt + rng.uniform(-0.01, 0.01), 0.35, 36 if bt in (0.0, 2.0) else 41, velocity=v_base)
                if bt in (0.0, 2.0):
                    t_tom.note(bar_b + bt + 0.42, 0.30, 41, velocity=max(32, v_base - 18))

        if is_end and bar == total_bars - 1:
            t_echo.note(bar_b, 2.8, 61, velocity=46)
            t_piezo.note(bar_b + 0.04, 2.8, 49, velocity=40)

    t_str.expression_curve(str_cc)
    return b.build_cue_spec()


def _compose_noir_piano_rain(
    ctx: CompositionContext, slug: str, rng: random.Random, density: str, lead_voice: str, bpm_override: Optional[float]
) -> CueSpec:
    bpm = float(bpm_override) if (bpm_override and bpm_override > 0) else 66.0
    sec_per_beat = 60.0 / bpm
    bar_beats = 4.0
    bar_sec = bar_beats * sec_per_beat
    dur = max(6.0, ctx.duration_sec)
    total_bars = max(4, math.ceil(dur / bar_sec))

    b = CueBuilder(ctx, slug=slug)
    b.configure(title="Rain on Asphalt (Noir Piano)", bpm=bpm, time_sig=(4, 4), is_loop=ctx.is_loop)

    t_bass = b.add_track("Acoustic Upright Bass", "upright_bass", gain=0.66, mixer_pan=0, stereo_sep=32)
    t_piano = b.add_track("Motif - Dark Grand Piano", "dark_piano", fx=[("rev_cathedral", 4400), ("delay_tape", 1600)], gain=0.96, mixer_pan=-200, stereo_sep=-14)
    t_trem = b.add_track("Tremolo Electric Haze", "strat_tremolo", fx=[("rev_cathedral", 4800)], gain=0.72, mixer_pan=1350, stereo_sep=-26)
    t_trem.set_tremolo(True)
    t_cello = b.add_track("Solo Cello Counterline", "cello", fx=[("rev_hall", 4200)], gain=0.86, mixer_pan=-850, stereo_sep=-16)
    t_str = b.add_track("Warm Chamber Strings", "violin_ensemble", fx=[("rev_cathedral", 4600)], gain=0.68, mixer_pan=450, stereo_sep=-24)

    chords = [
        (33, [45, 52, 57, 60], [64, 60, 59]),
        (29, [41, 48, 52, 57], [60, 57, 55]),
        (38, [45, 50, 52, 57], [62, 60, 57]),
        (32, [44, 52, 56, 59], [59, 60, 64]),
    ]
    cello_cc: List[Tuple[float, int]] = [(0.0, 24)]
    trem_cc: List[Tuple[float, int]] = [(0.0, 24)]

    for bar in range(total_bars):
        t_s = bar * bar_sec
        if t_s >= dur - 0.2:
            break
        act, _ = _act_at(t_s, dur)
        bar_b = ctx.sec_to_beat(t_s, bpm)
        is_end = (bar >= total_bars - 2)
        bass_n, vo, mel = chords[bar % len(chords)]
        if is_end:
            bass_n, vo, mel = chords[0]

        t_piano.sustain_pedal(bar_b + 0.04, bar_b + bar_beats - 0.08)
        if bar % 2 == 0 or act >= 2:
            t_piano.strum_chord(bar_b, bar_beats * 0.92, vo, velocity=int(48 + act * 10), spread_beats=0.075, rng=rng)
        if not is_end:
            t_piano.note(bar_b + 1.5 + rng.uniform(-0.02, 0.02), 1.8, mel[0] + 12, velocity=int(54 + act * 10))
            if bar % 2 == 1 and density != "minimal":
                t_piano.note(bar_b + 3.0, 0.95, mel[1] + 12, velocity=int(48 + act * 8))

        if bar >= 4 and (bar % 2 == 0 or act == 3):
            t_bass.note(bar_b, bar_beats * 0.90, bass_n, velocity=int(48 + act * 12))

        if act >= 2 and bar % 2 == 0:
            t_trem.strum_chord(bar_b + 0.06, bar_beats * 1.85, [v + 12 if v < 52 else v for v in vo[:3]], velocity=46 + act * 4, spread_beats=0.09, rng=rng)
            trem_cc.append((bar_b + 2.0, 56 + act * 14))

        if (act == 2 and bar % 4 in (0, 1)) or (act == 3 and bar % 2 == 0):
            t_cello.note(bar_b + 0.5, bar_beats * 0.85, mel[0], velocity=int(52 + act * 12))
            cello_cc.append((bar_b + 0.6, 38))
            cello_cc.append((bar_b + 2.2, 74 + act * 16))
            cello_cc.append((bar_b + 3.7, 30))

        if act == 3 and not is_end:
            for n in vo[:3]:
                t_str.note(bar_b + 0.05, bar_beats * 0.95, n, velocity=48)

    t_cello.expression_curve(cello_cc)
    t_trem.expression_curve(trem_cc)
    return b.build_cue_spec()


def _compose_tense_pulse_percussion(
    ctx: CompositionContext, slug: str, rng: random.Random, density: str, lead_voice: str, bpm_override: Optional[float]
) -> CueSpec:
    bpm = float(bpm_override) if (bpm_override and bpm_override > 0) else 94.0
    sec_per_beat = 60.0 / bpm
    bar_beats = 4.0
    bar_sec = bar_beats * sec_per_beat
    dur = max(6.0, ctx.duration_sec)
    total_bars = max(4, math.ceil(dur / bar_sec))

    b = CueBuilder(ctx, slug=slug)
    b.configure(title="Floor Nine (Covert Live Pulse)", bpm=bpm, time_sig=(4, 4), is_loop=ctx.is_loop)

    t_bass = b.add_track("Ibanez Fingered Bass", "electric_bass", gain=0.72, mixer_pan=0, stereo_sep=28)
    t_mute = b.add_track("Muted Stealth Guitar", "strat_mute", fx=[("rev_small", 2000), ("delay_tape", 1600)], gain=0.92, mixer_pan=-900, stereo_sep=-14)
    t_piezo = b.add_track("Piezo Tension Stabs", "piezo_guitar", fx=[("rev_hall", 3200)], gain=0.74, mixer_pan=950, stereo_sep=-16)
    lead_id = _pick_lead_preset(lead_voice, "cello")
    t_lead = b.add_track(f"Motif - {lead_id.title()}", lead_id, fx=[("rev_hall", 3600)], gain=0.88, mixer_pan=250, stereo_sep=-16)
    t_drums = b.add_track("Live Groove Bias Drums", "fpc_rock_kit", fx=[("rev_small", 2200)], gain=0.96, mixer_pan=0, stereo_sep=0)

    riffs = [40, 40, 41, 40, 40, 43, 41, 39]
    lead_cc: List[Tuple[float, int]] = [(0.0, 26)]

    for bar in range(total_bars):
        t_s = bar * bar_sec
        if t_s >= dur - 0.15:
            break
        act, _ = _act_at(t_s, dur)
        bar_b = ctx.sec_to_beat(t_s, bpm)
        is_end = (bar >= total_bars - 2)
        r = riffs[bar % len(riffs)]
        if is_end:
            r = 40

        if is_end:
            t_bass.note(bar_b, bar_beats * 0.9, 40, velocity=82)
            t_drums.note(bar_b, 0.5, 49 if bar == total_bars - 2 else 36, velocity=78)
            t_lead.note(bar_b, bar_beats * 0.9, 52 if lead_id == "cello" else 64, velocity=70)
            lead_cc.append((bar_b + bar_beats * 0.85, 18))
            continue

        if bar >= 2:
            steps = (0.0, 1.5, 2.0) if act == 1 else (0.0, 0.75, 1.5, 2.0, 2.75, 3.5)
            for st in steps:
                p = r if st not in (2.75, 3.5) else r + 7
                if p > 48:
                    p -= 12
                t_bass.note(bar_b + st + rng.uniform(-0.006, 0.006), 0.34, p, velocity=int(56 + act * 14 + (10 if st in (0.0, 2.0) else 0)))

        m_steps = (0.0, 1.5, 3.0) if act == 1 else (0.0, 0.75, 1.5, 2.0, 2.75, 3.5)
        if density == "full" and act >= 2:
            m_steps = tuple(i * 0.5 for i in range(8))
        for st in m_steps:
            p = r + 12
            v = int(50 + act * 14 + (12 if st in (0.0, 1.5, 3.0) else -6))
            t_mute.note(bar_b + st + rng.uniform(-0.007, 0.007), 0.24, p, velocity=v)

        if act == 1:
            t_drums.note(bar_b, 0.25, 36, velocity=64)
            if bar % 2 == 1:
                t_drums.note(bar_b + 2.0, 0.2, 37, velocity=54)
        elif act == 2:
            for bt, dn, dv in [(0.0, 36, 80), (0.75, 41, 66), (1.5, 43, 72), (2.0, 36, 78), (3.0, 37, 68), (3.5, 41, 64)]:
                t_drums.note(bar_b + bt + rng.uniform(-0.008, 0.008), 0.22, dn, velocity=dv)
            for h in range(0, 4):
                t_drums.note(bar_b + h + 0.5, 0.14, 42, velocity=40)
        else:
            for bt, dn, dv in [(0.0, 36, 98), (0.75, 41, 82), (1.0, 38, 86), (1.5, 43, 88), (2.0, 36, 94), (2.5, 41, 78), (3.0, 38, 94), (3.5, 45, 86)]:
                t_drums.note(bar_b + bt + rng.uniform(-0.008, 0.008), 0.22, dn, velocity=dv)
            if bar % 8 == 0:
                t_drums.note(bar_b, 0.8, 49, velocity=80)

        if act >= 2 and bar % 2 == 0:
            t_piezo.strum_chord(bar_b + 1.5, 0.65, [r + 12, r + 19, r + 24], velocity=62 + act * 8, spread_beats=0.025, rng=rng)

        if act >= 2 and bar % 2 == 0:
            p_top = (r + 24) if lead_id != "cello" else (r + 12 + (7 if act == 3 else 3))
            t_lead.note(bar_b, 2.2, p_top, velocity=64 + act * 14)
            t_lead.note(bar_b + 2.5, 1.3, p_top - 1, velocity=56 + act * 12)
            lead_cc.append((bar_b + 0.2, 62 + act * 18))
            lead_cc.append((bar_b + 3.6, 40 + act * 10))

    t_lead.expression_curve(lead_cc)
    return b.build_cue_spec()


def _compose_ambient_cinematic(
    ctx: CompositionContext, slug: str, rng: random.Random, density: str, lead_voice: str, bpm_override: Optional[float]
) -> CueSpec:
    bpm = float(bpm_override) if (bpm_override and bpm_override > 0) else 54.0
    sec_per_beat = 60.0 / bpm
    bar_beats = 4.0
    bar_sec = bar_beats * sec_per_beat
    dur = max(6.0, ctx.duration_sec)
    total_bars = max(4, math.ceil(dur / bar_sec))

    b = CueBuilder(ctx, slug=slug)
    b.configure(title="Open Horizon (Ambient Strings)", bpm=bpm, time_sig=(4, 4), is_loop=ctx.is_loop)

    t_bass = b.add_track("Warm Upright Pedal", "upright_bass", gain=0.58, mixer_pan=0, stereo_sep=32)
    t_str = b.add_track("Wide Bowed Strings", "violin_ensemble", fx=[("rev_cathedral", 5400)], gain=0.84, mixer_pan=0, stereo_sep=-30)
    t_choir = b.add_track("Distant Choir Breath", "choir", fx=[("rev_cathedral", 5600)], gain=0.72, mixer_pan=0, stereo_sep=-32)
    t_piano = b.add_track("Motif - Intimate Piano", "close_grand", fx=[("rev_cathedral", 4800), ("delay_diffused", 2200)], gain=0.82, mixer_pan=600, stereo_sep=-18)

    chords = [
        (38, [50, 57, 62, 64]),
        (34, [46, 53, 57, 62]),
        (36, [48, 55, 59, 64]),
        (33, [45, 52, 57, 60]),
    ]
    str_cc: List[Tuple[float, int]] = [(0.0, 22)]
    choir_cc: List[Tuple[float, int]] = [(0.0, 14)]

    for bar in range(total_bars):
        t_s = bar * bar_sec
        if t_s >= dur - 0.25:
            break
        act, _ = _act_at(t_s, dur)
        bar_b = ctx.sec_to_beat(t_s, bpm)
        bass_n, vo = chords[(bar // 2) % len(chords)]

        if bar % 2 == 0:
            t_bass.note(bar_b, bar_beats * 1.9, bass_n, velocity=48 + act * 8)
            for idx, n in enumerate(vo):
                t_str.note(bar_b + idx * 0.08, bar_beats * 1.92, n, velocity=42 + act * 8)
            str_cc.append((bar_b + 0.2, 24))
            str_cc.append((bar_b + bar_beats, 62 + act * 16))
            str_cc.append((bar_b + bar_beats * 1.9, 26))

        if act >= 2 and bar % 2 == 0:
            t_choir.note(bar_b + 0.3, bar_beats * 1.85, vo[1] + 12, velocity=38 + act * 6)
            t_choir.note(bar_b + 0.5, bar_beats * 1.75, vo[2], velocity=34 + act * 6)
            choir_cc.append((bar_b + 0.4, 18))
            choir_cc.append((bar_b + bar_beats, 58 + act * 14))
            choir_cc.append((bar_b + bar_beats * 1.85, 16))

        if bar % 2 == 1 or act == 3:
            t_piano.sustain_pedal(bar_b, bar_b + bar_beats - 0.1)
            t_piano.note(bar_b + 1.0, 2.8, vo[-1] + 12, velocity=46 + act * 8)

    t_str.expression_curve(str_cc)
    t_choir.expression_curve(choir_cc)
    return b.build_cue_spec()


def _compose_bass_to_strings_elegy(
    ctx: CompositionContext, slug: str, rng: random.Random, density: str, lead_voice: str, bpm_override: Optional[float]
) -> CueSpec:
    """Three-stage emotional transformation:
       Act I  (0% - 34%): Tense deep low contrabass & dark sub-cello pedal (NO melody, NO guitar!)
       Act II (34% - 66%): Austere sustained bowed strings enter calmly over brooding bass
       Act III(66% - 100%): Harmony melts into quiet, devastated, restrained D-minor grief
    """
    bpm = float(bpm_override) if (bpm_override and bpm_override > 0) else 56.0
    sec_per_beat = 60.0 / bpm
    bar_beats = 4.0
    bar_sec = bar_beats * sec_per_beat
    dur = max(8.0, ctx.duration_sec)
    total_bars = max(4, math.ceil(dur / bar_sec))

    b = CueBuilder(ctx, slug=slug)
    b.configure(title="Heavy Ground (Bass → Sad Strings)", bpm=bpm, time_sig=(4, 4), is_loop=ctx.is_loop)

    t_bass = b.add_track("Deep Contrabass Tension", "upright_bass", gain=1.08, mixer_pan=0, stereo_sep=32)
    t_low_str = b.add_track("Low Bowed Cellos & Basses", "violin_ensemble", fx=[("rev_hall", 3200)], gain=0.86, mixer_pan=-240, stereo_sep=-20)
    t_mid_str = b.add_track("Sustained Sad Strings", "violin_ensemble", fx=[("rev_cathedral", 4000)], gain=0.90, mixer_pan=300, stereo_sep=-26)
    t_cello = b.add_track("Motif - Solo Cello Elegy", "cello", fx=[("rev_hall", 3800)], gain=0.98, mixer_pan=-120, stereo_sep=-14)
    t_piano = b.add_track("Quiet Dark Piano", "dark_piano", fx=[("rev_cathedral", 3800)], gain=0.62, mixer_pan=520, stereo_sep=-16)

    t_act2 = dur * 0.34
    t_act3 = dur * 0.65
    for ct in (ctx.cut_timestamps or []):
        c = float(ct)
        if dur * 0.25 <= c <= dur * 0.45:
            t_act2 = c
            break
    for ct in (ctx.cut_timestamps or []):
        c = float(ct)
        if max(t_act2 + 4.0, dur * 0.56) <= c <= dur * 0.78:
            t_act3 = c
            break

    act1_tension = [
        (38, [38, 45],       [50, 57],          []),
        (39, [39, 45],       [51, 57],          []),
    ]
    act2_reveal = [
        (38, [38, 45],       [50, 53, 57],      [(0.08, 0.90, 57)]),
        (34, [34, 41],       [46, 53, 57],      [(0.08, 0.90, 58)]),
        (33, [33, 40],       [45, 52, 57],      [(0.08, 0.55, 57), (0.60, 0.40, 55)]),
        (38, [38, 45],       [50, 53, 57],      [(0.08, 0.90, 53)]),
    ]
    act3_grief = [
        (34, [34, 41],       [50, 53, 57, 62],  [(0.05, 0.92, 62)]),
        (31, [31, 38],       [50, 55, 58, 62],  [(0.05, 0.58, 60), (0.60, 0.38, 58)]),
        (33, [33, 40],       [48, 52, 57, 60],  [(0.05, 0.92, 57)]),
        (38, [38, 45],       [50, 53, 57, 64],  [(0.05, 0.95, 57)]),
    ]

    low_cc: List[Tuple[float, int]] = [(0.0, 52)]
    mid_cc: List[Tuple[float, int]] = [(0.0, 8)]
    cel_cc: List[Tuple[float, int]] = [(0.0, 12)]

    for bar in range(total_bars):
        t_s = bar * bar_sec
        if t_s >= dur - 0.25:
            break
        bar_b = ctx.sec_to_beat(t_s, bpm)
        b_len = min(bar_beats, (dur - t_s) / sec_per_beat - 0.04)
        is_end = (bar == total_bars - 1) or (t_s + bar_sec >= dur - 0.6)

        if t_s < t_act2:
            bass_n, low_iv, _sc, _cp = act1_tension[bar % len(act1_tension)]
            t_bass.note(bar_b, b_len * 0.48, bass_n, velocity=92 if bar % 2 == 0 else 86)
            if b_len > 2.4:
                t_bass.note(bar_b + 2.0, min(1.85, b_len - 2.05), bass_n + (1 if bar % 2 == 1 else 0), velocity=74)
            for idx, ln in enumerate(low_iv):
                t_low_str.note(bar_b + idx * 0.06, b_len * 0.98, ln, velocity=48 - idx * 6)
            p_act1 = t_s / max(1.0, t_act2)
            low_cc.append((bar_b + 0.2, int(46 + p_act1 * 28)))
            mid_cc.append((bar_b + 1.0, 10))
            cel_cc.append((bar_b + 1.0, 14))

        elif t_s < t_act3:
            j = bar - int(t_act2 / bar_sec)
            bass_n, low_iv, sc, cp = act2_reveal[j % len(act2_reveal)]
            p_act2 = (t_s - t_act2) / max(1.0, t_act3 - t_act2)

            t_bass.note(bar_b, b_len * 0.92, bass_n, velocity=76)
            for idx, ln in enumerate(low_iv):
                t_low_str.note(bar_b + idx * 0.05, b_len * 0.98, ln, velocity=56)
            for idx, sn in enumerate(sc):
                t_mid_str.note(bar_b + idx * 0.07, b_len * 0.98, sn, velocity=int(48 + p_act2 * 20 - idx * 3))
            for frac, df, p in cp:
                if frac * b_len < b_len - 0.15:
                    t_cello.note(bar_b + frac * b_len, min(b_len * df, b_len - frac * b_len - 0.05), p, velocity=int(58 + p_act2 * 18))

            low_cc.append((bar_b + 0.2, int(70 + p_act2 * 12)))
            mid_cc.append((bar_b + 0.2, int(48 + p_act2 * 38)))
            cel_cc.append((bar_b + 0.2, int(52 + p_act2 * 36)))

        else:
            j = bar - int(t_act3 / bar_sec)
            bass_n, low_iv, sc, cp = act3_grief[-1] if is_end else act3_grief[j % len(act3_grief)]
            p_act3 = (t_s - t_act3) / max(1.0, dur - t_act3)
            fade = 0.72 if is_end else (1.0 - 0.18 * p_act3)

            t_bass.note(bar_b, b_len * 0.95, bass_n, velocity=int(64 * fade))
            for idx, ln in enumerate(low_iv):
                t_low_str.note(bar_b + idx * 0.05, b_len * 0.98, ln, velocity=int(50 * fade))
            for idx, sn in enumerate(sc):
                t_mid_str.note(bar_b + idx * 0.08, b_len * 0.98, sn, velocity=int((68 - idx * 3) * fade))
            for frac, df, p in cp:
                if frac * b_len < b_len - 0.15:
                    t_cello.note(bar_b + frac * b_len, min(b_len * df, b_len - frac * b_len - 0.04), p, velocity=int(74 * fade))

            if j == 0 or is_end:
                t_piano.sustain_pedal(bar_b, bar_b + b_len - 0.05)
                t_piano.note(bar_b + 0.04, b_len * 0.92, 62 if not is_end else 57, velocity=int(44 * fade))

            end_val = 28 if is_end else int(82 - p_act3 * 22)
            low_cc.append((bar_b + 0.2, int(68 if not is_end else 30)))
            mid_cc.append((bar_b + 0.2, end_val))
            cel_cc.append((bar_b + 0.2, end_val + 4 if not is_end else 24))

    t_low_str.expression_curve(low_cc)
    t_mid_str.expression_curve(mid_cc)
    t_cello.expression_curve(cel_cc)
    return b.build_cue_spec()


def compose_organic_score(
    scene_analysis: Dict[str, Any],
    *,
    is_loop: bool = False,
    slug: str = "cinescore_organic",
    seed: int = 2135,
    style_preset: str = "auto",
    density: str = "minimal",
    lead_voice: str = "auto",
    bpm_override: Optional[float] = None,
) -> CueSpec:
    """Dispatch to one of 6 distinct, spacious, live-acoustic cinematic compositions."""
    rng = random.Random(seed)
    ctx = CompositionContext(scene_analysis, is_loop=is_loop)
    style = _resolve_style(scene_analysis, style_preset)

    if style == "bass_to_strings_elegy":
        cue = _compose_bass_to_strings_elegy(ctx, slug, rng, density, lead_voice, bpm_override)
    elif style == "tlou_guitar_cello":
        cue = _compose_tlou_guitar_cello(ctx, slug, rng, density, lead_voice, bpm_override)
    elif style == "sicario_minimal_dread":
        cue = _compose_sicario_minimal_dread(ctx, slug, rng, density, lead_voice, bpm_override)
    elif style == "tense_pulse_percussion":
        cue = _compose_tense_pulse_percussion(ctx, slug, rng, density, lead_voice, bpm_override)
    elif style == "ambient_cinematic":
        cue = _compose_ambient_cinematic(ctx, slug, rng, density, lead_voice, bpm_override)
    else:
        cue = _compose_noir_piano_rain(ctx, slug, rng, density, lead_voice, bpm_override)

    cue.tracks = [t for t in cue.tracks if t.notes]
    return cue
