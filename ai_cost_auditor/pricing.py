from __future__ import annotations

import json
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

_LITELLM_URL = (
    "https://raw.githubusercontent.com/BerriAI/litellm/main/"
    "model_prices_and_context_window.json"
)
_CACHE_FILE = Path.home() / ".ai_cost_auditor" / "pricing_cache.json"
_CACHE_TTL = 86_400  # 24 hours

# Provider name mapping from LiteLLM's litellm_provider field
_PROVIDER_MAP = {
    "anthropic": "anthropic",
    "openai": "openai",
    "azure": "openai",
    "vertex_ai": "google",
    "gemini": "google",
    "mistral": "mistral",
    "cohere_chat": "cohere",
    "cohere": "cohere",
}


@dataclass
class ModelPricing:
    input_per_million: float
    output_per_million: float
    provider: str
    context_window: int = 128_000


# Hardcoded fallback — used when network is unavailable
_FALLBACK_PRICING: dict[str, ModelPricing] = {
    # Anthropic Claude 4.x
    "claude-opus-4-7": ModelPricing(15.0, 75.0, "anthropic", 200_000),
    "claude-sonnet-4-6": ModelPricing(3.0, 15.0, "anthropic", 200_000),
    "claude-haiku-4-5": ModelPricing(0.80, 4.0, "anthropic", 200_000),
    # Anthropic Claude 3.x
    "claude-3-5-sonnet-20241022": ModelPricing(3.0, 15.0, "anthropic", 200_000),
    "claude-3-5-haiku-20241022": ModelPricing(0.80, 4.0, "anthropic", 200_000),
    "claude-3-opus-20240229": ModelPricing(15.0, 75.0, "anthropic", 200_000),
    "claude-3-sonnet-20240229": ModelPricing(3.0, 15.0, "anthropic", 200_000),
    "claude-3-haiku-20240307": ModelPricing(0.25, 1.25, "anthropic", 200_000),
    # OpenAI GPT-4o family
    "gpt-4o": ModelPricing(2.50, 10.0, "openai", 128_000),
    "gpt-4o-mini": ModelPricing(0.15, 0.60, "openai", 128_000),
    "gpt-4-turbo": ModelPricing(10.0, 30.0, "openai", 128_000),
    "gpt-4": ModelPricing(30.0, 60.0, "openai", 8_192),
    "gpt-3.5-turbo": ModelPricing(0.50, 1.50, "openai", 16_385),
    # OpenAI o-series
    "o1": ModelPricing(15.0, 60.0, "openai", 200_000),
    "o1-mini": ModelPricing(3.0, 12.0, "openai", 128_000),
    "o3-mini": ModelPricing(1.10, 4.40, "openai", 200_000),
    "o3": ModelPricing(10.0, 40.0, "openai", 200_000),
    # Google Gemini
    "gemini-1.5-pro": ModelPricing(1.25, 5.0, "google", 1_000_000),
    "gemini-1.5-flash": ModelPricing(0.075, 0.30, "google", 1_000_000),
    "gemini-2.0-flash": ModelPricing(0.10, 0.40, "google", 1_000_000),
    "gemini-2.0-pro": ModelPricing(1.25, 5.0, "google", 1_000_000),
    # Mistral
    "mistral-large": ModelPricing(3.0, 9.0, "mistral", 128_000),
    "mistral-small": ModelPricing(0.20, 0.60, "mistral", 32_000),
    "codestral": ModelPricing(0.20, 0.60, "mistral", 32_000),
    # Cohere
    "command-r-plus": ModelPricing(2.50, 10.0, "cohere", 128_000),
    "command-r": ModelPricing(0.15, 0.60, "cohere", 128_000),
}

# Module-level cache so we only parse once per process
_dynamic_pricing: Optional[dict[str, ModelPricing]] = None


# ── Public API ────────────────────────────────────────────────────────────────

# Keep for backwards compatibility — callers that import MODEL_PRICING directly
MODEL_PRICING = _FALLBACK_PRICING


def refresh_pricing_cache(timeout: int = 5) -> int:
    """Fetch the latest pricing from LiteLLM and save to disk.

    Returns the number of models loaded.  Raises on network error so callers
    can decide whether to surface it.
    """
    global _dynamic_pricing
    raw = _fetch_remote(timeout)
    parsed = _parse_litellm(raw)
    _write_cache(parsed)
    _dynamic_pricing = parsed
    return len(parsed)


def get_pricing(model: str) -> Optional[ModelPricing]:
    """Return pricing for *model*, preferring the dynamic source over the fallback."""
    model = model.lower().strip()
    table = _get_dynamic_pricing()

    # Exact match
    if model in table:
        return table[model]

    # Prefix-match for fine-tuned / dated variants (e.g. "claude-sonnet-4-6-20250514")
    for key, pricing in table.items():
        if model.startswith(key) or key.startswith(model):
            return pricing

    return None


