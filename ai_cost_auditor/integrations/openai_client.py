"""Thin wrapper around openai.OpenAI that auto-tracks usage."""
from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ai_cost_auditor.tracker import CostTracker


class TrackedOpenAIClient:
    """Drop-in replacement for `openai.OpenAI().chat`.

    Usage::

        import openai
        from ai_cost_auditor import CostTracker

        tracker = CostTracker()
        client  = tracker.wrap_openai(openai.OpenAI())

        resp = client.chat.completions.create(model="gpt-4o", ...)
    """

    def __init__(self, raw_client: Any, tracker: "CostTracker") -> None:
        self._client = raw_client
        self._tracker = tracker
        self.chat = _ChatProxy(raw_client.chat, tracker)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._client, name)


class _ChatProxy:
    def __init__(self, chat: Any, tracker: "CostTracker") -> None:
        self._chat = chat
        self._tracker = tracker
        self.completions = _CompletionsProxy(chat.completions, tracker)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._chat, name)


class _CompletionsProxy:
    def __init__(self, completions: Any, tracker: "CostTracker") -> None:
        self._completions = completions
        self._tracker = tracker

    def create(self, **kwargs: Any) -> Any:
        prompt_text = self._extract_prompt(kwargs)
        t0 = time.monotonic()
        response = self._completions.create(**kwargs)
        duration_ms = int((time.monotonic() - t0) * 1000)
        self._tracker._record_openai(response, prompt_text, kwargs, duration_ms)
        return response

    def __getattr__(self, name: str) -> Any:
        return getattr(self._completions, name)

    @staticmethod
    def _extract_prompt(kwargs: dict) -> str:
        parts: list[str] = []
        for msg in kwargs.get("messages", []):
            role = msg.get("role", "")
            content = msg.get("content", "")
            if isinstance(content, str):
                parts.append(f"[{role.upper()}] {content}")
            elif isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "text":
                        parts.append(f"[{role.upper()}] {block['text']}")
        return "\n".join(parts)
