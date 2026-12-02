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
    seed_characters TEXT NOT NULL DEFAULT '[]',  -- original kickoff cast, for "start over"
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
    image_passage TEXT,  -- the text last used to generate image_path, for one-click retry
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


# Additive schema changes only (new nullable/defaulted columns). Keep this in sync
# with SCHEMA above whenever a column is added, so an existing database (real story
# data, not just a fresh install) picks it up via ALTER TABLE instead of needing to
# be wiped. Column removal/rename/type changes aren't handled here.
EXPECTED_COLUMNS = {
    "stories": [
        ("title", "TEXT NOT NULL DEFAULT ''"),
        ("created_at", "TEXT NOT NULL DEFAULT ''"),
        ("setting", "TEXT NOT NULL DEFAULT ''"),
        ("timeline", "TEXT NOT NULL DEFAULT ''"),
        ("starter_ideas", "TEXT NOT NULL DEFAULT ''"),
        ("plot_devices", "TEXT NOT NULL DEFAULT ''"),
        ("plot_twists", "TEXT NOT NULL DEFAULT ''"),
        ("thematic_elements", "TEXT NOT NULL DEFAULT ''"),
        ("style_and_tone", "TEXT NOT NULL DEFAULT ''"),
        ("chapter_length", "TEXT NOT NULL DEFAULT 'medium'"),
        ("seed_characters", "TEXT NOT NULL DEFAULT '[]'"),
        ("characters", "TEXT NOT NULL DEFAULT '[]'"),
        ("world_facts", "TEXT NOT NULL DEFAULT '[]'"),
        ("open_threads", "TEXT NOT NULL DEFAULT '[]'"),
    ],
    "chapters": [
        ("status", "TEXT NOT NULL DEFAULT 'draft'"),
        ("created_at", "TEXT NOT NULL DEFAULT ''"),
        ("updated_at", "TEXT NOT NULL DEFAULT ''"),
        ("published_at", "TEXT"),
        ("direction_notes", "TEXT NOT NULL DEFAULT ''"),
        ("narration", "TEXT NOT NULL DEFAULT ''"),
        ("image_path", "TEXT"),
        ("image_passage", "TEXT"),
        ("choice_points", "TEXT NOT NULL DEFAULT '[]'"),
        ("choice_made", "TEXT"),
        ("proposed_characters", "TEXT NOT NULL DEFAULT '[]'"),
        ("proposed_world_facts", "TEXT NOT NULL DEFAULT '[]'"),
        ("proposed_open_threads", "TEXT NOT NULL DEFAULT '[]'"),
    ],
}


def _migrate_columns(conn: sqlite3.Connection):
    for table, columns in EXPECTED_COLUMNS.items():
        existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
        for name, ddl in columns:
            if name not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")
                if table == "stories" and name == "seed_characters":
                    # Best effort for stories that already existed: we don't know
                    # the true original cast anymore, so seed from the current
                    # (possibly drifted) characters rather than leaving it empty.
                    conn.execute(
                        "UPDATE stories SET seed_characters = characters WHERE seed_characters = '[]'"
                    )


def init_db():
    with connect() as conn:
        conn.executescript(SCHEMA)
        _migrate_columns(conn)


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
                plot_twists, thematic_elements, style_and_tone, chapter_length,
                seed_characters, characters)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                title, now(), setting, timeline, starter_ideas, plot_devices,
                plot_twists, thematic_elements, style_and_tone, chapter_length,
                json.dumps(characters), json.dumps(characters),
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
        "seed_characters": json.loads(row["seed_characters"]),
        "characters": json.loads(row["characters"]),
        "world_facts": json.loads(row["world_facts"]),
        "open_threads": json.loads(row["open_threads"]),
    }


def restart_story(
    story_id: int,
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
):
    """Wipe all chapters and reset the story's seed fields/state to whatever the
    parent confirms on the (pre-filled) kickoff form - which may be the original
    values unchanged, or edits the parent made before restarting."""
    if get_story(story_id) is None:
        raise ValueError("Story not found")
    with connect() as conn:
        conn.execute("DELETE FROM chapters WHERE story_id = ?", (story_id,))
        conn.execute(
            """UPDATE stories SET
                 title = ?, setting = ?, timeline = ?, starter_ideas = ?,
                 plot_devices = ?, plot_twists = ?, thematic_elements = ?,
                 style_and_tone = ?, chapter_length = ?,
                 seed_characters = ?, characters = ?,
                 world_facts = '[]', open_threads = '[]'
               WHERE id = ?""",
            (
                title, setting, timeline, starter_ideas, plot_devices, plot_twists,
                thematic_elements, style_and_tone, chapter_length,
                json.dumps(characters), json.dumps(characters), story_id,
            ),
        )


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


def reopen_latest_chapter(story_id: int, number: int):
    """Move a published chapter back to draft so the parent can revise/republish it
    before the kids read it. Only valid for the single most recent chapter (number
    must equal the highest chapter number for this story), and only when no other
    draft is already pending."""
    if get_draft_chapter(story_id) is not None:
        raise ValueError("A draft is already pending for this story")

    with connect() as conn:
        row = conn.execute(
            "SELECT MAX(number) AS n FROM chapters WHERE story_id = ?", (story_id,)
        ).fetchone()
        if row["n"] != number:
            raise ValueError("Only the most recent chapter can be reopened")

        cur = conn.execute(
            "UPDATE chapters SET status = 'draft', published_at = NULL, updated_at = ? "
            "WHERE story_id = ? AND number = ? AND status = 'published'",
            (now(), story_id, number),
        )
        if cur.rowcount == 0:
            raise ValueError("Chapter not found or not published")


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
    image_passage: str | None = None,
) -> int:
    ts = now()
    with connect() as conn:
        cur = conn.execute(
            """INSERT INTO chapters
               (story_id, number, status, created_at, updated_at, direction_notes,
                narration, image_path, image_passage, choice_points, proposed_characters,
                proposed_world_facts, proposed_open_threads)
               VALUES (?, ?, 'draft', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                story_id, number, ts, ts, direction_notes, narration, image_path,
                image_passage, json.dumps(choice_points), json.dumps(proposed_characters),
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
    image_passage: str | None = None,
):
    with connect() as conn:
        conn.execute(
            """UPDATE chapters SET
                 updated_at = ?, direction_notes = ?, narration = ?, image_path = ?,
                 image_passage = ?, choice_points = ?, proposed_characters = ?,
                 proposed_world_facts = ?, proposed_open_threads = ?
               WHERE story_id = ? AND number = ? AND status = 'draft'""",
            (
                now(), direction_notes, narration, image_path, image_passage,
                json.dumps(choice_points), json.dumps(proposed_characters),
                json.dumps(proposed_world_facts), json.dumps(proposed_open_threads),
                story_id, number,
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


def set_chapter_image(story_id: int, number: int, image_path: str | None, image_passage: str):
    with connect() as conn:
        conn.execute(
            "UPDATE chapters SET image_path = ?, image_passage = ?, updated_at = ? "
            "WHERE story_id = ? AND number = ?",
            (image_path, image_passage, now(), story_id, number),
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
        "image_passage": row["image_passage"],
        "choice_points": json.loads(row["choice_points"]),
        "choice_made": row["choice_made"],
        "proposed_characters": json.loads(row["proposed_characters"]),
        "proposed_world_facts": json.loads(row["proposed_world_facts"]),
        "proposed_open_threads": json.loads(row["proposed_open_threads"]),
    }
