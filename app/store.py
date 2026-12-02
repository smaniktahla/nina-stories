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
    characters TEXT NOT NULL DEFAULT '[]',
    world_facts TEXT NOT NULL DEFAULT '[]',
    open_threads TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS chapters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    story_id INTEGER NOT NULL REFERENCES stories(id),
    number INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    parent_seed_notes TEXT NOT NULL DEFAULT '',
    narration TEXT NOT NULL,
    choice_points TEXT NOT NULL DEFAULT '[]',
    choice_made TEXT,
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


def create_story(title: str, characters: list, world_facts: list, open_threads: list) -> int:
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO stories (title, created_at, characters, world_facts, open_threads) "
            "VALUES (?, ?, ?, ?, ?)",
            (title, now(), json.dumps(characters), json.dumps(world_facts), json.dumps(open_threads)),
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
        "characters": json.loads(row["characters"]),
        "world_facts": json.loads(row["world_facts"]),
        "open_threads": json.loads(row["open_threads"]),
    }


def next_chapter_number(story_id: int) -> int:
    with connect() as conn:
        row = conn.execute(
            "SELECT MAX(number) AS n FROM chapters WHERE story_id = ?", (story_id,)
        ).fetchone()
        return (row["n"] or 0) + 1


def create_chapter(
    story_id: int,
    number: int,
    parent_seed_notes: str,
    narration: str,
    choice_points: list,
) -> int:
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO chapters (story_id, number, created_at, parent_seed_notes, narration, choice_points) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (story_id, number, now(), parent_seed_notes, narration, json.dumps(choice_points)),
        )
        return cur.lastrowid


def set_chapter_choice(story_id: int, number: int, choice_made: str):
    with connect() as conn:
        conn.execute(
            "UPDATE chapters SET choice_made = ? WHERE story_id = ? AND number = ?",
            (choice_made, story_id, number),
        )


def get_chapter(story_id: int, number: int) -> dict | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM chapters WHERE story_id = ? AND number = ?", (story_id, number)
        ).fetchone()
        if row is None:
            return None
        return _chapter_row_to_dict(row)


def list_chapters(story_id: int) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM chapters WHERE story_id = ? ORDER BY number ASC", (story_id,)
        ).fetchall()
        return [_chapter_row_to_dict(r) for r in rows]


def _chapter_row_to_dict(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "story_id": row["story_id"],
        "number": row["number"],
        "created_at": row["created_at"],
        "parent_seed_notes": row["parent_seed_notes"],
        "narration": row["narration"],
        "choice_points": json.loads(row["choice_points"]),
        "choice_made": row["choice_made"],
    }
