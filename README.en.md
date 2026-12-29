<p align="center">
  <a href="README.md"><strong>🇷🇺 Русский</strong></a> &nbsp;|&nbsp; <strong>🇬🇧 English</strong>
</p>

<p align="center">
  <a href="#-demo">
    <img src="CineScore-film-cover.png" alt="CineScore AI — Click to watch the demo" width="100%" />
  </a>
</p>

<h1 align="center">CineScore AI</h1>

<p align="center">
  <strong>A local web studio for automatically composing organic, cinematic soundtracks to video</strong><br/>
  Film scenes · Trailers · Gameplay · Export video, MP3/WAV, and an editable FL Studio project
</p>

<p align="center">
  <a href="#-demo">
    <img src="https://img.shields.io/badge/▶_Watch_Demo-CineScore--film.mp4-7C3AED?style=for-the-badge" alt="Watch Demo" />
  </a>
  &nbsp;
  <a href="https://marozby.top/">
    <img src="https://img.shields.io/badge/Website-marozby.top-0EA5E9?style=for-the-badge" alt="Website marozby.top" />
  </a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Backend-FastAPI_%2B_SSE-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/Audio-Multi--Sampled_Acoustic-7C3AED?style=flat-square" alt="Multi-Sampled Acoustic" />
  <img src="https://img.shields.io/badge/DSP-Pedalboard-3B82F6?style=flat-square" alt="Pedalboard" />
  <img src="https://img.shields.io/badge/DAW-FL_Studio_%2F_MIDI_Type_1-F97316?style=flat-square" alt="FL Studio" />
  <img src="https://img.shields.io/badge/Analysis-4--Layer_Video_Pipeline-6366F1?style=flat-square" alt="4-Layer Pipeline" />
</p>

<p align="center">
  <a href="#-demo">Demo</a> ·
  <a href="#-how-the-pipeline-works">Pipeline</a> ·
  <a href="#-styles--composition">Styles</a> ·
  <a href="#-organic-audio-rendering">Audio Rendering</a> ·
  <a href="#-mixing-qa--critic">QA & Critic</a> ·
  <a href="#-web-ui--export">Export</a> ·
  <a href="#-quick-start">Quick Start</a> ·
  <a href="https://marozby.top/">Website</a>
</p>

---

> [!NOTE]
> **Open-source (MIT)** — FastAPI backend, vanilla web frontend, 4-layer video analyzer, organic composer, and renderer. **Works out of the box without FL Studio** (built-in standalone acoustic synth + `pedalboard` DSP + `MP4`/`WAV`/`MP3`/`MIDI Type 1` export). When FL Studio is installed locally, it automatically upgrades to FL multi-samples and editable `project.flp` export.

---

## 🎬 Demo

https://github.com/user-attachments/assets/1873ba38-7b65-4e83-9ce1-03122585e256

<p align="center">
  <a href="https://github.com/UserBanshi/cinescore-ai/raw/main/CineScore-film.mp4">
    <img src="https://img.shields.io/badge/Download_Full_HD-1080p_(17.4_MB)-1E293B?style=for-the-badge" alt="Download MP4" />
  </a>
</p>

---

## ⚙️ How the Pipeline Works

CineScore AI turns any video scene into a multi-track soundtrack synchronized with cuts, camera movement, pauses, and dialogue.

| Step | Stage | Output |
| :---: | :--- | :--- |
| **1** | **Scene Upload & Trimming** | Clip selection, frame filmstrip, lossless stream copy or fast trim |
| **2** | **4-Layer Video Analysis** | `Visual` · `Kinetic` · `Acoustic` · `Semantic` (with local fallback) |
| **3** | **Composition** | Cloud LLM script on a musical DSL or local `organic_composer` (6 styles) |
| **4** | **Organic Audio Rendering** | Auto: FL Studio multi-samples or built-in standalone acoustic synth + `pedalboard` DSP |
| **5** | **Mixing, QA & Critic** | Sync, dialogue ducking, LUFS / True Peak, charts, and review |
| **6** | **Export** | Final `MP4`, `WAV / MP3`, `FLP`, `MIDI Type 1`, `presets.zip` |

