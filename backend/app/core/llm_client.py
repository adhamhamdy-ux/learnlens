import json
import logging
import re
import time
import os
from typing import Any, Dict, List, Optional, Tuple, Type, TypeVar

from openai import OpenAI
from pydantic import BaseModel, ValidationError

from app.config import settings

logger = logging.getLogger("learnlens.llm")
T = TypeVar("T", bound=BaseModel)


def get_llm_client() -> OpenAI:
    if not settings.LLM_API_KEY:
        raise RuntimeError("LLM_API_KEY is not configured in .env")
    return OpenAI(
        api_key=os.environ.get("LLM_API_KEY"),
        base_url=settings.LLM_BASE_URL,
    )


def chat_completion(
    messages: List[Dict[str, str]],
    temperature: float = 0.2,
    max_tokens: int = 1500,
    json_mode: bool = False,
) -> Tuple[str, Dict[str, Any]]:
    """Call the configured OpenAI-compatible LLM and return (text, metrics)."""
    client = get_llm_client()
    t0 = time.perf_counter()

    kwargs: Dict[str, Any] = {
        "model": settings.LLM_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}

    response = client.chat.completions.create(**kwargs)
    latency_ms = round((time.perf_counter() - t0) * 1000, 1)

    content = response.choices[0].message.content or ""
    usage = response.usage
    prompt_tokens = usage.prompt_tokens if usage else 0
    completion_tokens = usage.completion_tokens if usage else 0
    # Approximate cost estimate (GPT-4o-mini baseline: $0.15/1M in, $0.60/1M out)
    est_cost = (prompt_tokens * 0.15 + completion_tokens * 0.60) / 1_000_000

    metrics = {
        "model": settings.LLM_MODEL,
        "latency_ms": latency_ms,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "est_cost_usd": round(est_cost, 6),
    }
    logger.info("LLM call metrics: %s", metrics)
    return content.strip(), metrics


def _extract_json_text(raw: str) -> str:
    """Strip markdown code fences if the model wrapped JSON in ```json ... ```."""
    cleaned = raw.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if fence_match:
        return fence_match.group(1).strip()
    return cleaned


def parse_json_with_retry(
    messages: List[Dict[str, str]],
    schema_cls: Type[T],
    temperature: float = 0.2,
    max_tokens: int = 2500,
) -> Tuple[T, Dict[str, Any]]:
    """
    Call the LLM expecting JSON matching `schema_cls`.
    Retries once with the validation error if parsing fails.
    """
    current_messages = list(messages)
    last_error: Optional[Exception] = None
    total_metrics: Dict[str, Any] = {"attempts": 0, "latency_ms": 0.0, "est_cost_usd": 0.0}

    for attempt in range(2):
        total_metrics["attempts"] = attempt + 1
        raw, metrics = chat_completion(
            current_messages,
            temperature=temperature,
            max_tokens=max_tokens,
            json_mode=True,
        )
        total_metrics["latency_ms"] += metrics["latency_ms"]
        total_metrics["est_cost_usd"] += metrics["est_cost_usd"]

        try:
            data = json.loads(_extract_json_text(raw))
            parsed = schema_cls.model_validate(data)
            return parsed, total_metrics
        except (json.JSONDecodeError, ValidationError) as exc:
            last_error = exc
            if attempt == 0:
                current_messages.append({"role": "assistant", "content": raw})
                current_messages.append(
                    {
                        "role": "user",
                        "content": (
                            f"Your JSON output failed validation with this error:\n{exc}\n"
                            "Return ONLY valid JSON matching the requested schema. No extra text."
                        ),
                    }
                )

    raise ValueError(f"LLM failed to produce valid {schema_cls.__name__} JSON after retry: {last_error}")
