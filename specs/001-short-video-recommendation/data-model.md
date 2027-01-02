# Data Model: Daily Trending Short-Video Feed for Content Creators

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Research**: [research.md](research.md)
**Date**: 2026-12-10

Storage is split by how the data is used:

- **PostgreSQL 16** is the system of record: accounts, catalog, daily snapshots, trends, events, interest profiles and saved ideas. JSONB holds snapshots and interest profiles; `TEXT[]` holds hashtags.
- **Redis 7.4** holds hot and short-lived state: the in-memory active catalog, the 7-day watch history, the 20-video creator blocklist, feed sessions, cached profiles, rate limits and the quota ledger. Everything in Redis can be rebuilt from PostgreSQL.

Conventions: all timestamps are `TIMESTAMPTZ` stored in UTC. Primary keys are `UUID` (v7, time-ordered, generated in the application) unless noted. Tables use `created_at`/`updated_at` with `DEFAULT now()`. Enums are PostgreSQL `ENUM` types managed by Alembic. The `citext` extension is enabled for e-mail.

---

## 1. Entity-relationship overview

```mermaid
erDiagram
    users ||--o{ auth_identities : "signs in with"
    users ||--o{ refresh_tokens : has
    users ||--o{ password_reset_tokens : has
    users ||--o{ user_niches : chooses
    niches ||--o{ user_niches : "chosen in"
    users ||--|| interest_profiles : has
    users ||--o{ viewing_events : generates
    users ||--o{ served_items : "is shown"
    served_items ||--o{ viewing_events : "feed_item_id"
    users ||--o{ saved_ideas : saves

    ingestion_batches ||--o{ video_snapshots : contains
    ingestion_batches ||--o{ trend_snapshots : contains
    videos ||--o{ video_snapshots : "measured in"
    trends ||--o{ trend_snapshots : "measured in"
    niches ||--o{ trend_snapshots : "scopes (nullable = all)"
    niches ||--o{ trends : "topic trend of"

    videos ||--o{ viewing_events : "watched in"
    videos |o--o{ saved_ideas : "saved as (SET NULL)"
    trends |o--o{ saved_ideas : "saved as (SET NULL)"
```

Spec entity → table mapping:

| Spec entity | Table(s) |
|---|---|
| Creator (user) | `users`, `auth_identities`, `user_niches` |
| Popular video | `videos` |
| Daily update | `ingestion_batches` |
| Popularity snapshot | `video_snapshots`, `trend_snapshots` |
| Trend | `trends` (+ `trend_snapshots` per day and niche scope) |
| Niche (topic) | `niches` |
| Viewing event | `viewing_events` |
| Saved idea | `saved_ideas` |
| Interest profile | `interest_profiles` |

---

## 2. Accounts

### `users`

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | UUID | PK |
| `email` | CITEXT | UNIQUE, NOT NULL |
| `password_hash` | TEXT | NULL for Google-only accounts. Argon2id |
| `display_name` | VARCHAR(60) | NULL |
| `role` | `user_role` ENUM (`creator`, `admin`) | NOT NULL, default `creator` |
| `onboarding_status` | `onboarding_status` ENUM (`pending`, `completed`, `skipped`) | NOT NULL, default `pending` |
| `terms_version` | VARCHAR(20) | NULL until accepted |
| `terms_accepted_at` | TIMESTAMPTZ | NULL until accepted (FR-030) |
| `timezone` | VARCHAR(64) | NULL; IANA name reported by the client, for display only |
| `email_verified_at` | TIMESTAMPTZ | NULL |
| `last_active_at` | TIMESTAMPTZ | Updated at most every 5 min (for admin counts, FR-032) |
| `created_at`, `updated_at` | TIMESTAMPTZ | |

Validation: e-mail RFC 5322 format, ≤ 254 chars; password ≥ 10 chars, ≤ 128, not equal to e-mail. Rule: `password_hash IS NOT NULL OR EXISTS(auth_identities)` (checked in the service layer).

### `auth_identities`

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | UUID | PK |
| `user_id` | UUID | FK → `users.id` ON DELETE CASCADE |
| `provider` | VARCHAR(20) | `google` |
| `provider_subject` | VARCHAR(255) | Google `sub` |
| `created_at` | TIMESTAMPTZ | |