### 1. Scene Upload & Trimming (`video_utils.py`)
- Pick a clip from the built-in library or upload your own video.
- Interactive timeline with a **frame filmstrip**.
- Uses fast lossless copying (`-c copy`) for full MP4s and `libx264 veryfast` for trimmed clips.

### 2. 4-Layer Video Analysis (`backend/analyzers/`)

| Layer | What It Measures | How It Shapes the Music |
| :--- | :--- | :--- |
| **Layer 1 · Visual** | Color, temperature, contrast, and visual pressure curve | Sets key/mode, timbral color, and overall dramatic arc |
| **Layer 2 · Kinetic** | Optical flow, camera shake, cuts, and micro-freezes (`sudden_tension`) | Syncs hits, texture shifts, swells, and accents |
| **Layer 3 · Acoustic** | RMS energy, voice activity detection (VAD), and emotional pauses | Automatically thins out music under dialogue and leaves breathing room |
| **Layer 4 · Semantic** | Keyframe analysis via **NVIDIA NIM / OpenRouter** | Understands genre and scene context; falls back locally to layers 1–3 if APIs are unavailable |

---

## 🎼 Styles & Composition

Two composition modes are supported (`composer.py` / `organic_composer.py` / `score_plan.py`):

- **Cloud mode** — an LLM writes a safe Python script using a musical DSL supporting `strum_chord`, `CC11` (expression), `CC64` (sustain pedal), and `set_tremolo`.
- **Local organic composer** (`organic_composer.py`) — understands `director_note` **in both English and Russian**, building a three-act structure with silence, breathing space, and motif development.

### Available Presets

| Style | Character & Sound |
| :--- | :--- |
| `bass_to_strings_elegy` | Tense bass → austere strings → somber elegiac climax |
| `tlou_guitar_cello` | Chamber guitar in **6/8** + expressive cello (inspired by *The Last of Us* / *True Detective*) |
| `sicario_minimal_dread` | Deep silence, low contrabass drone, sparse pulses, and cold suspense |
| `noir_piano_rain` | Lonely dark piano, distant tremolo guitar, and restrained strings |
| `tense_pulse_percussion` | Live toms/rims and a muted ostinato bass and guitar pulse |
| `ambient_cinematic` | Wide bowed strings, distant choir breath, and spacious atmosphere |

---

## 🎹 Organic Audio Rendering

Defaults to **`CINESCORE_RENDERER=organic`** (`organic_renderer.py`):

- **Works without FL Studio (out of the box on Windows / Linux / macOS)** — when FL Studio is not installed, CineScore automatically uses its built-in standalone acoustic synthesizer (bass, guitars, piano, bowed strings, choir, drums, cinematic impacts) through the same `pedalboard` DSP chain, exporting `scored_video.mp4`, `WAV`/`MP3`, and `score.mid`.
- **With local FL Studio (optional)** — when `FL_STUDIO_DIR` is present, CineScore automatically upgrades to FL Studio's multi-sampled acoustic instruments and also exports an editable `project.flp` and `.fst` presets.

### FL Studio Multi-Sampled Acoustic Instruments (Optional)

| Group | Instruments |
| :--- | :--- |
| **Basses** | `Acoustic Bass`, `Ibanez` |
| **Guitars** | `Classical Acoustic`, `Piezo`, `Jazz`, `Strat Mute`, `Strat Tremelo` |
| **Keys** | `Close Grand` |
| **Orchestra & Choir** | `VRZ Strings Solo`, `Strings Section`, `Woodwind`, `Choir Ooh/Ahh` |
| **Drums** | `HQ Jazz Kit`, `Groove Bias` |

### Studio DSP Chain (`pedalboard`)
`EQ` → `Reverb` → `Delay` → `Chorus` → `Stereo Tremolo` → `subtle tape saturation` → `Compression` → `Limiter`

