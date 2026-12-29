---

description: "Task list for the Daily Trending Short-Video Feed for Content Creators"
---

# Tasks: Daily Trending Short-Video Feed for Content Creators

**Input**: Design documents from `specs/001-short-video-recommendation/`: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/openapi.yaml](contracts/openapi.yaml), [quickstart.md](quickstart.md), [pipeline.md](pipeline.md)

**Prerequisites**: plan.md and spec.md (required); research.md, data-model.md, contracts/, quickstart.md (all available). Governed by [constitution v1.0.0](../../.specify/memory/constitution.md).

**Tests**: Included. Constitution Principle III requires an automated test for every acceptance scenario and hard recommendation rule, and a contract test for every API route. Tests are listed first in each phase so they can be written before the code they cover; they MUST pass before the phase's checkpoint.

**Organization**: Phases follow the requested order: Setup & Docker → Database Migrations & Seed → Core Ingestion & Recommender Pipeline → User Stories 1–5 in priority order → Testing & Optimization. Each phase ends with an explicit **Checkpoint** task.

**Conflicts between documents**: research.md wins over pipeline.md and plan.md (constitution, "Precedence of documents").

## Format: `[ID] [P?] [Story?] [FR-xxx?] Description`

- **[P]**: Can run in parallel (different files, no dependency on an unfinished task)
- **[USn]**: The user story the task belongs to. Used only in User Story phases (Phases 4–8). Setup, foundation and final-phase tasks serve every story and carry no story tag
- **[FR-xxx]**: The functional requirement(s) the task implements or verifies. Omitted only for pure infrastructure tasks that implement no single requirement
- **data-model.md `table.column`**: Canonical field constraints (types, lengths, enums, nullability, checks). Tasks cite them instead of repeating them
- Every task names its exact file path(s), relative to the repository root

## Path Conventions

