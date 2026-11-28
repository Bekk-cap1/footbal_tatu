import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db


def test_login_lockout():
    client = APIClient()
    get_user_model().objects.create_user("locked", password="Strong-test-password-981")
    for _ in range(5):
        response = client.post("/api-auth/login/", {"username": "locked", "password": "wrong"})
    assert response.status_code == 429
    assert (
        client.post(
            "/api-auth/login/", {"username": "locked", "password": "Strong-test-password-981"}
        ).status_code
        == 429
    )


def test_host_and_cors_allowlist():
    client = APIClient()
    with override_settings(
        ALLOWED_HOSTS=["localhost"], CORS_ALLOWED_ORIGINS=["http://localhost:5173"]
    ):
        assert client.get("/api/v1/health/", HTTP_HOST="attacker.invalid").status_code == 400
        response = client.get(
            "/api/v1/health/", HTTP_HOST="localhost", HTTP_ORIGIN="https://attacker.invalid"
        )
        assert "Access-Control-Allow-Origin" not in response
        response = client.get(
            "/api/v1/health/", HTTP_HOST="localhost", HTTP_ORIGIN="http://localhost:5173"
        )
        assert response["Access-Control-Allow-Origin"] == "http://localhost:5173"


def test_rate_limit():
    cache.clear()
    client = APIClient()
    for _ in range(120):
        assert client.get("/api/v1/health/", REMOTE_ADDR="192.0.2.100").status_code == 200
    assert client.get("/api/v1/health/", REMOTE_ADDR="192.0.2.100").status_code == 429
    cache.clear()


def test_malformed_performance_body(staff):
    assert staff.post("/api/v1/performances/", [], format="json").status_code == 400
    assert staff.post("/api/v1/performances/", {"match": "bad"}, format="json").status_code == 400


def test_session_login_redirect_and_csrf_write():
    client = APIClient(enforce_csrf_checks=True)
    get_user_model().objects.create_user(
        "session-editor", password="Strong-test-password-782", is_staff=True
    )
    assert client.get("/api-auth/login/").status_code == 200
    response = client.post(
        "/api-auth/login/",
        {
            "username": "session-editor",
            "password": "Strong-test-password-782",
            "csrfmiddlewaretoken": client.cookies["csrftoken"].value,
        },
    )
    assert response.status_code == 302
    assert response["Location"] == "/api/docs/"
    response = client.post(
        "/api/v1/teams/",
        {"name": "Session team"},
        HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value,
    )
    assert response.status_code == 201
