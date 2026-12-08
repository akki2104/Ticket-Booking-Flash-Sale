from fastapi.testclient import TestClient

from ticketing.config import Settings
from ticketing.main import create_app

# Port 1 is reserved and never listening, so connecting fails fast and deterministically.
UNREACHABLE_DB = "postgresql+asyncpg://nobody:nobody@127.0.0.1:1/none"


def test_healthz_is_ok_without_any_dependency() -> None:
    with TestClient(create_app(Settings(database_url=UNREACHABLE_DB))) as client:
        response = client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readyz_reports_503_when_database_is_unreachable() -> None:
    with TestClient(create_app(Settings(database_url=UNREACHABLE_DB))) as client:
        response = client.get("/readyz")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}


def test_metrics_endpoint_is_exposed() -> None:
    with TestClient(create_app(Settings(database_url=UNREACHABLE_DB))) as client:
        response = client.get("/metrics/")

    assert response.status_code == 200
    assert "python_info" in response.text
