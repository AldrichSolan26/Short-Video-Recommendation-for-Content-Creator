# Implementation Plan: Daily Trending Short-Video Feed for Content Creators

**Feature**: `001-short-video-recommendation` (one git branch per Spec Kit step, e.g. `feature-speckit.plan`) | **Date**: 2026-12-10 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/001-short-video-recommendation/spec.md`, plus [pipeline.md](pipeline.md). Review decisions from the former pending-changes.md are merged into the spec (checklist iterations 5 and 6).

**Phase 1 artifacts**: [research.md](research.md) · [data-model.md](data-model.md) · [contracts/openapi.yaml](contracts/openapi.yaml) · [quickstart.md](quickstart.md)

## Summary

Content creators open a mobile-first PWA and swipe through a full-screen vertical feed of YouTube Shorts that are popular **today**, ordered for their niche and learning from what they watch, skip and save. They can also see rising topics and hashtags, save ideas with notes, steer the feed, and always see how fresh the data is.

Technical approach:

- **Daily batch (Celery, 23:00 UTC)**: a collector built on the Adapter Pattern (`BaseCollectorAdapter` → `YouTubeShortsAdapter`) uses ≈ 16–20 `search.list` calls and batched `videos.list` calls (50 IDs per call) to stay at ≈ 2,000 of the 10,000 daily quota units. It refreshes, scores (time decay, half-life 2 days), assigns niches and builds trends, then **activates the batch atomically**, or marks it `failed` (error, deadline, or fewer than 50% of the 7-batch average) and keeps the last successful batch live.
- **Live feed (FastAPI)**: the full active catalog (≤ 2,000 videos) is held in Redis and mirrored in each API worker's memory, so `/feed` generates, scores and re-ranks candidates in < 50 ms. A linear ranking formula combines decayed popularity, niche match and a time-decayed interest profile that `/events/batch` updates synchronously, so the next page reflects in-session behavior. A greedy re-ranker enforces the hard rules (max 2 same creator, max 5 same topic, 1-in-10 exploration, cold-start ≥ 4 topics, 20-video creator block) and fallback tiers for exhausted catalogs.
- **Machine learning: later phase**: the pilot ships with the linear formula and **no trained model**, because there is no viewing data before launch. From day one, every served item is logged with its full feature vector (`served_items`), so a learned ranker (LightGBM `lambdarank`) can be trained, evaluated against the formula and A/B tested once the pilot has enough data. See [Later phase: ML ranker](#later-phase-ml-ranker).
- **Client (Next.js 15)**: Swiper 11 vertical feed with a pool of YouTube IFrame players. The current video plays and `index + 1` / `index + 2` are preloaded paused, so a swipe starts the next video in < 1 s.
- **Accounts**: Auth.js v5 (e-mail/password + Google) in Next.js; FastAPI owns users and issues its own JWT Bearer tokens.

## Technical Context

**Language/Version**: Python 3.12 (backend, worker); TypeScript 5 on Node.js 22 LTS (frontend)

**Primary Dependencies**:
- Backend: FastAPI 0.115, SQLAlchemy 2.0 (async, `asyncpg`), Alembic, Pydantic v2 + `pydantic-settings`, Celery 5.4 (+ Beat), `redis-py` 5 (asyncio), `httpx`, `google-auth` (ID-token checks), `PyJWT`, `argon2-cffi`, `msgpack`, `structlog`
- Frontend: Next.js 15 (App Router), React 19, Tailwind CSS v4, Swiper.js 11, YouTube IFrame Player API, Auth.js v5 (`next-auth@5`), `openapi-typescript` + `openapi-fetch`, TanStack Query 5, Serwist (PWA)
- External: YouTube Data API v3 (API key), Google OAuth 2.0 / OpenID Connect

**Storage**: PostgreSQL 16 (system of record; JSONB for `saved_ideas.snapshot_metadata`, `interest_profiles.weights`, snapshot features; `TEXT[]` for hashtags). Redis 7.4 (active catalog in RAM, 7-day watch history, 20-video creator blocklist, feed sessions, profile cache, rate limits, quota ledger; DB 1 = Celery broker). No video files are stored.

**Testing**: pytest + pytest-asyncio, testcontainers, respx, schemathesis (contract), Playwright (E2E, mobile projects), k6 (1,000 VUs). Details in [quickstart.md §6](quickstart.md#6-automated-test-plans).

**Target Platform**: Mobile browsers (iOS Safari 16.4+, Android Chrome 120+) as an installable PWA, desktop browsers with the same screens. Backend as Linux containers (API, worker, beat, frontend) on any Docker-capable host in one region.

**Project Type**: Web application — modular monolith with `frontend/` and `backend/`.

**Performance Goals**: first video plays ≤ 2 s and next video ≤ 1 s after a swipe for 95% of cases (SC-003); `/feed` ranking (candidates + scoring + re-ranking) p95 < 50 ms; `/feed` response p95 < 150 ms; `/events/batch` p95 < 100 ms; 1,000 concurrent creators (SC-009). Expected load at 1,000 CCU: ≈ 15 `/feed` req/s, ≈ 25 `/events/batch` req/s.

**Constraints**: YouTube Data API 10,000 units/day (budget ≈ 2,150 per run, one retry possible); daily batch available by 00:00 UTC on ≥ 95% of days (SC-001); playback only via the official YouTube IFrame player; stored API data refreshed or deleted within 30 days; personal data deleted within 30 days of account deletion (FR-031); 99% monthly availability (SC-010).

**Scale/Scope**: pilot with up to 1,000 concurrent creators; 500–2,000 videos per daily batch (seed data: 600/day); 8 niches + "General"; 30 days of snapshots; 5 user stories, ≈ 12 screens (sign-in, sign-up, forgot/reset password, terms, onboarding, feed, trends, trend detail, ideas, settings, admin).

No `NEEDS CLARIFICATION` items remain: the stack was fixed by the product owner, and all design unknowns are resolved in [research.md](research.md).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

Checked against [constitution v1.0.0](../../.specify/memory/constitution.md) (ratified 2026-12-11). Re-checked on 2026-12-14 after the constitution replaced the provisional gates G1–G6 that this plan used before it existed; G1–G6 map onto Principles I–VI.

| Principle | What it requires | Result | Evidence in this plan |
|---|---|---|---|
| I. Source Compliance & Attribution | Official API only; official player; credit and link; stored API data refreshed within policy; no platform branding; terms check before a new platform | PASS, with an open release blocker | YouTube Data API v3 through `BaseCollectorAdapter` (R-02 – R-04); IFrame player only (R-15); creator credit and "Open original" (FR-002, R-16); 30-day snapshot retention and saved-idea refresh (R-16, R-17). **Open:** policy review of the info panel, gesture layer and stored data in saved ideas (R-16, R-17), tracked as a release blocker before the pilot |
| II. Creator Privacy & Data Control | Every personal data store covered by reset and deletion; deletion within 30 days incl. backups; privacy policy lists every use incl. model training; no secrets in the repo | PASS (after the logging fix below) | Reset clears `viewing_events`, `served_items`, `interest_profiles` and Redis user keys, keeping ideas and niches (R-18); deletion cascades plus 30-day backups (R-18); terms and privacy policy (R-14, FR-030), with model training disclosed (R-23); secrets only in `.env` (quickstart §3). **Fixed in this check:** application logs carry no personal data and are kept at most 30 days (see Deployment & Operations) |
| III. Independently Testable Stories & Deterministic Rules | Each story testable with seed data and no quota; automated tests for every acceptance scenario and hard rule; contract tests for every route | PASS | `FixtureCollectorAdapter` and `seed_demo_data` (R-04, R-20); deterministic greedy re-ranker and impression-based blocklist (R-10, R-12); unit, integration, schemathesis contract and Playwright suites (quickstart §6) |
| IV. Data Integrity & Freshness | Atomic publish; keep the last good update; UTC everywhere; PostgreSQL is the source of truth and caches are rebuildable | PASS | Batch state machine and pointer swap (R-05); reads scoped by batch ID; `Freshness` object (FR-008); `TIMESTAMPTZ` in UTC (data-model conventions); Redis rebuild rules and reconciler (data-model §7, R-06) |
| V. Measured Recommendations | Log features, score, reason and ranker version per served item; replace a ranker only after offline and A/B wins; hard rules after any ranker; no video or audio analysis | PASS | `served_items` log (R-23); ML phase entry criteria, evaluation and A/B rollout (R-24); re-ranker always applied after scoring (R-10, R-24); features are metadata, popularity and behavior only (R-07, R-23) |
| VI. Simplicity | Fixed stack; every addition justified; nothing built ahead of need | PASS | Only the fixed stack; no message bus, search engine or ML service; five additions justified in Complexity Tracking; the ML ranker is deferred to a later phase |
| Technology & Platform Constraints | Stack; API contract first; performance budgets; quota budget; app stores need a plan update first | PASS | Technical Context; `contracts/openapi.yaml` with generated frontend types (quickstart §4); SC-003 and `/feed` budgets with k6 thresholds (quickstart §6.3); ≈ 2,150 units per run (R-02); pilot targets mobile browsers only |
| Development Workflow & Quality Gates | Spec → plan → tasks → implement; document precedence; tests pass before merge; Constitution Check in every plan | PASS | pipeline.md aligned with research.md, with research.md winning on conflicts; this section |

**Result**: PASS. One follow-up before the pilot launch: the YouTube policy review (Principle I). No exceptions to record in Complexity Tracking.

## Architecture

### Components

```mermaid
flowchart LR
    subgraph Client["frontend/ (Next.js 15 PWA)"]
        UI[App Router screens] --> Feed[FeedSwiper + PlayerPool]
        UI --> AuthJS[Auth.js v5]
        Feed --> EQ[EventQueue]
    end

    subgraph API["backend/ FastAPI (modular monolith)"]
        AUTH[auth] --- ME[users / me]
        FEEDM[recommendation] --- EVT[events]
        TR[trends] --- IDEAS[ideas]
        ADM[admin]
        CAT[catalog cache mirror]
    end

    subgraph Worker["backend/ Celery 5.4 worker + beat"]
        PIPE[ingestion pipeline] --> ADP[BaseCollectorAdapter]
        ADP --> YT[YouTubeShortsAdapter]
        ADP --> FX[FixtureCollectorAdapter]
        ACT[activation] 
        MNT[maintenance]
    end

    AuthJS -- "/auth/* (server-side)" --> AUTH
    UI -- "Bearer JWT" --> API
    EQ -- "/events/batch" --> EVT
    Feed -- "IFrame" --> YTP[(YouTube player)]
    YT -- "Data API v3" --> YTA[(YouTube API)]
    API <--> PG[(PostgreSQL 16)]
    API <--> RD[(Redis 7.4)]
    Worker <--> PG
    Worker <--> RD
    PIPE --> ACT