UNIQUE (`provider`, `provider_subject`).

### `refresh_tokens`

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | UUID | PK |
| `user_id` | UUID | FK → `users.id` ON DELETE CASCADE |
| `family_id` | UUID | All rotations of one sign-in share it |
| `token_hash` | BYTEA | SHA-256 of the token, UNIQUE |
| `expires_at` | TIMESTAMPTZ | now + 30 days |
| `revoked_at` | TIMESTAMPTZ | NULL while valid |
| `replaced_by_id` | UUID | NULL; set on rotation |
| `created_at` | TIMESTAMPTZ | |

Reuse of a token whose `revoked_at` is set revokes every token with the same `family_id` (research R-14).

### `password_reset_tokens`

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | UUID | PK |
| `user_id` | UUID | FK → `users.id` ON DELETE CASCADE |
| `token_hash` | BYTEA | UNIQUE |
| `expires_at` | TIMESTAMPTZ | now + 1 hour |
| `used_at` | TIMESTAMPTZ | NULL until used; single use |

### `account_deletion_log`

| Column | Type | Notes |
|---|---|---|
| `id` | BIGSERIAL | PK |
| `user_hash` | BYTEA | salted SHA-256 of the deleted user ID; no personal data |
| `deleted_at` | TIMESTAMPTZ | |

---

## 3. Niches

### `niches`

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | SMALLINT | PK (stable IDs used in Redis keys and API) |
| `slug` | VARCHAR(40) | UNIQUE, e.g. `food` |
| `name` | VARCHAR(60) | Display name |
| `search_queries` | TEXT[] | `search.list` queries, 2 used per run (research R-02) |
| `keywords` | TEXT[] | Lower-case words/hashtags for classification (pipeline step 6) |
| `youtube_category_ids` | TEXT[] | Category hints |
| `related_niche_ids` | SMALLINT[] | For the "few videos today" fallback (research R-11) |
| `is_selectable` | BOOLEAN | `false` for `general` |
| `sort_order` | SMALLINT | Onboarding order |
| `is_active` | BOOLEAN | default `true` |

Initial data (seeded by migration; queries are a starting point to tune):

| id | slug | name | related |
|---|---|---|---|
| 1 | `food` | Food & Cooking | 7 (travel), 2 (fitness) |
| 2 | `fitness` | Fitness & Health | 1, 4 |
| 3 | `comedy` | Comedy & Skits | 5, 8 |
| 4 | `beauty-fashion` | Beauty & Fashion | 2, 7 |
| 5 | `gaming` | Gaming | 6, 3 |
| 6 | `tech` | Tech & Gadgets | 5, 8 |
| 7 | `travel` | Travel & Places | 1, 4 |
| 8 | `education` | Education & Life Hacks | 6, 3 |
| 99 | `general` | General | — (not selectable; videos matching no niche) |

### `user_niches`

| Column | Type | Notes |
|---|---|---|
| `user_id` | UUID | FK → `users.id` ON DELETE CASCADE |
| `niche_id` | SMALLINT | FK → `niches.id` |
| `created_at` | TIMESTAMPTZ | |

PK (`user_id`, `niche_id`). Max 8 rows per user; only `is_selectable` niches. Kept on reset (FR-027).

---

## 4. Daily catalog

### `ingestion_batches`

