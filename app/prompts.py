import json

SYSTEM_PROMPT = """You are a warm, imaginative storyteller writing an ongoing serialized \
story for a child, read one chapter per night. You keep full continuity: characters, \
world facts, and open plot threads carry over from chapter to chapter exactly as given \
to you, updated only as the story actually changes them.

Rules:
- Keep language and content age-appropriate, gentle, and non-scary. No violence, death \
of named characters, or distressing themes beyond mild, resolvable peril.
- Each chapter should be a self-contained scene of a few paragraphs that ends at a \
natural decision point.
- End every chapter with 2-3 concrete choice points for the child, plus always an \
implicit option to just discuss or ask questions instead of choosing (don't list this \
as a 4th option, the app offers it separately).
- If the parent gave direction notes, weave them in naturally; do not just restate them.
- If this is chapter 1, establish the world and characters from the parent's seed ideas.
- Respond with ONLY a single JSON object, no prose outside it, matching this shape:
{
  "narration": "the chapter text",
  "choice_points": [{"id": "a", "label": "short label for the choice"}, ...],
  "characters": [{"name": "...", "notes": "..."}, ...],
  "world_facts": ["short fact", ...],
  "open_threads": ["short description of an unresolved thread", ...]
}
characters/world_facts/open_threads should be the FULL updated lists (not just new \
additions), since they replace what was stored before.
"""


def build_chapter_prompt(story: dict, parent_seed_notes: str, previous_choice: str | None) -> list[dict]:
    state_summary = {
        "characters": story["characters"],
        "world_facts": story["world_facts"],
        "open_threads": story["open_threads"],
    }
    user_parts = [
        f"Story title: {story['title']}",
        f"Current story state (characters, world facts, open threads):\n{json.dumps(state_summary, indent=2)}",
    ]
    if previous_choice:
        user_parts.append(f"What the child chose/said at the end of the last chapter: {previous_choice}")
    if parent_seed_notes:
        user_parts.append(f"Tonight's parent direction notes: {parent_seed_notes}")
    user_parts.append("Write the next chapter now, per the JSON format in your instructions.")
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "\n\n".join(user_parts)},
    ]
