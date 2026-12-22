# Tests

Regression tests for the security fixes listed in [SECURITY_AUDIT.md](../docs/security/SECURITY_AUDIT.md). Two suites, both run by the [CI](../docs/security/PIPELINE.md#ci):

| Suite                                   | Folder              | Checks                                         | CI job        |
| --------------------------------------- | ------------------- | ---------------------------------------------- | ------------- |
| [Integration tests](#integration-tests) | `tests/integration` | The API's behavior, over HTTP (IT-01 to IT-17) | `integration` |
| [Image tests](#image-tests)             | `tests/image`       | The built Docker image (IC-01 to IC-04)        | `image-tests` |

## Why tests, on top of the scanners

Each kind of check only sees a part of the application:

| Kind of problem                                                              | Seen by                         |
| ---------------------------------------------------------------------------- | ------------------------------- |
| Missing or leaky response headers, CORS, error and debug leaks               | ZAP, integration tests          |
| Injection on the parameters described in the spec (SQL, XSS, command, path)  | ZAP, integration tests (SQL)    |
| Broken authorization, mass assignment (needs two users and who owns what)    | integration tests               |
| Token lifetime and validation, rate limiting, ReDoS timing                   | integration tests               |
| Password storage and comparison, dangerous code patterns                     | Semgrep, code review            |
| Known CVEs, secrets, misconfigurations                                       | Trivy, Gitleaks, Hadolint       |
| What the built image contains and runs as                                    | image tests                     |
| Load and denial of service                                                   | nothing: needs a load tool (k6, hey) outside the CI |

Findings that no test covers:

| Finding                                                              | Checked by           |
| -------------------------------------------------------------------- | -------------------- |
| #2 debug mode, #23 action pinning, #24 bare `except`                 | Semgrep              |
| #10, #14 password storage and comparison                             | Semgrep, code review |
| #20 vulnerable dependencies                                          | Trivy                |
| #21 Compose networks, #25 base image pinning, #28 storage design     | Code review          |

## Integration tests

Black-box tests: they talk to a running `vampi-secure` container over HTTP and never import the application code. Each test carries its ID in its name (`test_it06_...`) and the finding in its comment.

| ID    | Checks                                                                                                     | Finding     | File               |
| ----- | ---------------------------------------------------------------------------------------------------------- | ----------- | ------------------ |
| IT-01 | Protected routes answer 401 without a token, with an invalid, a foreign-key or an unsigned (`alg: none`) token | #22, #4, #1 | `test_auth.py`     |
| IT-02 | Registering with `admin: true` does not create an admin user                                               | #7          | `test_users.py`    |
| IT-03 | Login gives the same error for an unknown user and a wrong password                                        | #11         | `test_auth.py`     |
| IT-04 | Password change is refused without the correct old password                                                | #15         | `test_users.py`    |
| IT-05 | User A cannot change user B's password or email                                                            | #4, #41     | `test_users.py`    |
| IT-06 | User A cannot read the secret of a book owned by user B                                                    | #8          | `test_books.py`    |
| IT-07 | A SQL injection payload in the login or the URL returns no token, no data and no 500                       | #3          | `test_users.py`    |
| IT-08 | `/users/v1/_debug` never contains `password` fields                                                        | #9          | `test_users.py`    |
| IT-09 | `/ui/` and the spec answer 404 in production                                                               | #27         | `test_exposure.py` |
| IT-10 | A username with quotes returns valid JSON                                                                  | #16         | `test_users.py`    |
| IT-11 | `/users/v1/_debug` requires authentication                                                                 | #5          | `test_exposure.py` |
| IT-12 | `/createdb` answers 404 in production, like an unknown route                                               | #6          | `test_exposure.py` |
| IT-13 | Rate limit: failed logins in a row get a 429 by the 6th attempt (runs apart, see below)                     | #13         | `test_exposure.py` |
| IT-14 | Responses carry `X-Content-Type-Options: nosniff`, also on 401 and 404                                     | #34         | `test_exposure.py` |
| IT-15 | Responses carry `Cross-Origin-Resource-Policy` and no `Server` header                                      | #35, #36    | `test_exposure.py` |
| IT-16 | A crafted email on `update_email` answers within a time limit (ReDoS)                                      | #12         | `test_users.py`    |
| IT-17 | An expired token is refused (forged with the run's `SECRET_KEY`)                                           | #29         | `test_auth.py`     |

Tests without an ID check the other fixes: password policy (#43), error format and no echo of submitted values (#40), per-user book titles (#38), URL parameter limits (#42), deleted accounts (#31, #37).

| Other file             | Purpose                                                                  |
| ---------------------- | ------------------------------------------------------------------------ |
| `Dockerfile`           | Builds the Python test runner image.                                     |
| `requirements-dev.txt` | Python dependencies of the tests, pinned.                                |
| `pytest.ini`           | Pytest configuration and markers (`ratelimit`).                          |
| `conftest.py`          | Fixtures: HTTP API client, user factory, admin token and secret key.     |
| `helpers.py`           | HTTP client and shared response-format assertions.                       |

### Run locally

The tests use the root `docker-compose.yml` and `.env`. Make sure `.env` defines at least:

```dotenv
SECRET_KEY=your-secret-key
ADMIN_PASSWORD=your-admin-password
RATE_LIMIT_ENABLED=false
```

The rate limiter is turned off for the ordinary suite because the tests log in and register far more than 5 times a minute. From the project root:

```bash
docker compose up --build tests
```

Compose starts `vampi-secure` if it is not running. The test container reaches it over the Compose network at `http://vampi-secure:5000`, with the same `.env`. Remove the stopped test container afterwards with `docker compose rm -f tests`.

### Rate-limit test (IT-13)

IT-13 runs apart, with the limiter on, against a fresh container: the limiter keeps its counters in memory, so recreating the container resets them. In CI it is the second step of the `integration` job.

```bash
RATE_LIMIT_ENABLED=true docker compose up -d --force-recreate --wait vampi-secure
RATE_LIMIT_ENABLED=true docker compose run --rm tests -m ratelimit
RATE_LIMIT_ENABLED=false docker compose up -d --force-recreate --wait vampi-secure   # back to the ordinary configuration
```

`RATE_LIMIT_ENABLED` is passed to both the application and the test containers; setting it in the shell overrides `.env` for that command.

### Expected failures

`pytest.ini` sets `xfail_strict = true`. A test for a finding that is still open is marked `xfail`; the day the finding is fixed, the test passes, the run fails, and the mark must be removed (the test and its assertions stay). No test is marked `xfail` today: every finding with a test is fixed.

### Not covered

These tests only see the API from outside. They do not inspect the image, the container user or the image contents (the runner has no access to Docker): that is the job of the [image tests](#image-tests).

IT-18, "a token stops working after logout", is not written: the API has no logout, and #17 (no token revocation) is an accepted risk.

## Image tests

Checks on the built image itself, with the docker CLI and no HTTP. Trivy and Hadolint read the `Dockerfile`; these tests check the result: what the image really contains and runs as.

| ID    | Check                                                                                                | Finding |
| ----- | ---------------------------------------------------------------------------------------------------- | ------- |
| IC-01 | The container runs as UID 10001, not root                                                            | #18     |
| IC-02 | No `.git`, `.env`, `.github`, tests, docs, `zap`, database file or scan report in `/vampi`           | #19     |
| IC-03 | The image defines a `HEALTHCHECK`                                                                    | #33     |
| IC-04 | pip is not in the image                                                                              | #26     |

A new kind of unwanted file must be added by hand to the `UNWANTED` list of `tests/image/test_image.py`.

### Run locally

The tests use the Python standard library only (`unittest`): Docker and Python 3.9 or later are enough.

```bash
docker build -t vampi:ci .
python3 -m unittest discover -s tests/image -v
```

To check another image, set `APP_IMAGE`:

```bash
APP_IMAGE=my-image:tag python3 -m unittest discover -s tests/image -v
```

A missing image is an error, not a skip: a green run always means the image was checked.
