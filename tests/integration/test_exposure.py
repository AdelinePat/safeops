"""What the API exposes to anyone: IT-09, IT-11, IT-12, IT-13, IT-14, IT-15
(findings #2, #5, #6, #13, #27, #34, #35, #36, #40). The target is the production service."""
import pytest

from helpers import assert_fail_body, unique

# one response of each kind: success, 401 built by Connexion, 404 for an unknown route
HEADER_PROBES = [("GET", "/", 200), ("GET", "/me", 401), ("GET", "/no-such-route", 404)]
PROBE_IDS = [f"{code}" for _, _, code in HEADER_PROBES]

HEADERS_REGRESSION = ("#34 to #36 open on main: PR #21 dropped the security headers middleware, "
                      "PR #23 restores it. Remove this mark when it is merged.")


def test_home_is_public_and_valid_json(api):
    resp = api.get("/")
    assert resp.status_code == 200
    assert resp.json()["message"] == "VAmPI the Vulnerable API"
    assert "vulnerable" not in resp.json()  # the upstream vulnerable switch is gone


# IT-09: Swagger UI and the raw spec are not served in production (#27)
@pytest.mark.parametrize("path", ["/ui/", "/openapi.json", "/openapi.yaml"])
def test_it09_api_docs_are_hidden_in_production(api, path):
    resp = api.get(path)
    assert resp.status_code == 404
    assert_fail_body(resp)


# IT-12: /createdb does not exist in production, and answers like any unknown route (#6)
def test_it12_createdb_is_not_available_in_production(api):
    resp = api.get("/createdb")
    unknown = api.get("/" + unique("route"))
    assert resp.status_code == unknown.status_code == 404
    assert resp.json() == unknown.json()


# IT-11: the debug listing needs a token (#5); the admin part is in test_users.py
def test_it11_debug_endpoint_requires_authentication(api):
    resp = api.get("/users/v1/_debug")
    assert resp.status_code == 401
    assert "users" not in resp.json()


# #40 and #2: unknown routes and wrong methods use the app's error format, with no stack trace
@pytest.mark.parametrize("method,path,status", [("GET", "/no-such-route", 404), ("DELETE", "/", 405),
                                                ("PATCH", "/users/v1/login", 405)])
def test_errors_use_the_app_format(api, method, path, status):
    resp = api.request(method, path)
    assert resp.status_code == status
    assert_fail_body(resp)
    assert "Traceback" not in resp.text


def test_malformed_json_body_gives_a_clean_400(api):
    resp = api.post("/users/v1/login", data="{not json", headers={"Content-Type": "application/json"})
    assert resp.status_code == 400
    assert_fail_body(resp)
    assert "Traceback" not in resp.text


# IT-14: X-Content-Type-Options on every response, errors included (#34)
@pytest.mark.xfail(reason=HEADERS_REGRESSION)
@pytest.mark.parametrize("method,path,status", HEADER_PROBES, ids=PROBE_IDS)
def test_it14_nosniff_header_on_every_response(api, method, path, status):
    resp = api.request(method, path)
    assert resp.status_code == status
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"


# IT-15: Cross-Origin-Resource-Policy on every response (#36)
@pytest.mark.xfail(reason=HEADERS_REGRESSION)
@pytest.mark.parametrize("method,path,status", HEADER_PROBES, ids=PROBE_IDS)
def test_it15_corp_header_on_every_response(api, method, path, status):
    resp = api.request(method, path)
    assert resp.status_code == status
    assert resp.headers.get("Cross-Origin-Resource-Policy") == "same-origin"


# IT-15: no Server header, so no server name or version (#35)
@pytest.mark.xfail(reason=HEADERS_REGRESSION)
@pytest.mark.parametrize("method,path,status", HEADER_PROBES, ids=PROBE_IDS)
def test_it15_no_server_header(api, method, path, status):
    resp = api.request(method, path)
    assert resp.status_code == status
    assert "Server" not in resp.headers


def test_no_version_leak_in_headers(api):
    # whatever happens to the Server header, it must never carry a version (#35)
    for value in api.get("/").headers.values():
        assert "Werkzeug" not in value and "Python/" not in value


# IT-13: many failed logins in a row end with a 429 in the app format (#13)
# Needs the limiter on: run alone against a fresh container (`pytest -m ratelimit`, run.sh does it).
@pytest.mark.ratelimit
@pytest.mark.xfail(reason="#13 open on main: rate limiting comes with PR #23. Remove this mark when it is merged.")
def test_it13_login_is_rate_limited(api):
    payload = {"username": unique("brute"), "password": "wrong-password-123"}
    statuses = []
    for _ in range(10):
        resp = api.post("/users/v1/login", json=payload)
        statuses.append(resp.status_code)
        if resp.status_code == 429:
            assert_fail_body(resp)
            break
    assert 429 in statuses, f"no 429 after {len(statuses)} failed logins: {statuses}"
    assert statuses.index(429) <= 5, statuses
