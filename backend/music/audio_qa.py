"""DSP Audio QA + Synchronized 4-Layer vs Rendered Audio Alignment Chart PNG."""
from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path
from typing import Any, Dict, List

import librosa
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import soundfile as sf

from ..config import get_ffmpeg_exe


def measure_mix_loudness(video_path: Path) -> Dict[str, float | None]:
    result = subprocess.run(
        [get_ffmpeg_exe(), "-hide_banner", "-i", str(video_path), "-map", "0:a:0", "-vn",
         "-af", "loudnorm=print_format=json", "-f", "null", "-"],
        capture_output=True, text=True, timeout=90, check=True,
    )
    report = json.loads(result.stderr[result.stderr.rindex("{"):result.stderr.rindex("}") + 1])
    values = {"loudness_lufs": float(report["input_i"]), "true_peak_dbtp": float(report["input_tp"])}
    return {key: value if math.isfinite(value) else None for key, value in values.items()}


def analyze_rendered_audio(wav_path: Path, scene_analysis: Dict[str, Any]) -> Dict[str, Any]:
    """Measure TRUE stereo Peak/RMS/Phase/Clipping, 4-band energy timeline, and alignment compliance metrics."""
    y_raw, sr = sf.read(str(wav_path), always_2d=True)
    mono = np.mean(y_raw, axis=1).astype(np.float32)
    dur = len(mono) / float(sr)

    peak = float(np.max(np.abs(y_raw))) if len(y_raw) else 0.0
    rms = float(np.sqrt(np.mean(y_raw ** 2))) if len(y_raw) else 0.0
    clipped = int(np.sum(np.abs(y_raw) >= 0.995))
    peak_db = 20.0 * math.log10(peak) if peak > 1e-8 else -120.0
    rms_db = 20.0 * math.log10(rms) if rms > 1e-8 else -120.0
    crest_db = peak_db - rms_db
    if y_raw.shape[1] >= 2 and np.std(y_raw[:, 0]) > 1e-6 and np.std(y_raw[:, 1]) > 1e-6:
        stereo_corr = float(np.corrcoef(y_raw[:, 0], y_raw[:, 1])[0, 1])
    else:
        stereo_corr = 1.0

    hop = 512
    n_fft = 2048
    S = np.abs(librosa.stft(mono, n_fft=n_fft, hop_length=hop)) ** 2
    freqs = librosa.fft_frequencies(sr=sr, n_fft=n_fft)
    times = librosa.frames_to_time(np.arange(S.shape[1]), sr=sr, hop_length=hop)

    rms_frames = librosa.feature.rms(y=mono, frame_length=n_fft, hop_length=hop)[0]
    rms_db_frames = librosa.amplitude_to_db(rms_frames + 1e-7, ref=1.0)
    silence_ratio = float(np.mean(rms_db_frames < -55.0))

    semantic = scene_analysis.get("layer4_semantic", {})

    def window_rms(start: float, end: float) -> float | None:
        frames = rms_frames[(times >= start) & (times < end)]
        if not len(frames):
            return None
        return round(10.0 * math.log10(max(1e-12, float(np.mean(frames ** 2)))), 1)

    starts = sorted({0.0, *(p["start_sec"] for p in semantic.get("spotting_plan", []) if 0 < p["start_sec"] < dur)})
    phase_levels = [
        {"window_sec": [start, round(end, 3)], "rms_dbfs": window_rms(start, end)}
        for start, end in zip(starts, starts[1:] + [dur])
    ]
    hitpoint_levels = []
    for event in semantic.get("hitpoints", []):
        t = event["time_sec"]
        hitpoint_levels.append({
            "time_sec": t,
            "gesture": event.get("gesture"),
            "before_dbfs": window_rms(t - 0.8, t - 0.18),
            "at_dbfs": window_rms(t - 0.18, t + 0.22),
            "after_dbfs": window_rms(t + 0.22, t + 0.85),
            "attack_dbfs": window_rms(t, t + 0.18),
            "release_dbfs": window_rms(t + 0.17, t + 0.43),
        })

    def band_db(f_lo: float, f_hi: float) -> np.ndarray:
        mask = (freqs >= f_lo) & (freqs < f_hi)
        e = np.sum(S[mask, :], axis=0) / ((n_fft * 0.5) ** 2) + 1e-11
        return 10.0 * np.log10(e)

    sub_db = band_db(20.0, 85.0)
    low_mid_db = band_db(85.0, 300.0)
    speech_mid_db = band_db(300.0, 3200.0)
    high_db = band_db(3200.0, 12000.0)

    step = max(1, int(round(sr / hop / 4.0)))
    timeline: List[Dict[str, Any]] = []
    for i in range(0, len(times), step):
        timeline.append({
            "t": round(float(times[i]), 2),
            "rms_db": round(float(rms_db_frames[i]), 1),
            "sub_db": round(float(sub_db[i]), 1),
            "low_mid_db": round(float(low_mid_db[i]), 1),
            "speech_mid_db": round(float(speech_mid_db[i]), 1),
            "high_db": round(float(high_db[i]), 1),
        })

    freezes = scene_analysis.get("layer2_kinetic", {}).get("micro_freezes", [])
    freeze_report: List[Dict[str, Any]] = []
    if freezes:
        non_freeze_mask = np.ones_like(times, dtype=bool)
        for mf in freezes:
            non_freeze_mask &= ~((times >= mf["start_sec"]) & (times <= mf["end_sec"]))
        ref_mid = float(np.mean(speech_mid_db[non_freeze_mask])) if np.any(non_freeze_mask) else float(np.mean(speech_mid_db))
        for mf in freezes:
            mask = (times >= mf["start_sec"]) & (times <= mf["end_sec"])
            if np.any(mask):
                mid_during = float(np.mean(speech_mid_db[mask]))
                sub_during = float(np.mean(sub_db[mask]))
                drop_db = ref_mid - mid_during
                freeze_report.append({
                    "window": [mf["start_sec"], mf["end_sec"]],
                    "mid_drop_db": round(drop_db, 1),
                    "sub_db": round(sub_during, 1),
                    "compliant": drop_db >= 2.5 or float(np.mean(rms_db_frames[mask])) < rms_db - 2.5,
                })

    l3 = scene_analysis.get("layer3_acoustic", {})
    speech_segs = l3.get("speech_segments", [])
    pockets = l3.get("emotional_pockets", [])
    speech_clarity_db = None
    if speech_segs and pockets:
        sp_mask = np.zeros_like(times, dtype=bool)
        for sp in speech_segs:
            sp_mask |= (times >= sp["start_sec"]) & (times <= sp["end_sec"])
        pk_mask = np.zeros_like(times, dtype=bool)
        for pk in pockets:
            pk_mask |= (times >= pk["start_sec"]) & (times <= pk["end_sec"])
        if np.any(sp_mask) and np.any(pk_mask):
            speech_clarity_db = round(float(np.mean(speech_mid_db[pk_mask]) - np.mean(speech_mid_db[sp_mask])), 2)

    vis_tl = scene_analysis.get("layer1_visual", {}).get("timeline", [])
    pressure_corr = None
    if len(vis_tl) >= 4 and len(timeline) >= 4:
        vt = np.array([p["t"] for p in vis_tl])
        vp = np.array([p["visual_pressure"] for p in vis_tl])
        at = np.array([p["t"] for p in timeline])
        ar = np.array([p["rms_db"] for p in timeline])
        vp_interp = np.interp(at, vt, vp)
        if np.std(vp_interp) > 1e-4 and np.std(ar) > 1e-4:
            pressure_corr = round(float(np.corrcoef(vp_interp, ar)[0, 1]), 3)

    warnings: List[str] = []
    if peak_db > -0.3:
        warnings.append(f"Peak too hot ({peak_db:.1f} dBFS), risk of clipping.")
    if clipped > 10:
        warnings.append(f"Detected {clipped} clipped samples.")
    if rms_db < -26.0:
        warnings.append(f"Overall mix is too quiet (RMS={rms_db:.1f} dBFS).")
    if rms_db > -9.0:
        warnings.append(f"Overall mix is overly compressed/loud (RMS={rms_db:.1f} dBFS).")
    if crest_db < 6.5 and rms_db > -30.0:
        warnings.append(f"Over-compressed/squashed dynamics (Crest={crest_db:.1f} dB).")
    if stereo_corr < 0.15:
        warnings.append(f"Severe stereo phase cancellation / out-of-phase mix (corr={stereo_corr:+.2f})!")
    if silence_ratio > 0.35:
        warnings.append(f"High silence ratio ({silence_ratio*100:.0f}% below -55dBFS).")

    return {
        "duration_sec": round(dur, 2),
        "sample_rate": int(sr),
        "peak_db": round(peak_db, 2),
        "rms_db": round(rms_db, 2),
        "crest_db": round(crest_db, 2),
        "stereo_correlation": round(stereo_corr, 3),
        "clipped_samples": clipped,
        "silence_ratio": round(silence_ratio, 3),
        "micro_freeze_compliance": freeze_report,
        "speech_pocket_contrast_db": speech_clarity_db,
        "pressure_rms_correlation": pressure_corr,
        "spotting_phrase_levels": phase_levels,
        "hitpoint_levels": hitpoint_levels,
        "warnings": warnings,
        "timeline": timeline,
    }


