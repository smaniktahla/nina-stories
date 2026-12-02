from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app import store
from app.config import config
from app.images import IMAGES_DIR, ImageError, delete_story_images, generate_chapter_image
from app.llm import LLMError, generate_chapter_json
from app.prompts import build_chapter_prompt, build_passage_image_prompt

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
IMAGES_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Nina Stories")
app.mount("/static", StaticFiles(directory=WEB_DIR / "static"), name="static")
app.mount("/images", StaticFiles(directory=IMAGES_DIR), name="images")


def _get_previous_chapter_context(story_id: int, number: int) -> tuple[str | None, str | None]:
    """For chapter `number` being generated/revised: the prior published chapter's
    choice (if any) and its actual narration text, so the model continues the exact
    scene instead of working from an abstract state summary alone."""
    if number <= 1:
        return None, None
    prev = store.get_latest_published_chapter(story_id)
    if prev is None:
        return None, None
    return prev["choice_made"], prev["narration"]


@app.on_event("startup")
def on_startup():
    store.init_db()


@app.get("/")
@app.get("/parent")
def parent_page():
    return FileResponse(WEB_DIR / "parent.html")


@app.get("/kid")
def kid_page():
    return FileResponse(WEB_DIR / "kid.html")


# --------------------------------------------------------------- stories --

class CreateStoryRequest(BaseModel):
    title: str
    setting: str = ""
    timeline: str = ""
    starter_ideas: str = ""
    plot_devices: str = ""
    plot_twists: str = ""
    thematic_elements: str = ""
    style_and_tone: str = ""
    chapter_length: str = "medium"
    characters: list[dict] = []


@app.post("/api/stories")
def create_story(req: CreateStoryRequest):
    story_id = store.create_story(
        req.title, req.setting, req.timeline, req.starter_ideas,
        req.plot_devices, req.plot_twists, req.thematic_elements, req.style_and_tone,
        req.chapter_length, req.characters,
    )
    return store.get_story(story_id)


@app.get("/api/stories")
def list_stories():
    return store.list_stories()


@app.get("/api/stories/{story_id}")
def get_story(story_id: int):
    story = store.get_story(story_id)
    if story is None:
        raise HTTPException(404, "Story not found")
    story["chapters"] = store.list_published_chapters(story_id)
    story["draft"] = store.get_draft_chapter(story_id)
    return story


@app.post("/api/stories/{story_id}/restart")
def restart_story(story_id: int, req: CreateStoryRequest):
    try:
        store.restart_story(
            story_id, req.title, req.setting, req.timeline, req.starter_ideas,
            req.plot_devices, req.plot_twists, req.thematic_elements, req.style_and_tone,
            req.chapter_length, req.characters,
        )
    except ValueError as e:
        raise HTTPException(404, str(e)) from e
    delete_story_images(story_id)
    return store.get_story(story_id)


# --------------------------------------------------- draft chapter (parent) --

class GenerateDraftRequest(BaseModel):
    direction_notes: str = ""


@app.post("/api/stories/{story_id}/draft")
async def generate_draft(story_id: int, req: GenerateDraftRequest):
    story = store.get_story(story_id)
    if story is None:
        raise HTTPException(404, "Story not found")
    if store.get_draft_chapter(story_id) is not None:
        raise HTTPException(409, "A draft is already pending review; revise or publish it first")

    number = store.next_chapter_number(story_id)
    previous_choice, previous_narration = _get_previous_chapter_context(story_id, number)

    messages = build_chapter_prompt(story, req.direction_notes, previous_choice, previous_narration)
    result = await _run_generation(messages)
    image_path = await _try_generate_image(story, story_id, number, result["image_prompt"])

    store.create_draft_chapter(
        story_id, number, req.direction_notes,
        result["narration"], image_path, result["choice_points"],
        result["characters"], result["world_facts"], result["open_threads"],
        image_passage=result["image_prompt"],
    )
    return store.get_chapter(story_id, number)


class ReviseDraftRequest(BaseModel):
    feedback: str


