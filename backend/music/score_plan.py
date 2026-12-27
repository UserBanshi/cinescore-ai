"""Compile a validated musical plan into deterministic FL Studio parts."""
from __future__ import annotations

import math
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from .flp_engine import CueSpec
from .music_dsl import CompositionContext, CueBuilder, TrackBuilder, note, scale_notes


Degree = Annotated[int, Field(ge=1, le=7)]
Palette = Literal["chamber", "playful", "adventure", "suspense"]

PRESETS: dict[Palette, tuple[str, str, str, str, str]] = {
    "chamber": ("upright_bass", "acoustic_nylon", "close_grand", "cello", "reverse_strings"),
    "playful": ("upright_bass", "piezo_guitar", "flute", "close_grand", "studio_perc_tap"),
    "adventure": ("upright_bass", "violin_ensemble", "grand_piano", "choir_ahh", "cinema_boom"),
    "suspense": ("upright_bass", "strat_mute", "dark_piano", "strat_tremolo", "cinema_boom"),
}


class ScorePhrase(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)

    start_sec: Annotated[float, Field(ge=0)]
    chords: Annotated[list[Degree], Field(min_length=1, max_length=4)]
    texture: Literal["sparse", "flowing", "pulsed"]
    energy: Annotated[int, Field(ge=1, le=5)]


