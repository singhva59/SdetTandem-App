# Architecture & End-to-End Pipeline Flow

> **Summary:** Canonical end-to-end map of the `shorts-pipeline` (both `@trendinshortsdaily` and `@trendinshortsloop`), used to review and upgrade Short quality one stage at a time. Current branch: `feat/topic-first-visuals-and-subscribe` (includes Slice 1 topic-first visuals and `SubscribeBadge`).

---

## End-to-End Daily Flow

```mermaid
flowchart TD
    T["Step 0: Trigger / Schedule\nGitHub cron (16:00 / 16:20 IST) or cf-scheduler"] --> D["Step 1: discover\n(ingest_trends.py)"]
    D --> E["Step 1b: Source Evidence\n(fetch_article_context / Tavily)"]
    E --> S["Step 2: script\n(generate_script.py)"]
    S --> SQ["Step 2b: Content QA\n(script_quality.py, 1 rewrite)"]
    SQ --> A["Step 3: tts / audio\n(synthesize_tts.py)"]
    A --> V["Step 4: visuals\n(generate_visuals.py)"]
    V --> R["Step 5: render\n(prepare_remotion.py + Remotion)"]
    R --> Q["Step 6: qa\n(qa_validator.py + Vision QA)"]
    Q --> P["Step 7: publish & notify\n(scheduled 20:00 IST + Telegram/Discord)"]
    P --> C["Step 8: comment-today\n(post_comment_for_today)"]
```

*(CLI `--stage` choices in [run_daily.py](../src/pipeline/run_daily.py): `discover`, `script`, `tts`, `visuals`, `render`, `qa`, `publish`, `comment-today`, `all`.)*

---

## Step-by-Step Deep-Dive Checklist (Review One by One)

