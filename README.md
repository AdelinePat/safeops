# SAFE OPS: VAmPI takeover

[![SAST & CA](https://github.com/AdelinePat/safeops/actions/workflows/_ci-scan-static.yml/badge.svg?event=push)](https://github.com/AdelinePat/safeops/actions/workflows/_ci-scan-static.yml) [![SBOM](https://github.com/AdelinePat/safeops/actions/workflows/_cd-sbom.yml/badge.svg?event=push)](https://github.com/AdelinePat/safeops/actions/workflows/_cd-sbom.yml) [![Mirror Personal > School](https://github.com/AdelinePat/safeops/actions/workflows/mirror.yml/badge.svg?event=push)](https://github.com/AdelinePat/safeops/actions/workflows/mirror.yml)


Student DevSecOps project. We take [VAmPI](https://github.com/erev0s/VAmPI), a deliberately vulnerable REST API (OWASP API Top 10), at commit `f16052d`, then **fix its vulnerabilities and build the CI/CD pipeline that keeps it secure**.

VAmPI is not our application: credit for the original goes to its authors. The upstream `vulnerable=1|0` switch was removed here, the application only runs the hardened code paths.

> **Status:** vulnerabilities fixed (see [SECURITY_AUDIT.md](docs/security/SECURITY_AUDIT.md)), CI in place, CD not implemented yet.
>
> **Repositories:** this GitHub repository is the source of truth. The school repository is a mirror with CI deliberately disabled, see [PIPELINE.md](docs/security/PIPELINE.md#d4-opt-in-switch-nothing-runs-on-the-school-mirror).

## 1. What the application does

A user registers, logs in to receive a JWT, then posts books (title + private secret). Only the owner can read a book's secret. Admins can list and delete users.

| Layer        | Technology                                                               |
| ------------ | ------------------------------------------------------------------------ |
| Language     | Python (Alpine image)                                                    |
| Framework    | Connexion 3 (ASGI) on Flask, served by uvicorn                           |
| API contract | OpenAPI 3 (`openapi_specs/openapi3.yml`), Swagger UI in development only |
| Data         | Flask-SQLAlchemy, SQLite file                                            |
| Auth         | JWT (PyJWT)                                                              |
| Packaging    | Dockerfile + Docker Compose (production and development services)        |

Exact versions: `requirements.txt` and `Dockerfile`. Internals: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## 2. Endpoints

| Action | Path                            | Details                                              | Access        |
| ------ | ------------------------------- | ---------------------------------------------------- | ------------- |
| GET    | `/`                             | VAmPI home                                           | Public        |
| GET    | `/me`                           | Logged-in user                                       | Token         |
| GET    | `/users/v1`                     | All users, basic information                         | Admin         |
| GET    | `/users/v1/_debug`              | Username, email and admin flag of all users          | Admin         |
| POST   | `/users/v1/register`            | Register a user                                      | Public        |
| POST   | `/users/v1/login`               | Log in, returns a JWT                                | Public        |
| GET    | `/users/v1/{username}`          | Your own user (any user for admins, 404 otherwise)   | Token / Admin |
| DELETE | `/users/v1/{username}`          | Delete a user                                        | Admin         |
| PUT    | `/users/v1/{username}/email`    | Update your own email (404 for any other account)    | Token         |
| PUT    | `/users/v1/{username}/password` | Update your own password (404 for any other account) | Token         |
| GET    | `/books/v1`                     | Your books (all books for admins)                    | Token         |
| POST   | `/books/v1`                     | Add a book                                           | Token         |
| GET    | `/books/v1/{book}`              | One of your books, with its secret                   | Token         |

- **Token:** valid JWT in `Authorization: Bearer <token>`. Missing, invalid or expired: 401. Non-admin on an admin route: 403.
- **Errors:** always `{"status": "fail", "message": "..."}`. Validation errors name the field, never echo the value.
- **Rate limit:** `register`, `login` and `update_password`, 5 requests per minute per IP, then 429.

## 3. Quick start

Requirements: Docker with the Compose plugin.

### 3.1 Configure

```bash
cp .env.example .env
openssl rand -hex 32        # SECRET_KEY (32+ characters)
openssl rand -base64 18     # ADMIN_PASSWORD (12+ characters)
```

```
SECRET_KEY=your_generated_secret_key
ADMIN_USERNAME=admin
ADMIN_PASSWORD=your_admin_password
DEMO_PASSWORD=your_demo_password
ENVIRONMENT=production
SERVER_IP=127.0.0.1
```

Compose refuses to start without `SECRET_KEY` and `ADMIN_PASSWORD`, and the app refuses values that are too short. **Never commit `.env`.**

#### Environment variables

| Variable             | Default (image) | Role                                                                                                                             |
| -------------------- | --------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| `SECRET_KEY`         | none (required) | Signs the JWTs. At least 32 characters.                                                                                          |
| `ADMIN_USERNAME`     | `admin`         | Admin account created at startup if missing.                                                                                     |
| `ADMIN_PASSWORD`     | none (required) | Its password, at least 12 characters. Changing it later does not update an existing account.                                     |
| `DEMO_PASSWORD`      | empty           | Development only: password of demo accounts `name1` and `name2`. Empty means no demo accounts; otherwise at least 12 characters. |
| `ENVIRONMENT`        | `production`    | `development` (set by Compose for `vampi-dev`) enables `/createdb`, demo accounts and Swagger UI. Anything else is production.   |
| `SERVER_IP`          | `0.0.0.0`       | In the image: listen address. In `.env`: host address Compose publishes ports on (`127.0.0.1` by default).                       |
| `tokentimetolive`    | `60`            | JWT lifetime in seconds (`300` in development).                                                                                  |
| `RATE_LIMIT_ENABLED` | `true`          | Only an explicit `false` or `0` turns the limiter off. For local tests only, never for a real deployment.                        |

### 3.2 Run

| Mode        | Command                                     | URL                   | Notes                                                                     |
| ----------- | ------------------------------------------- | --------------------- | ------------------------------------------------------------------------- |
| Production  | `docker compose up -d --build vampi-secure` | http://127.0.0.1:5001 | Swagger UI hidden, non-root user, tokens valid 60 s                       |
| Development | `docker compose up -d --build vampi-dev`    | http://127.0.0.1:5003 | Source mounted with auto-reload, tokens valid 300 s, Swagger UI on `/ui/` |
| Both        | `docker compose up -d --build`              |                       |                                                                           |

Stop with `docker compose down` (add `-v` to delete the database volumes).

### 3.3 First steps

```bash
curl -X POST http://127.0.0.1:5001/users/v1/login \
     -H 'Content-Type: application/json' \
     -d '{"username": "admin", "password": "your_admin_password"}'
```

Send the returned `auth_token` as `Authorization: Bearer <token>`.

### 3.4 Database

| Topic          | Behaviour                                                                                                               |
| -------------- | ----------------------------------------------------------------------------------------------------------------------- |
| Creation       | At every start, missing tables and the accounts from `.env` are created. Existing data and accounts are never touched.  |
| Storage        | SQLite in the `sqlite-db-prod` / `sqlite-db-dev` volumes. Excluded from Git and from the image.                         |
| Reset          | Development: `curl http://127.0.0.1:5003/createdb`. Production (404 there): `docker compose down -v`, then start again. |
| Admin password | Changing `ADMIN_PASSWORD` does not update an existing admin: use `PUT /users/v1/admin/password`, or reset the database. |
| Schema changes | The app never alters existing tables: recreate the volumes with `docker compose down -v`.                               |

### 3.5 Tests

```bash
docker compose up --build tests                       # integration (set RATE_LIMIT_ENABLED=false in .env first)
docker build -t vampi:ci . && python3 -m unittest discover -s tests/image -v   # image
```

Details, and the rate-limit test that runs apart: [tests/README.md](tests/README.md).

## 4. Security

Pre-commit hooks, CI scans, tests and the threshold strategy: [SECURITY.md](SECURITY.md). Findings, fixes and accepted risks: [SECURITY_AUDIT.md](docs/security/SECURITY_AUDIT.md).

## 5. Automation

```mermaid
flowchart LR
    pr["Pull request / push to main"] --> static["Static scans<br/>secrets, SAST, SCA, Dockerfile"]
    pr --> build["Build image once"]
    build --> checks["Image scan, image tests,<br/>integration tests, DAST"]
    static --> reports["Reports + metrics<br/>(run summary, artifacts, Security tab)"]
    checks --> reports
```

Coarse view only. Jobs, triggers, decisions and required checks: [PIPELINE.md](docs/security/PIPELINE.md). CD (publish, SBOM, signature, provenance) is not implemented yet.

## 6. Documentation map

| File                                                 | Content                                                 |
| ---------------------------------------------------- | ------------------------------------------------------- |
| [README.md](README.md)                               | What the project is, how to run it                      |
| [SECURITY.md](SECURITY.md)                           | Security mechanisms, threshold strategy                 |
| [SECURITY_AUDIT.md](docs/security/SECURITY_AUDIT.md) | Findings, remediations, accepted risks, false positives |
| [PIPELINE.md](docs/security/PIPELINE.md)             | CI jobs, triggers, reports, design decisions            |
| [SCANS.md](docs/security/SCANS.md)                   | Running the scans locally                               |
| [ARCHITECTURE.md](docs/ARCHITECTURE.md)              | Components and data flow                                |
| [tests/README.md](tests/README.md)                   | Integration and image tests                             |
| [CONTRIBUTING.md](CONTRIBUTING.md)                   | Workflow, hooks setup, branch protection                |
