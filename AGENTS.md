# AGENTS.md

This file provides guidance to coding agents when working with code in this repository.

## Overview

PeriHub is a web platform for peridynamics simulations: a FastAPI backend (`backend/`) plus a Svelte 5/SvelteKit frontend (repo root), deployed with docker-compose alongside a `perilab` container that runs the PeriLab.jl solver behind the PeriLab HTTP API. Data is in a SQLite file by default; Postgres (`perihub_db`, compose profile `postgres`) is the option for many users, so migrations and queries must work on both.

## Commands

### Full stack

```bash
cp .env.example .env   # fill in SESSION_SECRET
docker compose up      # frontend at http://localhost:8080
```

To submit jobs in dev mode, start the solver (PeriLab API is published on host port 3000, matching the `LOCAL_PERILAB_API_URL` default):

```bash
docker compose up perilab -d
```

### Backend

```bash
pip install "fastapi[standard]"
pip install -r backend/requirements.txt -r backend/requirements-dev.txt

cd backend && alembic upgrade head   # create/migrate the DB schema (SQLite file backend/app/data/perihub.db unless DATABASE_URL is set)

backend/dev.sh             # API at http://localhost:8000, docs at /docs; reloads on code changes only (not `fastapi dev`:
                           # it also watches simulation data and hangs on reload while a log stream is open)
```

Schema changes go through Alembic (`backend/alembic/versions/`); ORM models are in `backend/app/db/models.py`.

Backend tests (pytest config is in the root `pyproject.toml`; tests import `from backend.app.main` but read fixtures from relative `./models`, so run from `backend/app/` with the repo root on PYTHONPATH):

```bash
cd backend/app
PYTHONPATH=$(pwd)/../.. python -m pytest tests/unit/test_main.py              # single test file
PYTHONPATH=$(pwd)/../.. python -m pytest tests/unit/test_main.py::test_generate_model -v  # single test
PYTHONPATH=$(pwd)/../.. python -m pytest tests                                # all (unit + image_export)
```

Formatting/linting (enforced by pre-commit, line length 120):

```bash
pre-commit run --all-files    # or: black . && isort --profile black .
```

### Frontend

```bash
npm install
npm run dev                 # http://localhost:9000, proxies /api to :8000
npm run lint                # eslint
npm run format              # prettier
npm run check               # svelte-check (types)
npm run test:unit           # vitest — test/unit/**, pure logic (e.g. src/lib/utils/elastic-constants.ts)
npx playwright test         # e2e in test/e2e; builds + previews on :4173 (see playwright.config.ts)
```

Regenerate the typed API client after any backend endpoint change (needs the backend running on :8000):

```bash
npm run client    # writes src/lib/client/ via @hey-api/openapi-ts — never hand-edit those files
```

Refresh the PeriLab input-deck schema (option lists and "Additional PeriLab parameters" in the expansions) after a PeriLab update (needs `docker compose up perilab -d` with a PeriLab that has `GET /schema`):

```bash
npm run perilab-schema   # writes src/lib/perilab/schema.json - commit it; never hand-edit
```

## Architecture

### Backend (`backend/app`)

