import json

import httpx

from app.config import config


class LLMError(RuntimeError):
    pass


async def generate_chapter_json(messages: list[dict]) -> dict:
    url = f"{config.llm.base_url.rstrip('/')}/chat/completions"
    headers = {"Authorization": f"Bearer {config.llm.api_key}"}
    payload = {
        "model": config.llm.model,
        "messages": messages,
        "temperature": 0.9,
        # Reasoning models (e.g. Qwen3) spend tokens on a hidden reasoning_content
        # field before the final answer, and that reasoning can alone exceed a
        # modest budget regardless of prompt instructions. Generation is local/free,
        # so be generous rather than risk an empty or truncated response.
        "max_tokens": 16384,
        # Qwen3's documented way to suppress its chain-of-thought for one turn; a
        # no-op (ignored as plain text) on models that don't recognize it.
        "chat_template_kwargs": {"enable_thinking": False},
    }
    async with httpx.AsyncClient(timeout=300) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()

    choice = data["choices"][0]
    message = choice["message"]
    content = message.get("content") or ""
    if not content.strip():
        raise LLMError(
            f"Model returned empty content (reasoning_content present: "
            f"{bool(message.get('reasoning_content'))}). Response: {data}"
        )
    if choice.get("finish_reason") == "length":
        raise LLMError(
            f"Model hit max_tokens before finishing (truncated). Raw content: {content[:500]}"
        )
    return _parse_json_response(content)


def _parse_json_response(content: str) -> dict:
    content = content.strip()
    # Some local models wrap JSON in ```json fences despite instructions; strip them.
    if content.startswith("```"):
        content = content.strip("`")
        if content.startswith("json"):
            content = content[4:]
        content = content.strip()
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError as e:
        raise LLMError(f"Model did not return valid JSON: {e}\nRaw content: {content[:500]}") from e

    required = {"narration", "image_prompt", "choice_points", "characters", "world_facts", "open_threads"}
    missing = required - parsed.keys()
    if missing:
        raise LLMError(f"Model JSON missing fields: {missing}")
    return parsed
