import pytest

from app.core.config import database_url


def test_postgres_url_preserves_encoded_password(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://app:x%40y@localhost/test")
    assert database_url().password == "x@y"


def test_other_drivers_are_rejected(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///test.db")
    with pytest.raises(ValueError, match="postgresql"):
        database_url()


def test_neon_pooling_and_direct_urls(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://app:x%40y@neon-pooler.example/db?sslmode=require")
    monkeypatch.setenv("DATABASE_URL_UNPOOLED", "postgresql://app:x%40y@neon.example/db?sslmode=require")
    pooled = database_url()
    assert pooled.drivername == "postgresql+psycopg"
    assert pooled.host == "neon-pooler.example"
    assert pooled.query["sslmode"] == "require"
    assert database_url(direct=True).host == "neon.example"
