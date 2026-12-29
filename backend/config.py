"""CineScore AI — OpenRouter-First Configuration & Model Profiles."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict

BASE_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = BASE_DIR / "backend"
FRONTEND_DIR = BASE_DIR / "frontend"
SAMPLES_DIR = BASE_DIR / "samples"
RUNS_DIR = BASE_DIR / "runs"
UPLOADS_DIR = RUNS_DIR / "_uploads"
ENV_PATH = BASE_DIR / ".env"

for _d in (SAMPLES_DIR, RUNS_DIR, UPLOADS_DIR):
    _d.mkdir(parents=True, exist_ok=True)


def _load_dotenv(env_path: Path) -> None:
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        key = k.strip()
        if key not in os.environ:
            os.environ[key] = v.strip()


_load_dotenv(ENV_PATH)

SUPABASE_URL: str = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
SUPABASE_SERVICE_ROLE_KEY: str = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
SERVE_FRONTEND: bool = os.environ.get("SERVE_FRONTEND", "1").strip() == "1"
ALLOW_RUNTIME_KEY_UPDATE: bool = os.environ.get("ALLOW_RUNTIME_KEY_UPDATE", "0").strip() == "1"
MAX_UPLOAD_MB: int = max(1, int(os.environ.get("MAX_UPLOAD_MB", "250") or "250"))
ALLOWED_ORIGINS: list[str] = [
    o.strip()
    for o in os.environ.get("ALLOWED_ORIGINS", "http://127.0.0.1:8765,http://localhost:8765").split(",")
    if o.strip()
]

OPENROUTER_API_KEY: str = os.environ.get("OPENROUTER_API_KEY", "").strip()
OPENROUTER_BASE_URL: str = os.environ.get(
    "OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"
).rstrip("/")
NVIDIA_BASE_URL: str = os.environ.get(
    "NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1"
).rstrip("/")
NVIDIA_API_KEYS: list[str] = [
    k.strip()
    for k in os.environ.get("NVIDIA_API_KEYS", os.environ.get("NVIDIA_API_KEY", "")).split(",")
    if k.strip()
]
MODEL_PROFILE: str = os.environ.get("MODEL_PROFILE", "openrouter_free").strip()

MODEL_PROFILES: Dict[str, Dict[str, Any]] = {
    "openrouter_pro": {
        "label": "Pro Mix (Best Quality ~$0.02/track)",
        "description": "Cross-family independence: Gemini Vision/Judge + DeepSeek Composer + Qwen Coder + Voxtral Ear",
        "roles": {
            "director_vision": ["google/gemini-2.5-flash", "mistralai/pixtral-large-2502"],
            "composer": ["deepseek/deepseek-v3.2", "google/gemini-2.5-flash"],
            "code_repair": ["qwen/qwen3-coder-next", "mistralai/codestral-2508"],
            "audio_critic": ["mistralai/voxtral-small-24b-2507", "google/gemini-2.5-flash"],
            "judge_critic": ["google/gemini-2.5-flash", "mistralai/pixtral-large-2502"],
        },
    },
    "openrouter_mistral": {
        "label": "Pure Mistral Stack",
        "description": "Mistral Medium 3.5 + Codestral + Voxtral Small 24B + Pixtral Large via OpenRouter",
        "roles": {
            "director_vision": ["mistralai/mistral-medium-3-5", "mistralai/pixtral-large-2502"],
            "composer": ["mistralai/mistral-medium-3-5", "mistralai/pixtral-large-2502"],
            "code_repair": ["mistralai/codestral-2508", "qwen/qwen3-coder-next"],
            "audio_critic": ["mistralai/voxtral-small-24b-2507", "google/gemini-2.5-flash"],
            "judge_critic": ["mistralai/pixtral-large-2502", "mistralai/mistral-medium-3-5"],
        },
    },
    "nvidia_nim": {
        "label": "NVIDIA NIM Studio (3 Keys Rotated)",
        "description": "Direct NVIDIA NIM: Nemotron 3 Ultra 550B Composer + Super VL 120B Vision/Judge + Lightning 30B Repair + Nano Omni 30B Critic",
        "roles": {
            "director_vision": ["nvidia/nemotron-3.5-super-vl-120b-a12b", "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"],
            "score_plan": ["nvidia/nemotron-3-ultra-550b-a55b", "nvidia/nemotron-3.5-super-vl-120b-a12b"],
            "composer": ["nvidia/nemotron-3-ultra-550b-a55b", "nvidia/nemotron-3.5-super-vl-120b-a12b"],
            "code_repair": ["nvidia/nemotron-3.5-lightning-30b-a3b", "nvidia/nemotron-3-ultra-550b-a55b"],
            "audio_critic": ["nvidia/nemotron-3-nano-omni-30b-a3b-reasoning", "nvidia/nemotron-3.5-super-vl-120b-a12b"],
            "judge_critic": ["nvidia/nemotron-3.5-super-vl-120b-a12b", "nvidia/nemotron-3-ultra-550b-a55b"],
        },
    },
    "openrouter_free": {
        "label": "Free Tier ($0.00)",
        "description": "Free OpenRouter scene analysis and score plan, with local FL Studio rendering and checks",
        "roles": {
            "director_vision": ["nvidia/nemotron-3.5-super-vl:free", "google/gemma-4-31b-it:free"],
            "score_plan": ["nvidia/nemotron-3.5-super-vl:free", "google/gemma-4-31b-it:free"],
            "composer": ["nvidia/nemotron-3.5-super-vl:free", "nvidia/nemotron-3.5-lightning:free", "google/gemma-4-31b-it:free"],
            "code_repair": ["nvidia/nemotron-3.5-lightning:free", "nvidia/nemotron-3.5-super-vl:free"],
            "audio_critic": ["nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"],
            "judge_critic": ["google/gemma-4-31b-it:free", "nvidia/nemotron-3.5-super-vl:free"],
        },
    },
}


def get_profile_roles(profile_name: str | None = None) -> Dict[str, list[str]]:
    name = (profile_name or MODEL_PROFILE or "openrouter_pro").strip()
    if name not in MODEL_PROFILES:
        name = "openrouter_pro"
    return MODEL_PROFILES[name]["roles"]


def _upsert_env_file(env_path: Path, updates: Dict[str, str]) -> None:
    existing_lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    remaining = dict(updates)
    out_lines = []
    for raw in existing_lines:
        stripped = raw.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if key in remaining:
                out_lines.append(f"{key}={remaining.pop(key)}")
                continue
        out_lines.append(raw)
    for key, val in remaining.items():
        out_lines.append(f"{key}={val}")
    env_path.write_text("\n".join(out_lines) + "\n", encoding="utf-8")


def save_runtime_config(api_key: str | None = None, profile: str | None = None) -> Dict[str, Any]:
    global OPENROUTER_API_KEY, MODEL_PROFILE
    updates: Dict[str, str] = {}
    if api_key is not None and ALLOW_RUNTIME_KEY_UPDATE:
        OPENROUTER_API_KEY = api_key.strip()
        os.environ["OPENROUTER_API_KEY"] = OPENROUTER_API_KEY
        updates["OPENROUTER_API_KEY"] = OPENROUTER_API_KEY
    if profile is not None and profile.strip() in MODEL_PROFILES:
        MODEL_PROFILE = profile.strip()
        os.environ["MODEL_PROFILE"] = MODEL_PROFILE
        updates["MODEL_PROFILE"] = MODEL_PROFILE

    if updates:
        _upsert_env_file(ENV_PATH, updates)
        try:
            os.chmod(ENV_PATH, 0o600)
        except OSError:
            pass
    return get_public_config()


def get_public_config() -> Dict[str, Any]:
    is_nvidia = MODEL_PROFILE == "nvidia_nim"
    key = (NVIDIA_API_KEYS[0] if NVIDIA_API_KEYS else "") if is_nvidia else OPENROUTER_API_KEY
    local_only = os.environ.get("CINESCORE_LOCAL_COMPOSER", "0").strip() == "1"
    return {
        "has_api_key": bool(key),
        "local_composer_only": local_only,
        "keys_managed_by_server": not ALLOW_RUNTIME_KEY_UPDATE,
        "model_profile": MODEL_PROFILE,
        "profiles": {
            k: {
                "label": v["label"],
                "description": v["description"],
                "roles": {r: models[0] for r, models in v["roles"].items()},
            }
            for k, v in MODEL_PROFILES.items()
        },
    }


FL_DIR: Path = Path(os.environ.get("FL_STUDIO_DIR", r"C:\Program Files\Image-Line\FL Studio 2024"))
FL_EXE: Path = FL_DIR / "FL64.exe"
FL_EMPTY_FLP: Path = FL_DIR / "Data" / "Templates" / "Minimal" / "Empty" / "Empty.flp"
FL_PATCHES_DIR: Path = FL_DIR / "Data" / "Patches"


def get_ffmpeg_exe() -> str:
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()
