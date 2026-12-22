# YouTube Channel & Video Analytics — `@trendinshortsdaily`

> **Snapshot:** `2026-12-15T00:15:00+05:30` | **Sources:** YouTube Data API v3 & YouTube Analytics API v2 (`2025-01-01` to `2026-12-15`)
> **Machine-readable JSON:** [state/youtube_analytics.json](./state/youtube_analytics.json)
> **Metric & Reporting Notes:**
> - `Y4t7ZYfIDwE` (`13` views) and `BZEkxu69W_A` (`67` views) from `2026-12-13` lag ~24–48h in Analytics API v2 (`null` until finalized).
> - **Important YouTube Counting Definitions:** Since March 31, 2025, `views` counts every frame-1 play *and replay/loop*, whereas `engaged_views` counts viewers who stayed past the opening seconds *excluding loops and TV co-views*, and `AVD`/`APV` are computed over `engaged_views` only. Therefore `engaged_views / views` is **not** YouTube Studio's *Stayed to watch %* (`Viewed vs. swiped away`), which alongside `Shown in feed` is available only in YouTube Studio UI.
> - `traffic_sources_total` sums to `48,178` views (retaining `1,130` views from deleted videos vs `47,048` across the `27` finalized live videos).

## 1. Channel Summary & Traffic Sources
- **Totals:** `47,134` Data API views (`48,178` Analytics `traffic_sources_total` views) · `53` subscribers (`34` attributed to live videos) · `29` live public videos (`27` finalized + `2` pending).

| Traffic Source | Views | Share of Analytics Views | Engaged Views | Engaged % | Watch Time (min) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `SHORTS` | 28,000 | 58.12% | 8,905 | 31.80% | 3,555 |
| `YT_SEARCH` | 19,243 | 39.94% | 8,898 | 46.24% | 2,311 |
| `YT_CHANNEL` | 333 | 0.69% | 151 | 45.35% | 134 |
| `YT_OTHER_PAGE` | 306 | 0.64% | 126 | 41.18% | 38 |
| `SUBSCRIBER` | 106 | 0.22% | 61 | 57.55% | 15 |
| `EXT_URL` | 98 | 0.20% | 68 | 69.39% | 24 |
| `HASHTAGS` | 71 | 0.15% | 31 | 43.66% | 8 |
| `NO_LINK_OTHER` | 14 | 0.03% | 11 | 78.57% | 2 |
| `SHORTS_CONTENT_LINKS` | 3 | 0.01% | 0 | 0.00% | 0 |
| `PLAYLIST` | 2 | <0.01% | 2 | 100.00% | 0 |
| `NOTIFICATION` | 1 | <0.01% | 1 | 100.00% | 0 |
| `SOUND_PAGE` | 1 | <0.01% | 1 | 100.00% | 0 |

## 2. All 29 Live Videos (Data + Analytics)

