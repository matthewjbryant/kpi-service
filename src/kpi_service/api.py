"""HTTP API for kpi-service. Run it with: uv run fastapi dev src/kpi_service/api.py"""

import io
import logging
import secrets
from collections.abc import Iterator
from datetime import date
from enum import StrEnum
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Security, UploadFile
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from pydantic import BaseModel
from sqlalchemy import Connection, Engine, Table, text
from sqlalchemy.exc import OperationalError

from kpi_service import repository, schema
from kpi_service.config import Settings
from kpi_service.db import get_engine
from kpi_service.exceptions import InvalidDataError
from kpi_service.loader import parse_csv
from kpi_service.metrics import summarise_months
from kpi_service.models import Channel, MonthSummary, Record, RejectedRow

logger = logging.getLogger(__name__)


# ---------- Response models: the shape of every JSON reply, shown in /docs ----------


class HealthOut(BaseModel):
    status: str
    database: str


class ChannelOut(BaseModel):
    code: Channel
    name: str


class MetricsOut(BaseModel):
    start: date
    end: date
    channel: Channel | None
    months: list[MonthSummary]


class RecordsPage(BaseModel):
    items: list[Record]
    total: int
    limit: int
    offset: int


class IngestOut(BaseModel):
    dataset: str
    rows_received: int
    rows_upserted: int
    rejected: list[RejectedRow]


class Dataset(StrEnum):
    """The two tables the API can read from and write to."""

    SALES = "sales"
    SPEND = "spend"

    @property
    def table(self) -> Table:
        return schema.sales if self is Dataset.SALES else schema.spend


# ---------- Dependencies: things endpoints ask for, which FastAPI supplies ----------


def get_settings() -> Settings:
    return Settings()


@lru_cache
def _engine_for(url: str) -> Engine:
    """One connection pool per database URL, shared by every request."""
    return get_engine(url)


def get_connection(settings: Annotated[Settings, Depends(get_settings)]) -> Iterator[Connection]:
    """A database connection for one request, returned to the pool afterwards."""
    with _engine_for(settings.database_url).connect() as conn:
        yield conn


# Declaring the header this way adds an "Authorize" button to /docs
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def require_api_key(
    settings: Annotated[Settings, Depends(get_settings)],
    x_api_key: Annotated[str | None, Security(api_key_header)],
) -> None:
    """Reject the request unless the X-API-Key header matches KPI_API_KEY."""
    if settings.api_key is None:
        raise HTTPException(503, "KPI_API_KEY is not set")
    expected = settings.api_key.get_secret_value()
    # compare_digest takes the same time whether the first or last character is wrong,
    # so an attacker can't guess the key one character at a time by timing responses
    if x_api_key is None or not secrets.compare_digest(x_api_key, expected):
        raise HTTPException(401, "Missing or invalid X-API-Key header")


Conn = Annotated[Connection, Depends(get_connection)]

app = FastAPI(
    title="kpi-service",
    summary="ROI metrics from sales and spend data.",
    version="0.1.0",
)


@app.exception_handler(OperationalError)
def database_unavailable(request: Request, exc: OperationalError) -> JSONResponse:
    """Any request that can't reach Postgres gets a clean 503 instead of a crash."""
    logger.error("Database error on %s: %s", request.url.path, exc)
    return JSONResponse(
        status_code=503,
        content={"detail": "Database unavailable"},
    )


# ---------- Endpoints ----------


@app.get("/health", tags=["system"])
def health(conn: Conn) -> HealthOut:
    """Is the API up, and can it reach the database? No API key needed."""
    conn.execute(text("SELECT 1"))
    return HealthOut(status="ok", database="ok")


@app.get("/channels", tags=["reference"], dependencies=[Depends(require_api_key)])
def channels(conn: Conn) -> list[ChannelOut]:
    """Every marketing channel the service knows about."""
    rows = repository.list_channels(conn)
    return [ChannelOut(code=Channel(code), name=name) for code, name in rows]


@app.get("/metrics", tags=["metrics"], dependencies=[Depends(require_api_key)])
def metrics(
    conn: Conn,
    start: Annotated[date, Query(description="First day to include (YYYY-MM-DD).")],
    end: Annotated[date, Query(description="Last day to include (YYYY-MM-DD).")],
    channel: Annotated[Channel | None, Query(description="Leave out for all channels.")] = None,
) -> MetricsOut:
    """Monthly revenue, spend, ROAS, cost of sale, and month-on-month change."""
    if start > end:
        raise HTTPException(400, "start must be on or before end")
    revenue = repository.monthly_totals(conn, schema.sales, start, end, channel)
    spend = repository.monthly_totals(conn, schema.spend, start, end, channel)
    months = summarise_months(revenue, spend)
    return MetricsOut(start=start, end=end, channel=channel, months=months)


@app.get("/records/{dataset}", tags=["data"], dependencies=[Depends(require_api_key)])
def records(
    conn: Conn,
    dataset: Dataset,
    limit: Annotated[int, Query(ge=1, le=500, description="Rows per page.")] = 50,
    offset: Annotated[int, Query(ge=0, description="Rows to skip.")] = 0,
) -> RecordsPage:
    """Raw rows, one page at a time. Use offset to move through pages."""
    return RecordsPage(
        items=repository.fetch_records(conn, dataset.table, limit, offset),
        total=repository.count_rows(conn, dataset.table),
        limit=limit,
        offset=offset,
    )


@app.post("/ingest/{dataset}", tags=["data"], dependencies=[Depends(require_api_key)])
def ingest(
    conn: Conn,
    dataset: Dataset,
    file: UploadFile,
    strict: Annotated[bool, Query(description="Reject the whole upload if any row fails.")] = False,
) -> IngestOut:
    """Upload a CSV (date, channel, value), validate it, and upsert the good rows."""
    try:
        text_content = file.file.read().decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HTTPException(400, "File must be UTF-8 text") from exc

    try:
        result = parse_csv(io.StringIO(text_content, newline=""), file.filename or "upload.csv")
    except InvalidDataError as exc:
        raise HTTPException(422, str(exc)) from exc

    if strict and result.rejected:
        raise HTTPException(
            422,
            f"{len(result.rejected)} row(s) rejected; nothing was saved (strict=true)",
        )

    repository.upsert_channels(conn)
    upserted = repository.upsert_records(conn, dataset.table, result.records)
    conn.commit()
    return IngestOut(
        dataset=dataset.value,
        rows_received=len(result.records) + len(result.rejected),
        rows_upserted=upserted,
        rejected=result.rejected,
    )
