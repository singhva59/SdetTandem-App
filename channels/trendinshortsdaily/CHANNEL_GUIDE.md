# Channel Guide — `trendinshortsdaily`

> Extends [AGENTS.md](../../AGENTS.md) and [SHORTS_PLAYBOOK.md](../../SHORTS_PLAYBOOK.md) with `trendinshortsdaily`-specific settings.

## 1. Channel Identity & Niche ("Everyday India Decodes")
- **Handle:** `@trendinshortsdaily`
- **Promise:** Simple, talkable India stories decoded into an immediate personal takeaway (*"Does this matter to me?"*) — everyday money and rules, scams/cyber safety, practical tech, viral myths checked against facts, and high-stakes explainers with a clear cause, rule, or money angle.
- **Safety Exclusions:** Acute obituaries/tragedies/self-harm, medical miracle cures, live scorecards/broadcast links, multi-story roundups, and unverified rumor hot takes (*"AI Personas Related to Sensitive Topics"* monetization risk). Any real topic is eligible when it has a clear, verified explainer angle.
- **Narration Mode (from `channel.yaml`):**
  - Default **`solo`**: One continuous spoken story narrated by **Aanya (`explainer`, `#12B5CB`)**—no Q&A banter, no bullet-point cold starts, natural spoken connectors between scenes, memorable closing takeaway (never *"verdict pending"*).
  - Optional **`dialogue`**: Alternating 2-speaker format (`Rohan` + `Aanya`) when explicitly enabled.
- **Language Mode (from `channel.yaml`):** Default clean **`hinglish`** (Hindi in Devanagari + natural English nouns; avoid stiff corporate/legal jargon). Optional **`english`**.
- **Voice:** **Sarvam AI `bulbul:v4-flash` (`48000 Hz`)** (`sanchita_enhi_companion` for Aanya; `shubh_enhi_companion` for Rohan when in dialogue mode; shared `secrets/sarvam.key`), mastered with ducked BGM (`assets/bgm/tech_drive.mp3`) at `-14 LUFS / -1.0 dBTP` (`edge-tts` fallback: `hi-IN-SwaraNeural` / `hi-IN-MadhurNeural`).

## 2. Visual World & Packaging
- **Art Direction (Topic-Adaptive):** Crisp full-bleed `9:16` editorial illustration or clean visual diagram matching the story's **real subject, setting, action, or metaphor**. Vary color palette, lighting, camera angle, and people naturally across topics and scenes—do **not** force a studio desk, fixed color palette, or recurring hosts unless the story calls for them.
- **Zero Text in Art:** Never ask the image generator to draw text, numbers, scores, signs, charts with labels, or brand logos.
- **Story-Flow Visual Arc:** `(1) 0–2s Visual Hook/Tension` → `(2) Connected Mechanism & Twist Reveals` → `(3) Final Takeaway Frame`.
- **Clean Frame:** Compact `SubscribeBadge` only in the last 4 seconds (top-left safe zone); no static top headline strip, no `Source:` footer, no `"Wait for End 🔥"` pill, and no `data_card` downgrades.
- **Visual QA:** Generated scene art and thumbnail must be `1080×1920`, and caption timing must remain within audio duration.
- **Search + Thumbnail Packaging:** Dual-intent Roman Hinglish + English entity title (`<=95` chars, **no** `#shorts` clutter in title), answer-first 2-line description + `2–3` hashtags, `5–8` spelling/entity tags, and bold `9:16` custom thumbnail (`2–4` words max).
- **Cadence:** Scheduled daily (`16:00 IST` build → `20:00 IST` release), logged at `72h` and `14d` in [shorts-6week-tracker.md](../../docs-local/experiments/shorts-6week-tracker.md).
