# Daily Data Pipeline

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Research**: [research.md](research.md)
**Status**: Plain-language overview of the daily pipeline. Updated 2026-12-11 to match [research.md](research.md), whose figures and rules are authoritative. If this file and research.md ever disagree, research.md wins (see the constitution's precedence rule) and this file is the one to fix.
**Created**: 2026-12-09

This document describes how the app collects popular YouTube Shorts each day and turns them into the data that the feed (Story 1), "Trends" (Story 2) and the freshness notice (Story 5) use. The spec says **what** must happen. This file describes **how**, in plain terms. The technical details are in research.md R-01 to R-07 and R-13.

---

## 1. Overview

```mermaid
flowchart LR
    A[1. Refresh recent videos] --> B[2. Discover new videos]
    B --> C[3. Enrich details]
    C --> D[4. Snapshot and scores]
    D --> E[5. Assign niches]
    E --> F[6. Choose the catalog]
    F --> G[7. Check update size]
    G -->|enough videos| H[8. Trends]
    G -->|too few| X[Mark failed, keep previous update]
    H --> I[9. Publish]
    I --> J[10. Clean up]
```

| When (UTC) | What |
|---|---|
| **23:00** | The daily run starts. It builds the update for the **next** UTC day. |
| **≈ 23:15–23:30** | The update is published as soon as it passes its checks, so it is already live at 00:00 UTC as "today's update" (SC-001). |
| **23:30** | A full retry starts, only if the 23:00 run failed and quota remains. |
| **23:55** | Deadline: any run still going is marked failed, and the previous update stays live. |
| **00:15** | Clean-up of data older than 30 days. |
| **01:00** | Refresh of the YouTube data stored in saved ideas (research R-17). |

- **Daily, in batch:** collect videos, record their numbers and calculate scores and trends. This is the subject of this file.
- **Live, when a creator opens the app:** order the feed for that creator using the published scores plus their niches and behavior. See [section 5](#5-what-happens-live-not-in-this-pipeline).

---

## 2. Source and limits

- **Source:** YouTube Shorts only, through the official YouTube Data API v3 (spec Assumptions and FR-002).
- **Quota:** The default is **10,000 units a day**. A search (`search.list`) costs **100 units**. A details lookup (`videos.list`) costs **1 unit** for up to 50 videos.
  - Searching is expensive and looking up details is cheap. The pipeline therefore keeps searches to a minimum and looks up details in batches of 50.
  - The quota resets at **midnight Pacific Time**, not at UTC midnight. The 23:00 run and its 23:30 retry always fall on the same quota day, so the budget below covers both.
- **No "Shorts only" filter:** The API can't search for Shorts directly. The pipeline searches for short videos and then keeps only those that are **3 minutes or shorter**, portrait, public and embeddable (step 3, research R-03).
- **Sounds:** The API doesn't provide the audio a Short uses, so sound trends are left out for now (spec Assumptions).
- **Storage rules:** The YouTube API Services Developer Policies limit how long API data may be stored before it is refreshed or deleted. The 30-day limits in FR-004 and FR-005 are designed to fit them. The exact current wording is part of the policy review (research R-16).

### Quota budget for one run (estimate, research R-02)

| Step | Calls | Units |
|---|---|---|
| Discover (step 2): 2 searches × 8 niches | 16 | 1,600 |
| Discover (step 2): 2–4 searches with no niche | 2–4 | 200–400 |
| Refresh (step 1): up to ~5,000 recent videos ÷ 50 | ≤ 100 | ≤ 100 |
| Enrich (step 3): up to ~1,000 new videos ÷ 50 | ≤ 20 | ≤ 20 |
| Saved-idea refresh (01:00 job) | ≤ 10 | ≤ 10 |
| **Total per run** | **≈ 150** | **≈ 1,950–2,150** |

Even with a full retry (about 4,300 units), about 5,700 units stay free for manual reruns or more niches. A run stops searching if it would pass a soft limit of 8,000 units. These are estimates, to be replaced by measured figures after the first real runs.

---

## 3. Steps

### Step 1: Refresh recent videos
For every video that appeared in any of the **last 7 daily updates** (up to about 5,000), fetch its current views and likes again, 50 videos per call.
- If a video is no longer returned (deleted or made private), mark it **unavailable**. It is then removed from the feed and Trends (FR-007), but kept in creators' Ideas (FR-025).
- **Why this comes first:** A video that was popular this week is still a candidate today, and its new numbers give the growth since yesterday. Refreshing is cheap, so the catalog doesn't depend on searching alone.
- **Why only the last 7 updates:** older videos rarely return to the top, and refreshing them would waste quota.

### Step 2: Discover new videos
Run **2 searches for each of the 8 niches**, plus **2–4 searches with no niche** to find popular videos that cross over between niches (FR-016). That is about 16–20 searches in total, not per niche. Each search asks for short videos that:
- were published in the last 30 days (FR-004)
- are sorted by view count
- match the niche's search terms, such as "recipe" and "#food" for Food (the terms for each niche are in data-model.md, `niches`)

Output: a list of video IDs not yet known.

### Step 3: Enrich details
Look up each new video in batches of 50, fetching its details, duration, statistics and topics. Then:
- Keep only Shorts: **3 minutes or shorter**, portrait where the size is known, public and embeddable (research R-03).
- Extract the **hashtags** from the tags, title and description. Drop `#shorts` and `#short`, which say nothing about the content.
- Record every field listed in FR-003. The sound field stays empty because the API doesn't provide it.
- Some creators hide their like count or turn off comments. Record those counts as "unknown", not as 0.

### Step 4: Take a snapshot and calculate scores
Store one **popularity snapshot** per video for this update: views, likes, comments and the time it was taken (spec Key Entities). Then calculate:

**Daily views gained**

```
views_gained_today = views_today − views_yesterday
```

For a video seen for the first time there's no "yesterday", so use its average views per day since it was published:

```
views_gained_today ≈ views_today ÷ days_since_published
```

**Trending score (time decay)**, which favours recent growth (FR-013):

```
trending_score = Σ (d = 0..6)  views_gained[d] × 0.5^(d / half_life)
```

- `d = 0` is today, `d = 1` is yesterday, and so on, using the last 7 days.
- `half_life` is in days. **Start with 2**, so growth from 2 days ago counts half as much as today's. Tune it with real data.
- With daily data, decay works in whole days only.
- The score is also turned into a **percentile within the update** (0 to 1), so days and niches with very different view counts can be compared.

Also store **features for the later ML ranking model**: the decayed score for half-lives of 1, 2 and 4 days, growth since yesterday, likes per view, comments per view and age in days (research R-07, R-23).

### Step 5: Assign niches
Give each video one or more of the **8 niches**, using in order:
1. The search that found it (step 2)
2. Its YouTube category and topics
3. Its hashtags and caption keywords, matched against each niche's keyword list

A video can belong to more than one niche. A video that matches none of them goes into "General".

### Step 6: Choose the catalog
From all available Shorts published in the last 30 days (refreshed plus new), keep the **top 1,500 by trending score**, with **at least 40 per niche** where that many exist, so small niches don't disappear (research R-07). The number kept is the update's video count.

### Step 7: Check the size of the update
- If the video count is **less than half of the usual number** (the average of the last 7 successful updates), mark the update as **failed**. Keep the previous update live and record the failure (FR-006 and FR-032). Stop here.
- For the very first update, when there is no history, the minimum is **250 videos**.
- Usual size: **500 to 2,000 videos** (spec Assumptions).

### Step 8: Calculate trends
A **trend** is a topic (one per niche) or a hashtag used by several videos in this update (spec Key Entities). For each trend, for each niche it belongs to and for "all niches":

1. **Daily popularity**: the sum of `views_gained_today` over the videos that use it.
2. **Ranking score**: the same decay formula as step 4, applied to the trend's daily popularity over the last 7 days (FR-021).
3. **Label** (FR-022). This compares **today with the previous successful update only**, not the decayed score, so it can be checked as SC-007 requires:
   - **new**: not a trend in the previous update
   - **rising**: today's popularity is higher than in the previous update
   - **falling**: otherwise. An exact tie counts as falling, because it isn't higher
4. **7-day history**: daily popularity for each of the last 7 successful updates, or as many as exist (FR-023).
5. **Top videos**: up to 20 videos using this trend, ordered by trending score.

Ignore hashtags used by fewer than **3 videos**. This keeps one-off tags out of the list. A hashtag belongs to a niche if at least 3 of its videos are in that niche.

On the first day of data, every trend is labelled "new" and its history has one day (spec Edge Cases).

### Step 9: Publish
As soon as the checks pass (usually 23:15–23:30 UTC), switch the app to the new update **all at once**, so creators never see half-finished data (research R-05). Record a **daily update** entry with:
- the UTC day it serves and the time it was published
- whether it succeeded
- the number of videos and trends, and the quota used

The app reads "last updated" from this entry (FR-008), and the admin view shows it (FR-032). The previous update is kept as a fallback for the feed (SC-002).

### Step 10: Clean up (00:15 UTC)
- Delete snapshots older than **30 days** (FR-005).
- Remove videos published more than 30 days ago from the catalog (FR-004). Videos saved in a creator's Ideas keep their saved details (FR-025).

---

## 4. Failures and retries

| Problem | What happens |
|---|---|
| Error or timeout during the run | Retry the failed calls a few times with increasing waits. If the run still fails, a full retry starts at 23:30 UTC. |
| Quota would pass the soft limit (8,000 units) | Stop searching, keep the videos already found and continue to the size check. If that isn't enough, the update fails. |
| Too few videos (step 7) | Mark the update as failed and keep the previous update live (FR-006). |
| Still running or failed at the 23:55 UTC deadline | The update is marked failed. The app keeps showing the last good update and, from 00:00 UTC, a notice saying which day it's from (Story 5). That day counts against SC-001. |
| Publishing itself fails | The update is marked failed and the previous one stays live. A check every 5 minutes repairs any mismatch between the database and the cache (research R-05, R-06). |

---

## 5. What happens live (not in this pipeline)

When a creator opens the app, the feed for that creator is built from the published update (research R-08 to R-12):

1. **Candidates:** videos from today's update, or the previous one as a fallback (SC-002), minus videos watched in the last 7 days (FR-018) and creators marked "Not interested" (FR-019).
2. **Rank:** a fixed formula combining the trending percentile, how well each video matches the creator's recent behavior, whether it is in their niches, and how new it is. Recent signals count more than older ones (FR-013 and FR-014).
3. **Mix:** 1 in 10 videos from outside the creator's niches (FR-016), with no more than 2 in a row from one original creator or 5 in a row from one topic (FR-017).
4. **Log:** every video shown is saved with the features used to rank it, as training data for the later ML model (research R-23).

The fixed formula is the **baseline**. A trained ML model replaces it only in a later phase, once there is enough viewing data and the model has beaten the baseline offline and in an A/B test (research R-24, plan.md "Later phase: ML ranker"). Training labels follow FR-014:

| Outcome of a shown video | Grade |
|---|---|
| Saved | 4 |
| Opened original | 3 |
| Watched to the end or rewatched | 2 |
| Shown, no other signal, or watched briefly | 1 |
| Skipped within 2 seconds, or "Not interested" | 0 |

Removing an idea is **not** a negative signal: it usually means the idea was used.

---

## 6. Decided and still open

**Decided in the plan:**
- **Niches:** 8 niches plus "General" (data-model.md, `niches`).
- **Quota:** about 2,150 units per run, well within 10,000 (research R-02).
- **Schedule:** 23:00 UTC start, 23:30 retry, 23:55 deadline (research R-01).
- **Engagement details:** views, likes and comment counts are shown. Share counts are not, because YouTube doesn't provide them. Reading comments is out of scope (spec Assumptions).

**Still open:**
- **Search terms for each niche:** a starting list is in data-model.md; tune it during the first pilot week.
- **Half-life and trend threshold:** start with 2 days and 3 videos, then tune both with real data.
