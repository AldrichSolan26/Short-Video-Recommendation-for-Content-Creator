# Research: Daily Trending Short-Video Feed for Content Creators

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Pipeline notes**: [pipeline.md](pipeline.md)
**Date**: 2026-12-10

This document resolves every open technical question for the plan. Each entry gives the **Decision**, the **Rationale** and the **Alternatives considered**. The tech stack was fixed by the product owner (see [plan.md](plan.md), Technical Context), so the entries below cover how the fixed stack is used, not whether to use it.

Where this document differs from [pipeline.md](pipeline.md) (a draft input), this document wins. The differences are listed in [R-21](#r-21-changes-from-pipelinemd).

---

## R-01. Daily schedule and timeline

**Decision**: One Celery Beat schedule, all times UTC:

| Time (UTC) | Task | Purpose |
|---|---|---|
| 23:00 | `ingestion.run_daily_batch` | Main run. Builds the batch for the next UTC day. |
| 23:30 | `ingestion.retry_if_failed` | Starts one full retry only if the 23:00 run ended `failed` and quota remains. |
| 23:55 | `ingestion.enforce_deadline` | Any batch still `running` is marked `failed` (`reason=deadline_exceeded`). The previous active batch stays. |
| 00:15 | `maintenance.cleanup` | Deletes snapshots older than 30 days, drops videos older than 30 days from the catalog, retires Redis keys of batches that are neither active nor previous. |
| 01:00 | `maintenance.refresh_saved_snapshots` | Refreshes API-derived fields in saved ideas older than 25 days (see R-17). |
| every 5 min | `maintenance.reconcile_catalog_cache` | Makes sure the Redis active-catalog pointer matches PostgreSQL (see R-06). |

A batch built in the 23:00 run is labelled with `batch_date = next UTC day` and is activated as soon as it passes validation (usually 23:15–23:30). It is therefore "today's update" at 00:00 UTC (SC-001).

**Rationale**: The 23:00 start is a fixed constraint. An estimated run (≈ 2,150 quota units, ≈ 150 API calls with batching; breakdown in R-02) takes 5–15 minutes, so a single full retry still fits before 00:00. Replace these estimates with measured figures after the first real runs. The YouTube quota resets at midnight Pacific Time (08:00 UTC in winter, 07:00 UTC in summer), so the 23:00 run and its 23:30 retry always fall on the same quota day; the budget in R-02 covers both.

**Alternatives considered**:
- *22:00 start with 23:00 retry* (pipeline.md): more slack, but rejected because the 23:00 start time is a fixed product constraint.
- *Hold the batch until exactly 00:00 and activate on a timer*: adds a second scheduled step that can fail on its own, and gives no user benefit. Rejected.

---

## R-02. YouTube Data API v3 quota strategy (10,000 units/day)

**Decision**: Spend search quota sparingly and look up details in batches of 50.

| Step | Endpoint | Calls | Units |
|---|---|---|---|
| Discover: 2 queries per niche × 8 niches | `search.list` (100 units each) | 16 | 1,600 |
| Discover: cross-niche queries (no niche terms) | `search.list` | 2–4 | 200–400 |
| Refresh: videos that appeared in any of the last 7 batches (≤ ~5,000) ÷ 50 | `videos.list` (1 unit each) | ≤ 100 | ≤ 100 |
| Enrich: new candidate IDs (≤ ~1,000) ÷ 50 | `videos.list` | ≤ 20 | ≤ 20 |
| Saved-idea refresh (R-17) | `videos.list` | ≤ 10 | ≤ 10 |
| **Total per run** | | **≈ 150** | **≈ 1,950–2,150** |

The **15–20 `search.list` calls are a total for the run**, not per niche. 15–20 per niche would cost 12,000–16,000 units across 8 niches and break the daily limit.

Search parameters: `part=id`, `type=video`, `videoDuration=short` (under 4 minutes), `order=viewCount`, `publishedAfter=now-30d`, `maxResults=50`, `q=<niche query>`, `regionCode` and `relevanceLanguage` from configuration. `videos.list` parameters: `part=snippet,contentDetails,statistics,topicDetails,status,player`, `id=<50 comma-separated IDs>`, `maxHeight=640`, used for the portrait check in R-03.

Every API call goes through a `QuotaLedger`, a Redis counter keyed by the Pacific-time quota day, that records units *before* a call. A run that would cross `QUOTA_SOFT_LIMIT` (default 8,000) stops discovery, keeps the videos it already has and goes on to validation. If that is not enough, the batch fails validation.

Worst case with a retry: 2 × 2,150 = 4,300 units, so about 5,700 units stay free for manual reruns and growth (for example, more niches).

**Rationale**: Search is 100× the price of a details lookup. Videos that were popular in the last 7 days are refreshed through the cheap `videos.list` and stay candidates, so the catalog does not depend on search alone. Up to 20 searches × 50 results gives about 1,000 candidates; after the Shorts filter and de-duplication, about 600–1,200 new videos plus the refreshed ones fills a 500–2,000 video batch.

**Alternatives considered**:
- *`videos.list?chart=mostPopular`* (1 unit): returns regular long-form videos, mostly not Shorts, and is limited to a few categories. Used only as an optional, cheap extra source behind a flag.
- *Paginating search (`pageToken`)*: each page is another 100 units. Rejected in favour of more distinct queries.
- *Ask Google for a quota increase*: possible later. Not needed for 8 niches.

---

## R-03. Detecting Shorts

**Decision**: A video counts as a Short if all of these hold:
1. `contentDetails.duration` ≤ 180 seconds (Shorts can be up to 3 minutes).
2. When `player.embedHeight` and `player.embedWidth` are returned, height > width (portrait). If they are not returned, rule 1 alone decides.
3. `status.embeddable == true` (it must play in our IFrame player) and `status.privacyStatus == "public"`.

Hashtags come from `snippet.tags` plus `#tags` parsed from the title and description, lower-cased, without the `#`, and de-duplicated. `#shorts` and `#short` are dropped as noise.

**Rationale**: The API has no "is Short" flag. Duration plus aspect ratio is the best signal available inside the API terms. Asking for the `player` part costs no extra units. Non-embeddable videos cannot be shown in the feed at all.

**Alternatives considered**: Requesting `youtube.com/shorts/{id}` and checking for a redirect. Rejected: it is scraping outside the API and not permitted (FR-002).

---

## R-04. Collector adapter pattern

**Decision**: The ingestion layer depends only on an abstract `BaseCollectorAdapter`. The pipeline never imports a platform SDK.

```text
BaseCollectorAdapter (abstract)
├── platform: ClassVar[str]                      # "youtube"
├── discover(niche: NicheQuery, since: datetime, budget: QuotaLedger) -> list[str]
├── fetch_details(ids: Sequence[str], budget) -> list[CollectedVideo]       # batches internally
├── refresh_stats(ids: Sequence[str], budget) -> RefreshResult              # found + missing IDs
├── is_short(video: CollectedVideo) -> bool
└── build_original_url(platform_video_id: str) -> str

YouTubeShortsAdapter(BaseCollectorAdapter)       # pilot
FixtureCollectorAdapter(BaseCollectorAdapter)    # seed_demo_data + tests, no network, no quota
# later: TikTokAdapter, ReelsAdapter
```

`CollectedVideo` is a platform-neutral Pydantic model holding every FR-003 field. Adapters are registered in `ingestion/adapters/registry.py` and picked from `COLLECTOR_ADAPTERS` (default `youtube_shorts`; `fixture` in local and test). `videos.platform` and `(platform, platform_video_id)` uniqueness keep data from different platforms apart.

**Rationale**: FR-001 requires that more platforms can be added without changing what creators see. The fixture adapter also makes the full pipeline run locally and in CI without spending quota.

**Alternatives considered**: One module per platform with `if platform == ...` branches. Rejected: every new source would touch the pipeline.

---

## R-05. Batch lifecycle and atomic activation

**Decision**: Each run creates one `ingestion_batches` row and moves it through a strict state machine (full diagram in [data-model.md](data-model.md#ingestion_batches)):

```text
running ──validate ok──▶ ready ──activate──▶ active ──next batch activated──▶ retired
   │                        │
   └──error / too few───────┴──▶ failed
```

Validation, run after the Shorts filter and catalog selection:
- `expected = average(video_count)` over the last 7 batches whose status is `active` or `retired`.
- The batch fails if `video_count < 0.5 × expected` (FR-006), with `failure_reason = "below_threshold"` and both numbers stored in `stats`.
- First run ever (no history): the batch fails if `video_count < MIN_FIRST_BATCH` (default 250).
- Any unhandled exception, quota exhaustion or the 23:55 deadline also gives `failed`.

All rows for a batch (`video_snapshots`, `trend_snapshots`) are written while the batch is `running` and are invisible to readers. Every read query is scoped by the **active batch ID**, never by "latest row".

Activation (`activation.activate_batch(batch_id)`), in this order:
1. Load the batch into Redis under new, batch-specific keys (R-06). Check the loaded count equals `video_count`.
2. One PostgreSQL transaction: `UPDATE … SET status='retired'` on the current `active` row; `UPDATE … SET status='active', activated_at=now()` on the new row. A partial unique index (`WHERE status='active'`) makes two active batches impossible.
3. One Redis `MULTI/EXEC`: `SET catalog:previous <old>`, `SET catalog:active <new>`, then `PUBLISH catalog:activated <new>`.

If step 1 or 2 fails, the batch is marked `failed` and the old batch stays active in both stores. If step 3 fails after step 2 committed, the 5-minute reconciler (R-06) repairs Redis from PostgreSQL, so PostgreSQL is always the source of truth.

**Rationale**: Readers switch between two complete batches in one pointer flip and never see half-written data (pipeline step 9). Scoping by batch ID makes the "keep the last successful batch" rule automatic.

**Alternatives considered**: A `published` flag on each video row (too easy to leave half-switched); table swapping with `ALTER TABLE … RENAME` (heavy locks, awkward with foreign keys).

---

## R-06. Active catalog in Redis (1,000 CCU, `/feed` scoring under 50 ms)

**Decision**: Two layers.

1. **Redis 7.4 (shared, source of truth for hot data)**
   - `catalog:active` → active batch ID; `catalog:previous` → previous successful batch ID (needed for SC-002 and the fallback in R-11).
   - `catalog:{batch_id}:videos` → HASH `video_id` → msgpack `CatalogEntry` (card fields + scoring features: `trend_norm`, `primary_niche`, `niche_ids`, `hashtags`, `channel_id`, `published_at`, `views_gained_24h`, `growth_pct`).
   - `catalog:{batch_id}:by_niche:{niche_id}` → ZSET `video_id` by `trending_score` (pre-sorted candidate lists).
   - `catalog:{batch_id}:global` → ZSET of all videos by `trending_score`.
   - `catalog:{batch_id}:meta` → HASH (`batch_date`, `activated_at`, `video_count`).
   - Batch keys have no TTL while the batch is active or previous; `maintenance.cleanup` deletes older ones.
2. **In-process mirror (per API worker)**: on each `/feed` request the worker does one `GET catalog:active` (≈ 0.2 ms). If the ID differs from its mirror, it reloads the batch with `HGETALL` + `ZRANGE` (≈ 2 MB for 2,000 videos, under 100 ms, once per worker per day) behind an asyncio lock. It also listens on `catalog:activated` to reload early.

Scoring then runs on in-memory Python objects: at most 2,000 candidates × a handful of float operations, measured target **p95 < 50 ms** for candidate generation + scoring + re-ranking, and **p95 < 150 ms** for the full `/feed` response.

Memory: ~1 KB per entry × 2,000 × 2 batches ≈ 4 MB in Redis, plus ≈ 4 MB per API worker. Negligible.

**Rationale**: Meets the constraint of keeping the full active catalog in Redis RAM, avoids PostgreSQL on the hot path, and avoids pulling 2 MB from Redis on every request at 1,000 CCU.

**Alternatives considered**: Query PostgreSQL for each feed page (a join over 2,000 rows with per-user filters, 20–80 ms under load, too close to budget); fetch all entries from Redis on every request (≈ 2 MB × 15 req/s of extra network traffic, with no benefit over a version-checked mirror).

---

## R-07. Video trending score (batch, time decay)

**Decision**: As in pipeline step 7:

```text
views_gained[d] = views[d] − views[d+1]            (first sighting: views ÷ max(1, days_since_published))
trending_score  = Σ_{d=0..6} max(0, views_gained[d]) × 0.5^(d / HALF_LIFE_DAYS)     HALF_LIFE_DAYS = 2
trend_norm      = percentile rank of trending_score within the batch  (0..1)
views_gained_24h = views_gained[0]                  (shown as "+N views since the previous update")
growth_pct      = views_gained[0] / views[1]       (null on first sighting, i.e. no previous update to compare with)
```

Extra features stored in `video_snapshots.features` (JSONB) for a later ML ranker: `score_hl1`, `score_hl2`, `score_hl4`, `like_rate = likes/views` (null if likes are hidden), `comment_rate = comments/views` (null if comments are off), `age_days`, `views_gained_24h`. The comment count comes from the same `statistics` part of `videos.list`, so it costs no extra quota.

**Catalog selection**: from all available Shorts published within 30 days (refreshed + new), keep the top `CATALOG_MAX` (default 1,500) by `trending_score`, with at least `NICHE_FLOOR` (default 40) per niche if available. Its size is the `video_count` used in R-05.

**Rationale**: Percentile normalisation makes the score comparable between days and niches with very different view volumes (comedy vs. travel). The niche floor keeps small niches from disappearing.

**Alternatives considered**: Raw view counts (favours old viral videos, against FR-013); log-scaled views (still not comparable across batches).

---

## R-08. Feed ranking formula

**Decision**: For creator `u` and candidate `v`:

```text
score(u, v) = 0.45 · trend_norm(v)
            + 0.30 · affinity(u, v)            ∈ [-1, 1]
            + 0.20 · niche_match(u, v)         1 if v shares a niche with u's chosen niches, else 0
            + 0.05 · recency(v)                1 − age_days/30
            + ε                                 jitter ∈ [0, 0.02], seeded by (user, session) for stable pages
```

`affinity(u, v) = tanh( Σ_k profile[k] · match(v, k) / 3 )` over keys `topic:<niche>`, `tag:<hashtag>` and `creator:<channel_id>`, each read with lazy time decay (R-09).

Weights live in configuration (`RANKING_WEIGHTS`) so they can be tuned without a release. Every served item is logged with its full feature vector, `score` and `reason` in `served_items` (R-23). This gives the **baseline** that a trained model will later be compared with, and the training data for that model (R-24).

**Rationale**: A fixed linear formula is transparent, easy to test against the acceptance scenarios and good enough for the pilot. It meets FR-013 because both `trend_norm` (time-decayed growth) and `affinity` (time-decayed behavior) are weighted by recency.

**Alternatives considered**: A learning-to-rank model from day one (no training data yet); collaborative filtering (at 1,000 users the interaction matrix is too sparse to beat content signals).

---

## R-09. Interest profile and in-session updates (`/events/batch`)

**Decision**:
- **Signal weights (FR-014)**, applied to every key of the video (topic niches, hashtags, creator):

  | Event | Weight | Notes |
  |---|---|---|
  | `save` (sent by `POST /ideas`) | +3.0 | strongest positive |
  | `not_interested` | −3.0 | also adds the creator to the blocklist (R-12) |
  | `view` with `watch_ratio ≥ 0.9`, or `loop_count ≥ 1` (watched to the end / rewatched) | +1.5 | |
  | `view` with `2 s ≤ watch_ms` and `watch_ratio < 0.3` (watched briefly) | −0.3 | weak negative |
  | `skip` (`watch_ms < 2,000`) | −0.6 | negative but not strong, per the "rapid swiping" edge case |
  | `open_original` | +1.0 | |
  | removing an idea (`DELETE /ideas/{id}`) | 0 | **not** a negative: the idea was probably used |

  Hashtag keys get half weight, creator keys a quarter weight, so one video does not dominate.
- **Lazy decay**: each profile entry stores `(value, updated_at)`. Reading applies `value × 0.5^(age_hours / 168)` (7-day half-life), and writing applies decay first, then adds the new weight. Values are clamped to [−10, 10]. The profile keeps at most 300 keys and drops the smallest absolute values first.
- **Storage**: authoritative copy in `interest_profiles.weights` (JSONB) in PostgreSQL. A hot copy lives in Redis `user:{id}:profile` (HASH, TTL 24 h), loaded on first use.
- **Flow**: the client buffers events and sends `POST /events/batch` every 5 swipes, every 10 seconds or when the page is hidden, and **at once** after `not_interested`. In one request the server de-duplicates by `client_event_id`, inserts `viewing_events`, updates the Redis profile and the PostgreSQL row (`profile_version += 1`), updates the 7-day history (R-11) and the impression counter (R-12), and returns `blocked_channel_ids` plus `refresh_recommended`.
- **Next page**: the client asks for the next `/feed` page when 3 unseen items remain in its buffer, so the next 10 videos are always ranked with the updated profile (FR-015). `refresh_recommended=true` (after a strong signal) tells the client to drop its unplayed buffer beyond `index + 2` and fetch a new page.

**Rationale**: Profile updates are small and synchronous (well under 20 ms), so the next page always reflects the last batch of behavior. Lazy decay needs no nightly job.

**Alternatives considered**: Recomputing the profile from all events per request (O(history)); streaming through Kafka or Redis Streams (unnecessary at ~25 event requests/s).

---

## R-10. Re-ranking rules: diversity, exploration, cold start

**Decision**: After scoring, a greedy re-ranker fills each page of `limit` slots (default 10) in order, carrying state from earlier pages through the feed session (`feed:session:{sid}` in Redis, TTL 6 h: last 5 served `channel_id`/`primary_niche`, served IDs and a position counter).

For each slot, the first candidate in score order that passes every hard rule:
1. **Creator run**: not a 3rd consecutive video from the same `channel_id` (FR-017).
2. **Topic run**: not a 6th consecutive video with the same `primary_niche` (FR-017).
3. **Blocklist**: `channel_id` not blocked (R-12).
4. **History**: not watched in the last 7 days and not already served in this session (FR-018).

**Exploration slot (FR-016)**: global positions `p` with `p mod 10 == 7` are filled from candidates **outside** the creator's niches (for creators with no niches: outside their top-3 affinity topics), picking the highest `trend_norm`. Result: 1 in 10.

**Niche share (SC-004, Story 4 scenario 2)**: for creators with niches, at least 6 of every 10 non-exploration slots must come from their niches while in-niche candidates remain (fallback in R-11).

**Cold start for creators who skipped niche selection (FR-020)**: while the session position < 10 and the profile is empty, the page is built by **round-robin over niches**: sort niches by their best `trend_norm`, take the top video of each of the top 5 niches, then continue the round-robin. That gives at least 4 distinct topics in the first 10 whenever ≥ 4 niches have videos (always true with 8 niches and the niche floor in R-07). The general rules above still apply.

**Rationale**: Greedy constrained selection is O(slots × candidates), deterministic and easy to prove against the acceptance criteria in unit tests.

**Alternatives considered**: MMR or determinantal point process diversification (good for soft diversity, but they don't guarantee the hard "max 2 / max 5" rules).

---

## R-11. Candidate fallbacks and 7-day watch history

**Decision**:
- **Watch history**: Redis ZSET `user:{id}:seen` (`video_id` → last impression epoch seconds). On each write: `ZADD`, then `ZREMRANGEBYSCORE` for entries older than 7 days, `EXPIRE 8d`. If Redis loses it, it is rebuilt from `viewing_events` of the last 7 days on next use.
- **Exceptions to FR-018**: swiping back (the client replays its own buffer and calls nothing), opening from a trend (`GET /trends/{id}` returns its top videos without filtering) and opening from Ideas (uses the saved snapshot) never check the history.
- **Candidate tiers**, used in order until the page is full:
  1. Active batch, in the creator's niches, unseen.
  2. Active batch, related niches (`niches.related_niche_ids`), unseen — *"niche has few videos today"*.
  3. Active batch, any niche, unseen (most popular overall).
  4. Previous successful batch (`catalog:previous`), unseen — first step of *"seen every video"*.
  5. Active batch, **seen**, ordered by oldest `last_seen` first — the restart step of *"seen every video"*. The 7-day exclusion is lifted only here.
  Each item carries `reason` (`niche`, `related_niche`, `popular`, `exploration`, `cold_start`, `previous_batch`, `rewatch_oldest`). Tiers 1–4 only use the last 2 successful batches (SC-002).
- If all tiers are empty (only possible with an empty catalog), `/feed` returns `503 CATALOG_UNAVAILABLE`.

**Rationale**: Implements the two fallback edge cases in a fixed, testable order without ever returning an empty feed.

**Alternatives considered**: Bloom filter for history (no exact removal or ordering by last-seen, which tier 5 needs).

---

## R-12. "Not interested" 20-video creator blocklist

**Decision**: "Next 20 videos" counts videos actually **shown**, not served.
- `user:{id}:impressions` — an INCR counter, increased by each `impression` event.
- `user:{id}:blocked_channels` — HASH `channel_id` → `impressions_at_block + 20`.
- A channel is blocked while `impressions < expiry`. Expired entries are deleted when read.
- The `not_interested` event is flushed at once. Its response returns `blocked_channel_ids`, and the client removes that creator's videos from its local buffer, including the preloaded `index + 1` and `index + 2` slides (otherwise an already-preloaded video could break SC-008).
- A matching row is written to `viewing_events` so the blocklist can be rebuilt if Redis is lost.

**Rationale**: Counting impressions is the only way to guarantee "the next 20 videos shown" (SC-008 at 100%). Counting served items would let the block run out early when pages are fetched but not watched.

**Alternatives considered**: A time-based block (e.g. 1 hour): does not match the "next 20 videos" wording.

---

## R-13. Trends computation

**Decision**: As in pipeline step 8, per batch:
- Trend kinds: `topic` (one per niche), `hashtag` (used by ≥ `TREND_MIN_VIDEOS` = 3 videos in the batch) and `sound` (only if an adapter supplies `sound`; YouTube does not, so none in the pilot).
- For each trend, and for each niche scope (`niche_id` = null means "all niches"):
  - `daily_popularity = Σ views_gained_24h` of its videos in the batch.
  - `ranking_score` = the R-07 decay over the last 7 days of `daily_popularity`.
  - `label` compares `daily_popularity` with the previous **successful** batch's value for the same trend and scope: missing → `new`; greater → `rising`; otherwise → `falling`. An exact tie is labelled `falling` (it is not higher) and logged; with sums of view gains it is practically impossible.
  - `top_video_ids` = up to 20 IDs by `trending_score`.
  - `change_pct` vs. the previous batch.
- A hashtag belongs to a niche scope if at least 3 of its videos are in that niche.
- `history_7d` for `/trends/{id}` is read from `trend_snapshots` joined to the last 7 successful batches (fewer if fewer exist; first day = one point, label `new`).
- `GET /trends` results are cached in Redis per `(batch_id, niche_id, kind)` until the next activation.

**Rationale**: The label comparison uses only the two most recent successful updates, so SC-007 can be checked exactly; the ranking uses decay, as FR-021 requires.

---

## R-14. Authentication: Auth.js v5 in front, FastAPI issues JWTs

**Decision**:
- **FastAPI owns user accounts** (the `users` and `auth_identities` tables) and issues its own tokens:
  - Access token: JWT, `HS256` (a separate `BACKEND_JWT_SECRET`), 15-minute lifetime, claims `sub`, `role`, `sid`, `exp`, `iat`, `jti`.
  - Refresh token: opaque random 256-bit value, only its SHA-256 hash stored in `refresh_tokens`, 30-day lifetime, rotated on each use; reusing a revoked token revokes the whole family.
- **Auth.js v5 (Next.js) is the sign-in UI and session layer**:
  - *Credentials provider*: `authorize()` calls `POST /auth/login` from the Next.js server.
  - *Google provider*: in the `signIn` callback, the Google `id_token` is sent to `POST /auth/oauth/google`; the backend checks it against Google's public keys (`aud` = our client ID, `email_verified` = true) and links or creates the user.
  - Both store `{access_token, refresh_token, expires_at}` in the Auth.js **encrypted JWT session cookie** (`session.strategy = "jwt"`). The `jwt` callback refreshes through `POST /auth/refresh` 60 s before expiry.
  - Browser code gets the access token from `useSession()` and calls FastAPI directly with `Authorization: Bearer <token>`. CORS allows only the frontend origin.
- Passwords: Argon2id (`argon2-cffi`), minimum 10 characters. Password reset: single-use token, hashed, 1-hour lifetime, sent by e-mail through an SMTP provider (Mailpit locally).
- Terms (FR-030): `POST /auth/register` requires `accept_terms=true` and `terms_version`. Google sign-ups create the user with `terms_accepted_at = null`; protected endpoints then return `403 TERMS_NOT_ACCEPTED` until `PATCH /me` sends `accepted_terms_version`.
- Rate limits on `/auth/*`: 10 requests/min per IP and per e-mail (Redis token bucket).

**Rationale**: Auth.js v5 session tokens are encrypted JWE using Auth.js internals; checking them in Python would tie the backend to Auth.js. With backend-issued JWTs the REST API stays self-contained (JWT Bearer, as required), and other clients (k6, a future native app) can use it directly.

**Alternatives considered**: Auth.js database adapter in Next.js with the backend reading the same session table (two services writing user data); a hosted identity provider (more vendor setup for a pilot, no clear gain).

---

## R-15. Frontend feed: Swiper + YouTube IFrame player pool

**Decision**:
- Swiper 11 with `direction: 'vertical'`, `slidesPerView: 1`, `resistanceRatio: 0`, `threshold: 8` and the virtual module, so only nearby slides exist in the DOM.
- **Player pool**: at most 4 `YT.Player` instances, for slides `index − 1`, `index`, `index + 1`, `index + 2`. On `slideChange`:
  - `index`: `seekTo(0)` if it ended, `playVideo()`, unmute if the user has unmuted once.
  - `index + 1`, `index + 2`: created with `loadVideoById` + `mute()` and paused on the first `PLAYING` state (or `cueVideoById` where the device blocks muted autoplay), so the first frames are buffered.
  - Players outside the window are destroyed or reused for new slides (fewer iframes, less memory on phones).
- Player parameters: `playsinline=1`, `controls=0`, `rel=0`, `modestbranding` is deprecated and not relied on, `loop` done in code (on `ENDED` → `seekTo(0)` + `playVideo()` and a `loop_count` increase, because the `loop` parameter needs a playlist).
- **Autoplay**: mobile browsers only autoplay muted. The first video starts muted with a visible "Tap for sound" control; after the first user tap, the preference is kept in `localStorage`.
- **Gestures**: cross-origin iframes swallow touch events, so each slide has a transparent gesture layer that handles swipe (passed to Swiper) and tap (pause/resume). This must be cleared with the YouTube policy review (R-16).
- **Slow network**: if `index + 1` has not reached `PLAYING`/`CUED` within 6 s, the slide shows "Couldn't load this video" and a Retry button, and the current video keeps playing.
- **Latency measurement**: `performance.mark('swipe')` at `slideChange` and `performance.mark('playing')` at the `PLAYING` state of the new slide; the difference is sent with the next `view` event as `start_latency_ms` and summarised in `/admin/health` (SC-003).

**Rationale**: Preloading `index + 1` and `index + 2` as paused players is the only reliable way to start a YouTube video in under 1 s after a swipe; YouTube media cannot be cached by a service worker.

**Alternatives considered**: One player that swaps video IDs (a 1–3 s load after each swipe, fails SC-003); thumbnails with play on tap (not a feed experience).

---

## R-16. YouTube terms and policy compliance

**Decision**: Treat these as release blockers, checked by a policy review before the pilot:
1. Playback only through the official IFrame player (spec Assumptions). No downloading or re-hosting.
2. Credit and link on every video: creator name, link to channel and "Open original" (FR-002).
3. **Player overlays**: the YouTube API Services Developer Policies limit obscuring or modifying the embedded player. Design so the video info sits in a panel that does not cover the player's controls or branding (a bottom sheet below the player area on phones with tall screens, a slim strip on shorter ones), and check the transparent gesture layer (R-15) with the review. If the review rejects it, fall back to the YouTube player's own tap handling and swipe on the area outside the iframe.
4. **Stored API data**: the policies require API data that is stored to be refreshed or deleted within a fixed period (30 days at the time of writing; confirm the current text). Snapshots are kept 30 days (FR-005) and deleted by `maintenance.cleanup`; saved ideas are handled in R-17.
5. Show the YouTube Terms of Service and Google Privacy Policy links in the app's terms, as required for API clients.

**Rationale**: FR-002 makes source compliance a hard requirement; these are the points where the UX in the spec might clash with platform rules.

---

## R-17. Saved ideas: `snapshot_metadata` (JSONB)

**Decision**: When an idea is saved, the backend (not the client) copies the current card from the active catalog into `saved_ideas.snapshot_metadata` (schema in [data-model.md](data-model.md#saved_ideas)): platform, platform video ID, original URL, title, caption, creator, thumbnail URL, duration, publish date, hashtags, topics, view, like and comment counts, growth and the batch date. For a trend: kind, key, display name, niche, popularity, label and the URLs of up to 3 top videos. The idea's foreign key to `videos`/`trends` is `ON DELETE SET NULL`, so the snapshot survives the source row.

`GET /ideas` returns the snapshot plus `source_status` (`available` in the active catalog, `not_in_catalog`, or `unavailable` at source), so the Ideas screen always has details, the original link and the save date (FR-025, Story 3 scenario 3).

To fit the API data rule (R-16 item 4), `maintenance.refresh_saved_snapshots` refreshes snapshots older than 25 days through `videos.list` (1 unit per 50 saved videos). If the source is gone, it keeps the URL, platform video ID, saved date and the creator's note and **marks** the API-derived fields `stale_at`. Whether stale fields must then be removed is an open compliance item for the policy review; the default is to remove statistics and thumbnail after 30 days and keep title and creator name as user-saved text.

**Rationale**: Saving a server-side copy (never trusting client data) keeps saved ideas correct when a video leaves the catalog or is deleted at source.

---

## R-18. Account deletion and privacy (FR-031)

**Decision**: `DELETE /me?confirm=true` runs in one transaction: `ON DELETE CASCADE` removes `user_niches`, `interest_profiles`, `viewing_events`, `saved_ideas`, `auth_identities`, `refresh_tokens`, `password_reset_tokens`, then the `users` row. Afterwards, all `user:{id}:*` Redis keys are deleted. A row in `account_deletion_log` keeps only a salted SHA-256 hash of the user ID and the time, for audit. Database backups are kept at most 30 days, so deleted data is gone from backups within 30 days (FR-031). Returns `204`.

`viewing_events` and `served_items` are otherwise kept until reset or deletion (spec Assumptions). Reset (`POST /me/recommendations/reset`) deletes the user's `viewing_events` and `served_items`, clears `interest_profiles.weights`, deletes `user:{id}:seen`, `:profile`, `:impressions`, `:blocked_channels` and active feed sessions, and keeps `saved_ideas` and `user_niches` (FR-027).

---

## R-19. PWA

**Decision**: `app/manifest.ts` (Next.js 15 metadata route), `display: standalone`, `orientation: portrait`, icons at 192/512 px. A small service worker built with Serwist (`@serwist/next`) precaches the app shell and static assets only; API responses use network-first; YouTube content is never cached. Install prompt is offered on the third visit.

**Rationale**: "Mobile-first PWA" needs installability and a quick shell load (helps SC-003 first-video time); video caching is not allowed and not possible across origins.

**Alternatives considered**: `next-pwa` (unmaintained for the App Router).

---

## R-20. Testing strategy and local data

**Decision**:
- **pytest** (`pytest-asyncio`, `httpx.AsyncClient`, `testcontainers` for PostgreSQL 16 and Redis 7.4 in CI, `fakeredis` only in pure unit tests):
  - *Unit*: decay scoring, Shorts filter, hashtag parsing, niche classifier, trend labels incl. tie and first-day, re-ranker rules (max 2 creator, max 5 topic, 1-in-10 exploration, ≥ 60% niche share, cold-start ≥ 4 topics), fallback tiers, blocklist expiry by impressions, profile decay, batch validation threshold.
  - *Contract*: every route validated against `contracts/openapi.yaml` with `schemathesis` (status codes, error envelope).
  - *Integration — two-batch cycle*: Fixture adapter day 1 → `active`, all trends `new`; day 2 → day 1 `retired`, labels and growth match fixtures (SC-007), `catalog:previous` = day 1; day 3 at 40% volume → `failed`, day 2 remains active in PostgreSQL and Redis, `/feed` shows `freshness.is_stale = true` on the next UTC day; account delete and reset.
- **Playwright** (mobile projects: Pixel 7 and iPhone 14 profiles) against seeded data, with `NEXT_PUBLIC_PLAYER_DRIVER=fake` (a local stub that implements the same player interface) for deterministic CI and a nightly smoke run with the real YouTube player.
- **k6**: 1,000 VUs (see [quickstart.md](quickstart.md#6-load-test-k6)).
- **`seed_demo_data`**: runs the real pipeline with `FixtureCollectorAdapter` for 3 consecutive days × 600 videos × 8 niches (≈ 35% carry-over between days so growth and rising/falling are exercised), and creates demo, admin and optional load-test users. No YouTube quota used.

---

## R-21. Changes from pipeline.md

| pipeline.md | This plan | Why |
|---|---|---|
| Start 22:00, retry 23:00 UTC | Start 23:00, retry 23:30, deadline 23:55 UTC | Fixed constraint: Celery job at 23:00 UTC |
| ~50 searches (~5,000 units) | 16–20 searches (~2,000 units) | Fixed constraint: ~15–20 `search.list` calls |
| Refresh all ~30,000 known videos | Refresh only videos in the last 7 batches (≤ ~5,000) | Saves quota; older videos rarely re-enter the top |
| Up to 10 niches | 8 niches + "General" | Matches the seed data and budget |
| Publish at 00:00 | Activate as soon as validation passes (before 00:00) | Removes a separate step that could fail |

---

## R-22. Remaining risks (not blocking the plan)

- **YouTube policy review** of overlays/gesture layer and stored data in saved ideas (R-16, R-17). Owner: product. Before pilot launch.
- **Niche search terms**: the initial 8 niches and their queries are in [data-model.md](data-model.md#niches) and are expected to be tuned during the first pilot week.
- **Not enough data for the ML ranker**: if pilot usage is low, the R-24 entry criteria may take longer than 4 weeks to reach. The baseline formula keeps working in the meantime.

---

## R-23. ML-ready logging from day one

**Decision**: The pilot ships with the fixed formula (R-08) and **no trained model**. There is no viewing data to train on before launch. From the first day, however, every item served by `/feed` is logged with the **full feature vector used to rank it**, in a new `served_items` table ([data-model.md](data-model.md#served_items)):

- One row per served item, keyed by `feed_item_id` (the ID already returned in `FeedItem` and echoed in events).
- `features` (JSONB, `feature_schema_version = 1`) holds:
  - **Video features**: `trend_norm`, `trending_score`, `score_hl1`, `score_hl2`, `score_hl4`, `views_gained_24h`, `growth_pct`, `like_rate`, `comment_rate`, `age_days` and `duration_seconds`
  - **Creator × video features**: `affinity`, `affinity_topic`, `affinity_tag`, `affinity_creator`, `niche_match` and `recency`
  - **Context**: `position`, `profile_event_count`, `has_niches` and `is_exploration`
- `ranker_version` (`baseline-linear-v1` for the pilot) records which ranker produced the row, so baseline and model rows can be compared later.
- `viewing_events.feed_item_id` links each signal back to the served item. Training rows are `served_items` joined to the events with the same `feed_item_id`. A served item with an `impression` and no positive signal is a negative example.
- Rows are written **after the response** (a FastAPI background task with a batched insert), so they add nothing to `/feed` latency. If a write fails, it is logged and the feed is not affected.
- Volume: at most about 150 rows/s at 1,000 CCU (≈ 15 `/feed` req/s × 10 items), about 1 KB each. That's a few million rows a month at pilot usage. Partition by month if it grows.
- Privacy: `served_items` is personal data. It is deleted on reset and account deletion (R-18), and the privacy policy must say that viewing data is used to improve recommendations (FR-030).

**Rationale**: Features must be recorded **at the moment an item is served**. The interest profile, trending scores and session position all change afterwards, so they cannot be rebuilt later. Without this log, the later ML phase would start with no usable training data.

**Alternatives considered**: Keeping only `score` and its components in `viewing_events.context` (loses most features, and records nothing for items that were served but never shown); rebuilding features later from snapshots and events (the profile at serve time cannot be recovered).

---

## R-24. Later phase: ML ranker (not in the pilot build)

**Decision**: After the pilot has collected enough data, replace the scoring step of R-08 with a learned ranking model. Candidate tiers (R-11) and the hard re-ranking rules (R-10) **stay as they are**, so FR-016 – FR-020 and SC-004/SC-008 keep holding whatever the model outputs.

1. **Entry criteria** (starting points, to review against pilot data): at least **4 weeks** of logging, **≥ 50,000 impressions** and **≥ 1,000 saves**.
2. **Training data**: `served_items` ⋈ `viewing_events` on `feed_item_id`, from the R-23 log. Relevance grades follow FR-014:

   | Outcome of a served item | Grade |
   |---|---|
   | Saved | 4 |
   | Opened original | 3 |
   | Watched to the end or rewatched | 2 |
   | Shown, no other signal, or watched briefly | 1 |
   | Skipped within 2 s, or "Not interested" | 0 |

   Removing an idea is ignored (R-09). Items served but never shown (no `impression`) are dropped.
3. **Model**: gradient-boosted trees with a ranking objective (LightGBM `lambdarank`), grouped by feed page. It suits small tabular data, trains in minutes and needs no GPU. `position` is included as a feature during training and fixed to a constant when serving, to reduce position bias from the baseline's ordering.
4. **Offline evaluation**: train on all days except the last 7 and test on the last 7. The model must beat the baseline's logged `score` on **NDCG@10** and on **save rate in the top 10**.
5. **Serving**: the model file is loaded into each API worker alongside the catalog mirror and scores up to 2,000 candidates in under 10 ms, keeping `/feed` ranking p95 < 50 ms. `ranker_version` names the model (for example `lgbm-2027-01-15`).
6. **Rollout**: a per-user A/B test (50/50 for 2 weeks). Primary metric: saves per session. Guardrails: skip rate, session length, and SC-003/SC-004/SC-008 unchanged. Fall back to the baseline with one configuration change.
7. **Retraining**: a weekly Celery task retrains, evaluates offline and promotes the new model only if it beats the current one.

**Rationale**: Training a model needs real creator behavior, which only exists after launch. Fixing the logging now (R-23) and the plan here means the ML phase needs no change to the data model or the API, only a new scorer.

**Alternatives considered**: Collaborative filtering or two-tower models (need far more users and interactions than a 1,000-creator pilot provides; worth revisiting after the pilot); training on synthetic seed data (it would learn the seeder's rules, not real creator taste).