def render_alignment_chart(
    scene_analysis: Dict[str, Any],
    audio_qa: Dict[str, Any],
    out_png: Path,
    title: str = "CineScore AI — 4-Layer vs Rendered Audio Alignment",
) -> Path:
    """Render a crisp 4-panel dark-mode diagnostic PNG comparing video layers against rendered music."""
    out_png.parent.mkdir(parents=True, exist_ok=True)
    dur = float(scene_analysis.get("segment", {}).get("duration_sec") or audio_qa.get("duration_sec") or 10.0)

    vis = scene_analysis.get("layer1_visual", {}).get("timeline", [])
    kin = scene_analysis.get("layer2_kinetic", {})
    kin_tl = kin.get("timeline", [])
    freezes = kin.get("micro_freezes", [])
    cuts = kin.get("cut_timestamps", [])
    ac = scene_analysis.get("layer3_acoustic", {})
    speech = ac.get("speech_segments", [])
    pockets = ac.get("emotional_pockets", [])
    hitpoints = scene_analysis.get("layer4_semantic", {}).get("hitpoints", [])
    aud = audio_qa.get("timeline", [])

    plt.style.use("dark_background")
    fig, axes = plt.subplots(4, 1, figsize=(12, 8.2), sharex=True, gridspec_kw={"hspace": 0.28})
    fig.patch.set_facecolor("#0b0f17")
    for ax in axes:
        ax.set_facecolor("#111724")
        ax.grid(color="#1f293d", linestyle="--", linewidth=0.6, alpha=0.7)
        ax.tick_params(colors="#94a3b8", labelsize=8.5)

    ax1 = axes[0]
    if vis:
        vt = [p["t"] for p in vis]
        ax1.plot(vt, [p["visual_pressure"] for p in vis], color="#f59e0b", lw=2.2, label="Visual Pressure")
        ax1.plot(vt, [p["brightness"] for p in vis], color="#38bdf8", lw=1.4, alpha=0.85, label="Brightness")
        ax1.plot(vt, [(p["temperature"] + 1) * 0.5 for p in vis], color="#fb7185", lw=1.2, ls=":", label="Warmth (0.5=neutral)")
    ax1.set_ylim(-0.05, 1.08)
    ax1.set_ylabel("L1 Visual", color="#e2e8f0", fontsize=9)
    delta_p = scene_analysis.get("layer1_visual", {}).get("visual_pressure_delta", {}).get("pressure_delta", 0)
    traj = scene_analysis.get("layer1_visual", {}).get("visual_pressure_delta", {}).get("trajectory", "")
    ax1.set_title(f"{title}   |   Pressure Δ={delta_p:+.2f} ({traj})", color="#f8fafc", fontsize=11, pad=10)
    ax1.legend(loc="upper right", fontsize=7.5, frameon=False, ncol=3)

    ax2 = axes[1]
    if kin_tl:
        kt = [p["t"] for p in kin_tl]
        kf = [p["flow"] for p in kin_tl]
        ax2.fill_between(kt, kf, color="#38bdf8", alpha=0.22)
        ax2.plot(kt, kf, color="#38bdf8", lw=1.8, label="Optical Flow")
    for mf in freezes:
        ax2.axvspan(mf["start_sec"], mf["end_sec"], color="#ef4444", alpha=0.25, label="Micro-Freeze (sudden_tension)")
    for ct in cuts:
        ax2.axvline(ct, color="#f43f5e", lw=1.0, ls="--", alpha=0.75)
    ax2.set_ylabel("L2 Flow", color="#e2e8f0", fontsize=9)
    ax2.legend(loc="upper right", fontsize=7.5, frameon=False)

    ax3 = axes[2]
    ax3.set_ylim(0, 1.1)
    for pk in pockets:
        ax3.axvspan(pk["start_sec"], pk["end_sec"], color="#10b981", alpha=0.22, label="Emotional Pocket (Swell)")
    for sp in speech:
        ax3.axvspan(sp["start_sec"], sp["end_sec"], color="#a855f7", alpha=0.35, label="Speech VAD (Duck Mids)")
    for hp in hitpoints:
        t_hp = float(hp.get("time_sec", 0))
        if 0 <= t_hp <= dur:
            ax3.axvline(t_hp, color="#fbbf24", lw=1.5, alpha=0.9)
            ax3.text(t_hp + 0.08, 0.86, str(hp.get("type", "hit"))[:10], color="#fde68a", fontsize=7.5, rotation=0)
    ax3.set_ylabel("L3/L4 Cues", color="#e2e8f0", fontsize=9)
    mode_lbl = ac.get("mode", "unknown")
    ax3.text(0.01, 0.08, f"Mode: {mode_lbl}", transform=ax3.transAxes, color="#cbd5e1", fontsize=8)

    ax4 = axes[3]
    if aud:
        at = [p["t"] for p in aud]
        ax4.plot(at, [p["rms_db"] for p in aud], color="#f8fafc", lw=2.0, label="Total RMS (dB)")
        ax4.plot(at, [p["sub_db"] for p in aud], color="#f97316", lw=1.2, alpha=0.85, label="Sub (20-85Hz)")
        ax4.plot(at, [p["speech_mid_db"] for p in aud], color="#a78bfa", lw=1.2, alpha=0.85, label="Mid (300-3kHz)")
        ax4.plot(at, [p["high_db"] for p in aud], color="#22d3ee", lw=1.1, alpha=0.8, label="High (3-12kHz)")
    for mf in freezes:
        ax4.axvspan(mf["start_sec"], mf["end_sec"], color="#ef4444", alpha=0.14)
    ax4.set_ylim(-68, 2)
    ax4.set_ylabel("Audio (dB)", color="#e2e8f0", fontsize=9)
    ax4.set_xlabel("Time (seconds)", color="#cbd5e1", fontsize=9.5)
    ax4.set_xlim(0, dur)
    ax4.legend(loc="lower right", fontsize=7.5, frameon=False, ncol=4)

    fig.savefig(str(out_png), dpi=135, bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)
    return out_png


