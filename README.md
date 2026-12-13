# SAFE OPS – VAmPI takeover

DevSecOps pipeline project around [VAmPI](https://github.com/erev0s/VAmPI)  
(baseline commit `f16052d`).

> **Status:** Remediation phase. The application code is versioned in this  
> repository and the main findings are fixed. The full list of findings and  
> fixes is in [`docs/SECURITY_AUDIT.md`](docs/SECURITY_AUDIT.md).

## 1. Overview

VAmPI is a deliberately vulnerable REST API (OWASP API Top 10) built with  
Flask. The upstream project has a global switch (`vulnerable=1|0`); it was  
removed here: the application only runs the hardened code paths.

Functional flow: a user registers, logs in to receive a JWT, then posts  
books (title + private secret). Only the owner can read a book's secret.

## 2. Tech stack

| Layer          | Technology                                                                                                      | Source                        |
| -------------- | --------------------------------------------------------------------------------------------------------------- | ----------------------------- |
| Language       | Python 3.12.16 (Alpine image)                                                                                   | Dockerfile                    |
| Framework      | Flask 3.1.3 + Connexion 3.4.0, served by uvicorn (ASGI)                                                         | requirements.txt              |
| Validation     | jsonschema 4.26.0 (request bodies)                                                                              | requirements.txt              |
| API contract   | OpenAPI 3 (`openapi_specs/openapi3.yml`), Swagger UI on `/ui/` (dev only)                                       | config.py                     |
| ORM / DB       | Flask-SQLAlchemy 3.1.1 / SQLAlchemy 2.0.59, SQLite file `database/database.db`                                  | config.py                     |
| Auth           | JWT via PyJWT 2.15.1                                                                                            | requirements.txt              |
| Runtime config | env vars `SECRET_KEY`, `ENVIRONMENT`, `SERVER_IP`, `tokentimetolive`, loaded from `.env` by python-dotenv 1.2.4 | config.py, app.py, Dockerfile |
| Packaging      | Single-stage Dockerfile, Docker Compose (production + development services, one network each)                   | repo root                     |

## 3. Components

| Component              | Role                                                                                                                                             |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| `app.py`               | Entrypoint. Reads `SERVER_IP` and starts uvicorn on port 5000 (no interactive debugger exists under ASGI)                                        |
| `config.py`            | Builds the Connexion app, DB connection, `SECRET_KEY` (required, 32+ characters), error handler, loads the OpenAPI spec                          |
| `openapi_specs/`       | API definition, routes are generated from it                                                                                                     |
| `api_views/`           | Route handlers: `main.py` (home, `/createdb`), `users.py` (auth, users, JWT check), `books.py` (books), `json_schemas.py` (request body schemas) |
| `models/`              | SQLAlchemy models: `user_model.py` (User, password hashing, JWT encode/decode, seed users), `books_model.py` (Book, one user has many books)     |
| `database/database.db` | SQLite store for users and books, kept in a Docker volume                                                                                        |
| `Dockerfile`           | Single-stage build on `python:3.12.16-alpine`, pip removed after install, runs as a non-root user (UID 10001)                                    |
| `docker-compose.yaml`  | `vampi-secure` (:5001, production) and `vampi-dev` (:5003, development)                                                                          |

## 4. Endpoints

| **Action** | **Path**                        | **Details**                                        |
| ---------- | ------------------------------- | -------------------------------------------------- |
| GET        | `/createdb`                     | Creates and populates the database with dummy data |
| GET        | `/`                             | VAmPI home                                         |
| GET        | `/me`                           | Displays the user that is logged in                |
| GET        | `/users/v1`                     | Displays all users with basic information          |
| GET        | `/users/v1/\_debug`             | Displays all details for all users                 |
| POST       | `/users/v1/register`            | Register new user                                  |
| POST       | `/users/v1/login`               | Login to VAmPI                                     |
| GET        | `/users/v1/{username}`          | Displays user by username                          |
| DELETE     | `/users/v1/{username}`          | Deletes user by username (Only Admins)             |
| PUT        | `/users/v1/{username}/email`    | Update a single users email                        |
| PUT        | `/users/v1/{username}/password` | Update users password                              |
| GET        | `/books/v1`                     | Retrieves all books                                |
| POST       | `/books/v1`                     | Add new book                                       |
| GET        | `/books/v1/{book}`              | Retrieves book by title along with secret          |

## 5. Data flow

```
Client ──HTTP :5000──▶ Connexion (routes vs OpenAPI)
                          │
                          ▼
                     Flask handlers (jsonschema body check, token_validator)
                          │
                          ▼
                     SQLAlchemy ──▶ SQLite file

register → login (JWT HS256 signed with SECRET_KEY) → Bearer token on later calls
→ POST /books/v1 → book + secret stored, linked to the user
```

Handlers validate the request body themselves with `jsonschema`, and read the  
JWT from the `Authorization: Bearer` header through `token_validator`. Tokens  
live 60 s by default (`tokentimetolive`), 300 s in the development service.

Configuration enters at runtime through environment variables (`SECRET_KEY`,  
`ENVIRONMENT`, `SERVER_IP`, `tokentimetolive`): the Dockerfile sets defaults,  
Compose overrides them.

## 6. Trust boundaries

- Client → API: all input untrusted.
- API → SQLite: trusted, unprotected.
- Environment → runtime: `SECRET_KEY`, `ENVIRONMENT`, `SERVER_IP` and `tokentimetolive` are read when the app starts; whoever controls the environment can forge tokens or expose Swagger UI (`ENVIRONMENT=development`).

## 7. Scope

Done: pre-commit safeguards (Gitleaks, Semgrep), remediation of the  
main findings, hardened containerization. Next: CI/CD pipelines and the open  
findings listed in [`docs/SECURITY_AUDIT.md`](docs/SECURITY_AUDIT.md).

## 8. Quick Start

Requirements: Docker with the Compose plugin (`docker compose`).

### Configure the secret

First, create your .env file by copying the example configuration:

```bash
cp .env.example .env
```

Next, generate a secure, randomly generated SECRET_KEY. It must contain at least 32 bytes of cryptographically secure randomness. Hexadecimal encoding is recommended.

You can generate one using OpenSSL:

```bash
openssl rand -hex 32
```

Finally, copy the generated value and paste it into the SECRET_KEY variable in your .env file.

Your .env file should look something like this:

```
SECRET_KEY=your_generated_secret_key
```

**Important:** Keep your SECRET_KEY secret. Never commit your .env file or share this key publicly.

### Environment variables

| Variable          | Default (image) | Role                                                                                                 |
| ----------------- | --------------- | ---------------------------------------------------------------------------------------------------- |
| `SECRET_KEY`      | none (required) | Signs the JWTs. The app refuses to start if it is missing or shorter than 32 characters.             |
| `ENVIRONMENT`     | `production`    | `development` serves Swagger UI (`/ui/`) and the spec (`/openapi.json`). Any other value hides them. |
| `SERVER_IP`       | `0.0.0.0`       | Address the server listens on (`127.0.0.1` when running `app.py` outside Docker).                    |
| `tokentimetolive` | `60`            | JWT lifetime in seconds. The development service sets it to `300`.                                   |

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

Create and seed the database once per environment:

```bash
curl http://127.0.0.1:5001/createdb   # 5003 in development
```

Swagger UI: <http://127.0.0.1:5003/ui/>. It is only served in development (`ENVIRONMENT=development`): in production, `/ui/` and `/openapi.json` return 404 so the API cannot be mapped from the outside.

Stop the containers with `docker compose down`. Add `-v` to also delete the database volumes.
