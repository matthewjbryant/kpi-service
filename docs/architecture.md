# Architecture

```mermaid
flowchart LR
    csv[CSV files] -->|kpi load| loader[Loader and validation]
    upload[CSV upload] -->|POST /ingest| api[FastAPI app]
    loader --> repo[Repository: SQLAlchemy Core]
    api --> repo
    repo --> db[(PostgreSQL)]
    api --> metrics[Metrics: pure functions]
    cli[kpi report] --> repo
    cli --> metrics
```

## Decisions

**Pure metric functions.** ROAS, cost of sale, and percentage change take numbers and return
numbers. They never touch files or the database, so they're tested exhaustively, including
property-based tests with Hypothesis.

**Divide by zero returns None.** One `safe_divide` function owns the rule. Reports show n/a
rather than a crash or a misleading 0.

**SQLAlchemy Core, not the ORM.** The data is a few narrow tables queried by date range.
Core keeps the SQL visible and close to what an analyst would write.

**Upserts on (date, channel).** Loading the same file twice changes nothing, so reloads are
safe.

**One image, two jobs.** The same Docker image runs migrations and serves the API. It runs
as a non-root user and holds no secrets.

**Migrate, then deploy.** CI upgrades the live database only after tests and the image pass,
and the host deploys only after every check passes, so new code never meets an old schema.

**Free hosting.** Render (API) and Neon (Postgres) on free plans. The trade-off is a slow
first request after the API has been idle for 15 minutes.