_PITCH_NAMES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "G#", "A", "Bb", "B"]


def build_local_musical_ear_report(wav_path: Path, audio_qa: Dict[str, Any]) -> Dict[str, Any]:
    """
    Rich DSP musical ear report via librosa (estimated tempo, dominant pitch classes,
    harmonic/percussive balance, spectral warmth/brightness, dynamic arc, and flaws).
    """
    y_raw, sr = sf.read(str(wav_path), always_2d=True)
    mono = np.mean(y_raw, axis=1).astype(np.float32)

    y_harm, y_perc = librosa.effects.hpss(mono)
    harm_e = float(np.mean(y_harm ** 2))
    perc_e = float(np.mean(y_perc ** 2))
    harm_ratio = harm_e / max(1e-9, harm_e + perc_e)

    chroma = librosa.feature.chroma_stft(y=y_harm, sr=sr)
    chroma_mean = np.mean(chroma, axis=1)
    top_idx = np.argsort(-chroma_mean)[:4]
    top_notes = [_PITCH_NAMES[int(i)] for i in top_idx]

    onset_env = librosa.onset.onset_strength(y=mono, sr=sr)
    if hasattr(librosa.feature, "tempo"):
        tempo_arr = librosa.feature.tempo(onset_envelope=onset_env, sr=sr)
    else:
        tempo_arr, _ = librosa.beat.beat_track(onset_envelope=onset_env, sr=sr)
    est_bpm = float(np.atleast_1d(tempo_arr)[0]) if len(np.atleast_1d(tempo_arr)) else 0.0

    centroid = float(np.mean(librosa.feature.spectral_centroid(y=mono, sr=sr)))
    rolloff = float(np.mean(librosa.feature.spectral_rolloff(y=mono, sr=sr)))
    flatness = float(np.mean(librosa.feature.spectral_flatness(y=mono)))

    tl = audio_qa.get("timeline", [])
    n = len(tl)
    third = max(1, n // 3)
    rms_start = float(np.mean([p["rms_db"] for p in tl[:third]])) if tl else -60.0
    rms_mid = float(np.mean([p["rms_db"] for p in tl[third : 2 * third]])) if tl else -60.0
    rms_end = float(np.mean([p["rms_db"] for p in tl[2 * third :]])) if tl else -60.0
    sub_avg = float(np.mean([p["sub_db"] for p in tl])) if tl else -60.0
    mid_avg = float(np.mean([p["speech_mid_db"] for p in tl])) if tl else -60.0
    high_avg = float(np.mean([p["high_db"] for p in tl])) if tl else -60.0

    texture = "mostly harmonic" if harm_ratio > 0.72 else ("mixed harmonic/percussive" if harm_ratio > 0.45 else "mostly percussive")
    return {
        "perceived_mood": "No audio-model listening assessment",
        "perceived_genre": None,
        "audible_instruments": [],
        "emotional_arc_heard": {
            "start": f"Mean frame RMS {rms_start:.1f} dBFS",
            "middle": f"Mean frame RMS {rms_mid:.1f} dBFS",
            "end": f"Mean frame RMS {rms_end:.1f} dBFS",
        },
        "spectral_observations": {
            "texture": texture,
            "strongest_global_pitch_classes": top_notes,
            "harmonic_energy_ratio": round(harm_ratio, 3),
            "estimated_onset_pulse_bpm": round(est_bpm, 1),
            "spectral_centroid_hz": round(centroid),
            "spectral_rolloff_hz": round(rolloff),
            "spectral_flatness": round(flatness, 5),
            "mean_band_levels_dbfs": {"sub": round(sub_avg, 1), "mid": round(mid_avg, 1), "high": round(high_avg, 1)},
        },
        "mix_and_dynamics_notes": (
            f"Peak={audio_qa.get('peak_db')} dBFS, RMS={audio_qa.get('rms_db')} dBFS, "
            f"Crest={audio_qa.get('crest_db')} dB, clipped samples={audio_qa.get('clipped_samples')}."
        ),
        "flaws_heard": [],
        "cinematic_quality_0_to_10": None,
        "_model_used": "librosa_spectral_ear",
        "_audio_format": "wav_dsp",
    }


def render_spectrogram_chart(wav_path: Path, out_png: Path) -> Path:
    """Render a 2-panel Log-Mel Spectrogram + Chromagram PNG for Vision Judge timbre inspection."""
    out_png.parent.mkdir(parents=True, exist_ok=True)
    y_raw, sr = sf.read(str(wav_path), always_2d=True)
    mono = np.mean(y_raw, axis=1).astype(np.float32)

    S_mel = librosa.feature.melspectrogram(y=mono, sr=sr, n_fft=2048, hop_length=512, n_mels=96, fmax=12000)
    S_db = librosa.power_to_db(S_mel + 1e-10, ref=np.max)
    chroma = librosa.feature.chroma_stft(y=mono, sr=sr, n_fft=2048, hop_length=512)

    plt.style.use("dark_background")
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11.5, 5.4), sharex=True, gridspec_kw={"height_ratios": [2.2, 1.0], "hspace": 0.2})
    fig.patch.set_facecolor("#0b0f17")

    dur = len(mono) / float(sr)
    im1 = ax1.imshow(S_db, aspect="auto", origin="lower", extent=[0, dur, 0, 96], cmap="magma", vmin=-75, vmax=0)
    ax1.set_title("Rendered FL Studio Audio — Log-Mel Spectrogram & Harmonic Chromagram", color="#f8fafc", fontsize=10.5)
    ax1.set_ylabel("Mel Bands (Sub -> High)", color="#cbd5e1", fontsize=8.5)
    fig.colorbar(im1, ax=ax1, format="%+2.0f dB", pad=0.015)

    im2 = ax2.imshow(chroma, aspect="auto", origin="lower", extent=[0, dur, 0, 12], cmap="viridis", vmin=0, vmax=1)
    ax2.set_yticks(np.arange(0.5, 12.5, 1.0))
    ax2.set_yticklabels(_PITCH_NAMES, fontsize=7.5, color="#cbd5e1")
    ax2.set_ylabel("Pitch Class", color="#cbd5e1", fontsize=8.5)
    ax2.set_xlabel("Time (seconds)", color="#cbd5e1", fontsize=9)
    fig.colorbar(im2, ax=ax2, pad=0.015)

    fig.savefig(str(out_png), dpi=130, bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)
    return out_png

