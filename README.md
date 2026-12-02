# Nina Stories

An ongoing, interactive bedtime story app for kids, split into two sides:

- **Parent view** (`/parent`): a structured kickoff form (characters, setting, timeline,
  starter ideas, plot devices, plot twists held in reserve, thematic elements, style and
  tone) seeds the story. Each chapter — including Chapter 1 — is generated as a **draft**
  that the parent reviews: revise it with free-text feedback as many times as needed, or
  approve it, which **publishes** it for the kids and locks in its effect on the running
  story state.
- **Kid view** (`/kid`): only ever sees published chapters. Read tonight's chapter and
  either pick one of a few choices to steer what happens next, or just talk/ask about it
  instead. Past chapters stay in an archive so the story can be revisited any time, from
  a tablet or phone.

Every draft is generated with the full running story state (characters, world facts,
open plot threads) as context, so the story keeps continuity night after night. A
rejected or revised draft never touches that state — only publishing does.

Each chapter also gets one generated illustration of its key scene, via Cloudflare
Workers AI (flux-1-schnell, generous free tier) by default, Gemini 2.5 Flash Image
("nano banana") or any OpenAI-compatible images endpoint as alternatives. Disabled
until you set `image.enabled: true` in `config.yaml` and put credentials in the
environment — `CLOUDFLARE_ACCOUNT_ID` + `IMAGE_API_KEY` for the default provider —
never commit them to a file. If image generation fails, the chapter draft/publish
still goes through without an image rather than blocking.

## Status

Core loop works end to end: kickoff, draft/revise/publish, kid choices, illustrations,
and the archive. Deployed on docker2 (homelab). No auth, no TTS, no multi-kid support
yet.

## Running it with Docker (deployed instance)

```bash
mkdir -p data
cp config.example.yaml config.yaml   # edit as needed; enabled: true for images
# .env (chmod 600, gitignored): CLOUDFLARE_ACCOUNT_ID=... and IMAGE_API_KEY=...
docker compose up -d --build
```

`data/` (the SQLite DB and generated chapter images) and `config.yaml` are bind-mounted
from the host, so they survive container rebuilds and are never baked into the image.

## Running it locally (dev)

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
