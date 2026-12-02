from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app import store
from app.llm import LLMError, generate_chapter_json
from app.prompts import build_chapter_prompt

WEB_DIR = Path(__file__).resolve().parent.parent / "web"

app = FastAPI(title="Nina Stories")
app.mount("/static", StaticFiles(directory=WEB_DIR / "static"), name="static")


@app.on_event("startup")
def on_startup():
    store.init_db()


@app.get("/parent")
def parent_page():
    return FileResponse(WEB_DIR / "parent.html")


@app.get("/kid")
def kid_page():
    return FileResponse(WEB_DIR / "kid.html")


class CreateStoryRequest(BaseModel):
    title: str
    characters: list[dict] = []
    world_facts: list[str] = []
    open_threads: list[str] = []


@app.post("/api/stories")
def create_story(req: CreateStoryRequest):
    story_id = store.create_story(req.title, req.characters, req.world_facts, req.open_threads)
    return store.get_story(story_id)


@app.get("/api/stories")
def list_stories():
    return store.list_stories()


@app.get("/api/stories/{story_id}")
def get_story(story_id: int):
    story = store.get_story(story_id)
    if story is None:
        raise HTTPException(404, "Story not found")
    story["chapters"] = store.list_chapters(story_id)
    return story


class GenerateChapterRequest(BaseModel):
    parent_seed_notes: str = ""


@app.post("/api/stories/{story_id}/chapters")
async def generate_chapter(story_id: int, req: GenerateChapterRequest):
    story = store.get_story(story_id)
    if story is None:
        raise HTTPException(404, "Story not found")

    number = store.next_chapter_number(story_id)
    previous_choice = None
    if number > 1:
        prev = store.get_chapter(story_id, number - 1)
        previous_choice = prev["choice_made"] if prev else None

    messages = build_chapter_prompt(story, req.parent_seed_notes, previous_choice)
    try:
        result = await generate_chapter_json(messages)
    except LLMError as e:
        raise HTTPException(502, f"Story generation failed: {e}") from e

    store.update_story_state(
        story_id,
        result["characters"],
        result["world_facts"],
        result["open_threads"],
    )
    chapter_id = store.create_chapter(
        story_id,
        number,
        req.parent_seed_notes,
        result["narration"],
        result["choice_points"],
    )
    return store.get_chapter(story_id, number)


@app.get("/api/stories/{story_id}/chapters")
def list_chapters(story_id: int):
    return store.list_chapters(story_id)


@app.get("/api/stories/{story_id}/chapters/{number}")
def get_chapter(story_id: int, number: int):
    chapter = store.get_chapter(story_id, number)
    if chapter is None:
        raise HTTPException(404, "Chapter not found")
    return chapter


class ChoiceRequest(BaseModel):
    choice: str


@app.post("/api/stories/{story_id}/chapters/{number}/choice")
def set_choice(story_id: int, number: int, req: ChoiceRequest):
    chapter = store.get_chapter(story_id, number)
    if chapter is None:
        raise HTTPException(404, "Chapter not found")
    store.set_chapter_choice(story_id, number, req.choice)
    return store.get_chapter(story_id, number)
