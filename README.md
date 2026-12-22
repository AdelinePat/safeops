# SAFE OPS: VAmPI takeover

[![CI/CD](https://github.com/AdelinePat/safeops/actions/workflows/sec_cd.yml/badge.svg?branch=main)](https://github.com/AdelinePat/safeops/actions/workflows/sec_cd.yml) [![Mirror to school](https://github.com/AdelinePat/safeops/actions/workflows/mirror.yml/badge.svg?branch=main)](https://github.com/AdelinePat/safeops/actions/workflows/mirror.yml)

Student DevSecOps project. We take over [VAmPI](https://github.com/erev0s/VAmPI), a REST API that is vulnerable on purpose (OWASP API Top 10), **fix its vulnerabilities, and build the CI/CD pipeline that keeps it secure**.

| | |
| --- | --- |
| **Starting point** | VAmPI at commit `f16052d`. VAmPI is not our work: credit goes to its authors. |
| **What we changed** | The vulnerabilities are fixed, and the upstream `vulnerable=1\|0` switch is gone: only the hardened code runs. |
| **What we added** | Security scans, tests, and an automated build, signature and publication of the image. |
| **Repositories** | This one is the source of truth. The school repository is a [mirror where nothing runs](docs/security/PIPELINE.md#d4-opt-in-switch-nothing-runs-on-the-school-mirror). |

## 1. What the application does

A user registers, logs in to receive a JWT, then posts books (title + private secret). Only the owner can read a book's secret. Admins can list and delete users.

| Layer        | Technology                                                               |
| ------------ | ------------------------------------------------------------------------ |
| Language     | Python (Alpine image)                                                    |
| Framework    | Connexion 3 (ASGI) on Flask, served by uvicorn                           |
| API contract | OpenAPI 3 (`openapi_specs/openapi3.yml`), Swagger UI in development only |
| Data         | Flask-SQLAlchemy, SQLite file                                            |
| Auth         | JWT (PyJWT)                                                              |
| Packaging    | Docker image on GHCR, Docker Compose for local use                       |

Exact versions: `requirements.txt` and `Dockerfile`. Internals: [ARCHITECTURE.md](docs/ARCHITECTURE.md).

## 2. Endpoints

| Action | Path                            | Details                                              | Access           |
| ------ | ------------------------------- | ---------------------------------------------------- | ---------------- |
| GET    | `/`                             | VAmPI home                                           | Public           |
| GET    | `/createdb`                     | Reset the database (404 in production)               | Development only |
| GET    | `/me`                           | Logged-in user                                       | Token            |
| GET    | `/users/v1`                     | All users, basic information                         | Admin            |
| GET    | `/users/v1/_debug`              | Username, email and admin flag of all users          | Admin            |
| POST   | `/users/v1/register`            | Register a user                                      | Public           |
| POST   | `/users/v1/login`               | Log in, returns a JWT                                | Public           |
| GET    | `/users/v1/{username}`          | Your own user (any user for admins, 404 otherwise)   | Token / Admin    |
| DELETE | `/users/v1/{username}`          | Delete a user                                        | Admin            |
| PUT    | `/users/v1/{username}/email`    | Update your own email (404 for any other account)    | Token            |
| PUT    | `/users/v1/{username}/password` | Update your own password (404 for any other account) | Token            |
| GET    | `/books/v1`                     | Your books (all books for admins)                    | Token            |
| POST   | `/books/v1`                     | Add a book                                           | Token            |
| GET    | `/books/v1/{book}`              | One of your books, with its secret                   | Token            |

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
| `ADMIN_PASSWORD`     | none (required) | Its password, at least 12 characters.                                                                                            |
| `DEMO_PASSWORD`      | empty           | Development only: password of demo accounts `name1` and `name2`. Empty means no demo accounts; otherwise at least 12 characters. |
| `ENVIRONMENT`        | `production`    | `development` (set by Compose for `vampi-dev`) enables `/createdb`, demo accounts and Swagger UI. Anything else is production.   |
| `SERVER_IP`          | `0.0.0.0`       | In the image: listen address. In `.env`: host address Compose publishes ports on (`127.0.0.1` by default).                       |
| `tokentimetolive`    | `60`            | JWT lifetime in seconds (`300` in development).                                                                                  |
| `RATE_LIMIT_ENABLED` | `true`          | Only an explicit `false` or `0` turns the limiter off. For local tests only, never for a real deployment.                        |

### 3.2 Run

| Mode            | Command                                     | URL                   | Notes                                               |
| --------------- | ------------------------------------------- | --------------------- | --------------------------------------------------- |
| Production      | `docker compose up -d --build vampi-secure` | http://127.0.0.1:5001 | Non-root user, Swagger UI hidden                    |
| Development     | `docker compose up -d --build vampi-dev`    | http://127.0.0.1:5003 | Source mounted with auto-reload, Swagger UI on `/ui/` |
| Published image | see below                                   | http://127.0.0.1:5001 | Nothing to build, data lost when it stops           |

Always name the service: a bare `docker compose up` also starts the test runner. Stop with `docker compose down`.

To run the image published by the CD (built for `linux/amd64`):

```bash
docker run --rm --platform linux/amd64 --env-file .env -e SERVER_IP=0.0.0.0 \
     -p 127.0.0.1:5001:5000 ghcr.io/adelinepat/safeops:latest
```

You can first [check that it really comes from this repository](SECURITY.md#check-the-published-image-yourself).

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
| Reset          | Development: `curl http://127.0.0.1:5003/createdb`. Production: `docker compose down -v`, then start again.             |
| Admin password | Changing `ADMIN_PASSWORD` does not update an existing admin: use `PUT /users/v1/admin/password`, or reset the database. |
| Schema changes | The app never alters existing tables: reset the database.                                                               |

### 3.5 Tests

Integration and image tests, and how to run them: [tests/README.md](tests/README.md).

## 4. Security

| When             | What protects the project                                                            |
| ---------------- | ------------------------------------------------------------------------------------ |
| Before a commit  | Hooks: secrets, static analysis, commit format                                       |
| On a PR          | Scans of the code, dependencies, Dockerfile and image, tests, attack of the live API |
| At publication   | Image signed, with its list of components (SBOM) and proof of origin                 |

Every mechanism and what blocks: [SECURITY.md](SECURITY.md). Every vulnerability found and how it was fixed: [SECURITY_AUDIT.md](docs/security/SECURITY_AUDIT.md).

## 5. Automation

```mermaid
flowchart LR
    pr["Pull request"] --> ci["CI<br/>build once, scan, test"]
    ci --> review["Review"] --> main["Merge to main"]
    main --> ci2["Same CI"] --> cd["CD<br/>publish, sign, verify"] --> ghcr["Image on GHCR<br/>latest"]
```

Jobs, triggers and design decisions: [PIPELINE.md](docs/security/PIPELINE.md).

## 6. Documentation map

Each piece of information lives in one file; the others link to it.

| File                                                 | Content                                                        |
| ---------------------------------------------------- | -------------------------------------------------------------- |
| [README.md](README.md)                               | What the project is, routes, configuration, how to run it      |
| [SECURITY.md](SECURITY.md)                           | Security mechanisms, what blocks and why                       |
| [SECURITY_AUDIT.md](docs/security/SECURITY_AUDIT.md) | Findings, fixes, accepted risks, false positives               |
| [PIPELINE.md](docs/security/PIPELINE.md)             | CI/CD jobs, triggers, required checks, design decisions        |
| [SCANS.md](docs/security/SCANS.md)                   | Running the scans locally                                      |
| [ARCHITECTURE.md](docs/ARCHITECTURE.md)              | Components and data flow                                       |
| [tests/README.md](tests/README.md)                   | What the tests cover, and how to run them                      |
| [CONTRIBUTING.md](CONTRIBUTING.md)                   | Branches, commits, reviews, hooks setup, protection of `main`  |
