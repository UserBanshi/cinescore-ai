"""Batch-audit all FL Studio 21 presets in fl_presets.py via native FL64.exe rendering."""
from __future__ import annotations

import math
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.music.fl_presets import GENERATOR_PRESETS
from backend.music.flp_engine import CueSpec, NoteSpec, TrackSpec, build_cue_pack, render_flp_to_audio


def audit_all_presets() -> None:
    presets = list(GENERATOR_PRESETS.values())
    print(f"Auditing {len(presets)} FL Studio 21 generator presets in batches...")

    batch_size = 15
    bpm = 120.0
    slot_beats = 4.0

    results = []
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        for b_idx in range(0, len(presets), batch_size):
            batch = presets[b_idx : b_idx + batch_size]
            total_bars = len(batch) + 1
            tracks = []
            for idx, p in enumerate(batch):
                mid_note = int(round((p.min_midi + p.max_midi) / 2))
                st = idx * slot_beats
                tracks.append(
                    TrackSpec(
                        name=p.id,
                        fst_rel=p.fst_rel,
                        channel_vol=p.default_channel_vol,
                        mixer_vol=p.default_mixer_vol,
                        notes=[NoteSpec(st, 2.5, mid_note, 95)],
                    )
                )

            cue = CueSpec(
                slug=f"audit_batch_{b_idx}",
                title=f"Audit Batch {b_idx}",
                bpm=bpm,
                time_sig_num=4,
                time_sig_den=4,
                total_bars=total_bars,
                is_loop=False,
                comment="Preset loudness & silence audit",
                tracks=tracks,
            )
            b_dir = tmp / f"batch_{b_idx}"
            pack = build_cue_pack(cue, b_dir)
            rendered = render_flp_to_audio(pack["flp"], b_dir)
            audio, sr = sf.read(str(rendered["raw_wav"]), always_2d=True)
            mono = audio.mean(axis=1)

            for idx, p in enumerate(batch):
                s0 = int(idx * 2.0 * sr)
                s1 = int((idx * 2.0 + 1.8) * sr)
                seg = mono[s0:s1]
                if len(seg) == 0:
                    rms_db, peak_db = -120.0, -120.0
                else:
                    rms = float(np.sqrt(np.mean(seg ** 2)))
                    peak = float(np.max(np.abs(seg)))
                    rms_db = 20.0 * math.log10(rms) if rms > 1e-8 else -120.0
                    peak_db = 20.0 * math.log10(peak) if peak > 1e-8 else -120.0
                status = "OK" if rms_db > -50.0 else "SILENT/WEAK"
                results.append((p.id, p.role, rms_db, peak_db, status))
                print(f"  [{status:11s}] {p.id:20s} ({p.role:13s}) | RMS={rms_db:6.1f} dBFS | Peak={peak_db:6.1f} dBFS")

    bad = [r for r in results if r[4] != "OK"]
    print(f"\nAudit complete: {len(results) - len(bad)}/{len(results)} OK, {len(bad)} flagged.")
    if bad:
        print("Flagged presets:", bad)


if __name__ == "__main__":
    audit_all_presets()
