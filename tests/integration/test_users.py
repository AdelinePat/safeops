"""Users and accounts: IT-02, IT-04, IT-05, IT-07, IT-08, IT-10, IT-16
(findings #3, #4, #5, #7, #9, #12, #15, #16, #31, #37, #39, #40, #41, #42, #43)."""
import time
from urllib.parse import quote

import pytest

from helpers import assert_fail_body, unique


def register(api, username, password, email, **extra):
    return api.post("/users/v1/register", json={"username": username, "password": password, "email": email, **extra})


# IT-02: registering with admin: true does not create an admin (#7)
def test_it02_register_cannot_grant_admin(api):
    username, password = unique(), "Pw-mass-assign-1"
    register(api, username, password, f"{username}@example.com", admin=True)
    token = api.login(username, password)
    assert token
    me = api.get("/me", token=token).json()["data"]
    assert me["admin"] is False
    assert api.get("/users/v1", token=token).status_code == 403


# #43: user-chosen passwords need at least 12 characters, on register and on change
def test_register_refuses_a_short_password(api):
    username = unique()
    resp = register(api, username, "short-pw-11", f"{username}@example.com")
    assert resp.status_code == 400
    assert_fail_body(resp)
    assert api.login(username, "short-pw-11") is None


def test_password_change_refuses_a_short_new_password(api, new_user):
    user = new_user()
    resp = api.put(f"/users/v1/{user.username}/password", token=user.token,
                   json={"old_password": user.password, "password": "short-pw-11"})
    assert resp.status_code == 400
    assert api.login(user.username, user.password)


# #40: a 400 never echoes the submitted value back (passwords included)
def test_validation_error_does_not_echo_the_password(api):
    marker = "LEAKCHECK" + "x" * 130  # too long: rejected by the schema
    resp = register(api, unique(), marker, "leak@example.com")
    assert resp.status_code == 400
    assert_fail_body(resp)
    assert "LEAKCHECK" not in resp.text


# IT-04: the password changes only with the right old password (#15)
def test_it04_password_change_needs_the_old_password(api, new_user):
    user = new_user()
    path = f"/users/v1/{user.username}/password"
    wrong = api.put(path, token=user.token, json={"old_password": "not-my-password", "password": "New-password-123"})
    assert wrong.status_code == 401
    missing = api.put(path, token=user.token, json={"password": "New-password-123"})
    assert missing.status_code == 400
    assert api.login(user.username, "New-password-123") is None
    assert api.login(user.username, user.password)


def test_password_change_with_the_old_password_works(api, new_user):
    # #39: 204 No Content carries no body
    user = new_user()
    resp = api.put(f"/users/v1/{user.username}/password", token=user.token,
                   json={"old_password": user.password, "password": "New-password-123"})
    assert resp.status_code == 204
    assert resp.content == b""
    assert api.login(user.username, "New-password-123")
    assert api.login(user.username, user.password) is None


def test_email_change_on_own_account_works(api, new_user):
    user = new_user()
    resp = api.put(f"/users/v1/{user.username}/email", token=user.token, json={"email": "changed@example.com"})
    assert resp.status_code == 204
    assert resp.content == b""
    assert api.get("/me", token=user.token).json()["data"]["email"] == "changed@example.com"


# IT-05: user A cannot change user B's password or email (#4, #41)
def test_it05_user_cannot_change_another_users_password(api, new_user):
    alice, bob = new_user(), new_user()
    resp = api.put(f"/users/v1/{bob.username}/password", token=alice.token,
                   json={"old_password": alice.password, "password": "Hijacked-pass-1"})
    assert resp.status_code == 404
    assert api.login(bob.username, bob.password)
    assert api.login(bob.username, "Hijacked-pass-1") is None
    assert api.login(alice.username, alice.password)


def test_it05_user_cannot_change_another_users_email(api, new_user):
    alice, bob = new_user(), new_user()
    resp = api.put(f"/users/v1/{bob.username}/email", token=alice.token, json={"email": "attacker@example.com"})
    assert resp.status_code == 404
    assert api.get("/me", token=bob.token).json()["data"]["email"] == bob.email
    assert api.get("/me", token=alice.token).json()["data"]["email"] == alice.email


# another user's account answers exactly like a missing one: no username enumeration
def test_user_cannot_read_another_users_account(api, new_user):
    alice, bob = new_user(), new_user()
    other = api.get(f"/users/v1/{bob.username}", token=alice.token)
    missing = api.get(f"/users/v1/{unique('nobody')}", token=alice.token)
    assert other.status_code == missing.status_code == 404
    assert other.json() == missing.json()
    own = api.get(f"/users/v1/{alice.username}", token=alice.token)
    assert own.status_code == 200
    assert own.json() == {"username": alice.username, "email": alice.email}


