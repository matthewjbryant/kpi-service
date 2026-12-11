# kpi-service

![CI](https://github.com/YOUR-USERNAME/kpi-service/actions/workflows/ci.yml/badge.svg)

Marketing ROI metrics (revenue, spend, ROAS, cost of sale, and month-on-month change)
served by a tested, typed Python service: a command-line tool and an authenticated
REST API over PostgreSQL.

**Live demo:** https://kansoinsights.com/roi-demo, or on its own at https://demo.kansoinsights.com
**Live API docs:** https://demo.kansoinsights.com/docs

## What it does

- Loads sales and spend CSVs into PostgreSQL, validating every row and reporting the rejects
- Calculates ROAS, cost of sale, and month-on-month change, returning n/a rather than
  crashing when spend or revenue is zero
- Serves the results through a FastAPI API protected by an API key, and as a table in the terminal

## Run it locally

You need Docker. Then:

```bash
git clone https://github.com/YOUR-USERNAME/kpi-service.git
cd kpi-service
echo "KPI_API_KEY=choose-a-key" > .env
docker compose up --build -d
docker compose run --rm --volume "$PWD/data:/app/data:ro" api kpi load
curl -H "X-API-Key: choose-a-key" \
  "http://localhost:8000/metrics?start=2026-01-01&end=2026-03-31&channel=paid_search"
```

Interactive API docs are at http://localhost:8000/docs.

## API

| Method | Path | Key needed | Returns |
| --- | --- | --- | --- |
| GET | `/health` | No | Whether the API and database are up |
| GET | `/ping` | No | `ok`, without touching the database (for health checks and the pinger) |
| GET | `/channels` | Yes | The marketing channels |
| GET | `/metrics?start=&end=&channel=` | Yes | Monthly revenue, spend, ROAS, cost of sale, and change |
| POST | `/ask` | Yes | A plain-English answer from Claude, with the figures it used and an optional chart |
| POST | `/dashboards` | Yes | A dashboard Claude designed and Python built from the data |
| GET | `/records/{sales or spend}` | Yes | Raw rows, a page at a time |
| POST | `/ingest/{sales or spend}` | Yes | Validates and upserts an uploaded CSV |

Send the key in an `X-API-Key` header.

## Develop

```bash
uv sync
uv run pytest          # 103 tests, including Postgres integration tests (needs Docker)
uv run mypy            # strict type checking
uv run ruff check .    # linting
```

Every pull request runs these in GitHub Actions, then builds the image and starts the full
stack. `main` only accepts changes that pass, and each merge migrates the live database and
redeploys automatically.

## How it's built

| Concern | Tool |
| --- | --- |
| Packaging and environments | uv, with a committed lock file |
| Validation and settings | Pydantic, pydantic-settings |
| Database | PostgreSQL, SQLAlchemy Core, Alembic migrations |
| API | FastAPI, uvicorn |
| Command line | Typer, Rich |
| Quality | pytest, Hypothesis, mypy (strict), Ruff, pre-commit |
| Delivery | Docker multi-stage build, Docker Compose, GitHub Actions, Render, Neon |

Design decisions are in [docs/architecture.md](docs/architecture.md).

## Data

The CSVs in `data/` are made-up figures for illustration. No client data is used.
