"""Layer 3: Acoustic Layer — librosa RMS, HPSS, Air & Speech Map (VAD), Emotional Pockets & Silent-Film Mode."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, List, Optional

import librosa
import numpy as np
import soundfile as sf


def _merge_intervals(intervals: List[List[float]], min_gap: float = 0.25, min_len: float = 0.35) -> List[Dict[str, float]]:
    if not intervals:
        return []
    merged: List[List[float]] = [list(intervals[0])]
    for s, e in intervals[1:]:
        if s - merged[-1][1] <= min_gap:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    return [
        {"start_sec": round(s, 2), "end_sec": round(e, 2), "duration_sec": round(e - s, 2)}
        for s, e in merged
        if (e - s) >= min_len
    ]


def _find_pockets(
    occupied: List[Dict[str, float]],
    duration_sec: float,
    min_pocket_sec: float = 0.8,
) -> List[Dict[str, float]]:
    pockets: List[Dict[str, float]] = []
    cursor = 0.0
    for seg in occupied:
        if seg["start_sec"] - cursor >= min_pocket_sec:
            pockets.append({
                "start_sec": round(cursor, 2),
                "end_sec": round(seg["start_sec"], 2),
                "duration_sec": round(seg["start_sec"] - cursor, 2),
            })
        cursor = max(cursor, seg["end_sec"])
    if duration_sec - cursor >= min_pocket_sec:
        pockets.append({
            "start_sec": round(cursor, 2),
            "end_sec": round(duration_sec, 2),
            "duration_sec": round(duration_sec - cursor, 2),
        })
    return pockets


def analyze_acoustic_layer(
    segment_wav: Optional[Path],
    duration_sec: float,
    kinetic_data: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Analyze original audio with librosa: RMS curve, VAD Speech Map, and Emotional Pockets.
    Gracefully switches to 'silent_film_scoring' when the source video has no audio or is pure silence.
    """
    if segment_wav is None or not Path(segment_wav).exists():
        return _build_silent_mode(duration_sec, kinetic_data, reason="no_audio_stream")

    y, sr = sf.read(str(segment_wav), always_2d=False)
    if y.ndim > 1:
        y = np.mean(y, axis=1)
    y = y.astype(np.float32)
    if len(y) < sr * 0.2:
        return _build_silent_mode(duration_sec, kinetic_data, reason="audio_too_short")

    max_amp = float(np.max(np.abs(y)))
    if max_amp < 1e-4:
        return _build_silent_mode(duration_sec, kinetic_data, reason="digital_silence")

    hop = 512
    n_fft = 1024
    rms = librosa.feature.rms(y=y, frame_length=n_fft, hop_length=hop)[0]
    rms_db = librosa.amplitude_to_db(rms + 1e-7, ref=1.0)
    if float(np.max(rms_db)) < -65.0:
        return _build_silent_mode(duration_sec, kinetic_data, reason="below_noise_floor")

    times = librosa.frames_to_time(np.arange(len(rms)), sr=sr, hop_length=hop)
    S = np.abs(librosa.stft(y, n_fft=n_fft, hop_length=hop))
    freqs = librosa.fft_frequencies(sr=sr, n_fft=n_fft)
    flatness = librosa.feature.spectral_flatness(S=S)[0]
    centroid = librosa.feature.spectral_centroid(S=S, sr=sr)[0]

    speech_mask_bins = (freqs >= 300.0) & (freqs <= 3400.0)
    total_energy = np.sum(S ** 2, axis=0) + 1e-9
    speech_energy = np.sum(S[speech_mask_bins, :] ** 2, axis=0)
    speech_ratio = speech_energy / total_energy

    noise_floor = float(np.percentile(rms_db, 15))
    rms_thresh = max(-48.0, noise_floor + 8.0)

    is_speech = (rms_db > rms_thresh) & (speech_ratio > 0.42) & (flatness < 0.28)

    raw_intervals: List[List[float]] = []
    in_seg = False
    seg_s = 0.0
    for idx, flag in enumerate(is_speech):
        t = float(times[idx])
        if flag and not in_seg:
            in_seg = True
            seg_s = t
        elif not flag and in_seg:
            in_seg = False
            raw_intervals.append([seg_s, t])
    if in_seg:
        raw_intervals.append([seg_s, float(times[-1])])

    speech_segments = _merge_intervals(raw_intervals, min_gap=0.30, min_len=0.35)
    emotional_pockets = _find_pockets(speech_segments, duration_sec, min_pocket_sec=0.80)

    step = max(1, int(round(sr / hop / 4.0)))
    timeline = [
        {
            "t": round(float(times[i]), 2),
            "rms_db": round(float(rms_db[i]), 1),
            "speech_prob": round(float(min(1.0, speech_ratio[i] * (1.0 - flatness[i])) if is_speech[i] else 0.15), 2),
            "centroid_hz": round(float(centroid[i]), 0),
        }
        for i in range(0, len(times), step)
    ]

    return {
        "has_audio": True,
        "mode": "dialogue_and_foley_aware",
        "avg_rms_db": round(float(np.mean(rms_db)), 1),
        "max_rms_db": round(float(np.max(rms_db)), 1),
        "speech_segments": speech_segments,
        "emotional_pockets": emotional_pockets,
        "timeline": timeline,
    }


def _build_silent_mode(
    duration_sec: float,
    kinetic_data: Optional[Dict[str, Any]],
    reason: str,
) -> Dict[str, Any]:
    """
    When video has no audio track (strictly silent), derive natural 'visual breathing pockets'
    from still/low-motion moments so the composer still breathes dynamically with the picture.
    """
    pockets: List[Dict[str, float]] = []
    if kinetic_data and kinetic_data.get("timeline"):
        tl = kinetic_data["timeline"]
        avg_f = max(0.3, float(kinetic_data.get("avg_flow") or 0.5))
        low_intervals: List[List[float]] = []
        in_p = False
        ps = 0.0
        for pt in tl:
            if pt["flow"] <= avg_f * 0.75:
                if not in_p:
                    in_p = True
                    ps = pt["t"]
            else:
                if in_p:
                    in_p = False
                    low_intervals.append([ps, pt["t"]])
        if in_p:
            low_intervals.append([ps, duration_sec])
        pockets = _merge_intervals(low_intervals, min_gap=0.35, min_len=0.9)

    if not pockets:
        pockets = [{"start_sec": 0.0, "end_sec": round(duration_sec, 2), "duration_sec": round(duration_sec, 2)}]

    step_t = 0.25
    timeline = [
        {"t": round(t, 2), "rms_db": -90.0, "speech_prob": 0.0, "centroid_hz": 0}
        for t in np.arange(0.0, duration_sec + 0.01, step_t)
    ]
    return {
        "has_audio": False,
        "mode": "silent_film_scoring",
        "silent_reason": reason,
        "avg_rms_db": -90.0,
        "max_rms_db": -90.0,
        "speech_segments": [],
        "emotional_pockets": pockets,
        "timeline": timeline,
    }
