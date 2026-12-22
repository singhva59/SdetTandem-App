# `shorts-pipeline` — Canonical Repository Rulebook

> **Every new session MUST read this file first**, followed by [SHORTS_PLAYBOOK.md](./SHORTS_PLAYBOOK.md) and the target channel's `channels/<channel_id>/CHANNEL_GUIDE.md`.

## 1. Self-Contained Source of Truth & Multi-Channel Architecture
- **Root repository (Single Source of Truth):** `/Users/home/Documents/vimal-workspace/shorts-pipeline` — **all** code, configs, plans (`docs-local/plans/`), and session handoff (`docs-local/SESSION-HANDOFF.md`) live inside this folder. Never store Shorts pipeline docs or state outside `shorts-pipeline/`.
- **Shared engine:** `src/pipeline/` and `remotion/` are shared across all channels and parameterized by `--channel <channel_id>` (via `ChannelContext` in `src/pipeline/context.py`).
- **Shared root secrets & assets:** Shared API keys (`SARVAM_API_KEY`, `GEMINI_API_KEY`, `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, optional `GROQ_API_KEY`/`TAVILY_API_KEY` for script/evidence fallbacks, etc.) live in one gitignored root `.env` (`chmod 600`; template in `.env.example`), alongside `secrets/youtube_oauth_client.json` (`chmod 600`, gitignored) and shared BGM (`assets/bgm/`); channel-level `channels/<id>/secrets/` overrides root if needed.
- **Per-channel isolation:** Everything channel-specific lives under `channels/<channel_id>/`:
  - `channel.yaml` (voices, BGM map, archetypes, rubric defaults)
  - `feeds.yaml` (RSS sources)
  - `CHANNEL_GUIDE.md` (channel-specific style & visual rules)
  - `state/published_history.json` (rolling 200-Short dedupe ledger)
  - `secrets/youtube_oauth.json` (channel-specific `refresh_token`, **gitignored**, `chmod 600`)
  - `projects/<YYYYMMDD>_<slug>/` (per-video deliverables)
- **Adding a new channel:** Create `channels/<new_channel_id>/` with its own configs/secrets; never fork or duplicate `src/pipeline/`.

## 2. Project-First Folder Isolation & 5-Gate Workflow
- **Use the unified runner (`src/pipeline/run_project.py`):** Run `PYTHONPATH=. .venv/bin/python -m src.pipeline.run_project --channel <channel_id> --project <YYYYMMDD>_<slug> --gate <init|gate1|gate2|gate3|gate4|prepare|review|gate5|qa|comment|all>` instead of running individual pipeline scripts manually (`--import-dir`, `--privacy`, `--keep-metadata`).
- **Create the project folder first:** Before generating any script, audio, or visuals for a video, create `channels/<channel_id>/projects/<YYYYMMDD>_<slug>/` with `audio/`, `media/`, `qa_frames/`, and `renders/` (`--gate init`). Write all intermediate assets (`script.json`, `audio/`, `media/`, `captions.json`, `manifest.json`, `remotion_props.json`) directly inside that project folder (`--project <YYYYMMDD>_<slug>`) as each step runs rather than sharing `work/<channel_id>/`.
- **5-Gate Quality Flow (No Rushing to Upload):**
  1. **Gate 1 — Script & Voice Lock:** Finalize speaker roles (`curious` asks, `explainer` answers) and dialogue, pre-check all acronyms/brand names against `tts.pronunciation_map` (and add any new ones proactively), synthesize audio (`master_audio.m4a`), **and listen directly to `audio/turn_*.wav`** to verify natural pronunciation and transitions before visuals.
  2. **Gate 2 — Visuals & Overlays Lock:** Verify scene illustrations, map pin sizing/placement, and thumbnail via `npx remotion still` frames.
  3. **Gate 3 — Subtitles & Sync Lock:** Check caption spacing, sentence/speaker boundaries, and word timing alignment.
  4. **Gate 4 — Final Render & Package:** Render final MP4 once Gates 1–3 pass and visually verify extracted frames.
  5. **Gate 5 — SEO & Packaging Lock (Pre-Upload):** Use a dual-intent Roman Hinglish + English entity title (`<=95` chars, **no** `#shorts #shortsfeed` clutter in the title), `category_id` aligned to audience intent (`27` Education for explainers), answer-first 2-line Hinglish narrative description + engagement question + `2–3` relevant hashtags, `5–8` exact spelling/entity search tags in `metadata.json` / `metadata.txt`, and a clean `9:16` object/subject thumbnail (`2–4` bold words max, no generic `TRENDING TWIST` badge clutter), then wait for explicit upload & privacy approval.
- **Auto-publish is the scheduled path; human review is optional tooling:** Scheduled daily workflows publish unattended after the source-grounded LLM content review (`script_quality.py`, score >=80) and programmatic + vision QA pass — a failed gate fails the run and nothing uploads. `--gate review`/`review_state.json` remain available for manual projects but are **not** required by `gate5` or direct upload. `--gate all` pauses before live upload unless `--allow-upload` is passed. `dry_run` remains non-publishing, and mock-generated projects are still blocked from live upload.
- **Scheduled visibility is a 20:00 IST release:** Scheduled and Cloudflare-cron (`publish_mode=scheduled`) runs upload with `privacy=scheduled` for 20:00 IST (`--publish-at-ist 20:00 --allow-next-day`; if the slot is <10 min away/past at upload, release rolls to next-day 20:00 — always the case for the 20:17 IST loop build). Manual runs choose via `publish_mode` (dry_run default). The former `Publish Reviewed Short` workflow is removed; do not re-add a review-publish step without revising this contract.
- **Use `--mock-ai` only with `--privacy dry_run`** for zero-API smoke tests; mock-generated projects are blocked from live upload.
- **Never overwrite older approved renders** without preserving them (`ctx.timestamped_render_path()` writes to `<project>/renders/short_<engine>_<timestamp>.mp4`).
- **Final deliverables per video** inside `channels/<channel_id>/projects/<YYYYMMDD>_<slug>/`:
  - `<Clean Video Title>.mp4` (named after the video title, not `final_short_remotion.mp4`)
  - `thumbnail.jpg` (`1080×1920`)
  - `metadata.json` (`channel_id`, `video_file`, `thumbnail_file`, `youtube_title`, `youtube_description`, `tags`, `category_id`, `default_language`, `contains_synthetic_media`, `privacy_status`, `story`)
  - `metadata.txt` (human-readable mirror of title/description/tags)
  - `publish_result.json` (written by `publish_youtube.py --project-dir ...`)

## 3. Visual & Audio Non-Negotiables
- **Clean 9:16 frame & Cross-Channel Separation (Reference baseline: `channels/trendinshortsdaily/projects/20261213_upi-qa-paradox/`):**
  - Keep **each channel visually and editorially distinct** (never share identical characters, outfits, or environments across `@trendinshortsdaily` and `@trendinshortsloop` — July 2025 *Inauthentic Content* guardrail).
  - Full-screen `1080×1920` **2D illustrated scenes** (`1.5–3.0s` beats) with smooth Ken Burns zoom/pan + `1.8s` micro-zoom pulse.
  - **No** top channel/category badge (`INDIA TECH` / `@trendinshortsdaily` / `TRENDING TWIST`), **no** static top headline strip, **no** `Source:` footer, **no** `"Wait for End 🔥"` pill clutter, and **no** `data_card` downgrades.
  - **No** closing `"like / subscribe"` CTA—end cleanly on the final story payoff (zero trailing dead air; seamless `0.0s` loop only when testing loop variants).
- **Map pins:** `MapPinsOverlay` (`29px` / `34px`) must match the actual globe asset (`asset_rel.includes('cartoon_04')`), never a hardcoded `scene_index`.
- **Audio & Pronunciation Normalization:** Use **Sarvam AI (`bulbul:v4-flash`, `48000 Hz`)** code-mixed Hinglish (`shubh_enhi_ads` + `sanchita_enhi_companion`, or continuous single-pass `edge-tts` fallback) keeping Hindi in Devanagari and English words in Latin script. Never pass raw ALL-CAPS/ambiguous acronyms (`DoT`, `SIM`, `TBM`, `UPI`, `PIN`, `PAN`, `RBI`, `OTP`, `KYC`, `EMI`, `SIP`), `₹` symbols (`10 रुपये`), or ambiguous years (`उन्नीस सौ अट्ठासी` if a 4-digit year spells digit-by-digit) to TTS without mapping/testing them in `channel.yaml` `tts.pronunciation_map` or per-scene `tts_narration`—so `caption_en` stays clean English while audio speaks naturally. Master with sidechain-ducked BGM at `-14 LUFS / -1.0 dBTP`.
- **Proactive Rulebook Maintenance:** Whenever a session uncovers a recurring TTS mispronunciation, Remotion layout quirk, thumbnail contrast flaw, or workflow lesson, proactively add it to `channel.yaml` / [AGENTS.md](./AGENTS.md) / [SHORTS_PLAYBOOK.md](./SHORTS_PLAYBOOK.md) immediately without waiting to be asked.
- **Thumbnail (`ShortsThumb`):** Render hero art at `opacity: 1` with bottom-only gradient scrim and `hook_kicker` pill + headline anchored in the bottom safe area (`padding-bottom: 140px`) so faces and central subjects stay bright and uncovered.
- **Captions:** Render `2–4` words/line at `top: 1110` split on speaker changes and `. ? !` boundaries, using flexbox `columnGap: 16` + active `scale(1.04)` so words never collide (`BILLIONtransactions`).
- **Visual verification gate:** After every Remotion render, extract at least 2 frames (`ffmpeg -ss 2.5 ...` and mid-video) and inspect them visually before presenting or uploading.

## 4. Publishing, SEO & Secrets Safety
- **Metadata rules (Benchmark-Aligned):**
  - **Category by Audience Intent (Never Literal Nouns):** Set `category_id: "27"` (**Education**) for all "why/how/fact" explainers (`@Shekhaaar`, `@FACTRADAR-1888`, `@FactsMine` pattern); use `24` (Entertainment) or `1` (Film & Animation) *only* for pure fiction skits with zero factual teaching, and `25` (News & Politics) strictly for daily breaking news.
  - Use dual-intent Roman Hinglish + English entity titles (`<=95` chars, **no** `#shorts` clutter in title), answer-first 2-line Hinglish descriptions + `2–3` hashtags, and `5–8` entity/spelling tags.
  - **Measurement & Experiment Discipline:** Remember `views` counts frame-1 starts + replays, while `engaged_views` excludes loops, and `AVD`/`APV` use `engaged_views`. Always log Studio `Shown in feed` + `Stayed to watch %` alongside Analytics API at **72h** and **14d** in [shorts-6week-tracker.md](./docs-local/experiments/shorts-6week-tracker.md)—never delete & re-upload low performers (unlist only if off-niche).
  - `default_language: "hi"` for Hinglish-dominant Shorts.
  - Set `contains_synthetic_media: true` when using AI-generated 2D illustrations/TTS.
  - Upload as `unlisted` first unless explicitly instructed otherwise; attach `thumbnail.jpg` via `thumbnails.set`, auto-post `pinned_comment` via `commentThreads().insert` (`publish_youtube.py`), and remind the user to tap **⋮ → Pin** in YouTube Studio (YouTube Data API v3 cannot pin comments).
- **Secrets & Local Re-Auth:** Never commit `secrets/`, `channels/*/secrets/`, `.env`, or `work/`. To re-authorize a channel in Google Chrome (with `youtube.force-ssl` + `yt-analytics.readonly`), run `PYTHONPATH=. .venv/bin/python -m src.pipeline.auth_youtube --channel <channel_id>` (requires a Desktop OAuth client or `http://localhost:8080/` redirect URI in `secrets/youtube_oauth_client.json`).
- **Platform expansion:** Keep the source project platform-neutral and add separate adapters for YouTube, Instagram, or later destinations. Platform-specific metadata, media constraints, credentials, publishing results, and analytics must remain isolated and must not be mixed into YouTube-specific modules without an approved phase plan. Read [the roadmap and numbered phase plans](./docs-local/plans/pipeline-quality-and-platform-roadmap.md) before extending the runner. Verify current requirements from official platform documentation during implementation.
- **Approval and analytics provenance:** External publishing requires explicit human approval naming the platform, target account, and visibility/mode. Never infer approval from an existing render or metadata file. Keep missing/pending analytics distinct from zero, and record provider, metric definition, period, retrieval timestamp, and content ID. Never put credentials in project JSON, analytics, handoffs, or logs.
- **Reference channels logged:** `@FACTRADAR-1888`, `@Shekhaaar`, `@FactsMine`, `@Anymootion-yt`, `@ghiblistylestudio`, `@theghibliechoes`, `@Microwavedfeelings`, `@DreamoraTales-123`, `@AiGhibliHub`, `@shift2d`, `@TechBurner`, `@ZackDFilms`, `@financewithsharan`, `@moneytalksbyfinanciallyfree`.
