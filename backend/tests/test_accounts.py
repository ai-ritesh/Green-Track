import pytest
from fastapi.testclient import TestClient

from app.db.session import session_factory
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def configure_lazy_database(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://test:test@localhost:1/test")
    session_factory.cache_clear()
    yield
    session_factory.cache_clear()


def test_public_signup_validates_password_without_echoing_it():
    response = client.post("/api/v1/auth/register", json={
        "display_name": "Test Citizen",
        "email": "citizen@example.test",
        "password": "too-short",
    })
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert "too-short" not in response.text


def test_cross_site_session_changes_are_rejected():
    response = client.post("/api/v1/auth/logout", headers={"Sec-Fetch-Site": "cross-site"})
    assert response.status_code == 403


def test_private_routes_require_a_session():
    for path in ("/api/v1/me", "/api/v1/citizen/disposal-events/me", "/api/v1/admin/bins",
                 "/api/v1/admin/collector-requests", "/api/v1/collector/membership"):
        response = client.get(path)
        assert response.status_code == 401
        assert response.headers["cache-control"] == "no-store"


def test_admin_signup_requires_a_workspace_and_collector_signup_requires_a_code():
    details = {"display_name": "Test User", "email": "test@example.test",
               "password": "local password example"}
    for route, field in (("admin", "workspace_name"), ("collector", "join_code")):
        response = client.post(f"/api/v1/auth/register/{route}", json=details)
        assert response.status_code == 422
        assert response.json()["message"].startswith(field)
