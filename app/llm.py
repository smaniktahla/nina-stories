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
    }
    async with httpx.AsyncClient(timeout=120) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()

    content = data["choices"][0]["message"]["content"]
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
