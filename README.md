# SAFE OPS – VAmPI takeover

DevSecOps pipeline project around [VAmPI](https://github.com/erev0s/VAmPI)  
(baseline commit `f16052d`).

> **Status:** Remediation phase. The application code is versioned in this  
> repository and the main findings are fixed. The full list of findings and  
> fixes is in [`docs/security/SECURITY_AUDIT.md`](docs/security/SECURITY_AUDIT.md).

## 1. Overview

VAmPI is a deliberately vulnerable REST API (OWASP API Top 10) built with  
Flask. The upstream project has a global switch (`vulnerable=1|0`); it was  
removed here: the application only runs the hardened code paths.

Functional flow: a user registers, logs in to receive a JWT, then posts  
books (title + private secret). Only the owner can read a book's secret.

## 2. Tech stack

| Layer          | Technology                                                                                                                                                           | Source                                            |
| -------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------- |
| Language       | Python 3.12.16 (Alpine image)                                                                                                                                        | Dockerfile                                        |
| Framework      | Connexion 3.4.0 (ASGI) on Flask 3.1.3, served by uvicorn                                                                                                             | requirements.txt                                  |
| Validation     | jsonschema 4.26.0 (request bodies)                                                                                                                                   | requirements.txt                                  |
| API contract   | OpenAPI 3 (`openapi_specs/openapi3.yml`), Swagger UI on `/ui/` (development only)                                                                                    | config.py                                         |
| ORM / DB       | Flask-SQLAlchemy 3.1.1 / SQLAlchemy 2.0.59, SQLite file `database/database.db`                                                                                       | config.py                                         |
| Auth           | JWT via PyJWT 2.15.1                                                                                                                                                 | requirements.txt                                  |
| Runtime config | env vars `SECRET_KEY`, `ADMIN_USERNAME`, `ADMIN_PASSWORD`, `DEMO_PASSWORD`, `ENVIRONMENT`, `SERVER_IP`, `tokentimetolive`, loaded from `.env` by python-dotenv 1.2.4 | config.py, app.py, Dockerfile, docker-compose.yml |
| Packaging      | Single-stage Dockerfile, Docker Compose (production + development services)                                                                                          | repo root                                         |

## 3. Components

| Component              | Role                                                                                                                                                                                                 |
| ---------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `app.py`               | Entrypoint. Creates the missing tables and the accounts defined in the environment at startup, starts the server with uvicorn on port 5000 (`SERVER_IP`); there is no interactive debugger           |
| `config.py`            | Builds the Connexion app, DB connection, `SECRET_KEY` (required, 32+ characters), `IS_DEVELOPMENT` (only place that reads `ENVIRONMENT`), error handlers, loads the OpenAPI spec                     |
| `openapi_specs/`       | API definition, routes are generated from it; protected routes declare `security: bearerAuth`                                                                                                        |
| `api_views/`           | Route handlers: `main.py` (home, `/createdb`), `users.py` (auth, users, JWT check, `get_current_user` / `get_admin_user` helpers), `books.py` (books), `json_schemas.py` (request body schemas)      |
| `models/`              | SQLAlchemy models: `user_model.py` (User, password hashing, JWT encode/decode, `bearer_info` for Connexion, accounts created from the environment), `books_model.py` (Book, one user has many books) |
| `database/database.db` | SQLite store for users and books, kept in a Docker volume                                                                                                                                            |
| `Dockerfile`           | Single-stage build on `python:3.12.16-alpine`, pip removed after install, runs as a non-root user (UID 10001)                                                                                        |
| `docker-compose.yml`   | `vampi-secure` (:5001, production), `vampi-dev` (:5003, development) and `tests` (integration test runner, `integration` profile)                                                                    |
| `tests/`               | `integration/`: black-box security regression tests over HTTP; `image/`: checks on the built image. Never copied into the image, see [docs/tests/README.md](docs/tests/README.md)                    |

## 4. Endpoints

| **Action** | **Path**                        | **Details**                                                            | **Access**    |
| ---------- | ------------------------------- | ---------------------------------------------------------------------- | ------------- |
| GET        | `/`                             | VAmPI home                                                             | Public        |
| GET        | `/me`                           | Displays the user that is logged in                                    | Token         |
| GET        | `/users/v1`                     | Displays all users with basic information                              | Admin         |
| GET        | `/users/v1/\_debug`             | Displays username, email and admin flag of all users                   | Admin         |
| POST       | `/users/v1/register`            | Register new user                                                      | Public        |
| POST       | `/users/v1/login`               | Login to VAmPI                                                         | Public        |
| GET        | `/users/v1/{username}`          | Displays your own user (any user for admins, 404 otherwise)            | Token / Admin |
| DELETE     | `/users/v1/{username}`          | Deletes user by username                                               | Admin         |
| PUT        | `/users/v1/{username}/email`    | Updates your own email (404 for any other account, admins included)    | Token         |
| PUT        | `/users/v1/{username}/password` | Updates your own password (404 for any other account, admins included) | Token         |
| GET        | `/books/v1`                     | Retrieves your books (all books for admins)                            | Token         |
| POST       | `/books/v1`                     | Add new book                                                           | Token         |
| GET        | `/books/v1/{book}`              | Retrieves one of your books along with secret                          | Token         |

"Token" means a valid JWT in the `Authorization: Bearer` header; a missing, invalid or expired token gets a 401, and a non-admin on an admin route gets a 403.

Every error answers the same JSON shape, `{"status": "fail", "message": "..."}`, whatever its origin (validation, authentication, unknown route, server error). Validation errors name the invalid field but never echo the submitted value, so a password never comes back in a response.

`POST /users/v1/register`, `POST /users/v1/login` and `PUT /users/v1/{username}/password` are rate limited to 5 requests per minute per client IP: the 6th request gets a 429 (`RATE_LIMIT_ENABLED`, see below).

## 5. Data flow

```
Client ──HTTP :5000──▶ Connexion (routes vs OpenAPI, bearer token check)
                          │
                          ▼
                     Flask handlers (jsonschema body check, get_current_user / get_admin_user)
                          │
                          ▼
                     SQLAlchemy ──▶ SQLite file

startup → missing tables + admin account (and demo accounts in dev) created from the environment
register → login (JWT HS256 signed with SECRET_KEY) → Bearer token on later calls
→ POST /books/v1 → book + secret stored, linked to the user
```

On routes with `security: bearerAuth`, Connexion checks the JWT through  
`User.bearer_info` and answers 401 before the handler runs. Handlers then load  
the user with `get_current_user` (or `get_admin_user` on admin routes, which  
answers 403 for a non-admin), and validate the request body themselves with  
`jsonschema`. Tokens live 60 s by default (`tokentimetolive`), 300 s in the  
development service.

Configuration enters at runtime through environment variables (`SECRET_KEY`,  
`ADMIN_USERNAME`, `ADMIN_PASSWORD`, `DEMO_PASSWORD`, `ENVIRONMENT`, `SERVER_IP`,  
`tokentimetolive`): the Dockerfile sets defaults, Compose overrides them and  
passes the secrets from `.env`.

## 6. Trust boundaries

- Client → API: all input untrusted.
- API → SQLite: trusted, unprotected.
- Environment → runtime: `SECRET_KEY`, `ADMIN_USERNAME`, `ADMIN_PASSWORD`, `DEMO_PASSWORD`, `ENVIRONMENT`, `SERVER_IP` and `tokentimetolive` are read when the app starts; whoever controls the environment can forge tokens, choose the admin credentials, expose the ports beyond the host, or enable development mode (`/createdb`, Swagger UI, demo accounts).

## 7. Scope

Done: pre-commit safeguards (Gitleaks, Semgrep), remediation of every finding  
(none is left open), hardened containerization, and a CI/CD pipeline with static  
scans, image scan, image tests, DAST (ZAP) and integration tests. The accepted risks and the  
scanner false positives are listed in section 3 of  
[`docs/security/SECURITY_AUDIT.md`](docs/security/SECURITY_AUDIT.md).

## 8. Quick Start

Requirements: Docker with the Compose plugin (`docker compose`).

### Configure the secrets

First, create your .env file by copying the example configuration:

```bash
cp .env.example .env
```

Next, generate a secure, randomly generated SECRET_KEY. It must contain at least 32 bytes of cryptographically secure randomness. Hexadecimal encoding is recommended.

You can generate one using OpenSSL:

```bash
openssl rand -hex 32
```

Then choose the admin password (at least 12 characters). The admin account is created at startup with this password; you can generate one the same way:

```bash
openssl rand -base64 18
```

Optionally, set `DEMO_PASSWORD` (at least 12 characters): in development only, the demo accounts `name1` and `name2` are created with it. Leave it empty to skip them.

Your .env file should look something like this:

```
SECRET_KEY=your_generated_secret_key
ADMIN_USERNAME=admin
ADMIN_PASSWORD=your_admin_password
DEMO_PASSWORD=your_demo_password
ENVIRONMENT=production
SERVER_IP=127.0.0.1
```

Compose refuses to start if `SECRET_KEY` or `ADMIN_PASSWORD` is missing, and the app refuses to start if they are too short. `SERVER_IP` in `.env` is read by Compose to choose the host address the ports are published on (`127.0.0.1` by default, so the API is only reachable from your machine); inside the containers the app always listens on `0.0.0.0`. `ENVIRONMENT` in `.env` only applies when running `app.py` directly: the containers keep the values set by the Dockerfile and Compose.

**Important:** Keep your .env file secret. Never commit it or share these values publicly.

### Environment variables

| Variable             | Default (image) | Role                                                                                                                                                                                                                                                                                                                                                                               |
| -------------------- | --------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `SECRET_KEY`         | none (required) | Signs the JWTs. The app refuses to start if it is missing or shorter than 32 characters.                                                                                                                                                                                                                                                                                           |
| `ADMIN_USERNAME`     | `admin`         | Username of the admin account created at startup if it does not exist yet.                                                                                                                                                                                                                                                                                                         |
| `ADMIN_PASSWORD`     | none (required) | Password of that admin account. The app refuses to start if it is missing or shorter than 12 characters. Changing it later does not update an existing account.                                                                                                                                                                                                                    |
| `DEMO_PASSWORD`      | empty           | Development only: password of the demo accounts `name1` and `name2`. Empty means no demo accounts; otherwise the app refuses to start if it is shorter than 12 characters.                                                                                                                                                                                                         |
| `ENVIRONMENT`        | `production`    | Set by Compose to `development` for `vampi-dev`: enables `/createdb`, the demo accounts and the Swagger UI. Any other value is treated as production.                                                                                                                                                                                                                              |
| `SERVER_IP`          | `0.0.0.0`       | In the image: address uvicorn listens on inside the container. In `.env`: host address Compose publishes the ports on (`127.0.0.1` by default), and listen address when running `app.py` outside Docker.                                                                                                                                                                           |
| `tokentimetolive`    | `60`            | JWT lifetime in seconds. The development service sets it to `300`.                                                                                                                                                                                                                                                                                                                 |
| `RATE_LIMIT_ENABLED` | `true`          | Rate limiting of `register`, `login` and `update_password` (5 requests per minute per IP). Compose reads it from `.env` (`true` by default). Only an explicit `false` or `0` turns it off, a missing or misspelled value keeps it on. `.security/docker-compose.dast.yml` turns it off for the ZAP scan; set it to `false` in `.env` only to run tests locally, never for a real deployment. |

### Run both services

```bash
docker compose up -d --build
```

This builds the image and starts both `vampi-secure` (production) and `vampi-dev` (development). To start only one of them, add its name to the command, as shown below.

### Run in production mode

```bash
docker compose up -d --build vampi-secure
```

This starts `vampi-secure` on <http://127.0.0.1:5001>: `ENVIRONMENT=production`, Swagger UI hidden, non-root user, tokens valid 60 s. The SQLite database lives in the `sqlite-db-prod` volume and survives restarts.

### Run in development mode

```bash
docker compose up -d --build vampi-dev
```

This starts `vampi-dev` on <http://127.0.0.1:5003>. The source folder is mounted into the container and uvicorn reloads on every change (`--reload`), so no rebuild is needed while you code. Tokens are valid 300 s, and the database lives in its own `sqlite-db-dev` volume.

### First steps

The database is created at startup, with the admin account from `.env` (and the demo accounts in development). Log in to get a token:

```bash
curl -X POST http://127.0.0.1:5001/users/v1/login \
     -H 'Content-Type: application/json' \
     -d '{"username": "admin", "password": "your_admin_password"}'   # 5003 in development
```

Send the returned `auth_token` as `Authorization: Bearer <token>` on the protected routes.

In development only, `/createdb` drops every table and recreates the database with the accounts from `.env`:

```bash
curl http://127.0.0.1:5003/createdb
```

Swagger UI: <http://127.0.0.1:5003/ui/>. It is only served in development (`ENVIRONMENT=development`): in production, `/ui/` and `/openapi.json` return 404 so the API cannot be mapped from the outside.

Stop the containers with `docker compose down`. Add `-v` to also delete the database volumes.

### Database

- **Creation:** at every start, `app.py` creates the missing tables and the accounts defined in `.env` (the admin account, and in development the demo accounts). It never drops data, and an existing account is never overwritten.
- **Storage:** SQLite, in the `sqlite-db-prod` (production) and `sqlite-db-dev` (development) Docker volumes, so the data survives restarts and rebuilds. Database files are excluded from Git and from the image.
- **Reset:** in development, `curl http://127.0.0.1:5003/createdb` drops every table and recreates them with the accounts from `.env`. The route answers 404 in production; there, stop the stack with `docker compose down -v` (this deletes the volumes and all their data) and start it again.
- **Changing the admin password:** editing `ADMIN_PASSWORD` in `.env` does not change an admin account that already exists. Change it through `PUT /users/v1/admin/password` (old password required), or reset the database as above.
- **Schema changes:** `db.create_all()` does not alter an existing table. After a change of schema (for example the per-user book titles of #38), recreate the volumes with `docker compose down -v`.

### Run the tests

Integration tests (black-box, over HTTP, against `vampi-secure`). Set `RATE_LIMIT_ENABLED=false` in `.env` first:

```bash
docker compose up --build tests
```

Image tests (user, files, healthcheck and pip of the built image), with nothing to install:

```bash
docker build -t vampi:ci .
python3 -m unittest discover -s tests/image -v
```

Both run in CI on every pull request. Details, and the rate-limit test that runs apart, in [docs/tests/README.md](docs/tests/README.md).
