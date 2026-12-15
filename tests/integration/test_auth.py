"""Authentication and tokens: IT-01, IT-03, IT-17 (findings #1, #4, #11, #22, #29, #31)."""
import base64
import datetime
import json

import jwt
import pytest

from helpers import assert_fail_body, unique

# every route that declares security: bearerAuth in the spec, with a body valid for its schema
PROTECTED_ROUTES = [
    ("GET", "/me", None),
    ("GET", "/users/v1", None),
    ("GET", "/users/v1/_debug", None),
    ("GET", "/users/v1/someone", None),
    ("DELETE", "/users/v1/someone", None),
    ("PUT", "/users/v1/someone/email", {"email": "someone@example.com"}),
    ("PUT", "/users/v1/someone/password", {"old_password": "old-password-123", "password": "new-password-123"}),
    ("GET", "/books/v1", None),
    ("POST", "/books/v1", {"book_title": "title", "secret": "secret"}),
    ("GET", "/books/v1/title", None),
]

ROUTE_IDS = [f"{method} {path}" for method, path, _ in PROTECTED_ROUTES]


def make_token(key, sub, seconds=60, algorithm="HS256"):
    now = datetime.datetime.now(datetime.timezone.utc)
    payload = {"sub": sub, "iat": now, "exp": now + datetime.timedelta(seconds=seconds)}
    return jwt.encode(payload, key, algorithm=algorithm)


def b64url(data):
    return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()


# IT-01: no token, a malformed header, a token that is not a JWT -> 401 everywhere (#4, #22)
@pytest.mark.parametrize("method,path,body", PROTECTED_ROUTES, ids=ROUTE_IDS)
@pytest.mark.parametrize("auth_header", [None, "Bearer", "Bearer not-a-jwt", "Basic YWRtaW46YWRtaW4="],
                         ids=["no-header", "bearer-alone", "garbage-token", "basic-auth"])
def test_it01_protected_routes_reject_missing_or_invalid_token(api, method, path, body, auth_header):
    headers = {"Authorization": auth_header} if auth_header else {}
    resp = api.request(method, path, json=body, headers=headers)
    assert resp.status_code == 401, resp.text
    assert_fail_body(resp)


# IT-01 with forged tokens: they need the app's key to compare with a genuine signature (#1)
@pytest.mark.parametrize("method,path,body", PROTECTED_ROUTES, ids=ROUTE_IDS)
def test_it01_token_signed_with_another_key_is_rejected(api, new_user, method, path, body):
    user = new_user()
    forged = make_token("not-the-app-key-" + "x" * 32, user.username)
    resp = api.request(method, path, token=forged, json=body)
    assert resp.status_code == 401, resp.text


def test_it01_unsigned_token_alg_none_is_rejected(api, new_user):
    user = new_user()
    now = int(datetime.datetime.now(datetime.timezone.utc).timestamp())
    unsigned = f"{b64url({'alg': 'none', 'typ': 'JWT'})}.{b64url({'sub': user.username, 'iat': now, 'exp': now + 60})}."
    assert api.get("/me", token=unsigned).status_code == 401


def test_it01_genuine_token_is_accepted(api, new_user, secret_key):
    # control test: a token signed like the app's own is accepted, so the 401s above come from the signature
    user = new_user()
    resp = api.get("/me", token=make_token(secret_key, user.username))
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"]["username"] == user.username


# IT-17: an expired token is refused (#29)
def test_it17_expired_token_is_rejected(api, new_user, secret_key):
    user = new_user()
    expired = make_token(secret_key, user.username, seconds=-10)
    resp = api.get("/me", token=expired)
    assert resp.status_code == 401, resp.text
    assert_fail_body(resp)


def test_token_lifetime_is_bounded(api, new_user, secret_key):
    # #29: the token the app issues must not outlive the configured TTL (60 s in production, never 3600)
    user = new_user()
    claims = jwt.decode(user.token, secret_key, algorithms=["HS256"])
    assert claims["exp"] - claims["iat"] <= 300


# #31: a validly signed token for an account that does not exist answers 401, never 500
def test_valid_token_of_unknown_account_is_rejected(api, secret_key):
    resp = api.get("/me", token=make_token(secret_key, unique("ghost")))
    assert resp.status_code == 401, resp.text
    assert_fail_body(resp)


# IT-03: login gives the same answer for an unknown user and a wrong password (#11)
def test_it03_login_does_not_reveal_whether_the_user_exists(api, new_user):
    user = new_user()
    wrong_password = api.post("/users/v1/login", json={"username": user.username, "password": "wrong-password-123"})
    unknown_user = api.post("/users/v1/login", json={"username": unique("nobody"), "password": "wrong-password-123"})
    assert wrong_password.status_code == unknown_user.status_code
    assert wrong_password.json() == unknown_user.json()
    assert "auth_token" not in wrong_password.json()


def test_login_with_the_right_password_returns_a_token(api, new_user, secret_key):
    user = new_user()
    resp = api.post("/users/v1/login", json={"username": user.username, "password": user.password})
    assert resp.status_code == 200
    assert resp.json()["status"] == "success"
    assert jwt.decode(resp.json()["auth_token"], secret_key, algorithms=["HS256"])["sub"] == user.username
