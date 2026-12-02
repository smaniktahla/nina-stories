# Nina Stories

An ongoing, interactive bedtime story app for kids, split into two sides:

- **Parent view** (`/parent`): seed the story once, then each night optionally add a
  short direction note before generating the next chapter.
- **Kid view** (`/kid`): read tonight's chapter and either pick one of a few choices to
  steer what happens next, or just talk/ask about it instead. Past chapters stay in an
  archive so the story can be revisited any time, from a tablet or phone.

Every chapter is generated with the full running story state (characters, world facts,
open plot threads) as context, so the story keeps continuity night after night instead
of starting fresh each time.

## Status

Early scaffold — core loop (create a story, generate a chapter, make a choice, revisit
the archive) works end to end against a local OpenAI-compatible LLM endpoint. Not yet
deployed anywhere; no auth, no TTS, no multi-kid support.

## Running it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp config.example.yaml config.yaml   # edit llm.base_url / model for your setup
uvicorn app.main:app --reload --port 8930
```

Then open `http://localhost:8930/parent` to create a story and generate the first
chapter, and `http://localhost:8930/kid` to read it and make choices.

## Design notes

- Story state (characters, world facts, open threads) and all chapter text live in a
  local SQLite file at `data/stories.db`, which is gitignored. The code here is public,
  but actual story content — which may include real kids' names and personal details —
  is not committed.
- The LLM call expects a single structured JSON response (narration + choice points +
  updated story state) from any OpenAI-compatible chat completions endpoint. Swap
  `config.yaml`'s `llm` section to point at a different provider/model if needed.
