# Channel Guide — `sdettanden` (`@sdetTanden`)

> Extends [AGENTS.md](../../AGENTS.md) and [SHORTS_PLAYBOOK.md](../../SHORTS_PLAYBOOK.md) with `sdettanden`-specific settings.

## 1. Channel Identity & Niche ("SDET, QA Process & AI in Testing — Hinglish")
- **Handle:** `@sdetTanden`
- **Promise:** Turn SDET/QA engineering updates, QA process improvements, test automation shifts, and new AI tools in software testing into crisp `22–45s` Hinglish explainers grounded in verified sources.
- **Safety Exclusions:** Acute tragedies/obituaries, unverified rumors/leaks with no hard facts, miracle cures, live scorecards, and pure celebrity gossip.
- **Narration Mode:** **`solo`** (single continuous story narrated by **Vaibhav**, `explainer`, `#38BDF8`) — no filler Q&A banter, natural spoken connectors, strong concrete payoff.
- **Language Mode:** **`hinglish`** (Hindi in Devanagari + natural English AI/tech terms; clean English titles/comments/captions).
- **Voice:** **Sarvam AI `bulbul:v4-flash` (`48000 Hz`, `shubh_enhi_companion`)** with automatic `edge-tts` fallback (`hi-IN-MadhurNeural`), mastered at `-14 LUFS / -1.0 dBTP` with ducked BGM.

## 2. Visual World & Packaging
- **Art Direction:** Topic-adaptive `9:16` (`1080×1920`) sleek 2D editorial illustrations and clean conceptual diagrams. Vary color palettes, lighting, and framing per story.
- **Zero Text in Art:** Never ask image models to render text, numbers, logos, or UI labels.
- **QA Gates (Hard-Enforced):** Source-grounded `script_qa.json` must pass (`score >= 80`, exact source quotes, matching `script_sha256`) **and** programmatic QA must pass before any live upload.
- **Packaging:** Dual-intent Roman Hinglish + English AI/tech entity title (`<=95` chars, no `#shorts` clutter in title), `category_id: "27"` (Education), **English-only** answer-first 2-line description + debate question + 5–8 relevant hashtags (NO Devanagari), `12–15` related search tags, bold `9:16` thumbnail.
- **Automation:** GitHub Actions (`.github/workflows/daily-sdettanden.yml`), scheduled daily (`13:30 IST` build → `17:00 IST` release).
