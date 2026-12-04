"""API tests against a real Postgres database."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from kpi_service.api import app, get_settings
from kpi_service.config import Settings

pytestmark = pytest.mark.integration

HEADERS = {"X-API-Key": "test-key"}


@pytest.fixture
def client(
    engine: Engine, database_url: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    """A client for the real API, pointed at the test database. Tables are emptied afterwards."""
    monkeypatch.chdir(tmp_path)
    settings = Settings(api_key="test-key", database_url=database_url)
    app.dependency_overrides[get_settings] = lambda: settings
    yield TestClient(app)
    app.dependency_overrides.clear()


def upload(client: TestClient, dataset: str, path: Path) -> dict[str, object]:
    with path.open("rb") as f:
        response = client.post(
            f"/ingest/{dataset}", files={"file": (path.name, f, "text/csv")}, headers=HEADERS
        )
    assert response.status_code == 200, response.text
    body: dict[str, object] = response.json()
    return body


@pytest.fixture
def loaded(client: TestClient, data_dir: Path) -> TestClient:
    """The client, with the 4-row test CSVs already uploaded."""
    upload(client, "sales", data_dir / "sales.csv")
    upload(client, "spend", data_dir / "spend.csv")
    return client


def test_health_reports_database_ok(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok", "database": "ok"}


def test_ingest_is_idempotent(client: TestClient, data_dir: Path) -> None:
    first = upload(client, "sales", data_dir / "sales.csv")
    upload(client, "sales", data_dir / "sales.csv")

    assert first["rows_upserted"] == 4
    assert client.get("/records/sales", headers=HEADERS).json()["total"] == 4


def test_ingest_saves_good_rows_and_reports_bad_ones(client: TestClient, tmp_path: Path) -> None:
    csv = tmp_path / "upload.csv"
    csv.write_text("date,channel,value\n2026-01-01,email,100\n2026-01-01,tv,5\n", encoding="utf-8")

    body = upload(client, "sales", csv)

    assert body["rows_received"] == 2
    assert body["rows_upserted"] == 1
    assert isinstance(body["rejected"], list)
    assert body["rejected"][0]["line_number"] == 3


def test_channels_lists_all_four(loaded: TestClient) -> None:
    codes = [c["code"] for c in loaded.get("/channels", headers=HEADERS).json()]
    assert codes == ["display", "email", "paid_search", "paid_social"]


def test_metrics_match_hand_calculations(loaded: TestClient) -> None:
    body = loaded.get("/metrics?start=2026-01-01&end=2026-02-28", headers=HEADERS).json()

    jan, feb = body["months"]
    assert jan["month"] == "2026-01-01"
    assert jan["revenue"] == 1300.0
    assert jan["roas"] == pytest.approx(1300 / 350)
    assert feb["roas"] == pytest.approx(4.5)
    assert feb["revenue_change"] == pytest.approx(50 / 1300)


def test_metrics_zero_spend_gives_null_roas(loaded: TestClient) -> None:
    query = "start=2026-02-01&end=2026-02-28&channel=display"
    (feb,) = loaded.get(f"/metrics?{query}", headers=HEADERS).json()["months"]
    assert feb["roas"] is None  # JSON null, the API's version of "n/a"


def test_records_are_paginated(loaded: TestClient) -> None:
    page1 = loaded.get("/records/sales?limit=3&offset=0", headers=HEADERS).json()
    page2 = loaded.get("/records/sales?limit=3&offset=3", headers=HEADERS).json()

    assert page1["total"] == page2["total"] == 4
    assert len(page1["items"]) == 3
    assert len(page2["items"]) == 1
    # Sorted by date, then channel, so no row appears on two pages
    assert [r["channel"] for r in page1["items"]] == ["display", "paid_search", "display"]
