"""Pluggable LLM providers (waku-style): one call shape, two wire formats.

complete() returns {"text", "input_tokens", "output_tokens", "provider", "model"}.
Provider chosen by LLM_PROVIDER env (anthropic | openai); model can be overridden
per call, which is how evals pin a judge model.
"""

import json
import os
import re

from app.config import GENERATION_MODELS, LLM_PROVIDER


def complete(
    prompt: str,
    *,
    system: str = "",
    provider: str | None = None,
    model: str | None = None,
    max_tokens: int = 3000,
    temperature: float = 0.0,
) -> dict:
    provider = provider or LLM_PROVIDER
    model = model or GENERATION_MODELS[provider]

    if provider == "anthropic":
        import anthropic

        client = anthropic.Anthropic()
        resp = client.messages.create(
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
            system=system or anthropic.NOT_GIVEN,
            messages=[{"role": "user", "content": prompt}],
        )
        text = "".join(b.text for b in resp.content if b.type == "text")
        usage_in, usage_out = resp.usage.input_tokens, resp.usage.output_tokens
    elif provider == "openai":
        import openai

        client = openai.OpenAI()
        messages = ([{"role": "system", "content": system}] if system else []) + [
            {"role": "user", "content": prompt}
        ]
        resp = client.chat.completions.create(
            model=model, max_completion_tokens=max_tokens, messages=messages
        )
        text = resp.choices[0].message.content or ""
        usage_in, usage_out = resp.usage.prompt_tokens, resp.usage.completion_tokens
    else:
        raise ValueError(f"unknown provider: {provider} (set LLM_PROVIDER=anthropic|openai)")

    return {
        "text": text,
        "input_tokens": usage_in,
        "output_tokens": usage_out,
        "provider": provider,
        "model": model,
    }


def has_api_key(provider: str | None = None) -> bool:
    provider = provider or LLM_PROVIDER
    key = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY"}[provider]
    return bool(os.environ.get(key))


def extract_json(text: str) -> dict:
    """Parse the first JSON object out of an LLM reply (tolerates ``` fences)."""
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M)
    start = text.find("{")
    if start == -1:
        raise ValueError(f"no JSON object in reply: {text[:200]!r}")
    depth = 0
    for i, ch in enumerate(text[start:], start):
        depth += ch == "{"
        depth -= ch == "}"
        if depth == 0:
            return json.loads(text[start : i + 1])
    raise ValueError("unbalanced JSON in reply")
