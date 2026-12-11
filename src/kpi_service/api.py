"""HTTP API for kpi-service. Run it with: uv run fastapi dev src/kpi_service/api.py"""

import io
import logging
import secrets
import time
from collections.abc import Callable, Iterator
from datetime import date
from enum import StrEnum
from functools import lru_cache, partial
from pathlib import Path
from typing import Annotated, Any

from anthropic import APIError
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Security, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.security import APIKeyHeader
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from sqlalchemy import Connection, Engine, Table, text
from sqlalchemy.exc import OperationalError

from kpi_service import charts, repository, schema
from kpi_service.assistant import Fetch, Send, ask, claude_sender
from kpi_service.config import Settings
from kpi_service.dashboard_data import (
    CHANNEL_NAMES,
    DashboardView,
    fetch_months,
    load_dashboard,
    parse_channel,
)
from kpi_service.dashboards import DASHBOARD_PROMPT, DASHBOARD_TOOLS, design
from kpi_service.db import get_engine
from kpi_service.exceptions import InvalidDataError
from kpi_service.limits import DailyAllowance, DailyBudget, RateLimiter, question_cost, visitor_key
from kpi_service.loader import parse_csv, remove_vat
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
    """The tables the API can read from and write to."""

    SALES = "sales"
    SPEND = "spend"
    COST = "cost"

    @property
    def table(self) -> Table:
        tables = {
            Dataset.SALES: schema.sales,
            Dataset.SPEND: schema.spend,
            Dataset.COST: schema.cost,
        }
        return tables[self]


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
    summary="ROI metrics from sales, spend, and cost data.",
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


@app.api_route("/ping", methods=["GET", "HEAD"], include_in_schema=False)
def ping() -> dict[str, str]:
    """Is the app up? Never touches the database, so Neon can sleep between visitors.

    Render's health check and the free pinger both call this. /health still checks the
    database for when you want to know that too.
    """
    return {"status": "ok"}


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
    """Monthly revenue (ex VAT), spend, cost, invoice margin, ROI, ROAS, and MoM change."""
    if start > end:
        raise HTTPException(400, "start must be on or before end")
    months = fetch_months(conn, start, end, channel)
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
    settings: Annotated[Settings, Depends(get_settings)],
    dataset: Dataset,
    file: UploadFile,
    strict: Annotated[bool, Query(description="Reject the whole upload if any row fails.")] = False,
) -> IngestOut:
    """Upload a CSV (date, channel, value), validate it, and upsert the good rows.

    Sales uploads include VAT, which is taken off (KPI_VAT_RATE) before saving.
    """
    try:
        text_content = file.file.read().decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HTTPException(400, "File must be UTF-8 text") from exc

    try:
        result = parse_csv(io.StringIO(text_content, newline=""), file.filename or "upload.csv")
    except InvalidDataError as exc:
        raise HTTPException(422, str(exc)) from exc

    # New: sales figures arrive including VAT, so take it off before saving
    if dataset is Dataset.SALES:
        result = remove_vat(result, settings.vat_rate)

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


# ---------- The dashboard page ----------

templates = Jinja2Templates(directory=Path(__file__).with_name("templates"))

DEMO_START = date(2026, 1, 1)
DEMO_END = date(2026, 12, 31)