- `main.py` — FastAPI app; mounts routers, serves `/assets`, `/health`, and `/openapi.agent.json` (the workflow subset of the spec for spec-only agents — `AGENT_OPERATIONS` lists the operation ids). Lifespan installs own-model requirements and checks the DB connection.
- `routers/` — one module per API tag. Simulation: `generate` (models/mesh), `model` (model/input-deck CRUD), `upload`, `jobs` (run/cancel/status, run listing, `/{run_id}/log`), `results`, `energy`, `delete`, `docs`. Platform: `auth` (local email/password), `api_keys` (self-service API keys), `config` (`GET /config/public`), `library` (shared model configs/materials), `teams`, `usage`, `license`, `admin` (admin page: users, jobs, settings, audit log; all behind `require_admin`; the first user in an org becomes admin via `rbac.ensure_first_admin`). Each endpoint sets an `operation_id`; the OpenAPI schema is the contract for the frontend client.
- `support/globals.py` — all configuration comes from env vars loaded from `.env` (`.env.example` documents them): `GUEST_ACCESS`, `DEPLOYMENT_MODE` (community/enterprise), `MAX_NODES` (thins out the results view), `DATABASE_URL`, `SESSION_SECRET`, `LOCAL_PERILAB_API_URL`, `SOLVER_BACKEND` (optional, default `local`) + `EXTERNAL_PERILAB_URL`, job limits (`MAX_CONCURRENT_LOCAL_JOBS`, `MAX_CONCURRENT_JOBS_PER_USER`), `OAUTH_*`, `LICENSE_*`, `SMTP_*`/`PUBLIC_URL` (mail via `mailer.py`: password reset, job notifications). Some settings (e.g. `EXTERNAL_PERILAB_URL`, job limits, guest access) can be overridden at runtime from the admin page (`admin_settings.py`, DB row wins over env until it is reset). The license too (`license_client.py`: stored encrypted, sent to the local PeriLab with each request); the desktop app shows the same settings in the Settings dialog.
- `db/` — SQLAlchemy engine/session (`base.py`, `get_db` dependency) and ORM models (`models.py`: Organization, User, OAuthIdentity, ApiKey, AdminSetting, Team, TeamMembership, JobQueueEntry, ClusterProfile, ModelConfig, Material). Accounts (including guests), sharing and job submission require it.
- `support/file_handler.py` — path handling: user data lives under `backend/app/simulations/<user.id>/<model>/<folder>` (mounted volume; `user` without a DB).
- **Identity/auth** — `support/db_auth.resolve_user()` identifies the caller only from `X-Api-Key` (per-user keys, `api_keys.py`, managed via `routers/api_keys.py`) or `Authorization: Bearer` (session JWT, `local_auth.py`); `guest.user_folder()` gives the caller's folder (`simulations/<user.id>`, or `user` without a DB) and 401s without a login. `rbac.py` has ranked roles (admin > developer > member > viewer > guest; only developer/admin may create/edit/delete own models and save default configs, since models run server-side code and configs are shared; the editor offers saving built-in defaults only under `npm run dev`) and visibility-scoped queries (private/team/org/public); `entitlements.py` + `license_client.py` gate features by license (nothing is gated when no license server is configured); `seats.py` and `audit_log.py` round this out; `/usage` aggregates `JobQueueEntry` rows. `guest.py` holds guest restrictions/limits (guest access: anonymous visitors get a `guest` account via `POST /auth/guest`), `guest_sweeper.py` stops overdue guest jobs and deletes expired guests.
- `ee/` — enterprise-only code under `LICENSE_EE.md` (not the Sustainable Use License): `oauth.py` (OIDC login router, gated by `require_feature("oauth_login")`), `oidc_client.py`, `external_identity.py`. Core code must not import from `ee/` except `main.py` mounting the router.
- `support/writer/` — generates what the solver consumes: `model_writer.py` (input deck), `yaml_writer_perilab.py`.
- `support/model/` (model API, shapes, YAML models, loader — see below) and `support/results/` (crack_analysis, summary).

**Job execution** (`routers/jobs.py`): `support/solver_backend.py` submits to a PeriLab HTTP API via `support/perilab_api_client.py`. `SOLVER_BACKEND=local` = the bundled `perihub_perilab` container sharing the simulations volume (files read directly); `external` = a customer-hosted PeriLab API (files uploaded/downloaded through it). Capacity and per-user caps are checked up front (`job_concurrency.py`, 429 if exceeded — there is no queue), and each submission is recorded as a `JobQueueEntry` holding `perilab_job_id` (`job_queue.py`), so **submission requires a database** (not an empty `DATABASE_URL`). Logs/status are fetched from the PeriLab API. There is no HPC/cluster (SFTP/sbatch) path anymore. Every submitted deck passes `support/deck_guard.py`, which refuses deck strings PeriLab would `eval` as Julia (BC `Value`, compute `Equation`, node sets, ...) — without it any account, guests included, gets code execution in the solver container, so don't bypass it when adding deck fields.

**Model generator pattern** — this is the core extensibility mechanism (reference: `docs/OwnModels.md`):

