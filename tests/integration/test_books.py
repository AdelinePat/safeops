"""Books: IT-06 (findings #8, #38, #42)."""
from helpers import assert_fail_body, unique


def add_book(api, user, title, secret="top-secret"):
    return api.post("/books/v1", token=user.token, json={"book_title": title, "secret": secret})


# IT-06: user A cannot read the secret of a book owned by user B (#8)
def test_it06_user_cannot_read_another_users_book_secret(api, new_user):
    alice, bob = new_user(), new_user()
    title = unique("book")
    assert add_book(api, alice, title, "alice-secret").status_code == 200

    resp = api.get(f"/books/v1/{title}", token=bob.token)
    assert resp.status_code == 404
    assert_fail_body(resp)
    assert "alice-secret" not in resp.text

    own = api.get(f"/books/v1/{title}", token=alice.token)
    assert own.status_code == 200
    assert own.json() == {"book_title": title, "secret": "alice-secret", "owner": alice.username}


def test_book_list_shows_only_own_books(api, new_user):
    alice, bob = new_user(), new_user()
    title = unique("book")
    add_book(api, alice, title)
    resp = api.get("/books/v1", token=bob.token)
    assert resp.status_code == 200
    assert resp.json()["Books"] == []
    alice_books = api.get("/books/v1", token=alice.token).json()["Books"]
    assert alice_books == [{"book_title": title, "user": alice.username}]
    assert "top-secret" not in api.get("/books/v1", token=alice.token).text


def test_admin_sees_every_book_without_secrets(api, new_user, admin_token):
    user = new_user()
    title = unique("book")
    add_book(api, user, title, "hidden-from-list")
    resp = api.get("/books/v1", token=admin_token)
    assert resp.status_code == 200
    assert {"book_title": title, "user": user.username} in resp.json()["Books"]
    assert "hidden-from-list" not in resp.text


# #38: titles are unique per user, not across users
def test_two_users_can_use_the_same_title(api, new_user):
    alice, bob = new_user(), new_user()
    title = unique("book")
    assert add_book(api, alice, title, "a").status_code == 200
    assert add_book(api, bob, title, "b").status_code == 200
    assert api.get(f"/books/v1/{title}", token=alice.token).json()["secret"] == "a"
    assert api.get(f"/books/v1/{title}", token=bob.token).json()["secret"] == "b"


def test_same_user_cannot_add_a_title_twice(api, new_user):
    user = new_user()
    title = unique("book")
    assert add_book(api, user, title).status_code == 200
    resp = add_book(api, user, title)
    assert resp.status_code == 400
    assert_fail_body(resp)


# #42 and #12: bounded inputs
def test_book_title_too_long_is_rejected(api, new_user):
    user = new_user()
    assert add_book(api, user, "t" * 129).status_code == 400
    resp = api.get("/books/v1/" + "t" * 129, token=user.token)
    assert resp.status_code == 400
    assert_fail_body(resp)


def test_book_without_secret_is_rejected(api, new_user):
    user = new_user()
    resp = api.post("/books/v1", token=user.token, json={"book_title": unique("book")})
    assert resp.status_code == 400
    assert_fail_body(resp)
