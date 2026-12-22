# Tests

Regression tests for the fixes described in [SECURITY_AUDIT.md](../docs/security/SECURITY_AUDIT.md): they check the application's own rules, such as who owns what, which the scanners cannot know. What a test checks, and the number of its finding in the audit, are in the comment above it.

Two suites, both run by the [CI](../docs/security/PIPELINE.md#ci):

| Suite                                   | Folder              | Checks                                         | CI job        |
| --------------------------------------- | ------------------- | ---------------------------------------------- | ------------- |
| [Integration tests](#integration-tests) | `tests/integration` | The API's behavior, over HTTP (IT-01 to IT-17) | `integration` |
| [Image tests](#image-tests)             | `tests/image`       | The built Docker image (IC-01 to IC-04)        | `image-tests` |

## Integration tests

Black-box tests: they talk to a running `vampi-secure` container over HTTP and never import the application code.

| File                   | Content                                                                             |
| ---------------------- | ----------------------------------------------------------------------------------- |
| `test_auth.py`         | Login, missing, forged and expired tokens                                           |
| `test_users.py`        | Accounts, password policy, admin routes, SQL injection, ReDoS                       |
| `test_books.py`        | Book ownership, titles, input limits                                                |
| `test_exposure.py`     | Hidden routes, error format, security headers, rate limit                           |
| `conftest.py`          | Fixtures: HTTP API client, user factory, admin token and secret key                 |
| `helpers.py`           | HTTP client and shared response-format assertions                                   |
| `pytest.ini`           | Pytest configuration and markers (`ratelimit`)                                      |
| `requirements-dev.txt` | Python dependencies of the tests, pinned                                            |
| `Dockerfile`           | Builds the Python test runner image                                                 |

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

IT-13 runs apart, with the limiter on, against a fresh container: the limiter keeps its counters in memory, so recreating the container resets them.

```bash
RATE_LIMIT_ENABLED=true docker compose up -d --force-recreate --wait vampi-secure
RATE_LIMIT_ENABLED=true docker compose run --rm tests -m ratelimit
RATE_LIMIT_ENABLED=false docker compose up -d --force-recreate --wait vampi-secure   # back to the ordinary configuration
```

`RATE_LIMIT_ENABLED` is passed to both the application and the test containers; setting it in the shell overrides `.env` for that command.

### Expected failures

`pytest.ini` sets `xfail_strict = true`. A test for a finding that is still open is marked `xfail`; the day the finding is fixed, the test passes, the run fails, and the mark must be removed (the test and its assertions stay).

### Not covered

- The image itself: see the [image tests](#image-tests).
- Logout and token revocation, an [accepted risk](../docs/security/SECURITY_AUDIT.md#accepted-risks).
- Load and denial of service: they need a load tool (k6, hey), outside the CI.

## Image tests

Checks on the built image itself, with the docker CLI and no HTTP: the user it runs as, the files it contains, its health check, and the absence of pip.

A new kind of unwanted file must be added by hand to the `UNWANTED` list of `tests/image/test_image.py`.

### Run locally

Needs Docker only: Python runs in the container. From the project root:

```bash
docker build -t vampi:ci .
docker run --rm \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -v "$PWD/tests/image:/tests:ro" \
  docker:28-cli sh -c "apk add -q --no-cache python3 && python3 -m unittest discover -s /tests -v"
```

To check another image, add `-e APP_IMAGE=my-image:tag` after `docker run --rm`.

A missing image is an error, not a skip: a green run always means the image was checked.