class ScorePlan(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)

    title: Annotated[str, Field(min_length=1, max_length=80)]
    bpm: Annotated[int, Field(ge=48, le=150)]
    meter: Literal["3/4", "4/4", "6/8"]
    tonic: Literal["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
    mode: Literal["major", "minor", "dorian", "harmonic_minor"]
    palette: Palette
    motif: Annotated[list[Degree], Field(min_length=3, max_length=5)]
    variation: Literal["answer", "higher", "slower", "inverted"]
    ending: Literal["resolve", "suspend", "fade"]
    phrases: Annotated[list[ScorePhrase], Field(min_length=2, max_length=8)]

    def validate_scene(self, duration_sec: float) -> None:
        starts = [phrase.start_sec for phrase in self.phrases]
        if starts[0] != 0 or starts != sorted(set(starts)) or starts[-1] >= duration_sec:
            raise ValueError(f"Phrase starts must begin at zero and increase within {duration_sec:g}s")
        if len(set(self.motif)) < 2:
            raise ValueError("The motif must contain at least two different scale degrees")


def scoring_events(ctx: CompositionContext) -> list[tuple[float, str]]:
    defaults = {"impact": "accent", "micro_freeze": "release", "emotional_swell": "swell"}
    events = {}
    for event in ctx.hitpoints:
        at = event["time_sec"]
        if not 0 <= at < ctx.duration_sec:
            continue
        gesture = event.get("gesture") or defaults.get(event.get("type"), "transition")
        if gesture in ("accent", "release", "swell"):
            events.setdefault(at, gesture)
    return sorted(events.items())


def release_windows(ctx: CompositionContext) -> list[tuple[float, float]]:
    events = scoring_events(ctx)
    return [
        (at, min(ctx.duration_sec, at + 0.54, next_at))
        for (at, gesture), next_at in zip(events, [t for t, _ in events[1:]] + [ctx.duration_sec])
        if gesture == "release"
    ]


def compile_score_plan(plan: ScorePlan, ctx: CompositionContext, slug: str, variant: int = 0) -> CueSpec:
    plan.validate_scene(ctx.duration_sec)
    builder = CueBuilder(ctx, slug)
    numerator, denominator = map(int, plan.meter.split("/"))
    builder.configure(title=plan.title, bpm=plan.bpm, time_sig=(numerator, denominator))
    bass_patch, harmony_patch, lead_patch, pad_patch, accent_patch = PRESETS[plan.palette]
    hall_mix = 3400 if variant else 4100
    bass = builder.add_track("Sub / Bass", bass_patch, gain=0.92, stereo_sep=32)
    pad = builder.add_track(
        "Atmosphere Pad", pad_patch,
        fx=[("chorus_vintage", 2600), ("rev_cathedral", 4600)],
        gain=0.68, stereo_sep=-28,
    )
    harmony = builder.add_track(
        "Harmony", harmony_patch,
        fx=[("rev_hall", hall_mix)],
        gain=0.86 if variant else 0.78, mixer_pan=-900, stereo_sep=-16,
    )
    lead = builder.add_track(
        "Motif", lead_patch,
        fx=[("rev_hall", hall_mix - 400), ("delay_tape", 1800)],
        gain=0.94 if variant else 1.02, mixer_pan=700, stereo_sep=-10,
    )
    events = scoring_events(ctx)
    attack = (
        builder.add_track(
            "Cinema Accents", accent_patch,
            fx=[("rev_hall", 3800)],
            gain=0.72 if variant else 0.66, stereo_sep=-12,
        )
        if any(gesture == "accent" for _, gesture in events) else None
    )
    pauses = release_windows(ctx)
    beat_sec = 60 / plan.bpm
    pitches = scale_notes(plan.tonic, plan.mode, 2, 6)
    beats_per_bar = numerator * 4 / denominator

    def put(track: TrackBuilder, at: float, length: float, pitch: int, velocity: int) -> None:
        end = min(ctx.duration_sec, at + length)
        for pause_start, pause_end in pauses:
            if pause_start <= at < pause_end:
                velocity = round(velocity * (0.58 if track is pad else 0.42))
            elif at < pause_start < end and track is not pad:
                velocity = round(velocity * 0.85)
        if end > at:
            velocity = round(velocity * 0.72) if ctx.is_in_speech(at) and track is not bass else velocity
            jitter = ((int(at * 100) + pitch) % 7 - 3) * 0.004
            track.note(max(0.0, at + jitter) / beat_sec, (end - at) / beat_sec, pitch, velocity=velocity, clamp_register=True)

    ends = [phrase.start_sec for phrase in plan.phrases[1:]] + [ctx.duration_sec]
    previous_voicing: list[int] = []
    for index, (phrase, end) in enumerate(zip(plan.phrases, ends)):
        span = end - phrase.start_sec
        final = index == len(plan.phrases) - 1
        degrees = list(phrase.chords)
        if final and plan.ending == "resolve":
            degrees[-1] = 1
        chord_count = max(len(degrees), math.ceil(span / (beat_sec * beats_per_bar * 2)))
        chord_degrees = [degrees[i % len(degrees)] for i in range(chord_count - 1)] + [degrees[-1]]
        cell = span / chord_count
        energy = phrase.energy * 7
        release_at = next((end_at for start_at, end_at in pauses if start_at <= phrase.start_sec < end_at), phrase.start_sec)
        for cell_index, degree in enumerate(chord_degrees):
            at = phrase.start_sec + cell * cell_index
            chord_pitches = [pitches[14 + degree - 1 + offset] for offset in (0, 2, 4)]
            if final and cell_index == chord_count - 1 and plan.ending == "suspend":
                chord_pitches[1] = pitches[14 + degree]
            inversions = [sorted(chord_pitches[i:] + [p + 12 for p in chord_pitches[:i]]) for i in range(3)]
            target = previous_voicing or [59, 64, 67]
            voicing = min(inversions, key=lambda group: sum(abs(a - b) for a, b in zip(group, target)))
            previous_voicing = voicing
            velocity = 37 + energy - (12 if final and plan.ending == "fade" else 0)
            put(bass, at, cell * 0.94, pitches[degree - 1], velocity + 10)
            pad_notes = [voicing[0] - 12, voicing[1], voicing[2]]
            for v_idx, p_note in enumerate(pad_notes):
                put(pad, at, cell * 1.02, p_note, max(28, velocity - 12 - v_idx * 3))
            if phrase.texture == "pulsed" and cell > beat_sec * 1.5:
                for pulse in range(1, math.ceil(cell / beat_sec)):
                    put(bass, at + pulse * beat_sec, min(beat_sec * 0.56, cell - pulse * beat_sec),
                        pitches[degree + 3], velocity - 4)
            if phrase.texture == "flowing" or (variant and phrase.texture == "pulsed"):
                step = min(beat_sec * 0.52, cell / 4)
                for tick in range(math.ceil(cell / step)):
                    put(harmony, at + tick * step, min(1.45 * step, cell - tick * step),
                        voicing[tick % 3], velocity + (5 if tick % 3 == 0 else -3))
            else:
                for voice, pitch in enumerate(voicing):
                    offset = voice * min(0.026, cell * 0.05)
                    put(harmony, at + offset, cell * (0.53 if phrase.texture == "pulsed" else 0.91) - offset,
                        pitch, velocity - 3 * voice)

        degrees = plan.motif
        octave = 21 if plan.palette == "playful" else 14
        if index:
            if plan.variation == "answer":
                ending = 1 if degrees[-1] != 1 else 3
                degrees = [*degrees[:-1], ending]
            elif plan.variation == "inverted":
                degrees = [8 - degree for degree in degrees]
            elif plan.variation == "higher":
                octave += 7
        rhythm = [1.0, 0.68, 1.48, 0.88, 1.25] if not variant else [0.72, 1.28, 0.78, 1.40, 1.10]
        offset = 0.0 if not index else min(0.11 if variant else 0.05, span * 0.06)
        at = release_at + offset
        step = min(beat_sec * (0.78 if index and plan.variation == "slower" else 0.52),
                   (end - at) * 0.93 / sum(rhythm[:len(degrees)]))
        for k, degree in enumerate(degrees):
            length = step * rhythm[k]
            pitch = pitches[octave + degree - 1]
            if k == len(degrees) - 1 and final and plan.ending == "resolve":
                pitch = pitches[octave]
            put(lead, at, length * (0.69 if phrase.texture == "pulsed" else 0.90), pitch,
                51 + energy + (10, -5, 6, -6, -3)[k] - (8 if final and plan.ending == "fade" else 0))
            at += length

    for at, gesture in events:
        if gesture == "accent" and attack is not None:
            velocity = 92 if variant else 86
            pitch = 58 if accent_patch in ("cinema_boom", "timpani") else note(plan.tonic, 5)
            put(attack, at, 0.85, pitch, velocity)
            put(lead, at, 0.42, note(plan.tonic, 5), 82 if variant else 76)
        if gesture == "swell":
            start = max(0.0, at - beat_sec * 0.9)
            for step in range(3):
                onset = start + (at - start) * step / 3
                put(lead, onset, max(0.10, (at - start) / 3), pitches[14 + (0, 2, 4)[step]], 58 + step * 14)
            put(harmony, at, beat_sec * 0.78, pitches[18], 90 if variant else 83)

    cue = builder.build_cue_spec()
    cue.tracks = [track for track in cue.tracks if track.notes]
    return cue
