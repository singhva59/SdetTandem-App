# YouTube Channel & Video Analytics — `@trendinshortsloop`

> **Snapshot:** `2026-12-15T00:15:00+05:30` | **Sources:** YouTube Data API v3 & YouTube Analytics API v2 (`2025-01-01` to `2026-12-15`)
> **Machine-readable JSON:** [state/youtube_analytics.json](./state/youtube_analytics.json)
> **Metric & Reporting Notes:**
> - `OsQppnOlJ7c` (`2026-12-14`) has live Data API stats (`8` views at snapshot), while Analytics API v2 rows lag ~24–48h (`null` until finalized).
> - `views` counts every frame-1 start *plus replays/loops*, whereas `engaged_views` excludes loops and TV co-views, and `AVD`/`APV` use `engaged_views` only. Studio's `Shown in feed` and `Stayed to watch %` (`Viewed vs. swiped away`) are not exposed in Analytics API v2 and must be logged from YouTube Studio UI.
> - `traffic_sources_total` sums to `16,382` views vs `15,001` across the `3` finalized live videos (`1,381` unattributed views: `275` from the `7` archived pruned clips + `1,106` from earlier removals).

## 1. Channel Summary & Traffic Sources
- **Totals:** `15,016` Data API views (`16,382` Analytics `traffic_sources_total` views) · `68` subscribers (`84` gross video-attributed subs vs `68` public = `-16` unsubscribes/purges) · `4` live public videos (`3` finalized + `1` pending; `7` legacy clips archived in [state/pre_cleanup_snapshot.json](./state/pre_cleanup_snapshot.json)).

| Traffic Source | Views | Share of Analytics Views | Engaged Views | Engaged % | Watch Time (min) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `SHORTS` | 10,540 | 64.34% | 5,472 | 51.92% | 1,984 |
| `YT_SEARCH` | 5,359 | 32.71% | 2,264 | 42.25% | 948 |
| `YT_CHANNEL` | 214 | 1.31% | 102 | 47.66% | 39 |
| `SUBSCRIBER` | 93 | 0.57% | 50 | 53.76% | 16 |
| `YT_OTHER_PAGE` | 79 | 0.48% | 40 | 50.63% | 13 |
| `EXT_URL` | 41 | 0.25% | 35 | 85.37% | 10 |
| `PLAYLIST` | 26 | 0.16% | 26 | 100.00% | 5 |
| `RELATED_VIDEO` | 16 | 0.10% | 14 | 87.50% | 2 |
| `NO_LINK_OTHER` | 10 | 0.06% | 6 | 60.00% | 3 |
| `NOTIFICATION` | 3 | 0.02% | 2 | 66.67% | 0 |
| `SOUND_PAGE` | 1 | 0.01% | 1 | 100.00% | 0 |

## 2. Live Video Performance

| Video ID | Published (UTC) | Dur | Cat | Views (Data) | Engaged (Analytics) | Engaged % | Avg Dur | APV % | SHORTS Views | YT_SEARCH Views | Likes | Comments | Shares | Subs | Title |
| :--- | :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| `OsQppnOlJ7c` | 2026-12-14 | 45s | 27 | 8 | *pending* | — | — | — | — | — | 1 | 1 | — | — | Apne ₹10 Coin Ke Neeche Ye Secret Mark Dekho! 🪙😱 |
| `NQQJrUi6YhU` | 2026-10-13 | 9s | 15 | 1,385 | 486 | 35.19% | 11s | 129.52% | 1,324 | 12 | 7 | 1 | 0 | 1 | An Unexpected Moment With a Monkey 🐒 #shorts |
| `KlspiFWIu6c` | 2025-07-05 | 21s | 15 | 8,217 | 4,722 | 57.47% | 19s | 89.38% | 7,847 | 228 | 367 | 5 | 23 | 78 | Cutest Cat Ever? |
| `1DgRX7Wlr5o` | 2025-07-04 | 21s | 15 | 5,411 | 2,258 | 41.78% | 24s | 110.74% | 356 | 4,924 | 34 | 0 | 7 | 5 | Weirdest Monkey Sounds? |

### Pruned Legacy Videos (`pre_cleanup_snapshot.json`)
- `WZ6sD0r-U6A` (`114` views, cat `24`), `N87g3h2mlIc` (`111` views, cat `24`), `ncT9evoMFqA` (`27` views, cat `24`), `zzEvdtmXwI0` (`10` views, cat `1`), `o_w61otDy3Y` (`6` views, cat `24`), `qryBFPoUcvY` (`4` views, cat `15`), `DwMC9NrNzeo` (`3` views, cat `24`).

## 3. Observed Patterns & What Not to Conclude Yet
- **Audience Mismatch Pivot (Cold-Start Baseline):** All `3` finalized live videos are English-titled `cat 15` (Pets & Animals) clips, and `KlspiFWIu6c` alone accounts for **`54.8%`** of finalized views and **`92.9%` (`78 / 84`)** of tracked subscribers. Treat `@trendinshortsloop` operationally as a cold-start channel for Hinglish everyday explainers while monitoring `New vs. returning viewers` and `Shown in feed` in Studio.
- **What Legacy Clips Show (Without Over-Extrapolating):** `KlspiFWIu6c` drove strong feed loyalty (`7.77%` likes/EV, `23` shares, `16.52` subs/1K EV), while `1DgRX7Wlr5o` captured `91.1%` (`4,924 / 5,404`) of its views via English Search (`"Weirdest Monkey Sounds?"`) despite low likes (`1.51%` of EV).
- **Do Not Lock Unverified Rules Yet (`n = 0` Finalized Hinglish Explainers):**
  - There is **no** proven `28–34s` vs `40–55s` optimal runtime, **no** proven algorithmic requirement for `4–7/week` re-seeding cadence, and **no** proof yet that `0.0s` seamless loops lift distribution beyond frame-1 replays.
  - Execute the **3 uploads/week** Phase 0 baseline (`26–34s` inside a `25–42s` testing envelope) and Weeks 3–6 single-variable tests in [docs-local/experiments/shorts-6week-tracker.md](../../docs-local/experiments/shorts-6week-tracker.md).
