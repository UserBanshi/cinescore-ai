"""Layer 2: Kinetic Layer — Farneback Optical Flow, Shot Cuts, Camera Shake & Micro-Freeze (sudden_tension) Detector."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

import cv2
import numpy as np


def analyze_kinetic_layer(segment_mp4: Path, sample_fps: float = 6.0) -> Dict[str, Any]:
    """Compute Optical Flow, shot cuts, camera shake, and Micro-Freeze sudden_tension events."""
    cap = cv2.VideoCapture(str(segment_mp4))
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video for kinetic analysis: {segment_mp4}")

    fps = float(cap.get(cv2.CAP_PROP_FPS) or 24.0)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 1)
    dur = total_frames / max(1.0, fps)
    step = max(1, int(round(fps / max(2.0, sample_fps))))

    prev_gray = None
    prev_hist = None
    prev_flow_vec = None

    timeline: List[Dict[str, Any]] = []
    cut_timestamps: List[float] = []
    shake_values: List[float] = []

    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok or frame is None:
            break
        if idx % step == 0 or idx == total_frames - 1:
            t = idx / max(1.0, fps)
            small = cv2.resize(frame, (320, 180), interpolation=cv2.INTER_AREA)
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
            hist = cv2.calcHist([hsv], [0, 1], None, [16, 16], [0, 180, 0, 256])
            cv2.normalize(hist, hist)

            if prev_gray is not None:
                flow = cv2.calcOpticalFlowFarneback(
                    prev_gray, gray, None,
                    pyr_scale=0.5, levels=3, winsize=15, iterations=2, poly_n=5, poly_sigma=1.2, flags=0
                )
                mag, _ = cv2.cartToPolar(flow[..., 0], flow[..., 1])
                mean_flow = float(np.mean(mag))
                p90_flow = float(np.percentile(mag, 90))

                mean_vec = np.array([float(np.mean(flow[..., 0])), float(np.mean(flow[..., 1]))])
                if prev_flow_vec is not None:
                    shake = float(np.linalg.norm(mean_vec - prev_flow_vec))
                    shake_values.append(shake)
                prev_flow_vec = mean_vec

                bhat = float(cv2.compareHist(prev_hist, hist, cv2.HISTCMP_BHATTACHARYYA))
                mad = float(np.mean(cv2.absdiff(prev_gray, gray)) / 255.0)
                is_cut = (bhat > 0.36 and mad > 0.14) or (bhat > 0.48)
                if is_cut and (not cut_timestamps or (t - cut_timestamps[-1]) >= 0.45):
                    cut_timestamps.append(round(t, 2))

                timeline.append({
                    "t": round(t, 2),
                    "flow": round(mean_flow, 3),
                    "flow_p90": round(p90_flow, 3),
                    "hist_diff": round(bhat, 3),
                    "is_cut": bool(is_cut),
                })
            else:
                timeline.append({
                    "t": round(t, 2),
                    "flow": 0.0,
                    "flow_p90": 0.0,
                    "hist_diff": 0.0,
                    "is_cut": False,
                })

            prev_gray = gray
            prev_hist = hist
        idx += 1
    cap.release()

    if len(timeline) < 2:
        return {
            "avg_flow": 0.0,
            "peak_flow": 0.0,
            "camera_shake": 0.0,
            "cut_timestamps": [],
            "cuts_per_10s": 0.0,
            "editing_pace": "static",
            "micro_freezes": [],
            "timeline": timeline,
        }

    flows = np.array([x["flow"] for x in timeline], dtype=np.float32)
    times = np.array([x["t"] for x in timeline], dtype=np.float32)

    avg_flow = float(np.mean(flows))
    peak_flow = float(np.max(flows))
    cam_shake = float(np.mean(shake_values)) if shake_values else 0.0
    cuts_per_10s = float(len(cut_timestamps) / max(0.1, dur) * 10.0)

    micro_freezes: List[Dict[str, Any]] = []
    dt_est = float(np.median(np.diff(times))) if len(times) > 1 else 0.16
    win_pre = max(3, int(round(1.6 / max(0.05, dt_est))))
    min_hold = max(2, int(round(0.35 / max(0.05, dt_est))))

    i = win_pre
    while i < len(flows) - min_hold:
        pre_slice = flows[max(0, i - win_pre) : i]
        pre_peak = float(np.max(pre_slice))
        thresh = max(0.15, min(0.75, pre_peak * 0.25))
        if pre_peak >= max(1.6, avg_flow * 1.4) and np.all(flows[i : i + min_hold] <= thresh):
            j = i + min_hold
            while j < len(flows) and flows[j] <= thresh * 1.15:
                j += 1
            freeze_start = float(times[i])
            freeze_end = min(freeze_start + 1.4, float(times[min(j - 1, len(times) - 1)]))
            if freeze_end - freeze_start >= 0.35:
                min_f = float(np.min(flows[i:j]))
                micro_freezes.append({
                    "tag": "sudden_tension",
                    "start_sec": round(freeze_start, 2),
                    "end_sec": round(freeze_end, 2),
                    "duration_sec": round(freeze_end - freeze_start, 2),
                    "pre_peak_flow": round(pre_peak, 3),
                    "frozen_flow": round(min_f, 3),
                    "drop_ratio": round(1.0 - (min_f / max(1e-4, pre_peak)), 3),
                })
                i = j + 1
                continue
        i += 1

    if len(micro_freezes) > 1:
        max_freezes = max(2, min(4, int(round(dur / 15.0))))
        ranked = sorted(micro_freezes, key=lambda m: m["pre_peak_flow"] * m["drop_ratio"], reverse=True)
        selected: List[Dict[str, Any]] = []
        for cand in ranked:
            if all(abs(cand["start_sec"] - s["start_sec"]) >= 6.0 for s in selected):
                selected.append(cand)
            if len(selected) >= max_freezes:
                break
        micro_freezes = sorted(selected, key=lambda m: m["start_sec"])

    if cuts_per_10s >= 4.5 or (avg_flow >= 3.2 and cam_shake >= 0.9):
        pace = "panicked_action_kinetic"
    elif avg_flow >= 1.8 or cuts_per_10s >= 2.5:
        pace = "active_dynamic_motion"
    elif avg_flow <= 0.65 and cuts_per_10s <= 1.0:
        pace = "still_contemplative_calm_before_storm"
    else:
        pace = "measured_cinematic_pacing"

    return {
        "avg_flow": round(avg_flow, 3),
        "peak_flow": round(peak_flow, 3),
        "camera_shake": round(cam_shake, 3),
        "cut_timestamps": cut_timestamps,
        "cuts_per_10s": round(cuts_per_10s, 2),
        "editing_pace": pace,
        "micro_freezes": micro_freezes,
        "timeline": timeline,
    }