- A model is a folder `backend/app/models/<Name>/` (built-in) or `own_models/<Name>/` (mounted volume, default `./backend/app/own_models`) holding **one** generator — `<Name>.yaml` (no-code) or `<Name>.py` (a `PeriHubModel` subclass) — plus an optional `<Name>.json` default `ModelData` config and, for YAML models, an optional `analysis.py`. Built-ins win over own models of the same name.
- `support/model/loader.py` is the only place that knows this layout: `load_model()`, `load_source()` (unsaved YAML, preview only), `load_analyses()`, `list_models()`. Python files are loaded by path (fresh each call) and import the public API as `from perihub import ...` (registered by the loader); metadata is read statically (YAML / `ast`) so listing and `requirements:` installation at startup never import user code.
- `support/model/model_api.py`: `PeriHubModel` (`Param` class attributes → UI valves, `geometry()` → `Shape`, `blocks()`, optional `spacing`/`grid_origin()`/`points()`/`edit_model_data()`), `build()` (points on a grid inside the shape, block ids, shape outlines + per-block bounds for the preview), `@analysis` + `AnalysisContext`. `shapes.py`: numpy inside-tests (`box sphere ellipsoid cylinder cone polygon`, `+ - &`). `yaml_model.py` turns YAML into a `PeriHubModel` subclass; `expr.py` evaluates its expressions via an AST whitelist.
- Result images: `@analysis` functions, listed by `GET /models/{name}/analyses`, run by `POST /results/analysis` (returns PNG), triggered from `ViewActions.svelte` and shown in `AnalysisView.svelte`.
- `tests/unit/test_model_regression.py` pins the built-in models to the output of the pre-conversion generators (fixtures in `tests/unit/fixtures/model_regression/`).

### Frontend (repo root)

Svelte 5 (runes) + SvelteKit (`adapter-static`) + TypeScript + Tailwind v4 + `bits-ui`/shadcn-svelte, no Pinia
(stores are plain `$state` classes).

- `src/lib/client/` — generated axios client mirroring the backend OpenAPI schema; components/stores call these services directly. Never hand-edit — regenerate with `npm run client`.
- `src/routes/perihub/+page.svelte` is the main workflow page; `src/lib/components/expansions/` each map to one input-deck section (Discretization, BoundaryConditions, Material, Blocks, Output, ...), `src/lib/components/views/` hold the viewers (model/results 3D views, charts, text editor, log view, `JobsView`), `dialogs/` hold e.g. `UserSettingsDialog`.
- `src/lib/focus/` — use cases of the workspace ("focuses", like Abaqus suites): one folder per focus whose `index.ts` default-exports a `Focus` (`types.ts`: input component, sections/parameters the Basic level shows, viewer tabs, results panel, model template), found automatically by `registry.ts`. Licensed ones go in `focus/ee/` (e.g. `ee/am`). All focuses share the one open model; don't check for a specific focus in shared components. `level.ts` decides what Basic hides (never anything that is set or incomplete).
- `src/lib/stores/` — `auth-store`, `model-store`, `view-store`, `focus-store`, `default-store`. All are `*.svelte.ts` files exporting a singleton instance of a class with `$state` fields — import the instance, mutate its fields directly (deep reactivity works on nested objects/arrays without extra plumbing).
- `src/lib/config.ts` — `config` holds only build-time values (`dev`, `apiBase`); everything deployment-specific (`guest_access`, `guest_limits`, `oauth_enabled`, `deployment_mode`) is fetched at startup from the backend's `GET /config/public` into `publicConfig` via `loadPublicConfig()`. There is no longer any build-time placeholder substitution — `entrypoint.sh` just starts nginx.
- `src/lib/auth/oauth.ts` — `initAuth()` (awaits `loadPublicConfig()` first), generic OAuth2/OIDC login for any IdP (Keycloak included), guest session via `POST /auth/guest` when guest access is on.
- Pure, testable logic (e.g. `src/lib/utils/elastic-constants.ts`) is kept out of `.svelte` files where practical, with tests in `test/unit/`.

### Versioning & release

The version lives in three places that must be kept in sync: the root `pyproject.toml`, `backend/app/main.py`'s `FastAPI(version=...)`, and `package.json` (repo root). Tagging `vX.Y.Z` triggers the Deploy workflow, which checks the three versions and the changelog (`.github/check_release.sh`), pushes `perihub/backend` / `perihub/frontend` images to Docker Hub and makes a GitHub release from the changelog entry.

- Changes collect under `## [Unreleased]` in `CHANGELOG.md`; for a release it is renamed to `## [X.Y.Z] - <date>`.
- Order: PeriLab, then PeriHub, then the desktop app (`PeriHub/desktop`, own version number), which contains only released versions of both.

### Conventions

- Licensing: everything is under the Sustainable Use License (`LICENSE.md`) except `ee/` directories (`LICENSE_EE.md`). Put new enterprise-only (license-gated) code in an `ee/` directory. No per-file license headers.
- Python: black + isort (profile black), max line length 120; flake8 config in the root `pyproject.toml` (pflake8).
- New backend modules carry a module docstring explaining the "why" and the roadmap phase (Phase 0/1/2) — read these first; they're the best documentation of the multi-user/auth/job design.
