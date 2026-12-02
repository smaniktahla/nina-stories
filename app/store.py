import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from app.config import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS stories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    created_at TEXT NOT NULL,
    setting TEXT NOT NULL DEFAULT '',
    timeline TEXT NOT NULL DEFAULT '',
    starter_ideas TEXT NOT NULL DEFAULT '',
    plot_devices TEXT NOT NULL DEFAULT '',
    plot_twists TEXT NOT NULL DEFAULT '',
    thematic_elements TEXT NOT NULL DEFAULT '',
    style_and_tone TEXT NOT NULL DEFAULT '',
    chapter_length TEXT NOT NULL DEFAULT 'medium',  -- 'short' | 'medium' | 'long'
    characters TEXT NOT NULL DEFAULT '[]',
    world_facts TEXT NOT NULL DEFAULT '[]',
    open_threads TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS chapters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    story_id INTEGER NOT NULL REFERENCES stories(id),
    number INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft',  -- 'draft' | 'published'
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    published_at TEXT,
    direction_notes TEXT NOT NULL DEFAULT '',
    narration TEXT NOT NULL,
    image_path TEXT,
    choice_points TEXT NOT NULL DEFAULT '[]',
    choice_made TEXT,
    proposed_characters TEXT NOT NULL DEFAULT '[]',
    proposed_world_facts TEXT NOT NULL DEFAULT '[]',
    proposed_open_threads TEXT NOT NULL DEFAULT '[]',
    UNIQUE(story_id, number)
);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def connect():
    config.db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with connect() as conn:
        conn.executescript(SCHEMA)


# ---------------------------------------------------------------- stories --

def create_story(
    title: str,
    setting: str,
    timeline: str,
    starter_ideas: str,
    plot_devices: str,
    plot_twists: str,
    thematic_elements: str,
    style_and_tone: str,
    chapter_length: str,
    characters: list,
) -> int:
    with connect() as conn:
        cur = conn.execute(
            """INSERT INTO stories
               (title, created_at, setting, timeline, starter_ideas, plot_devices,
                plot_twists, thematic_elements, style_and_tone, chapter_length, characters)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                title, now(), setting, timeline, starter_ideas, plot_devices,
                plot_twists, thematic_elements, style_and_tone, chapter_length,
                json.dumps(characters),
            ),
        )
        return cur.lastrowid


def get_story(story_id: int) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM stories WHERE id = ?", (story_id,)).fetchone()
        if row is None:
            return None
        return _story_row_to_dict(row)


def list_stories() -> list[dict]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM stories ORDER BY created_at DESC").fetchall()
        return [_story_row_to_dict(r) for r in rows]


def update_story_state(story_id: int, characters: list, world_facts: list, open_threads: list):
    with connect() as conn:
        conn.execute(
            "UPDATE stories SET characters = ?, world_facts = ?, open_threads = ? WHERE id = ?",
            (json.dumps(characters), json.dumps(world_facts), json.dumps(open_threads), story_id),
        )


def _story_row_to_dict(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "title": row["title"],
        "created_at": row["created_at"],
        "setting": row["setting"],
        "timeline": row["timeline"],
        "starter_ideas": row["starter_ideas"],
        "plot_devices": row["plot_devices"],
        "plot_twists": row["plot_twists"],
        "thematic_elements": row["thematic_elements"],
        "style_and_tone": row["style_and_tone"],
        "chapter_length": row["chapter_length"],
        "characters": json.loads(row["characters"]),
        "world_facts": json.loads(row["world_facts"]),
        "open_threads": json.loads(row["open_threads"]),
    }


# --------------------------------------------------------------- chapters --

def next_chapter_number(story_id: int) -> int:
    with connect() as conn:
        row = conn.execute(
            "SELECT MAX(number) AS n FROM chapters WHERE story_id = ?", (story_id,)
        ).fetchone()
        return (row["n"] or 0) + 1


def get_draft_chapter(story_id: int) -> dict | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM chapters WHERE story_id = ? AND status = 'draft' "
            "ORDER BY number DESC LIMIT 1",
            (story_id,),
        ).fetchone()
        return _chapter_row_to_dict(row) if row else None


def create_draft_chapter(
    story_id: int,
    number: int,
    direction_notes: str,
    narration: str,
    image_path: str | None,
    choice_points: list,
    proposed_characters: list,
    proposed_world_facts: list,
    proposed_open_threads: list,
) -> int:
    ts = now()
    with connect() as conn:
        cur = conn.execute(
            """INSERT INTO chapters
               (story_id, number, status, created_at, updated_at, direction_notes,
                narration, image_path, choice_points, proposed_characters,
                proposed_world_facts, proposed_open_threads)
               VALUES (?, ?, 'draft', ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                story_id, number, ts, ts, direction_notes, narration, image_path,
                json.dumps(choice_points), json.dumps(proposed_characters),
                json.dumps(proposed_world_facts), json.dumps(proposed_open_threads),
            ),
        )
        return cur.lastrowid


