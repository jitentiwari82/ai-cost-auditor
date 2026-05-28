from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from .pricing import calculate_cost, calculate_cost_with_cache, get_pricing
from .prompt_analyzer import PromptAnalyzer
from .report import ReportGenerator
from .storage import Storage, UsageRecord


class CostTracker:
    """Central tracker for AI API costs, token usage, and prompt quality.

    Quick start::

        from ai_cost_auditor import CostTracker
        import anthropic, openai

        tracker = CostTracker()

        # Anthropic
        ant_client = tracker.wrap_anthropic(anthropic.Anthropic())
        resp = ant_client.messages.create(model="claude-sonnet-4-6", ...)

        # OpenAI
        oai_client = tracker.wrap_openai(openai.OpenAI())
        resp = oai_client.chat.completions.create(model="gpt-4o", ...)

        # Generate report
        tracker.generate_report("report.html")
    """

    def __init__(
        self,
        db_path: Optional[str] = None,
        session_id: Optional[str] = None,
        tags: Optional[list[str]] = None,
        analyze_prompts: bool = True,
        store_prompt_text: bool = True,
        store_response_text: bool = False,
    ) -> None:
        self._storage = Storage(db_path)
        self._session_id = session_id or str(uuid.uuid4())[:8]
        self._default_tags = tags or []
        self._analyze_prompts = analyze_prompts
        self._store_prompt_text = store_prompt_text
        self._store_response_text = store_response_text
        self._analyzer = PromptAnalyzer()

    # ------------------------------------------------------------------ #
    #  Wrap provider clients                                              #
    # ------------------------------------------------------------------ #

    def wrap_anthropic(self, client: Any) -> Any:
        """Return a tracked version of an `anthropic.Anthropic()` client."""
        from .integrations.anthropic_client import TrackedAnthropicClient
        return TrackedAnthropicClient(client, self)

    def wrap_openai(self, client: Any) -> Any:
        """Return a tracked version of an `openai.OpenAI()` client."""
        from .integrations.openai_client import TrackedOpenAIClient
        return TrackedOpenAIClient(client, self)

    # ------------------------------------------------------------------ #
    #  Manual tracking                                                    #
    # ------------------------------------------------------------------ #

    def track(
        self,
        provider: str,
        model: str,
        input_tokens: int,
        output_tokens: int,
        prompt_text: str = "",
        response_text: str = "",
        tags: Optional[list[str]] = None,
        metadata: Optional[dict] = None,
        duration_ms: Optional[int] = None,
    ) -> UsageRecord:
        """Manually record an API call (useful for providers not natively supported)."""
        cost = calculate_cost(model, input_tokens, output_tokens)
        quality_score, issues = self._analyze(prompt_text)

        record = UsageRecord(
            id=None,
            timestamp=datetime.now(timezone.utc).isoformat(),
            provider=provider,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=input_tokens + output_tokens,
            cost_usd=cost,
            prompt_text=prompt_text if self._store_prompt_text else "",
            response_text=response_text if self._store_response_text else "",
            prompt_quality_score=quality_score,
            prompt_issues=json.dumps(issues),
            session_id=self._session_id,
            tags=json.dumps((tags or []) + self._default_tags),
            metadata=json.dumps(metadata or {}),
            duration_ms=duration_ms,
        )
        row_id = self._storage.log(record)
        record.id = row_id
        return record

    # ------------------------------------------------------------------ #
    #  Stats & reports                                                    #
    # ------------------------------------------------------------------ #

    def get_stats(self, days: int = 7) -> dict:
        """Return a summary dict of usage over the last `days` days."""
        return self._storage.get_summary(days)

    def generate_report(
        self,
        output_path: str = "ai_cost_report.html",
        days: int = 30,
    ) -> str:
        """Generate a standalone HTML report and return its path."""
        summary = self._storage.get_summary(days)
        daily = self._storage.get_daily_stats(days)
        providers = self._storage.get_provider_stats(days)
        models = self._storage.get_model_stats(days)
        records = self._storage.get_records(days, limit=200)
        gen = ReportGenerator()
        path = gen.generate(summary, daily, providers, models, records, output_path, days)
        return path

    def get_records(self, days: int = 30, provider: Optional[str] = None, model: Optional[str] = None) -> list[UsageRecord]:
        return self._storage.get_records(days, provider, model)

    # ------------------------------------------------------------------ #
    #  Internal helpers called by integration wrappers                   #
    # ------------------------------------------------------------------ #

    def _record_anthropic(self, response: Any, prompt_text: str, kwargs: dict, duration_ms: int) -> None:
        try:
            usage = response.usage
            input_tokens = getattr(usage, "input_tokens", 0) or 0
            output_tokens = getattr(usage, "output_tokens", 0) or 0
            cache_creation_tokens = getattr(usage, "cache_creation_input_tokens", 0) or 0
            cache_read_tokens = getattr(usage, "cache_read_input_tokens", 0) or 0
            model = kwargs.get("model", getattr(response, "model", "unknown"))
            response_text = ""
            if self._store_response_text:
                for block in getattr(response, "content", []):
                    if getattr(block, "type", "") == "text":
                        response_text += block.text
            cost = calculate_cost_with_cache(
                model, input_tokens, output_tokens,
                cache_creation_tokens, cache_read_tokens,
            )
            quality_score, issues = self._analyze(prompt_text)
            record = UsageRecord(
                id=None,
                timestamp=datetime.now(timezone.utc).isoformat(),
                provider="anthropic",
                model=model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                total_tokens=input_tokens + output_tokens + cache_creation_tokens + cache_read_tokens,
                cost_usd=cost,
                prompt_text=prompt_text if self._store_prompt_text else "",
                response_text=response_text if self._store_response_text else "",
                prompt_quality_score=quality_score,
                prompt_issues=json.dumps(issues),
                session_id=self._session_id,
                tags=json.dumps(self._default_tags),
                metadata=json.dumps({
                    "stop_reason": getattr(response, "stop_reason", None),
                    "cache_creation_tokens": cache_creation_tokens,
                    "cache_read_tokens": cache_read_tokens,
                }),
                duration_ms=duration_ms,
            )
            row_id = self._storage.log(record)
            record.id = row_id
        except Exception:
            pass  # never break user code due to tracking errors

    def _record_openai(self, response: Any, prompt_text: str, kwargs: dict, duration_ms: int) -> None:
        try:
            usage = response.usage
            input_tokens = getattr(usage, "prompt_tokens", 0) or 0
            output_tokens = getattr(usage, "completion_tokens", 0) or 0
            model = kwargs.get("model", getattr(response, "model", "unknown"))
            response_text = ""
            if self._store_response_text:
                choices = getattr(response, "choices", [])
                if choices:
                    response_text = getattr(choices[0].message, "content", "") or ""
            self.track(
                provider="openai",
                model=model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                prompt_text=prompt_text,
                response_text=response_text,
                metadata={"finish_reason": getattr(response.choices[0], "finish_reason", None) if response.choices else None},
                duration_ms=duration_ms,
            )
        except Exception:
            pass

    def _analyze(self, prompt_text: str) -> tuple[float, list[str]]:
        if not self._analyze_prompts or not prompt_text.strip():
            return 0.0, []
        analysis = self._analyzer.analyze(prompt_text)
        return analysis.score, analysis.issues

    # ------------------------------------------------------------------ #
    #  Context manager support                                            #
    # ------------------------------------------------------------------ #

    def __enter__(self) -> "CostTracker":
        return self

    def __exit__(self, *_: Any) -> None:
        pass
