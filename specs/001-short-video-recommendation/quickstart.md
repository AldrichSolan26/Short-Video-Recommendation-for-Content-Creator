# Quickstart & Validation Guide

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Contracts**: [contracts/openapi.yaml](contracts/openapi.yaml) | **Data model**: [data-model.md](data-model.md)

This guide runs the whole system locally **without any YouTube quota** and lists the checks that prove each user story works. Commands assume the repository root. Paths such as `backend/app/...` refer to the layout in [plan.md](plan.md#project-structure).

---

## 1. Prerequisites

| Tool | Version |
|---|---|
| Docker + Docker Compose | Docker 25+, Compose v2 |
| Python | 3.12, with [uv](https://docs.astral.sh/uv/) |
| Node.js | 22 LTS, with pnpm 9 |
| k6 | 0.54+ (load tests only) |
| Playwright browsers | installed by `pnpm exec playwright install --with-deps` |

---

## 2. Local infrastructure: `docker-compose.yml`

`docker-compose.yml` at the repository root starts only the stateful services. The API, worker and frontend run on the host for fast reloads.

```yaml
# docker-compose.yml
name: trending-shorts

services:
  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_DB: shorts
      POSTGRES_USER: shorts
      POSTGRES_PASSWORD: shorts
    ports: ["127.0.0.1:5432:5432"]
    volumes: [pgdata:/var/lib/postgresql/data]
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U shorts -d shorts"]
      interval: 5s
      retries: 10

  redis:
    image: redis:7.4-alpine
    command: ["redis-server", "--appendonly", "yes", "--maxmemory", "512mb", "--maxmemory-policy", "noeviction"]
    ports: ["127.0.0.1:6379:6379"]
    volumes: [redisdata:/data]
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      retries: 10

  mailpit:            # catches password-reset e-mails locally (UI on :8025)
    image: axllent/mailpit:v1.35.1
    ports: ["127.0.0.1:1025:1025", "127.0.0.1:8025:8025"]
    healthcheck:
      test: ["CMD", "/mailpit", "readyz"]
      interval: 5s
      retries: 10

volumes:
  pgdata:
  redisdata:
```

`noeviction` is deliberate: the active catalog must never be evicted silently (research R-06). Every port is bound to `127.0.0.1`, so the services, with their local-only passwords, are reachable from this computer only and not from the rest of the network.

```bash
docker compose up -d
docker compose ps        # postgres, redis and mailpit must show "healthy"
```

---

## 3. Backend setup

```bash
cd backend
cp .env.example .env     # defaults below work with docker-compose
uv sync                  # installs FastAPI 0.115, SQLAlchemy 2.0, Pydantic v2, Celery 5.4, ...
uv run alembic upgrade head
```

Key `.env` values for local, quota-free runs:

| Variable | Local value | Purpose |
|---|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://shorts:shorts@localhost:5432/shorts` | |
| `REDIS_URL` | `redis://localhost:6379/0` | App data |
| `CELERY_BROKER_URL` | `redis://localhost:6379/1` | |
| `COLLECTOR_ADAPTERS` | `fixture` | Use `FixtureCollectorAdapter`; set `youtube_shorts` only with a real key |
| `YOUTUBE_API_KEY` | *(empty)* | Not needed locally |
| `BACKEND_JWT_SECRET` | any 32+ char string | Signs access tokens |
| `GOOGLE_CLIENT_ID` | *(optional)* | Needed only to test Google sign-in |
| `SMTP_URL` | `smtp://localhost:1025` | Mailpit |
| `CORS_ORIGINS` | `http://localhost:3000` | |

### Seed 3 days of demo data

```bash
uv run python -m scripts.seed_demo_data --days 3 --videos-per-day 600 --niches 8 --users demo
```

What it does (research R-20):
- Runs the **real pipeline** (`ingestion.pipeline`) three times with `FixtureCollectorAdapter`, for batch dates D-2, D-1 and D (D = today, UTC).
- 600 videos per day over the 8 niches, ≈ 35% carried over between days with growing view counts, so growth figures and `new` / `rising` / `falling` labels all appear.
- Activates each batch in order: D-2 and D-1 end `retired`, D is `active`; Redis `catalog:active` = D, `catalog:previous` = D-1.
- Creates `demo@example.test` / `demo-password-1` (no niches, onboarding pending) and `admin@example.test` / `admin-password-1` (role `admin`).

Useful options:

| Option | Effect |
|---|---|
| `--users load:1000` | Also creates 1,000 load-test users with niches and writes `backend/tests/load/k6/tokens.json` (access tokens, 24 h lifetime in `--env local` only) |
| `--fail-latest` | Adds a 4th run for D+1 with 40% of the usual volume, which must end `failed`. Used for Story 5 checks |
| `--reset` | Truncates all tables and flushes Redis DB 0 first |

Expected output ends with a table like:

```text
batch_date  status   videos  trends  labels(new/rising/falling)
D-2         retired  600     ~140    all new
D-1         retired  600     ~150    mixed
D           active   600     ~150    mixed
```

### Run the services

```bash
# terminal 1 – API
uv run uvicorn app.main:app --reload --port 8000

# terminal 2 – Celery worker
uv run celery -A app.worker.celery_app worker --loglevel=info

# terminal 3 – Celery Beat (23:00 UTC ingestion, 23:30 retry, 23:55 deadline, maintenance)
uv run celery -A app.worker.celery_app beat --loglevel=info
```

Run a batch on demand instead of waiting for 23:00 UTC:

```bash
uv run python -m app.cli ingest --now --adapter fixture
```

Interactive API docs: http://localhost:8000/docs (generated by FastAPI; must match [contracts/openapi.yaml](contracts/openapi.yaml), enforced by the contract tests).

---

## 4. Frontend setup

```bash
cd frontend
cp .env.example .env.local
pnpm install
pnpm gen:api            # openapi-typescript → src/lib/api/schema.d.ts from ../specs/001-short-video-recommendation/contracts/openapi.yaml
pnpm dev                # http://localhost:3000
```

| Variable | Local value |
|---|---|
| `NEXT_PUBLIC_API_BASE_URL` | `http://localhost:8000/api/v1` |
| `AUTH_SECRET` | `npx auth secret` |
| `AUTH_GOOGLE_ID`, `AUTH_GOOGLE_SECRET` | optional |
| `NEXT_PUBLIC_PLAYER_DRIVER` | `youtube` (real player) or `fake` (local stub for tests/offline; plays a coloured placeholder and emits the same events) |

Open http://localhost:3000 in Chrome DevTools device mode (e.g. Pixel 7) or on a phone on the same network.

> The seeded videos use fixture IDs. With `NEXT_PUBLIC_PLAYER_DRIVER=youtube` the seeder's `--real-ids` option maps fixture videos to a small list of public, embeddable Shorts IDs so the real player can be tried without calling the Data API.

---

## 5. Manual validation scenarios

Each scenario maps to the acceptance scenarios in [spec.md](spec.md). API checks use `curl` with `$TOKEN` from `POST /auth/login`.

```bash
TOKEN=$(curl -s localhost:8000/api/v1/auth/login -H 'content-type: application/json' \
  -d '{"email":"demo@example.test","password":"demo-password-1"}' | jq -r .access_token)
```

### Story 1 – Feed (P1)

| # | Do | Expect |
|---|---|---|
| 1.1 | Sign in, pick **Food**, land on the feed | First video plays automatically, full-screen portrait, muted with "Tap for sound" |
| 1.2 | Swipe up, then down | Next video plays at once (< 1 s); previous one plays again |
| 1.3 | Tap, tap again; wait for the end | Pauses, resumes; loops at the end |
| 1.4 | Look at the info panel | Creator, caption, topics, hashtags, views, likes and comments (each "hidden" when unknown), "+N views since yesterday", publish date, "Open original" |
| 1.5 | `curl -s "localhost:8000/api/v1/feed?limit=20" -H "Authorization: Bearer $TOKEN" \| jq '[.items[].video.topics[].slug] \| group_by(.) \| map({(.[0]): length}) \| add'` | `food` is the majority (≥ 12 of 20, SC-004) |
| 1.6 | Watch 3 fitness videos to the end, save one, skip food videos quickly, then load the next page | More fitness videos in the next page; `profile_version` increased |
| 1.7 | "Open original" | Opens `https://www.youtube.com/shorts/{id}` in a new tab/app |

### Story 2 – Trends (P2)

| # | Do | Expect |
|---|---|---|
| 2.1 | Open **Trends** | Topics and hashtags ranked, each with popularity and a `new` / `rising` / `falling` label; "Last updated" shown in local time |
| 2.2 | `GET /trends?kind=hashtag` and compare one item's `popularity_today` with D-1 in the DB | Label matches the comparison exactly (SC-007) |
| 2.3 | Filter by **Food** | Only food-scoped trends |
| 2.4 | Open a trend | Top videos play in the full-screen feed; `history_7d` has 3 points (D-2, D-1, D) |

### Story 3 – Ideas (P3)

| # | Do | Expect |
|---|---|---|
| 3.1 | Save 3 videos and 1 trend, add a note to one | "Saved" state appears immediately |
| 3.2 | Reload the app; open **Ideas** | All 4 items, the note, save dates |
| 3.3 | `uv run python -m app.cli dev mark-unavailable --video <id of a saved video>` then re-run ingestion | Idea still shows title, creator, original link and save date, with "No longer available at the source" |
| 3.4 | Remove one idea | It disappears; `interest_profiles.version` does **not** change |

### Story 4 – Niches and control (P4)

| # | Do | Expect |
|---|---|---|
| 4.1 | New account | Niche picker with a "Skip" option |
| 4.2 | Pick **Fitness** | ≥ 5 of the first 10 are fitness |
| 4.3 | New account, **Skip** | First 10 cover ≥ 4 distinct topics |
| 4.4 | "Not interested" on a video | Feed moves on; that creator is absent from the next 20 videos shown, including already preloaded ones |
| 4.5 | Settings → Reset recommendations → confirm | Feed restarts like a new creator with the same niches; Ideas and niches kept; niche picker **not** shown again |

### Story 5 – Freshness (P5)

| # | Do | Expect |
|---|---|---|
| 5.1 | Feed and Trends | "Updated <local date/time>" |
| 5.2 | `uv run python -m scripts.seed_demo_data --fail-latest` | Run for D+1 ends `failed` with `failure_reason = below_threshold`; D stays `active` |
| 5.3 | `uv run python -m app.cli dev freeze-time "D+1 09:00Z"` (dev-only clock override) and reload | Same content as D, with the notice "Showing content from <D>…"; `freshness.is_stale = true` |
| 5.4 | Sign in as admin → `/admin` (or `GET /admin/health`) | Failed attempt listed with counts and reason; active batch = D; user counts shown |

### Edge cases

| Case | How to check |
|---|---|
| Seen every video | `uv run python -m app.cli dev mark-seen --user demo@example.test --all` then load the feed: items have `reason = previous_batch`, then `rewatch_oldest` |
| Max 2 same creator / 5 same topic in a row | Covered by unit tests; spot-check with `GET /feed?limit=20` and the `jq` scripts in `backend/scripts/checks/` |
| Lost connection | DevTools → Offline after the feed loads: the current video keeps playing; the next slide shows "Couldn't load this video" with Retry |

---

## 6. Automated test plans

### 6.1 Backend – pytest

```bash
cd backend
uv run pytest tests/unit -q
uv run pytest tests/contract -q            # schemathesis against contracts/openapi.yaml
uv run pytest tests/integration -q         # uses testcontainers (PostgreSQL 16, Redis 7.4)
uv run pytest --cov=app --cov-report=term-missing
```

**Unit tests** (`tests/unit/`, no I/O):

| Area | Must prove |
|---|---|
| `ingestion/scoring` | Decay formula with half-life 2; first-sighting fallback; `growth_pct` null on first sighting; percentile normalisation |
| `ingestion/adapters/youtube_shorts` | Shorts filter (≤ 180 s, portrait, embeddable, public); hashtag parsing; hidden likes and turned-off comments → `None`; 50-ID batching; quota ledger stops at soft limit (HTTP mocked with `respx`) |
| `ingestion/validation` | Fails below 50% of 7-batch average; first-batch floor |
| `trends/builder` | `new`/`rising`/`falling`, tie → `falling`, first day all `new`, ≥ 3-video hashtag threshold, `history_7d` length ≤ 7 |
| `recommendation/reranker` | Never 3 same creator or 6 same topic in a row, across page boundaries; exploration exactly at positions `p mod 10 == 7`; ≥ 6/10 niche share when available |
| `recommendation/cold_start` | ≥ 4 distinct topics in first 10 for every seeded catalog |
| `recommendation/fallback` | Tier order 1 → 5; `rewatch_oldest` orders by oldest `last_seen` |
| `recommendation/blocklist` | Blocked for exactly the next 20 impressions, not 20 served items |
| `recommendation/profile` | Signal weights per FR-014; lazy decay; clamp; idea removal = no change |
| `recommendation/features` | Feature vector has every field of `feature_schema_version` 1; the score computed from it equals the served `score` |

**Integration tests** (`tests/integration/`):

| Test | Steps and assertions |
|---|---|
| `test_two_batch_cycle.py` | Day 1 fixture run → `active`, all trends `new`, Redis loaded. Day 2 → day 1 `retired`, day 2 `active`, `catalog:previous` = day 1, labels/growth match hand-computed fixture values (SC-007), feed items only from the 2 batches (SC-002) |
| `test_failed_batch_keeps_previous.py` | Day 3 at 40% volume → `failed/below_threshold`; PostgreSQL and Redis still point to day 2; `/feed` and `/trends` `freshness.batch_date` = day 2, `is_stale` true on day 3 |
| `test_activation_atomicity.py` | Inject failure after Redis load / after PG commit → never two active batches; reconciler repairs Redis pointer |
| `test_feed_session_flow.py` | Page 1 → events (completes, skips) → page 2 reflects profile, no duplicates, ≥ 12 of the first 20 from the chosen niche (SC-004); one `served_items` row per served item with `ranker_version = baseline-linear-v1`, and every event joins to its row by `feed_item_id`. The `not_interested` and blocked-creator checks belong to Story 4: `tests/unit/test_blocklist.py` and `e2e/not-interested.spec.ts` |
| `test_reset_and_delete.py` | Reset keeps ideas and niches, clears events, `served_items`, profile and Redis keys; `DELETE /me` removes all rows and keys |
| `test_saved_idea_snapshot.py` | Snapshot survives the video leaving the catalog and being marked unavailable; `source_status` values |
| `test_auth_flows.py` | Register (terms required), login, refresh rotation and reuse detection, password reset via Mailpit stub, Google token exchange with mocked JWKS |

**Contract tests** (`tests/contract/`): schemathesis runs every operation in `contracts/openapi.yaml` against the app; every error response must match `ErrorResponse`.

### 6.2 Frontend E2E – Playwright

```bash
cd backend && uv run python -m scripts.seed_demo_data --reset --days 3 --videos-per-day 600 --niches 8 --users demo
cd ../frontend
pnpm exec playwright test                                     # builds and starts the app with the fake player
NEXT_PUBLIC_PLAYER_DRIVER=youtube pnpm exec playwright test   # nightly: @smoke tests only, real player
```

Projects: `mobile-chrome` (Pixel 7) and `mobile-safari` (iPhone 14). The `fake` driver makes playback deterministic; a nightly job runs `@smoke` tests with the real YouTube player. `playwright.config.ts` builds the app before starting it, because `NEXT_PUBLIC_PLAYER_DRIVER` is fixed at build time; stop any `pnpm dev` server on port 3000 first.

| Spec file | Flow |
|---|---|
| `e2e/onboarding.spec.ts` | Sign up (terms checkbox required) → niche picker → pick Fitness → feed; second run with Skip |
| `e2e/swipe.spec.ts` | Autoplay of first slide; swipe up ×5 and down ×2 with touch gestures; exactly one player in `playing` state; `index+1` and `index+2` players exist and are paused; tap pause/resume; swipe-to-playing < 1,000 ms (from `performance` marks) |
| `e2e/save-ideas.spec.ts` | Save 3 videos + 1 trend → note → reload → all present → remove one |
| `e2e/not-interested.spec.ts` | Mark not interested → creator absent in the next 20 swipes (incl. preloaded slides) |
| `e2e/reset.spec.ts` | Settings → reset → confirm → feed restarts, Ideas and niches unchanged, no niche picker |
| `e2e/trends.spec.ts` | Labels visible, niche filter, trend page with 3-point history, play top videos |
| `e2e/freshness.spec.ts` | Seeded with `--fail-latest` + frozen clock → stale notice on Feed and Trends |
| `e2e/offline.spec.ts` | `context.setOffline(true)` → current video continues, next slide shows Retry |

### 6.3 Load – k6 (1,000 VUs)

```bash
cd backend && uv run python -m scripts.seed_demo_data --users load:1000
k6 run tests/load/k6/feed_session.js -e BASE_URL=http://localhost:8000/api/v1
```

Script behaviour (`backend/tests/load/k6/feed_session.js`):
- Executor `ramping-vus`: 0 → 1,000 VUs in 2 min, hold 10 min, ramp down 1 min.
- Each VU uses its own token from `tokens.json`, calls `GET /feed?limit=10`, then loops: think time 3–12 s per "swipe" (random), `POST /events/batch` every 5 swipes (impression + view/skip mix, 2% `not_interested`), next `GET /feed` when 3 items remain, `GET /trends` every ~60 s, `POST /ideas` with 3% probability per swipe.

Thresholds (the run fails if any is missed):

| Metric | Threshold |
|---|---|
| `http_req_duration{name:feed}` | p(95) < 150 ms |
| `server_timing_rank{name:feed}` (from the `Server-Timing` header) | p(95) < 50 ms |
| `http_req_duration{name:events}` | p(95) < 100 ms |
| `http_req_duration{name:trends}` | p(95) < 150 ms |
| `http_req_failed` | rate < 0.5% |
| `checks` (no duplicate video within a session, blocked creator never returned) | rate == 100% |

k6 checks server capacity at 1,000 concurrent creators (SC-009). The client-side "next video within 1 s" part of SC-003 is checked by the Playwright swipe test and by `start_latency_ms` reported in `/admin/health` during the pilot.

Run the load test against a production-like deployment (2 API containers × 4 Uvicorn workers) for sign-off; a laptop run is a smoke test only.

---

## 7. Done-when checklist

- [ ] `docker compose up -d` healthy; migrations apply cleanly.
- [ ] Seed produces 3 batches (2 `retired`, 1 `active`) with mixed trend labels.
- [ ] All Story 1–5 manual scenarios pass on a phone-sized viewport.
- [ ] `pytest` unit, contract and integration suites green.
- [ ] Playwright suite green on both mobile projects.
- [ ] k6 thresholds met at 1,000 VUs.
