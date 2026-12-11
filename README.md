# SAFE OPS – VAmPI takeover

DevSecOps pipeline project around [VAmPI](https://github.com/erev0s/VAmPI)  
(baseline commit `f16052d`).

> **Status:** Inspection phase. The application code is intentionally not yet  
> versioned in this repository. This document maps the baseline.

## 1. Overview

VAmPI is a deliberately vulnerable REST API (OWASP API Top 10) built with  
Flask. A global switch (`vulnerable=1|0`) turns most vulnerabilities on or off.  
**It is vulnerable by default**: `app.py` reads `os.getenv('vulnerable', 1)` and  
the Dockerfile sets `ENV vulnerable=1`.

Functional flow: a user registers, logs in to receive a JWT, then posts  
books (title + private secret). Only the owner should read a book's secret.

## 2. Tech stack

| Layer          | Technology                                                                    | Source             |
| -------------- | ----------------------------------------------------------------------------- | ------------------ |
| Language       | Python 3.11 (Alpine image)                                                    | Dockerfile         |
| Framework      | Flask 2.2.2 + Connexion 2.14.2                                                | requirements.txt   |
| API contract   | OpenAPI 3 (`openapi_specs/openapi3.yml`), Swagger UI on `/ui/`                | config.py          |
| ORM / DB       | Flask-SQLAlchemy 3.0.3 / SQLAlchemy 2.0.2, SQLite file `database/database.db` | config.py          |
| Auth           | JWT via PyJWT 2.6.0                                                           | requirements.txt   |
| Runtime config | env vars `vulnerable`, `tokentimetolive`                                      | app.py, Dockerfile |
| Packaging      | Multi-stage Dockerfile, Docker Compose (2 instances)                          | repo root          |

## 3. Components

| Component              | Role                                                                                                                                             |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| `app.py`               | Entrypoint. Reads env vars, starts server on `0.0.0.0:5000` with `debug=True`                                                                    |
| `config.py`            | Builds the Connexion app, DB connection, `SECRET_KEY`, error handler, loads the OpenAPI spec                                                     |
| `openapi_specs/`       | API definition, routes are generated from it                                                                                                     |
| `api_views/`           | Route handlers: `main.py` (home, `/createdb`), `users.py` (auth, users, JWT check), `books.py` (books), `json_schemas.py` (request body schemas) |
| `models/`              | SQLAlchemy models: `user_model.py` (User, JWT encode/decode, seed users), `books_model.py` (Book, one user has many books)                       |
| `database/database.db` | SQLite store for users and books                                                                                                                 |
| `Dockerfile`           | Two-stage build on `python:3.11-alpine`                                                                                                          |
| `docker-compose.yaml`  | `vampi-secure` (:5001, `vulnerable=0`) and `vampi-vulnerable` (:5002, `vulnerable=1`)                                                            |

## 4. Endpoints

| **Action** |           **Path**            |                    **Details**                     |
| :--------: | :---------------------------: | :------------------------------------------------: |
|    GET     |           /createdb           | Creates and populates the database with dummy data |
|    GET     |               /               |                     VAmPI home                     |
|    GET     |              /me              |        Displays the user that is logged in         |
|    GET     |           /users/v1           |     Displays all users with basic information      |
|    GET     |       /users/v1/\_debug       |         Displays all details for all users         |
|    POST    |      /users/v1/register       |                 Register new user                  |
|    POST    |        /users/v1/login        |                   Login to VAmPI                   |
|    GET     |     /users/v1/{username}      |             Displays user by username              |
|   DELETE   |     /users/v1/{username}      |       Deletes user by username (Only Admins)       |
|    PUT     |  /users/v1/{username}/email   |            Update a single users email             |
|    PUT     | /users/v1/{username}/password |               Update users password                |
|    GET     |           /books/v1           |                Retrieves all books                 |
|    POST    |           /books/v1           |                    Add new book                    |
|    GET     |       /books/v1/{book}        |     Retrieves book by title along with secret      |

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
live 60 s by default (`tokentimetolive`, 3600 s in Compose).

Configuration enters at runtime through environment variables (`vulnerable`,  
`tokentimetolive`): the Dockerfile sets defaults, Compose overrides them.

## 6. Trust boundaries

- Client → API: all input untrusted.
- API → SQLite: trusted, unprotected.
- Environment → runtime: `vulnerable` and `tokentimetolive` are read when the app starts; whoever controls the environment controls the security mode.

## 7. Scope

No remediation yet. Later phases: pre-commit safeguards, containerization,  
CI/CD pipelines.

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

### Run in production mode

```bash
docker compose up -d --build
```

This starts `vampi-secure` on <http://127.0.0.1:5001>: `ENVIRONMENT=production`, debugger off, non-root user, tokens valid 60 s. The SQLite database lives in the `sqlite-db-prod` volume and survives restarts.

### Run in development mode

```bash
docker compose up --build vampi-dev
```

This starts `vampi-dev` on <http://127.0.0.1:5003>. The source folder is mounted into the container and Flask reloads on every change, so no rebuild is needed while you code. The Werkzeug debugger stays off (`--no-debugger`) because the server listens on `0.0.0.0` inside the container. Tokens are valid 300 s, and the database lives in its own `sqlite-db-dev` volume.

### First steps

Create and seed the database once per environment, then open the Swagger UI:

```bash
curl http://127.0.0.1:5001/createdb   # 5003 in development
```

Swagger UI: <http://127.0.0.1:5001/ui/> (or <http://127.0.0.1:5003/ui/>).

Stop the containers with `docker compose down` (add `--profile dev` to stop `vampi-dev` too). Add `-v` to also delete the database volumes.
