"""Shared fixtures for the black-box integration tests.

The tests talk to a running container over HTTP, never to the code directly.
Each test creates its own users with unique names, so tests do not depend on
the seeded data or on each other, and the database never needs a reset.

Environment (all set by the `tests` service of docker-compose.yaml):
    APP_URL          base URL of the app (default http://127.0.0.1:5001)
    ADMIN_USERNAME   admin account created at startup (default admin)
    ADMIN_PASSWORD   its password; tests that need an admin are skipped without it
    SECRET_KEY       the app's JWT key; tests that forge tokens are skipped without it
    RATE_LIMIT_ENABLED  "false" or "0" skips the tests marked ratelimit
"""
import os
import uuid

import pytest
import requests

from helpers import APP_URL, Api, User, unique


def pytest_collection_modifyitems(config, items):
    if os.environ.get("RATE_LIMIT_ENABLED", "").strip().lower() in ("false", "0"):
        skip = pytest.mark.skip(reason="rate limiter disabled on the target (RATE_LIMIT_ENABLED)")
        for item in items:
            if "ratelimit" in item.keywords:
                item.add_marker(skip)


@pytest.fixture(scope="session")
def api():
    client = Api(APP_URL)
    try:
        client.get("/")
    except requests.ConnectionError:
        pytest.exit(f"App not reachable at {APP_URL}: start it first (see docs/tests/README.md)", 2)
    return client


@pytest.fixture
def new_user(api):
    """Factory: registers a fresh user, logs in, returns a User with its token."""

    def make():
        username = unique()
        user = User(username=username, password="Pw-" + uuid.uuid4().hex[:16],
                    email=f"{username}@example.com", token="")
        resp = api.post("/users/v1/register",
                        json={"username": user.username, "password": user.password, "email": user.email})
        assert resp.status_code == 200 and resp.json()["status"] == "success", resp.text
        user.token = api.login(user.username, user.password)
        assert user.token, "login of a freshly registered user failed"
        return user

    return make


@pytest.fixture
def admin_token(api):
    password = os.environ.get("ADMIN_PASSWORD")
    if not password:
        pytest.skip("ADMIN_PASSWORD not set")
    token = api.login(os.environ.get("ADMIN_USERNAME", "admin"), password)
    assert token, "admin login failed: check ADMIN_USERNAME and ADMIN_PASSWORD"
    return token


@pytest.fixture
def secret_key():
    key = os.environ.get("SECRET_KEY")
    if not key:
        pytest.skip("SECRET_KEY not set: cannot sign tokens like the app")
    return key
