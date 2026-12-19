# Tests

Regression tests for the security fixes listed in [SECURITY_AUDIT.md](../security/SECURITY_AUDIT.md). There are two suites, both run in CI on every pull request:

| Suite                                   | Folder              | Checks                                         | CI job        |
| --------------------------------------- | ------------------- | ---------------------------------------------- | ------------- |
| [Integration tests](#integration-tests) | `tests/integration` | The API's behavior, over HTTP (IT-01 to IT-17) | `integration` |
| [Image tests](#image-tests)             | `tests/image`       | The built Docker image (IC-01 to IC-04)        | `image-tests` |

## Integration tests

Black-box tests of the running application.

The tests communicate with a running `vampi-secure` container over HTTP. They never import the application code.

Each test name carries its ID from [SECURITY_TESTING_TODO.md](../security/SECURITY_TESTING_TODO.md), section 3, and its comment identifies the corresponding security finding.

### Run locally

Integration tests use the root `docker-compose.yml` and the project's root `.env` file.

Make sure `.env` defines the required application settings, including:

```dotenv
SECRET_KEY=your-secret-key
ADMIN_PASSWORD=your-admin-password
RATE_LIMIT_ENABLED=false
```

The rate limiter is disabled for the ordinary integration suite because tests perform many logins and registrations.

From the project root, run:

```bash
docker compose up tests
```

Compose automatically starts `vampi-secure` if it isn't already running. The tests container connects to it over the Compose network using:

```text
http://vampi-secure:5000
```

The application and test runner use the same environment configuration from `.env`.

To remove the stopped test container afterwards:

```bash
docker compose rm -f tests
```

### Rate-limit test (IT-13)

The rate-limit test must run separately with the limiter enabled, against a fresh container: the limiter keeps its counters in memory, so recreating the container resets them. In CI it is the second step of the `integration` job, after the ordinary suite.

First, start or recreate `vampi-secure` with rate limiting enabled:

```bash
RATE_LIMIT_ENABLED=true docker compose up -d --force-recreate --wait vampi-secure
```

Then run only the rate-limit test:

```bash
RATE_LIMIT_ENABLED=true docker compose run --rm tests -m ratelimit
```

To return to the ordinary integration-test configuration:

```bash
RATE_LIMIT_ENABLED=false docker compose up -d --force-recreate --wait vampi-secure
```

The `RATE_LIMIT_ENABLED` variable is passed to both the application and test containers. Changing it in the shell overrides the value in `.env` for that Compose invocation.

### Files

| File                   | Purpose                                                                                                            |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------ |
| `Dockerfile`           | Builds the Python integration-test runner.                                                                         |
| `requirements-dev.txt` | Python dependencies required by the tests.                                                                         |
| `pytest.ini`           | Pytest configuration and test markers.                                                                             |
| `conftest.py`          | Fixtures: HTTP API client, user factory, admin token and secret key.                                               |
| `helpers.py`           | HTTP client and shared response-format assertions.                                                                 |
| `test_auth.py`         | IT-01, IT-03, IT-17: authentication, forged and expired tokens, login enumeration.                                 |
| `test_users.py`        | IT-02, IT-04, IT-05, IT-07, IT-08, IT-10, IT-16: accounts, password policy, admin routes, SQL injection and ReDoS. |
| `test_books.py`        | IT-06: book ownership, per-user titles and input limits.                                                           |
| `test_exposure.py`     | IT-09, IT-11 to IT-15: hidden documentation, `/createdb`, error responses, security headers and rate limiting.     |

### Test scope

These tests verify application behavior through its HTTP API.

They do not inspect Docker images, container users or image contents: the test runner is a container without access to Docker. That is the job of the [image tests](#image-tests).

### Expected failures

`pytest.ini` enables strict expected-failure handling with `xfail_strict = true`.

Tests should only be marked `xfail` while the corresponding finding remains unfixed. Once a fix is merged, remove the `xfail` marker while preserving the test and its assertions. No test is marked `xfail` today: every finding with a test is fixed.

### Not covered

IT-18 (#17, token revocation) requires logout functionality, which does not currently exist; #17 is an accepted risk.

Findings listed in section 3 of `SECURITY_TESTING_TODO.md` as "cannot be covered" remain covered by security scanners and code review.

## Image tests

Checks on the built image itself, with the docker CLI and no HTTP. They lock the image hardening, which the integration tests cannot see and which Trivy (known CVEs and secrets) and Hadolint (Dockerfile lint) do not check.

| ID    | Check                                                                               | Finding |
| ----- | ----------------------------------------------------------------------------------- | ------- |
| IC-01 | The container runs as UID 10001, not root                                           | #18     |
| IC-02 | No `.git`, `.env`, `.github`, tests, docs, database file or scan report in `/vampi` | #19     |
| IC-03 | The image defines a `HEALTHCHECK`                                                   | #33     |
| IC-04 | pip is not in the image                                                             | #26     |

### Run locally

The tests are in `tests/image/test_image.py`. They use the Python standard library only (`unittest`), so there is nothing to install: Docker and Python 3.9 or later are enough.

```bash
docker build -t vampi:ci .
python3 -m unittest discover -s tests/image -v
```

To check another image, set `APP_IMAGE`:

```bash
APP_IMAGE=my-image:tag python3 -m unittest discover -s tests/image -v
```

A missing image is an error, not a skip: a green run always means the image was checked.

### In CI

The `image-tests` job (`.github/workflows/_image-tests.yml`, called by `ci.yml`) loads the image built by the `build` job and runs the same command. It is the same image that Trivy scans and that the integration tests and ZAP run against.