```

### Module boundaries (backend)

Each module under `backend/app/modules/` owns its models, schemas, service and router. Modules talk through service interfaces, never through each other's tables, except read-only use of `catalog` by `recommendation`, `trends` and `ideas`.

| Module | Owns | Depends on |
|---|---|---|
| `auth` | `users`, `auth_identities`, `refresh_tokens`, `password_reset_tokens` | — |
| `users` | `/me`, `/me/niches`, reset, deletion, `user_niches`, `account_deletion_log` | `auth`, `events`, `recommendation` (reset hooks) |
| `niches` | `niches` | — |
| `catalog` | `videos`, `video_snapshots`, `ingestion_batches`, Redis catalog keys, in-process mirror, freshness | `niches` |
| `ingestion` | pipeline steps, adapters, scoring, niche classifier, validation, activation, Celery tasks | `catalog`, `trends` |
| `trends` | `trends`, `trend_snapshots`, trend builder, `/trends` | `catalog` |
| `recommendation` | candidate tiers, scorer, re-ranker, cold start, blocklist, watch history, interest profile, feed sessions, `served_items` log, `/feed` | `catalog`, `users` |
| `events` | `viewing_events`, `/events/batch` | `recommendation` (profile/history/blocklist updates) |
| `ideas` | `saved_ideas`, snapshot builder, `/ideas` | `catalog`, `trends`, `recommendation` (save signal) |
| `admin` | `/admin/health` | all (read-only) |

### Key flows

**Daily batch (23:00 UTC)** — details in [research.md R-01 – R-07, R-13](research.md):

```text
acquire lock:ingestion → create batch(running)
 → refresh: videos.list for videos in the last 7 batches (mark missing → unavailable)
 → discover: 2 search.list per niche + 2–4 cross-niche (≈ 16–20 calls)
 → enrich: videos.list × 50 IDs → Shorts filter → hashtags → FR-003 fields
 → snapshot + views_gained + trending_score (half-life 2 d) + features
 → assign niches → select catalog (top 1,500, ≥ 40 per niche)
 → validate (≥ 50% of 7-batch average) ──fail──▶ batch(failed), keep previous, stop
 → build trends + labels → batch(ready)
 → activate: load Redis keys → PG txn (old→retired, new→active) → Redis pointer swap + PUBLISH
