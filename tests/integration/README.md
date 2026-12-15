# Integration tests

Black-box regression tests for the security fixes listed in [SECURITY_AUDIT.md](../../docs/SECURITY_AUDIT.md). They talk to a running `vampi-secure` container over HTTP and never import the application code. Each test name carries its ID from [SECURITY_TESTING_TODO.md](../../docs/SECURITY_TESTING_TODO.md) (section 3), and its comment carries the finding number.

## Run locally

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
tests/integration/run.sh
```

`run.sh` builds `vampi:ci`, starts it as the container `vampi-it` (standalone `docker-compose.it.yaml`) on `127.0.0.1:5011` with fresh random secrets and its own database volume, runs the tests, then removes the container and the volume. It never uses your `.env`, your `vampi-secure` container or your database.

| Variable     | Default   | Role                                                    |
| ------------ | --------- | ------------------------------------------------------- |
| `SKIP_BUILD` | `0`       | `1` reuses the existing `vampi:ci` image                |
| `IT_PORT`    | `5011`    | Host port of the test container                         |
| `PYTHON`     | `python3` | Python that has `requirements-dev.txt` installed        |

Extra arguments go to pytest: `tests/integration/run.sh -k books -v`.

The script runs pytest twice:

1. the whole suite with the rate limiter off (`RATE_LIMIT_ENABLED=false`), because it logs in far more than the limit allows;
2. the tests marked `ratelimit` (IT-13) alone, on a recreated container with the limiter on.

To run against an app you started yourself, set `APP_URL`, `ADMIN_USERNAME`, `ADMIN_PASSWORD` and `SECRET_KEY` to its values and call `pytest tests/integration -m "not ratelimit"`. Tests that need a missing value are skipped, not failed.

## Files

| File               | Covers                                                                                     |
| ------------------ | ------------------------------------------------------------------------------------------ |
| `test_auth.py`     | IT-01, IT-03, IT-17: tokens on every protected route, forged and expired tokens, login enumeration |
| `test_users.py`    | IT-02, IT-04, IT-05, IT-07, IT-08, IT-10, IT-16: accounts, password policy, admin routes, SQL injection, ReDoS |
| `test_books.py`    | IT-06: book ownership, per-user titles, input limits                                       |
| `test_exposure.py` | IT-09, IT-11 to IT-15: hidden docs and `/createdb`, error format, security headers, rate limit |
| `test_image.py`    | IC-01 to IC-03: non-root user, files kept out of the image, healthcheck, no pip           |
| `conftest.py`      | Fixtures: `api` client, `new_user` factory, `admin_token`, `secret_key`                    |
| `helpers.py`       | HTTP client and the error format check shared by the tests                                  |

## Open findings: `xfail`

A test for a finding that is still open is marked `xfail`, and `pytest.ini` sets `xfail_strict = true`. While the finding is open, the test fails as expected and the run stays green. The day the fix is merged, the test passes, pytest reports `XPASS(strict)` and the run turns red: remove the mark in that PR.

Today on `main`: IT-13 (#13, rate limiting) and IT-14/IT-15 (#34 to #36, security headers) are `xfail`. PR #23 fixes all of them, so it must remove these marks (checked: against PR #23's code they all pass).

## Not covered

IT-18 (#17, token revocation) needs a logout, which does not exist: #17 is an accepted risk. The findings listed in section 3 of SECURITY_TESTING_TODO.md as "cannot be covered" stay with the scanners and the code review.
