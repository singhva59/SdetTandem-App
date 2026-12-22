# Shorts Pipeline (`shorts-pipeline`)

Multi-channel `9:16` Hinglish YouTube Shorts generator and automated cloud publishing pipeline (`1080×1920`, Remotion compositor, Sarvam AI / Edge TTS, Gemini + Cloudflare Workers AI script & 2D illustration backends, programmatic/vision QA, and YouTube Data API v3 scheduling).

> **AI & Contributor Rulebooks:** Read [AGENTS.md](./AGENTS.md) and [SHORTS_PLAYBOOK.md](./SHORTS_PLAYBOOK.md) alongside each channel's `CHANNEL_GUIDE.md` before modifying scripts, voices, or visuals.

---

## Channels

| Channel | Niche & World | Characters | Target Envelope | Guide |
| :--- | :--- | :--- | :--- | :--- |
| `@trendinshortsdaily` | Timely India tech, fintech, policy & infra decodes (*Metro Tech / Editorial Desk* 2D) | **Rohan** (`curious`) + **Aanya** (`explainer`) | `22–35s` | [channels/trendinshortsdaily/CHANNEL_GUIDE.md](./channels/trendinshortsdaily/CHANNEL_GUIDE.md) |
| `@trendinshortsloop` | Everyday Indian home & street design paradoxes (*Sunlit 2D Ghibli*) | **Kabir** (`curious`) + **Meera** (`explainer`) | `25–42s` | [channels/trendinshortsloop/CHANNEL_GUIDE.md](./channels/trendinshortsloop/CHANNEL_GUIDE.md) |

---

## Repository Layout

```text
shorts-pipeline/
├── .env.example                     # Root secrets template (copy to gitignored .env)
├── AGENTS.md                        # Canonical repo & publishing rules
├── SHORTS_PLAYBOOK.md               # Shared 12-parameter Shorts optimization rubric
├── pyproject.toml                   # Python package & optional [full,dev] dependencies
├── assets/bgm/                      # Shared background music tracks
├── channels/<channel_id>/
│   ├── channel.yaml                 # Voices, TTS pronunciation_map, archetypes, rubric
│   ├── feeds.yaml                   # Google Trends + RSS sources
│   ├── CHANNEL_GUIDE.md             # Channel-specific tone & visual world
│   ├── state/published_history.json # Rolling 200-Short deduplication ledger
│   └── projects/<YYYYMMDD>_<slug>/  # Per-video isolated deliverables & metadata
├── remotion/                        # Remotion 4 compositor (NewsShort, ShortsThumb, CaptionOverlay)
├── src/pipeline/                    # Shared multi-channel Python engine
├── tests/                           # Pytest suite (unit + workflow validation)
├── docs/architecture.md             # End-to-end architecture & CI caching design
└── .github/
    ├── actions/setup-runner/        # Zero-apt composite action (.venv, node_modules, fonts, ffmpeg)
    └── workflows/daily-trendinshortsdaily.yml
```

---

## Local Setup

1. **Python & Node dependencies:**
   ```bash
   python3 -m venv .venv
   .venv/bin/pip install --upgrade pip
   .venv/bin/pip install ".[full,dev]"
   (cd remotion && npm ci && npx remotion browser ensure)
   ```
   *(Ensure `ffmpeg` and `ffprobe` are installed on `PATH`, e.g. `brew install ffmpeg` on macOS.)*

2. **Secrets & OAuth configuration:**
   - Copy [.env.example](./.env.example) to `.env` (`chmod 600`, gitignored) and fill in:
     - `SARVAM_API_KEY` (TTS)
     - `GEMINI_API_KEY` and/or `CLOUDFLARE_API_TOKEN` + `CLOUDFLARE_ACCOUNT_ID` (LLM script + 2D visuals)
     - Optional previews/alerts: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `DISCORD_WEBHOOK_URL`
   - Place your Google OAuth client file at `secrets/youtube_oauth_client.json` (`chmod 600`) and authorize each channel locally:
     ```bash
     PYTHONPATH=. .venv/bin/python -m src.pipeline.auth_youtube --channel trendinshortsdaily
     ```
     *(For unattended cloud scheduling, set your Google Cloud OAuth Consent Screen Audience to **In production** so refresh tokens do not expire every 7 days.)*

3. **Run tests:**
   ```bash
   PYTHONPATH=. .venv/bin/pytest -v
   ```

---

## Usage

### 1. Automated Daily Pipeline (`run_daily.py`)
Runs topic discovery (Google Trends + RSS + quota-capped YouTube Data API view-velocity scoring), Hinglish script generation, Sarvam TTS, 2D scene generation, Remotion rendering, QA gating, and upload/preview:

```bash
# Zero-API local smoke test (0 Cloudflare/Sarvam/Gemini/YouTube calls)
PYTHONPATH=. .venv/bin/python -m src.pipeline.run_daily --channel trendinshortsdaily --privacy dry_run --mock-ai

# Full local dry-run using real AI providers (skips YouTube upload only)
PYTHONPATH=. .venv/bin/python -m src.pipeline.run_daily --channel trendinshortsdaily --privacy dry_run

# Or run modular sequential stages individually
PYTHONPATH=. .venv/bin/python -m src.pipeline.run_daily --channel trendinshortsdaily --stage discover
PYTHONPATH=. .venv/bin/python -m src.pipeline.run_daily --channel trendinshortsdaily --stage script
PYTHONPATH=. .venv/bin/python -m src.pipeline.run_daily --channel trendinshortsdaily --stage tts
PYTHONPATH=. .venv/bin/python -m src.pipeline.run_daily --channel trendinshortsdaily --stage visuals
PYTHONPATH=. .venv/bin/python -m src.pipeline.run_daily --channel trendinshortsdaily --stage render
PYTHONPATH=. .venv/bin/python -m src.pipeline.run_daily --channel trendinshortsdaily --stage qa
PYTHONPATH=. .venv/bin/python -m src.pipeline.run_daily --channel trendinshortsdaily --stage publish --privacy dry_run
```

