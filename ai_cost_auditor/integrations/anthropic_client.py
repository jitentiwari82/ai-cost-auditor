"""Thin wrapper around anthropic.Anthropic that auto-tracks usage."""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Optional

if TYPE_CHECKING:
    from ai_cost_auditor.tracker import CostTracker


class TrackedAnthropicClient:
    """Drop-in replacement for `anthropic.Anthropic().messages`.

    Usage::

        import anthropic
        from ai_cost_auditor import CostTracker

        tracker = CostTracker()
        client  = tracker.wrap_anthropic(anthropic.Anthropic())

        # Use exactly like the normal client
        resp = client.messages.create(model="claude-sonnet-4-6", ...)
    """

    def __init__(self, raw_client: Any, tracker: "CostTracker") -> None:
        self._client = raw_client
        self._tracker = tracker
        self.messages = _MessagesProxy(raw_client.messages, tracker)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._client, name)


class _MessagesProxy:
    def __init__(self, messages: Any, tracker: "CostTracker") -> None:
        self._messages = messages
        self._tracker = tracker

    def create(self, **kwargs: Any) -> Any:
        prompt_text = self._extract_prompt(kwargs)
        t0 = time.monotonic()
        response = self._messages.create(**kwargs)
        duration_ms = int((time.monotonic() - t0) * 1000)
        self._tracker._record_anthropic(response, prompt_text, kwargs, duration_ms)
        return response

    def stream(self, **kwargs: Any) -> Any:
        # Return context manager that auto-tracks on __exit__
        return _StreamContext(self._messages, self._tracker, kwargs)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._messages, name)

    @staticmethod
    def _extract_prompt(kwargs: dict) -> str:
        parts: list[str] = []
        system = kwargs.get("system")
        if isinstance(system, str):
            parts.append(f"[SYSTEM] {system}")
        elif isinstance(system, list):
            for block in system:
                if isinstance(block, dict) and block.get("type") == "text":
                    parts.append(f"[SYSTEM] {block['text']}")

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


class _StreamContext:
    def __init__(self, messages: Any, tracker: "CostTracker", kwargs: dict) -> None:
        self._messages = messages
        self._tracker = tracker
        self._kwargs = kwargs
        self._prompt_text = _MessagesProxy._extract_prompt(kwargs)
        self._t0 = time.monotonic()
        self._ctx: Any = None

    def __enter__(self) -> Any:
        self._ctx = self._messages.stream(**self._kwargs).__enter__()
        return self._ctx

    def __exit__(self, *exc: Any) -> None:
        result = self._ctx.__exit__(*exc)
        try:
            msg = self._ctx.get_final_message()
            duration_ms = int((time.monotonic() - self._t0) * 1000)
            self._tracker._record_anthropic(msg, self._prompt_text, self._kwargs, duration_ms)
        except Exception:
            pass
        return result
