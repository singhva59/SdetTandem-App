# Step 2: Script & Storytelling (Business & Editorial View)

> **Summary:** Step 1 chooses a story with a clear explainer angle. Step 2 decides whether the viewer **stays past second 2, finishes the Short, and shares it**. Even a strong topic dies if the script sounds like a dry news summary or a forced cartoon Q&A.

---

## 1. Current Flow (How Scripts Are Written Today)

```mermaid
flowchart TD
    A["1. Topic + Raw Source Page\nWinner from Step 1 + article text (may include site nav/login noise)"] --> B["2. Forced 2-Speaker Format\nAlways alternates Curious vs Explainer every single line"]
    B --> C["3. Default Hinglish Output\nOften mixes Devanagari + awkward English jargon"]
    C --> D["4. Strict Length & Format Check\nWord count, scene count, title/comment rules (up to 3 tries)"]
    D --> E["5. Source-Grounded Content Review\nChecks claims against source + basic story quality (1 rewrite)"]
    E --> F{"Passed Quality Bar?"}
    F -->|"Yes"| G["Hand Off Script to Step 3 (Audio/TTS)"]
    F -->|"No"| H["Drop Topic / Try Next Candidate"]
```

### What's Working Well Today
- **Fact-checking guardrail:** Claims are checked against real source quotes so the pipeline avoids inventing fake numbers.
- **Mobile-friendly pacing:** Fixed short lines keep the video tight (`22–42s`).
- **Best-of-2 draft safety:** Keeps the stronger draft instead of throwing away a good topic on the first hiccup.

### Why Our Scripts Still Lose Viewers (Observed Problems)

| Problem | Real Example Seen | Business Impact |
| :--- | :--- | :--- |
| **Forced 2-speaker Q&A feels fake** | Awkward filler questions just to alternate turns (*"And what did X say about Y's password row?"*). | Sounds scripted and slows momentum—viewers drop off mid-video. |
| **Cluttered Hinglish** | Mixing Hindi script with stiff English legal/corporate terms (*"disqualification petition आई"*, *"Dubai login credentials question किए"*). | Harder to listen to, harder to read on mute, weaker TTS delivery. |
| **Flat news-recap endings** | *"verdict pending है!"* or *"job is not done!"* | Zero emotional payoff—viewers don't feel rewarded for watching till the end, lowering replays and shares. |
| **Noisy source input** | Full website menus, login prompts, and cookie/subscribe text get mixed into the article facts. | Wastes writer focus and makes fact-checking noisier. |
| **No everyday analogy or mid-video pull** | Just lists facts in order instead of making an abstract rule feel obvious in 1 line. | Feels like reading a headline aloud—no "aha!" moment. |

---

## 2. Target Flow (How Scroll-Stopping Scripts Work)

```mermaid
flowchart TD
    A["1. Clean Source Facts Only\nStrip website menus, login & footer clutter first"] --> B["2. Choose Narration Mode\nDefault: Solo Narrator | Option: 2-Speaker Dialogue"]
    B --> C["3. Pick Language Mode\nPure clear English (test first) OR natural everyday Hinglish"]
    C --> D["4. Write 5-Beat Story Arc\n0-2s Hook → Tension → Clear Mechanism/Analogy → Mid-Hook → Memorable Payoff"]
    D --> E["5. Pair Visual Idea per Line\nEach line describes a concrete topic-specific scene (zero text in art)"]
    E --> F["6. Quality & Fact Gate\nSimple words, zero fluff, verified facts, strong ending line"]
    F --> G["Hand Off to Step 3 (Audio/TTS)"]
```

### The 5-Beat Structure (Borrowed from Both Reference Shorts)
1. **0–2s Hook (Instant "You" or Contrast):** Start directly with a relatable question or bold contrast (*"Why do you shake when you plank?"* / *"Not by the British—by Reels"*). Zero greetings.
2. **Stakes / Tension:** Show *why* it happens or *how big* the impact is with 1 concrete number or consequence.
3. **Simple Mechanism + Analogy:** Explain the real cause in plain everyday language—translate jargon into something anyone can picture (*"like holding a heavy bag without moving it"*).
4. **Mid-Video Re-Hook (optional for 35s+):** Re-open curiosity halfway (*"Now, what happens if you do this every day?"*).
5. **Memorable Payoff (Final Line):** Leave a crisp reframe viewers remember and share—never *"let's wait and see."*

---

## 3. Two Strategic Choices (Pros & Cons)

### A. Solo Narrator (Default) vs. 2-Speaker Dialogue (Option)

| Mode | Pros | Cons |
| :--- | :--- | :--- |
| **Solo Narrator (start here)** | Faster pacing, zero filler questions, feels like a confident expert (matches both reference Reels), easier for TTS to sound natural. | Slightly less variety if a video drags past 45 seconds without strong visuals. |
| **2-Speaker Dialogue (keep as option)** | Great for myth-busting or playful everyday debates where one person voices the common wrong guess. | Wastes half the scenes on setup questions on straight explainers; harder to keep two AI voices sounding equally natural. |

### B. English vs. Hinglish Audio

| Mode | Pros | Cons |
| :--- | :--- | :--- |
| **English (recommended to test first)** | Clean single script for subtitles, smoother AI voices right now, higher RPM & broader curiosity/tech/money appeal. | Smaller reach among Hindi-only Tier-2/3 viewers. |
| **Hinglish (keep as option)** | Bigger mass-India reach for everyday street/home/culture stories. | Current mixed-script news phrasing sounds stiff; acronyms and jargon hurt both voice flow and reading speed. |

---

## 4. Decisions Needed Before Moving to Step 3 (Audio) / Code Changes
1. **Clean source text first:** Strip website navigation/login/footer clutter before writing and reviewing scripts.
2. **Default to Solo Narrator:** Add a simple switch (`solo` vs `dialogue`), starting with **`solo`** as the default.
3. **Language test:** Switch `@trendinshortsdaily` to **`english`** first while `@trendinshortsloop` stays `hinglish` (clean real-world A/B test over 10–14 Shorts)?
4. **Upgrade the story ending rule:** Reject flat news endings like *"verdict pending"* or *"only time will tell"* in favor of a clear viewer takeaway.
