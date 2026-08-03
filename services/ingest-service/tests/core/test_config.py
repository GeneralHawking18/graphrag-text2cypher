import pytest
from pydantic import ValidationError

from src.core.config import AppSettings, settings


def test_neo4j_password_has_no_default_so_missing_env_fails_at_boot(monkeypatch):
    monkeypatch.delenv("NEO4J_PASSWORD", raising=False)

    with pytest.raises(ValidationError):
        AppSettings(_env_file=None)


def test_settings_singleton_loads_password_from_environment():
    assert settings.NEO4J_PASSWORD


def test_mongodb_uri_is_not_declared_because_this_service_has_no_mongo_dependency():
    """`MONGODB_URI` là dead config: không dùng ở đâu trong `src/`, và
    `pyproject.toml` của ingest-service không có dependency Mongo nào."""
    assert not hasattr(settings, "MONGODB_URI")