23:30 retry if failed · 23:55 deadline → failed · 00:15 cleanup · 01:00 saved-snapshot refresh
```

**Feed request** — [research.md R-06, R-08 – R-12](research.md):

```text
GET /feed → auth → ensure mirror == catalog:active
 → load profile (Redis), niches, seen ZSET, blocklist, session state
 → candidate tiers 1–5 → score (0.45 trend + 0.30 affinity + 0.20 niche + 0.05 recency)
 → greedy re-rank (creator ≤ 2, topic ≤ 5, exploration at p mod 10 == 7, niche share ≥ 6/10, cold start ≥ 4 topics)
 → store served IDs + session tail → respond {session_id, items, freshness}
 → background task: insert served_items (features, score, reason, ranker_version) for ML training (R-23)
```

**In-session learning** — `POST /events/batch` → dedupe → insert events → update profile (Redis + PG), seen ZSET, impression counter, blocklist → return `blocked_channel_ids`, `refresh_recommended`. The client fetches the next page when 3 items remain, so the next batch of videos uses the updated profile (FR-015).

**Client playback** — [research.md R-15](research.md): Swiper (vertical, virtual) + a pool of ≤ 4 YouTube players for `index − 1 … index + 2`; `index + 1` and `index + 2` preloaded muted and paused; loop in code; gesture layer for tap/swipe; Retry state after 6 s without load.

## Project Structure

### Documentation (this feature)

```text
specs/001-short-video-recommendation/
├── spec.md              # Feature specification
├── pipeline.md          # Plain-language pipeline overview, aligned with research.md (research.md wins on conflicts)
├── plan.md              # This file
├── research.md          # Phase 0 output
├── data-model.md        # Phase 1 output
├── quickstart.md        # Phase 1 output
├── contracts/
│   └── openapi.yaml     # Phase 1 output — REST API contract (OpenAPI 3.1)
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 output (/speckit-tasks — not created here)
```

### Source Code (repository root)

```text
docker-compose.yml                    # PostgreSQL 16, Redis 7.4, Mailpit (local only)