| Step | Files / Config | Current Behavior (Inputs → Outputs) | Known Quality Gaps | Status |
| :--- | :--- | :--- | :--- | :--- |
| **0. Trigger & Schedule** | `.github/workflows/daily-*.yml`, `infra/cf-scheduler/` | GitHub `on: schedule` runs at **`16:00 IST`** (`30 10 * * *`, daily) and **`16:20 IST`** (`50 10 * * *`, loop). `cf-scheduler` scaffold dispatches `workflow_dispatch` with `publish_mode: "scheduled"`. | GitHub `on: schedule` drifts ~4h late under queue load; `cf-scheduler` is ready to deploy once `GH_WORKFLOW_TOKEN` is set. | Cron updated & merged; CF deploy pending |
| **1. Topic Discovery (`discover`)** | `src/pipeline/ingest_trends.py`, `channels/*/feeds.yaml`, [01-discover.md](./pipeline/01-discover.md) | Pulls Google Trends IN + RSS + YouTube view velocity (`search.list <= 5/day`, 4h cache). Filters duplicates via `published_history.json` (and sibling channel history). Writes `state/topic_candidates.json`. | Still lets low-appeal/niche or dense news through (e.g., *WI-W vs PAK-W 2nd ODI*, *fan theory*, *actor BTS*, *Kirti Azad whip row*). Needs stronger personal-stakes/curiosity scoring. | Deep dive drafted ([01-discover.md](./pipeline/01-discover.md)) |
| **1b. Source Evidence** | `src/pipeline/generate_script.py` (`fetch_article_context`, `fetch_tavily_context`) | Fetches HTML article text; falls back to Tavily when `<160` chars and `TAVILY_API_KEY` is set. Stored in `story.source_evidence`. | HTML extractor includes site nav/login/footer boilerplate (seen in The Hindu & Trinidad Express runs), diluting script grounding and QA context. | Pending deep dive |
| **2. Script (`script`)** | `src/pipeline/generate_script.py`, `language_mode.py`, `channels/*/channel.yaml`, [02-script.md](./pipeline/02-script.md) | Generates structured JSON (`scenes`, `youtube_title`, `youtube_description`, `thumbnail_headline`, `pinned_comment`) using `language_mode` (`hinglish` default or `english`). Best-of-2 draft retention + 3-attempt validation-hint retry. | Forced 2-speaker Q&A feels robotic on explainer topics; Hinglish mixes Devanagari + English jargon awkwardly; endings can be flat (*"verdict pending"*). Planned: `narration_mode: "solo" \| "dialogue"` defaulting to **`solo`**, plus evaluating `english` vs `hinglish`. | Deep dive drafted ([02-script.md](./pipeline/02-script.md)) |
| **2b. Content QA** | `src/pipeline/script_quality.py` | Source-grounded LLM reviewer checks exact-quote claim support, hook, viewer consequence, progression, payoff, and filler (`>=80` score). Allows 1 feedback-driven rewrite; fingerprint-bound before TTS. | Relies on noisy `source_evidence` when HTML isn't cleaned; can still pass dry/recap scripts if factually accurate. | Pending deep dive |
| **3. Audio / TTS (`tts`)** | `src/pipeline/synthesize_tts.py`, `channels/*/channel.yaml` | Sarvam `bulbul:v4-flash` (`48kHz`, tuned `temperature=0.25`, `pitch`, `loudness`) with automatic circuit-break fallback to free `edge-tts` (or `TTS_PROVIDER=edge`). Builds word-synced `captions.json`, masters at `-14 LUFS` with ducked BGM. | Only constant ducked BGM—no beat-synced SFX cues (whoosh/pop/tick). Alternating voices break narrative flow; English vs. Hinglish voice quality comparison pending. | Pending deep dive |
| **4. Visuals (`visuals`)** | `src/pipeline/generate_visuals.py`, `channels/*/channel.yaml` | Generates `1080×1920` JPEG per scene (`Gemini Image` → `Cloudflare Flux`). Now **topic-adaptive**: no fixed desk/Bollywood/host boilerplate; character continuity only when named; strict zero-text/numbers/logos rule. | Needs a live render check to verify Flux/Gemini output quality across varied topics without text gibberish. | **Slice 1 updated** (needs live visual check) |
| **5. Render, Subtitles & Overlays (`render`)** | `src/pipeline/prepare_remotion.py`, `remotion/src/NewsShort.tsx`, `CaptionOverlay.tsx` | Renders `1080×1920` MP4 at `30fps` with Ken Burns + micro-zoom motion, fade/slide transitions, 2–4 word spring-animated bottom captions, and top-left **`SubscribeBadge`** in the last 4 seconds. | Bottom captions only—no structured top headline/kicker or animated big stat/comparison overlays (the key visual anchor seen in high-retention Shorts). | `SubscribeBadge` added; overlays pending |
| **6. QA (`qa`)** | `src/pipeline/qa_validator.py`, `run_daily.py` (Vision QA) | Programmatic QA enforces duration bounds, ordered/non-overlapping captions within audio, `1080×1920` art/thumbnail, zero `data_card`, and clean titles. Vision QA skips cleanly if Gemini quota is exhausted. | When Gemini credits are depleted, Vision QA is skipped—no automated check catches garbled text or off-topic images on Flux renders. | Pending deep dive |
| **7. Publish & Notify (`publish`)** | `src/pipeline/run_project.py`, `publish_youtube.py`, `notify.py` | Scheduled runs auto-publish `privacy=scheduled` for **`20:00 IST`** (`--allow-next-day` rollover), set `containsSyntheticMedia: true`, upload thumbnail, send Telegram/Discord preview or failure alert. Manual runs default to `dry_run`. | Engagement comment pinning still requires manual **⋮ → Pin** in YouTube Studio. | Live |
| **8. Comment (`comment-today`)** | `src/pipeline/run_daily.py`, `publish_youtube.py` | Posts English-only `pinned_comment` engagement question on today's published Short. | Pinning is not exposed by YouTube Data API v3. | Live |

---

## Module Responsibilities (`src/pipeline/`)

