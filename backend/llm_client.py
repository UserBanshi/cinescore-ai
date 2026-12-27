"""Unified OpenRouter LLM Client: Text, Reasoning, Vision, and Audio (input_audio) with fallback chains."""
from __future__ import annotations

import base64
import json
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import httpx

from . import config


class OpenRouterDailyLimitError(RuntimeError):
    """The account's free quota is exhausted across model fallbacks."""


class OpenRouterRequestBudgetError(RuntimeError):
    """This scoring job has used its allowed OpenRouter requests."""


def extract_text_and_thinking(message: Dict[str, Any]) -> Tuple[str, str]:
    """Handle plain string content, reasoning block arrays (Magistral), and OpenRouter reasoning fields."""
    content = message.get("content")
    reasoning_parts: List[str] = []

    for rfield in ("reasoning", "reasoning_content"):
        rval = message.get(rfield)
        if isinstance(rval, str) and rval.strip():
            reasoning_parts.append(rval.strip())

    text_parts: List[str] = []
    if isinstance(content, str):
        text_parts.append(content)
    elif isinstance(content, list):
        for block in content:
            if not isinstance(block, dict):
                text_parts.append(str(block))
                continue
            btype = block.get("type")
            if btype == "text":
                text_parts.append(block.get("text", ""))
            elif btype == "thinking":
                inner = block.get("thinking", [])
                if isinstance(inner, str):
                    reasoning_parts.append(inner)
                elif isinstance(inner, list):
                    for sub in inner:
                        if isinstance(sub, dict) and sub.get("type") == "text":
                            reasoning_parts.append(sub.get("text", ""))
                        elif isinstance(sub, str):
                            reasoning_parts.append(sub)
    elif content is not None:
        text_parts.append(str(content))

    return "\n".join(p for p in text_parts if p).strip(), "\n".join(p for p in reasoning_parts if p).strip()


def parse_json_relaxed(raw_text: str) -> Dict[str, Any]:
    """Extract a JSON object from raw model output, handling fences and prose wrappers."""
    text = (raw_text or "").strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, flags=re.IGNORECASE)
    if fence_match:
        candidate = fence_match.group(1).strip()
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            text = candidate

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    start = text.find("{")
    if start != -1:
        depth = 0
        in_str = False
        esc = False
        for i in range(start, len(text)):
            ch = text[i]
            if esc:
                esc = False
                continue
            if ch == "\\" and in_str:
                esc = True
                continue
            if ch == '"':
                in_str = not in_str
                continue
            if not in_str:
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        return json.loads(text[start : i + 1])

    raise ValueError(f"Could not parse JSON from model response:\n{raw_text[:800]}")


def extract_python_code(raw_text: str) -> str:
    """Extract Python source code from markdown fences or raw code output."""
    text = (raw_text or "").strip()
    blocks = re.findall(r"```(?:python|py)?\s*([\s\S]*?)```", text, flags=re.IGNORECASE)
    for block in blocks:
        if re.search(r"^\s*def compose\s*\(", block, flags=re.MULTILINE):
            return block.strip()
    idx = text.find("def compose")
    if idx != -1:
        return text[idx:].strip()
    return text


def encode_file_b64(path: Union[str, Path]) -> str:
    return base64.b64encode(Path(path).read_bytes()).decode("ascii")


@dataclass
class UsageTracker:
    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    total_cost_usd: float = 0.0
    by_role: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def record(self, role: str, model: str, usage: Dict[str, Any]) -> None:
        pt = int(usage.get("prompt_tokens") or 0)
        ct = int(usage.get("completion_tokens") or 0)
        tt = int(usage.get("total_tokens") or (pt + ct))
        cost = float(usage.get("cost") or 0.0)
        with self._lock:
            self.calls += 1
            self.prompt_tokens += pt
            self.completion_tokens += ct
            self.total_tokens += tt
            self.total_cost_usd += cost
            self.by_role.setdefault(role, {"model": model, "calls": 0, "tokens": 0, "cost_usd": 0.0})
            self.by_role[role]["model"] = model
            self.by_role[role]["calls"] += 1
            self.by_role[role]["tokens"] += tt
            self.by_role[role]["cost_usd"] += cost

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "calls": self.calls,
                "prompt_tokens": self.prompt_tokens,
                "completion_tokens": self.completion_tokens,
                "total_tokens": self.total_tokens,
                "total_cost_usd": round(self.total_cost_usd, 6),
                "by_role": dict(self.by_role),
            }


