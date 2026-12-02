import json

SYSTEM_PROMPT = """You are a warm, imaginative storyteller writing an ongoing serialized \
story for a child, read one chapter per night. You keep full continuity: characters, \
world facts, and open plot threads carry over from chapter to chapter exactly as given \
to you, updated only as the story actually changes them.

This is a DRAFT for the parent to review before it's shown to the child. The parent may \
ask for changes before approving it, so write your best attempt but don't worry about \
getting it perfect on the first try.

Rules:
- Keep language and content age-appropriate, gentle, and non-scary. No violence, death \
of named characters, or distressing themes beyond mild, resolvable peril.
- Respect the story's style/tone and thematic elements guidance throughout, not just in \
chapter 1.
- Plot devices and plot twists are material the PARENT wants available to draw on across \
the story — use them where they fit naturally, don't force all of them into one chapter, \
and don't telegraph a twist before it's time.
- Each chapter should be a self-contained scene that ends at a natural decision point.
Spend minimal effort on internal reasoning so most of your output budget goes to the
actual chapter.
- End every chapter with 2-3 concrete choice points for the child, plus always an \
implicit option to just discuss or ask questions instead of choosing (don't list this \
as a 4th option, the app offers it separately).
- If the parent gave direction notes for tonight, weave them in naturally; do not just \
restate them.
- If this is chapter 1, establish the world and characters from the parent's seed ideas.
- If this is NOT chapter 1, you will be given the previous chapter's actual ending text. \
Continue DIRECTLY from that exact moment - same scene, same beat, picking up where it \
left off. Do not restart the premise, re-establish the setting as if new, or have \
already-met characters meet again for the first time. If no choice was recorded, resolve \
the previous chapter's unresolved moment yourself in a natural way rather than opening a \
new, unrelated scene.
- Also write a short, vivid visual description of this chapter's single key moment, for
an image generator to illustrate: concrete appearance of the characters present and the
setting, what's happening, and the mood. No dialogue, no text/signs/labels to render,
just what a viewer would see in a storybook illustration.
- Respond with ONLY a single JSON object, no prose outside it, matching this shape:
{
  "narration": "the chapter text",
  "image_prompt": "visual description of this chapter's key moment, for an illustrator",
  "choice_points": [{"id": "a", "label": "short label for the choice"}, ...],
  "characters": [{"name": "...", "notes": "..."}, ...],
  "world_facts": ["short fact", ...],
  "open_threads": ["short description of an unresolved thread", ...]
}
characters/world_facts/open_threads should be the FULL updated lists (not just new \
additions), since they replace what was stored before.
"""


CHAPTER_LENGTH_GUIDANCE = {
    "short": "roughly 250-400 words (a short picture-book-style chapter)",
    "medium": "roughly 600-900 words (a typical early-reader chapter, like a Magic "
              "Tree House chapter)",
    "long": "roughly 1200-1800 words (a longer middle-grade-style chapter)",
}


def _seed_block(story: dict) -> str:
    lines = []
    if story.get("setting"):
        lines.append(f"Setting: {story['setting']}")
    if story.get("timeline"):
        lines.append(f"Timeline: {story['timeline']}")
    if story.get("starter_ideas"):
        lines.append(f"Starter ideas: {story['starter_ideas']}")
    if story.get("plot_devices"):
        lines.append(f"Plot devices available to use: {story['plot_devices']}")
    if story.get("plot_twists"):
        lines.append(f"Plot twists available to use (parent's reserve, pace them out): {story['plot_twists']}")
    if story.get("thematic_elements"):
        lines.append(f"Thematic elements to keep present: {story['thematic_elements']}")
    if story.get("style_and_tone"):
        lines.append(f"Style and tone: {story['style_and_tone']}")
    return "\n".join(lines)


def build_passage_image_prompt(passage: str, characters: list) -> str:
    """Build an image-generation prompt from an actual passage of chapter text the
    parent selected, rather than a separate abstract summary the writing model
    invents - that summary step is where content drift (wrong scene) and species
    drift (wrong animal) were creeping in."""
    char_lines = [
        f"{c.get('name', '')}: {c.get('notes', '')}" for c in characters if c.get("name")
    ]
    parts = [f"Illustrate this exact scene: {passage.strip()}"]
    if char_lines:
        parts.append(
            "Characters appearing, exact species and appearance - do not substitute "
            "different animals or people: " + "; ".join(char_lines)
        )
    return "\n".join(parts)


def build_chapter_prompt(
    story: dict,
    direction_notes: str,
    previous_choice: str | None,
    previous_narration: str | None = None,
    revision_feedback: str | None = None,
    previous_draft_narration: str | None = None,
) -> list[dict]:
    state_summary = {
        "characters": story["characters"],
        "world_facts": story["world_facts"],
        "open_threads": story["open_threads"],
    }
    length_guidance = CHAPTER_LENGTH_GUIDANCE.get(
        story.get("chapter_length", "medium"), CHAPTER_LENGTH_GUIDANCE["medium"]
    )
    user_parts = [
        f"Story title: {story['title']}",
        f"Target chapter length: {length_guidance}.",
        _seed_block(story),
        f"Current story state (characters, world facts, open threads):\n{json.dumps(state_summary, indent=2)}",
    ]
    if previous_narration:
        user_parts.append(f"The previous chapter's actual ending text (continue directly from here):\n{previous_narration}")
    if previous_choice:
        user_parts.append(f"What the child chose/said at the end of the last published chapter: {previous_choice}")
    elif previous_narration:
        user_parts.append(
            "No choice was recorded for the previous chapter - resolve its ending yourself "
            "in a natural way rather than opening an unrelated scene."
        )
    if direction_notes:
        user_parts.append(f"Tonight's parent direction notes: {direction_notes}")

    if revision_feedback and previous_draft_narration:
        user_parts.append(f"Your previous draft of this chapter:\n{previous_draft_narration}")
        user_parts.append(f"The parent's feedback on that draft — revise accordingly: {revision_feedback}")
    else:
        user_parts.append("Write the next chapter now, per the JSON format in your instructions.")

    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "\n\n".join(p for p in user_parts if p)},
    ]
