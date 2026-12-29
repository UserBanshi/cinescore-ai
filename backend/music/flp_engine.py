"""Native FL Studio 21 (.flp) + MIDI Type 1 (.mid) + Preset (.fst) Engine & FFmpeg Sync/Mux."""
from __future__ import annotations

import os
import shutil
import struct
import subprocess
import threading
import time
import zipfile
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..config import FL_EMPTY_FLP, FL_EXE, FL_PATCHES_DIR, RUNS_DIR, get_ffmpeg_exe

FL_RENDER_LOCK = threading.Lock()


@contextmanager
def _lock_fl_renderer(timeout_sec: int):
    with FL_RENDER_LOCK:
        if os.name != "nt":
            yield
            return

        import msvcrt

        deadline = time.monotonic() + timeout_sec
        with (RUNS_DIR / "_fl_render.lock").open("a+b") as lock:
            lock.seek(0)
            while True:
                try:
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("Timed out waiting for another FL Studio render") from None
                    time.sleep(0.25)
            try:
                yield
            finally:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def _to_vlq_midi(n: int) -> bytes:
    n = max(0, int(n))
    out = [n & 0x7F]
    n >>= 7
    while n > 0:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    return bytes(reversed(out))


class MidiTrack:
    def __init__(self, name: str = "Track", channel: int = 0):
        self.name = name
        self.channel = channel & 0x0F
        self.events: List[Tuple[int, int, int, int]] = []

    def add_note(self, start_tick: int, duration_ticks: int, note: int, velocity: int = 80) -> None:
        start_tick = max(0, int(start_tick))
        duration_ticks = max(1, int(duration_ticks))
        note = max(0, min(127, int(note)))
        velocity = max(1, min(127, int(velocity)))
        self.events.append((start_tick, 0x90 | self.channel, note, velocity))
        self.events.append((start_tick + duration_ticks, 0x80 | self.channel, note, 0))

    def add_cc(self, tick: int, controller: int, value: int) -> None:
        tick = max(0, int(tick))
        val = max(0, min(127, int(round(value))))
        self.events.append((tick, 0xB0 | self.channel, controller & 0x7F, val))

    def add_expression_curve(self, points_ticks: List[Tuple[int, int]]) -> None:
        import math as _math
        if not points_ticks:
            return
        pts = sorted(points_ticks, key=lambda p: p[0])
        if len(pts) == 1:
            self.add_cc(pts[0][0], 11, pts[0][1])
            return
        last_v = -1
        for (t0, v0), (t1, v1) in zip(pts, pts[1:]):
            if t1 <= t0:
                continue
            steps = max(1, (t1 - t0) // 160)
            for i in range(steps + 1):
                f = i / steps
                s = 0.5 - 0.5 * _math.cos(_math.pi * f)
                iv = max(0, min(127, int(round(v0 + (v1 - v0) * s))))
                if iv != last_v:
                    self.add_cc(int(t0 + (t1 - t0) * f), 11, iv)
                    last_v = iv

    def add_sustain_pedal(self, start_tick: int, end_tick: int) -> None:
        if end_tick <= start_tick + 20:
            return
        self.add_cc(start_tick, 64, 127)
        self.add_cc(end_tick - 15, 64, 0)

    def build_chunk(self) -> bytes:
        self.events.sort(key=lambda e: (e[0], 0 if (e[1] & 0xF0) == 0x80 else 1))
        data = bytearray()
        name_bytes = self.name.encode("utf-8")[:120]
        data.extend(b"\x00\xFF\x03" + _to_vlq_midi(len(name_bytes)) + name_bytes)
        last_tick = 0
        for tick, status, b1, b2 in self.events:
            delta = tick - last_tick
            data.extend(_to_vlq_midi(delta))
            data.append(status)
            data.append(b1)
            data.append(b2)
            last_tick = tick
        data.extend(b"\x00\xFF\x2F\x00")
        return b"MTrk" + struct.pack(">I", len(data)) + bytes(data)


class MidiFile:
    def __init__(self, ticks_per_beat: int = 480):
        self.tpb = ticks_per_beat
        self.tracks: List[MidiTrack] = []

    def add_track(self, track: MidiTrack) -> None:
        self.tracks.append(track)

    def save(self, filepath: Path, bpm: float = 60.0, time_sig_num: int = 4, time_sig_den: int = 4) -> None:
        filepath.parent.mkdir(parents=True, exist_ok=True)
        tempo_us = int(round(60_000_000 / max(20.0, bpm)))
        den_pow = {1: 0, 2: 1, 4: 2, 8: 3, 16: 4}.get(time_sig_den, 2)
        tempo_data = bytearray()
        tempo_data.extend(b"\x00\xFF\x51\x03" + struct.pack(">I", tempo_us)[1:])
        clocks = 36 if (time_sig_num == 6 and time_sig_den == 8) else 24
        tempo_data.extend(bytes([0x00, 0xFF, 0x58, 0x04, time_sig_num, den_pow, clocks, 8]))
        tempo_data.extend(b"\x00\xFF\x2F\x00")
        tempo_chunk = b"MTrk" + struct.pack(">I", len(tempo_data)) + bytes(tempo_data)

        chunks = [tempo_chunk] + [t.build_chunk() for t in self.tracks]
        header = b"MThd" + struct.pack(">IHHH", 6, 1, len(chunks), self.tpb)
        filepath.write_bytes(header + b"".join(chunks))


def _read_flp_events(path: Path):
    data = path.read_bytes()
    assert data[:4] == b"FLhd", f"Not an FLP/FST file: {path}"
    hdr_len = struct.unpack("<I", data[4:8])[0]
    fmt, nch, ppq = struct.unpack("<HHH", data[8:14])
    pos = 8 + hdr_len
    assert data[pos : pos + 4] == b"FLdt", f"Missing FLdt chunk in {path}"
    dt_len = struct.unpack("<I", data[pos + 4 : pos + 8])[0]
    pos += 8
    end = pos + dt_len
    evs = []
    while pos < end:
        eid = data[pos]
        pos += 1
        if eid < 64:
            val = data[pos]
            pos += 1
        elif eid < 128:
            val = struct.unpack("<H", data[pos : pos + 2])[0]
            pos += 2
        elif eid < 192:
            val = struct.unpack("<I", data[pos : pos + 4])[0]
            pos += 4
        else:
            length = 0
            shift = 0
            while True:
                b = data[pos]
                pos += 1
                length |= (b & 0x7F) << shift
                if not (b & 0x80):
                    break
                shift += 7
            val = data[pos : pos + length]
            pos += length
        evs.append((eid, val))
    return (fmt, nch, ppq), evs


def _encode_vlq_flp(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            break
    return bytes(out)


def _write_flp(path: Path, fmt: int, nch: int, ppq: int, evs: list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    dt = bytearray()
    for eid, val in evs:
        dt.append(eid)
        if eid < 64:
            dt.append(val & 0xFF)
        elif eid < 128:
            dt.extend(struct.pack("<H", val & 0xFFFF))
        elif eid < 192:
            dt.extend(struct.pack("<I", val & 0xFFFFFFFF))
        else:
            dt.extend(_encode_vlq_flp(len(val)))
            dt.extend(val)
    hdr = b"FLhd" + struct.pack("<IHHH", 6, fmt, nch, ppq)
    body = b"FLdt" + struct.pack("<I", len(dt)) + bytes(dt)
    path.write_bytes(hdr + body)


def _utf16(s: str) -> bytes:
    return (s + "\x00").encode("utf-16le")


def _bgr(r: int, g: int, b: int) -> int:
    return (b << 16) | (g << 8) | r


def load_fst_plugin(rel_path: str) -> Tuple[str, bytes, bytes]:
    fp = FL_PATCHES_DIR / rel_path
    if not fp.exists():
        raise FileNotFoundError(f"FL Studio preset not found: {fp}")
    _, evs = _read_flp_events(fp)
    d = dict(evs)
    raw_name = d[201]
    if len(raw_name) >= 2 and raw_name[1] == 0:
        name = raw_name.decode("utf-16le").rstrip("\x00")
    else:
        name = raw_name.decode("latin1").rstrip("\x00")
    return name, d[212], d[213]


@dataclass
class NoteSpec:
    start_beat: float
    duration_beats: float
    midi_note: int
    velocity: int = 90
    pan: int = 64
    fine_pitch: int = 120


@dataclass
class FxSlotSpec:
    fst_rel: str
    mix: int = 12800
    label: str = ""


@dataclass
class TrackSpec:
    name: str
    fst_rel: str
    color_rgb: Tuple[int, int, int] = (140, 100, 90)
    channel_vol: int = 9000
    mixer_vol: int = 11200
    mixer_pan: int = 0
    stereo_sep: int = 0
    fx_slots: List[FxSlotSpec] = field(default_factory=list)
    notes: List[NoteSpec] = field(default_factory=list)
    cc11_points: List[Tuple[float, int]] = field(default_factory=list)
    sustain_windows: List[Tuple[float, float]] = field(default_factory=list)
    is_tremolo: bool = False


_SAMPLE_EXTS = (".wav", ".flac", ".wv", ".ogg", ".mp3", ".aif", ".aiff")


def _is_sample_rel(rel_path: str) -> bool:
    return Path(rel_path).suffix.lower() in _SAMPLE_EXTS


def _normalize_stereo_sep(raw_sep: int) -> int:
    """Normalize stereo separation to FL Studio 21's true pid=194 range (-64..+64).
    Protects against legacy -6400..+6400 values which caused +29 dB out-of-phase Side blowups."""
    val = int(raw_sep)
    if abs(val) > 64:
        val = int(round(val / 100.0))
    return max(-40, min(64, val))


@dataclass
class CueSpec:
    slug: str
    title: str
    bpm: float
    time_sig_num: int
    time_sig_den: int
    total_bars: int
    is_loop: bool
    comment: str
    tracks: List[TrackSpec] = field(default_factory=list)
    master_fx: List[FxSlotSpec] = field(default_factory=list)
    master_vol: int = 12800


def _pack_fl_note(
    pos_ticks: int,
    chan_iid: int,
    dur_ticks: int,
    key: int,
    vel: int = 90,
    pan: int = 64,
    fine_pitch: int = 120,
) -> bytes:
    pos_ticks = max(0, int(pos_ticks))
    dur_ticks = max(1, int(dur_ticks))
    key = max(0, min(127, int(key)))
    vel = max(1, min(127, int(vel)))
    pan = max(0, min(127, int(pan)))
    fine_pitch = max(0, min(240, int(fine_pitch)))
    return struct.pack(
        "<IHHIHHBBBBBBBB",
        pos_ticks, 16384, chan_iid, dur_ticks, key, 0,
        fine_pitch, 0, 64, 0, pan, vel, 128, 128,
    )


def _pack_pl_pattern_clip(
    pos_ticks: int, pat_iid: int, length_ticks: int, track_idx: int, clip_id: int
) -> bytes:
    track_rvidx = 499 - track_idx
    p1 = struct.pack(
        "<IHHIHH2sH4sii",
        pos_ticks, 20480, 20480 + pat_iid, length_ticks, track_rvidx, 0,
        b"\x78\x00", 64, b"\x40\x64\x80\x80",
        0, length_ticks,
    )
    p2 = struct.pack("<I16sfI", clip_id, b"\x00" * 16, 1.0, 0)
    return p1 + p2


def _patch_mixer_params(raw_225: bytes, param_overrides: Dict[Tuple[int, int, int], int]) -> bytes:
    buf = bytearray(raw_225)
    seen = set()
    n = len(buf) // 12
    for i in range(n):
        off = i * 12
        pid = buf[off + 4]
        chd = struct.unpack_from("<H", buf, off + 6)[0]
        ins = (chd >> 6) & 0x7F
        slot = chd & 0x3F
        key = (pid, ins, slot)
        if key in param_overrides:
            struct.pack_into("<i", buf, off + 8, int(param_overrides[key]))
            seen.add(key)
    for key, val in param_overrides.items():
        if key not in seen:
            pid, ins, slot = key
            chd = ((ins & 0x7F) << 6) | (slot & 0x3F)
            buf.extend(struct.pack("<4sBBHi", b"\x00\x00\x00\x00", pid, 0, chd, int(val)))
    return bytes(buf)


def build_cue_pack(cue: CueSpec, out_dir: Path) -> Dict[str, Any]:
    """Generate Type 1 .mid, and when FL Studio is installed also .flp, .fst presets, and presets.zip."""
    out_dir.mkdir(parents=True, exist_ok=True)
    presets_dir = out_dir / "presets"
    presets_dir.mkdir(parents=True, exist_ok=True)

    mid_path = out_dir / "score.mid"
    flp_path = out_dir / "project.flp"
    zip_path = out_dir / "presets.zip"

    beats_per_bar = cue.time_sig_num * (4.0 / cue.time_sig_den)
    total_beats = max(beats_per_bar, cue.total_bars * beats_per_bar)

    midi_tpb = 480
    total_midi_ticks = int(round(total_beats * midi_tpb))
    mf = MidiFile(ticks_per_beat=midi_tpb)
    for idx, tr in enumerate(cue.tracks):
        mt = MidiTrack(name=tr.name, channel=idx % 16)
        for n in tr.notes:
            st = int(round(n.start_beat * midi_tpb))
            dur = int(round(n.duration_beats * midi_tpb))
            if cue.is_loop and st + dur >= total_midi_ticks - 24:
                dur = max(12, total_midi_ticks - 30 - st)
            if 0 <= st < total_midi_ticks:
                mt.add_note(st, dur, n.midi_note, n.velocity)
        if tr.cc11_points:
            mt.add_expression_curve([(int(round(b * midi_tpb)), int(v)) for b, v in tr.cc11_points])
        if tr.sustain_windows:
            for sw0, sw1 in tr.sustain_windows:
                mt.add_sustain_pedal(int(round(sw0 * midi_tpb)), int(round(sw1 * midi_tpb)))
        mf.add_track(mt)
    mf.save(mid_path, bpm=cue.bpm, time_sig_num=cue.time_sig_num, time_sig_den=cue.time_sig_den)

    fl_available = FL_EMPTY_FLP.exists() and FL_PATCHES_DIR.exists()
    flp_created = False

    if fl_available:
        for idx, tr in enumerate(cue.tracks, start=1):
            src = FL_PATCHES_DIR / tr.fst_rel
            safe_name = tr.name.replace(" ", "_").replace("/", "_")
            ext = src.suffix or ".fst"
            dst = presets_dir / f"Track_{idx}_{safe_name}{ext}"
            if src.exists():
                shutil.copy2(src, dst)
            for s_idx, fx in enumerate(tr.fx_slots, start=1):
                fx_src = FL_PATCHES_DIR / fx.fst_rel
                if fx_src.exists():
                    fx_lbl = (fx.label or fx_src.stem).replace(" ", "_")
                    fx_dst = presets_dir / f"FX_Tr{idx}_S{s_idx}_{fx_lbl}.fst"
                    shutil.copy2(fx_src, fx_dst)

        for m_idx, fx in enumerate(cue.master_fx, start=1):
            fx_src = FL_PATCHES_DIR / fx.fst_rel
            if fx_src.exists():
                fx_lbl = (fx.label or fx_src.stem).replace(" ", "_")
                fx_dst = presets_dir / f"FX_Master_S{m_idx}_{fx_lbl}.fst"
                shutil.copy2(fx_src, fx_dst)

        try:
            (fmt, _, ppq), base_evs = _read_flp_events(FL_EMPTY_FLP)
            ch_start = next(i for i, (e, _) in enumerate(base_evs) if e == 64)
            arr_start = next(i for i, (e, _) in enumerate(base_evs) if e == 99)
            ch_template = base_evs[ch_start:arr_start]

            total_fl_ticks = int(round(total_beats * ppq))
            new_evs = []
            for eid, val in base_evs[:ch_start]:
                if eid == 156:
                    new_evs.append((156, int(round(cue.bpm * 1000))))
                elif eid == 9:
                    new_evs.append((9, 1))
                elif eid == 17:
                    new_evs.append((17, cue.time_sig_num))
                elif eid == 18:
                    new_evs.append((18, cue.time_sig_den))
                elif eid == 194:
                    new_evs.append((194, _utf16(cue.title)))
                elif eid == 206:
                    new_evs.append((206, _utf16("CineScore AI Film Soundtrack")))
                elif eid == 207:
                    new_evs.append((207, _utf16("CineScore AI + FL Studio")))
                elif eid == 195:
                    new_evs.append((195, _utf16(cue.comment)))
                else:
                    new_evs.append((eid, val))

            for idx, tr in enumerate(cue.tracks):
                pat_iid = idx + 1
                nbuf = bytearray()
                is_sample = _is_sample_rel(tr.fst_rel)
                is_drum_or_sfx = is_sample and any(
                    tok in tr.fst_rel.lower() for tok in ("kicks", "snares", "hi hats", "hats", "cymbals", "risers", "sfx", "percussion")
                )
                for n in sorted(tr.notes, key=lambda x: (x.start_beat, x.midi_note)):
                    st = int(round(n.start_beat * ppq))
                    dur = int(round(n.duration_beats * ppq))
                    if cue.is_loop and st + dur >= total_fl_ticks - 6:
                        dur = max(4, total_fl_ticks - 8 - st)
                    key = n.midi_note
                    if is_drum_or_sfx:
                        key = 60
                    elif is_sample:
                        key = max(58, min(62, key))
                    if 0 <= st < total_fl_ticks:
                        nbuf.extend(_pack_fl_note(st, idx, dur, key, n.velocity, n.pan, n.fine_pitch))
                new_evs.append((65, pat_iid))
                new_evs.append((150, _bgr(*tr.color_rgb)))
                new_evs.append((193, _utf16(f"{pat_iid:02d} {tr.name}")))
                if nbuf:
                    new_evs.append((224, bytes(nbuf)))

            for idx, tr in enumerate(cue.tracks):
                color_int = _bgr(*tr.color_rgb)
                if _is_sample_rel(tr.fst_rel):
                    sample_fp = FL_PATCHES_DIR / tr.fst_rel
                    if not sample_fp.exists():
                        raise FileNotFoundError(f"FL Studio audio sample not found: {sample_fp}")
                    for eid, val in ch_template:
                        if eid == 64:
                            new_evs.append((64, idx))
                        elif eid == 203:
                            new_evs.append((203, _utf16(tr.name)))
                        elif eid == 128:
                            new_evs.append((128, color_int))
                            new_evs.append((196, _utf16(str(sample_fp))))
                        elif eid == 22:
                            new_evs.append((22, idx + 1))
                        elif eid == 219:
                            lv = bytearray(val)
                            struct.pack_into("<ii", lv, 0, 6400, max(0, min(12800, int(tr.channel_vol))))
                            new_evs.append((219, bytes(lv)))
                        else:
                            new_evs.append((eid, val))
                else:
                    pname, wrapper, pdata = load_fst_plugin(tr.fst_rel)
                    w = bytearray(wrapper[:52].ljust(52, b"\x00"))
                    for eid, val in ch_template:
                        if eid == 64:
                            new_evs.append((64, idx))
                        elif eid == 21:
                            new_evs.append((21, 2))
                        elif eid == 201:
                            new_evs.append((201, _utf16(pname)))
                        elif eid == 212:
                            new_evs.append((212, bytes(w)))
                        elif eid == 203:
                            new_evs.append((203, _utf16(tr.name)))
                        elif eid == 128:
                            new_evs.append((128, color_int))
                            new_evs.append((213, pdata))
                        elif eid == 22:
                            new_evs.append((22, idx + 1))
                        elif eid == 219:
                            lv = bytearray(val)
                            struct.pack_into("<ii", lv, 0, 6400, max(0, min(12800, int(tr.channel_vol))))
                            new_evs.append((219, bytes(lv)))
                        else:
                            new_evs.append((eid, val))

            mixer_fx_map: Dict[int, Dict[int, Tuple[str, bytes, bytes]]] = {}
            mixer_overrides: Dict[Tuple[int, int, int], int] = {}

            mixer_overrides[(192, 0, 0)] = max(0, min(16000, int(cue.master_vol)))
            if cue.master_fx:
                mixer_fx_map[0] = {}
                for s_idx, fx in enumerate(cue.master_fx[:10]):
                    mixer_fx_map[0][s_idx] = load_fst_plugin(fx.fst_rel)
                    mixer_overrides[(1, 0, s_idx)] = max(0, min(12800, int(fx.mix)))

            insert_meta: Dict[int, Tuple[str, int]] = {}
            for idx, tr in enumerate(cue.tracks):
                ins = idx + 1
                insert_meta[ins] = (tr.name, _bgr(*tr.color_rgb))
                mixer_overrides[(192, ins, 0)] = max(0, min(16000, int(tr.mixer_vol)))
                mixer_overrides[(193, ins, 0)] = max(-6400, min(6400, int(tr.mixer_pan)))
                mixer_overrides[(194, ins, 0)] = _normalize_stereo_sep(tr.stereo_sep)
                if tr.fx_slots:
                    mixer_fx_map[ins] = {}
                    for s_idx, fx in enumerate(tr.fx_slots[:10]):
                        mixer_fx_map[ins][s_idx] = load_fst_plugin(fx.fst_rel)
                        mixer_overrides[(1, ins, s_idx)] = max(0, min(12800, int(fx.mix)))

            pl_clips = bytearray()
            for idx, _tr in enumerate(cue.tracks):
                pl_clips.extend(_pack_pl_pattern_clip(0, idx + 1, total_fl_ticks, idx, idx + 1))

            ins_idx = -1
            for eid, val in base_evs[arr_start:]:
                if eid == 233:
                    new_evs.append((233, bytes(pl_clips)))
                elif eid == 236:
                    ins_idx += 1
                    if ins_idx in insert_meta:
                        iname, icolor = insert_meta[ins_idx]
                        new_evs.append((149, icolor))
                        new_evs.append((204, _utf16(iname)))
                    new_evs.append((eid, val))
                elif eid == 98 and ins_idx in mixer_fx_map and val in mixer_fx_map[ins_idx]:
                    pname, wrap, pdata = mixer_fx_map[ins_idx][val]
                    w = bytearray(wrap[:52].ljust(52, b"\x00"))
                    struct.pack_into("<II", w, 0, ins_idx, val)
                    new_evs.append((201, _utf16(pname)))
                    new_evs.append((212, bytes(w)))
                    new_evs.append((155, 0))
                    new_evs.append((128, 5656904))
                    new_evs.append((41, 0))
                    new_evs.append((213, pdata))
                    new_evs.append((98, val))
                elif eid == 225:
                    new_evs.append((225, _patch_mixer_params(val, mixer_overrides)))
                else:
                    new_evs.append((eid, val))

            _write_flp(flp_path, fmt, len(cue.tracks), ppq, new_evs)
            flp_created = True
        except FileNotFoundError:
            flp_created = False

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(mid_path, arcname="score.mid")
        if flp_created and flp_path.exists():
            zf.write(flp_path, arcname="project.flp")
        for fp in sorted(presets_dir.glob("*.*")):
            zf.write(fp, arcname=f"presets/{fp.name}")

    return {
        "flp": flp_path if flp_created else None,
        "flp_available": flp_created,
        "mid": mid_path,
        "presets_dir": presets_dir,
        "presets_zip": zip_path,
    }


def render_flp_to_audio(flp_path: Path, out_dir: Path, timeout_sec: int = 180) -> Dict[str, Path]:
    """Render .flp natively via FL Studio 21 FL64.exe (/R /Ewav,mp3)."""
    if not FL_EXE.exists():
        raise FileNotFoundError(f"FL Studio 21 executable not found at {FL_EXE}")

    out_dir.mkdir(parents=True, exist_ok=True)
    stem = flp_path.stem
    raw_wav = out_dir / f"{stem}.wav"
    raw_mp3 = out_dir / f"{stem}.mp3"
    for p in (raw_wav, raw_mp3):
        if p.exists():
            p.unlink()

    cmd = [str(FL_EXE), "/R", "/Ewav,mp3", f"/O{out_dir}", str(flp_path)]
    with _lock_fl_renderer(timeout_sec):
        res = subprocess.run(cmd, timeout=timeout_sec, capture_output=True, text=True)

    if not raw_wav.exists() or raw_wav.stat().st_size < 1000:
        raise RuntimeError(
            f"FL64.exe failed to render {flp_path.name} (rc={res.returncode}): {res.stderr[:400]}"
        )

    return {"raw_wav": raw_wav, "raw_mp3": raw_mp3}


def sync_and_mux_media(
    raw_wav: Path,
    video_segment_mp4: Optional[Path],
    target_duration_sec: float,
    out_dir: Path,
    micro_freezes: Optional[List[Dict[str, float]]] = None,
    *,
    has_source_audio: bool = False,
    speech_segments: Optional[List[Dict[str, float]]] = None,
    last_hitpoint_sec: float | None = None,
    is_loop: bool = False,
    already_mastered: bool = False,
) -> Dict[str, Path]:
    """Trim rendered WAV to exact video segment duration with clean fade-out, export MP3, and mux MP4."""
    ffmpeg = get_ffmpeg_exe()
    out_dir.mkdir(parents=True, exist_ok=True)

    synced_wav = out_dir / "soundtrack_synced.wav"
    synced_mp3 = out_dir / "soundtrack_synced.mp3"
    dur = float(target_duration_sec)
    if dur <= 0:
        raise ValueError("Soundtrack duration must be positive")
    af = f"apad,atrim=duration={dur:.3f},asetpts=PTS-STARTPTS"
    r_wav = subprocess.run(
        [ffmpeg, "-y", "-i", str(raw_wav), "-af", af, "-c:a", "pcm_s16le", str(synced_wav)],
        capture_output=True, text=True, timeout=60,
    )
    if r_wav.returncode != 0 or not synced_wav.exists():
        raise RuntimeError(f"FFmpeg WAV trim failed: {r_wav.stderr[:400]}")

    import numpy as np
    import soundfile as sf
    from scipy.signal import butter, sosfiltfilt

    y_sync, sr_sync = sf.read(str(synced_wav), always_2d=True)
    y_sync = y_sync.astype(np.float64)

    if len(y_sync) > 64:
        y_sync = y_sync - np.mean(y_sync, axis=0, keepdims=True)
        sos_hp = butter(2, 26.0 / (0.5 * sr_sync), btype="highpass", output="sos")
        y_sync = sosfiltfilt(sos_hp, y_sync, axis=0)

    if y_sync.shape[1] == 2 and len(y_sync) > 64:
        sos_lp = butter(2, 105.0 / (0.5 * sr_sync), btype="lowpass", output="sos")
        low_band = sosfiltfilt(sos_lp, y_sync, axis=0)
        high_band = y_sync - low_band
        low_mono = np.mean(low_band, axis=1, keepdims=True)
        y_sync = high_band + np.repeat(low_mono, 2, axis=1)

    if not already_mastered and len(y_sync) > 128:
        sos_sub_body = butter(1, 90.0 / (0.5 * sr_sync), btype="lowpass", output="sos")
        sos_air = butter(1, 4200.0 / (0.5 * sr_sync), btype="highpass", output="sos")
        sub_body = sosfiltfilt(sos_sub_body, y_sync, axis=0)
        air_band = sosfiltfilt(sos_air, y_sync, axis=0)
        y_sync = y_sync + 0.28 * sub_body + 0.42 * air_band

    needs_limiter = False
    if len(y_sync):
        cur_rms = float(np.sqrt(np.mean(y_sync ** 2)))
        cur_peak = float(np.max(np.abs(y_sync)))
        if cur_rms > 1e-5 and cur_peak > 1e-5:
            gain = min(16.0, 0.175 / cur_rms, 0.89 * 10 ** (4.5 / 20) / cur_peak)
            y_sync *= gain
            needs_limiter = cur_peak * gain > 0.89

        if not is_loop:
            fade_in = min(len(y_sync), round(0.020 * sr_sync))
            fade_seconds = min(0.32, dur * 0.06)
            if last_hitpoint_sec is not None:
                fade_seconds = min(fade_seconds, max(0.035, (dur - last_hitpoint_sec) * 0.50))
            fade_out = min(len(y_sync), round(fade_seconds * sr_sync))
            if fade_in > 1:
                y_sync[:fade_in] *= np.sin(np.linspace(0.0, np.pi / 2, fade_in))[:, None] ** 2
            if fade_out > 1:
                y_sync[-fade_out:] *= np.cos(np.linspace(0.0, np.pi / 2, fade_out))[:, None] ** 2
        sf.write(str(synced_wav), y_sync, sr_sync, subtype="PCM_24")

    if needs_limiter:
        limited_wav = synced_wav.with_suffix(".limited.wav")
        limiter = subprocess.run(
            [ffmpeg, "-y", "-i", str(synced_wav), "-af",
             "acompressor=threshold=-16dB:ratio=2.2:attack=18:release=140:makeup=1.0,"
             "alimiter=limit=0.89:attack=5:release=70:level=false:latency=true",
             "-c:a", "pcm_s24le", str(limited_wav)],
            capture_output=True, text=True, timeout=60,
        )
        if limiter.returncode != 0:
            raise RuntimeError(f"FFmpeg limiter failed: {limiter.stderr[:400]}")
        limited_wav.replace(synced_wav)

    r_mp3 = subprocess.run(
        [ffmpeg, "-y", "-i", str(synced_wav), "-c:a", "libmp3lame", "-b:a", "320k", str(synced_mp3)],
        capture_output=True, text=True, timeout=60,
    )
    if r_mp3.returncode != 0 or not synced_mp3.exists():
        raise RuntimeError(f"FFmpeg MP3 encode failed: {r_mp3.stderr[:400]}")

    result: Dict[str, Path] = {"synced_wav": synced_wav, "synced_mp3": synced_mp3}

    if video_segment_mp4 and video_segment_mp4.exists():
        scored_mp4 = out_dir / "scored_video.mp4"
        audio_map = ["-map", "1:a:0"]
        if has_source_audio:
            windows = [
                f"clip(min((t-({s['start_sec'] - 0.15:.3f}))/0.15,({s['end_sec'] + 0.28:.3f}-t)/0.28),0,1)"
                for s in speech_segments or []
            ]
            duck = f"-0.26*clip({'+'.join(windows)},0,1)" if windows else ""
            audio_map = [
                "-filter_complex",
                f"[1:a]volume='0.52{duck}':eval=frame[score];"
                "[0:a]volume=0.76[original];"
                "[score][original]amix=inputs=2:duration=first:normalize=0,"
                "alimiter=limit=0.94:level=false:latency=true[mix]",
                "-map", "[mix]",
            ]
        r_mux = subprocess.run(
            [
                ffmpeg, "-y", "-i", str(video_segment_mp4), "-i", str(synced_wav),
                "-map", "0:v:0", *audio_map, "-c:v", "copy", "-c:a", "aac", "-b:a", "256k",
                "-movflags", "+faststart", str(scored_mp4),
            ],
            capture_output=True, text=True, timeout=90,
        )
        if r_mux.returncode != 0 or not scored_mp4.exists():
            raise RuntimeError(f"FFmpeg video mux failed: {r_mux.stderr[:400]}")
        result["scored_mp4"] = scored_mp4

    return result
