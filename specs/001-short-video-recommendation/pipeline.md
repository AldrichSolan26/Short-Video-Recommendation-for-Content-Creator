# Daily Data Pipeline

**Feature**: [spec.md](spec.md)
**Status**: Draft. This is input for `/speckit-plan`. The plan may change the details.
**Created**: 2026-12-09

This document describes how the app collects popular YouTube Shorts each day and turns them into the data that the feed (Story 1), "Trends" (Story 2) and the freshness notice (Story 5) use. The spec says **what** must happen. This file describes **how**.

---

## 1. Overview

```mermaid
flowchart LR
    A[1. Refresh catalog] --> B[2. Discover new videos]
    B --> C[3. Enrich details]
    C --> D[4. Check update size]
    D -->|enough videos| E[5. Snapshot]
    D -->|too few| X[Mark failed, keep previous update]
    E --> F[6. Assign niches]
    F --> G[7. Video scores]
    G --> H[8. Trends]
    H --> I[9. Publish]
    I --> J[10. Clean up]
```

| When | What |
|---|---|
| **22:00 UTC** | The daily run starts. |
| **23:00 UTC** | A retry starts if the first run failed. |
| **00:00 UTC** | The update is published. It becomes "today's update" (SC-001). |

- **Daily, in batch:** collect videos, record their numbers and calculate scores and trends. This is the subject of this file.
- **Live, when a creator opens the app:** order the feed for that creator using the published scores plus their niches and behavior. See [section 5](#5-what-happens-live-not-in-this-pipeline).

---

## 2. Source and limits

- **Source:** YouTube Shorts only, through the official YouTube Data API v3 (spec Assumptions and FR-002).
- **Quota:** The default is **10,000 units a day**. A search (`search.list`) costs **100 units**. A details lookup (`videos.list`) costs **1 unit** for up to 50 videos.
  - Searching is expensive and looking up details is cheap. The pipeline therefore keeps searches to a minimum and looks up details in batches of 50.
  - The quota resets at **midnight Pacific Time**, not at UTC midnight. A run and its retry between 22:00 and 00:00 UTC both use the same quota day, so the budget below leaves room for one retry.
- **No "Shorts only" filter:** The API can't search for Shorts directly. The pipeline searches for short videos and then keeps only those that are **3 minutes or shorter** (step 3).
- **Sounds:** The API doesn't provide the audio a Short uses, so sound trends are left out for now (spec Assumptions).
- **Storage rules:** Check the YouTube API Services Developer Policies on how long API data may be stored and when it must be refreshed. The 30-day limits in FR-004 and FR-005 are designed to fit them, but confirm this during planning.

### Quota budget for one run (estimate)

| Step | Calls | Units |
|---|---|---|
| Refresh catalog (step 1): up to about 30,000 known videos ÷ 50 | ~600 | ~600 |
| Discover (step 2): about 10 niches × 4 searches + 10 general searches | ~50 | ~5,000 |
| Enrich (step 3): up to about 2,500 new candidates ÷ 50 | ~50 | ~50 |
| **Total** | | **~5,650** |

This leaves about 4,000 units for one retry of the discovery step. If more niches are added, either ask Google for a higher quota or run fewer searches per niche.

---

## 3. Steps

### Step 1: Refresh the catalog
For every video already in the catalog that was published in the last 30 days, fetch its current views and likes again.
- If a video is no longer returned (deleted or made private), mark it **unavailable**. It is then removed from the feed and Trends (FR-007), but kept in creators' Ideas (FR-025).
- **Why this comes first:** A video that was popular yesterday is still a candidate today. Its new numbers give the growth since yesterday.

### Step 2: Discover new videos
For each niche, search for short videos that:
- were published in the last 30 days (FR-004)
- are sorted by view count
- match the niche's search terms, such as "recipe" and "#food" for Food

Also run a few searches with no niche, to find popular videos that cross over between niches (FR-016).

Output: a list of video IDs not yet in the catalog.

### Step 3: Enrich details
Look up each new video in batches of 50, fetching its details, duration, statistics and topics. Then:
- Keep only videos that are **3 minutes or shorter**.
- Extract the **hashtags** from the title and description.
- Record every field listed in FR-003. The sound field stays empty because the API doesn't provide it.
- Some creators hide their like count. Record it as "unknown", not as 0.

### Step 4: Check the size of the update
Count the videos that are still available (refreshed plus newly found).
- If the count is **less than half of the usual number** (the average of the last 7 successful updates), mark the update as **failed**. Keep the previous update live and record the failure (FR-006 and FR-032). Stop here.
- Usual size: **500 to 2,000 videos** (spec Assumptions).

### Step 5: Take a snapshot
Store one **popularity snapshot** per video for today's UTC day: views, likes and the time it was taken (spec Key Entities).

Calculate each video's **daily views gained**:

```
views_gained_today = views_today − views_yesterday
```

For a video seen for the first time there's no "yesterday", so use its average views per day since it was published:

```
views_gained_today ≈ views_today ÷ days_since_published
```

### Step 6: Assign niches
Give each video one or more niches, using in order:
1. The search that found it (step 2)
2. Its YouTube category and topics
3. Its hashtags and caption keywords, matched against a list of words for each niche

A video can belong to more than one niche. A video that matches none of them goes into "General".

### Step 7: Calculate video scores (time decay)
Each video gets a **trending score** that favours recent growth (FR-013):

```
trending_score = Σ (d = 0..6)  views_gained[d] × 0.5^(d / half_life)
```

- `d = 0` is today, `d = 1` is yesterday, and so on, using the last 7 days.
- `half_life` is in days. **Start with 2**, so growth from 2 days ago counts half as much as today's. Tune it offline.
- With daily data, decay works in whole days only.

Also store the inputs as **features for the ML ranking model** later: the decayed score for several half-lives (1, 2 and 4 days), growth since yesterday, likes per view and age in days.

### Step 8: Calculate trends
A **trend** is a hashtag or topic used by several videos in today's update (spec Key Entities). For each trend, and for each niche it belongs to:

1. **Daily popularity**: the sum of `views_gained_today` over the videos that use it.
2. **Ranking score**: the same decay formula as step 7, applied to the trend's daily popularity over the last 7 days (FR-021).
3. **Label** (FR-022). This compares **today with the previous update only**, not the decayed score, so it can be checked as SC-007 requires:
   - **new**: not a trend in the previous update
   - **rising**: today's popularity is higher than in the previous update
   - **falling**: today's popularity is lower than in the previous update
4. **7-day history**: daily popularity for each of the last 7 days, or as many as exist (FR-023).
5. **Top videos**: the videos using this trend, ordered by `trending_score`.

Ignore hashtags used by fewer than **3 videos**. This keeps one-off tags out of the list. Tune the threshold.

On the first day of data, every trend is labelled "new" and its history has one day (spec Edge Cases).

### Step 9: Publish
Switch the app to the new update **all at once**, so creators never see half-finished data. Record a **daily update** entry with:
- the UTC date and the time it was published
- whether it succeeded
- the number of videos and trends

The app reads "last updated" from this entry (FR-008), and the admin view shows it (FR-032).

### Step 10: Clean up
- Delete snapshots older than **30 days** (FR-005).
- Remove videos published more than 30 days ago from the active catalog (FR-004). Videos saved in a creator's Ideas keep their saved details (FR-025).

---

## 4. Failures and retries

| Problem | What happens |
|---|---|
| Error or timeout during the run | Retry the failed calls a few times with increasing waits. If the run still fails, retry the whole run at 23:00 UTC. |
| Quota used up | Mark the update as failed and keep the previous update live. Record the reason. |
| Too few videos (step 4) | Mark the update as failed and keep the previous update live (FR-006). |
| Still failed at 00:00 UTC | The app shows the last good update with a notice saying which day it's from (Story 5). Today's update counts against SC-001. |

---

## 5. What happens live (not in this pipeline)

When a creator opens the app, the feed for that creator is built from the published update:

1. **Candidates:** videos from today's update, or the previous one as a fallback (SC-002), minus videos watched in the last 7 days (FR-018) and creators marked "Not interested" (FR-019).
2. **Rank:** `trending_score` combined with how well each video matches the creator's niches and recent behavior. Recent signals count more than older ones (FR-013 and FR-014).
3. **Mix:** about 1 in 10 videos from outside the creator's niches (FR-016), with no more than 2 in a row from one original creator or 5 in a row from one topic (FR-017).

At first, rank with a fixed formula, which also gives a **baseline**. Replace it with a trained ML model once there's enough viewing data. Training labels follow FR-014, from strongest to weakest:

| Signal | Label |
|---|---|
| Save | strong positive |
| "Not interested" | strong negative |
| Watched to the end or rewatched | positive |
| Watched briefly | weak negative |
| Skipped within 2 seconds | negative |
| Removed from Ideas | **not a negative**: it usually means the idea was used |

---

## 6. Open questions for planning

- **Niche list and search terms:** which niches the app offers at launch, and the search terms and hashtags for each one.
- **Quota:** whether 10,000 units is enough once the niche list is final, or whether a higher quota is needed.
- **Half-life and trend threshold:** start with 2 days and 3 videos, then tune both with real data.
- **Engagement details:** whether to show comment counts or shares (see [pending-changes.md](pending-changes.md)).
