"""Safe AST-validated Python Composition DSL + Music Theory Helpers + Static QA."""
from __future__ import annotations

import ast
import math
import random
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from .fl_presets import FX_PRESETS, GENERATOR_PRESETS
from .flp_engine import CueSpec, FxSlotSpec, NoteSpec, TrackSpec, _normalize_stereo_sep


_NOTE_SEMITONES = {
    "C": 0, "B#": 0,
    "C#": 1, "DB": 1,
    "D": 2,
    "D#": 3, "EB": 3,
    "E": 4, "FB": 4,
    "F": 5, "E#": 5,
    "F#": 6, "GB": 6,
    "G": 7,
    "G#": 8, "AB": 8,
    "A": 9,
    "A#": 10, "BB": 10,
    "B": 11, "CB": 11,
}

_SCALES = {
    "major": [0, 2, 4, 5, 7, 9, 11],
    "minor": [0, 2, 3, 5, 7, 8, 10],
    "aeolian": [0, 2, 3, 5, 7, 8, 10],
    "harmonic_minor": [0, 2, 3, 5, 7, 8, 11],
    "melodic_minor": [0, 2, 3, 5, 7, 9, 11],
    "dorian": [0, 2, 3, 5, 7, 9, 10],
    "phrygian": [0, 1, 3, 5, 7, 8, 10],
    "lydian": [0, 2, 4, 6, 7, 9, 11],
    "mixolydian": [0, 2, 4, 5, 7, 9, 10],
    "locrian": [0, 1, 3, 5, 6, 8, 10],
    "pentatonic_minor": [0, 3, 5, 7, 10],
    "pentatonic_major": [0, 2, 4, 7, 9],
}

_CHORDS = {
    "maj": [0, 4, 7],
    "m": [0, 3, 7],
    "min": [0, 3, 7],
    "dim": [0, 3, 6],
    "aug": [0, 4, 8],
    "5": [0, 7],
    "sus2": [0, 2, 7],
    "sus4": [0, 5, 7],
    "m7": [0, 3, 7, 10],
    "maj7": [0, 4, 7, 11],
    "7": [0, 4, 7, 10],
    "dim7": [0, 3, 6, 9],
    "m7b5": [0, 3, 6, 10],
    "add9": [0, 4, 7, 14],
    "madd9": [0, 3, 7, 14],
    "m9": [0, 3, 7, 10, 14],
    "maj9": [0, 4, 7, 11, 14],
}


def note(name: str, octave: int = 4) -> int:
    key = name.strip().upper().replace("♯", "#").replace("♭", "B")
    if key not in _NOTE_SEMITONES:
        raise ValueError(f"Unknown note name: {name}")
    return max(0, min(127, 12 * (int(octave) + 1) + _NOTE_SEMITONES[key]))


def scale_notes(root_name: str, mode: str = "minor", octave_low: int = 3, octave_high: int = 5) -> List[int]:
    m = mode.strip().lower().replace(" ", "_")
    intervals = _SCALES.get(m, _SCALES["minor"])
    root_pc = _NOTE_SEMITONES.get(root_name.strip().upper(), 2)
    out: List[int] = []
    for octv in range(int(octave_low), int(octave_high) + 1):
        base = 12 * (octv + 1) + root_pc
        for iv in intervals:
            midi = base + iv
            if 0 <= midi <= 127:
                out.append(midi)
    return sorted(set(out))


def chord(root_name: str, quality: str = "m", octave: int = 4) -> List[int]:
    root = note(root_name, octave)
    q = quality.strip().lower()
    ivs = _CHORDS.get(q, _CHORDS["m"])
    return [max(0, min(127, root + iv)) for iv in ivs]


def humanize(beat: float, amt: float = 0.018, rng: Optional[random.Random] = None) -> float:
    r = rng or random
    return max(0.0, float(beat) + r.uniform(-amt, amt))


def vel_var(base: int, spread: int = 6, rng: Optional[random.Random] = None) -> int:
    r = rng or random
    return max(12, min(125, int(base) + r.randint(-spread, spread)))