# IT-07: SQL injection payloads return no data and no 500 (#3)
SQLI_PAYLOADS = ["' OR '1'='1", "admin'--", "\" OR \"\"=\"", "x' UNION SELECT username, password FROM users--"]


@pytest.mark.parametrize("payload", SQLI_PAYLOADS)
def test_it07_sql_injection_in_login_gives_no_token(api, payload):
    resp = api.post("/users/v1/login", json={"username": payload, "password": "irrelevant-password"})
    assert resp.status_code == 200
    assert resp.json()["status"] == "fail"
    assert "auth_token" not in resp.json()


@pytest.mark.parametrize("payload", SQLI_PAYLOADS)
def test_it07_sql_injection_in_url_returns_not_found(api, new_user, payload):
    user = new_user()
    resp = api.get(f"/users/v1/{quote(payload, safe='')}", token=user.token)
    assert resp.status_code == 404, resp.text
    assert_fail_body(resp)


# IT-10: a username with quotes comes back as valid JSON (#16)
def test_it10_username_with_quotes_returns_valid_json(api):
    username, password = unique() + "\"q'<>\\", "Pw-quotes-1234"
    assert register(api, username, password, "quotes@example.com").json()["status"] == "success"
    token = api.login(username, password)
    assert token
    resp = api.get(f"/users/v1/{quote(username, safe='')}", token=token)
    assert resp.status_code == 200
    assert resp.json()["username"] == username
    assert api.get("/me", token=token).json()["data"]["username"] == username


# #42: URL parameters are bounded to 128 characters
def test_url_parameter_too_long_is_rejected(api, new_user):
    user = new_user()
    resp = api.get("/users/v1/" + "a" * 129, token=user.token)
    assert resp.status_code == 400
    assert_fail_body(resp)


# IT-16: a crafted email does not hang the regex (#12)
@pytest.mark.parametrize("email", ["a" * 127 + "!", "a@" + "a" * 125 + "!", "a." * 63 + "!!"])
def test_it16_crafted_email_answers_quickly(api, new_user, email):
    user = new_user()
    start = time.monotonic()
    resp = api.put(f"/users/v1/{user.username}/email", token=user.token, json={"email": email})
    elapsed = time.monotonic() - start
    assert resp.status_code == 400
    assert elapsed < 2, f"email validation took {elapsed:.2f}s"


# admin-only routes (#5, #22): 403 for a user, 200 for the admin
@pytest.mark.parametrize("path", ["/users/v1", "/users/v1/_debug"])
def test_admin_routes_are_forbidden_to_users(api, new_user, path):
    user = new_user()
    resp = api.get(path, token=user.token)
    assert resp.status_code == 403
    assert_fail_body(resp)


def test_user_cannot_delete_an_account(api, new_user):
    alice, bob = new_user(), new_user()
    assert api.delete(f"/users/v1/{bob.username}", token=alice.token).status_code == 403
    assert api.login(bob.username, bob.password)


# IT-08: /users/v1/_debug never returns passwords (#9)
def test_it08_debug_endpoint_has_no_password(api, new_user, admin_token):
    new_user()
    resp = api.get("/users/v1/_debug", token=admin_token)
    assert resp.status_code == 200
    users = resp.json()["users"]
    assert users
    for entry in users:
        assert set(entry) == {"username", "email", "admin"}, entry
    assert "pbkdf2" not in resp.text and "scrypt" not in resp.text


def test_user_list_has_no_password(api, new_user, admin_token):
    new_user()
    resp = api.get("/users/v1", token=admin_token)
    assert resp.status_code == 200
    for entry in resp.json()["users"]:
        assert set(entry) == {"username", "email"}, entry


# #31 and #37: deleting an account invalidates its token and removes its books
def test_deleted_account_token_and_books_are_gone(api, new_user, admin_token):
    user = new_user()
    title = unique("book")
    assert api.post("/books/v1", token=user.token, json={"book_title": title, "secret": "s"}).status_code == 200

    resp = api.delete(f"/users/v1/{user.username}", token=admin_token)
    assert resp.status_code == 200

    me = api.get("/me", token=user.token)
    assert me.status_code == 401
    assert_fail_body(me)
    assert api.get("/books/v1", token=user.token).status_code == 401

    books = api.get("/books/v1", token=admin_token)
    assert books.status_code == 200
    assert title not in [b["book_title"] for b in books.json()["Books"]]

    assert api.delete(f"/users/v1/{user.username}", token=admin_token).status_code == 404