An alternative direct **`FL64.exe`** rendering mode is also available (`CINESCORE_RENDERER=fl_studio`).

---

## 🎚 Mixing, QA & Critic

- **Final mix (`flp_engine.py`)** — tight audio-to-video sync, optional blending with the original audio track, and automatic **dialogue ducking**.
- **Technical QA (`audio_qa.py`)** — **LUFS** and **True Peak** measurements, plus generated sync charts (`alignment_chart.png`) and spectrogram (`spectrogram.png`).
- **Independent critic (`critic.py`)** — objective take evaluation; if cloud models fail, a strict local checker steps in without inflating scores.

---

## 🖥 Web UI & Export

- **Stack**: `FastAPI` + `SSE` (real-time live pipeline logs) on the backend; vanilla `HTML / CSS / JS` on the frontend (dark theme, `Onest` + `IBM Plex Mono`).
- **Local URL**: `http://127.0.0.1:8765`.
- **Generation controls**: style/vibe (defaults to *By scene*), density, lead voice, BPM, `director_note`, original audio toggle, and seamless loop mode.
- **Custom cinema player**: frosted-glass control bar, scrubber, and synchronized **Generated / Mix / Original** switcher with independent music and original volume sliders.

### Exported Artifacts

| File | Description |
| :--- | :--- |
| `scored_video.mp4` | Final video with the synchronized soundtrack |
| `soundtrack_synced.wav` / `.mp3` | Mastered soundtrack (`MP3 320 kbps` and lossless `WAV`) |
| `project.flp` | Editable **FL Studio** project *(generated when FL Studio is installed locally)* |
| `score.mid` | MIDI **Type 1** with `CC11` / `CC64` automation and proper **6/8** time signature |
| `presets.zip` | Archive of instrument presets |
| `alignment_chart.png` | Chart showing music alignment with scene dynamics |
| `spectrogram.png` | Spectrogram of the final audio |

---

## 🚀 Quick Start

```bash
git clone https://github.com/UserBanshi/cinescore-ai.git
cd cinescore-ai
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements-server.txt
cp .env.example .env       # Windows: copy .env.example .env
uvicorn backend.app:app --host 127.0.0.1 --port 8765
```

Open `http://127.0.0.1:8765`. Add `OPENROUTER_API_KEY` (or `NVIDIA_API_KEYS`) in `.env` for cloud LLM analysis/composition, or set `CINESCORE_LOCAL_COMPOSER=1` to run completely locally without API keys.

> [!TIP]
> The studio server is designed for local use on `127.0.0.1`. If exposing it on a network, place it behind an authenticated reverse proxy and keep `ALLOW_RUNTIME_KEY_UPDATE=0`.

### Repository Structure

```text
├── backend/
│   ├── app.py               # FastAPI + SSE server
│   ├── config.py            # Model profiles and paths (FL Studio, .env)
│   ├── llm_client.py        # OpenRouter / NVIDIA NIM client
│   ├── supabase_store.py    # Optional Supabase persistence
│   ├── analyzers/           # 4-layer video analysis (Visual/Kinetic/Acoustic/Semantic)
│   ├── ai/                  # Orchestrator, composer, critic, and prompts
│   └── music/               # DSL, organic_composer, organic_renderer, flp_engine, audio_qa
├── frontend/                # Vanilla HTML / CSS / JS web studio
├── samples/                 # CC BY 3.0 sample clips (Sintel, Big Buck Bunny)
├── supabase/
│   └── schema.sql           # Optional Supabase table schema
├── tools/                   # Preset audit, benchmark suite, and smoke test
├── .env.example             # Environment variable template
├── LICENSE                  # MIT License
├── requirements.txt
└── requirements-server.txt
```

## 📄 License

Source code is licensed under the [MIT License](LICENSE). Sample clips in `samples/` are licensed under CC BY 3.0 (see [`samples/FILM_SOURCES.md`](samples/FILM_SOURCES.md) for attribution).

---

<p align="center">
  <sub>CineScore AI · <a href="https://marozby.top/">marozby.top</a></sub>
</p>
