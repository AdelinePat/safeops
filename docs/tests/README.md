# Integration tests

Black-box regression tests for the security fixes listed in [SECURITY_AUDIT.md](../security/SECURITY_AUDIT.md).

The tests communicate with a running `vampi-secure` container over HTTP. They never import the application code.

Each test name carries its ID from [SECURITY_TESTING_TODO.md](../security/SECURITY_TESTING_TODO.md), section 3, and its comment identifies the corresponding security finding.

## Run locally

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

## Rate-limit test (IT-13)

The rate-limit test must run separately with the limiter enabled.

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

## Files

| File | Purpose |
|---|---|
| `Dockerfile` | Builds the Python integration-test runner. |
| `requirements-dev.txt` | Python dependencies required by the tests. |
| `pytest.ini` | Pytest configuration and test markers. |
| `conftest.py` | Fixtures: HTTP API client, user factory, admin token and secret key. |
| `helpers.py` | HTTP client and shared response-format assertions. |
| `test_auth.py` | IT-01, IT-03, IT-17: authentication, forged and expired tokens, login enumeration. |
| `test_users.py` | IT-02, IT-04, IT-05, IT-07, IT-08, IT-10, IT-16: accounts, password policy, admin routes, SQL injection and ReDoS. |
| `test_books.py` | IT-06: book ownership, per-user titles and input limits. |
| `test_exposure.py` | IT-09, IT-11 to IT-15: hidden documentation, `/createdb`, error responses, security headers and rate limiting. |

## Test scope

These tests verify application behavior through its HTTP API.

They do not inspect Docker images, Dockerfiles, container users, image contents or build configuration. Those concerns belong to infrastructure and image-security validation, not application integration tests.

## Expected failures

`pytest.ini` enables strict expected-failure handling with `xfail_strict = true`.

Tests should only be marked `xfail` while the corresponding finding remains unfixed. Once a fix is merged, remove the `xfail` marker while preserving the test and its assertions.

## Not covered

IT-18 (#17, token revocation) requires logout functionality, which does not currently exist; #17 is an accepted risk.

Findings listed in section 3 of `SECURITY_TESTING_TODO.md` as "cannot be covered" remain covered by security scanners and code review.