def get_dashboard_view(
    conn: Conn,
    start: date = DEMO_START,
    end: date = DEMO_END,
    channel: str = "",
) -> DashboardView:
    """The page's figures for the dates and channel in the address bar."""
    if start > end:
        start, end = end, start  # be forgiving: swap a back-to-front range
    return load_dashboard(conn, start, end, parse_channel(channel))


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def dashboard(
    request: Request,
    view: Annotated[DashboardView, Depends(get_dashboard_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    embed: bool = False,
) -> HTMLResponse:
    """The ROI dashboard: one HTML page, with the charts defined in Python.

    ?embed=1 leaves out the page's own header and footer, for showing it inside the
    Kanso website, which has its own.
    """
    response = templates.TemplateResponse(
        request,
        "dashboard.html",
        {
            "view": view,
            "embed": embed,
            "ask_enabled": settings.ask_enabled,
            "dashboards_enabled": settings.dashboards_enabled,
            "channel_names": CHANNEL_NAMES,
            "charts": {
                "trend": charts.trend_chart(view.months),
                "roi": charts.roi_chart(view.months),
                "channels": charts.channel_chart(view.channels),
            },
        },
    )
    # Only the sites listed in KPI_FRAME_ANCESTORS may show this page in an iframe
    response.headers["Content-Security-Policy"] = f"frame-ancestors {settings.frame_ancestors}"
    return response


# ---------- Questions, answered by Claude ----------


class AskIn(BaseModel):
    question: str = Field(
        min_length=1, max_length=300, description="A question about the demo data."
    )


class AskOut(BaseModel):
    answer: str
    figures: list[dict[str, Any]]
    chart: dict[str, Any] | None
    chart_title: str | None


def get_fetch(conn: Conn) -> Fetch:
    """How the assistant reads figures: the same fetch_months as GET /metrics."""
    return partial(fetch_months, conn)


def get_send(settings: Annotated[Settings, Depends(get_settings)]) -> Send:
    """A function that sends one request to Claude. Tests swap in a fake."""
    if settings.anthropic_api_key is None:
        raise HTTPException(503, "KPI_ANTHROPIC_API_KEY is not set")
    return claude_sender(settings.anthropic_api_key.get_secret_value(), settings.claude_model)


def require_ask_enabled(settings: Annotated[Settings, Depends(get_settings)]) -> None:
    """The page's question box answers only when KPI_ASK_ENABLED is true."""
    if not settings.ask_enabled:
        raise HTTPException(404, "Not Found")


@lru_cache
def get_limiter() -> RateLimiter:
    """One limiter for the whole app, so every request counts against the same totals."""
    settings = get_settings()
    return RateLimiter(settings.ask_per_visitor_per_hour, settings.ask_per_day)


@lru_cache
def get_budget() -> DailyBudget:
    """One daily budget for the whole app, shared by both question routes."""
    return DailyBudget(get_settings().ask_daily_budget_usd)


QuestionLog = Callable[..., None]


def get_question_log(conn: Conn) -> QuestionLog:
    """Saves each answered question to the questions table. Tests swap in a list."""

    def record(**fields: Any) -> None:
        repository.log_question(conn, **fields)
        conn.commit()

    return record


def _answer(
    body: AskIn,
    source: str,
    send: Send,
    fetch: Fetch,
    settings: Settings,
    budget: DailyBudget,
    log: QuestionLog,
) -> AskOut:
    if not budget.allows():
        raise HTTPException(
            429, "The demo has reached today's question budget. Please try tomorrow."
        )
    question = body.question.strip()
    started = time.perf_counter()
    try:
        result = ask(question, send, fetch)
    except APIError as exc:
        logger.error("Claude request failed: %s", exc)
        raise HTTPException(502, "Claude is unavailable right now. Please try again.") from exc
    cost = question_cost(
        result.input_tokens,
        result.output_tokens,
        settings.price_input_per_mtok,
        settings.price_output_per_mtok,
    )
    budget.add(cost)
    duration_ms = round((time.perf_counter() - started) * 1000)
    try:
        log(
            source=source,
            model=settings.claude_model,
            question=question,
            answer=result.text,
            tool_calls=result.tool_calls,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            cost_usd=cost,
            duration_ms=duration_ms,
        )
    except Exception:  # a logging problem must never cost the visitor their answer
        logger.exception("Couldn't save the question to the log")
    logger.info(
        "Question answered in %d ms: %d tool calls, $%.5f, $%.4f spent today",
        duration_ms,
        len(result.tool_calls),
        cost,
        budget.spent_today(),
    )
    return AskOut(
        answer=result.text,
        figures=result.figures,
        chart=result.chart,
        chart_title=result.chart_title,
    )


@app.post("/ask", tags=["questions"], dependencies=[Depends(require_api_key)])
def ask_question(
    body: AskIn,
    send: Annotated[Send, Depends(get_send)],
    fetch: Annotated[Fetch, Depends(get_fetch)],
    settings: Annotated[Settings, Depends(get_settings)],
    budget: Annotated[DailyBudget, Depends(get_budget)],
    log: Annotated[QuestionLog, Depends(get_question_log)],
) -> AskOut:
    """Ask about the data in plain English. Claude answers from get_metrics, never guesses."""
    return _answer(body, "api", send, fetch, settings, budget, log)


@lru_cache
def get_question_allowance() -> DailyAllowance:
    """One question allowance for the whole app: per visitor, and for everyone, each day."""
    settings = get_settings()
    return DailyAllowance(
        settings.questions_per_visitor_per_day, "questions", total_per_day=settings.ask_per_day
    )


@app.post("/page/ask", include_in_schema=False, dependencies=[Depends(require_ask_enabled)])
def page_ask(
    request: Request,
    body: AskIn,
    allowance: Annotated[DailyAllowance, Depends(get_question_allowance)],
    send: Annotated[Send, Depends(get_send)],
    fetch: Annotated[Fetch, Depends(get_fetch)],
    settings: Annotated[Settings, Depends(get_settings)],
    budget: Annotated[DailyBudget, Depends(get_budget)],
    log: Annotated[QuestionLog, Depends(get_question_log)],
) -> AskOut:
    """The dashboard's question box: no API key, so each visitor gets 20 a day."""
    visitor = visitor_key(
        request.headers.get("x-forwarded-for"), request.client.host if request.client else None
    )
    reason = allowance.check(visitor)
    if reason:
        raise HTTPException(429, reason)
    return _answer(body, "page", send, fetch, settings, budget, log)


# ---------- Dashboards, designed by Claude (week 14) ----------


class BuildIn(BaseModel):
    request: str = Field(
        min_length=1, max_length=300, description="The dashboard you'd like, in plain English."
    )


class BuildOut(BaseModel):
    answer: str
    dashboard: dict[str, Any] | None


def get_dashboard_send(settings: Annotated[Settings, Depends(get_settings)]) -> Send:
    """Sends one request to Claude with the dashboard rules and tool. Tests swap in a fake."""
    if settings.anthropic_api_key is None:
        raise HTTPException(503, "KPI_ANTHROPIC_API_KEY is not set")
    return claude_sender(
        settings.anthropic_api_key.get_secret_value(),
        settings.dashboard_model,
        system=DASHBOARD_PROMPT,
        tools=DASHBOARD_TOOLS,
        max_tokens=2048,
    )


def require_dashboards_enabled(settings: Annotated[Settings, Depends(get_settings)]) -> None:
    """The page's dashboard box answers only when KPI_DASHBOARDS_ENABLED is true."""
    if not settings.dashboards_enabled:
        raise HTTPException(404, "Not Found")


@lru_cache
def get_dashboard_allowance() -> DailyAllowance:
    """One allowance for the whole app, so every request counts against the same totals."""
    return DailyAllowance(get_settings().dashboards_per_visitor_per_day, "dashboards")


def _build(
    body: BuildIn,
    source: str,
    send: Send,
    fetch: Fetch,
    settings: Settings,
    budget: DailyBudget,
    log: QuestionLog,
) -> BuildOut:
    if not budget.allows():
        raise HTTPException(
            429, "The demo has reached today's question budget. Please try tomorrow."
        )
    request_text = body.request.strip()
    started = time.perf_counter()
    try:
        result = design(request_text, send, fetch)
    except APIError as exc:
        logger.error("Claude request failed: %s", exc)
        raise HTTPException(502, "Claude is unavailable right now. Please try again.") from exc
    cost = question_cost(
        result.input_tokens,
        result.output_tokens,
        settings.dashboard_price_input_per_mtok,
        settings.dashboard_price_output_per_mtok,
    )
    budget.add(cost)
    duration_ms = round((time.perf_counter() - started) * 1000)
    try:
        log(
            source=source,
            model=settings.dashboard_model,
            question=request_text,
            answer=result.text,
            tool_calls=result.tool_calls,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            cost_usd=cost,
            duration_ms=duration_ms,
        )
    except Exception:  # a logging problem must never cost the visitor their dashboard
        logger.exception("Couldn't save the dashboard request to the log")
    logger.info(
        "Dashboard built in %d ms: %d attempts, $%.5f, $%.4f spent today",
        duration_ms,
        len(result.tool_calls),
        cost,
        budget.spent_today(),
    )
    return BuildOut(answer=result.text, dashboard=result.dashboard)


@app.post("/dashboards", tags=["questions"], dependencies=[Depends(require_api_key)])
def build_dashboard_api(
    body: BuildIn,
    send: Annotated[Send, Depends(get_dashboard_send)],
    fetch: Annotated[Fetch, Depends(get_fetch)],
    settings: Annotated[Settings, Depends(get_settings)],
    budget: Annotated[DailyBudget, Depends(get_budget)],
    log: Annotated[QuestionLog, Depends(get_question_log)],
) -> BuildOut:
    """Describe a dashboard in plain English. Claude designs it; Python builds it."""
    return _build(body, "api-dashboard", send, fetch, settings, budget, log)


@app.post(
    "/page/dashboards",
    include_in_schema=False,
    dependencies=[Depends(require_dashboards_enabled)],
)
def page_dashboards(
    request: Request,
    body: BuildIn,
    allowance: Annotated[DailyAllowance, Depends(get_dashboard_allowance)],
    send: Annotated[Send, Depends(get_dashboard_send)],
    fetch: Annotated[Fetch, Depends(get_fetch)],
    settings: Annotated[Settings, Depends(get_settings)],
    budget: Annotated[DailyBudget, Depends(get_budget)],
    log: Annotated[QuestionLog, Depends(get_question_log)],
) -> BuildOut:
    """The dashboard box on the page: no API key, so each visitor gets two a day."""
    visitor = visitor_key(
        request.headers.get("x-forwarded-for"), request.client.host if request.client else None
    )
    reason = allowance.check(visitor)
    if reason:
        raise HTTPException(429, reason)
    return _build(body, "page-dashboard", send, fetch, settings, budget, log)
