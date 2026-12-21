"""Multi-provider LLM streaming & Monid ToolProvider helpers for OpenUI Streamlit."""

import math
import os
from typing import Any, Callable, Dict, Iterator, List, Optional

import httpx


def stream_openai_compatible(
    prompt: str,
    system_prompt: str,
    api_key: str,
    model: str = "gpt-4.1-mini",
    base_url: Optional[str] = None,
    history: Optional[List[Dict[str, str]]] = None,
) -> Iterator[str]:
    from openai import OpenAI

    client_kwargs: Dict[str, Any] = {"api_key": api_key, "timeout": 30.0, "max_retries": 1}
    if base_url:
        client_kwargs["base_url"] = base_url
    client = OpenAI(**client_kwargs)
    messages: List[Dict[str, str]] = [{"role": "system", "content": system_prompt}]
    if history:
        messages.extend(history)
    messages.append({"role": "user", "content": prompt})
    stream = client.chat.completions.create(model=model, messages=messages, stream=True)
    for chunk in stream:
        choices = getattr(chunk, "choices", None)
        delta_obj = getattr(choices[0], "delta", None) if choices else None
        delta = getattr(delta_obj, "content", None) if delta_obj is not None else None
        if delta:
            yield delta


def stream_gemini(
    prompt: str,
    system_prompt: str,
    api_key: str,
    model: str = "gemini-2.5-flash",
    history: Optional[List[Dict[str, str]]] = None,
) -> Iterator[str]:
    # Google AI Gemini OpenAI-compatible endpoint works seamlessly with OpenAI SDK
    yield from stream_openai_compatible(
        prompt=prompt,
        system_prompt=system_prompt,
        api_key=api_key,
        model=model,
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        history=history,
    )


def stream_nebius(
    prompt: str,
    system_prompt: str,
    api_key: str,
    model: str = "deepseek-ai/DeepSeek-V4.1-Flash-1017",
    history: Optional[List[Dict[str, str]]] = None,
) -> Iterator[str]:
    """Stream OpenUI Lang from Nebius Token Factory (Burn The Chat cookbook default model)."""
    yield from stream_openai_compatible(
        prompt=prompt,
        system_prompt=system_prompt,
        api_key=api_key,
        model=model,
        base_url="https://api.tokenfactory.nebius.com/v1",
        history=history,
    )


def create_monid_tool(
    provider: str,
    endpoint: str,
    api_key: Optional[str] = None,
    max_cost: float = 0.01,
) -> Callable[[Dict[str, Any]], Any]:
    """Build a synchronous OpenUI Tool callable backed by Monid `POST /v1/run`."""
    safe_max_cost = float(max_cost) if isinstance(max_cost, (int, float)) and not isinstance(max_cost, bool) and math.isfinite(float(max_cost)) and float(max_cost) >= 0 else 0.01

    def _call(args: Dict[str, Any]) -> Any:
        key = api_key or os.environ.get("MONID_API_KEY")
        if not key:
            raise RuntimeError("MONID_API_KEY is not set")
        resp = httpx.post(
            "https://api.monid.ai/v1/run",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={"provider": provider, "endpoint": endpoint, "input": args, "maxCost": safe_max_cost},
            timeout=30.0,
        )
        try:
            data = resp.json()
        except ValueError:
            data = {}
        if not isinstance(data, dict):
            data = {}
        provider_resp = data.get("providerResponse")
        provider_status = provider_resp.get("httpStatus") if isinstance(provider_resp, dict) else None
        if resp.status_code == 429 or provider_status == 429:
            raise RuntimeError("Monid rate limit reached (HTTP 429). Retry shortly.")
        if resp.status_code == 404 or provider_status == 404:
            raise RuntimeError("Monid couldn't read this resource (HTTP 404). Try another query or URL.")
        if resp.status_code == 402 or data.get("status") == "BLOCKED" or data.get("errorCode") == "MAX_COST_EXCEEDED":
            raise RuntimeError(f"Monid blocked call under maxCost=${safe_max_cost:.4f} guardrail.")
        if resp.status_code >= 400 or (isinstance(provider_status, int) and provider_status >= 400) or data.get("status") != "COMPLETED":
            raise RuntimeError(data.get("message") or f"Monid call failed ({provider_status or resp.status_code})")
        return data.get("output")

    return _call