| Video ID | Published | Dur | Cat | Views (Data) | Engaged | Engaged % | Avg Dur | APV % | SHORTS Views | YT_SEARCH Views | Likes | Subs | Title |
| :--- | :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| `Y4t7ZYfIDwE` | 2026-12-13 | 33s | 28 | 13 | *pending* | — | — | — | — | — | 1 | — | No SIM, No WhatsApp Jan 1? DoT Rule Twist 🤯 |
| `BZEkxu69W_A` | 2026-12-13 | 32s | 25 | 67 | *pending* | — | — | — | — | — | 4 | — | How FREE UPI Beat the World?! 16 Billion/Month 🤯 |
| `zu0ZDsxkY6E` | 2026-11-01 | 31s | 28 | 438 | 150 | 34.32% | 20s | 66.24% | 366 | 69 | 6 | 0 | Vande Bharat Sleeper: Varanasi to Delhi Overnight... |
| `BKY6b60v5sI` | 2026-04-11 | 24s | 24 | 572 | 66 | 11.54% | 14s | 61.48% | 561 | 7 | 4 | 0 | Deepika Paid 7x Less Than Allu Arjun?! This Is Wild 😳 |
| `zVd1YlqQ8Lk` | 2026-04-10 | 33s | 25 | 271 | 75 | 27.78% | 18s | 54.90% | 85 | 168 | 4 | 1 | She Dropped Out at 15… Now She’s YC Partner at 24 |
| `v0OnIvQaswg` | 2025-11-03 | 17s | 17 | 2,326 | 535 | 23.01% | 11s | 49.79% | 2,245 | 43 | 35 | 1 | 🇮🇳 Women’s World Cup 2025 Champions 🏆 |
| `44OLMeeFAsc` | 2025-07-25 | 9s | 25 | 3,564 | 1,248 | 35.11% | 11s | 111.48% | 1,129 | 2,354 | 15 | 2 | 25 OTT Apps Banned \| Ullu & ALTT! |
| `g3_FJ9PgUuc` | 2025-07-24 | 14s | 17 | 2,776 | 1,067 | 38.44% | 12s | 85.99% | 1,626 | 1,113 | 19 | 1 | Rishabh Pant Injured by Chris Woakes! |
| `skqEWJzbrUg` | 2025-07-23 | 11s | 25 | 10,789 | 5,563 | 51.58% | 13s | 98.76% | 1,216 | 9,461 | 145 | 3 | RIP Atheist Krishna \| Radhakrishna Panga |
| `PX2D0unEdq4` | 2025-07-09 | 35s | 25 | 664 | 326 | 49.10% | 16s | 47.20% | 631 | 12 | 14 | 0 | 72 DEAD in Himachal Pradesh \| Cloudburst Disaster! |
| `BYxH-w2d1kw` | 2025-07-08 | 17s | 25 | 819 | 319 | 38.95% | 19s | 114.46% | 789 | 12 | 10 | 1 | Trump Threatens 10% Tariff On BRICS! |
| `3m2JaUpoqTA` | 2025-07-06 | 23s | 17 | 1,201 | 324 | 26.98% | 12s | 55.67% | 1,126 | 55 | 9 | 1 | Shubman Gill \| 2nd Highest in Test History... |
| `EYEE1_vwrXU` | 2025-07-05 | 14s | 17 | 951 | 366 | 38.49% | 19s | 68.88% | 831 | 75 | 13 | 0 | RIP Tyler Wall \| MrBeast Challenge |
| `AvbZVA1jxEw` | 2025-07-05 | 15s | 25 | 2,003 | 643 | 32.10% | 14s | 49.33% | 1,766 | 169 | 19 | 0 | Soham Parekh \| "Not Greed, Just Survival" |
| `OOMfaEsgVas` | 2025-07-04 | 22s | 17 | 4,764 | 1,691 | 35.50% | 18s | 80.31% | 985 | 3,751 | 64 | 11 | RIP Diogo Jota \| Ronaldo's Reaction |
| `H5luBGEnd7E` | 2025-07-04 | 16s | 25 | 909 | 361 | 39.85% | 20s | 95.87% | 805 | 80 | 8 | 1 | Baba Charges 50 Lakh? Ramdev - Bageshwar - Akhilesh |
| `MSN_mgG8kcs` | 2025-07-04 | 30s | 17 | 852 | 459 | 53.87% | 17s | 59.01% | 822 | 25 | 14 | 0 | ODI में One Ball Rule! SL vs BAN 2025 |
| `I2CObD_qokw` | 2025-07-02 | 24s | 25 | 1,033 | 299 | 28.94% | 15s | 62.94% | 1,017 | 3 | 7 | 0 | 21 Deaths From Heart Attack! Karnataka Hassan |
| `2yKrf-hESeA` | 2025-07-02 | 34s | 25 | 996 | 533 | 53.51% | 23s | 68.65% | 590 | 353 | 11 | 3 | Air India Flight Falls 900 Feet! |
| `sJBwleJYeL0` | 2025-07-01 | 9s | 25 | 955 | 336 | 35.18% | 13s | 90.63% | 914 | 11 | 7 | 0 | 50 Lakh का सच! Dhirendra Shastri - Akhilesh |
| `JeK-VAA5xVQ` | 2025-06-30 | 17s | 25 | 443 | 39 | 8.80% | 19s | 113.63% | 429 | 6 | 6 | 0 | Ukraine पर Russia का अब तक का सबसे बड़ा हमला? |
| `9-zddmZi6yI` | 2025-06-29 | 14s | 25 | 1,882 | 504 | 26.78% | 26s | 142.16% | 1,746 | 86 | 135 | 4 | 3 मौतें, 50 घायल \| Jagannath Yatra 2025 |
| `sMnxTm1ZbD4` | 2025-06-28 | 20s | 25 | 778 | 172 | 22.11% | 19s | 96.37% | 736 | 26 | 7 | 1 | Piyush Goyal's Meet with Exporters \| Global Update |
| `jOlSsNwWPZ8` | 2025-06-27 | 15s | 25 | 2,093 | 519 | 24.80% | 12s | 86.04% | 1,973 | 74 | 16 | 1 | Vijay Mallya Back in Podcasts? \| Daily Buzz |
| `NFRudsLAius` | 2025-06-27 | 40s | 22 | 362 | 70 | 19.34% | 102s | 256.31% | 327 | 20 | 11 | 0 | Rashmika + Dhanush = ब्लॉकबस्टर? Kubera First Look! |
| `3fj0HR6G2P8` | 2025-06-26 | 48s | 25 | 316 | 136 | 43.04% | 55s | 116.42% | 287 | 7 | 8 | 0 | Delhi's AI Roads \| Rath Yatra 2025 \| ... |
| `DLXo_IC-SsM` | 2025-06-24 | 38s | 22 | 1,470 | 503 | 34.22% | 36s | 94.98% | 1,421 | 21 | 19 | 0 | US ने ईरान के Nuclear Sites पर हमला किया... |
| `6rirIndexYc` | 2025-06-24 | 42s | 25 | 1,171 | 534 | 45.60% | 37s | 88.40% | 1,118 | 11 | 15 | 1 | ईरान–इज़राइल युद्ध 2025 \| 60 सेकंड में जानिए... |
| `4bDS_3UbcuU` | 2025-06-23 | 26s | 25 | 2,668 | 1,002 | 37.56% | 21s | 80.02% | 1,431 | 1,156 | 21 | 2 | Ahmedabad Plane Crash \| 280 जानें एक मिनट में... |

