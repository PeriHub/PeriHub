# PeriHub

[![Pipeline Status](https://img.shields.io/github/actions/workflow/status/PeriHub/PeriHub/CI.yml?branch=main)](https://github.com/PeriHub/PeriHub/actions)
[![docs](https://img.shields.io/badge/docs-v1-blue.svg)](https://perihub.github.io/PeriHub/)
[![License](https://img.shields.io/badge/License-Sustainable_Use-blue.svg)](https://github.com/PeriHub/PeriHub/blob/main/LICENSE.md)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.8159334.svg)](https://doi.org/10.5281/zenodo.8159334)
[![Docker Image](https://img.shields.io/docker/pulls/perihub/frontend)](https://hub.docker.com/r/perihub/frontend)
[![YouTube](https://img.shields.io/youtube/channel/subscribers/UCeky7HtUGlOJ2OKknvl6YnQ)](https://www.youtube.com/@PeriHub)

PeriHub is a web application for setting up, running and analysing peridynamic simulations. You configure a
model in the browser, PeriHub generates the mesh and input deck, and the simulation runs on the
[PeriLab](https://github.com/PeriHub/PeriLab.jl) solver. PeriHub is developed at the German Aerospace Center (DLR).

![PeriHub: model setup on the left, simulation results on the right](docs/assets/images/PeriHub_demo.png)

## What you can do

- **Start from a built-in model** and adjust its parameters, with a live preview of geometry and blocks.
- **Describe your own models** in YAML, or in Python when you need custom logic. See
  [Own models](docs/OwnModels.md).
- **Run simulations** on the bundled PeriLab container or on an external PeriLab server, and follow progress and
  logs while they run.
- **Analyse results** in a 3D viewer, as plots, and with crack analysis.
- **Work in teams:** user accounts, teams, and shared models and materials.
- **Login with your organisation** via OAuth2/OIDC (Keycloak, Entra ID, …), configurable with a few environment
  variables (`OAUTH_DISCOVERY_URL`, `OAUTH_CLIENT_ID`, …). See [`.env.example`](.env.example).
- **Automate** through the REST API. The interactive API docs are at `/docs` on the backend.

## Quick start

You need [Docker](https://docs.docker.com/get-docker/) with Docker Compose.

```bash
git clone https://github.com/PeriHub/PeriHub.git
cd PeriHub
cp .env.example .env   # then fill in SESSION_SECRET
docker compose up -d
```

Then open http://localhost:8080 and create an account. The first account becomes the administrator.
[Getting Started](docs/GettingStarted.md) has the details and help if something doesn't work.

PeriHub stores its data in a SQLite file, which is fine for small teams. With many users, use Postgres: see
[Small team or many users?](docs/GettingStarted.md#small-team-or-many-users)

All other settings in `.env` are optional; [`.env.example`](.env.example) explains them. For example, `GUEST_ACCESS`
lets visitors use PeriHub without an account, and `EXTERNAL_PERILAB_URL` adds your own PeriLab server.
Job limits, guest access, the external PeriLab and the license can also be changed on the admin page. A value saved there
wins over `.env` until it is reset.

## Documentation

- User guide: https://perihub.github.io/PeriHub/
- Video tutorials: https://www.youtube.com/@PeriHub

## Development

PeriHub has a FastAPI backend (`backend/`) and a SvelteKit frontend (repository root). For development, run both
locally and use Docker only for the solver.

Requirements: Python 3.11, Node.js (LTS, for example via [nvm](https://github.com/nvm-sh/nvm)) and Docker.

1. Create `.env` as in the quick start.

2. Start the solver:

   ```bash
   docker compose up perilab -d
   ```

3. Install the backend and create the database schema:

   ```bash
   pip install "fastapi[standard]"
   pip install -r backend/requirements.txt -r backend/requirements-dev.txt
   (cd backend && alembic upgrade head)
   ```

4. Start the backend. It runs at http://localhost:8000, with API docs at http://localhost:8000/docs:

   ```bash
   backend/dev.sh
   ```

   It reloads on code changes.

5. Start the frontend. It runs at http://localhost:9000 and expects the backend on port 8000:

   ```bash
   npm install
   npm run dev
   ```

### Tests and checks

```bash
# Backend (from backend/app)
PYTHONPATH=$(pwd)/../.. python -m pytest tests

# Frontend
npm run lint
npm run check
npm run test:unit
npx playwright test

# Formatting (pre-commit hooks)
pre-commit run --all-files
```

After changing a backend endpoint, regenerate the typed API client while the backend is running:

```bash
npm run client
```

## Citation

If you use PeriHub in your research, please cite it via Zenodo:
[doi.org/10.5281/zenodo.8159334](https://doi.org/10.5281/zenodo.8159334).

## Contact

- [Jan-Timo Hesse](mailto:Jan-Timo.Hesse@dlr.de)

## License

PeriHub is source-available under the [Sustainable Use License](LICENSE.md): free for internal business,
non-commercial and personal use. Code in `ee/` directories is under the [PeriHub Enterprise License](LICENSE_EE.md).
For commercial use (reselling, hosting PeriHub as a service, enterprise features) contact
[Jan-Timo Hesse](mailto:Jan-Timo.Hesse@dlr.de). Releases before this change remain Apache-2.0.
