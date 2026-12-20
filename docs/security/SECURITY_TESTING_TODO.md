# Security testing TODO: DAST and integration tests

Working list for the team. It covers three things: fixing what ZAP already found, deciding when ZAP must fail the pipeline, and adding integration tests that lock the fixes listed in [SECURITY_AUDIT.md](SECURITY_AUDIT.md).

Tick a box only when the change is merged and the pipeline is green. Context: [PIPELINE.md](PIPELINE.md) (how the CI works), [SCANS.md](SCANS.md) (local commands).

## 0. What DAST can and cannot do

DAST (here OWASP ZAP) attacks the running app from outside, using the OpenAPI spec as the map. It sees what an outside client sees, as one logged-in user (`name1`).

| Topic                                                                    | ZAP? | Notes                                                         |
| ------------------------------------------------------------------------ | ---- | ------------------------------------------------------------- |
| Missing or leaky response headers (nosniff, CORP, CSP, `Server` version) | Yes  | Passive rules, always on.                                     |
| Cross-origin policy (CORP, CORS misconfiguration)                        | Yes  | Cross-origin headers and `Access-Control-Allow-Origin`.       |
| SQL injection, XSS, command injection, path traversal                    | Yes  | Active scan, but only on parameters described in the spec.    |
| Error and debug information leaks (stack traces, versions)               | Yes  | Depends on ZAP triggering the error.                          |
| Rate limiting (#13)                                                      | No   | No standard rule. Needs a test that sends many requests.      |
| ReDoS (#12)                                                              | No   | No standard rule. Needs a timing test with a crafted input.   |
| DoS and latency                                                          | No   | ZAP is not a load tool. Use a load tool (k6, hey) outside CI. |
| Broken authorization (#4, #8, #15), mass assignment (#7)                 | No   | Needs two users and knowledge of who owns what.               |
| Token lifetime or revocation (#17, #29)                                  | No   | Needs logic: log in, wait, reuse.                             |
| Password storage and hashing (#10, #14)                                  | No   | Not visible from outside. SAST and review.                    |

**Rule of thumb:** ZAP finds _configuration and injection_ problems. Integration tests find _logic_ problems. Semgrep and review find _code_ problems. We need all three.

## 1. TODO: current ZAP findings

Source: [SECURITY_AUDIT.md](SECURITY_AUDIT.md), findings #34 to #36. All are Low severity, all **Fixed** (security headers middleware and `Server` header removal, restored in PR #23 after a merge had dropped them). The remaining ZAP alerts are documented as false positives or accepted risks in section 3 of the audit.

- [ ] **Step 0: confirm the list.** Download the `zap-report` artifact of the latest run on `main` (or run ZAP locally, see [SCANS.md](SCANS.md)) and check that the report has no other alert than #34 to #36. Add any missing one to the audit.

| #   | Finding                                   | ZAP rule (verify in `zap-report.json`, field `pluginId`) | What was found                                                                        | What to do                                                                                                                                                                                                      | Done |
| --- | ----------------------------------------- | -------------------------------------------------------- | ------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---- |
| 34  | `X-Content-Type-Options: nosniff` missing | 10021                                                    | Responses lack the header, so browsers may guess the content type.                    | Add `X-Content-Type-Options: nosniff` to every response.                                                                                                                                                        | [x]  |
| 35  | `Server` header leaks versions            | 10036                                                    | Header shows server and Python versions (Werkzeug/2.2.3 Python/3.12.16 in the audit). | Stop sending the version. First check what the header says today: the app now runs under uvicorn, so the value may have changed. With uvicorn, disable it with `server_header=False` (or `--no-server-header`). | [x]  |
| 36  | `Cross-Origin-Resource-Policy` missing    | 90004                                                    | No cross-origin isolation header.                                                     | Add `Cross-Origin-Resource-Policy: same-origin`. The same ZAP rule may also ask for `Cross-Origin-Opener-Policy` and `Cross-Origin-Embedder-Policy`: add them if the report lists them.                         | [x]  |

**How #34 and #36 were fixed once, for every response:** one response hook (middleware) that sets the headers. Idea:

```python
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Cross-Origin-Resource-Policy": "same-origin",
}

def add_security_headers(response):
    for name, value in SECURITY_HEADERS.items():
        response.headers[name] = value
    return response
```

Register it on the Flask app (`after_request`) or as ASGI middleware, depending on how Connexion 3 is wired in `app.py`. A hook covers error responses (404, 401, 500) too, which a per-route fix would miss.

**For each finding, the definition of done is:**

1. Fix merged, ZAP run no longer reports it.
2. The rule is promoted to FAIL in the ZAP rules file (see section 2), so it can't come back.
3. A header test exists (see section 3, IT-14 and IT-15).
4. [SECURITY_AUDIT.md](SECURITY_AUDIT.md) status changed to Fixed and a row added to the remediations table.

## 2. TODO: what ZAP should check, and when it fails

### The problem today

ZAP runs with `-I`: warnings never fail the job. By default every ZAP rule is a warning. So the `dast` check passes whatever ZAP finds. It only proves the scan ran.

### The mechanism

ZAP reads a rules file with one line per rule: `id`, tab, action, tab, name. Actions: `FAIL`, `WARN`, `INFO`, `IGNORE`. Keep `-I` (warnings still pass), and any rule set to `FAIL` turns the job red.

```
# .zap/rules.conf       id <TAB> action <TAB> name
10021	FAIL	(X-Content-Type-Options Header Missing)
40018	FAIL	(SQL Injection)
10049	WARN	(Storable and Cacheable Content)
10010	IGNORE	(Cookie No HttpOnly Flag)   # the API sets no cookies
```

To create a starting file with every rule, run the ZAP script with `-g rules.conf`. It writes all rules as WARN. Commit the file as `.zap/rules.conf` and give it to ZAP with `-c rules.conf` (copy it next to the spec into `scan-output/`, like the spec file, so the container can read it).

**Rule for changes:** a rule goes from WARN to FAIL only in a PR where the DAST run is clean. Every IGNORE needs a written reason in a comment. A rule that appears after a ZAP upgrade stays WARN until someone reviews it.

### The policy

Rule IDs are from memory of ZAP's list: verify each one against `pluginId` in your own report before committing.

| Level                              | When                            | Rules                                                                                                                                       | Why                                                                      |
| ---------------------------------- | ------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------ |
| FAIL, as soon as the fix is merged | Section 1                       | 10021 (nosniff), 10036 (Server version), 90004 (CORP)                                                                                       | Lock the fixes.                                                          |
| FAIL, now                          | Right away, after one clean run | 40018 SQL injection, 40012 and 40014 XSS, 90020 command injection, 90019 server-side code injection, 6 path traversal, 40003 CRLF injection | High impact, normally zero findings, so no noise.                        |
| FAIL, later                        | After the header hook exists    | 10038 (CSP), 10020 (clickjacking), 10063 (Permissions-Policy), plus the other headers the hook sets                                         | The hook makes them free to satisfy. Lock the full set.                  |
| FAIL, later                        | After a review of the report    | 90022 (application error disclosure), 10023 (debug error messages), 10098 (CORS misconfiguration)                                           | May need code changes or a decided CORS policy first. Tie to #5 and #24. |
| WARN, keep                         | Informational                   | 10049 (cacheable content), 10096 (timestamp disclosure), 10109 (modern web app), and any new rule                                           | Useful to read, too noisy to block.                                      |
| IGNORE, with reason                | Does not apply                  | Cookie rules (10010, 10011, 10054) while the API sets no cookies                                                                            | Remove the IGNORE if cookies are ever added.                             |

### Other DAST tasks

- [ ] Create `.zap/rules.conf` from `-g`, commit it, pass it with `-c` in `_dast.yml` and in [SCANS.md](SCANS.md).
- [ ] Promote the "FAIL, now" rules after one clean run.
- [ ] **Check coverage.** In the report, confirm every route of `openapi_specs/openapi3.yml` was scanned. ZAP only tests what the spec describes, so routes without `security:` (#22) or missing from the spec are not tested properly.
- [ ] Add a weekly scheduled run on `main`. ZAP rules and dependencies change without any commit.
- [ ] Update [PIPELINE.md](PIPELINE.md): the "DAST does not block on findings" limitation changes once rules are FAIL.
- [ ] Later: a second scan as another user, to catch what a single identity cannot.

## 3. TODO: integration tests

### Why

Findings found by a human review (source "Human" in the audit) are marked Fixed, but no scanner checks them again. An integration test does. Each test is a regression test for one finding, and its name carries the finding number.

Open findings get a test too, marked as expected to fail. When the finding is fixed, the test starts passing, fails the build (strict mode), and tells you to remove the mark.

### Test list

Status: **todo** (should pass), **xfail** (finding still open, test written first).

The tests are in [tests/integration](../tests/README.md). Finding numbers below follow [SECURITY_AUDIT.md](SECURITY_AUDIT.md) (the header findings are #34 to #36 there).

| ID    | Test                                                                    | Finding     | Status                                                                  |
| ----- | ----------------------------------------------------------------------- | ----------- | ----------------------------------------------------------------------- |
| IT-01 | Protected routes answer 401 without a token and with an invalid token   | #22, #4, #1 | written                                                                 |
| IT-02 | Registering with `admin: true` does not create an admin user            | #7          | written                                                                 |
| IT-03 | Login gives the same error for an unknown user and a wrong password     | #11         | written                                                                 |
| IT-04 | Password change is refused without the correct old password             | #15         | written                                                                 |
| IT-05 | User A cannot change user B's password or email                         | #4, #41     | written                                                                 |
| IT-06 | User A cannot read the secret of a book owned by user B                 | #8          | written                                                                 |
| IT-07 | A SQL injection payload as username returns no data and no 500          | #3          | written                                                                 |
| IT-08 | `/users/v1/_debug` never contains `password` fields                     | #9          | written                                                                 |
| IT-09 | `/ui/` and the spec answer 404 in production                            | #27         | written                                                                 |
| IT-10 | A username with quotes returns valid JSON                               | #16         | written (fixed, passes)                                                 |
| IT-11 | `/users/v1/_debug` requires authentication                              | #5          | written (fixed, passes)                                                 |
| IT-12 | `/createdb` answers 404 in production, like an unknown route            | #6          | written (fixed, passes)                                                 |
| IT-13 | Rate limit: many failed logins in a row end with a 429                  | #13         | written, passing (fixed by PR #23); runs in its own CI step, limiter on |
| IT-14 | Responses carry `X-Content-Type-Options: nosniff` (also on 401 and 404) | #34         | written, passing (fixed by PR #23)                                      |
| IT-15 | Responses carry `Cross-Origin-Resource-Policy` and no `Server` header   | #35, #36    | written, passing (fixed by PR #23)                                      |
| IT-16 | A crafted email on `update_email` answers within a time limit (ReDoS)   | #12         | written (fixed, passes)                                                 |
| IT-17 | An expired token is refused                                             | #29         | written (forged expired token, signed with the run's `SECRET_KEY`)      |
| IT-18 | A token stops working after logout                                      | #17         | not written: no logout, #17 is an accepted risk                         |

Notes on the harder ones:

- **IT-12:** the CI and ZAP use `/createdb` to reset the database. When #6 is fixed, they need another way to reset (for example a test-only environment variable, or starting with a fresh volume).
- **IT-16:** timing tests are flaky on shared runners. Use an input long enough to make the difference huge, and a generous limit.
- **IT-17:** the DAST compose override sets a 300 s lifetime. A test needs a few seconds, so it needs its own override file.

### Image checks (no HTTP needed)

Cheap checks on the same image. All written, in `tests/image/test_image.py`, and run by their own CI job (`image-tests`), see [docs/tests/README.md](../tests/README.md#image-tests):

| ID    | Check                                                                     | Finding | How                                                                       |
| ----- | ------------------------------------------------------------------------- | ------- | ------------------------------------------------------------------------- |
| IC-01 | Container runs as UID 10001, not root                                     | #18     | `docker run --rm --entrypoint id vampi:ci -u`                             |
| IC-02 | No `.git`, `.env`, tests, docs, database file or scan report in the image | #19     | `docker run --rm --entrypoint find vampi:ci /vampi -type f`               |
| IC-03 | The image defines a `HEALTHCHECK`                                         | #33     | `docker inspect` on `.Config.Healthcheck`                                 |
| IC-04 | pip is not in the image                                                   | #26     | `docker run --rm --entrypoint python vampi:ci -m pip --version` must fail |

### Findings that integration tests cannot cover

These stay with the scanners and the code review: #1 and #2 (Semgrep), #10 and #14 (password storage and comparison, not visible from outside), #20 (Trivy), #21 (Compose networks), #23 (action pinning), #24 (bare `except`, Semgrep), #25 (Hadolint, Trivy), #28 (storage design), #30 (false positive).

### How to set up

> **Status: done, with two differences from the plan below.** pytest runs in its own container (the `tests` service of `docker-compose.yml`), not on the runner, and the image checks are in `tests/image`, run with `unittest` by a separate job. The current instructions are in [docs/tests/README.md](../tests/README.md).

**Where things live:**

```
tests/
  integration/
    conftest.py          # fixtures: base URL, user factory, auth headers
    test_auth.py         # IT-01, IT-03, IT-17, IT-18
    test_users.py        # IT-02, IT-04, IT-05, IT-07, IT-08, IT-10, IT-16
    test_books.py        # IT-06
    test_exposure.py     # IT-09, IT-11, IT-12, IT-14, IT-15, IT-13
  image/
    test_image.py        # IC-01 to IC-04
requirements-dev.txt     # pytest + HTTP client, pinned, NOT used by the image
```

Check first that the repository has no `tests/` folder already. If it does, put ours in a subfolder.

**Black-box tests, run from the runner, against the container.** No multistage Dockerfile is needed, and the Dockerfile does not change (it is single stage today, and tests never go inside it). That keeps Trivy scanning exactly what ships.

```
runner: pytest + requests  ──HTTP──►  container (image artifact from `build`)
```

**Important: keep the tests out of the image.** The Dockerfile uses `COPY . .`, so add these lines to `.dockerignore`:

```
tests/
requirements-dev.txt
.zap/
```

**Dependencies.** `requirements-dev.txt` holds `pytest` and `requests`, with exact versions (the Trivy filesystem scan reads this file too, and fails on fixable HIGH and CRITICAL findings, so pin recent versions).

**Fixtures (idea).** Each test creates its own users with unique names, so tests never depend on the seeded data or on each other:

```python
# conftest.py
import os, uuid, pytest, requests

BASE = os.environ.get("APP_URL", "http://127.0.0.1:5001")

@pytest.fixture(scope="session", autouse=True)
def reset_db():
    requests.get(f"{BASE}/createdb")          # see IT-12 for the day this changes

@pytest.fixture
def new_user():
    def make():
        name = f"u{uuid.uuid4().hex[:8]}"
        creds = {"username": name, "password": "Pass-" + uuid.uuid4().hex[:8],
                 "email": f"{name}@example.com"}
        requests.post(f"{BASE}/users/v1/register", json=creds)
        token = requests.post(f"{BASE}/users/v1/login", json=creds).json()["auth_token"]
        return creds, {"Authorization": f"Bearer {token}"}
    return make
```

```python
# test_books.py
def test_it06_user_cannot_read_other_users_book_secret(new_user):   # finding #8
    ...

# test for an open finding: strict, so it fails the day the finding is fixed
@pytest.mark.xfail(strict=True, reason="finding #13 open: no rate limiting")
def test_it13_login_is_rate_limited():
    ...
```

Adjust the endpoint paths and payloads to the real API (the spec in `openapi_specs/openapi3.yml` is the reference).

**Run locally:**

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt

export SECRET_KEY=$(openssl rand -hex 32)
docker compose -f docker-compose.yml -f .security/docker-compose.dast.yml up -d --build vampi-secure
pytest tests/integration -v
docker compose -f docker-compose.yml -f .security/docker-compose.dast.yml down -v
```

**Run in CI:** a new called workflow `_integration.yml`, with a job `needs: build`, next to `image-scan` and `dast`:

1. Checkout, generate a throwaway `SECRET_KEY`.
2. Download and load the image artifact.
3. Start Compose with `--no-build`, wait for the app (same steps as `_dast.yml`).
4. Set up Python (action pinned to a commit SHA like the others), install `requirements-dev.txt`, run `pytest tests/integration`.
5. Always: print the app logs and run `down -v`.

The startup steps are the same as in `_dast.yml`. Accept the duplication for now, and move them into a shared composite action if it gets in the way.

### Integration test tasks

- [x] Add `tests/` to `.dockerignore`, create `requirements-dev.txt` (pinned).
- [x] Write `conftest.py` and the first three tests (IT-02, IT-06, IT-07).
- [x] Add `_integration-tests.yml` and the `integration` job in `ci.yml` (`needs: build`).
- [ ] Add the checks `integration / integration` and `image-tests / image-tests` to the required checks in the `main` ruleset, after one run.
- [x] Write the rest of the "todo" tests, then the "xfail" ones.
- [x] Add image checks IC-01 to IC-04 (`tests/image`, `_image-tests.yml`, `image-tests` job in `ci.yml`).
- [x] Run IT-13 in CI (second step of the `integration` job, limiter on).
- [x] Update [SECURITY.md](../../SECURITY.md) (mechanisms 11 and 12).
- [ ] Update [PIPELINE.md](PIPELINE.md) (job graph, "what runs when", required checks, a decision for the tests).
- [ ] In [SECURITY_AUDIT.md](SECURITY_AUDIT.md), add a "Verified by" note on findings that now have a test.

## 4. Suggested order

1. Step 0 of section 1 (confirm the ZAP findings), then the headers hook and the `Server` fix.
2. `.zap/rules.conf` with the three locked rules and the "FAIL, now" injection rules.
3. Integration test skeleton, first three tests, CI job and required check.
4. Remaining "todo" tests, then "xfail" tests for open findings.
5. Later: scheduled ZAP run, second user scan, full header set, ZAP rules promoted after report review.
