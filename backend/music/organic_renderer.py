"""Real Multi-Sampled FL Studio Acoustic Renderer for CineScore AI.

Replaces harsh/dry FM synthesis with genuine recorded multi-sampled FL Studio
acoustic instruments (Packs\\Instruments\\* & velocity-layered Drums\\Kits\\*),
processed through Spotify `pedalboard` studio DSP (EQ, Reverb, Delay, Chorus,
Stereo Tremolo, Analog Tape Saturation, Glue Compression, Limiter).
"""
from __future__ import annotations

import glob
import io
import math
import os
import re
import struct
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import soundfile as sf
from scipy import signal

from ..config import FL_PATCHES_DIR, get_ffmpeg_exe
from .flp_engine import CueSpec, TrackSpec

SR = 44100

FL_INST_DIR = FL_PATCHES_DIR / "Packs" / "Instruments"
FL_DRUM_DIR = FL_PATCHES_DIR / "Packs" / "Drums" / "Kits"
FL_SFX_DIR = FL_PATCHES_DIR / "Packs" / "SFX"

KNOWN_PITCHES: Dict[str, List[int]] = {
    "Bass/Acoustic":               [28, 32, 36, 40, 44, 48, 52, 56, 60, 64],
    "Bass/Ibanez":                 [28, 32, 36, 40, 44, 48, 52, 56],
    "Guitar/Classical Acoustic":   [40, 44, 48, 52, 56, 60, 64, 68, 72, 76, 80, 84],
    "Guitar/Piezo":                [40, 44, 48, 52, 56, 60, 64, 68, 72, 76],
    "Guitar/Jazz":                 [40, 44, 48, 52, 56, 60, 64, 68, 72, 76, 80, 84],
    "Guitar/Strat Mute":           [40, 44, 48, 52, 56, 60, 64, 68, 72, 76, 80, 84],
    "Guitar/Strat Pos A":          [40, 44, 48, 52, 56, 60, 64, 68, 72, 76, 80, 84],
    "Guitar/Strat Pos B":          [40, 44, 48, 52, 56, 60, 64, 68, 72, 76, 80, 84],
    "Guitar/Strat Tremelo":        [40, 44, 48, 52, 56, 60, 64, 68, 72, 76, 80, 84],
    "Orchestral/Strings Solo":     [28, 32, 36, 40, 44, 48, 52, 56, 60, 64, 68, 72, 76, 80, 84, 88, 80, 84],
    "Orchestral/Strings Section":  [36, 42, 48, 54, 60, 66, 72, 78, 84, 90, 84],
    "Orchestral/Woodwind Section": [36, 42, 48, 54, 60, 66, 72, 78, 84, 90, 84],
    "Orchestral/Brass Section":    [36, 42, 48, 54, 60, 66, 72, 78, 84, 90, 84],
    "Orchestral/Choir Ooh":        [37, 40, 43, 47, 51, 56, 60, 64, 69, 74, 77, 81, 85],
    "Orchestral/Choir Ahh":        [36, 40, 43, 45, 48, 53, 58, 62, 64, 69, 74, 81],
}

LOOPED_INSTRUMENTS = {
    "Orchestral/Strings Solo",
    "Orchestral/Strings Section",
    "Orchestral/Woodwind Section",
    "Orchestral/Brass Section",
    "Orchestral/Choir Ooh",
    "Orchestral/Choir Ahh",
}


def _nsort(p: str) -> int:
    nums = re.findall(r"\d+", os.path.basename(p))
    return int(nums[-1]) if nums else 0