### 2. Manual Gate-by-Gate Workflow (`run_project.py`)
For human-reviewed Shorts under `channels/<id>/projects/<YYYYMMDD>_<slug>/`:

```bash
PYTHONPATH=. .venv/bin/python -m src.pipeline.run_project --channel trendinshortsloop --project 20261216_example --gate init
PYTHONPATH=. .venv/bin/python -m src.pipeline.run_project --channel trendinshortsloop --project 20261216_example --gate gate1
PYTHONPATH=. .venv/bin/python -m src.pipeline.run_project --channel trendinshortsloop --project 20261216_example --gate review --review-stage audio --decision approve --reviewer <your-name>
PYTHONPATH=. .venv/bin/python -m src.pipeline.run_project --channel trendinshortsloop --project 20261216_example --gate gate2
PYTHONPATH=. .venv/bin/python -m src.pipeline.run_project --channel trendinshortsloop --project 20261216_example --gate review --review-stage visuals --decision approve --reviewer <your-name>
PYTHONPATH=. .venv/bin/python -m src.pipeline.run_project --channel trendinshortsloop --project 20261216_example --gate gate3
PYTHONPATH=. .venv/bin/python -m src.pipeline.run_project --channel trendinshortsloop --project 20261216_example --gate review --review-stage captions --decision approve --reviewer <your-name>
PYTHONPATH=. .venv/bin/python -m src.pipeline.run_project --channel trendinshortsloop --project 20261216_example --gate gate4
PYTHONPATH=. .venv/bin/python -m src.pipeline.run_project --channel trendinshortsloop --project 20261216_example --gate review --review-stage final_render --decision approve --reviewer <your-name>
PYTHONPATH=. .venv/bin/python -m src.pipeline.run_project --channel trendinshortsloop --project 20261216_example --gate qa
PYTHONPATH=. .venv/bin/python -m src.pipeline.run_project --channel trendinshortsloop --project 20261216_example --gate prepare --privacy unlisted
PYTHONPATH=. .venv/bin/python -m src.pipeline.run_project --channel trendinshortsloop --project 20261216_example --gate review --review-stage packaging --decision approve --reviewer <your-name> --target-account @trendinshortsloop --privacy unlisted
PYTHONPATH=. .venv/bin/python -m src.pipeline.run_project --channel trendinshortsloop --project 20261216_example --gate gate5 --privacy unlisted
PYTHONPATH=. .venv/bin/python -m src.pipeline.run_project --channel trendinshortsloop --project 20261216_example --gate comment
```

Approvals are stored in the project's `review_state.json`, bound to the reviewed artifacts, and are **optional** tooling for manual projects — `gate5` and direct upload no longer require them (QA-pass and mock-content guards still apply). `--gate all` pauses before live upload unless `--allow-upload` is passed. `--privacy dry_run` remains non-publishing.

---

## Cloud Automation (GitHub Actions)

[.github/workflows/daily-trendinshortsdaily.yml](./.github/workflows/daily-trendinshortsdaily.yml) and [.github/workflows/daily-trendinshortsloop.yml](./.github/workflows/daily-trendinshortsloop.yml) build and auto-publish on `ubuntu-24.04`.

- **Daily builds:** Run tests, pipeline stages, QA, and save a 14-day run artifact (QA frames, reports, metadata, publish result). Scheduled runs (and Cloudflare-cron dispatches with `publish_mode=scheduled`) publish unattended with `privacy=scheduled` for the 20:00 IST release (`--allow-next-day` rolls to next-day 20:00 when the slot has passed, which is always true for the 20:17 IST loop build).
- **Publish gates:** Stage 7 publishes only after the source-grounded LLM content review, programmatic QA, and vision QA pass; a failed gate fails the run and nothing uploads. Manual runs choose visibility via `publish_mode` (`dry_run` default; `unlisted`/`scheduled`/`public` require `--auto-scheduled` semantics in-workflow).
- **Manual dry-run smoke tests:** enable `mock_ai=true` only when the build is configured for `dry_run`; mock-generated projects are refused by the live publish command.

### Required GitHub Actions Secrets
| Secret | Purpose |
| :--- | :--- |
| `SARVAM_API_KEY` | Sarvam AI `bulbul:v4-flash` Hinglish TTS |
| `GEMINI_API_KEY` | Optional Gemini script, image & vision QA |
| `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID` | Cloudflare Workers AI fallback (`llama-3.3-70b-instruct-fp8-fast` + `flux-1-schnell`) |
| `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN_DAILY` | `@trendinshortsdaily` YouTube Data API v3 upload & comments |
| `YT_REFRESH_TOKEN_LOOP` | `@trendinshortsloop` YouTube Data API v3 upload & comments |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `DISCORD_WEBHOOK_URL` | *(Optional)* Preview video & Studio pin reminders |

See [docs/architecture.md](./docs/architecture.md) for module responsibilities, QA checks, and cache design.
