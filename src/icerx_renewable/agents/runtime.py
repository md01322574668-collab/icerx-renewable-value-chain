"""Optional explicitly configured BYOK PydanticAI evidence selector."""

from __future__ import annotations

import json
import os
from typing import Any
from urllib.parse import urlsplit

from .analyst import CitedBrief, verify_brief


def _configured_model() -> Any:
    # Lazy import: default deterministic workflows need neither an SDK nor a key.
    from pydantic_ai.models.openai import OpenAIChatModel
    from pydantic_ai.providers.openai import OpenAIProvider

    model = os.environ.get("ICERX_RENEWABLE_AGENT_MODEL", "").strip()
    key = os.environ.get("ICERX_RENEWABLE_AGENT_API_KEY", "").strip()
    base_url = os.environ.get("ICERX_RENEWABLE_AGENT_BASE_URL", "").strip()
    if not model or not key or len(model) > 128:
        raise ValueError("Model mode requires an explicit operator model name and API key.")
    if base_url:
        parsed = urlsplit(base_url)
        if not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("Model endpoint requires a well-formed configured base URL.")
        if parsed.scheme != "https" and not (
            parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "::1", "localhost"}
        ):
            raise ValueError(
                "Model endpoint must use HTTPS except for an explicitly configured loopback service."
            )
    provider = OpenAIProvider(api_key=key, base_url=base_url) if base_url else OpenAIProvider(api_key=key)
    return OpenAIChatModel(model, provider=provider)


def model_brief(evidence: list[dict[str, Any]], *, model: Any = None) -> CitedBrief:
    """Explicit optional mode; input is a bounded evidence catalogue, not arbitrary question text."""
    if not evidence or len(evidence) > 24:
        raise ValueError("Model mode requires a bounded nonempty evidence catalogue.")
    os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1")
    os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
    try:
        from pydantic_ai import Agent
        from pydantic_ai.usage import UsageLimits
    except ImportError:
        raise ValueError("Optional model mode requires the agent extra.") from None
    if model is None:
        model = _configured_model()
    catalogue = [
        {key: entry[key] for key in ("source_id", "metric", "year", "mode", "unit", "value")}
        for entry in evidence
    ]
    agent = Agent(
        model,
        output_type=CitedBrief,
        retries=0,
        instructions="Select a concise set of existing evidence claims. Copy source_id, value and unit exactly. Do not invent claims or supply prose.",
    )
    try:
        result = agent.run_sync(
            json.dumps(catalogue, ensure_ascii=False), usage_limits=UsageLimits(request_limit=1)
        )
    except Exception:
        # Never relay provider errors that might include credentials or request bodies.
        raise ValueError(
            "Configured model failed or returned an invalid structured result; no replacement model was used."
        ) from None
    return verify_brief(result.output, evidence)