def read_fl_audio(path: Path | str) -> Tuple[np.ndarray, int]:
    """Decode WAV, FL Studio OGG-in-WAV, OGG, or WV sample to stereo float32 @ 44.1 kHz."""
    p_str = str(path)
    ext = Path(p_str).suffix.lower()
    if ext == ".wv":
        ff = get_ffmpeg_exe()
        r = subprocess.run(
            [ff, "-hide_banner", "-loglevel", "error", "-i", p_str, "-f", "f32le", "-ac", "2", "-ar", str(SR), "pipe:1"],
            capture_output=True, timeout=15,
        )
        if r.returncode == 0 and len(r.stdout) >= 8:
            arr = np.frombuffer(r.stdout, dtype=np.float32).reshape(-1, 2).copy()
            return arr, SR
    with open(p_str, "rb") as f:
        raw = f.read()
    pos = raw.find(b"OggS")
    if pos != -1 and ext == ".wav":
        p = 12
        end = len(raw)
        while p + 8 <= len(raw):
            cid = raw[p:p + 4]
            csz = struct.unpack("<I", raw[p + 4:p + 8])[0]
            if cid == b"data":
                end = min(len(raw), p + 8 + csz)
                break
            p += 8 + csz + (csz & 1)
        audio, sr = sf.read(io.BytesIO(raw[pos:end]), dtype="float32")
    else:
        audio, sr = sf.read(io.BytesIO(raw), dtype="float32")
    if audio.ndim == 1:
        audio = np.stack([audio, audio], axis=1)
    elif audio.shape[1] > 2:
        audio = audio[:, :2]
    if sr != SR:
        g = int(np.gcd(sr, SR))
        audio = signal.resample_poly(audio, SR // g, sr // g, axis=0).astype(np.float32)
    return audio.astype(np.float32), SR


def _read_smpl_loop(path: str) -> Optional[Tuple[int, int]]:
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return None
    pos = 12
    while pos + 8 <= len(data):
        cid = data[pos:pos + 4]
        csz = struct.unpack("<I", data[pos + 4:pos + 8])[0]
        if cid == b"smpl" and csz >= 60:
            nloops = struct.unpack("<I", data[pos + 36:pos + 40])[0]
            if nloops > 0:
                lp = struct.unpack("<6I", data[pos + 44:pos + 68])
                ls, le = int(lp[2]), int(lp[3])
                if le > ls + 1000:
                    return (ls, le)
        pos += 8 + csz + (csz & 1)
    return None


def _detect_pitch_fallback(audio: np.ndarray, sr: int = SR) -> int:
    mono = audio.mean(axis=1).astype(np.float64)
    pk = float(np.max(np.abs(mono)))
    if pk < 1e-5:
        return 60
    above = np.where(np.abs(mono) > pk * 0.25)[0]
    i0 = int(above[0]) + int(0.06 * sr) if len(above) else 0
    win = int(0.35 * sr)
    i0 = max(0, min(i0, max(0, len(mono) - win)))
    seg = mono[i0:i0 + win]
    if len(seg) < 1024:
        return 60
    seg = (seg - np.mean(seg)) * np.hanning(len(seg))
    nfft = 1 << int(np.ceil(np.log2(len(seg) * 2)))
    spec = np.fft.rfft(seg, nfft)
    ac = np.fft.irfft(spec * np.conj(spec), nfft)[:len(seg)]
    ac /= (ac[0] + 1e-12)
    lo, hi = max(2, int(sr / 1400)), min(len(ac) - 2, int(sr / 28))
    thresh = float(np.max(ac[lo:hi])) * 0.80
    lag = None
    for i in range(lo + 1, hi - 1):
        if ac[i] >= thresh and ac[i] >= ac[i - 1] and ac[i] >= ac[i + 1]:
            lag = i
            break
    if lag is None:
        lag = lo + int(np.argmax(ac[lo:hi]))
    return int(round(69.0 + 12.0 * np.log2((sr / lag) / 440.0)))


class _MultiSampler:
    def __init__(self, rel_path: str):
        self.rel_path = rel_path
        self.is_looped = rel_path in LOOPED_INSTRUMENTS
        self.samples: List[Tuple[int, np.ndarray, Optional[Tuple[int, int]]]] = []
        full_dir = FL_INST_DIR / rel_path
        wavs = sorted(glob.glob(str(full_dir / "*.wav")), key=_nsort)
        if not wavs:
            raise FileNotFoundError(f"No samples in {full_dir}")
        if rel_path in ("Keyboard/Close Grand", "Keyboard/Stage Grand", "Keyboard/Grand Piano"):
            for idx, w in enumerate(wavs):
                root = 21 + idx
                if 24 <= root <= 92:
                    audio, _ = read_fl_audio(w)
                    self.samples.append((root, audio, None))
        else:
            known = KNOWN_PITCHES.get(rel_path)
            for i, w in enumerate(wavs):
                audio, _ = read_fl_audio(w)
                pk = float(np.max(np.abs(audio)))
                if pk > 1e-4:
                    audio = audio * (0.85 / pk)
                root = known[i] if (known and i < len(known)) else _detect_pitch_fallback(audio)
                lp = _read_smpl_loop(w) if self.is_looped else None
                self.samples.append((root, audio, lp))

    def render_note(self, pitch: int, target_len: int, release_len: int) -> np.ndarray:
        root, src, lp = min(self.samples, key=lambda s: abs(s[0] - pitch))
        ratio = 2.0 ** ((pitch - root) / 12.0)
        total_out = target_len + release_len
        need_src = int(np.ceil(total_out * ratio)) + 8

        if self.is_looped and len(src) < need_src:
            if lp is not None and lp[1] <= len(src) and lp[1] > lp[0] + 2000:
                ls, le = lp
            else:
                ls, le = int(len(src) * 0.25), int(len(src) * 0.85)
            body = src[ls:le].copy()
            xf = min(int(0.08 * SR), len(body) // 4)
            fo = np.linspace(1.0, 0.0, xf, dtype=np.float32)[:, None]
            fi = np.linspace(0.0, 1.0, xf, dtype=np.float32)[:, None]
            pieces = [src[:le]]
            cur_len = le
            while cur_len < need_src + xf:
                seg = body.copy()
                prev = pieces[-1]
                overlap = prev[-xf:] * fo + seg[:xf] * fi
                pieces[-1] = prev[:-xf]
                pieces.append(overlap)
                pieces.append(seg[xf:])
                cur_len += len(seg) - xf
            buf = np.concatenate(pieces, axis=0)
        else:
            buf = src if len(src) <= need_src else src[:need_src]

        max_out = min(total_out, max(1, int((len(buf) - 2) / ratio)))
        src_pos = np.arange(max_out, dtype=np.float64) * ratio
        idx = src_pos.astype(np.int64)
        frac = (src_pos - idx).astype(np.float32)[:, None]
        return (buf[idx] * (1.0 - frac) + buf[idx + 1] * frac).astype(np.float32)


class _DrumKit:
    def __init__(self, kit_name: str):
        self.layers: Dict[int, List[np.ndarray]] = {}
        kdir = FL_DRUM_DIR / kit_name
        all_wavs = sorted(glob.glob(str(kdir / "*.wav")), key=_nsort)

        def load(pat: str) -> List[np.ndarray]:
            hits = sorted([w for w in all_wavs if re.search(pat, os.path.basename(w), re.IGNORECASE)], key=_nsort)
            return [read_fl_audio(w)[0] for w in hits]

        if kit_name == "HQ Jazz Kit":
            self.layers = {
                36: load(r"^Kick 1 HQ Jazz"),
                37: load(r"^Snare Rim HQ Jazz|^Snare Side HQ Jazz"),
                38: load(r"^Snare Hit HQ Jazz"),
                41: load(r"^Tom.*HQ Jazz"),
                42: load(r"^HH Closed HQ Jazz"),
                46: load(r"^HH Open HQ Jazz"),
                49: load(r"^Crash HQ Jazz"),
                51: load(r"^Ride HQ Jazz"),
            }
            self.layers[43] = self.layers[41]
            self.layers[45] = self.layers[41]
        else:
            self.layers = {
                36: load(r"^kick "),
                37: load(r"^snare .*v[123]\b") or load(r"^snare "),
                38: load(r"^snare "),
                41: load(r"^floor tom "),
                43: load(r"^med tom ") or load(r"^floor tom "),
                45: load(r"^high tom ") or load(r"^med tom "),
                42: load(r"^hihat "),
                46: load(r"^hihat .*v(10|11|12)\b") or load(r"^hihat "),
                49: load(r"^crash 1 "),
                51: load(r"^ride "),
            }
        self.layers = {k: v for k, v in self.layers.items() if v}

    def hit(self, pitch: int, vel: int) -> Optional[np.ndarray]:
        pool = self.layers.get(pitch) or self.layers.get(41) or self.layers.get(36)
        if not pool:
            return None
        idx = max(0, min(len(pool) - 1, int(round((vel / 127.0) * (len(pool) - 1)))))
        return pool[idx]


class _StandaloneSampler:
    """Built-in acoustic physical/modal fallback synthesizer used when FL Studio samples are absent."""

    def __init__(self, rel_path: str):
        self.rel_path = rel_path
        self.is_looped = rel_path in LOOPED_INSTRUMENTS

    def render_note(self, pitch: int, target_len: int, release_len: int) -> np.ndarray:
        total_out = max(64, int(target_len + release_len))
        freq = 440.0 * (2.0 ** ((pitch - 69) / 12.0))
        t = np.arange(total_out, dtype=np.float64) / SR
        rel = self.rel_path.lower()
        rng = np.random.default_rng(abs(hash((rel, int(pitch), total_out))) & 0xFFFFFFFF)

        if "bass" in rel:
            is_elec = "ibanez" in rel
            partials = [(1.0, 1.0, 1.4), (2.0, 0.58 if is_elec else 0.42, 2.4), (3.0, 0.28 if is_elec else 0.16, 4.0), (4.0, 0.12, 6.2)]
            mono = np.zeros(total_out, dtype=np.float64)
            for mult, amp, decay in partials:
                if freq * mult < SR * 0.45:
                    mono += amp * np.sin(2.0 * math.pi * freq * mult * t) * np.exp(-decay * t)
            pluck = rng.standard_normal(min(total_out, int(0.025 * SR)))
            pluck *= np.exp(-np.linspace(0.0, 7.0, len(pluck)))
            mono[:len(pluck)] += pluck * (0.14 if is_elec else 0.09)
            mono = np.tanh(mono * 1.15) * 0.72
            return np.stack([mono, mono], axis=1).astype(np.float32)

        if "guitar" in rel:
            is_muted = "mute" in rel
            is_nylon = "classical" in rel or "jazz" in rel
            base_decay = 6.5 if is_muted else (1.55 if is_nylon else 1.25)
            n_harm = 6 if is_nylon else 9
            left = np.zeros(total_out, dtype=np.float64)
            right = np.zeros(total_out, dtype=np.float64)
            for h in range(1, n_harm + 1):
                hf = freq * h
                if hf >= SR * 0.44:
                    break
                amp = (1.0 / (h ** (1.35 if is_nylon else 1.05))) * (0.85 + 0.15 * math.sin(h * 1.1))
                dec = base_decay * (1.0 + 0.42 * (h - 1))
                ph_l = rng.uniform(0.0, 2.0 * math.pi)
                ph_r = ph_l + rng.uniform(-0.18, 0.18)
                env = np.exp(-dec * t)
                left += amp * np.sin(2.0 * math.pi * hf * t + ph_l) * env
                right += amp * np.sin(2.0 * math.pi * hf * (1.0 + 0.0005) * t + ph_r) * env
            pick_n = min(total_out, int(0.014 * SR))
            pick = rng.standard_normal(pick_n) * np.exp(-np.linspace(0.0, 9.0, pick_n))
            left[:pick_n] += pick * 0.16
            right[:pick_n] += pick * 0.16
            out = np.stack([left, right], axis=1)
            pk = float(np.max(np.abs(out)))
            if pk > 1e-4:
                out *= 0.78 / pk
            return out.astype(np.float32)

        if "keyboard" in rel or "piano" in rel:
            left = np.zeros(total_out, dtype=np.float64)
            right = np.zeros(total_out, dtype=np.float64)
            inharm = 0.00018 * (2.0 ** ((pitch - 60) / 24.0))
            for h in range(1, 9):
                hf = freq * h * math.sqrt(1.0 + inharm * h * h)
                if hf >= SR * 0.44:
                    break
                amp = 1.0 / (h ** 1.18)
                dec = (0.75 + 0.48 * h) * (0.75 + 0.35 * max(0.0, (pitch - 48) / 36.0))
                env = np.exp(-dec * t)
                left += amp * np.sin(2.0 * math.pi * hf * t) * env
                right += amp * np.sin(2.0 * math.pi * hf * 1.0004 * t + 0.12 * h) * env
            ham_n = min(total_out, int(0.012 * SR))
            ham = rng.standard_normal(ham_n) * np.exp(-np.linspace(0.0, 10.0, ham_n))
            left[:ham_n] += ham * 0.12
            right[:ham_n] += ham * 0.12
            out = np.stack([left, right], axis=1)
            pk = float(np.max(np.abs(out)))
            if pk > 1e-4:
                out *= 0.80 / pk
            return out.astype(np.float32)

        if "choir" in rel:
            is_ahh = "ahh" in rel
            formants = [(700.0, 1.0), (1150.0, 0.55), (2600.0, 0.22)] if is_ahh else [(340.0, 1.0), (760.0, 0.48), (2350.0, 0.14)]
            left = np.zeros(total_out, dtype=np.float64)
            right = np.zeros(total_out, dtype=np.float64)
            vib = 1.0 + 0.0045 * np.sin(2.0 * math.pi * 5.2 * t)
            for det_c, pan_l, pan_r in [(-7.0, 0.85, 0.45), (0.0, 0.72, 0.72), (7.5, 0.45, 0.85)]:
                f0 = freq * (2.0 ** (det_c / 1200.0))
                phase = 2.0 * math.pi * np.cumsum(f0 * vib) / SR
                voice = np.zeros(total_out, dtype=np.float64)
                for h in range(1, 10):
                    hf = f0 * h
                    if hf >= SR * 0.42:
                        break
                    w = sum(ga * math.exp(-((hf - ff) / (0.35 * ff + 120.0)) ** 2) for ff, ga in formants)
                    voice += (w / (h ** 0.65)) * np.sin(phase * h)
                left += voice * pan_l
                right += voice * pan_r
            breath = rng.standard_normal(total_out) * 0.015
            b, a = signal.butter(2, [400.0 / (SR / 2.0), 2600.0 / (SR / 2.0)], btype="band")
            breath = signal.lfilter(b, a, breath)
            left += breath
            right += breath
            out = np.stack([left, right], axis=1)
            pk = float(np.max(np.abs(out)))
            if pk > 1e-4:
                out *= 0.68 / pk
            return out.astype(np.float32)

        if "woodwind" in rel or "brass" in rel:
            is_brass = "brass" in rel
            vib_rate = 4.8 if not is_brass else 4.2
            vib = 1.0 + (0.0035 if not is_brass else 0.0022) * np.sin(2.0 * math.pi * vib_rate * t)
            phase = 2.0 * math.pi * np.cumsum(freq * vib) / SR
            left = np.zeros(total_out, dtype=np.float64)
            right = np.zeros(total_out, dtype=np.float64)
            harm_max = 10 if is_brass else 6
            for h in range(1, harm_max + 1):
                if freq * h >= SR * 0.42:
                    break
                amp = (1.0 / (h ** (0.85 if is_brass else 1.45))) * (1.0 if (is_brass or h % 2 == 1 or h == 2) else 0.45)
                left += amp * np.sin(phase * h)
                right += amp * np.sin(phase * h + 0.08 * h)
            if not is_brass:
                air = rng.standard_normal(total_out) * 0.025
                b, a = signal.butter(2, [900.0 / (SR / 2.0), 4200.0 / (SR / 2.0)], btype="band")
                air = signal.lfilter(b, a, air)
                left += air
                right += air
            out = np.stack([left, right], axis=1)
            pk = float(np.max(np.abs(out)))
            if pk > 1e-4:
                out *= 0.70 / pk
            return out.astype(np.float32)

        # Bowed strings (solo cello / orchestral strings ensemble)
        is_solo = "solo" in rel
        voices = [(-2.5, 0.78, 0.65), (2.5, 0.65, 0.78)] if is_solo else [(-9.0, 0.90, 0.42), (-3.0, 0.78, 0.62), (3.5, 0.62, 0.78), (9.5, 0.42, 0.90)]
        left = np.zeros(total_out, dtype=np.float64)
        right = np.zeros(total_out, dtype=np.float64)
        vib_depth = 0.0055 if is_solo else 0.0038
        vib_env = np.minimum(1.0, t / 0.35)
        for v_idx, (det_c, pan_l, pan_r) in enumerate(voices):
            f0 = freq * (2.0 ** (det_c / 1200.0))
            vr = 5.1 + 0.35 * v_idx
            vib = 1.0 + vib_depth * vib_env * np.sin(2.0 * math.pi * vr * t + v_idx * 1.2)
            phase = 2.0 * math.pi * np.cumsum(f0 * vib) / SR
            voice = np.zeros(total_out, dtype=np.float64)
            for h in range(1, 11):
                if f0 * h >= SR * 0.42:
                    break
                amp = 1.0 / (h ** (0.98 if is_solo else 1.12))
                voice += amp * np.sin(phase * h + v_idx * 0.4)
            left += voice * pan_l
            right += voice * pan_r
        out = np.stack([left, right], axis=1)
        b, a = signal.butter(2, min(0.45, (2800.0 if is_solo else 3400.0) / (SR / 2.0)), btype="low")
        out = signal.lfilter(b, a, out, axis=0)
        pk = float(np.max(np.abs(out)))
        if pk > 1e-4:
            out *= 0.72 / pk
        return out.astype(np.float32)


class _StandaloneDrumKit:
    """Built-in velocity-sensitive acoustic drum synthesizer used when FL Studio kits are absent."""

    def __init__(self, kit_name: str):
        self.kit_name = kit_name
        self._cache: Dict[int, np.ndarray] = {}

    def hit(self, pitch: int, vel: int) -> Optional[np.ndarray]:
        key = int(pitch)
        if key not in self._cache:
            self._cache[key] = self._synth_piece(key)
        return self._cache[key]

    def _synth_piece(self, pitch: int) -> np.ndarray:
        rng = np.random.default_rng(1000 + pitch)
        if pitch == 36:  # Kick
            n = int(0.42 * SR)
            t = np.arange(n, dtype=np.float64) / SR
            f = 52.0 + 98.0 * np.exp(-t * 32.0)
            body = np.sin(2.0 * math.pi * np.cumsum(f) / SR) * np.exp(-t * 9.0)
            click = rng.standard_normal(n) * np.exp(-t * 140.0) * 0.18
            mono = np.tanh((body + click) * 1.25) * 0.85
        elif pitch in (37, 38):  # Rim / Snare
            is_rim = pitch == 37
            n = int((0.18 if is_rim else 0.32) * SR)
            t = np.arange(n, dtype=np.float64) / SR
            tone = np.sin(2.0 * math.pi * (420.0 if is_rim else 185.0) * t) * np.exp(-t * (40.0 if is_rim else 20.0))
            noise = rng.standard_normal(n) * np.exp(-t * (38.0 if is_rim else 15.0))
            b, a = signal.butter(2, [900.0 / (SR / 2.0), 6500.0 / (SR / 2.0)], btype="band")
            noise = signal.lfilter(b, a, noise)
            mono = (tone * 0.55 + noise * (0.45 if is_rim else 0.72)) * 0.78
        elif pitch in (41, 43, 45):  # Floor / Med / High Toms
            n = int(0.48 * SR)
            t = np.arange(n, dtype=np.float64) / SR
            base = {41: 78.0, 43: 108.0, 45: 142.0}.get(pitch, 92.0)
            f = base + base * 0.55 * np.exp(-t * 22.0)
            mono = np.sin(2.0 * math.pi * np.cumsum(f) / SR) * np.exp(-t * 6.5) * 0.82
        elif pitch in (42, 46):  # Closed / Open Hi-Hat
            is_open = pitch == 46
            n = int((0.45 if is_open else 0.11) * SR)
            t = np.arange(n, dtype=np.float64) / SR
            noise = rng.standard_normal(n) * np.exp(-t * (7.5 if is_open else 48.0))
            b, a = signal.butter(2, 5200.0 / (SR / 2.0), btype="high")
            mono = signal.lfilter(b, a, noise) * 0.52
        else:  # Crash / Ride
            n = int(1.35 * SR)
            t = np.arange(n, dtype=np.float64) / SR
            noise = rng.standard_normal(n) * np.exp(-t * 2.4)
            b, a = signal.butter(2, 3400.0 / (SR / 2.0), btype="high")
            mono = signal.lfilter(b, a, noise) * 0.55
        return np.stack([mono, mono], axis=1).astype(np.float32)


def _standalone_oneshot(rel_from_patches: str) -> np.ndarray:
    """Synthesize cinematic one-shots (boom, timpani, reverse swell, impact) without FL Studio files."""
    low = rel_from_patches.lower()
    rng = np.random.default_rng(abs(hash(low)) & 0xFFFFFFFF)
    if "reverse" in low or "riser" in low or "swell" in low:
        n = int(2.2 * SR)
        t = np.arange(n, dtype=np.float64) / SR
        env = (t / max(t[-1], 1e-4)) ** 2.6
        pad = (np.sin(2.0 * math.pi * 220.0 * t) + 0.6 * np.sin(2.0 * math.pi * 330.0 * t) + 0.35 * rng.standard_normal(n)) * env
        b, a = signal.butter(2, 2400.0 / (SR / 2.0), btype="low")
        pad = signal.lfilter(b, a, pad) * 0.65
        return np.stack([pad, pad], axis=1).astype(np.float32)
    if "timpani" in low:
        n = int(1.4 * SR)
        t = np.arange(n, dtype=np.float64) / SR
        f = 73.4 + 28.0 * np.exp(-t * 18.0)
        body = (np.sin(2.0 * math.pi * np.cumsum(f) / SR) + 0.35 * np.sin(2.0 * math.pi * 1.5 * f * t)) * np.exp(-t * 2.8)
        mallet = rng.standard_normal(n) * np.exp(-t * 60.0) * 0.20
        mono = np.tanh((body + mallet) * 1.1) * 0.80
        return np.stack([mono, mono], axis=1).astype(np.float32)
    # Cinema boom / impact
    n = int(2.0 * SR)
    t = np.arange(n, dtype=np.float64) / SR
    f = 42.0 + 75.0 * np.exp(-t * 14.0)
    sub = np.sin(2.0 * math.pi * np.cumsum(f) / SR) * np.exp(-t * 2.1)
    crack = rng.standard_normal(n) * np.exp(-t * 16.0) * 0.35
    b, a = signal.butter(2, 1800.0 / (SR / 2.0), btype="low")
    mono = np.tanh((sub + signal.lfilter(b, a, crack)) * 1.2) * 0.85
    return np.stack([mono, mono], axis=1).astype(np.float32)


def has_fl_samples() -> bool:
    """Return True if FL Studio acoustic instrument multi-samples exist locally."""
    return FL_INST_DIR.exists() and any(FL_INST_DIR.rglob("*.wav"))


_SAMPLER_CACHE: Dict[str, _MultiSampler | _StandaloneSampler] = {}
_KIT_CACHE: Dict[str, _DrumKit | _StandaloneDrumKit] = {}
_ONESHOT_CACHE: Dict[str, np.ndarray] = {}


def _get_sampler(rel: str) -> _MultiSampler | _StandaloneSampler:
    if rel not in _SAMPLER_CACHE:
        target = rel
        if not list((FL_INST_DIR / target).glob("*.wav")):
            fallback = "Keyboard/Close Grand" if "Keyboard" in target else "Guitar/Classical Acoustic"
            if list((FL_INST_DIR / fallback).glob("*.wav")):
                target = fallback
                _SAMPLER_CACHE[rel] = _MultiSampler(target)
            else:
                _SAMPLER_CACHE[rel] = _StandaloneSampler(rel)
        else:
            _SAMPLER_CACHE[rel] = _MultiSampler(target)
    return _SAMPLER_CACHE[rel]


def _get_kit(name: str) -> _DrumKit | _StandaloneDrumKit:
    if name not in _KIT_CACHE:
        kdir = FL_DRUM_DIR / name
        if kdir.exists() and any(kdir.glob("*.wav")):
            _KIT_CACHE[name] = _DrumKit(name)
        else:
            _KIT_CACHE[name] = _StandaloneDrumKit(name)
    return _KIT_CACHE[name]


def _get_oneshot(rel_from_patches: str) -> Optional[np.ndarray]:
    if rel_from_patches in _ONESHOT_CACHE:
        return _ONESHOT_CACHE[rel_from_patches]
    p = FL_PATCHES_DIR / rel_from_patches
    if not p.exists():
        audio = _standalone_oneshot(rel_from_patches)
        _ONESHOT_CACHE[rel_from_patches] = audio
        return audio
    try:
        audio, _ = read_fl_audio(p)
        pk = float(np.max(np.abs(audio)))
        if pk > 1e-4:
            audio = audio * (0.88 / pk)
        _ONESHOT_CACHE[rel_from_patches] = audio
        return audio
    except Exception:
        audio = _standalone_oneshot(rel_from_patches)
        _ONESHOT_CACHE[rel_from_patches] = audio
        return audio


def _resolve_profile(tr: TrackSpec) -> Dict:
    """Map ANY FL preset/fst_rel to a real live acoustic instrument + tasteful studio chain."""
    low = (tr.fst_rel + " " + tr.name).lower()

    if "hq jazz kit" in low:
        return {"type": "kit", "id": "HQ Jazz Kit", "gain": 0.56, "lpf": 7500, "rev_size": 0.62, "rev_wet": 0.32}
    if "groove bias" in low or "jayce lewis" in low or "rock kit" in low:
        return {"type": "kit", "id": "Groove Bias", "gain": 0.68, "lpf": 10000, "rev_size": 0.44, "rev_wet": 0.22}

    if any(tr.fst_rel.lower().endswith(ext) for ext in (".wav", ".wv", ".ogg", ".flac", ".mp3")):
        return {"type": "oneshot", "rel": tr.fst_rel, "gain": 0.72, "rev_size": 0.72, "rev_wet": 0.34}

    if any(k in low for k in ("acoustic.fst", "upright", "sub bass", "sub_bass", "deep.fst", "deep_bass", "fm sub", "contrabass", "depthcore")):
        return {"type": "sampler", "id": "Bass/Acoustic", "gain": 0.50, "att": 22, "rel": 680, "hpf": 34, "lpf": 460, "rev_wet": 0.14, "rev_size": 0.50}
    if any(k in low for k in ("ibanez", "classic 80", "electric_bass", "metal.fst", "satan", "orbital")):
        return {"type": "sampler", "id": "Bass/Ibanez", "gain": 0.38, "att": 5, "rel": 240, "hpf": 42, "lpf": 1250, "drive": 2.4, "rev_wet": 0.12, "rev_size": 0.38}
    if "strat trem" in low or "tremolo" in low or getattr(tr, "is_tremolo", False):
        return {"type": "sampler", "id": "Guitar/Strat Tremelo", "gain": 0.48, "att": 42, "rel": 1100, "hpf": 180, "lpf": 6800, "tremolo": True, "chorus": 0.20, "rev_size": 0.80, "rev_wet": 0.44}
    if "strat mute" in low or "muted" in low:
        return {"type": "sampler", "id": "Guitar/Strat Mute", "gain": 0.76, "att": 3, "rel": 220, "hpf": 140, "shelf_f": 2800, "shelf_db": 2.2, "delay": True, "rev_size": 0.56, "rev_wet": 0.24}
    if "piezo" in low or "ronroco" in low or "acoustic steel" in low or "pizzicato" in low:
        return {"type": "sampler", "id": "Guitar/Piezo", "gain": 0.72, "att": 4, "rel": 950, "hpf": 150, "shelf_f": 3600, "shelf_db": 2.3, "delay": True, "rev_size": 0.68, "rev_wet": 0.30}
    if "jazz" in low:
        return {"type": "sampler", "id": "Guitar/Jazz", "gain": 0.56, "att": 18, "rel": 900, "hpf": 150, "shelf_f": 3000, "shelf_db": 1.6, "rev_size": 0.66, "rev_wet": 0.32}
    if "strat pos" in low or "strat_clean" in low:
        return {"type": "sampler", "id": "Guitar/Strat Pos A", "gain": 0.62, "att": 8, "rel": 820, "hpf": 160, "shelf_f": 3200, "shelf_db": 1.8, "delay": True, "rev_size": 0.68, "rev_wet": 0.30}
    if "classical" in low or "nylon" in low:
        return {"type": "sampler", "id": "Guitar/Classical Acoustic", "gain": 0.86, "att": 4, "rel": 1000, "hpf": 110, "shelf_f": 3300, "shelf_db": 2.2, "delay": True, "rev_size": 0.62, "rev_wet": 0.26}
    if "broken piano" in low or "brittle" in low:
        return {"type": "sampler", "id": "Keyboard/Close Grand", "gain": 0.56, "att": 6, "rel": 1200, "hpf": 150, "lpf": 3900, "drive": 1.8, "chorus": 0.30, "delay": True, "piano": True, "rev_size": 0.86, "rev_wet": 0.48}
    if "dark piano" in low:
        return {"type": "sampler", "id": "Keyboard/Close Grand", "gain": 0.58, "att": 8, "rel": 1150, "hpf": 135, "lpf": 4400, "drive": 1.2, "piano": True, "rev_size": 0.80, "rev_wet": 0.42}
    if any(k in low for k in ("close grand", "stage grand", "grand piano", "piano", "rhodes", "celesta", "music box")):
        return {"type": "sampler", "id": "Keyboard/Close Grand", "gain": 0.58, "att": 6, "rel": 1100, "hpf": 115, "lpf": 6800, "piano": True, "rev_size": 0.72, "rev_wet": 0.34}
    if "choir ahh" in low:
        return {"type": "sampler", "id": "Orchestral/Choir Ahh", "gain": 0.46, "att": 240, "rel": 1100, "hpf": 180, "lpf": 5200, "rev_size": 0.88, "rev_wet": 0.52}
    if "choir" in low:
        return {"type": "sampler", "id": "Orchestral/Choir Ooh", "gain": 0.48, "att": 240, "rel": 1100, "hpf": 190, "lpf": 5400, "rev_size": 0.90, "rev_wet": 0.52}
    if "woodwind" in low or "flute" in low:
        return {"type": "sampler", "id": "Orchestral/Woodwind Section", "gain": 0.48, "att": 200, "rel": 900, "hpf": 180, "lpf": 6400, "rev_size": 0.82, "rev_wet": 0.44}
    if "brass" in low:
        return {"type": "sampler", "id": "Orchestral/Brass Section", "gain": 0.44, "att": 150, "rel": 850, "hpf": 140, "lpf": 5200, "rev_size": 0.76, "rev_wet": 0.38}
    if "strings solo" in low or "cello" in low or "solo" in low:
        return {"type": "sampler", "id": "Orchestral/Strings Solo", "gain": 0.72, "att": 140, "rel": 900, "hpf": 110, "shelf_f": 2400, "shelf_db": 2.0, "rev_size": 0.74, "rev_wet": 0.34}
    if any(k in low for k in ("strings", "violin", "pad", "sinister", "dark woods", "alone", "ashen", "warm", "heaven", "vangelis", "nostromo", "boc", "atlantis", "cs-80", "cine", "hell", "crypt", "organ")):
        return {"type": "sampler", "id": "Orchestral/Strings Section", "gain": 0.58, "att": 240, "rel": 1100, "hpf": 115, "shelf_f": 2600, "shelf_db": 1.6, "rev_size": 0.82, "rev_wet": 0.40}
    return {"type": "sampler", "id": "Guitar/Classical Acoustic", "gain": 0.68, "att": 6, "rel": 900, "hpf": 110, "rev_size": 0.65, "rev_wet": 0.28}


def _apply_cc11(buf: np.ndarray, points: List[Tuple[float, int]], sec_per_beat: float) -> None:
    if not points:
        return
    pts = sorted(points, key=lambda e: e[0])
    times = np.array([e[0] * sec_per_beat for e in pts], dtype=np.float64)
    vals = np.array([max(0.06, e[1] / 127.0) for e in pts], dtype=np.float32)
    idx = np.arange(len(buf), dtype=np.float64) / SR
    buf *= np.interp(idx, times, vals).astype(np.float32)[:, None]


def _apply_pan(buf: np.ndarray, pan_norm: float) -> np.ndarray:
    p = max(-1.0, min(1.0, pan_norm))
    gl = float(np.cos((p + 1.0) * math.pi / 4.0) * math.sqrt(2.0))
    gr = float(np.sin((p + 1.0) * math.pi / 4.0) * math.sqrt(2.0))
    out = np.empty_like(buf)
    out[:, 0] = buf[:, 0] * gl
    out[:, 1] = buf[:, 1] * gr
    return out


def _apply_tremolo(buf: np.ndarray, rate_hz: float = 3.5, depth: float = 0.44) -> np.ndarray:
    t = np.arange(len(buf), dtype=np.float32) / SR
    lfo_l = (1.0 - depth * 0.5) + (depth * 0.5) * np.sin(2.0 * math.pi * rate_hz * t)
    lfo_r = (1.0 - depth * 0.5) + (depth * 0.5) * np.sin(2.0 * math.pi * rate_hz * t + 0.65)
    out = np.empty_like(buf)
    out[:, 0] = buf[:, 0] * lfo_l
    out[:, 1] = buf[:, 1] * lfo_r
    return out


def render_cue_to_audio(cue: CueSpec, out_dir: Path, tail_sec: float = 4.2) -> Dict[str, Path]:
    """Render a CueSpec directly to studio-grade WAV & 320 kbps MP3 using real FL acoustic samples."""
    from pedalboard import (
        Chorus,
        Compressor,
        Delay,
        Distortion,
        HighpassFilter,
        HighShelfFilter,
        Limiter,
        LowpassFilter,
        LowShelfFilter,
        Pedalboard,
        Reverb,
    )

    out_dir.mkdir(parents=True, exist_ok=True)
    raw_wav = out_dir / "project.wav"
    raw_mp3 = out_dir / "project.mp3"

    bpm = max(24.0, float(cue.bpm))
    sec_per_beat = 60.0 / bpm
    beats_per_bar = cue.time_sig_num * (4.0 / cue.time_sig_den)
    cue_dur = cue.total_bars * beats_per_bar * sec_per_beat
    total_dur = cue_dur + (0.0 if cue.is_loop else tail_sec)
    total_samples = max(SR, int(total_dur * SR))

    master_mix = np.zeros((total_samples, 2), dtype=np.float32)

    for tr in cue.tracks:
        if not tr.notes:
            continue
        prof = _resolve_profile(tr)
        tr_gain = max(0.25, min(1.35, tr.channel_vol / 9600.0)) * max(0.35, min(1.35, tr.mixer_vol / 11400.0))
        tr_pan = max(-0.85, min(0.85, tr.mixer_pan / 4800.0))
        buf = np.zeros((total_samples, 2), dtype=np.float32)

        if prof["type"] == "kit":
            kit = _get_kit(prof["id"])
            for n in tr.notes:
                hit = kit.hit(n.midi_note, n.velocity)
                if hit is None:
                    continue
                si = int(n.start_beat * sec_per_beat * SR)
                if si >= total_samples:
                    continue
                v = ((n.velocity / 127.0) ** 1.15) * prof["gain"] * tr_gain
                ei = min(total_samples, si + len(hit))
                buf[si:ei] += hit[:ei - si] * v
            if prof.get("lpf"):
                b, a = signal.butter(2, prof["lpf"] / (SR / 2.0), btype="low")
                buf = signal.lfilter(b, a, buf, axis=0).astype(np.float32)
            chain = [HighpassFilter(36), Compressor(threshold_db=-15, ratio=2.6, attack_ms=12, release_ms=120)]
            if prof.get("rev_wet", 0) > 0:
                chain.append(Reverb(room_size=prof["rev_size"], damping=0.50, wet_level=prof["rev_wet"], dry_level=0.88))
            buf = Pedalboard(chain)(buf.T, SR).T.astype(np.float32)

        elif prof["type"] == "oneshot":
            sample = _get_oneshot(prof["rel"])
            if sample is not None:
                for n in tr.notes:
                    si = int(n.start_beat * sec_per_beat * SR)
                    if si >= total_samples:
                        continue
                    v = ((n.velocity / 127.0) ** 1.15) * prof["gain"] * tr_gain
                    ei = min(total_samples, si + len(sample))
                    buf[si:ei] += sample[:ei - si] * v
                buf = Pedalboard([HighpassFilter(32), Reverb(room_size=prof["rev_size"], damping=0.48, wet_level=prof["rev_wet"], dry_level=0.84)])(buf.T, SR).T.astype(np.float32)

        else:
            sampler = _get_sampler(prof["id"])
            att_s = max(1, int(prof["att"] * 0.001 * SR))
            rel_s = max(16, int(prof["rel"] * 0.001 * SR))
            pedal_wins = list(getattr(tr, "sustain_windows", None) or [])
            is_piano = bool(prof.get("piano", False))

            for n in tr.notes:
                st_b = n.start_beat
                en_b = st_b + n.duration_beats
                if is_piano and pedal_wins:
                    for pw0, pw1 in pedal_wins:
                        if pw0 <= st_b <= pw1:
                            en_b = max(en_b, pw1)
                            break
                si = int(st_b * sec_per_beat * SR)
                if si >= total_samples:
                    continue
                dur_s = max(int(0.03 * SR), int((en_b - st_b) * sec_per_beat * SR))
                note_audio = sampler.render_note(n.midi_note, dur_s, rel_s)

                a = min(att_s, len(note_audio))
                if a > 1:
                    note_audio[:a] *= np.linspace(0.0, 1.0, a, dtype=np.float32)[:, None]
                r_start = min(dur_s, len(note_audio))
                r_len = len(note_audio) - r_start
                if r_len > 8:
                    tr_lin = np.linspace(0.0, 1.0, r_len, dtype=np.float32)
                    note_audio[r_start:] *= (0.5 + 0.5 * np.cos(np.pi * tr_lin))[:, None]
                elif len(note_audio) > 32:
                    tl = min(256, len(note_audio) // 4)
                    note_audio[-tl:] *= np.linspace(1.0, 0.0, tl, dtype=np.float32)[:, None]

                v = ((n.velocity / 127.0) ** 1.32) * prof["gain"] * tr_gain
                note_audio *= v
                ei = min(total_samples, si + len(note_audio))
                buf[si:ei] += note_audio[:ei - si]

            if prof.get("tremolo") or getattr(tr, "is_tremolo", False):
                buf = _apply_tremolo(buf, rate_hz=3.5, depth=0.44)

            cc11_pts = list(getattr(tr, "cc11_points", None) or [])
            if cc11_pts:
                _apply_cc11(buf, cc11_pts, sec_per_beat)

            chain = []
            if prof.get("hpf"):
                chain.append(HighpassFilter(prof["hpf"]))
            if prof.get("lpf"):
                chain.append(LowpassFilter(prof["lpf"]))
            if prof.get("shelf_f"):
                chain.append(HighShelfFilter(prof["shelf_f"], prof["shelf_db"]))
            if prof.get("drive"):
                chain.append(Distortion(drive_db=prof["drive"]))
            if prof.get("chorus"):
                chain.append(Chorus(rate_hz=0.45, depth=0.20, mix=prof["chorus"]))
            if prof.get("delay"):
                d_sec = max(0.18, min(0.62, sec_per_beat * 0.75))
                chain.append(Delay(delay_seconds=d_sec, feedback=0.24, mix=0.16))
            if prof.get("rev_wet", 0) > 0:
                dry = max(0.62, 1.0 - prof["rev_wet"] * 0.65)
                chain.append(Reverb(room_size=prof["rev_size"], damping=0.42, wet_level=prof["rev_wet"], dry_level=dry))
            if chain:
                buf = Pedalboard(chain)(buf.T, SR).T.astype(np.float32)

        buf = _apply_pan(buf, tr_pan)
        master_mix += buf

    master_mix = np.tanh(master_mix * 1.16) / np.tanh(1.16)
    master_board = Pedalboard([
        HighpassFilter(36),
        LowShelfFilter(125, -3.0),
        HighShelfFilter(3800, 2.0),
        Compressor(threshold_db=-16, ratio=2.2, attack_ms=22, release_ms=170),
        Reverb(room_size=0.42, damping=0.52, wet_level=0.07, dry_level=0.96),
        Limiter(threshold_db=-1.0),
    ])
    master_mix = master_board(master_mix.T, SR).T.astype(np.float32)

    if not cue.is_loop and len(master_mix) > SR:
        fl = min(int(2.4 * SR), len(master_mix) // 6)
        tf = np.linspace(0.0, 1.0, fl, dtype=np.float32)
        master_mix[-fl:] *= (0.5 + 0.5 * np.cos(np.pi * tf))[:, None]

    pk = float(np.max(np.abs(master_mix)))
    if pk > 1e-5:
        master_mix = master_mix * (0.891 / pk)

    sf.write(str(raw_wav), master_mix, SR, subtype="PCM_24")
    ff = get_ffmpeg_exe()
    r = subprocess.run(
        [ff, "-y", "-hide_banner", "-loglevel", "error", "-i", str(raw_wav),
         "-c:a", "libmp3lame", "-b:a", "320k", "-ar", str(SR), str(raw_mp3)],
        capture_output=True, text=True, timeout=120,
    )
    if r.returncode != 0:
        raise RuntimeError(f"FFmpeg MP3 encode failed: {r.stderr[:400]}")

    engine_name = "organic_multisample" if has_fl_samples() else "organic_standalone"
    return {"raw_wav": raw_wav, "raw_mp3": raw_mp3, "engine": engine_name}