class CompositionContext:
    """Read-only scene telemetry & sync helper passed to compose(ctx, cue)."""

    def __init__(self, scene_analysis: Dict[str, Any], is_loop: bool = False):
        self.raw = scene_analysis
        seg = scene_analysis.get("segment", {})
        self.duration_sec: float = float(seg.get("duration_sec") or 10.0)
        self.is_loop: bool = bool(is_loop)
        self.director_note: str = scene_analysis.get("director_note", "")

        l1 = scene_analysis.get("layer1_visual", {})
        self.visual_averages = l1.get("averages", {})
        self.visual_pressure_delta = l1.get("visual_pressure_delta", {})
        self.mood_tags = l1.get("mood_tags", [])
        self._vis_tl = l1.get("timeline", [])

        l2 = scene_analysis.get("layer2_kinetic", {})
        self.avg_flow = float(l2.get("avg_flow") or 0.0)
        self.peak_flow = float(l2.get("peak_flow") or 0.0)
        self.cut_timestamps = l2.get("cut_timestamps", [])
        self.editing_pace = l2.get("editing_pace", "measured")
        self.micro_freezes = l2.get("micro_freezes", [])
        self._kin_tl = l2.get("timeline", [])

        l3 = scene_analysis.get("layer3_acoustic", {})
        self.has_audio = bool(l3.get("has_audio", False))
        self.acoustic_mode = l3.get("mode", "silent_film_scoring")
        self.speech_segments = l3.get("speech_segments", [])
        self.emotional_pockets = l3.get("emotional_pockets", [])

        l4 = scene_analysis.get("layer4_semantic", {})
        self.scene_summary = l4.get("scene_summary", "")
        self.genre_aesthetic = l4.get("genre_aesthetic", "")
        self.emotional_arc = l4.get("emotional_arc", {})
        self.hitpoints = l4.get("hitpoints", [])
        self.spotting_plan = l4.get("spotting_plan", [])
        self.musical_direction = l4.get("musical_direction", {})

    def sec_to_beat(self, sec: float, bpm: float) -> float:
        return max(0.0, float(sec) * float(bpm) / 60.0)

    def beat_to_sec(self, beat: float, bpm: float) -> float:
        return max(0.0, float(beat) * 60.0 / max(20.0, float(bpm)))

    def pressure_at(self, sec: float) -> float:
        if not self._vis_tl:
            return 0.5
        best = min(self._vis_tl, key=lambda x: abs(x["t"] - sec))
        return float(best.get("visual_pressure", 0.5))

    def flow_at(self, sec: float) -> float:
        if not self._kin_tl:
            return 0.0
        best = min(self._kin_tl, key=lambda x: abs(x["t"] - sec))
        return float(best.get("flow", 0.0))

    def is_in_freeze(self, sec: float) -> bool:
        return any(mf["start_sec"] <= sec <= mf["end_sec"] for mf in self.micro_freezes)

    def is_in_speech(self, sec: float) -> bool:
        return any(sp["start_sec"] <= sec <= sp["end_sec"] for sp in self.speech_segments)

    def is_in_pocket(self, sec: float) -> bool:
        return any(pk["start_sec"] <= sec <= pk["end_sec"] for pk in self.emotional_pockets)