Web application per [plan.md, Project Structure](plan.md#project-structure): `backend/app/...`, `backend/tests/...`, `backend/alembic/...`, `frontend/app/...`, `frontend/src/...`, `frontend/e2e/...`. A few files not named in plan.md (for example `backend/app/core/email.py` or `frontend/src/components/trends/TrendCard.tsx`) are placed inside the folders plan.md defines.

---

## Phase 1: Setup & Docker

**Purpose**: Repository skeleton, tooling, local infrastructure and container images.

- [X] T001 Create the backend package skeleton from plan.md Project Structure: `__init__.py` in every folder under `backend/app/` (core, db, redis, modules and each module, ingestion/adapters, worker), starting with `backend/app/__init__.py` and `backend/app/modules/__init__.py`
- [X] T002 Create `docker-compose.yml` at the repository root with PostgreSQL 16, Redis 7.4 (`--appendonly yes`, `--maxmemory 512mb`, `--maxmemory-policy noeviction`) and Mailpit, with health checks, exactly as in quickstart.md §2
- [X] T003 [P] Create `backend/pyproject.toml` (uv, Python 3.12) with FastAPI 0.115, SQLAlchemy 2.0 + asyncpg, Alembic, Pydantic v2 + pydantic-settings, Celery 5.4, redis-py 5, httpx, google-auth, PyJWT, argon2-cffi, msgpack, structlog; dev group: pytest, pytest-asyncio, pytest-cov, testcontainers, respx, fakeredis, schemathesis, ruff, mypy; ruff and mypy settings in the same file
- [X] T004 [P] Create `backend/.env.example` with every variable in quickstart.md §3 plus the tuning settings named in research.md: `RANKING_WEIGHTS`, `HALF_LIFE_DAYS=2`, `CATALOG_MAX=1500`, `NICHE_FLOOR=40`, `MIN_FIRST_BATCH=250`, `TREND_MIN_VIDEOS=3`, `QUOTA_SOFT_LIMIT=8000`, `COLLECTOR_ADAPTERS=fixture`, `REGION_CODE`, `RELEVANCE_LANGUAGE`
- [X] T005 [P] Create `frontend/package.json` and `frontend/tsconfig.json` (Next.js 15, React 19, TypeScript 5, Tailwind CSS v4, Swiper 11, next-auth@5, openapi-typescript, openapi-fetch, @tanstack/react-query 5, @serwist/next, @playwright/test; script `gen:api` pointing at `../specs/001-short-video-recommendation/contracts/openapi.yaml`)
- [X] T006 [P] Create `frontend/next.config.ts` and `frontend/.env.example` with the variables in quickstart.md §4 (`NEXT_PUBLIC_API_BASE_URL`, `AUTH_SECRET`, `AUTH_GOOGLE_ID`, `AUTH_GOOGLE_SECRET`, `NEXT_PUBLIC_PLAYER_DRIVER`)
- [X] T007 [P] Configure Tailwind CSS v4 in `frontend/app/globals.css` and `frontend/postcss.config.mjs` (portrait, full-height mobile layout defaults)
- [X] T008 [P] Create `.gitignore` at the repository root excluding `.env`, `.env.local`, `.venv/`, `node_modules/`, `.next/`, `backend/tests/load/k6/tokens.json` and coverage output (constitution Principle II: no secrets in the repository)
- [X] T009 [P] Create `backend/Dockerfile` with one image used by the `api` (Uvicorn), `worker` and `beat` (Celery) processes, per plan.md Deployment & Operations
- [X] T010 [P] Create `frontend/Dockerfile` for the Next.js production build
- [X] T011 [P] Configure linting and formatting in `frontend/eslint.config.mjs` and `frontend/.prettierrc`
- [X] T012 [P] Create `frontend/playwright.config.ts` with projects `mobile-chrome` (Pixel 7) and `mobile-safari` (iPhone 14), a web server started with `NEXT_PUBLIC_PLAYER_DRIVER=fake`, and an `@smoke` tag for nightly runs with the real player (quickstart.md §6.2)
- [X] T013 Checkpoint: `docker compose up -d` shows postgres and redis as healthy; `uv sync` in `backend/` and `pnpm install` in `frontend/` succeed; `ruff check backend/app` and `pnpm lint` run cleanly on the empty skeleton (quickstart.md §2–§4)

---

## Phase 2: Database Migrations & Seed

**Purpose**: Configuration, database and Redis access, every table from data-model.md as SQLAlchemy models and Alembic migrations, the niche seed data and the fixture catalog that later seeds demo data without YouTube quota.

**Note**: The demo-data seeder (`seed_demo_data.py`) runs the real pipeline, so it is built at the end of Phase 3 (T087). This phase seeds the niches and prepares the fixture catalog it will use.

**⚠️ CRITICAL**: No user story work can begin until Phases 2 and 3 are complete.

### Core infrastructure

- [ ] T014 Implement settings in `backend/app/core/config.py` (pydantic-settings; every variable from T004, `RANKING_WEIGHTS` parsed into the four weights of research.md R-08)
- [ ] T015 [P] Implement the injectable UTC clock in `backend/app/core/clock.py`, with an override hook used later by tests and the `freeze-time` dev command (research.md R-20)
- [ ] T016 [P] Implement structured JSON logging in `backend/app/core/logging.py` (structlog, request IDs; users identified only by internal UUID, never by e-mail, name, password or token; plan.md Observability, constitution Principle II)
- [ ] T017 Implement `DeclarativeBase`, the UUIDv7 primary-key mixin and `created_at`/`updated_at` mixin in `backend/app/db/base.py`, and the async engine and session factory in `backend/app/db/session.py` (data-model.md Conventions) 
- [ ] T018 [P] Implement the async Redis client in `backend/app/redis/client.py` and every key builder and TTL from data-model.md §7 in `backend/app/redis/keys.py`
- [ ] T019 Configure Alembic for async SQLAlchemy in `backend/alembic.ini` and `backend/alembic/env.py`, importing the models of every module

### Models (data-model.md is canonical for every constraint)

- [X] T020 [P] [FR-028, FR-029, FR-030] Create `User`, `AuthIdentity`, `RefreshToken` and `PasswordResetToken` models in `backend/app/modules/auth/models.py` per data-model.md `users.email`, `users.password_hash`, `users.display_name`, `users.role`, `users.onboarding_status`, `users.terms_version`, `users.terms_accepted_at`, `users.timezone`, `users.email_verified_at`, `users.last_active_at`, `auth_identities.user_id`, `auth_identities.provider`, `auth_identities.provider_subject` (UNIQUE with `provider`), `refresh_tokens.user_id`, `refresh_tokens.family_id`, `refresh_tokens.token_hash`, `refresh_tokens.expires_at`, `refresh_tokens.revoked_at`, `refresh_tokens.replaced_by_id`, `password_reset_tokens.user_id`, `password_reset_tokens.token_hash`, `password_reset_tokens.expires_at`, `password_reset_tokens.used_at`
- [ ] T021 [P] [FR-026] Create the `Niche` model in `backend/app/modules/niches/models.py` per data-model.md `niches.id`, `niches.slug`, `niches.name`, `niches.search_queries`, `niches.keywords`, `niches.youtube_category_ids`, `niches.related_niche_ids`, `niches.is_selectable`, `niches.sort_order`, `niches.is_active`
- [ ] T022 [P] [FR-026, FR-031] Create `UserNiche` and `AccountDeletionLog` models in `backend/app/modules/users/models.py` per data-model.md `user_niches.user_id`, `user_niches.niche_id`, `account_deletion_log.user_hash`, `account_deletion_log.deleted_at`
- [ ] T023 [P] [FR-003, FR-004, FR-005, FR-006, FR-007, FR-008] Create `IngestionBatch`, `Video` and `VideoSnapshot` models in `backend/app/modules/catalog/models.py` per data-model.md `ingestion_batches.batch_date`, `ingestion_batches.attempt`, `ingestion_batches.status`, `ingestion_batches.sources`, `ingestion_batches.activated_at`, `ingestion_batches.started_at`, `ingestion_batches.finished_at`, `ingestion_batches.video_count`, `ingestion_batches.trend_count`, `ingestion_batches.expected_video_count`, `ingestion_batches.quota_units_used`, `ingestion_batches.failure_reason`, `ingestion_batches.stats` (incl. both partial unique indexes), `videos.platform`, `videos.platform_video_id`, `videos.original_url`, `videos.channel_id`, `videos.channel_name`, `videos.channel_url`, `videos.title`, `videos.caption`, `videos.source_topics`, `videos.published_at`, `videos.thumbnail_url`, `videos.hashtags`, `videos.niche_ids`, `videos.primary_niche_id`, `videos.sound_name`, `videos.duration_seconds`, `videos.language`, `videos.availability`, `videos.unavailable_since`, `videos.first_seen_batch_id`, `videos.last_seen_batch_id`, `video_snapshots.batch_id`, `video_snapshots.video_id`, `video_snapshots.captured_at`, `video_snapshots.view_count`, `video_snapshots.like_count`, `video_snapshots.comment_count`, `video_snapshots.views_gained_24h`, `video_snapshots.growth_pct`, `video_snapshots.trending_score`, `video_snapshots.trend_norm`, `video_snapshots.in_catalog`, `video_snapshots.features`
- [ ] T024 [P] [FR-021, FR-022, FR-023] Create `Trend` and `TrendSnapshot` models in `backend/app/modules/trends/models.py` per data-model.md `trends.kind`, `trends.key`, `trends.display_name`, `trends.topic_niche_id`, `trends.first_seen_batch_id`, `trend_snapshots.batch_id`, `trend_snapshots.trend_id`, `trend_snapshots.niche_id` (UNIQUE with batch and trend, `NULLS NOT DISTINCT`), `trend_snapshots.daily_popularity`, `trend_snapshots.video_count`, `trend_snapshots.ranking_score`, `trend_snapshots.rank`, `trend_snapshots.label`, `trend_snapshots.previous_popularity`, `trend_snapshots.change_pct`, `trend_snapshots.top_video_ids`
- [ ] T025 [P] [FR-014, FR-015] Create the `ViewingEvent` model in `backend/app/modules/events/models.py` per data-model.md `viewing_events.user_id`, `viewing_events.video_id`, `viewing_events.batch_id`, `viewing_events.session_id`, `viewing_events.feed_item_id`, `viewing_events.client_event_id` (UNIQUE with `user_id`), `viewing_events.event_type`, `viewing_events.surface`, `viewing_events.position`, `viewing_events.watch_ms`, `viewing_events.duration_ms`, `viewing_events.watch_ratio`, `viewing_events.loop_count`, `viewing_events.start_latency_ms`, `viewing_events.signal_weight`, `viewing_events.context`, `viewing_events.occurred_at`, `viewing_events.received_at`
- [ ] T026 [P] [FR-013, FR-014, FR-027] Create `InterestProfile` and `ServedItem` models in `backend/app/modules/recommendation/models.py` per data-model.md `interest_profiles.user_id`, `interest_profiles.weights`, `interest_profiles.version`, `interest_profiles.event_count`, `interest_profiles.last_reset_at`, `served_items.feed_item_id`, `served_items.user_id`, `served_items.session_id`, `served_items.batch_id`, `served_items.video_id`, `served_items.position`, `served_items.reason`, `served_items.ranker_version`, `served_items.score`, `served_items.features`, `served_items.served_at`
- [ ] T027 [P] [FR-024, FR-025] Create the `SavedIdea` model in `backend/app/modules/ideas/models.py` per data-model.md `saved_ideas.user_id`, `saved_ideas.item_type`, `saved_ideas.video_id`, `saved_ideas.trend_id`, `saved_ideas.source_key` (UNIQUE with `user_id`), `saved_ideas.note`, `saved_ideas.snapshot_metadata` (incl. the CHECK on `original_url`), `saved_ideas.snapshot_refreshed_at`

### Migrations and seed data

- [ ] T028 [FR-028, FR-029, FR-030] Write `backend/alembic/versions/0001_extensions_enums_accounts.py`: enable `citext`; create every PostgreSQL ENUM type from data-model.md; create `users`, `auth_identities`, `refresh_tokens`, `password_reset_tokens`
- [ ] T029 [FR-026] Write `backend/alembic/versions/0002_niches_seed.py`: create `niches` and `user_niches` and insert the 8 niches plus `general` (id 99) with ids, slugs, names and related niches from data-model.md §3, plus starter `search_queries` and `keywords` (2 queries per niche, research.md R-02)
- [ ] T030 [FR-003, FR-005, FR-006, FR-021, FR-022] Write `backend/alembic/versions/0003_catalog_trends.py`: create `ingestion_batches`, `videos`, `video_snapshots`, `trends`, `trend_snapshots` with every index, partial unique index and cascade in data-model.md §4
- [ ] T031 [FR-014, FR-024, FR-027, FR-031] Write `backend/alembic/versions/0004_behavior_ideas.py`: create `viewing_events`, `served_items`, `interest_profiles`, `saved_ideas`, `account_deletion_log` with the cascades, `SET NULL` rules and indexes in data-model.md §2, §5 and §6
- [ ] T032 [P] Create the deterministic fixture catalog generator in `backend/tests/fixtures/fixture_catalog.py` (and `backend/tests/fixtures/__init__.py`): N days × M videos over 8 niches, ≈ 35% carried over between days with growing view counts, some hidden likes and turned-off comments (`None`), some videos that disappear (research.md R-20)
- [ ] T033 [P] Create shared test fixtures in `backend/tests/conftest.py`: testcontainers PostgreSQL 16 and Redis 7.4 with migrations applied for integration tests, `fakeredis` for unit tests, and a frozen-clock fixture using `backend/app/core/clock.py`
- [ ] T034 Checkpoint: on a fresh database `uv run alembic upgrade head`, then `alembic downgrade base` and `upgrade head` again, all succeed; `niches` has 9 rows (8 selectable); inserting a second `active` row into `ingestion_batches` is rejected by the partial unique index; the fixture generator returns identical output for the same seed (quickstart.md §7, item 1)

---

## Phase 3: Core Ingestion & Recommender Pipeline

**Purpose**: Everything every story depends on: the API core and accounts (all endpoints need a signed-in creator), the daily ingestion pipeline with atomic activation, the in-memory catalog, and the recommender core (profile, history, candidate tiers, features, scorer, re-ranker, serving log).

**⚠️ CRITICAL**: Blocks all user stories. Tests in each sub-section are written first.

### 3.1 API core and accounts

- [ ] T035 Implement `AppError`, the `ErrorResponse` envelope and every `ErrorCode` from contracts/openapi.yaml in `backend/app/core/errors.py`
- [ ] T036 [P] Implement the Redis token-bucket rate limiter in `backend/app/core/ratelimit.py` (`429 RATE_LIMITED` with `Retry-After`; 10 requests/min per IP and per e-mail on `/auth/*`, research.md R-14)
- [ ] T037 [FR-028, FR-029] Implement JWT issue/verify (HS256, 15-minute access tokens, claims per research.md R-14), Argon2id hashing and the `current_user`, `require_admin` and terms-accepted dependencies in `backend/app/core/security.py`
- [ ] T038 Create the FastAPI app in `backend/app/main.py`: routers under `/api/v1`, error handlers mapping to `ErrorResponse`, CORS limited to `CORS_ORIGINS`, request-ID middleware, and `GET /healthz` (PostgreSQL and Redis reachable, catalog loaded)
- [ ] T039 [P] Create the contract-test harness in `backend/tests/contract/conftest.py`: load `specs/001-short-video-recommendation/contracts/openapi.yaml` with schemathesis against the ASGI app, with a signed-in demo-user token fixture
- [ ] T040 [P] [FR-029, FR-030] Write `backend/tests/integration/test_auth_flows.py`: register requires terms, login, refresh rotation and reuse detection (whole family revoked), logout, password reset via a stubbed mailer, Google token exchange with mocked JWKS, `403 TERMS_NOT_ACCEPTED` until `PATCH /me` (quickstart.md §6.1)
- [ ] T041 [FR-029, FR-030] Implement register, login, refresh rotation and logout in `backend/app/modules/auth/schemas.py` and `backend/app/modules/auth/service.py`, validating per data-model.md `users.email` and `users.password_hash` (password rules in data-model.md §2) and the refresh-token family rule in data-model.md `refresh_tokens.family_id`
- [ ] T042 [FR-029] Expose `POST /auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout` in `backend/app/modules/auth/router.py` with rate limits
- [ ] T043 [FR-029] Implement forgot/reset password (single-use, 1-hour token per data-model.md `password_reset_tokens.expires_at` and `password_reset_tokens.used_at`; all refresh tokens revoked on reset) in `backend/app/modules/auth/service.py`, `backend/app/modules/auth/router.py` and the SMTP sender `backend/app/core/email.py`
- [ ] T044 [P] [FR-029] Implement Google ID-token verification (`aud`, `email_verified`) and `POST /auth/oauth/google` (create or link by verified e-mail; new users have `terms_accepted_at = null`) in `backend/app/modules/auth/google.py`
- [ ] T045 [FR-028, FR-030] Implement `GET /me` and `PATCH /me` (display name, timezone, `accepted_terms_version`) in `backend/app/modules/users/schemas.py`, `backend/app/modules/users/service.py` and `backend/app/modules/users/router.py`
- [ ] T046 [FR-031] Implement account deletion (`DELETE /me?confirm=true`: one transaction relying on the cascades, then delete all `user:{id}:*` Redis keys, write data-model.md `account_deletion_log.user_hash`) in `backend/app/modules/users/deletion.py` and `backend/app/modules/users/router.py` (research.md R-18)
- [ ] T047 [P] Generate the typed API client: run `pnpm gen:api` to create `frontend/src/lib/api/schema.d.ts`, and implement `frontend/src/lib/api/client.ts` (openapi-fetch with the Bearer token from the session)
- [ ] T048 [FR-029] Configure Auth.js v5 in `frontend/auth.ts` (Credentials provider calling `/auth/login`; Google provider exchanging the ID token via `/auth/oauth/google`; JWT session storing backend tokens; refresh 60 s before expiry) and `frontend/app/api/auth/[...nextauth]/route.ts`
- [ ] T049 [FR-030] Implement route protection and the terms redirect in `frontend/middleware.ts`
- [ ] T050 [FR-028] Create the root layout `frontend/app/layout.tsx` with session and TanStack Query providers in `frontend/src/components/ui/Providers.tsx`
- [ ] T051 [P] [FR-029, FR-030] Build the sign-in and sign-up screens (terms checkbox required) in `frontend/app/(auth)/sign-in/page.tsx` and `frontend/app/(auth)/sign-up/page.tsx`
- [ ] T052 [P] [FR-029] Build the forgot-password and reset-password screens in `frontend/app/(auth)/forgot-password/page.tsx` and `frontend/app/(auth)/reset-password/page.tsx`
- [ ] T053 [P] [FR-030] Build the terms screen in `frontend/app/(app)/terms/page.tsx`: app terms, privacy policy covering every use of data including training recommendation models (research.md R-23), and links to the YouTube Terms of Service and Google Privacy Policy (research.md R-16)

### 3.2 Ingestion pipeline (tests first)

- [ ] T054 [P] [FR-013] Write `backend/tests/unit/test_scoring.py`: decay with half-life 2; first-sighting fallback; `growth_pct` null on first sighting; percentile normalisation; `like_rate` and `comment_rate` null when counts are hidden (research.md R-07)
- [ ] T055 [P] [FR-001, FR-002, FR-003] Write `backend/tests/unit/test_youtube_adapter.py` with respx: Shorts filter (≤ 180 s, portrait, embeddable, public), hashtag parsing drops `#shorts`/`#short`, hidden likes and turned-off comments → `None`, 50-ID batching, original URL format (research.md R-03)
- [ ] T056 [P] [FR-006] Write `backend/tests/unit/test_validation.py` and `backend/tests/unit/test_selection.py`: fail below 50% of the 7-batch average, first-batch floor of 250, top-1,500 selection with a 40-per-niche floor (research.md R-05, R-07)
- [ ] T057 [P] [FR-021, FR-022, FR-023] Write `backend/tests/unit/test_trend_builder.py`: `new`/`rising`/`falling`, tie → `falling`, first day all `new`, ≥ 3-video hashtag threshold, niche scope rule, history length ≤ 7 (research.md R-13)
- [ ] T058 [P] [FR-001] Write `backend/tests/unit/test_quota.py` and `backend/tests/unit/test_niche_classifier.py`: units recorded before each call, Pacific-time quota day, discovery stops at the soft limit; niche assignment order and the `general` fallback
- [ ] T059 [P] [FR-005, FR-006, FR-022] Write `backend/tests/integration/test_two_batch_cycle.py`: day 1 → `active`, all trends `new`, Redis loaded; day 2 → day 1 `retired`, `catalog:previous` = day 1, labels and growth match hand-computed fixture values (SC-007)
- [ ] T060 [P] [FR-006] Write `backend/tests/integration/test_activation_atomicity.py`: failures injected after the Redis load and after the PostgreSQL commit never leave two active batches; the reconciler repairs the Redis pointer (research.md R-05)
- [ ] T061 [FR-001, FR-003] Define `BaseCollectorAdapter`, `CollectedVideo` (every FR-003 field incl. comment count), `NicheQuery` and `RefreshResult` in `backend/app/modules/ingestion/adapters/base.py` (research.md R-04)
- [ ] T062 [P] [FR-001] Implement `QuotaLedger` in `backend/app/modules/ingestion/quota.py` (Redis key `quota:youtube:{pacific_date}`, `QUOTA_SOFT_LIMIT`, research.md R-02)
- [ ] T063 [FR-001, FR-002, FR-003, FR-004] Implement `YouTubeShortsAdapter` in `backend/app/modules/ingestion/adapters/youtube_shorts.py`: `search.list` with the parameters in research.md R-02, `videos.list` in batches of 50 with `part=snippet,contentDetails,statistics,topicDetails,status,player`, `is_short` per research.md R-03, hashtags, comment count from `statistics`, `build_original_url`
- [ ] T064 [P] [FR-001] Implement `FixtureCollectorAdapter` in `backend/app/modules/ingestion/adapters/fixture.py` using `backend/tests/fixtures/fixture_catalog.py` (no network, no quota)
- [ ] T065 [FR-001] Implement the adapter registry selected by `COLLECTOR_ADAPTERS` in `backend/app/modules/ingestion/adapters/registry.py`
- [ ] T066 [P] [FR-005, FR-013] Implement scoring in `backend/app/modules/ingestion/scoring.py`: `views_gained_24h`, `growth_pct`, `trending_score` with `HALF_LIFE_DAYS`, `trend_norm` percentile, and data-model.md `video_snapshots.features` (`score_hl1`, `score_hl2`, `score_hl4`, `like_rate`, `comment_rate`, `age_days`) per research.md R-07
- [ ] T067 [P] [FR-013] Implement the niche classifier in `backend/app/modules/ingestion/niche_classifier.py` (search origin, then category/topics, then keywords; sets data-model.md `videos.niche_ids` and `videos.primary_niche_id`; `general` fallback)
- [ ] T068 [P] [FR-004] Implement catalog selection in `backend/app/modules/ingestion/selection.py` (`CATALOG_MAX`, `NICHE_FLOOR`, only available Shorts published within 30 days; sets data-model.md `video_snapshots.in_catalog`)
- [ ] T069 [P] [FR-006] Implement batch validation in `backend/app/modules/ingestion/validation.py` (50% of the 7-batch average, `MIN_FIRST_BATCH`; stores both numbers in data-model.md `ingestion_batches.stats` and sets `ingestion_batches.failure_reason = below_threshold`)
- [ ] T070 [FR-021, FR-022, FR-023] Implement the trend builder in `backend/app/modules/trends/builder.py`: topic and hashtag trends per niche scope and "all", `daily_popularity`, decayed `ranking_score`, labels against the previous successful batch, `change_pct`, top 20 video IDs (research.md R-13)
- [ ] T071 [FR-013] Implement the Redis catalog loader, the msgpack `CatalogEntry` (fields in data-model.md §7, incl. `comment_count`) and the per-worker `CatalogMirror` (version check on `catalog:active`, reload under an asyncio lock, `catalog:activated` listener) in `backend/app/modules/catalog/cache.py` (research.md R-06)
- [ ] T072 [FR-008] Implement the `Freshness` object (all fields of the openapi `Freshness` schema: `batch_date`, `last_updated_at`, `is_stale`, `stale_days`, `notice`, `latest_attempt_status`) in `backend/app/modules/catalog/freshness.py`
- [ ] T073 [FR-006] Implement atomic activation (Redis load and count check → one PostgreSQL transaction retiring the old batch → Redis `MULTI/EXEC` pointer swap and `PUBLISH`) and the reconciler in `backend/app/modules/ingestion/activation.py` (research.md R-05)
- [ ] T074 [FR-001, FR-004, FR-005, FR-006, FR-007] Implement the step orchestration in `backend/app/modules/ingestion/pipeline.py`: refresh last-7-batch videos (mark missing as unavailable per data-model.md `videos.availability`), discover, enrich, snapshot and score, assign niches, select, validate, build trends, activate; record data-model.md `ingestion_batches.quota_units_used` and per-step `stats` (pipeline.md §3)
- [ ] T075 [FR-001, FR-006] Create the Celery app in `backend/app/worker/celery_app.py` and the tasks `run_daily_batch`, `retry_if_failed`, `enforce_deadline` and `reconcile_catalog_cache` with the `lock:ingestion` lock in `backend/app/modules/ingestion/tasks.py`
- [ ] T076 [FR-004, FR-005] Add the `cleanup` maintenance task (snapshots older than 30 days, videos older than 30 days, Redis keys of batches that are neither active nor previous) to `backend/app/modules/ingestion/tasks.py`
- [ ] T077 [FR-001] Define the Celery Beat schedule (23:00, 23:30, 23:55, 00:15 UTC, every 5 minutes) in `backend/app/worker/schedule.py` (research.md R-01)
- [ ] T078 [FR-001] Implement `ingest --now --adapter <name>` in `backend/app/cli.py`

### 3.3 Recommender core (tests first)

- [ ] T079 [P] [FR-014, FR-015] Write `backend/tests/unit/test_profile.py`: signal weights per research.md R-09 (save +3, not interested −3, completed +1.5, brief −0.3, skip −0.6, open original +1, idea removal 0), lazy 7-day decay, clamp to [−10, 10], 300-key limit
- [ ] T080 [P] [FR-016, FR-017, FR-018] Write `backend/tests/unit/test_reranker.py`: never a 3rd consecutive video from one creator or 6th from one topic, also across page boundaries; exploration exactly at positions `p mod 10 == 7`; ≥ 6 of 10 non-exploration slots in-niche when available (SC-004); no video watched in the last 7 days
- [ ] T081 [P] [FR-018] Write `backend/tests/unit/test_candidates.py`: tier order 1 → 5, tiers 1–4 only from the active and previous batch (SC-002), `rewatch_oldest` ordered by oldest last-seen, `503 CATALOG_UNAVAILABLE` only for an empty catalog (research.md R-11)
- [ ] T082 [P] [FR-013] Write `backend/tests/unit/test_features.py`: the feature vector has every field of `feature_schema_version` 1 (data-model.md `served_items.features`) and the score recomputed from it equals the served score
- [ ] T083 [FR-013, FR-014, FR-015] Implement the interest profile (lazy decay, signal weights, hashtag ½ and creator ¼ weight, Redis hot copy with data-model.md `interest_profiles.version` increments, PostgreSQL write-through) in `backend/app/modules/recommendation/profile.py`
- [ ] T084 [P] [FR-018] Implement the 7-day watch history ZSET (`ZADD`, trim, `EXPIRE 8d`, rebuild from `viewing_events`) in `backend/app/modules/recommendation/history.py`
- [ ] T085 [P] [FR-015, FR-017] Implement feed session state (`feed:session:{sid}` and `:served`, last 5 creators and topics, position) in `backend/app/modules/recommendation/session.py`
- [ ] T086 [FR-013, FR-018] Implement candidate tiers 1–5 with `reason` values (`niche`, `related_niche`, `popular`, `previous_batch`, `rewatch_oldest`) in `backend/app/modules/recommendation/candidates.py` (research.md R-11)
- [ ] T087 [FR-001, FR-006] Implement `backend/scripts/seed_demo_data.py`: runs the real pipeline with `FixtureCollectorAdapter` for `--days`, `--videos-per-day`, `--niches`; `--users demo` (demo and admin accounts with terms accepted), `--demo-niche <slug>` (sets the demo user's niches directly so Story 1 can be tested before the onboarding screen exists, per spec Story 4), `--users load:N` (writes `backend/tests/load/k6/tokens.json`), `--fail-latest`, `--reset`, `--real-ids` (quickstart.md §3)
- [ ] T088 [FR-013] Implement the feature-vector builder (video, match and context groups of data-model.md `served_items.features`) in `backend/app/modules/recommendation/features.py` (research.md R-23)
- [ ] T089 [FR-013] Implement the linear scorer (`RANKING_WEIGHTS`, affinity `tanh`, seeded jitter, score components) in `backend/app/modules/recommendation/scorer.py` (research.md R-08)
- [ ] T090 [FR-016, FR-017, FR-018] Implement the greedy re-ranker (creator ≤ 2 and topic ≤ 5 in a row, history and session exclusion, exploration slot at `p mod 10 == 7`, niche share ≥ 6/10) in `backend/app/modules/recommendation/reranker.py` (research.md R-10)
- [ ] T091 [FR-013] Implement the background serving log (batched insert of data-model.md `served_items` rows with `ranker_version = baseline-linear-v1`; failures logged, never raised) in `backend/app/modules/recommendation/serving_log.py`
- [ ] T092 Checkpoint: `uv run python -m scripts.seed_demo_data --reset --days 3 --videos-per-day 600 --niches 8 --users demo --demo-niche food` ends with D-2 and D-1 `retired`, D `active`, mixed trend labels (quickstart.md §3 expected table); `uv run python -m app.cli ingest --now --adapter fixture` produces a new active batch; Redis `catalog:active` matches PostgreSQL; `POST /auth/login` returns tokens for the demo user; `pytest tests/unit tests/integration/test_two_batch_cycle.py tests/integration/test_activation_atomicity.py tests/integration/test_auth_flows.py` passes (quickstart.md §7, item 2)

---

## Phase 4: User Story 1 - Browse today's popular videos in my niche (Priority: P1) 🎯 MVP

**Goal**: A creator opens the app and swipes through a full-screen vertical feed of today's popular Shorts, ordered toward their niche, with popularity figures and a link to each original, learning from what they watch and skip.

**Independent Test** (spec.md): Load one day's collection of popular videos across several topics. A tester who picks "Food" as their niche sees mostly food videos, each with popularity figures and a link to the original, and the next videos change as they skip or save. *Saves are added by Story 3; this phase verifies learning from watching to the end and skipping, and Story 3's checkpoint re-checks it with saves.*

### Tests for User Story 1 (write first)

- [ ] T093 [P] [US1] [FR-013, FR-014, FR-015] Write contract tests for `GET /feed` and `POST /events/batch` in `backend/tests/contract/test_feed_events_contract.py`
- [ ] T094 [P] [US1] [FR-013, FR-014, FR-015, FR-018] Write `backend/tests/integration/test_feed_session_flow.py`: page 1 → events (completes, skips) → page 2 reflects the profile (`profile_version` increased), no duplicates in a session, ≥ 12 of the first 20 from the chosen niche (SC-004), one `served_items` row per served item joined to events by `feed_item_id`
- [ ] T095 [P] [US1] [FR-009, FR-010, FR-011] Write `frontend/e2e/swipe.spec.ts`: first slide autoplays; swipe up ×5 and down ×2 with touch gestures; exactly one player playing; `index+1` and `index+2` players exist and are paused; tap pauses and resumes; swipe-to-playing < 1,000 ms from `performance` marks (quickstart.md §6.2)
- [ ] T096 [P] [US1] [FR-011] Write `frontend/e2e/offline.spec.ts`: after `context.setOffline(true)` the current video keeps playing and the next slide shows "Couldn't load this video" with Retry (spec Edge Cases)

### Backend for User Story 1

- [ ] T097 [US1] [FR-012, FR-013, FR-016, FR-017, FR-018] Implement `GET /feed` in `backend/app/modules/recommendation/schemas.py` and `backend/app/modules/recommendation/router.py`: ensure the mirror, load profile, niches, seen set and session, run candidates → scorer → re-ranker, return `FeedPage` (`VideoCard` incl. `comment_count`, `Freshness`, `profile_version`), set `Server-Timing: rank;dur=`, and schedule the serving log as a background task
- [ ] T098 [US1] [FR-014, FR-015] Implement event processing in `backend/app/modules/events/schemas.py` and `backend/app/modules/events/service.py`: de-duplicate by data-model.md `viewing_events.client_event_id` (Redis set, then the unique index), validate per data-model.md `viewing_events.event_type` and `viewing_events.watch_ms` (`view` needs `watch_ms` and `duration_ms`, `skip` needs `watch_ms < 2000`, ≤ 50 events), clamp `viewing_events.occurred_at`, set `viewing_events.signal_weight`, update profile and 7-day history, return `refresh_recommended` after strong signals
- [ ] T099 [US1] [FR-014, FR-015] Expose `POST /events/batch` (partial success via `rejected`, `413` over 50 events) in `backend/app/modules/events/router.py`
- [ ] T100 [US1] [FR-018] Add the `dev mark-seen --user <email> --all` helper to `backend/app/cli.py` for the "seen every video" edge case

### Frontend for User Story 1

- [ ] T101 [P] [US1] [FR-009, FR-010] Define the `PlayerDriver` interface in `frontend/src/lib/player/player-driver.ts` and implement the deterministic stub in `frontend/src/lib/player/fake-driver.ts` (same events, coloured placeholder)
- [ ] T102 [P] [US1] [FR-009, FR-010] Implement the YouTube IFrame driver in `frontend/src/lib/player/youtube-driver.ts` (`playsinline=1`, `controls=0`, `rel=0`, loop in code on `ENDED` with `loop_count`, muted autoplay with "Tap for sound" preference in `localStorage`, research.md R-15)
- [ ] T103 [US1] [FR-011] Implement the player pool (≤ 4 players for `index−1 … index+2`, `index+1`/`index+2` preloaded muted and paused, reuse or destroy outside the window) in `frontend/src/lib/player/player-pool.ts`
- [ ] T104 [P] [US1] [FR-008, FR-012] Implement UTC → local date/time formatting in `frontend/src/lib/time.ts` and compact counts ("1.8M", "hidden" for `null`) in `frontend/src/lib/format.ts`
- [ ] T105 [P] [US1] [FR-014, FR-015] Implement the event queue (buffer impression/view/skip/open_original with `feed_item_id`, flush every 5 swipes, every 10 s and on page hide, `start_latency_ms` from `performance` marks) in `frontend/src/lib/events/event-queue.ts`
- [ ] T106 [P] [US1] [FR-002, FR-012] Build `frontend/src/components/feed/VideoInfoPanel.tsx`: creator name and channel link, caption, topics, hashtags, sound if known, view, like and comment counts ("hidden" when unknown), "+N views since yesterday", publish date, "Open original"; placed so it does not cover the player's controls or branding (research.md R-16)
- [ ] T107 [P] [US1] [FR-011] Build `frontend/src/components/feed/RetrySlide.tsx` (shown when `index+1` is not playable within 6 s; Retry button)
- [ ] T108 [US1] [FR-009, FR-010] Build `frontend/src/components/feed/VideoSlide.tsx`: transparent gesture layer (tap pause/resume, swipe passed to Swiper), mute toggle, only the visible slide plays sound
- [ ] T109 [US1] [FR-009, FR-010, FR-011, FR-015] Build `frontend/src/components/feed/FeedSwiper.tsx`: Swiper 11 vertical with the virtual module, session-based paging that fetches the next page when 3 unseen items remain, refresh on `refresh_recommended`, player-pool wiring
- [ ] T110 [US1] [FR-009, FR-013] Build the For You home screen in `frontend/app/(app)/page.tsx`
- [ ] T111 [US1] Checkpoint (spec Story 1 Independent Test): with the Phase 3 seed (`--demo-niche food`), sign in as the demo user on a phone-sized viewport and confirm quickstart.md §5 rows 1.1–1.5 and 1.7: first video autoplays full-screen; swipe up and down play at once; tap pauses and resumes, videos loop; each video shows creator, caption, topics, hashtags, views, likes, comments, growth, publish date and "Open original"; ≥ 12 of the first 20 are food videos. Then watch 3 fitness videos to the end and skip food videos quickly: the next page has more fitness videos and a higher `profile_version` (row 1.6, without the save). `dev mark-seen --all` yields `previous_batch` then `rewatch_oldest` items. T093–T096 pass

---

## Phase 5: User Story 2 - See which trends are rising today (Priority: P2)

**Goal**: A "Trends" screen lists today's topics and hashtags ranked by recent popularity, labelled new, rising or falling, filterable by niche, with a trend page showing its top videos and 7-day history.

**Independent Test** (spec.md): After at least 2 daily updates, open "Trends" and check that each trend has a popularity measure and a correct "new", "rising" or "falling" label, that filtering by niche shows only that niche's trends, and that opening a trend shows its videos and a 7-day history.

### Tests for User Story 2 (write first)

- [ ] T112 [P] [US2] [FR-021, FR-023] Write contract tests for `GET /trends` and `GET /trends/{trend_id}` in `backend/tests/contract/test_trends_contract.py`
- [ ] T113 [P] [US2] [FR-021, FR-022, FR-023] Write `backend/tests/integration/test_trends_api.py`: each item's label matches `popularity_today` against the previous successful batch (SC-007); `niche_id` filter returns only that scope; ordered by `ranking_score`; `history_7d` has one point per successful batch (≤ 7); `top_videos` ignore the 7-day watch history
- [ ] T114 [P] [US2] [FR-021, FR-022, FR-023] Write `frontend/e2e/trends.spec.ts`: labels visible, niche filter, trend page with a 3-point history, top videos play in the full-screen feed

### Implementation for User Story 2

- [ ] T115 [US2] [FR-021, FR-022] Implement the trend list query (scope by niche or "all", `kind` filter, cursor pagination, Redis cache `trends:{batch_id}:{niche}:{kind}` until the next activation) in `backend/app/modules/trends/schemas.py` and `backend/app/modules/trends/service.py`
- [ ] T116 [US2] [FR-023] Implement the trend detail (`history_7d` from data-model.md `trend_snapshots` over the last 7 successful batches, `top_videos` as `VideoCard` from the active catalog) in `backend/app/modules/trends/service.py`
- [ ] T117 [US2] [FR-021, FR-023] Expose `GET /trends` and `GET /trends/{trend_id}` with `Freshness` in `backend/app/modules/trends/router.py`
- [ ] T118 [P] [US2] [FR-021, FR-022] Build `frontend/src/components/trends/TrendCard.tsx` (display name, popularity, label badge, `change_pct`) and `frontend/src/components/trends/NicheFilter.tsx`
- [ ] T119 [P] [US2] [FR-023] Build the 7-day history chart in `frontend/src/components/trends/TrendHistoryChart.tsx` (one point per available day; a single point on the first day)
- [ ] T120 [P] [US2] [FR-021] Build bottom navigation (For You, Trends, Ideas, Settings) in `frontend/src/components/ui/BottomNav.tsx` and add it to `frontend/app/(app)/layout.tsx`
- [ ] T121 [US2] [FR-021, FR-022] Build the Trends screen in `frontend/app/(app)/trends/page.tsx`
- [ ] T122 [US2] [FR-023] Build the trend detail screen in `frontend/app/(app)/trends/[trendId]/page.tsx`, playing `top_videos` in `FeedSwiper` with events sent as `surface = trend`
- [ ] T123 [US2] Checkpoint (spec Story 2 Independent Test): with the 3-day seed, confirm quickstart.md §5 rows 2.1–2.4: topics and hashtags ranked, each with popularity and a label; one hashtag's label matches its D vs D-1 popularity in the database; the Food filter shows only food-scoped trends; a trend page plays its top videos and shows a 3-point `history_7d`. T112–T114 pass

---

## Phase 6: User Story 3 - Save ideas for my next video (Priority: P3)

**Goal**: Creators save videos and trends to an "Ideas" list with notes, see them later with their details and original link even after they leave the daily catalog, and remove them once used.

**Independent Test** (spec.md): Save 3 videos and 1 trend, add a note to one, close and reopen the app, and check that all 4 are still in "Ideas" with the note, and that removing one removes it.

### Tests for User Story 3 (write first)

- [ ] T124 [P] [US3] [FR-024] Write contract tests for `GET/POST /ideas` and `GET/PATCH/DELETE /ideas/{idea_id}` in `backend/tests/contract/test_ideas_contract.py`
- [ ] T125 [P] [US3] [FR-024, FR-025] Write `backend/tests/integration/test_saved_idea_snapshot.py`: saving twice returns the existing idea (`200`); the snapshot survives the video leaving the catalog and being marked unavailable; `source_status` is `available`, `not_in_catalog` or `unavailable` as defined in data-model.md §6; saving writes a `save` event and raises the profile; removing does not change `interest_profiles.version`
- [ ] T126 [P] [US3] [FR-024] Write `frontend/e2e/save-ideas.spec.ts`: save 3 videos and 1 trend → add a note → reload → all 4 present with the note → remove one

### Implementation for User Story 3

- [ ] T127 [US3] [FR-025] Implement the server-side snapshot builder for videos and trends from the active (or previous) batch in `backend/app/modules/ideas/snapshot.py`, producing data-model.md `saved_ideas.snapshot_metadata` (video and trend shapes in data-model.md §6, incl. `stats_at_save.comment_count`) and `saved_ideas.source_key`
- [ ] T128 [US3] [FR-014, FR-024, FR-025] Implement the ideas service in `backend/app/modules/ideas/schemas.py` and `backend/app/modules/ideas/service.py`: create (idempotent by `source_key`; `404 VIDEO_NOT_IN_CATALOG`; at most 1,000 per user → `409 IDEA_LIMIT_REACHED`; writes a `save` viewing event and applies the +3 profile signal), list newest first with `source_status` and `current`, edit the note per data-model.md `saved_ideas.note`, hard delete without a profile change
- [ ] T129 [US3] [FR-024] Expose the `/ideas` and `/ideas/{idea_id}` routes in `backend/app/modules/ideas/router.py`
- [ ] T130 [US3] [FR-025] Implement `refresh_saved_snapshots` (refresh snapshots older than 25 days via `videos.list`, mark `stale_fields` when the source is gone, set data-model.md `saved_ideas.snapshot_refreshed_at`) in `backend/app/modules/ideas/maintenance.py` and schedule it at 01:00 UTC in `backend/app/worker/schedule.py` (research.md R-17)
- [ ] T131 [US3] [FR-007, FR-025] Add the `dev mark-unavailable --video <id>` helper to `backend/app/cli.py`
- [ ] T132 [P] [US3] [FR-024] Build `frontend/src/components/ideas/SaveButton.tsx` (shows "Saved" immediately, optimistic update) and add it to `frontend/src/components/feed/VideoInfoPanel.tsx` and `frontend/src/components/trends/TrendCard.tsx`
- [ ] T133 [P] [US3] [FR-024, FR-025] Build `frontend/src/components/ideas/IdeaCard.tsx`: snapshot details, original link, save date, note editing, "No longer available at the source" when `source_status = unavailable`, Remove
- [ ] T134 [US3] [FR-024] Build the Ideas screen in `frontend/app/(app)/ideas/page.tsx` (newest first, filter by item type, paging)
- [ ] T135 [US3] Checkpoint (spec Story 3 Independent Test): confirm quickstart.md §5 rows 3.1–3.4: save 3 videos and 1 trend, add a note, reload, all 4 present with the note and save dates; `dev mark-unavailable` on a saved video and re-run ingestion: the idea keeps title, creator, original link and save date with "No longer available at the source"; removing one leaves `interest_profiles.version` unchanged. Re-check Story 1 with saves: saving videos of one topic raises that topic in the next feed page (quickstart.md row 1.6). T124–T126 pass

---

## Phase 7: User Story 4 - Pick my niche and steer the feed (Priority: P4)

**Goal**: First-time creators pick niches (or skip), can mark videos "Not interested" to block that creator for the next 20 videos, and can reset what the app has learned while keeping their Ideas and niches.

**Independent Test** (spec.md): As a new creator, pick "Fitness" and check that at least half of the first 10 videos are fitness videos. Mark a video "Not interested" and check that its original creator does not appear in the next 20 videos. Reset and check that the feed starts fresh from the creator's chosen niches, as it did for a new creator, without asking for niches again.

### Tests for User Story 4 (write first)

- [ ] T136 [P] [US4] [FR-026, FR-027] Write contract tests for `GET /niches`, `GET/PUT /me/niches` and `POST /me/recommendations/reset` in `backend/tests/contract/test_niches_me_contract.py`
- [ ] T137 [P] [US4] [FR-019, FR-020] Write `backend/tests/unit/test_cold_start.py` (≥ 4 distinct topics in the first 10 for every seeded catalog) and `backend/tests/unit/test_blocklist.py` (blocked for exactly the next 20 impressions, not 20 served items; SC-008)
- [ ] T138 [P] [US4] [FR-027, FR-031] Write `backend/tests/integration/test_reset_and_delete.py`: reset keeps ideas and niches and clears `viewing_events`, `served_items`, the profile and Redis user keys; `DELETE /me` removes all rows and keys and writes the deletion log
- [ ] T139 [P] [US4] [FR-026, FR-020] Write `frontend/e2e/onboarding.spec.ts`: sign up (terms required) → niche picker → pick Fitness → feed; second run with Skip → first 10 cover ≥ 4 topics
- [ ] T140 [P] [US4] [FR-019, FR-027] Write `frontend/e2e/not-interested.spec.ts` (creator absent in the next 20 swipes, incl. preloaded slides) and `frontend/e2e/reset.spec.ts` (feed restarts, Ideas and niches unchanged, no niche picker)

### Implementation for User Story 4

- [ ] T141 [P] [US4] [FR-026] Implement `GET /niches` (selectable niches in data-model.md `niches.sort_order`) in `backend/app/modules/niches/schemas.py` and `backend/app/modules/niches/router.py`
- [ ] T142 [US4] [FR-026] Implement `GET/PUT /me/niches` (replace niches, at most 8 and only data-model.md `niches.is_selectable` ones per `user_niches` rules; `skipped=true` requires empty `niche_ids`; sets data-model.md `users.onboarding_status`; invalidates open feed sessions) in `backend/app/modules/users/service.py` and `backend/app/modules/users/router.py`
- [ ] T143 [P] [US4] [FR-020] Implement cold start (round-robin over niches by best `trend_norm` while the session position < 10 and the profile is empty) in `backend/app/modules/recommendation/cold_start.py` (research.md R-10)
- [ ] T144 [P] [US4] [FR-019] Implement the impression-based blocklist (`user:{id}:impressions` counter, `user:{id}:blocked_channels` with expiry at count + 20, expired entries deleted on read, rebuild from `viewing_events`) in `backend/app/modules/recommendation/blocklist.py` (research.md R-12)
- [ ] T145 [US4] [FR-019, FR-020] Integrate cold start and the blocklist into `backend/app/modules/recommendation/candidates.py` and `backend/app/modules/recommendation/reranker.py` (`cold_start` reason; blocked creators excluded from every tier)
- [ ] T146 [US4] [FR-014, FR-019] Extend `backend/app/modules/events/service.py`: `impression` increments the impression counter; `not_interested` applies −3, blocks the creator and sets `refresh_recommended`; every response returns `blocked_channel_ids`
- [ ] T147 [US4] [FR-027] Implement reset (`POST /me/recommendations/reset` with `confirm: true`: delete the user's `viewing_events` and `served_items`, clear data-model.md `interest_profiles.weights`, `interest_profiles.event_count` and set `interest_profiles.last_reset_at`, delete `user:{id}:seen`, `:profile`, `:impressions`, `:blocked_channels` and feed sessions; keep ideas and niches) in `backend/app/modules/users/reset.py` and `backend/app/modules/users/router.py` (research.md R-18)
- [ ] T148 [P] [US4] [FR-026] Build `frontend/src/components/ui/NichePicker.tsx` (multi-select, Skip) and the onboarding screen `frontend/app/(app)/onboarding/page.tsx`
- [ ] T149 [US4] [FR-026] Add the redirect to onboarding while `onboarding_status = pending` to `frontend/middleware.ts`
- [ ] T150 [US4] [FR-019] Add the "Not interested" control to `frontend/src/components/feed/VideoSlide.tsx`, flush it at once in `frontend/src/lib/events/event-queue.ts`, and drop blocked creators' buffered and preloaded items (`index+1`, `index+2`) in `frontend/src/lib/player/player-pool.ts`
- [ ] T151 [US4] [FR-026, FR-027, FR-031] Build the Settings screen in `frontend/app/(app)/settings/page.tsx`: change niches, reset recommendations with confirmation, delete account with confirmation, sign out
- [ ] T152 [US4] Checkpoint (spec Story 4 Independent Test): confirm quickstart.md §5 rows 4.1–4.5: a new account sees the niche picker with Skip; picking Fitness gives ≥ 5 fitness videos in the first 10; Skip gives ≥ 4 topics in the first 10; "Not interested" moves on and that creator is absent from the next 20 videos shown, including preloaded ones; Reset → confirm restarts the feed from the same niches, keeps Ideas and niches, and does not show the niche picker. T136–T140 pass

---

## Phase 8: User Story 5 - Know how fresh the data is (Priority: P5)

**Goal**: Creators always see when the content was last updated; when today's update failed or hasn't run, the app keeps working with the most recent data and says which day it is from. Administrators can see each daily update's status.

**Independent Test** (spec.md): Check that the feed and "Trends" screens show the last update date. Simulate a failed update and check that the app still shows the previous day's videos and trends with a notice that they are from that day.

### Tests for User Story 5 (write first)

- [ ] T153 [P] [US5] [FR-006, FR-008] Write `backend/tests/integration/test_failed_batch_keeps_previous.py`: day 3 at 40% volume → `failed` with `below_threshold`; PostgreSQL and Redis still point to day 2; `/feed` and `/trends` return `freshness.batch_date` = day 2 and `is_stale = true` on the next UTC day
- [ ] T154 [P] [US5] [FR-032] Write the contract test for `GET /admin/health` (admin only; `403` for creators) in `backend/tests/contract/test_admin_contract.py`
- [ ] T155 [P] [US5] [FR-008] Write `frontend/e2e/freshness.spec.ts`: seeded with `--fail-latest` and a frozen clock, the stale notice appears on the feed and Trends screens

### Implementation for User Story 5

- [ ] T156 [US5] [FR-008] Add the dev-only `dev freeze-time "<UTC time>"` command to `backend/app/cli.py`, using the override in `backend/app/core/clock.py`
- [ ] T157 [P] [US5] [FR-008] Build `frontend/src/components/feed/FreshnessBadge.tsx`: "Updated <local date and time>", and the stale notice ("Showing content from <day>…") when `is_stale`
- [ ] T158 [US5] [FR-008] Show `FreshnessBadge` on `frontend/app/(app)/page.tsx` and `frontend/app/(app)/trends/page.tsx`
- [ ] T159 [US5] [FR-032] Record activity in the `current_user` dependency in `backend/app/core/security.py`: update data-model.md `users.last_active_at` at most every 5 minutes and add the user to the `active:users:{window}` HyperLogLog
- [ ] T160 [US5] [FR-032] Implement `GET /admin/health` (active and recent batches with counts, reasons and quota, `on_time_rate_30d` for SC-001, cache sync, database latency, quota day, user counts, playback p95 from `start_latency_ms`, next scheduled run) in `backend/app/modules/admin/schemas.py` and `backend/app/modules/admin/router.py`
- [ ] T161 [P] [US5] [FR-032] Build the admin screen in `frontend/app/admin/page.tsx` (admin role only)
- [ ] T162 [US5] Checkpoint (spec Story 5 Independent Test): confirm quickstart.md §5 rows 5.1–5.4: feed and Trends show "Updated <local date/time>"; `seed_demo_data --fail-latest` ends `failed` with `below_threshold` while D stays `active`; after `dev freeze-time "D+1 09:00Z"` the app shows D's content with the notice and `freshness.is_stale = true`; the admin screen lists the failed attempt with counts and reason, the active batch and user counts. T153–T155 pass

---

## Phase 9: Testing & Optimization

**Purpose**: Full-suite verification, load and performance targets, installable web app, privacy and security review, and the release blocker from constitution Principle I.

- [ ] T163 [P] [FR-009] Add the PWA manifest (`display: standalone`, `orientation: portrait`, 192/512 px icons) in `frontend/app/manifest.ts` and `frontend/public/icons/` (research.md R-19)
- [ ] T164 [P] Add the Serwist service worker (app shell and static assets only; API network-first; never cache YouTube content) in `frontend/src/sw.ts` and register it in `frontend/next.config.ts`
- [ ] T165 [P] Write `backend/tests/contract/test_openapi_all.py`: schemathesis runs every operation in contracts/openapi.yaml, and every error response matches `ErrorResponse` (constitution Principle III)
- [ ] T166 [P] [FR-016, FR-017] Write the diversity spot-check scripts (max 2 same creator, max 5 same topic in a row from `GET /feed?limit=20`) in `backend/scripts/checks/feed_runs.sh` (quickstart.md §5 Edge cases)
- [ ] T167 [P] Write the k6 load script `backend/tests/load/k6/feed_session.js`: ramping-vus 0 → 1,000 in 2 min, hold 10 min; feed/events/trends/ideas mix and thresholds from quickstart.md §6.3, including the "no duplicate video in a session" and "blocked creator never returned" checks
- [ ] T168 Profile `/feed` with the `Server-Timing` header and k6, and optimise the hot path in `backend/app/modules/recommendation/scorer.py` and `backend/app/modules/recommendation/reranker.py` until ranking p95 < 50 ms and response p95 < 150 ms (SC-003, SC-009)
- [ ] T169 [P] Privacy and security review of `backend/app/core/logging.py` and `backend/app/core/security.py`: no e-mail, name, password or token in any log line; CORS limited to the frontend origin; rate limits active; no secrets tracked by git (constitution Principle II)
- [ ] T170 [P] [FR-002] Write the YouTube policy review checklist (info panel and gesture layer vs. player-overlay rules, stored data in saved ideas, required ToS and privacy links) in `specs/001-short-video-recommendation/policy-review.md` (research.md R-16, R-17; release blocker before the pilot)
- [ ] T171 Run `uv run pytest --cov=app --cov-report=term-missing` in `backend/` and add unit tests in `backend/tests/unit/` for any hard rule or acceptance scenario not yet covered
- [ ] T172 Run the full Playwright suite on both mobile projects with `frontend/playwright.config.ts`, and a `@smoke` run with `NEXT_PUBLIC_PLAYER_DRIVER=youtube`
- [ ] T173 Run k6 against a production-like deployment (2 API containers × 4 Uvicorn workers) with `backend/tests/load/k6/feed_session.js` and record the results against every threshold in quickstart.md §6.3
- [ ] T174 Final checkpoint: every item in quickstart.md §7 "Done-when checklist" is ticked: compose healthy and migrations clean; seed gives 2 `retired` and 1 `active` batch with mixed labels; all Story 1–5 manual scenarios pass on a phone-sized viewport; pytest unit, contract and integration suites green; Playwright green on both mobile projects; k6 thresholds met at 1,000 VUs

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup & Docker)**: no dependencies.
- **Phase 2 (Database Migrations & Seed)**: after Phase 1. Blocks everything after it.
- **Phase 3 (Core Ingestion & Recommender Pipeline)**: after Phase 2. Blocks all user stories.
- **Phases 4–8 (User Stories 1–5)**: after Phase 3. Their **backends** are independent of each other. Their **frontends** build on Story 1's feed components (see below), so the simplest order is P1 → P5.
- **Phase 9 (Testing & Optimization)**: after the stories you intend to ship.

### User Story Dependencies

| Story | Backend depends on | Frontend depends on |
|---|---|---|
| US1 (P1) | Phase 3 only | Phase 3 only |
| US2 (P2) | Phase 3 only | US1 `FeedSwiper` (trend page plays top videos in the feed) |
| US3 (P3) | Phase 3 only | US1 `VideoInfoPanel`, US2 `TrendCard` (Save button placement) |
| US4 (P4) | Phase 3 only; extends US1's `events/service.py` (T146 after T098) | US1 `VideoSlide`, `event-queue.ts`, `player-pool.ts` |
| US5 (P5) | Phase 3 only | US1 feed screen, US2 Trends screen (badge placement) |

### Within Each Phase

- Tests first; they must fail before the implementation and pass by the checkpoint.
- Models → services → routers → screens.
- Tasks touching the same file run in order: `backend/app/cli.py` (T078 → T100 → T131 → T156), `backend/app/modules/ingestion/tasks.py` (T075 → T076), `backend/app/worker/schedule.py` (T077 → T130), `backend/app/modules/events/service.py` (T098 → T146), `backend/app/modules/users/router.py` (T045 → T046 → T142 → T147), `backend/app/core/security.py` (T037 → T159), `frontend/middleware.ts` (T049 → T149).

### Parallel Opportunities

- Phase 1: T003–T012 in parallel after T001–T002.
- Phase 2: models T020–T027 in parallel; T032 and T033 alongside the migrations.
- Phase 3: test tasks T054–T060 and T079–T082 in parallel; T062, T064, T066–T069 and T084–T085 in parallel.
- Each story's test tasks in parallel; frontend and backend halves of a story in parallel once the API contract (already fixed in openapi.yaml) is used.

---

## Parallel Example: User Story 1

```bash
# Tests for User Story 1, together:
Task: "T093 Contract tests for GET /feed and POST /events/batch in backend/tests/contract/test_feed_events_contract.py"
Task: "T094 Feed session flow in backend/tests/integration/test_feed_session_flow.py"
Task: "T095 Swipe E2E in frontend/e2e/swipe.spec.ts"
Task: "T096 Offline E2E in frontend/e2e/offline.spec.ts"

# Independent frontend building blocks, together:
Task: "T101 PlayerDriver interface and fake driver in frontend/src/lib/player/"
Task: "T102 YouTube IFrame driver in frontend/src/lib/player/youtube-driver.ts"
Task: "T104 Time and number formatting in frontend/src/lib/time.ts and format.ts"
Task: "T105 Event queue in frontend/src/lib/events/event-queue.ts"
Task: "T106 VideoInfoPanel in frontend/src/components/feed/VideoInfoPanel.tsx"
Task: "T107 RetrySlide in frontend/src/components/feed/RetrySlide.tsx"
```

## Parallel Example: User Story 2

```bash
Task: "T112 Trends contract tests in backend/tests/contract/test_trends_contract.py"
Task: "T113 Trends API integration test in backend/tests/integration/test_trends_api.py"
Task: "T114 Trends E2E in frontend/e2e/trends.spec.ts"
Task: "T118 TrendCard and NicheFilter in frontend/src/components/trends/"
Task: "T119 TrendHistoryChart in frontend/src/components/trends/TrendHistoryChart.tsx"
Task: "T120 BottomNav in frontend/src/components/ui/BottomNav.tsx"
```

## Parallel Example: User Story 3

```bash
Task: "T124 Ideas contract tests in backend/tests/contract/test_ideas_contract.py"
Task: "T125 Saved-idea snapshot test in backend/tests/integration/test_saved_idea_snapshot.py"
Task: "T126 Save-ideas E2E in frontend/e2e/save-ideas.spec.ts"
Task: "T132 SaveButton in frontend/src/components/ideas/SaveButton.tsx"
Task: "T133 IdeaCard in frontend/src/components/ideas/IdeaCard.tsx"
```

## Parallel Example: User Story 4

```bash
Task: "T136 Niches and reset contract tests in backend/tests/contract/test_niches_me_contract.py"
Task: "T137 Cold-start and blocklist unit tests in backend/tests/unit/"
Task: "T138 Reset and delete test in backend/tests/integration/test_reset_and_delete.py"
Task: "T141 GET /niches in backend/app/modules/niches/router.py"
Task: "T143 Cold start in backend/app/modules/recommendation/cold_start.py"
Task: "T144 Blocklist in backend/app/modules/recommendation/blocklist.py"
Task: "T148 NichePicker and onboarding screen in frontend/"
```

## Parallel Example: User Story 5

```bash
Task: "T153 Failed-batch test in backend/tests/integration/test_failed_batch_keeps_previous.py"
Task: "T154 Admin contract test in backend/tests/contract/test_admin_contract.py"
Task: "T155 Freshness E2E in frontend/e2e/freshness.spec.ts"
Task: "T157 FreshnessBadge in frontend/src/components/feed/FreshnessBadge.tsx"
Task: "T161 Admin screen in frontend/app/admin/page.tsx"
```

---

## Implementation Strategy

### MVP First (User Story 1 only)

1. Phase 1: Setup & Docker.
2. Phase 2: Database Migrations & Seed.
3. Phase 3: Core Ingestion & Recommender Pipeline (critical; blocks every story).
4. Phase 4: User Story 1.
5. **Stop and validate** with T111: a working, personalised swipe feed of today's popular Shorts on seeded data. Demo it.

### Incremental Delivery

1. Phases 1–3 → foundation ready (data collected, catalog live, sign-in works).
2. + US1 → the core feed (MVP).
3. + US2 → Trends, so creators can act on what is rising.
4. + US3 → Ideas, plus the strongest learning signal (saves).
5. + US4 → onboarding, "Not interested" and reset.
6. + US5 → freshness notices and the admin view.
7. Phase 9 → load, performance, installable app and the YouTube policy review before inviting pilot creators.

Each story adds value without breaking the earlier ones; run the earlier checkpoints again after each story.

### Using real YouTube data

All checkpoints use `FixtureCollectorAdapter` and spend no quota (constitution Principle III). Switching to real data only needs `COLLECTOR_ADAPTERS=youtube_shorts` and a `YOUTUBE_API_KEY`; try it after Phase 3 with `app.cli ingest --now --adapter youtube_shorts` once a day to stay within quota.

### Out of scope for this task list

- The ML ranker (plan.md "Later phase: ML ranker", research.md R-24). This list only builds the logging it needs (T088, T091).
- App store releases (constitution: requires a plan update first).

---

## Notes

- [P] = different files and no dependency on an unfinished task.
- [USn] maps a task to its story for traceability; [FR-xxx] maps it to spec.md requirements.
- Commit after each task or logical group; stop at any checkpoint to validate.
- Avoid: vague tasks, two parallel tasks editing the same file, and cross-story dependencies that break a story's independent test.