backend/
├── pyproject.toml                    # uv-managed; Python 3.12
├── alembic.ini
├── alembic/versions/                 # migrations incl. niches seed data
├── app/
│   ├── main.py                       # FastAPI app, routers under /api/v1, error handlers
│   ├── cli.py                        # `ingest --now`, dev helpers (mark-seen, mark-unavailable, freeze-time)
│   ├── core/
│   │   ├── config.py                 # pydantic-settings (RANKING_WEIGHTS, CATALOG_MAX, QUOTA_SOFT_LIMIT, ...)
│   │   ├── errors.py                 # AppError → {error_code, message, details}
│   │   ├── security.py               # JWT issue/verify, Argon2id, current_user / require_admin deps
│   │   ├── clock.py                  # injectable UTC clock (tests, freeze-time)
│   │   ├── ratelimit.py
│   │   └── logging.py                # structlog JSON
│   ├── db/
│   │   ├── base.py                   # DeclarativeBase, UUIDv7 mixin, timestamps
│   │   └── session.py                # async engine/session
│   ├── redis/
│   │   ├── client.py
│   │   └── keys.py                   # every key name from data-model.md §7
│   ├── modules/
│   │   ├── auth/                     # models.py, schemas.py, service.py, google.py, router.py
│   │   ├── users/                    # me, niches, reset, deletion
│   │   ├── niches/
│   │   ├── catalog/
│   │   │   ├── models.py             # Video, VideoSnapshot, IngestionBatch
│   │   │   ├── cache.py              # Redis loader + in-process CatalogMirror
│   │   │   └── freshness.py
│   │   ├── ingestion/
│   │   │   ├── adapters/
│   │   │   │   ├── base.py           # BaseCollectorAdapter, CollectedVideo, NicheQuery
│   │   │   │   ├── youtube_shorts.py # YouTubeShortsAdapter
│   │   │   │   ├── fixture.py        # FixtureCollectorAdapter (seed + tests)
│   │   │   │   └── registry.py
│   │   │   ├── quota.py              # QuotaLedger (Pacific-time quota day)
│   │   │   ├── pipeline.py           # step orchestration
│   │   │   ├── niche_classifier.py
│   │   │   ├── scoring.py            # time decay, normalisation, features
│   │   │   ├── selection.py          # catalog top-N with niche floor
│   │   │   ├── validation.py         # 50%-of-average rule
│   │   │   ├── activation.py         # atomic activation + reconciler
│   │   │   └── tasks.py              # Celery tasks
│   │   ├── trends/                   # models.py, builder.py, service.py, router.py
│   │   ├── recommendation/
│   │   │   ├── candidates.py         # fallback tiers 1–5
│   │   │   ├── scorer.py
│   │   │   ├── reranker.py           # hard rules, exploration, niche share
│   │   │   ├── cold_start.py
│   │   │   ├── history.py            # 7-day seen ZSET
│   │   │   ├── blocklist.py          # 20-impression creator block
│   │   │   ├── profile.py            # interest profile, lazy decay, signal weights
│   │   │   ├── session.py            # feed session state
│   │   │   ├── features.py           # builds the feature vector used for scoring and logging (R-23)
│   │   │   ├── serving_log.py        # background insert into served_items
│   │   │   └── router.py             # GET /feed
│   │   ├── events/                   # models.py, service.py, router.py (POST /events/batch)
│   │   ├── ideas/                    # models.py, snapshot.py, service.py, router.py
│   │   └── admin/                    # router.py (GET /admin/health)
│   └── worker/
│       ├── celery_app.py
│       └── schedule.py               # Beat: 23:00, 23:30, 23:55, 00:15, 01:00, */5 min
├── scripts/
│   └── seed_demo_data.py             # 3 days × 600 videos × 8 niches via the real pipeline
└── tests/
    ├── unit/
    ├── contract/                     # schemathesis vs contracts/openapi.yaml
    ├── integration/                  # two-batch cycle, failed batch, activation, reset/delete
    ├── fixtures/                     # fixture adapter data
    └── load/k6/feed_session.js

