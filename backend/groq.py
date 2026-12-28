"""Text-only Groq adapter. No redirects, SDK retries, tools or fallback."""

import httpx

from .core import config

MODEL = "openai/gpt-oss-120b"
URL = "https://api.groq.com/openai/v1/chat/completions"


def schema_for_wire(value):
    # Keep provider decoding structural. Pydantic enforces all bounds locally.
    if isinstance(value, list):
        return [schema_for_wire(x) for x in value]
    if isinstance(value, dict):
        return {
            k: schema_for_wire(v)
            for k, v in value.items()
            if k not in {"title", "minimum", "maximum", "minLength", "maxLength", "minItems", "maxItems"}
            or isinstance(v, dict)
        }
    return value


def generate(instruction, body, schema):
    payload = dict(
        model=MODEL,
        messages=[dict(role="system", content=instruction), dict(role="user", content=body)],
        max_completion_tokens=4096,
        reasoning_effort="low",
        response_format=dict(
            type="json_schema", json_schema=dict(name="highlights", strict=True, schema=schema)
        ),
    )
    with httpx.Client(timeout=120, follow_redirects=False, trust_env=False) as client:
        response = client.post(
            URL, headers={"Authorization": "Bearer " + config["GROQ_API_KEY"]}, json=payload
        )
        response.raise_for_status()
        data = response.json()
    if not isinstance(data, dict):
        raise ValueError()
    usage = data.get("usage")
    total = usage.get("total_tokens") if isinstance(usage, dict) else None
    if type(total) is not int or not 0 <= total < 2**63:
        total = None
    choices = data.get("choices")
    if (
        data.get("model") != MODEL
        or not isinstance(choices, list)
        or len(choices) != 1
        or not isinstance(choices[0], dict)
    ):
        return "", total
    choice = choices[0]
    if choice.get("finish_reason") != "stop":
        return None, total
    msg = choice.get("message")
    if (
        not isinstance(msg, dict)
        or msg.get("role") != "assistant"
        or not isinstance(msg.get("content"), str)
    ):
        return "", total
    return msg["content"], total


def diagnostic(code):
    if code is None:
        return "Groq connection failed. Check network access or use offline highlights."
    hint = {
        400: "Check structured output settings.",
        401: "Check GROQ_API_KEY.",
        403: "Check project permissions.",
        404: "Check model access.",
        429: "Rate limit reached. Check Groq limits before resuming.",
    }.get(code, "Check service availability before resuming.")
    return f"Groq HTTP {code}. {hint}"