| Module | Responsibility | Key Invariants |
| :--- | :--- | :--- |
| `context.py` | `ChannelContext` path resolution | Parameterizes engine by `--channel` and `--project` |
| `env_loader.py` | Root `.env` & secret resolution | Shell/CI env vars always override `.env`; legacy `secrets/*.key` fallback |
| `ingest_trends.py` | Google Trends IN + RSS + YouTube view velocity | Caps YouTube `search.list` at `<=5` calls/day; excludes off-niche/seen stories via `published_history.json` |
| `language_mode.py` | Narration mode resolver | Precedence: override → `script.story.language_mode` → `channel.language_mode` → `hinglish` |
| `model_config.py` | Centralized provider model ID registry | Call-time resolution: explicit override → `channel.yaml` → env → built-in default (enforced by test) |
| `generate_script.py` | Structured Hinglish/English script & SEO metadata | Enforces duration/word/scene targets, topic-first `visual_query`, clean titles/comments (no Devanagari in title/comment, no `#shorts`) |
| `script_quality.py` | Source-grounded factual and narrative review | Checks exact source quotations plus hook, consequence, progression, payoff, and filler; fingerprint-bound before TTS |
| `synthesize_tts.py` | Sarvam AI `bulbul:v4-flash` (`48kHz`) / `edge-tts` | Applies `pronunciation_map`, tuned `temperature`/`pitch`/`loudness`, mode-aware voices, circuit-break fallback to `edge-tts`, `-14 LUFS` mastering |
| `generate_visuals.py` | Topic-adaptive `9:16` scene generation (`1080×1920` JPEG) | Varies palette/setting/framing per scene; optional character continuity only when named; zero text/numbers/logos; fails closed |
| `fetch_visuals.py` & `prepare_remotion.py` | Resolves media & builds `remotion_props.json` | Binds `MapPinsOverlay` by asset name (`cartoon_04`) |
| `qa_validator.py` | Programmatic QA (`validate_project_qa`) | Duration bounds, caption ordering/bounds, `1080×1920` assets, zero `data_card`, clean titles |
| `review_state.py` | Project-local approval fingerprints (optional tooling) | Kept for manual inspection; no longer required for live scheduled uploads |
| `run_daily.py` | Modular orchestrator (`--stage`) & `20:00 IST` guard | Scheduled runs auto-publish `scheduled` for `20:00 IST` after content/QA gates pass; duplicate guard skips existing same-day upload |
| `run_project.py` | Manual gated CLI (`init`..`gate5`, `review`, `qa`, `comment`) | `--gate all` pauses before live upload unless `--allow-upload`; `gate5` requires QA pass + non-mock |
| `publish_youtube.py` & `auth_youtube.py` | YouTube Data API v3 upload, thumbnail, comment & OAuth | Matching project-dir check; `containsSyntheticMedia: true`, `hasPaidProductPlacement: false`, preserves multi-scope refresh tokens |
| `notify.py` | Telegram & Discord notifications | Sends MP4 previews (`<=49 MB` Telegram / `<=19.5 MB` Discord), failure alerts, and Studio pin links |

---

## Provider Fallback & Quota Boundaries

- **Model Registry:** `model_config.py` is the single source of truth for Gemini/Groq/Cloudflare model IDs.
- **LLM & Visuals (`auto` mode):** Script tries Gemini → Groq (if `GROQ_API_KEY` set) → Cloudflare Workers AI with 3-attempt cumulative validation-hint retry. Images try Gemini → Cloudflare Flux.
- **TTS:** `run_daily --tts-provider {sarvam,edge,gemini}` or `TTS_PROVIDER`. On Sarvam `401`/`402`/`403`/insufficient-quota or failed `429` retry, remaining turns switch to free `edge-tts` immediately.
- **Vision QA:** Skips cleanly with a warning if Gemini quota is exhausted while keeping programmatic QA mandatory.
- **YouTube Quota:** `search.list` (`100` units/call) capped at `<=5` calls with 4h cache; `videos.insert` (`1600` units); `commentThreads.insert` (`50` units).

---

## CI Setup & Caching (`.github/actions/setup-runner/action.yml`)

- Runs on `ubuntu-24.04` with **zero `apt-get` calls**.
- Caches 4 paths via `actions/cache@v4`: `.venv`, `remotion/node_modules`, `~/.local/share/fonts`, and `~/.local/bin` (static `ffmpeg`/`ffprobe`).