frontend/
├── package.json
├── next.config.ts
├── auth.ts                           # Auth.js v5: Credentials + Google, JWT session holding backend tokens
├── middleware.ts                     # route protection, terms/onboarding redirects
├── app/
│   ├── manifest.ts                   # PWA manifest
│   ├── layout.tsx
│   ├── (auth)/sign-in/  sign-up/  forgot-password/  reset-password/
│   ├── (app)/
│   │   ├── page.tsx                  # For You feed (home)
│   │   ├── onboarding/  terms/
│   │   ├── trends/  trends/[trendId]/
│   │   ├── ideas/
│   │   └── settings/                 # niches, reset, delete account, sign out
│   ├── admin/
│   └── api/auth/[...nextauth]/route.ts
├── src/
│   ├── components/
│   │   ├── feed/                     # FeedSwiper, VideoSlide, VideoInfoPanel, FreshnessBadge, RetrySlide
│   │   ├── trends/  ideas/  ui/
│   ├── lib/
│   │   ├── api/                      # schema.d.ts (generated), client.ts (openapi-fetch + bearer)
│   │   ├── player/                   # PlayerDriver interface, youtube-driver.ts, fake-driver.ts, player-pool.ts
│   │   ├── events/event-queue.ts     # buffering, flush rules, blocked-channel pruning
│   │   └── time.ts                   # UTC → local formatting
│   └── sw.ts                         # Serwist service worker (app shell only)
└── e2e/                              # Playwright specs (quickstart §6.2)
```

**Structure Decision**: Web application with two root directories, `frontend/` and `backend/`, as fixed by the product owner. The backend is one deployable codebase (modular monolith) that runs as three processes: API (Uvicorn), Celery worker and Celery Beat (exactly one instance). Modules under `backend/app/modules/` keep clear ownership so the ingestion layer or recommendation module could be split out after the pilot. New sources (TikTok, Reels) are added as new adapters in `ingestion/adapters/` only.

## Deployment & Operations (pilot)

| Process | Instances | Notes |
|---|---|---|
| `api` (Uvicorn) | 2 containers × 4 workers | Stateless; each worker holds a ≈ 4 MB catalog mirror |
| `worker` (Celery) | 1 (concurrency 2) | Ingestion + maintenance |
| `beat` | exactly 1 | Schedule in research R-01 |
| `frontend` (Next.js) | 2 | Or a static/edge host that supports Next.js 15 |
| PostgreSQL 16 | managed, daily backups kept 30 days | |
| Redis 7.4 | managed, AOF on, `noeviction` | |

Observability: structlog JSON logs with request IDs. Logs identify users only by their internal UUID, never by e-mail, name, password or token, and are kept at most 30 days, so they need no separate handling on reset or deletion (constitution Principle II); `Server-Timing` on `/feed`; `/admin/health` for batch status (FR-032), on-time rate (SC-001), cache sync, quota and client playback latency (SC-003); an alert when no batch is `active` for today by 00:05 UTC or the cache is out of sync for > 10 min.

## Later phase: ML ranker

**Not part of the pilot build.** The pilot ranks with the fixed formula in research R-08, because a model can't be trained before creators have used the app. The pilot does build the logging the model will need (research R-23). The ML phase then only adds a new scorer. The data model, the API, the candidate tiers and the hard re-ranking rules stay the same.

| Step | What | Details |
|---|---|---|
| 0. Now (pilot) | Log every served item with its features, score, reason and `ranker_version` | `served_items`, `viewing_events.feed_item_id` (R-23) |
| 1. Entry criteria | ≥ 4 weeks of logging, ≥ 50,000 impressions, ≥ 1,000 saves | Starting points; review against pilot data |
| 2. Training data | `served_items` joined to events, graded 0–4 from FR-014 signals | Save 4 · open original 3 · watched to the end 2 · shown 1 · skip / not interested 0 |
| 3. Model | LightGBM `lambdarank`, grouped by feed page | CPU only, trains in minutes |
| 4. Offline evaluation | Last 7 days held out; must beat the baseline on NDCG@10 and save rate in the top 10 | |
| 5. Serving | Model loaded in each API worker, < 10 ms for 2,000 candidates | Keeps `/feed` ranking p95 < 50 ms |
| 6. Rollout | Per-user A/B test, 50/50 for 2 weeks; primary metric saves per session | Guardrails: skip rate, SC-003, SC-004, SC-008. One config change returns to the baseline |
| 7. Retraining | Weekly Celery task; promote only if it beats the current model | |

Full decision and rationale: [research.md R-24](research.md#r-24-later-phase-ml-ranker-not-in-the-pilot-build).

## Requirement Coverage

| Requirement | Design element |
|---|---|
| FR-001, FR-002, FR-003, FR-004 | Adapter pattern, YouTube Shorts adapter, Shorts filter, 30-day window (R-02 – R-04) |
| FR-005, FR-006, FR-007, FR-008 | Snapshots, batch state machine, availability, `Freshness` object (R-05, R-07) |
| FR-009 – FR-012 | Swiper + player pool, info panel, Open original (R-15, R-16) |
| FR-013 – FR-020 | Scoring, profile, events, re-ranker, fallbacks, blocklist, history (R-08 – R-12) |
| FR-021 – FR-023 | Trends builder, `/trends`, `/trends/{id}` with `history_7d` (R-13) |
| FR-024, FR-025 | `saved_ideas.snapshot_metadata` (R-17) |
| FR-026 – FR-031 | Niches, reset, accounts, terms, deletion (R-14, R-18) |
| FR-032 | `/admin/health` |
| SC-001 | 23:00 run, 23:30 retry, 23:55 deadline, on-time metric |
| SC-002 | Tiers 1–4 limited to active + previous batch |
| SC-003, SC-009 | Preloading, in-memory catalog, k6 thresholds |
| SC-004, SC-008 | Niche share rule, impression-based blocklist |
| SC-007 | Labels vs previous successful batch only, integration test |

## Complexity Tracking

> No violations of [constitution v1.0.0](../../.specify/memory/constitution.md), so no exceptions are recorded. The items below are deliberate additions beyond the simplest possible design, justified here as Principle VI requires.

| Addition | Why Needed | Simpler Alternative Rejected Because |
|---|---|---|
| In-process catalog mirror on top of Redis | `/feed` ranking < 50 ms at 1,000 CCU | Pulling ≈ 2 MB from Redis per request wastes bandwidth and adds 10–30 ms |
| Backend-issued JWTs alongside Auth.js sessions | FastAPI must check Bearer tokens without depending on Auth.js's encrypted session format | Sharing Auth.js JWE between Node and Python couples the backend to Auth.js internals |
| `FixtureCollectorAdapter` | Quota-free local runs, seed data and deterministic integration tests | Mocking HTTP per test does not exercise the full pipeline |
| Impression counter for the blocklist | SC-008 requires "next 20 videos shown" at 100% | Time- or served-count-based blocks can expire before 20 videos are shown |
| `served_items` feature log | Training data for the later ML ranker; features at serve time cannot be rebuilt afterwards | Logging only score components in `viewing_events.context` loses most features and every served-but-unseen item |
