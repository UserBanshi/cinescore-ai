"""Backward-compatible re-export for OpenRouter-backed LLM client."""
from .llm_client import (
    OpenRouterClient,
    UsageTracker,
    encode_file_b64,
    extract_python_code,
    extract_text_and_thinking,
    parse_json_relaxed,
)

MistralClient = OpenRouterClient

__all__ = [
    "OpenRouterClient",
    "MistralClient",
    "UsageTracker",
    "encode_file_b64",
    "extract_python_code",
    "extract_text_and_thinking",
    "parse_json_relaxed",
]
