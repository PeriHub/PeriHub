---
layout: default
title: Getting Started
nav_order: 2
---

# Getting Started with PeriHub

This guide installs PeriHub on your own computer or server. If your organization
already hosts PeriHub, open its address in a browser, log in and continue with
**[First Simulation](/FirstSimulation.html)**.

You need [Git](https://git-scm.com/downloads) and
[Docker Desktop](https://www.docker.com/products/docker-desktop/) (on Linux, Docker
Engine with Docker Compose is enough). Make sure Docker is running.

## 1. Download PeriHub

```bash
git clone https://github.com/PeriHub/PeriHub.git
cd PeriHub
cp .env.example .env
```

## 2. Set a secret

Open `.env` in a text editor and fill in a long random value at the top. PeriHub
uses it to sign logins. You can create one with `openssl rand -hex 32`.

```bash
SESSION_SECRET=
```

Everything else in the file is optional. If many people will use this PeriHub, read
**[Small team or many users?](#small-team-or-many-users)** before you start it.

## 3. Start PeriHub

```bash
docker compose up -d
```

The first start takes several minutes, because the images are downloaded and built.
Then open [http://localhost:8080](http://localhost:8080) and create an account. The
first account becomes the administrator.

A short tour shows you around the first time you open the editor. The **?** button in
the header starts it again. Now run your **[First Simulation](/FirstSimulation.html)**.

## Stop and update

Stop PeriHub with the command below. Your models, results and accounts are kept.

```bash
docker compose down
```

To update to the latest version:

```bash
git pull
docker compose pull --ignore-buildable
docker compose up -d --build
```

## Small team or many users?

PeriHub keeps accounts, shared models and the job list in a single SQLite file. That
needs no setup and is fine for yourself or a small team.

If many people work with PeriHub at the same time, use the Postgres database instead.
Set these lines in `.env`, with the same password in both places (letters and digits
only):

```bash
COMPOSE_PROFILES=postgres
POSTGRES_PASSWORD=CHANGE_ME
DATABASE_URL=postgresql+psycopg://perihub:CHANGE_ME@perihub_db:5432/perihub
```

Decide before the first start: PeriHub doesn't move existing accounts from one
database to the other.

## Back up

Simulations and own models are in the folders `backend/app/simulations` and
`backend/app/own_models`. Copy the SQLite database to `perihub-backup.db` with:

```bash
docker compose exec perihub_backend python -c "import sqlite3; sqlite3.connect('data/perihub.db').backup(sqlite3.connect('data/backup.db'))"
docker compose cp perihub_backend:/app/data/backup.db perihub-backup.db
```

With Postgres, use `docker compose exec perihub_db pg_dump -U perihub perihub > perihub-backup.sql`.

## If something doesn't work

- **`Set SESSION_SECRET in .env`**: the value from step 2 is still empty.
- **`port is already allocated`**: another program uses one of the ports 8080, 8000
  or 3000 (with Postgres also 5432). Stop it and start PeriHub again.
- **`password authentication failed`** in the backend log: Postgres keeps the
  password it was first started with. Put that one back into `.env`.
- **Anything else**: `docker compose ps` shows which service isn't running, and
  `docker compose logs perihub_backend` shows why. You can also
  [ask on GitHub](https://github.com/PeriHub/PeriHub/discussions).

## Contact

- [Jan-Timo Hesse](mailto:Jan-Timo.Hesse@dlr.de)
