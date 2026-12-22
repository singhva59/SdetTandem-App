# Channel Guide — `trendinshortsloop`

> Extends [AGENTS.md](../../AGENTS.md) and [SHORTS_PLAYBOOK.md](../../SHORTS_PLAYBOOK.md) with `trendinshortsloop`-specific settings.

## 1. Channel Identity & Positioning ("Everyday Design, Science & Curiosity Explainers")
- **Handle:** `@trendinshortsloop`
- **Promise:** The hidden engineering, science, or mechanism behind ordinary Indian objects and everyday experiences viewers can notice right after watching (coins, currency notes, rail ballast, pressure cooker valves, ceiling fans, LPG cylinders, ATM rooms, body/habit paradoxes).
- **Safety Exclusions:** Acute obituaries/tragedies/self-harm, medical miracle cures, live scorecards/broadcast links, multi-story roundups, and unverified hot takes. Any real topic is eligible when it has a clear, verified explainer angle.
- **Narration Mode (from `channel.yaml`):**
  - Default **`solo`**: One continuous spoken story narrated by **Meera (`explainer`, `#12B5CB`)**—open on a surprising question, flow naturally with spoken connectors between scenes, test the common guess against the real mechanism, and land a memorable object-grounded payoff.
  - Optional **`dialogue`**: Alternating 2-speaker banter (`Kabir` + `Meera`) when explicitly enabled.
- **Language Mode (from `channel.yaml`):** Default clean **`hinglish`** (Hindi in Devanagari + natural English nouns; avoid stiff jargon). Optional **`english`**.
- **Voice:** **Sarvam AI `bulbul:v4-flash` (`48000 Hz`)** (`sanchita_enhi_companion` for Meera; `shubh_enhi_ads` for Kabir when in dialogue mode), mastered with ducked BGM (`assets/bgm/tech_drive.mp3`) at `-14 LUFS / -1.0 dBTP` (`edge-tts` fallback).

## 2. Visual World & Packaging
- **Art Direction (Topic-Adaptive):** Crisp full-bleed `9:16` editorial illustration, tactile object close-up, or clean visual diagram matching the story's **real object, environment, and mood**. Vary color palette, lighting, camera angle, and people naturally across topics and scenes—do **not** force a locked palette or recurring hosts unless the story calls for them.
- **Zero Text in Art:** Never ask the image generator to draw text, numbers, scores, signs, charts with labels, or brand logos.
- **Clean Frame:** Compact `SubscribeBadge` only in the last 4 seconds (top-left safe zone); no static top headline strip, no `Source:` footer, and no `"Wait for End 🔥"` clutter.
- **Visual QA:** Generated scene art and thumbnail must be `1080×1920`, and caption timing must remain within audio duration.
- **Search + Thumbnail Packaging:** Dual-intent Roman Hinglish + English title (**no** `#shorts #shortsfeed` clutter in title), curiosity question in opening 2 description lines + `2–3` hashtags, `5–8` spelling/entity tags, and clean `9:16` zoomed hero thumbnail (`2–3` bold words max, **no** generic `"TRENDING TWIST"` badge).
- **Cadence & Project Isolation:** Scheduled daily (`16:20 IST` build → `20:00 IST` release), logged at `72h` and `14d` in [shorts-6week-tracker.md](../../docs-local/experiments/shorts-6week-tracker.md).