class OpenRouterClient:
    """Thread-safe OpenRouter API client supporting model fallback chains and multimodal inputs."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        profile: Optional[str] = None,
        base_url: Optional[str] = None,
        timeout_sec: float = 95.0,
        max_retries: int = 2,
        request_budget: Optional[int] = None,
    ):
        self._explicit_api_key = api_key
        self._explicit_profile = profile
        self.base_url = (base_url or config.OPENROUTER_BASE_URL).rstrip("/")
        self.timeout_sec = timeout_sec
        self.max_retries = max_retries
        self.request_budget = request_budget
        self.request_attempts = 0
        self._request_lock = threading.Lock()
        self._key_idx = 0
        self.usage = UsageTracker()

    @property
    def is_nvidia(self) -> bool:
        return self.profile == "nvidia_nim"

    @property
    def api_key(self) -> str:
        if self._explicit_api_key:
            return self._explicit_api_key.strip()
        if self.is_nvidia:
            keys = config.NVIDIA_API_KEYS
            if not keys:
                return ""
            with self._request_lock:
                key = keys[self._key_idx % len(keys)]
                self._key_idx += 1
            return key
        return (config.OPENROUTER_API_KEY or "").strip()

    @property
    def effective_base_url(self) -> str:
        if self.is_nvidia:
            return config.NVIDIA_BASE_URL
        return self.base_url

    @property
    def profile(self) -> str:
        return (self._explicit_profile or config.MODEL_PROFILE or "openrouter_pro").strip()

    def models_for_role(self, role: str) -> List[str]:
        roles = config.get_profile_roles(self.profile)
        if self.profile == "openrouter_free":
            return list(roles[role])
        return list(roles.get(role, ["google/gemini-2.5-flash"]))

    def _post_chat(
        self,
        model: str,
        messages: List[Dict[str, Any]],
        temperature: float,
        max_tokens: int,
        json_mode: bool = False,
        response_format: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        if self.profile == "openrouter_free" and not model.endswith(":free"):
            raise ValueError(f"Model {model} is outside the free profile")
        key = self.api_key
        if not key:
            raise RuntimeError(
                "OPENROUTER_API_KEY is not configured. Set it in .env or via the Web UI Settings drawer."
            )

        headers = {
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        }
        if not self.is_nvidia:
            headers["HTTP-Referer"] = "http://localhost:8765"
            headers["X-Title"] = "CineScore AI"
        payload: Dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if not self.is_nvidia:
            if ":free" in model and ("nemotron" in model or "gemma-4" in model):
                payload["reasoning"] = {"max_tokens": min(1600, max(512, max_tokens // 4))}
            if response_format is not None:
                payload["response_format"] = response_format
                payload["provider"] = {"require_parameters": True}
            elif json_mode and ":free" not in model:
                payload["response_format"] = {"type": "json_object"}
        else:
            payload["max_tokens"] = max(max_tokens, 4096)

        last_err: Optional[Exception] = None
        for attempt in range(max(self.max_retries, len(config.NVIDIA_API_KEYS) if self.is_nvidia else self.max_retries)):
            if attempt > 0 and self.is_nvidia and not self._explicit_api_key and len(config.NVIDIA_API_KEYS) > 1:
                headers["Authorization"] = f"Bearer {self.api_key}"
            try:
                with self._request_lock:
                    if self.request_budget is not None and self.request_attempts >= self.request_budget:
                        raise OpenRouterRequestBudgetError(f"OpenRouter job budget of {self.request_budget} requests exhausted")
                    self.request_attempts += 1
                with httpx.Client(timeout=self.timeout_sec) as client:
                    resp = client.post(
                        f"{self.effective_base_url}/chat/completions",
                        headers=headers,
                        json=payload,
                    )
                if resp.status_code == 200:
                    data = resp.json()
                    if "error" in data and not data.get("choices"):
                        err = data["error"]
                        raise RuntimeError(f"OpenRouter returned error payload: {err}")
                    return data
                if resp.status_code == 429 and any(
                    marker in resp.text for marker in ("openrouter_free_tier_daily", "free-models-per-day")
                ):
                    raise OpenRouterDailyLimitError("OpenRouter daily quota for free models exhausted (HTTP 429).")
                if resp.status_code in (429, 500, 502, 503, 504):
                    last_err = RuntimeError(f"HTTP {resp.status_code}: {resp.text[:400]}")
                    if attempt + 1 < self.max_retries:
                        time.sleep(min(18.0, 1.8 * (2 ** attempt)))
                    continue
                if resp.status_code == 400 and response_format is None and "response_format" in payload:
                    payload.pop("response_format", None)
                    last_err = RuntimeError(f"HTTP 400: {resp.text[:300]}")
                    continue
                provider = "NVIDIA NIM" if "nvidia.com" in self.base_url else "OpenRouter"
                raise RuntimeError(f"{provider} error {resp.status_code} ({model}): {resp.text[:600]}")
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_err = exc
                if attempt + 1 < self.max_retries:
                    time.sleep(min(18.0, 1.8 * (2 ** attempt)))

        provider = "NVIDIA NIM" if "nvidia.com" in self.base_url else "OpenRouter"
        raise RuntimeError(f"{provider} call failed for {model}: {last_err}")

    def _call_with_fallback(
        self,
        role: str,
        messages: List[Dict[str, Any]],
        temperature: float = 0.35,
        max_tokens: int = 8192,
        json_mode: bool = False,
        model_override: Optional[str] = None,
        response_format: Optional[Dict[str, Any]] = None,
    ) -> Tuple[str, str, str, Dict[str, Any]]:
        candidates = [model_override] if model_override else self.models_for_role(role)
        errors: List[str] = []
        for model in candidates:
            try:
                raw = self._post_chat(
                    model=model,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    json_mode=json_mode,
                    response_format=response_format,
                )
                usage = raw.get("usage", {}) or {}
                choice = raw["choices"][0]
                if self.profile == "openrouter_free":
                    self.usage.record(role, model, usage)
                    if choice.get("finish_reason") == "length":
                        raise RuntimeError(f"Truncated final content from {model}")
                msg = choice["message"]
                text, thinking = extract_text_and_thinking(msg)
                if not text.strip():
                    raise RuntimeError(
                        f"Empty final content from {model} (reasoning_len={len(thinking)}). Try higher max_tokens or fallback."
                    )
                if self.profile != "openrouter_free":
                    self.usage.record(role, model, usage)
                return text, thinking, model, usage
            except (OpenRouterDailyLimitError, OpenRouterRequestBudgetError):
                raise
            except Exception as exc:
                errors.append(f"{model}: {exc}")
                if "401" in str(exc) or "402" in str(exc):
                    raise
        raise RuntimeError(f"All models failed for role '{role}': " + " | ".join(errors))

    def chat_text(
        self,
        role: str,
        prompt: str,
        system: Optional[str] = None,
        temperature: float = 0.35,
        max_tokens: int = 8192,
        json_mode: bool = False,
        model_override: Optional[str] = None,
        response_format: Optional[Dict[str, Any]] = None,
    ) -> Tuple[str, str, str, Dict[str, Any]]:
        messages: List[Dict[str, Any]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        return self._call_with_fallback(
            role=role,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            json_mode=json_mode,
            model_override=model_override,
            response_format=response_format,
        )

    def chat_vision(
        self,
        role: str,
        image_paths: List[Union[str, Path]],
        prompt: str,
        system: Optional[str] = None,
        temperature: float = 0.25,
        max_tokens: int = 4096,
        json_mode: bool = True,
        model_override: Optional[str] = None,
    ) -> Tuple[str, str, str, Dict[str, Any]]:
        blocks: List[Dict[str, Any]] = []
        for p in image_paths:
            ext = Path(p).suffix.lower().lstrip(".")
            mime = "image/png" if ext == "png" else "image/jpeg"
            b64 = encode_file_b64(p)
            blocks.append({
                "type": "image_url",
                "image_url": {"url": f"data:{mime};base64,{b64}"},
            })
        blocks.append({"type": "text", "text": prompt})

        messages: List[Dict[str, Any]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": blocks})

        return self._call_with_fallback(
            role=role,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            json_mode=json_mode,
            model_override=model_override,
        )

    def chat_audio(
        self,
        role: str,
        audio_path: Union[str, Path],
        prompt: str,
        system: Optional[str] = None,
        temperature: float = 0.2,
        max_tokens: int = 2048,
        json_mode: bool = True,
        model_override: Optional[str] = None,
    ) -> Tuple[str, str, str, Dict[str, Any]]:
        p = Path(audio_path)
        ext = p.suffix.lower().lstrip(".")
        fmt = ext if ext in ("mp3", "wav", "ogg", "flac", "m4a") else "mp3"
        b64 = encode_file_b64(p)
        blocks: List[Dict[str, Any]] = [
            {"type": "text", "text": prompt},
            {
                "type": "input_audio",
                "input_audio": {"data": b64, "format": fmt},
            },
        ]
        messages: List[Dict[str, Any]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": blocks})

        return self._call_with_fallback(
            role=role,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            json_mode=json_mode,
            model_override=model_override,
        )
