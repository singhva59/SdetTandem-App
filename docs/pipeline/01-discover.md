# Step 1: Topic Discovery & Selection (Business & Editorial View)

> **Summary:** Step 1 decides *what* today's Short is about—making it the single biggest driver of views, retention, and subscriber growth. Right now, our pipeline optimizes for **what is loudest today**, not **what makes a viewer stop scrolling and care**.

---

## 1. Current Flow (How Topics Are Picked Today)

```mermaid
flowchart TD
    A["1. Gather Today's Stories\nTrending searches in India + news headlines"] --> B["2. Basic Safety & Noise Filter\nRemove digests, gossip, tragedies, match lives"]
    B --> C["3. Avoid Repeats\nSkip stories already covered on either channel"]
    C --> D["4. Keep Only Fresh Stories\nMust be published within the last 72 hours"]
    D --> E["5. Group & Rank by Popularity\nSource trust + search traffic + freshness + keyword match"]
    E --> F["6. Check YouTube Interest\nMeasure recent Indian views on the top 4 stories only"]
    F --> G["7. Pick Top Story for Today\nSend winner + source link to Step 2 (Script)"]
```

### What Feeds Into Each Channel Today
- **`@trendinshortsdaily`** — 3 news categories: India Top News, Entertainment, Business (plus Trending Searches in India).
- **`@trendinshortsloop`** — 5 news categories: India Top News, Tech & AI, Science, Business & Money, World (plus Trending Searches in India).

### How a Story Wins Today (In Plain Numbers)
A story climbs to #1 based on five signals:
1. **Source trust** — Trending searches in India automatically get the **highest trust score** of any source.
2. **Search volume** — Bigger search spikes push a story higher.
3. **Freshness** — Newer stories beat older ones (anything past 3 days is dropped).
4. **Topic keywords** — Bonus points if the headline contains words tied to money, tech, everyday science, or daily life.
5. **YouTube momentum** — For the top 4 stories only, recent video views in India add a boost.
*(Speculative headlines like "sources say" or "in talks" get penalized slightly. Stories covered by multiple sources get a small bonus.)*

---

## 2. Why Weak Topics Are Slipping Through (Observed Problems)

| Problem | Real Example Seen | Business Impact |
| :--- | :--- | :--- |
| **Loudness beats relevance** | Trending searches get top priority regardless of topic type, pushing random viral news past useful explainers. | Viewers swipe away because the topic doesn't affect their life. |
| **No "Why Should I Care?" test** | Dense political squabbles (*Kirti Azad whip row*), actor behind-the-scenes fluff, and fan theories slip into the top slot. | Weak hooks, low completion rate, poor repeat-viewer loyalty. |
| **Niche sports leaks through** | *West Indies Women vs Pakistan Women 2nd ODI* became a published Short even though mass Indian Shorts viewers rarely click match recaps. | Wasted daily slot and lower channel-level click-through rate. |
| **Wrong news mix on `@trendinshortsdaily`** | Entertainment makes up 1 of only 3 feeds, with no dedicated Science, Health, or Practical Tech feed. | Over-indexes on celebrity/movie rumors instead of evergreen curiosity topics. |
| **No quality floor on slow news days** | The pipeline always picks #1 from today's feed, even when *every* story that day is weak. | Forces mediocre Shorts instead of high-performing evergreen topics. |
| **Only top 4 get checked on YouTube** | A stronger explainer ranked #5–#10 never gets checked for real viewer demand. | Leaves better-performing topics on the table. |
| **Duplicate stories can sneak past** | Headlines wrapped by news aggregators aren't always matched to the original article before repeat-checking. | Risk of covering the same story twice under slightly different titles. |

---

## 3. Target Flow (What High-Performing Topic Selection Looks Like)

```mermaid
flowchart TD
    A["1. Broader High-Value Sources\nMoney, daily rules, science, health, tech, psychology, India trends"] --> B["2. Safety & Zero-Story Filter\nBlock only tragedies, miracle cures, live scorecards & digests"]
    B --> C["3. Clean Repeat Check\nMatch original story link + meaning across both channels"]
    C --> D["4. Explainer-Angle Scorecard (Top 10, Any Topic Allowed)\nRate each story on Hook, Personal Stakes, Real Angle, Visuals, Facts"]
    D --> E{"Does #1 Clear the\nQuality Bar?"}
    E -->|"Yes"| F["5. Check YouTube Demand\nConfirm real viewer curiosity in India"]
    E -->|"No (Slow News Day)"| G["5b. Pull from Evergreen Queue\nCurated money, habit, science, and hidden-rule topics"]
    F --> H["6. Hand Off Winner + Angle\n1 clear viewer question + clean takeaway for Script"]
    G --> H
```

### The 5-Point "Should We Make This Short?" Business Test
Before any story earns a daily slot, it should score well on:
1. **1-Second Hook:** Can an average viewer feel curiosity or surprise in the first line? *(e.g., "Why do you shake during a plank?" or "How much time does India lose to scrolling?")*
2. **Personal Stakes:** Does this affect their wallet, phone, health, habits, or everyday life?
3. **One Simple Idea:** Can it be explained clearly in 30–40 seconds without political backstory or jargon?
4. **Showable Visuals:** Can we picture 6–8 clear, topic-specific visuals or metaphors for it? *(No talking-head filler needed.)*
5. **Backed by Hard Facts:** Does the story have verified numbers, rules, or mechanisms—not rumors or quotes?

### Channel Positioning Choice (To Confirm Before Changing)
- **`@trendinshortsdaily`:** Everyday money, hidden rules, practical tech, and India-relevant "how this affects you" explainers.
- **`@trendinshortsloop`:** Everyday science, body/mind paradoxes, and "why does X happen?" curiosity explainers.
- **Evergreen Backup Bank:** Maintain a rolling list of 30–50 proven explainer ideas so slow news days **never** force a low-value upload.

---

## 4. Decisions Needed Before Moving to Step 1b / Code Changes
1. **Safety-only blocks + open topics:** Keep blocks strictly for tragedies, deaths, miracle cures, live scorecards, and daily digests. Allow any real topic (Sports, Politics, Entertainment, Money, Tech, Science) as long as it has a clear explainer angle (cause, rule, money math, or surprising "why").
2. **Feed rebalance:** Replace `@trendinshortsdaily`'s Entertainment feed with Science / Health / Practical Tech feeds?
3. **Evergreen backup:** Add a small curated evergreen topic list for slow news days?
4. **Quality bar:** Require a short editorial review of the top 10 candidates (instead of picking #1 by raw traffic)?
