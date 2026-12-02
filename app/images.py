import base64
import shutil
from pathlib import Path

import httpx

from app.config import config

IMAGES_DIR = Path(__file__).resolve().parent.parent / "data" / "images"


class ImageError(RuntimeError):
    pass


def delete_story_images(story_id: int):
    story_dir = IMAGES_DIR / str(story_id)
    if story_dir.exists():
        shutil.rmtree(story_dir)


def _build_prompt(image_prompt: str, style_and_tone: str) -> str:
    prompt = image_prompt
    if style_and_tone:
        prompt = f"{image_prompt}. Illustration style: {style_and_tone}."
    return prompt + " Children's storybook illustration. No text, words, or letters in the image."


async def generate_chapter_image(story_id: int, chapter_number: int, image_prompt: str, style_and_tone: str) -> str:
    """Generate and save one illustration for a chapter. Returns a URL path under
    /images/... for the frontend to use, or raises ImageError on failure."""
    if not image_prompt:
        raise ImageError("No image_prompt provided")

    prompt = _build_prompt(image_prompt, style_and_tone)

    if config.image.provider == "cloudflare":
        img_bytes = await _generate_cloudflare(prompt)
    elif config.image.provider == "gemini":
        img_bytes = await _generate_gemini(prompt)
    else:
        img_bytes = await _generate_openai(prompt)

    story_dir = IMAGES_DIR / str(story_id)
    story_dir.mkdir(parents=True, exist_ok=True)
    out_path = story_dir / f"{chapter_number}.png"
    out_path.write_bytes(img_bytes)
    return f"/images/{story_id}/{chapter_number}.png"


async def _generate_cloudflare(prompt: str) -> bytes:
    url = f"{config.image.base_url.rstrip('/')}/accounts/{config.image.account_id}/ai/run/{config.image.model}"
    headers = {
        "Authorization": f"Bearer {config.image.api_key}",
        "Content-Type": "application/json",
    }
    payload = {"prompt": prompt, "steps": 4}
    async with httpx.AsyncClient(timeout=120) as client:
        resp = await client.post(url, headers=headers, json=payload)
        if resp.status_code >= 400:
            raise ImageError(f"Cloudflare Workers AI error {resp.status_code}: {resp.text[:500]}")
        data = resp.json()

    # Cloudflare's v4 API wraps results in {"result": {...}, "success": true, ...}.
    result = data.get("result", data)
    b64 = result.get("image")
    if not b64:
        raise ImageError(f"No image field in Cloudflare response: {data}")
    return base64.b64decode(b64)


async def _generate_gemini(prompt: str) -> bytes:
    url = f"{config.image.base_url.rstrip('/')}/models/{config.image.model}:generateContent"
    payload = {"contents": [{"parts": [{"text": prompt}]}]}
    headers = {"x-goog-api-key": config.image.api_key}
    async with httpx.AsyncClient(timeout=120) as client:
        resp = await client.post(url, headers=headers, json=payload)
        if resp.status_code >= 400:
            raise ImageError(f"Gemini image API error {resp.status_code}: {resp.text[:500]}")
        data = resp.json()

    try:
        parts = data["candidates"][0]["content"]["parts"]
    except (KeyError, IndexError) as e:
        raise ImageError(f"Unexpected Gemini response shape: {data}") from e

    for part in parts:
        inline = part.get("inlineData") or part.get("inline_data")
        if inline and inline.get("data"):
            return base64.b64decode(inline["data"])

    raise ImageError(f"No image data in Gemini response parts: {parts}")


async def _generate_openai(prompt: str) -> bytes:
    url = f"{config.image.base_url.rstrip('/')}/images/generations"
    headers = {"Authorization": f"Bearer {config.image.api_key}"}
    payload = {
        "model": config.image.model,
        "prompt": prompt,
        "size": config.image.size,
        "n": 1,
    }
    async with httpx.AsyncClient(timeout=120) as client:
        resp = await client.post(url, headers=headers, json=payload)
        if resp.status_code >= 400:
            raise ImageError(f"Image API error {resp.status_code}: {resp.text[:500]}")
        data = resp.json()

    try:
        item = data["data"][0]
    except (KeyError, IndexError) as e:
        raise ImageError(f"Unexpected image API response: {data}") from e

    if "b64_json" in item:
        return base64.b64decode(item["b64_json"])
    if "url" in item:
        async with httpx.AsyncClient(timeout=60) as client:
            r = await client.get(item["url"])
            r.raise_for_status()
            return r.content
    raise ImageError(f"No image data in response item: {item}")