def calculate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    pricing = get_pricing(model)
    if pricing is None:
        return 0.0
    cost = (input_tokens / 1_000_000) * pricing.input_per_million
    cost += (output_tokens / 1_000_000) * pricing.output_per_million
    return round(cost, 8)


def calculate_cost_with_cache(
    model: str,
    input_tokens: int,
    output_tokens: int,
    cache_creation_tokens: int = 0,
    cache_read_tokens: int = 0,
) -> float:
    """Cost calculation that accounts for Anthropic prompt-caching pricing.

    Cache writes cost 1.25x the base input rate.
    Cache reads cost 0.10x the base input rate.
    """
    pricing = get_pricing(model)
    if pricing is None:
        return 0.0
    cost = (input_tokens / 1_000_000) * pricing.input_per_million
    cost += (output_tokens / 1_000_000) * pricing.output_per_million
    cost += (cache_creation_tokens / 1_000_000) * pricing.input_per_million * 1.25
    cost += (cache_read_tokens / 1_000_000) * pricing.input_per_million * 0.10
    return round(cost, 8)


def list_supported_models() -> list[str]:
    return sorted(_get_dynamic_pricing().keys())


# ── Internal helpers ──────────────────────────────────────────────────────────

def _get_dynamic_pricing() -> dict[str, ModelPricing]:
    """Return the dynamic pricing table, loading it lazily."""
    global _dynamic_pricing
    if _dynamic_pricing is not None:
        return _dynamic_pricing

    # Try disk cache first
    cached = _load_cache()
    if cached is not None:
        _dynamic_pricing = cached
        return _dynamic_pricing

    # Try network fetch (silent on failure)
    try:
        raw = _fetch_remote(timeout=4)
        parsed = _parse_litellm(raw)
        _write_cache(parsed)
        _dynamic_pricing = parsed
        return _dynamic_pricing
    except Exception:
        pass

    # Fall back to hardcoded table
    _dynamic_pricing = dict(_FALLBACK_PRICING)
    return _dynamic_pricing


def _fetch_remote(timeout: int = 5) -> dict:
    req = urllib.request.Request(
        _LITELLM_URL,
        headers={"User-Agent": "ai-cost-auditor/1.0"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def _parse_litellm(raw: dict) -> dict[str, ModelPricing]:
    """Convert LiteLLM's JSON format into our ModelPricing dict."""
    result: dict[str, ModelPricing] = {}
    for name, data in raw.items():
        if not isinstance(data, dict):
            continue
        inp = data.get("input_cost_per_token")
        out = data.get("output_cost_per_token")
        if inp is None or out is None:
            continue
        litellm_provider = data.get("litellm_provider", "")
        provider = _PROVIDER_MAP.get(litellm_provider)
        if provider is None:
            # prefix match for variants like "vertex_ai-language-models"
            for prefix, mapped in _PROVIDER_MAP.items():
                if litellm_provider.startswith(prefix):
                    provider = mapped
                    break
            else:
                provider = litellm_provider
        try:
            ctx_raw = data.get("max_input_tokens") or data.get("max_tokens") or 128_000
            context_window = int(ctx_raw)
        except (TypeError, ValueError):
            context_window = 128_000
        try:
            result[name.lower()] = ModelPricing(
                input_per_million=round(float(inp) * 1_000_000, 6),
                output_per_million=round(float(out) * 1_000_000, 6),
                provider=provider,
                context_window=context_window,
            )
        except (TypeError, ValueError):
            continue
    # Always include our fallback entries so known aliases never go missing
    for k, v in _FALLBACK_PRICING.items():
        result.setdefault(k, v)
    return result


def _load_cache() -> Optional[dict[str, ModelPricing]]:
    """Load the disk cache if it exists and is < 24 h old."""
    try:
        if not _CACHE_FILE.exists():
            return None
        age = time.time() - _CACHE_FILE.stat().st_mtime
        if age > _CACHE_TTL:
            return None
        raw = json.loads(_CACHE_FILE.read_text(encoding="utf-8"))
        return {
            name: ModelPricing(**entry)
            for name, entry in raw.items()
        }
    except Exception:
        return None


def _write_cache(pricing: dict[str, ModelPricing]) -> None:
    try:
        _CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            name: {
                "input_per_million": p.input_per_million,
                "output_per_million": p.output_per_million,
                "provider": p.provider,
                "context_window": p.context_window,
            }
            for name, p in pricing.items()
        }
        _CACHE_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    except Exception:
        pass
