<!--
Sync Impact Report
- Version change: unversioned template → 1.0.0 (first ratification)
- Principles defined (template placeholders → named principles):
  - [PRINCIPLE_1_NAME] → I. Source Compliance & Attribution (NON-NEGOTIABLE)
  - [PRINCIPLE_2_NAME] → II. Creator Privacy & Data Control (NON-NEGOTIABLE)
  - [PRINCIPLE_3_NAME] → III. Independently Testable Stories & Deterministic Rules
  - [PRINCIPLE_4_NAME] → IV. Data Integrity & Freshness
  - [PRINCIPLE_5_NAME] → V. Measured Recommendations
  - Added: VI. Simplicity (sixth principle beyond the template's five slots)
- Sections defined:
  - [SECTION_2_NAME] → Technology & Platform Constraints
  - [SECTION_3_NAME] → Development Workflow & Quality Gates
  - Governance filled in
- Removed sections: none
- Source of principles: provisional gates G1–G6 in
  specs/001-short-video-recommendation/plan.md, plus spec FR-002, FR-006, FR-027,
  FR-030, FR-031 and research R-08, R-23, R-24.
- Dependent artifacts (not modified by this command):
  - specs/001-short-video-recommendation/plan.md: ⚠ pending. Its "Constitution Check"
    still says the constitution is an unfilled template; re-run the check against
    Principles I–VI (G1–G6 map onto them directly).
  - .specify/templates/plan-template.md, spec-template.md, tasks-template.md: ✅ no change
    needed; they read the constitution at runtime.
- Deferred TODOs: none.
-->

# Short-Video Recommendation for Content Creators Constitution

## Core Principles

### I. Source Compliance & Attribution (NON-NEGOTIABLE)

- Content MUST be collected only through a source platform's official, permitted access
  (for the pilot: the YouTube Data API v3). Scraping, downloading or re-hosting videos is
  forbidden.
- Videos MUST play only through the source platform's official player, and every video
  MUST credit its original creator and link to the original post.
- Stored API data MUST be refreshed or deleted within the source platform's policy limits.
- The app MUST NOT present itself as, or use the branding of, any source platform.
- A new source platform MUST be added as a separate collector adapter only after its terms
  have been checked and allow the intended use.

Rationale: The product exists only on top of other platforms' content; breaking their
terms ends the product.

### II. Creator Privacy & Data Control (NON-NEGOTIABLE)

- Every store of personal data (database tables, cache keys, logs and ML training logs)
  MUST be covered by both "reset recommendations" and "delete account". Reset MUST keep
  saved ideas and niches.
- Account deletion MUST remove personal data, including from backups, within 30 days.
- The privacy policy MUST list every kind of data collected and every use of it, including
  training recommendation models, before that collection starts.
- Personal data MUST NOT be sent to third-party services beyond what a feature requires,
  and secrets MUST NOT be committed to the repository.

Rationale: Creators trust the app with their viewing behavior; control over that data is a
spec requirement (FR-027, FR-030, FR-031), not an option.

### III. Independently Testable Stories & Deterministic Rules

- Every user story MUST be testable on its own with seeded local data and without spending
  live API quota.
- Every acceptance scenario and every hard recommendation rule (diversity limits,
  exploration share, cold-start mix, creator blocklist, watch-history exclusion) MUST have
  an automated test. Hard rules MUST be deterministic so these tests are exact.
- Tests SHOULD be written before the code they cover. They MUST exist and pass before the
  change is merged.
- Every API route MUST be covered by a contract test against the published OpenAPI
  contract.

Rationale: Recommendation behavior is easy to break silently; exact, automated checks are
the only reliable guard.

### IV. Data Integrity & Freshness

- Creators MUST never see partially published data. A daily update becomes visible only
  through one atomic switch, and every read MUST be scoped to a specific update.
- If an update fails, the last successful update MUST stay live and the app MUST tell
  creators how old the data is.
- All timestamps MUST be stored in UTC. One day is one UTC day, and times are converted to
  the creator's local time only for display.
- PostgreSQL is the system of record. Every cache MUST be rebuildable from it.

Rationale: Creators act on what the app says is popular today; stale or half-written data
presented as current is worse than no data.

### V. Measured Recommendations

- Every served recommendation MUST be logged with the features used to rank it, its score,
  the reason it was chosen and the ranker version.
- A new or changed ranker (including any ML model) MUST NOT replace the current one unless
  it beats it in offline evaluation on held-out data and then in an online A/B test.
  Rollback MUST be possible by configuration alone.
- Hard recommendation rules MUST be applied after any ranker, so no model can break them.
- Models MUST use only content metadata, popularity figures and creator behavior. They MUST
  NOT analyze the video or audio content of third-party videos (see Principle I).

Rationale: Ranking quality can only improve if every change is compared with a logged
baseline, and features must be captured at serve time because they cannot be rebuilt later.

### VI. Simplicity

- The pilot MUST use the fixed stack listed in "Technology & Platform Constraints".
- Any new service, datastore or major dependency MUST be justified in the plan's Complexity
  Tracking table, including the simpler alternative and why it was rejected.
- Features not required by an accepted spec MUST NOT be built ahead of need.

Rationale: The pilot has a small team and a fixed scope; every extra moving part adds
failure modes and operating cost.

## Technology & Platform Constraints

- **Stack (pilot)**: Python 3.12, FastAPI, SQLAlchemy 2.0, Celery 5.4 (backend and worker);
  TypeScript 5, Next.js 15, React 19 (frontend, mobile-first installable web app);
  PostgreSQL 16 and Redis 7.4 (storage). Changing the stack requires an amendment.
- **API contract first**: `contracts/openapi.yaml` is the source of truth for the REST API.
  An API change MUST update the contract first; frontend types are generated from it.
- **Performance budgets**: first video plays within 2 s and the next within 1 s after a
  swipe for 95% of cases; `/feed` ranking p95 under 50 ms at 1,000 concurrent creators.
  A change that breaks a budget MUST NOT ship.
- **External quota**: API usage MUST stay within the planned daily quota budget, tracked by
  the quota ledger, with room left for one retry.
- **Platforms**: the pilot targets mobile browsers. Publishing to an app store requires a
  plan update covering that store's rules first.

## Development Workflow & Quality Gates

- **Spec-driven flow**: every feature follows spec → plan → tasks → implement. Code MUST
  trace back to a requirement or task.
- **Precedence of documents**: when feature documents disagree, the order is spec.md, then
  research.md, then data-model.md and contracts, then plan.md, then draft notes such as
  pipeline.md. The conflict MUST be fixed in the lower-ranked document.
- **Branches and reviews**: work happens on a feature branch and merges through a pull
  request. A pull request MUST pass unit, contract and integration tests, and its review
  MUST confirm compliance with Principles I–VI.
- **Plan gate**: every plan MUST include a Constitution Check against Principles I–VI,
  before research and again after design.

## Governance

- This constitution overrides all other project practices and documents. Where a document
  conflicts with it, the document MUST be changed.
- **Amendments**: proposed through a pull request that states the change, the reason and
  its effect on existing plans. Approval by the project owner is required. Affected plans
  MUST re-run their Constitution Check.
- **Versioning**: semantic versioning. MAJOR for removing or redefining a principle, MINOR
  for adding a principle or section or materially expanding guidance, PATCH for wording
  fixes.
- **Compliance review**: every plan and every pull request is checked against this
  constitution. Any exception MUST be recorded in the plan's Complexity Tracking table with
  a justification.
- **Runtime guidance**: the active feature's `plan.md` and `quickstart.md`.

**Version**: 1.0.0 | **Ratified**: 2026-12-11 | **Last Amended**: 2026-12-11
