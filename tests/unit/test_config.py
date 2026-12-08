import pytest
from pydantic import ValidationError

from ticketing.config import Settings


def test_defaults_are_sensible() -> None:
    settings = Settings()

    assert settings.hold_ttl_seconds == 300
    assert settings.database_url.startswith("postgresql+asyncpg://")


def test_environment_variables_override_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TICKETING_HOLD_TTL_SECONDS", "60")

    assert Settings().hold_ttl_seconds == 60


def test_non_positive_hold_ttl_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TICKETING_HOLD_TTL_SECONDS", "0")

    with pytest.raises(ValidationError):
        Settings()