## 3. Observed Patterns & What Not to Conclude Yet
- **Breaking-News Search Concentration:** Five acute breaking-news/sports clips drove **93.0% (`17,835 / 19,168`)** of live Search views (`skqEWJzbrUg` alone drove `49.4%` / `9,461`). The other `22` finalized videos earned a median of `25.5` Search views, so evergreen explainer Search demand remains untested.
- **No Linear Thresholds in Legacy Data:** Across all `27` finalized clips, `SHORTS` views stayed in a narrow `85–2,245` ceiling (median `914`) with no positive correlation to `SHORTS` engaged rate (`Spearman rho = -0.037, p = 0.854`) or `SHORTS` APV (`rho = -0.039, p = 0.847`). High `SHORTS` ER (`42.5%–53.3%`) also stalled at `287–822` views, while `8.2%–11.2%` ER clips (`n = 3`) all stalled at `85–561` views.
- **Low Subscriber Conversion on Disposable News:** `47,048` finalized views generated only `34` video-attributed subscribers (`0.72 / 1K views`, `1.91 / 1K engaged views`) and `15` shares.
- **Forensic & Measurement Boundaries (Do Not Over-Infer):**
  - `NFRudsLAius`, `3fj0HR6G2P8`, and `9-zddmZi6yI` show `761%–1,145%` APV from `5–8` `YT_CHANNEL` engaged views, inflating blended video APV—always evaluate `SHORTS` and `YT_SEARCH` separately.
  - Zero finalized data exists yet for the Dec 2026 Hinglish two-character format (`n = 0`). Do **not** lock runtime rules (`22–35s` test envelope), caption-script rules, IST upload windows, or loop rules until tracked through [docs-local/experiments/shorts-6week-tracker.md](../../docs-local/experiments/shorts-6week-tracker.md) at 72h & 14d with Studio `Shown in feed` + `Stayed to watch %`.