@app.post("/api/stories/{story_id}/draft/revise")
async def revise_draft(story_id: int, req: ReviseDraftRequest):
    story = store.get_story(story_id)
    if story is None:
        raise HTTPException(404, "Story not found")
    draft = store.get_draft_chapter(story_id)
    if draft is None:
        raise HTTPException(404, "No draft pending for this story")

    previous_choice, previous_narration = _get_previous_chapter_context(story_id, draft["number"])

    messages = build_chapter_prompt(
        story, draft["direction_notes"], previous_choice, previous_narration,
        revision_feedback=req.feedback, previous_draft_narration=draft["narration"],
    )
    result = await _run_generation(messages)
    image_path = await _try_generate_image(story, story_id, draft["number"], result["image_prompt"])

    store.revise_draft_chapter(
        story_id, draft["number"], draft["direction_notes"],
        result["narration"], image_path, result["choice_points"],
        result["characters"], result["world_facts"], result["open_threads"],
        image_passage=result["image_prompt"],
    )
    return store.get_chapter(story_id, draft["number"])


@app.post("/api/stories/{story_id}/draft/publish")
def publish_draft(story_id: int):
    draft = store.get_draft_chapter(story_id)
    if draft is None:
        raise HTTPException(404, "No draft pending for this story")
    store.publish_chapter(story_id, draft["number"])
    return store.get_chapter(story_id, draft["number"])


class RegenerateImageRequest(BaseModel):
    passage: str | None = None  # omit to retry with the chapter's last-used passage


@app.post("/api/stories/{story_id}/chapters/{number}/image")
async def regenerate_chapter_image(story_id: int, number: int, req: RegenerateImageRequest):
    story = store.get_story(story_id)
    if story is None:
        raise HTTPException(404, "Story not found")
    chapter = store.get_chapter(story_id, number)
    if chapter is None:
        raise HTTPException(404, "Chapter not found")

    passage = (req.passage or "").strip() or (chapter.get("image_passage") or "").strip()
    if not passage:
        raise HTTPException(400, "No passage selected and no previous image to retry")

    image_prompt = build_passage_image_prompt(passage, story["characters"])
    try:
        image_path = await generate_chapter_image(
            story_id, number, image_prompt, story.get("style_and_tone", "")
        )
    except ImageError as e:
        raise HTTPException(502, f"Image generation failed: {e}") from e

    store.set_chapter_image(story_id, number, image_path, passage)
    return store.get_chapter(story_id, number)


@app.post("/api/stories/{story_id}/chapters/{number}/reopen")
def reopen_chapter(story_id: int, number: int):
    try:
        store.reopen_latest_chapter(story_id, number)
    except ValueError as e:
        raise HTTPException(409, str(e)) from e
    return store.get_chapter(story_id, number)


async def _run_generation(messages: list[dict]) -> dict:
    try:
        return await generate_chapter_json(messages)
    except LLMError as e:
        raise HTTPException(502, f"Story generation failed: {e}") from e


async def _try_generate_image(story: dict, story_id: int, number: int, image_prompt: str) -> str | None:
    """Best-effort: a failed image call should never block getting the chapter text
    in front of the parent for review."""
    if not config.image.enabled:
        return None
    try:
        return await generate_chapter_image(story_id, number, image_prompt, story.get("style_and_tone", ""))
    except ImageError as e:
        print(f"[nina-stories] image generation failed for story {story_id} chapter {number}: {e}")
        return None


# ------------------------------------------------- published chapters (kid) --

@app.get("/api/stories/{story_id}/chapters")
def list_chapters(story_id: int):
    return store.list_published_chapters(story_id)


@app.get("/api/stories/{story_id}/chapters/{number}")
def get_chapter(story_id: int, number: int):
    chapter = store.get_chapter(story_id, number)
    if chapter is None or chapter["status"] != "published":
        raise HTTPException(404, "Chapter not found")
    return chapter


class ChoiceRequest(BaseModel):
    choice: str


@app.post("/api/stories/{story_id}/chapters/{number}/choice")
def set_choice(story_id: int, number: int, req: ChoiceRequest):
    chapter = store.get_chapter(story_id, number)
    if chapter is None or chapter["status"] != "published":
        raise HTTPException(404, "Chapter not found")
    store.set_chapter_choice(story_id, number, req.choice)
    return store.get_chapter(story_id, number)