def revise_draft_chapter(
    story_id: int,
    number: int,
    direction_notes: str,
    narration: str,
    image_path: str | None,
    choice_points: list,
    proposed_characters: list,
    proposed_world_facts: list,
    proposed_open_threads: list,
):
    with connect() as conn:
        conn.execute(
            """UPDATE chapters SET
                 updated_at = ?, direction_notes = ?, narration = ?, image_path = ?,
                 choice_points = ?, proposed_characters = ?, proposed_world_facts = ?,
                 proposed_open_threads = ?
               WHERE story_id = ? AND number = ? AND status = 'draft'""",
            (
                now(), direction_notes, narration, image_path, json.dumps(choice_points),
                json.dumps(proposed_characters), json.dumps(proposed_world_facts),
                json.dumps(proposed_open_threads), story_id, number,
            ),
        )


def publish_chapter(story_id: int, number: int):
    draft = get_chapter(story_id, number)
    if draft is None or draft["status"] != "draft":
        raise ValueError("No matching draft chapter to publish")

    update_story_state(
        story_id,
        draft["proposed_characters"],
        draft["proposed_world_facts"],
        draft["proposed_open_threads"],
    )
    with connect() as conn:
        conn.execute(
            "UPDATE chapters SET status = 'published', published_at = ?, updated_at = ? "
            "WHERE story_id = ? AND number = ?",
            (now(), now(), story_id, number),
        )


def set_chapter_choice(story_id: int, number: int, choice_made: str):
    with connect() as conn:
        conn.execute(
            "UPDATE chapters SET choice_made = ? WHERE story_id = ? AND number = ? AND status = 'published'",
            (choice_made, story_id, number),
        )


def get_chapter(story_id: int, number: int) -> dict | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM chapters WHERE story_id = ? AND number = ?", (story_id, number)
        ).fetchone()
        return _chapter_row_to_dict(row) if row else None


def list_published_chapters(story_id: int) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM chapters WHERE story_id = ? AND status = 'published' ORDER BY number ASC",
            (story_id,),
        ).fetchall()
        return [_chapter_row_to_dict(r) for r in rows]


def get_latest_published_chapter(story_id: int) -> dict | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM chapters WHERE story_id = ? AND status = 'published' "
            "ORDER BY number DESC LIMIT 1",
            (story_id,),
        ).fetchone()
        return _chapter_row_to_dict(row) if row else None


def _chapter_row_to_dict(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "story_id": row["story_id"],
        "number": row["number"],
        "status": row["status"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "published_at": row["published_at"],
        "direction_notes": row["direction_notes"],
        "narration": row["narration"],
        "image_path": row["image_path"],
        "choice_points": json.loads(row["choice_points"]),
        "choice_made": row["choice_made"],
        "proposed_characters": json.loads(row["proposed_characters"]),
        "proposed_world_facts": json.loads(row["proposed_world_facts"]),
        "proposed_open_threads": json.loads(row["proposed_open_threads"]),
    }
