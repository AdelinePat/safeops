"""Helpers shared by the integration tests (imported by conftest.py and the test modules)."""
import os
import uuid
from dataclasses import dataclass

import requests

APP_URL = os.environ.get("APP_URL", "http://127.0.0.1:5001").rstrip("/")
TIMEOUT = 10


class Api:
    """Thin HTTP client: base URL, timeout and bearer token in one place."""

    def __init__(self, base_url):
        self.base_url = base_url

    def request(self, method, path, token=None, **kwargs):
        headers = kwargs.pop("headers", {})
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        return requests.request(method, self.base_url + path, headers=headers, timeout=TIMEOUT, **kwargs)

    def get(self, path, **kwargs):
        return self.request("GET", path, **kwargs)

    def post(self, path, **kwargs):
        return self.request("POST", path, **kwargs)

    def put(self, path, **kwargs):
        return self.request("PUT", path, **kwargs)

    def delete(self, path, **kwargs):
        return self.request("DELETE", path, **kwargs)

    def login(self, username, password):
        """Returns the token, or None. A failed login answers 200 without a token."""
        resp = self.post("/users/v1/login", json={"username": username, "password": password})
        return resp.json().get("auth_token") if resp.status_code == 200 else None


@dataclass
class User:
    username: str
    password: str
    email: str
    token: str


def unique(prefix="it"):
    return f"{prefix}{uuid.uuid4().hex[:10]}"


def assert_fail_body(resp):
    """Every error of the API has the same shape: {"status": "fail", "message": ...} (#40)."""
    assert resp.headers.get("Content-Type", "").startswith("application/json"), resp.headers
    body = resp.json()
    assert body.get("status") == "fail", body
    assert isinstance(body.get("message"), str) and body["message"], body
    return body
