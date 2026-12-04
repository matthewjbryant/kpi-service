"""API tests that need no database: authentication, validation, and error handling."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kpi_service.api import app, get_connection, get_settings
from kpi_service.config import Settings

API_KEY = "test-key"
HEADERS = {"X-API-Key": API_KEY}
UNREACHABLE_DB = "postgresql+psycopg://kpi:kpi@localhost:1/kpi"


@pytest.fixture
def settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    monkeypatch.chdir(tmp_path)  # an empty folder, so a real .env can't interfere
    return Settings(api_key=API_KEY, database_url=UNREACHABLE_DB)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    """An API client with a known key and a fake database connection.

    None of these tests should reach the database: if one does, the fake object
    raises AttributeError and the test fails loudly.
    """

    def fake_connection() -> Iterator[object]:
        yield object()

    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_connection] = fake_connection
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_missing_api_key_is_rejected(client: TestClient) -> None:
    response = client.get("/channels")
    assert response.status_code == 401
    assert response.json() == {"detail": "Missing or invalid X-API-Key header"}


def test_wrong_api_key_is_rejected(client: TestClient) -> None:
    response = client.get("/channels", headers={"X-API-Key": "guess"})
    assert response.status_code == 401


def test_unset_api_key_disables_protected_endpoints(client: TestClient) -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(api_key=None)
    response = client.get("/channels", headers=HEADERS)
    assert response.status_code == 503


@pytest.mark.parametrize(
    "query",
    [
        "start=2026-13-01&end=2026-03-31",  # impossible date
        "start=2026-01-01",  # end missing
        "start=2026-01-01&end=2026-03-31&channel=tv",  # unknown channel
    ],
)
def test_invalid_metrics_query_is_422(client: TestClient, query: str) -> None:
    response = client.get(f"/metrics?{query}", headers=HEADERS)
    assert response.status_code == 422


def test_start_after_end_is_400(client: TestClient) -> None:
    response = client.get("/metrics?start=2026-03-01&end=2026-01-01", headers=HEADERS)
    assert response.status_code == 400
    assert response.json() == {"detail": "start must be on or before end"}


@pytest.mark.parametrize(
    "path", ["/records/refunds", "/records/sales?limit=0", "/records/sales?limit=501"]
)
def test_invalid_records_request_is_422(client: TestClient, path: str) -> None:
    assert client.get(path, headers=HEADERS).status_code == 422


def test_ingest_missing_column_is_422(client: TestClient) -> None:
    upload = {"file": ("sales.csv", b"date,channel\n2026-01-01,email\n", "text/csv")}
    response = client.post("/ingest/sales", files=upload, headers=HEADERS)
    assert response.status_code == 422
    assert "missing columns: value" in response.json()["detail"]


def test_ingest_strict_refuses_bad_rows(client: TestClient) -> None:
    csv = b"date,channel,value\n2026-01-01,email,100\n2026-01-01,email,abc\n"
    response = client.post(
        "/ingest/sales?strict=true", files={"file": ("sales.csv", csv, "text/csv")}, headers=HEADERS
    )
    assert response.status_code == 422
    assert "nothing was saved" in response.json()["detail"]


def test_ingest_non_utf8_file_is_400(client: TestClient) -> None:
    upload = {"file": ("sales.csv", b"\xff\xfe\x00bad", "text/csv")}
    response = client.post("/ingest/sales", files=upload, headers=HEADERS)
    assert response.status_code == 400


def test_database_down_gives_503(settings: Settings) -> None:
    # No fake connection this time: the real one tries to connect and fails
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        response = TestClient(app).get("/health")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}


def test_docs_list_every_endpoint(client: TestClient) -> None:
    assert client.get("/docs").status_code == 200
    paths = client.get("/openapi.json").json()["paths"]
    assert {"/health", "/channels", "/metrics", "/records/{dataset}", "/ingest/{dataset}"} <= set(
        paths
    )
