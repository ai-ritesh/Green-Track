from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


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
    for path in ("/api/v1/me", "/api/v1/citizen/disposal-events/me", "/api/v1/admin/bins"):
        response = client.get(path)
        assert response.status_code == 401
        assert response.headers["cache-control"] == "no-store"
