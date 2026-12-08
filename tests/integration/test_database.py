from fastapi.testclient import TestClient
from sqlalchemy import text

from ticketing.config import Settings
from ticketing.db import create_engine
from ticketing.main import create_app


async def test_engine_can_query_postgres(postgres_url: str) -> None:
    engine = create_engine(postgres_url)
    try:
        async with engine.connect() as connection:
            result = await connection.execute(text("SELECT 1"))
            assert result.scalar_one() == 1
    finally:
        await engine.dispose()


def test_readyz_is_ready_against_real_database(postgres_url: str) -> None:
    with TestClient(create_app(Settings(database_url=postgres_url))) as client:
        response = client.get("/readyz")

    assert response.status_code == 200
    assert response.json() == {"status": "ready"}
