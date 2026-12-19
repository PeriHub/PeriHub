# Changelog

All notable changes to this project will be documented in this file.

## [4.0.1] - 2026-12-19

### Fixed

- AM focus: you see when a dropped program is being read
- Simulations start even when the renewable energy share is unavailable
- Pages that need a login no longer show briefly before it
- Tools and Publications line up with the other pages
- G-code preview: smooth lines
- Dark mode: 3D views have a dark background

## [4.0.0] - 2026-12-17

### Added

**Frontend**

- New frontend in Svelte 5 / SvelteKit with Tailwind and shadcn-svelte, replacing Vue/Quasar
- Redesigned layout with resizable panels, model preview, mobile layout and improved dark mode
- Results view with progress bar, plots, screenshots and binary step data for faster loading
- Log view with autoscroll, jobs view with batch jobs
- Expansions driven by the PeriLab input-deck schema: option lists, registered solvers and
  "Additional PeriLab parameters" (`npm run perilab-schema`)
- Focus (use case) and Basic/Expert level in the workspace; focuses are self-contained modules in `src/lib/focus`
- Materials library and shared model configs
- G-code example (PeriHub logo); it is the start model with the additive license, otherwise the dogbone

**Models**

- `PeriHubModel` Python API and no-code YAML models replace the old model generators (`docs/OwnModels.md`)
- `@analysis` functions for result images
- Transverse isotropic materials
- Exodus mesh files, deviations from a file

**Additive manufacturing (enterprise, `additive` license feature)**

- Additive manufacturing focus (`/perihub?focus=am`): drop a G-code or KUKA (`.src`) program, toolpath preview, mesh and time step recommended from
  PeriLab's `/inspect` (needs PeriLab with `POST /inspect`)
- `Simple` and `Goldak` processes, PLA/PETG/ABS material presets with HDT and HDT band starting values
- KUKA programs as mesh files
- Results: layer slider, critical-nodes toggle, per-layer hot spot chart, program line ranges with source, node
  temperature probe, hot spot report download

**Accounts and platform**

- Database with Alembic migrations: a SQLite file by default, Postgres for many users
- Local accounts (email/password, password reset), guest access, self-service API keys
- OAuth2/OIDC login for any IdP (enterprise)
- Admin page: users, jobs, settings, audit log
- Teams and visibility levels (private/team/org/public), roles (admin, developer, member, viewer, guest)
- SMTP mails for password reset and job notifications
- License server integration and usage overview
- Admin page: license key and signing secret, checked when saved and stored encrypted. They also apply to simulations on
  the bundled PeriLab (3.1.1 or newer), no restart needed
- Admin page: cores a simulation may use (`MAX_CORES_PER_JOB`), and a reset to the `.env` value for each setting

**Desktop**

- PeriHub runs on Windows and as a desktop app (`DEPLOYMENT_MODE=desktop`, one account without login)
- Desktop app: its version and "Check for updates" in the settings

**Jobs**

- Jobs run through the PeriLab HTTP API, bundled (`local`) or customer-hosted (`external`)
- Job server selection, multi-rank submission, download of external results
- Slurm cluster submission (enterprise)
- Limits on concurrent jobs per server and per user

**API**

- Typed responses, `GET /jobs/{run_id}`, plain-text log tail and compact run summary
- `/openapi.agent.json` with the workflow subset for agents
- `X-Api-Key` and Bearer security schemes in the OpenAPI spec

### Changed

- License changed from Apache-2.0 to the Sustainable Use License; `ee/` code is under `LICENSE_EE.md`
- `ownMesh` / `ownModel` replaced by `meshSource`
- Endpoints and operation ids renamed
- User data is stored per user id and needs a login
- Higher default `MAX_NODES`
- Crack length for DIN6033 optimized
- Without a license key, PeriHub no longer contacts the license server

### Fixed

- Path traversal in workspace and upload routes
- Deck strings that PeriLab evaluates as Julia are refused (`deck_guard`)
- Damage `Critical Value` string handling, solver type key collision, integer coercion
- Kalthoff-Winkler model, deviation import, G-code mesh lost on a new job
- Settings: versions are no longer shown as "Up to date" when GitHub can't be reached

## [3.2.3] - 2025-12-10

### Added

- Own analyses (`runOwnAnalysis`) and analysis valves
- Deviations and multi-run options
- Saving valves and model configs
- Exodus upload
- Update check
- Thermal unit conversions, equations in boundary conditions
- G-code height and reindexing
- Cluster info and user name in the header

### Changed

- Frontend build moved to Vite
- Features disabled in trial mode

### Fixed

- Keycloak authentication
- Specific heat capacity, thermal expansion coefficient and fixed dt rule
- Reimport of own models

## [3.2.2] - 2025-08-26

### Changed

- Crack length calculation and energy plot

### Fixed

- User header

## [3.2.1] - 2025-08-25

### Added

- DCB model, energy plot
- `Node_Set_Data` compute class, nearest point data
- `MAX_NODES` limit for the model and result viewer
- Mesh check on upload #295
- `printBedZCoord` for G-code
- Job folder select, config template, edit dialog
- Model tests

### Changed

- Crack analysis optimized
- Embedded RVE removed

### Fixed

- Discretization type #9
- Submission on the cluster, MPI logging

## [3.2.0] - 2025-07-17

### Added

- Changeable color range #7
- Default environment variables
- Contact globals
- Health endpoint
- `create_sphere`
- Persistent error notifications

### Changed

- `dx` replaced by sampling
- Smaller Docker images

### Fixed

- Model and result download

## [3.1.1] - 2025-04-30

### Added

- PlateWithHole model
- Multistep and static solver
- G-code mesh input
- Saving configs, generator script
- Switching own models, additional time

### Fixed

- Kalthoff-Winkler model
- Own model handling, node set dropdown

Older releases: see the [GitHub releases](https://github.com/PeriHub/PeriHub/releases).
