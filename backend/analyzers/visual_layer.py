"""Layer 1: Visual-Color Layer — HSV, K-Means Palette, Chiaroscuro, Temperature & Visual Pressure Curve."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, List

import cv2
import numpy as np
from sklearn.cluster import KMeans


def _rgb_to_hex(rgb: np.ndarray) -> str:
    r, g, b = [int(max(0, min(255, round(x)))) for x in rgb]
    return f"#{r:02x}{g:02x}{b:02x}"


def _extract_palette_hex(bgr_frame: np.ndarray, k: int = 4) -> List[str]:
    small = cv2.resize(bgr_frame, (64, 48), interpolation=cv2.INTER_AREA)
    rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB).reshape(-1, 3).astype(np.float32)
    km = KMeans(n_clusters=k, n_init=3, max_iter=30, random_state=42)
    labels = km.fit_predict(rgb)
    counts = np.bincount(labels)
    order = np.argsort(-counts)
    return [_rgb_to_hex(km.cluster_centers_[i]) for i in order]


def _color_temperature(bgr_frame: np.ndarray) -> float:
    """Estimate warm (+1) vs cool (-1) color temperature from BGR channels."""
    mean_b, mean_g, mean_r = cv2.mean(bgr_frame)[:3]
    warmth = (mean_r - mean_b) / 255.0
    return float(max(-1.0, min(1.0, warmth * 2.4)))


def _chiaroscuro_contrast(gray: np.ndarray) -> float:
    """Measure dramatic lighting contrast (dark shadows + bright highlights + std dev) in [0..1]."""
    std_norm = float(np.std(gray) / 90.0)
    p5, p95 = np.percentile(gray, [5, 95])
    spread = float((p95 - p5) / 255.0)
    dark_frac = float(np.mean(gray < 42))
    bright_frac = float(np.mean(gray > 205))
    extremes = min(1.0, (dark_frac + bright_frac) * 1.4) if (dark_frac > 0.15 and bright_frac > 0.03) else 0.0
    score = 0.45 * min(1.0, std_norm) + 0.35 * spread + 0.20 * extremes
    return float(max(0.0, min(1.0, score)))


def analyze_visual_layer(segment_mp4: Path, sample_fps: float = 4.0) -> Dict[str, Any]:
    """Compute Layer 1 visual telemetry, K-Means palette, and Visual Pressure Curve + Delta."""
    cap = cv2.VideoCapture(str(segment_mp4))
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video for visual analysis: {segment_mp4}")

    fps = float(cap.get(cv2.CAP_PROP_FPS) or 24.0)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 1)
    step = max(1, int(round(fps / max(1.0, sample_fps))))

    timeline: List[Dict[str, Any]] = []
    sampled_frames_bgr: List[np.ndarray] = []

    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok or frame is None:
            break
        if idx % step == 0 or idx == total_frames - 1:
            t = idx / max(1.0, fps)
            small = cv2.resize(frame, (192, 108), interpolation=cv2.INTER_AREA)
            hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV).astype(np.float32)
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)

            angles = hsv[:, :, 0] * (2.0 * math.pi / 180.0)
            weights = hsv[:, :, 1] + 1.0
            sin_m = float(np.average(np.sin(angles), weights=weights))
            cos_m = float(np.average(np.cos(angles), weights=weights))
            hue_deg = (math.degrees(math.atan2(sin_m, cos_m)) + 360.0) % 360.0

            sat = float(np.mean(hsv[:, :, 1]) / 255.0)
            val = float(np.mean(hsv[:, :, 2]) / 255.0)
            temp = _color_temperature(small)
            contrast = _chiaroscuro_contrast(gray)

            darkness = 1.0 - val
            coolness = max(0.0, -temp)
            desat = max(0.0, 0.55 - sat) / 0.55
            pressure = (
                0.42 * darkness
                + 0.24 * contrast
                + 0.20 * coolness
                + 0.14 * desat
            )
            pressure = float(max(0.0, min(1.0, pressure)))

            mean_bgr = cv2.mean(small)[:3]
            dom_hex = _rgb_to_hex(np.array([mean_bgr[2], mean_bgr[1], mean_bgr[0]]))

            timeline.append({
                "t": round(t, 2),
                "hue_deg": round(hue_deg, 1),
                "saturation": round(sat, 3),
                "brightness": round(val, 3),
                "temperature": round(temp, 3),
                "contrast": round(contrast, 3),
                "visual_pressure": round(pressure, 3),
                "mean_hex": dom_hex,
            })
            sampled_frames_bgr.append(small)
        idx += 1
    cap.release()

    if not timeline:
        raise RuntimeError("No frames decoded for visual layer.")

    n = len(timeline)
    head_n = max(1, int(math.ceil(n * 0.2)))
    tail_n = max(1, int(math.ceil(n * 0.2)))
    head = timeline[:head_n]
    tail = timeline[-tail_n:]

    def avg(items, key):
        return float(sum(x[key] for x in items) / len(items))

    avg_b = avg(timeline, "brightness")
    avg_s = avg(timeline, "saturation")
    avg_t = avg(timeline, "temperature")
    avg_c = avg(timeline, "contrast")
    avg_p = avg(timeline, "visual_pressure")

    delta_p = round(avg(tail, "visual_pressure") - avg(head, "visual_pressure"), 3)
    delta_b = round(avg(tail, "brightness") - avg(head, "brightness"), 3)
    delta_t = round(avg(tail, "temperature") - avg(head, "temperature"), 3)
    delta_c = round(avg(tail, "contrast") - avg(head, "contrast"), 3)
    delta_s = round(avg(tail, "saturation") - avg(head, "saturation"), 3)

    palette_start = _extract_palette_hex(sampled_frames_bgr[0], k=4)
    palette_mid = _extract_palette_hex(sampled_frames_bgr[n // 2], k=4)
    palette_end = _extract_palette_hex(sampled_frames_bgr[-1], k=4)

    tags: List[str] = []
    if avg_b < 0.35 and avg_t < -0.05:
        tags.append("cold_dark_anxiety_melancholy")
    elif avg_b < 0.35:
        tags.append("low_key_oppressive_darkness")
    if avg_c > 0.55:
        tags.append("chiaroscuro_noir_suspense")
    if avg_s < 0.24:
        tags.append("desaturated_emptiness_memory")
    if avg_b > 0.50 and avg_t > 0.08:
        tags.append("warm_luminous_comfort")
    if avg_s > 0.48 and avg_b > 0.45:
        tags.append("vivid_kinetic_color")

    if delta_p >= 0.12 or (delta_b <= -0.10 and delta_t <= -0.06):
        trajectory = "mood_break_darkening"
        trajectory_desc = "Scene darkens/cools significantly toward the end — music should transition from calmer setup into rising tension/dread."
    elif delta_p <= -0.12 or (delta_b >= 0.10 and delta_t >= 0.06):
        trajectory = "warming_relief_opening"
        trajectory_desc = "Scene brightens or warms toward the end — music can open up emotionally or resolve tension."
    elif avg_p >= 0.55:
        trajectory = "sustained_high_pressure"
        trajectory_desc = "Sustained dark/high-contrast visual pressure throughout — dark atmospheric tension or oppressive gravity."
    elif avg_p <= 0.30 and avg_t >= 0.0:
        trajectory = "warm_serene_sustained"
        trajectory_desc = "Consistently warm/open visual tone — lyrical, intimate, or calm ambient scoring."
    else:
        trajectory = "balanced_dramatic_arc"
        trajectory_desc = "Moderate visual contrast and dynamic tone — let optical flow and narrative meaning drive the arc."

    return {
        "averages": {
            "hue_deg": round(avg(timeline, "hue_deg"), 1),
            "saturation": round(avg_s, 3),
            "brightness": round(avg_b, 3),
            "temperature": round(avg_t, 3),
            "contrast": round(avg_c, 3),
            "visual_pressure": round(avg_p, 3),
        },
        "visual_pressure_delta": {
            "pressure_delta": delta_p,
            "brightness_delta": delta_b,
            "temperature_delta": delta_t,
            "contrast_delta": delta_c,
            "saturation_delta": delta_s,
            "trajectory": trajectory,
            "interpretation": trajectory_desc,
        },
        "palettes": {
            "start": palette_start,
            "mid": palette_mid,
            "end": palette_end,
        },
        "mood_tags": tags or ["neutral_cinematic"],
        "timeline": timeline,
    }