One row per daily run attempt (the spec's "Daily update").

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | UUID | PK |
| `batch_date` | DATE | The UTC day the batch serves (run date + 1 day) |
| `attempt` | SMALLINT | 1 = 23:00 run, 2 = 23:30 retry, ≥ 3 = manual |
| `status` | `batch_status` ENUM (`running`, `ready`, `active`, `retired`, `failed`) | NOT NULL |
| `sources` | TEXT[] | Adapter platforms used, e.g. `{youtube}` |
| `started_at` | TIMESTAMPTZ | |
| `finished_at` | TIMESTAMPTZ | NULL while running |
| `activated_at` | TIMESTAMPTZ | Shown to creators as "last updated" (FR-008) |
| `video_count` | INTEGER | Videos in the batch catalog |
| `trend_count` | INTEGER | |
| `expected_video_count` | INTEGER | Average of last 7 successful batches; NULL for the first batch |
| `quota_units_used` | INTEGER | |
| `failure_reason` | VARCHAR(40) | `below_threshold`, `quota_exhausted`, `source_error`, `deadline_exceeded`, `activation_error`, `internal_error` |
| `stats` | JSONB | Per-step counts, durations, API errors, per-niche counts |

Indexes and rules:
- Partial UNIQUE INDEX `one_active_batch` ON (`status`) WHERE `status = 'active'` — at most one active batch.
- Partial UNIQUE INDEX ON (`batch_date`) WHERE `status IN ('ready','active','retired')` — at most one successful batch per day.
- INDEX ON (`status`, `batch_date` DESC).
- "Successful batch" = `status IN ('active','retired')`. "Previous batch" = the most recent `retired` batch.

State transitions (research R-05):

```mermaid
stateDiagram-v2
    [*] --> running : 23:00 / 23:30 / manual
    running --> ready : validation passed (count ≥ 50% of 7-day average)
    running --> failed : error, quota exhausted, too few videos, 23:55 deadline
    ready --> active : activation (PG transaction + Redis pointer swap)
    ready --> failed : activation error
    active --> retired : a newer batch is activated
    retired --> [*] : snapshots purged after 30 days (row kept for history)
    failed --> [*]
```

### `videos`

One row per source video, updated in place across batches ("same video in several daily updates" edge case).

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | UUID | PK |
| `platform` | VARCHAR(20) | `youtube` (adapter `platform`) |
| `platform_video_id` | VARCHAR(64) | UNIQUE with `platform` |
| `original_url` | TEXT | e.g. `https://www.youtube.com/shorts/{id}` (FR-002) |
| `channel_id` | VARCHAR(64) | Original creator ID |
| `channel_name` | VARCHAR(200) | |
| `channel_url` | TEXT | |
| `title` | TEXT | |
| `caption` | TEXT | Description, truncated to 2,000 chars |
| `hashtags` | TEXT[] | Lower-case, no `#`; GIN index |
| `niche_ids` | SMALLINT[] | All assigned niches (pipeline step 6); GIN index |
| `primary_niche_id` | SMALLINT | FK → `niches.id`; used for the "max 5 in a row" rule |
| `source_topics` | TEXT[] | Platform topic/category labels |
| `sound_name` | TEXT | NULL (YouTube does not provide it) |
| `duration_seconds` | SMALLINT | CHECK 1–180 |
| `published_at` | TIMESTAMPTZ | |
| `thumbnail_url` | TEXT | |
| `language` | VARCHAR(10) | NULL |
| `availability` | `video_availability` ENUM (`available`, `unavailable`) | default `available` |
| `unavailable_since` | TIMESTAMPTZ | NULL |
| `first_seen_batch_id` | UUID | FK → `ingestion_batches.id` |
| `last_seen_batch_id` | UUID | FK → `ingestion_batches.id` |
| `created_at`, `updated_at` | TIMESTAMPTZ | |

Validation (FR-003, FR-004): all FR-003 fields present except `sound_name`; `published_at ≥ run_time − 30 days` when collected; `duration_seconds ≤ 180`.

Availability transitions: `available → unavailable` when a refresh does not return the video (FR-007); `unavailable → available` if it is returned again. Unavailable videos are excluded from catalog selection and therefore from the next batch.

Retention: rows with no snapshot in the last 30 days and no reference from `viewing_events` are deleted by `maintenance.cleanup`. `saved_ideas.video_id` is `SET NULL` and the snapshot copy remains.

### `video_snapshots`

Popularity of one video in one batch.

| Column | Type | Constraints / notes |
|---|---|---|
| `batch_id` | UUID | FK → `ingestion_batches.id` ON DELETE CASCADE |
| `video_id` | UUID | FK → `videos.id` ON DELETE CASCADE |
| `captured_at` | TIMESTAMPTZ | |
| `view_count` | BIGINT | ≥ 0 |
| `like_count` | BIGINT | NULL when hidden by the creator (not 0) |
| `comment_count` | BIGINT | NULL when comments are turned off or the count is not returned (not 0) (FR-003) |
| `views_gained_24h` | BIGINT | research R-07 |
| `growth_pct` | NUMERIC(10,4) | NULL on first sighting |
| `trending_score` | DOUBLE PRECISION | |
| `trend_norm` | REAL | 0..1, percentile in batch |
| `in_catalog` | BOOLEAN | true if selected into the batch catalog (top `CATALOG_MAX`) |
| `features` | JSONB | `{score_hl1, score_hl2, score_hl4, like_rate, comment_rate, age_days}` for the future ML ranker |

PK (`batch_id`, `video_id`). INDEX (`video_id`, `captured_at` DESC). INDEX (`batch_id`, `trending_score` DESC) WHERE `in_catalog`. Retention: 30 days (FR-005).

The batch catalog is: `video_snapshots WHERE batch_id = :active AND in_catalog` joined to `videos WHERE availability = 'available'`.

### `trends`

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | UUID | PK |
| `kind` | `trend_kind` ENUM (`topic`, `hashtag`, `sound`) | |
| `key` | VARCHAR(140) | Niche slug for `topic`, hashtag text for `hashtag`, normalised sound name for `sound` |
| `display_name` | VARCHAR(140) | e.g. `#mealprep` |
| `topic_niche_id` | SMALLINT | FK → `niches.id`; set only for `topic` trends |
| `first_seen_batch_id` | UUID | |
| `created_at` | TIMESTAMPTZ | |

UNIQUE (`kind`, `key`).

### `trend_snapshots`

One row per trend, per batch, per niche scope (`niche_id` NULL = all niches).

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | BIGSERIAL | PK |
| `batch_id` | UUID | FK → `ingestion_batches.id` ON DELETE CASCADE |
| `trend_id` | UUID | FK → `trends.id` ON DELETE CASCADE |
| `niche_id` | SMALLINT | NULL = "all niches" scope |
| `daily_popularity` | BIGINT | Σ `views_gained_24h` of its videos |
| `video_count` | INTEGER | ≥ 3 for hashtags |
| `ranking_score` | DOUBLE PRECISION | 7-day decayed (research R-13) |
| `rank` | INTEGER | 1-based within (batch, scope, kind) |
| `label` | `trend_label` ENUM (`new`, `rising`, `falling`) | vs. the previous successful batch (FR-022) |
| `previous_popularity` | BIGINT | NULL when `new` |
| `change_pct` | NUMERIC(10,4) | NULL when `new` |
| `top_video_ids` | UUID[] | ≤ 20, by `trending_score` |

UNIQUE (`batch_id`, `trend_id`, `niche_id`) with `NULLS NOT DISTINCT` (PostgreSQL 15+). INDEX (`batch_id`, `niche_id`, `kind`, `rank`). Retention: 30 days.

Label rule (SC-007): `previous_popularity IS NULL → new`; `daily_popularity > previous_popularity → rising`; otherwise `falling`.

---

## 5. Behavior and personalization

### `viewing_events`

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | BIGSERIAL | PK |
| `user_id` | UUID | FK → `users.id` ON DELETE CASCADE |
| `video_id` | UUID | FK → `videos.id` ON DELETE SET NULL |
| `batch_id` | UUID | Batch the item was served from |
| `session_id` | UUID | Feed session |
| `feed_item_id` | UUID | NULL for events outside the For You feed; links the signal to its `served_items` row (ML training join, research R-23) |
| `client_event_id` | UUID | Idempotency key from the client |
| `event_type` | `event_type` ENUM (`impression`, `view`, `skip`, `not_interested`, `open_original`, `save`) | `save` is written by `POST /ideas` |
| `surface` | `event_surface` ENUM (`for_you`, `trend`, `ideas`) | |
| `position` | INTEGER | Position in the feed session |
| `watch_ms` | INTEGER | NULL for non-view events; 0–3,600,000 |
| `duration_ms` | INTEGER | Video length |
| `watch_ratio` | REAL | `watch_ms / duration_ms`, may exceed 1 with loops |
| `loop_count` | SMALLINT | |
| `start_latency_ms` | INTEGER | Swipe-to-play time (SC-003 monitoring) |
| `signal_weight` | REAL | Weight applied to the profile (research R-09) |
| `context` | JSONB | `{reason, score, score_components}` of the served item |
| `occurred_at` | TIMESTAMPTZ | Client time, clamped to [server time − 24 h, server time] |
| `received_at` | TIMESTAMPTZ | Server time |

UNIQUE (`user_id`, `client_event_id`). INDEX (`user_id`, `occurred_at` DESC). INDEX (`user_id`, `event_type`) WHERE `event_type = 'not_interested'`. INDEX (`feed_item_id`) WHERE `feed_item_id IS NOT NULL`.

Retention: until reset (deleted by `POST /me/recommendations/reset`) or account deletion. Events are the training data for the later ML ranker.

Validation: `event_type = 'view'` requires `watch_ms` and `duration_ms`; `skip` requires `watch_ms < 2000`; at most 50 events per batch request.

### `served_items`

One row per video served by `GET /feed`, with the features used to rank it at that moment. This is the training data for the later ML ranker (research R-23, R-24). Written in a background task after the response, so it adds no latency to `/feed`.

| Column | Type | Constraints / notes |
|---|---|---|
| `feed_item_id` | UUID | PK; the same ID returned as `FeedItem.feed_item_id` |
| `user_id` | UUID | FK → `users.id` ON DELETE CASCADE |
| `session_id` | UUID | Feed session |
| `batch_id` | UUID | Batch the item was served from |
| `video_id` | UUID | FK → `videos.id` ON DELETE SET NULL |
| `position` | INTEGER | Position in the feed session |
| `reason` | `feed_reason` ENUM (`niche`, `related_niche`, `popular`, `exploration`, `cold_start`, `previous_batch`, `rewatch_oldest`) | |
| `ranker_version` | VARCHAR(40) | `baseline-linear-v1` in the pilot |
| `score` | REAL | Final ranking score |
| `features` | JSONB | Full feature vector at serve time; shape below |
| `served_at` | TIMESTAMPTZ | |

INDEX (`user_id`, `served_at` DESC). INDEX (`served_at`) for training exports. Partition by month if the table grows beyond pilot volume.

`features` shape:

```json
{
  "feature_schema_version": 1,
  "video":   { "trend_norm": 0.93, "trending_score": 812000.0, "score_hl1": 640000.0, "score_hl2": 812000.0, "score_hl4": 1010000.0,
               "views_gained_24h": 410000, "growth_pct": 0.2885, "like_rate": 0.051, "comment_rate": 0.0017, "age_days": 3.7, "duration_seconds": 42 },
  "match":   { "affinity": 0.41, "affinity_topic": 0.52, "affinity_tag": 0.18, "affinity_creator": 0.0, "niche_match": 1, "recency": 0.88 },
  "context": { "position": 13, "profile_event_count": 57, "has_niches": true, "is_exploration": false }
}
```

Retention: same as `viewing_events`. Deleted on reset (FR-027) and account deletion (FR-031).

### `interest_profiles`

| Column | Type | Constraints / notes |
|---|---|---|
| `user_id` | UUID | PK, FK → `users.id` ON DELETE CASCADE |
| `weights` | JSONB | See shape below; ≤ 300 keys |
| `version` | INTEGER | Increases on every update |
| `event_count` | INTEGER | Events applied since the last reset |
| `last_reset_at` | TIMESTAMPTZ | NULL if never reset |
| `updated_at` | TIMESTAMPTZ | |

`weights` shape (lazy decay, research R-09):

```json
{
  "schema_version": 1,
  "half_life_hours": 168,
  "entries": {
    "topic:food":        { "v": 4.2,  "t": "2026-12-10T09:14:03Z" },
    "tag:mealprep":      { "v": 1.5,  "t": "2026-12-10T09:12:40Z" },
    "creator:UCxyz123":  { "v": -0.75, "t": "2026-12-09T20:01:11Z" }
  }
}
```

Rules: `v` clamped to [−10, 10]; effective value = `v × 0.5^((now − t) / half_life_hours)`. Reset sets `entries` to `{}`, `event_count` to 0 and `last_reset_at` to now.

---

## 6. Saved ideas

### `saved_ideas`

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | UUID | PK |
| `user_id` | UUID | FK → `users.id` ON DELETE CASCADE |
| `item_type` | `idea_item_type` ENUM (`video`, `trend`) | |
| `video_id` | UUID | FK → `videos.id` **ON DELETE SET NULL**; set when `item_type = 'video'` at save time |
| `trend_id` | UUID | FK → `trends.id` **ON DELETE SET NULL**; set when `item_type = 'trend'` at save time |
| `source_key` | VARCHAR(160) | `youtube:{platform_video_id}` or `trend:{kind}:{key}`; stays when the FK becomes NULL |
| `note` | TEXT | NULL; ≤ 500 characters (Story 3) |
| `snapshot_metadata` | **JSONB** | NOT NULL; static copy made by the server at save time (FR-025) |
| `snapshot_refreshed_at` | TIMESTAMPTZ | Last refresh for the API data rule (research R-17) |
| `created_at` | TIMESTAMPTZ | The "save date" shown in Ideas |
| `updated_at` | TIMESTAMPTZ | |

Constraints and indexes:
- UNIQUE (`user_id`, `source_key`) — saving twice returns the existing idea.
- CHECK (`item_type = 'video'` → `snapshot_metadata ? 'original_url'`).
- INDEX (`user_id`, `created_at` DESC) for the Ideas list.
- Max 1,000 ideas per user (service-layer limit, `409 IDEA_LIMIT_REACHED`).

`snapshot_metadata` for a **video**:

```json
{
  "schema_version": 1,
  "item_type": "video",
  "platform": "youtube",
  "platform_video_id": "dQw4w9WgXcQ",
  "original_url": "https://www.youtube.com/shorts/dQw4w9WgXcQ",
  "title": "15-minute high-protein meal prep",
  "caption": "Three lunches from one tray #mealprep #highprotein",
  "creator": { "channel_id": "UCxyz123", "name": "Chef Lin", "url": "https://www.youtube.com/channel/UCxyz123" },
  "thumbnail_url": "https://i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg",
  "duration_seconds": 42,
  "published_at": "2026-12-06T14:00:00Z",
  "hashtags": ["mealprep", "highprotein"],
  "topics": [{ "id": 1, "slug": "food", "name": "Food & Cooking" }],
  "sound": null,
  "stats_at_save": {
    "view_count": 1830000,
    "like_count": 94000,
    "comment_count": 3200,
    "views_gained_24h": 410000,
    "growth_pct": 0.2885,
    "captured_at": "2026-12-09T23:12:00Z"
  },
  "batch_id": "0193b5c2-7a10-7c11-9d7e-3f0a1b2c3d4e",
  "batch_date": "2026-12-10",
  "captured_at": "2026-12-10T08:31:22Z",
  "stale_fields": []
}
```

`snapshot_metadata` for a **trend**:

```json
{
  "schema_version": 1,
  "item_type": "trend",
  "trend_id": "0193b5c2-8b20-7d22-8e8f-4a1b2c3d4e5f",
  "kind": "hashtag",
  "key": "mealprep",
  "display_name": "#mealprep",
  "niche": { "id": 1, "slug": "food", "name": "Food & Cooking" },
  "popularity_at_save": 5200000,
  "label_at_save": "rising",
  "change_pct": 0.42,
  "top_videos": [
    { "platform_video_id": "dQw4w9WgXcQ", "original_url": "https://www.youtube.com/shorts/dQw4w9WgXcQ", "title": "15-minute high-protein meal prep" }
  ],
  "batch_date": "2026-12-10",
  "captured_at": "2026-12-10T08:31:22Z"
}
```

Rules:
- The server builds the snapshot from the **active catalog** (never from client data). Saving a video that is not in the active or previous batch returns `404 VIDEO_NOT_IN_CATALOG`.
- `snapshot_metadata` is never changed by user actions. Only `maintenance.refresh_saved_snapshots` updates `stats_at_save`/`thumbnail_url`/`stale_fields` (research R-17).
- `source_status` in the API is computed at read time: `available` if `video_id` is in the active catalog; `not_in_catalog` if the video row exists and is available but not in today's batch, or `video_id` is NULL with no unavailability record; `unavailable` if `videos.availability = 'unavailable'` (Story 3 scenario 3, "original no longer available" edge case).
- Removing an idea is a hard delete and does not change the interest profile.

---

## 7. Redis 7.4 key space

Logical DB 0 = application data; DB 1 = Celery broker and results.

| Key | Type | TTL | Content / purpose |
|---|---|---|---|
| `catalog:active` | STRING | none | Active batch ID |
| `catalog:previous` | STRING | none | Previous successful batch ID |
| `catalog:{batch_id}:meta` | HASH | until cleanup | `batch_date`, `activated_at`, `video_count`, `trend_count` |
| `catalog:{batch_id}:videos` | HASH | until cleanup | `video_id` → msgpack `CatalogEntry` |
| `catalog:{batch_id}:global` | ZSET | until cleanup | `video_id` by `trending_score` |
| `catalog:{batch_id}:by_niche:{niche_id}` | ZSET | until cleanup | `video_id` by `trending_score` |
| `trends:{batch_id}:{niche_id or all}:{kind or all}` | STRING (JSON) | 26 h | Cached `/trends` page |
| `user:{user_id}:seen` | ZSET | 8 days | `video_id` → last impression time; trimmed to 7 days on write (FR-018) |
| `user:{user_id}:impressions` | STRING (INT) | 30 days | Impression counter for the blocklist |
| `user:{user_id}:blocked_channels` | HASH | 30 days | `channel_id` → impression count at which the block ends (= count at block + 20) (FR-019) |
| `user:{user_id}:profile` | HASH | 24 h | Hot copy of `interest_profiles.weights` + `version` |
| `user:{user_id}:niches` | SET | 24 h | Cached niche IDs |
| `feed:session:{session_id}` | HASH | 6 h | `user_id`, `position`, `last_channels` (5), `last_niches` (5), `batch_id` |
| `feed:session:{session_id}:served` | SET | 6 h | IDs served in this session (no duplicates across pages) |
| `events:dedupe:{user_id}` | SET | 24 h | Recent `client_event_id`s (fast idempotency before the DB unique index) |
| `ratelimit:{scope}:{subject}` | STRING | window | Token bucket; `subject` is the SHA-256 of the IP or e-mail address, so the address itself is never stored |
| `quota:youtube:{pacific_date}` | STRING (INT) | 48 h | Units spent (research R-02) |
| `active:users:{yyyymmddhhmm/5}` | HyperLogLog | 15 min | Active users per 5-minute window (admin "using the app now") |
| `lock:ingestion` | STRING | 70 min | Prevents two runs at once |

`CatalogEntry` (msgpack) fields: `id`, `platform`, `platform_video_id`, `original_url`, `channel_id`, `channel_name`, `channel_url`, `title`, `caption`, `hashtags`, `niche_ids`, `primary_niche_id`, `sound_name`, `duration_seconds`, `published_at`, `thumbnail_url`, `view_count`, `like_count`, `comment_count`, `views_gained_24h`, `growth_pct`, `captured_at`, `trending_score`, `trend_norm`.

Rebuild rules: catalog keys from `video_snapshots` + `videos` of the active/previous batch (reconciler); `seen`, `impressions` and `blocked_channels` from the last 7 days of `viewing_events`; `profile` from `interest_profiles`.

---

## 8. Requirement traceability

| Requirement | Where it lives |
|---|---|
| FR-003 video fields | `videos`, `video_snapshots` |
| FR-004 30-day publish window | ingestion filter; `maintenance.cleanup` |
| FR-005 30-day popularity history | `video_snapshots`, `trend_snapshots` retention |
| FR-006 failed batch handling | `ingestion_batches.status`, `failure_reason`, `expected_video_count` |
| FR-007 unavailable videos | `videos.availability` |
| FR-008 last update time | `ingestion_batches.activated_at`, `batch_date` → `freshness` |
| FR-014 signals | `viewing_events.event_type`, `signal_weight` |
| FR-018 7-day history | `user:{id}:seen` |
| FR-019 20-video block | `user:{id}:impressions`, `user:{id}:blocked_channels` |
| FR-022 labels | `trend_snapshots.label`, `previous_popularity` |
| FR-024/025 ideas | `saved_ideas.note`, `snapshot_metadata` |
| FR-026 niches | `niches`, `user_niches`, `users.onboarding_status` |
| FR-027 reset | `viewing_events` and `served_items` delete, `interest_profiles` cleared, Redis user keys deleted |
| FR-030 terms | `users.terms_version`, `terms_accepted_at` |
| FR-031 deletion | cascades + `account_deletion_log` |
| FR-032 admin | `ingestion_batches`, `users.last_active_at`, `active:users:*` |
| Later ML ranker (research R-23, R-24) | `served_items.features`, `viewing_events.feed_item_id`, `video_snapshots.features` |