class TrackBuilder:
    __slots__ = ("spec", "role", "min_midi", "max_midi")

    def __init__(self, spec: TrackSpec, role: str, min_midi: int, max_midi: int):
        self.spec = spec
        self.role = role
        self.min_midi = min_midi
        self.max_midi = max_midi

    def _clamp_note(self, midi_note: int) -> int:
        n_val = int(midi_note)
        while n_val < self.min_midi and n_val + 12 <= 127:
            n_val += 12
        while n_val > self.max_midi and n_val - 12 >= 0:
            n_val -= 12
        return max(0, min(127, n_val))

    def note(
        self,
        start_beat: float,
        duration_beats: float,
        midi_note: int,
        velocity: int = 85,
        pan: int = 64,
        fine_pitch: int = 120,
        clamp_register: bool = False,
    ) -> None:
        if duration_beats <= 0.02 or start_beat < 0:
            return
        pitch = self._clamp_note(midi_note) if clamp_register else max(0, min(127, int(midi_note)))
        self.spec.notes.append(
            NoteSpec(
                start_beat=float(start_beat),
                duration_beats=float(duration_beats),
                midi_note=pitch,
                velocity=max(1, min(125, int(velocity))),
                pan=max(0, min(127, int(pan))),
                fine_pitch=max(0, min(240, int(fine_pitch))),
            )
        )

    def chord(
        self,
        start_beat: float,
        duration_beats: float,
        midi_notes: List[int],
        velocity: int = 72,
        strum: float = 0.03,
        pan: int = 64,
    ) -> None:
        voiced = list(midi_notes)
        if self.role in ("pad", "strings_choir") and len(voiced) >= 2:
            voiced.sort()
            for idx in range(1, len(voiced)):
                if voiced[idx] - voiced[idx - 1] == 1 and voiced[idx] + 12 <= 88:
                    voiced[idx] += 12
        for i, mn in enumerate(voiced):
            p = max(24, min(104, pan + (i - len(voiced) // 2) * 8))
            self.note(
                start_beat + i * strum,
                max(0.08, duration_beats - i * strum),
                mn,
                velocity=max(20, velocity - i * 3),
                pan=p,
            )

    def arpeggio(
        self,
        start_beat: float,
        step_beats: float,
        midi_notes: List[int],
        repeats: int = 1,
        velocity: int = 72,
        gate: float = 0.85,
        pan_spread: int = 14,
        rng: Optional[random.Random] = None,
    ) -> None:
        r = rng or random.Random(42)
        cur = float(start_beat)
        for _ in range(max(1, int(repeats))):
            for idx, mn in enumerate(midi_notes):
                p = 64 + (-pan_spread if idx % 2 == 0 else pan_spread)
                self.note(
                    humanize(cur, 0.015, r),
                    max(0.08, step_beats * gate),
                    mn,
                    velocity=vel_var(velocity, 6, r),
                    pan=p,
                )
                cur += step_beats

    def roll(
        self,
        start_beat: float,
        end_beat: float,
        midi_note: int,
        start_vel: int = 48,
        end_vel: int = 115,
        steps: int = 8,
    ) -> None:
        steps = max(2, int(steps))
        span = max(0.25, float(end_beat) - float(start_beat))
        weights = [1.0 / (1.0 + 0.14 * i) for i in range(steps)]
        total_w = sum(weights)
        cur = float(start_beat)
        for i, w in enumerate(weights):
            dt = span * (w / total_w)
            vel = int(round(start_vel + (end_vel - start_vel) * (i / max(1, steps - 1))))
            self.note(cur, max(0.1, dt * 0.9), midi_note, velocity=vel)
            cur += dt

    def sub_drop(self, start_beat: float, duration_beats: float = 2.5, midi_note: int = 34, velocity: int = 112) -> None:
        self.note(start_beat, duration_beats, midi_note, velocity=velocity, pan=64)

    def strum_chord(
        self,
        start_beat: float,
        duration_beats: float,
        midi_notes: List[int],
        velocity: int = 68,
        spread_beats: float = 0.055,
        direction: int = 1,
        rng: Optional[random.Random] = None,
        pan: int = 64,
    ) -> None:
        """Play a chord with natural human finger-strum roll & thumb/top emphasis."""
        r = rng or random.Random(42)
        ordered = list(midi_notes) if direction >= 0 else list(reversed(midi_notes))
        for idx, mn in enumerate(ordered):
            jit = r.uniform(-0.010, 0.010)
            edge = 4 if (idx == 0 or idx == len(ordered) - 1) else -2
            st = max(0.0, start_beat + idx * spread_beats + jit)
            dur = max(0.08, duration_beats - idx * spread_beats * 0.45)
            p = max(24, min(104, pan + (idx - len(ordered) // 2) * 7))
            self.note(st, dur, mn, velocity=max(18, min(122, velocity + edge + r.randint(-4, 4))), pan=p)

    def sustain_pedal(self, start_beat: float, end_beat: float) -> None:
        """Add piano CC64 sustain pedal interval (respected by both MIDI and organic_renderer)."""
        if end_beat > start_beat + 0.05:
            self.spec.sustain_windows.append((max(0.0, float(start_beat)), float(end_beat)))

    def expression_curve(self, points: List[Tuple[float, int]]) -> None:
        """Add smooth CC11 bow/breath expression points: [(beat, value_0_to_127), ...]."""
        self.spec.cc11_points.extend([(max(0.0, float(b)), max(0, min(127, int(v)))) for b, v in points])

    def set_tremolo(self, enabled: bool = True) -> None:
        """Enable vintage stereo Fender-style tremolo on guitar swells."""
        self.spec.is_tremolo = bool(enabled)

    def apply_speech_ducking(self, ctx: CompositionContext, bpm: float, duck_factor: float = 0.58, pocket_boost: float = 1.15) -> None:
        if not ctx.speech_segments:
            return
        for n_spec in self.spec.notes:
            t_sec = ctx.beat_to_sec(n_spec.start_beat, bpm)
            if ctx.is_in_speech(t_sec):
                if self.role != "sub_bass":
                    n_spec.velocity = max(18, int(round(n_spec.velocity * duck_factor)))
            elif ctx.is_in_pocket(t_sec):
                n_spec.velocity = min(122, int(round(n_spec.velocity * pocket_boost)))

    def apply_micro_freeze_cut(self, ctx: CompositionContext, bpm: float, keep_sub_drone: bool = False) -> None:
        """Gently soften dynamics during quiet pauses — NEVER abruptly cut off or truncate sustaining notes!"""
        if not ctx.micro_freezes:
            return
        for n_spec in self.spec.notes:
            t_sec = ctx.beat_to_sec(n_spec.start_beat, bpm)
            if ctx.is_in_freeze(t_sec) and not (keep_sub_drone and self.role in ("sub_bass", "mid_bass")):
                n_spec.velocity = max(24, int(round(n_spec.velocity * 0.78)))


class CueBuilder:
    def __init__(self, ctx: CompositionContext, slug: str = "cinescore_cue"):
        self.ctx = ctx
        self.slug = slug
        self.title = "CineScore AI Soundtrack"
        self.bpm = 72.0
        self.time_sig_num = 4
        self.time_sig_den = 4
        self.is_loop = ctx.is_loop
        self.total_bars: Optional[int] = None
        self.comment = "Generated by CineScore AI"
        self.master_fx: List[FxSlotSpec] = []
        self.master_vol = 12800
        self.tracks: List[TrackBuilder] = []
        self._configured = False

    def configure(
        self,
        title: str = "CineScore AI Soundtrack",
        bpm: float = 72.0,
        time_sig: Tuple[int, int] = (4, 4),
        is_loop: Optional[bool] = None,
        total_bars: Optional[int] = None,
        comment: str = "",
        master_fx: Optional[List[str]] = None,
        lofi_mix: int = 0,
        warm: bool = True,
    ) -> None:
        self.title = str(title)[:90]
        self.bpm = max(40.0, min(195.0, float(bpm)))
        if isinstance(time_sig, (list, tuple)) and len(time_sig) == 2:
            self.time_sig_num = int(time_sig[0]) if int(time_sig[0]) in (3, 4, 6) else 4
            self.time_sig_den = int(time_sig[1]) if int(time_sig[1]) in (4, 8) else 4
        if is_loop is not None:
            self.is_loop = bool(is_loop)
        self.total_bars = int(total_bars) if total_bars else None
        if comment:
            self.comment = str(comment)[:180]

        if master_fx:
            self.master_fx = [self._resolve_fx(fid) for fid in master_fx]
        else:
            self.master_fx = [
                self._resolve_fx("eq_master_cut"),
                self._resolve_fx(("maximus_warm", 5400)),
                self._resolve_fx(("maximus_clear", 4800)),
                self._resolve_fx("limiter_default"),
            ]
        self._configured = True

    def _resolve_fx(self, fx_spec: Any) -> FxSlotSpec:
        if isinstance(fx_spec, tuple) and len(fx_spec) == 2:
            fid, mix = str(fx_spec[0]), int(fx_spec[1])
        else:
            fid, mix = str(fx_spec), None
        if fid not in FX_PRESETS:
            raise ValueError(f"Unknown fx_id '{fid}'. Must be one of: {sorted(FX_PRESETS.keys())}")
        fx = FX_PRESETS[fid]
        return FxSlotSpec(
            fst_rel=fx.fst_rel,
            mix=fx.default_mix if mix is None else max(0, min(12800, mix)),
            label=fx.id,
        )

    def add_track(
        self,
        name: str,
        preset_id: str,
        fx: Optional[List[Any]] = None,
        channel_vol: Optional[int] = None,
        mixer_vol: Optional[int] = None,
        gain: Optional[float] = None,
        mixer_pan: int = 0,
        stereo_sep: int = 0,
    ) -> TrackBuilder:
        if preset_id not in GENERATOR_PRESETS:
            raise ValueError(
                f"Unknown preset_id '{preset_id}'. Must be one of: {sorted(GENERATOR_PRESETS.keys())}"
            )
        p = GENERATOR_PRESETS[preset_id]
        fx_slots = [self._resolve_fx(f) for f in (fx or [])]

        if p.role in ("pad", "strings_choir", "keys_plucked", "lead_motif", "arp_synth") or "hat" in preset_id or "clock" in preset_id or "tap" in preset_id:
            has_eq = any(FX_PRESETS.get(s.label) and FX_PRESETS[s.label].category == "eq" for s in fx_slots)
            if not has_eq and len(fx_slots) < 10:
                fx_slots.insert(0, self._resolve_fx("eq_low_rolloff"))

        if channel_vol is None:
            c_vol = p.default_channel_vol
        elif 0 < int(channel_vol) <= 127:
            c_vol = int(round(p.default_channel_vol * max(0.35, min(1.35, int(channel_vol) / 85.0))))
        else:
            c_vol = max(2500, min(12800, int(channel_vol)))

        if mixer_vol is None:
            m_vol = p.default_mixer_vol
        elif 0 < int(mixer_vol) <= 127:
            m_vol = int(round(p.default_mixer_vol * max(0.35, min(1.35, int(mixer_vol) / 85.0))))
        else:
            m_vol = max(2500, min(14500, int(mixer_vol)))

        if gain is not None:
            m_vol = int(round(m_vol * max(0.20, min(1.30, float(gain)))))

        m_pan = 0 if int(mixer_pan) == 64 else max(-6400, min(6400, int(mixer_pan)))
        s_sep = _normalize_stereo_sep(stereo_sep)

        spec = TrackSpec(
            name=str(name)[:48],
            fst_rel=p.fst_rel,
            color_rgb=p.color_rgb,
            channel_vol=max(2500, min(12800, c_vol)),
            mixer_vol=max(2500, min(14500, m_vol)),
            mixer_pan=m_pan,
            stereo_sep=s_sep,
            fx_slots=fx_slots,
        )
        tb = TrackBuilder(spec, p.role, p.min_midi, p.max_midi)
        self.tracks.append(tb)
        return tb

    def total_beats_for_duration(self) -> float:
        return self.ctx.sec_to_beat(self.ctx.duration_sec, self.bpm)

    def build_cue_spec(self) -> CueSpec:
        beats_per_bar = self.time_sig_num * (4.0 / self.time_sig_den)
        needed_beats = self.total_beats_for_duration()
        calc_bars = max(2, int(math.ceil(needed_beats / beats_per_bar)))
        if self.total_bars and self.total_bars >= calc_bars:
            bars = self.total_bars
        else:
            bars = calc_bars

        if not self.master_fx:
            self.master_fx = [
                self._resolve_fx("eq_master_cut"),
                self._resolve_fx(("maximus_warm", 5400)),
                self._resolve_fx(("maximus_clear", 4800)),
                self._resolve_fx("limiter_default"),
            ]

        for tb in self.tracks:
            next_onset = {}
            notes = []
            for nt in sorted(tb.spec.notes, key=lambda n: (n.start_beat, n.velocity), reverse=True):
                limit = next_onset.get(nt.midi_note, float("inf"))
                nt.duration_beats = min(nt.duration_beats, limit - nt.start_beat)
                if nt.duration_beats >= 0.01:
                    notes.append(nt)
                    next_onset[nt.midi_note] = nt.start_beat
            tb.spec.notes = list(reversed(notes))

        return CueSpec(
            slug=self.slug,
            title=self.title,
            bpm=self.bpm,
            time_sig_num=self.time_sig_num,
            time_sig_den=self.time_sig_den,
            total_bars=bars,
            is_loop=self.is_loop,
            comment=self.comment,
            tracks=[t.spec for t in self.tracks],
            master_fx=self.master_fx,
            master_vol=self.master_vol,
        )


_FORBIDDEN_NODES = (
    ast.Import, ast.ImportFrom, ast.Global, ast.Nonlocal,
    ast.Try, ast.Raise, ast.With, ast.AsyncWith, ast.ClassDef,
)
_FORBIDDEN_NAMES = {
    "open", "exec", "eval", "compile", "__import__", "getattr", "setattr",
    "delattr", "globals", "locals", "vars", "dir", "input", "breakpoint",
    "format", "format_map",
}
_MAX_EXEC_STEPS = 250_000


def validate_code_ast(code: str) -> None:
    tree = ast.parse(code)
    has_compose = False
    for node in ast.walk(tree):
        if isinstance(node, _FORBIDDEN_NODES):
            raise ValueError(f"Disallowed Python construct: {type(node).__name__}")
        if isinstance(node, ast.FunctionDef) and node.name == "compose":
            has_compose = True
        if isinstance(node, ast.Name) and node.id in _FORBIDDEN_NAMES:
            raise ValueError(f"Disallowed builtin name: {node.id}")
        if isinstance(node, ast.Attribute):
            if node.attr.startswith("_") or node.attr in _FORBIDDEN_NAMES:
                raise ValueError(f"Disallowed attribute: {node.attr}")
            if isinstance(node.ctx, (ast.Store, ast.Del)):
                raise ValueError(f"Use the documented DSL methods instead of assigning attribute '{node.attr}'.")
    if not has_compose:
        raise ValueError("Composition script must define `def compose(ctx, cue):`.")


def execute_composition_code(code: str, ctx: CompositionContext, slug: str = "cinescore_cue") -> CueSpec:
    """Validate, run compose(ctx, cue) in a clean sandbox, and run static musical QA."""
    validate_code_ast(code)

    safe_builtins = {
        "range": range, "len": len, "min": min, "max": max, "abs": abs,
        "round": round, "int": int, "float": float, "str": str, "bool": bool,
        "list": list, "dict": dict, "tuple": tuple, "set": set,
        "enumerate": enumerate, "zip": zip, "sorted": sorted, "sum": sum,
        "any": any, "all": all, "True": True, "False": False, "None": None,
    }
    env: Dict[str, Any] = {
        "__builtins__": safe_builtins,
        "math": math,
        "random": random,
        "note": note,
        "n": note,
        "scale_notes": scale_notes,
        "chord": chord,
        "humanize": humanize,
        "vel_var": vel_var,
        "PRESETS": list(GENERATOR_PRESETS.keys()),
        "FX": list(FX_PRESETS.keys()),
    }

    import sys

    steps = 0

    def _trace_guard(frame, event, arg):
        nonlocal steps
        if event == "line":
            steps += 1
            if steps > _MAX_EXEC_STEPS:
                raise TimeoutError("Composition script exceeded execution step limit.")
        return _trace_guard

    prev_trace = sys.gettrace()
    sys.settrace(_trace_guard)
    try:
        exec(compile(code, "<cinescore_compose>", "exec"), env, env)
        cue = CueBuilder(ctx, slug=slug)
        env["compose"](ctx, cue)
    finally:
        sys.settrace(prev_trace)
    spec = cue.build_cue_spec()
    run_static_qa(spec, ctx)
    return spec


def run_static_qa(spec: CueSpec, ctx: CompositionContext) -> Dict[str, Any]:
    """Verify multi-track arrangement quality before invoking FL Studio 21."""
    if not (2 <= len(spec.tracks) <= 6):
        raise ValueError(f"Track count {len(spec.tracks)} out of range [2..6]. Choose distinct roles and leave room for the main motif.")

    end_beat = ctx.sec_to_beat(ctx.duration_sec, spec.bpm)
    all_notes = [nt for tr in spec.tracks for nt in tr.notes if nt.start_beat < end_beat]
    minimum_notes = min(20, max(2, math.ceil(ctx.duration_sec)))
    if len(all_notes) < minimum_notes:
        raise ValueError(f"Too few notes ({len(all_notes)}). Write at least {minimum_notes} notes for this duration.")

    max_end_beat = max(nt.start_beat + nt.duration_beats for nt in all_notes)
    covered_sec = ctx.beat_to_sec(max_end_beat, spec.bpm)
    if covered_sec < ctx.duration_sec * 0.72:
        raise ValueError(
            f"Music ends too early ({covered_sec:.2f}s vs video {ctx.duration_sec:.2f}s). "
            f"Use ctx.sec_to_beat(ctx.duration_sec, bpm) so music spans the full video!"
        )

    pitches = [nt.midi_note for nt in all_notes]
    if max(pitches) - min(pitches) < 12:
        raise ValueError(
            f"Pitch range too narrow ({min(pitches)}..{max(pitches)}). Separate sub/bass, harmony pad/chords, and motif/lead!"
        )

    empty_tracks = [tr.name for tr in spec.tracks if not any(nt.start_beat < end_beat for nt in tr.notes)]
    if empty_tracks:
        raise ValueError(f"Tracks with no notes inside the clip: {empty_tracks}")

    by_fst = {p.fst_rel: p for p in GENERATOR_PRESETS.values()}
    genre_l = (ctx.genre_aesthetic or "").lower()
    is_horror = any(w in genre_l for w in ("horror", "terror", "slasher", "monster", "gore"))
    if not is_horror:
        for tr in spec.tracks:
            preset_obj = by_fst.get(tr.fst_rel)
            if preset_obj and preset_obj.role in ("pad", "strings_choir"):
                sustained = [nt for nt in tr.notes if nt.duration_beats >= 1.5]
                for i, a in enumerate(sustained):
                    for b in sustained[i + 1 :]:
                        if abs(a.start_beat - b.start_beat) <= 0.25 and abs(a.midi_note - b.midi_note) == 1:
                            raise ValueError(
                                f"Sustained minor-2nd clash (MIDI {a.midi_note} & {b.midi_note}) on track '{tr.name}' "
                                f"at beat {a.start_beat:.2f}. Use clean cinematic voicings (m, m7, sus2, add9) instead."
                            )

    return {
        "track_count": len(spec.tracks),
        "total_notes": len(all_notes),
        "covered_sec": round(covered_sec, 2),
        "pitch_span": [min(pitches), max(pitches)],
    }


def audit_compose_arrangement(spec: CueSpec, ctx: CompositionContext) -> Dict[str, Any]:
    """Describe the actual rendered arrangement using MIDI event timing."""
    seconds_per_beat = 60.0 / spec.bpm
    events = [
        (nt.start_beat * seconds_per_beat, nt.duration_beats * seconds_per_beat, tr.name, nt)
        for tr in spec.tracks for nt in tr.notes
        if nt.start_beat * seconds_per_beat < ctx.duration_sec
    ]
    tracks = []
    for tr in spec.tracks:
        notes = [event for event in events if event[2] == tr.name]
        if notes:
            tracks.append({
                "name": tr.name,
                "preset": tr.fst_rel,
                "first_note_sec": round(min(event[0] for event in notes), 3),
                "last_note_end_sec": round(min(ctx.duration_sec, max(t + length for t, length, _, _ in notes)), 3),
                "notes": len(notes),
            })
    phrase_starts = sorted({0.0, *(p["start_sec"] for p in ctx.spotting_plan)})
    phrases = []
    for start, end in zip(phrase_starts, phrase_starts[1:] + [ctx.duration_sec]):
        onsets = {round(t, 2) for t, _, _, _ in events if start <= t < end}
        phrases.append({
            "window_sec": [start, end],
            "distinct_note_onsets": len(onsets),
            "active_tracks": sorted({name for t, length, name, _ in events if t < end and start < t + length}),
        })
    hitpoints = []
    for hitpoint in ctx.hitpoints:
        at = hitpoint["time_sec"]
        near = sorted(
            (event for event in events if abs(event[0] - at) <= 0.3),
            key=lambda event: abs(event[0] - at),
        )
        hitpoints.append({
            "time_sec": at,
            "nearby_midi_attacks": [
                {"offset_sec": round(t - at, 3), "track": name, "pitch": nt.midi_note, "velocity": nt.velocity}
                for t, _, name, nt in near[:8]
            ],
        })
    return {"bpm": spec.bpm, "tracks": tracks, "phrases": phrases, "hitpoints": hitpoints}
