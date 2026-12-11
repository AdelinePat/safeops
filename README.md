# SAFE OPS – VAmPI takeover

DevSecOps pipeline project around [VAmPI](https://github.com/erev0s/VAmPI)  
(baseline commit `f16052d`).

> **Status:** Inspection phase. The application code is intentionally not yet  
> versioned in this repository. This document maps the baseline.

## 1\. Overview

VAmPI is a deliberately vulnerable REST API (OWASP API Top 10) built with  
Flask. A global switch (`vulnerable=1|0`) turns most vulnerabilities on or off.  
**It is vulnerable by default**: `app.py` reads `os.getenv('vulnerable', 1)` and  
the Dockerfile sets `ENV vulnerable=1`.

Functional flow: a user registers, logs in to receive a JWT, then posts  
books (title + private secret). Only the owner should read a book's secret.

## 2\. Tech stack

| Layer          | Technology                                                                    | Source             |
| -------------- | ----------------------------------------------------------------------------- | ------------------ |
| Language       | Python 3.11 (Alpine image)                                                    | Dockerfile         |
| Framework      | Flask 2.2.2 + Connexion 2.14.2                                                | requirements.txt   |
| API contract   | OpenAPI 3 (`openapi_specs/openapi3.yml`), Swagger UI on `/ui/`                | config.py          |
| ORM / DB       | Flask-SQLAlchemy 3.0.3 / SQLAlchemy 2.0.2, SQLite file `database/database.db` | config.py          |
| Auth           | JWT via PyJWT 2.6.0                                                           | requirements.txt   |
| Runtime config | env vars `vulnerable`, `tokentimetolive`                                      | app.py, Dockerfile |
| Packaging      | Multi-stage Dockerfile, Docker Compose (2 instances)                          | repo root          |

## 3\. Components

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

## 4\. Endpoints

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

## 5\. Data flow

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

## 6\. Exposure points

| #   | Finding                                                            | Location                                                                           | Impact                                                         | Severity | Source                   |
| --- | ------------------------------------------------------------------ | ---------------------------------------------------------------------------------- | -------------------------------------------------------------- | -------- | ------------------------ |
| 1   | Hardcoded weak JWT secret (`'random'`)                             | `config.py`                                                                        | Token forgery, auth bypass                                     | Critical | Semgrep                  |
| 2   | Flask `debug=True` bound to `0.0.0.0`                              | `app.py`                                                                           | Werkzeug debugger exposed, possible RCE                        | Critical | Semgrep                  |
| 3   | SQL injection (f-string in raw query)                              | `models/user_model.py` → `User.get_user`                                           | Database dump                                                  | Critical | Semgrep                  |
| 4   | Unauthorized password change                                       | `api_views/users.py` → `update_password`                                           | Account takeover                                               | Critical | Semgrep                  |
| 5   | Debug endpoint stays active even with `vulnerable=0`               | `/users/v1/_debug`                                                                 | Excessive data exposure                                        | High     | Semgrep                  |
| 6   | Unauthenticated DB (re)creation                                    | `/createdb`                                                                        | Data reset by anyone                                           | High     | Semgrep                  |
| 7   | Mass assignment of `admin`                                         | `api_views/users.py` → `register_user`                                             | Privilege escalation                                           | High     | Semgrep                  |
| 8   | Broken Object Level Authorization                                  | `api_views/books.py` → `get_by_title`                                              | Read other users' secrets                                      | High     | Semgrep                  |
| 9   | Passwords returned in clear by `_debug`                            | `models/user_model.py` → `json_debug`                                              | Credential leak                                                | High     | Semgrep                  |
| 10  | Passwords stored in plaintext                                      | `models/user_model.py` → `User`                                                    | Every password leaks with the DB                               | High     | Semgrep                  |
| 11  | User and password enumeration                                      | `api_views/users.py` → `login_user`                                                | Credential attacks                                             | Medium   | Semgrep                  |
| 12  | ReDoS on email regex                                               | `api_views/users.py` → `update_email`                                              | Denial of service                                              | Medium   | Semgrep                  |
| 13  | No rate limiting                                                   | whole API, notably `/users/v1/login`                                               | Brute force, DoS                                               | Medium   | Human                    |
| 14  | Password checked with `==`                                         | `api_views/users.py` → `login_user`                                                | Timing attack, no hashing                                      | Medium   | Semgrep                  |
| 15  | Password change without the old password                           | `api_views/users.py` → `update_password`                                           | Takeover with a stolen token                                   | Medium   | Semgrep                  |
| 16  | JSON built by string formatting                                    | `models/user_model.py` → `User.get_user`, `api_views/users.py` → `get_by_username` | JSON injection, broken responses                               | Medium   | Semgrep                  |
| 17  | No token revocation (no logout, no denylist)                       | whole API, JWT handling                                                            | Stolen token valid until expiry                                | Medium   | Human                    |
| 18  | Container runs as root, no `USER`                                  | Dockerfile                                                                         | Container escape impact                                        | Medium   | Trivy, Semgrep           |
| 19  | Whole context copied (`COPY . /vampi`), incomplete `.dockerignore` | Dockerfile                                                                         | `.git`, DB, secrets baked into image                           | Medium   | Human                    |
| 20  | Outdated dependencies, `swagger-ui-bundle` unpinned                | requirements.txt                                                                   | Known CVEs, unpredictable builds                               | Medium   | Trivy                    |
| 21  | No network isolation, ports published on all interfaces            | docker-compose.yaml                                                                | Both instances reachable from the host network                 | Medium   | Human                    |
| 22  | Routes without `security:` in the spec                             | `openapi_specs/openapi3.yml`                                                       | Auth not enforced at contract level                            | Medium   | Semgrep                  |
| 23  | GitHub Actions not pinned to a commit SHA                          | `.github/workflows/docker-image.yml`                                               | Supply chain compromise of the CI                              | Medium   | Semgrep                  |
| 24  | Bare `except:` clauses                                             | `api_views/users.py`, `api_views/books.py`                                         | Errors swallowed, failures hidden                              | Low      | Semgrep                  |
| 25  | Unpinned base image tag (`python:3.11-alpine`)                     | Dockerfile                                                                         | Non reproducible, silent CVEs                                  | Low      | Human                    |
| 26  | Dev tools in builder (`bash nano g++`), unpinned, cached           | Dockerfile                                                                         | Needless layers and attack surface                             | Low      | Trivy, Hadolint          |
| 27  | Swagger UI public                                                  | `/ui/`                                                                             | Full API reconnaissance                                        | Low      | Human                    |
| 28  | SQLite file created at runtime inside the app directory            | `config.py` → `database/database.db`                                               | No access control, lost on rebuild, not git-ignored            | Low      | Human                    |
| 29  | Token lifetime too long (`tokentimetolive=3600`)                   | docker-compose.yaml                                                                | Wider window for stolen tokens                                 | Low      | Semgrep                  |
| 30  | Sample JWT committed in the API spec                               | `openapi_specs/openapi3.yml:193`                                                   | None: false positive, sample token signed with the key from #1 | Info     | Trivy, Gitleaks, Semgrep |

"Source" tells who found the point: "Human" for manual code review, otherwise the tool that flags it (Trivy, Gitleaks, Semgrep, Hadolint, run on VAmPI `f16052d`).

## 7\. Trust boundaries

- Client → API: all input untrusted.
- API → SQLite: trusted, unprotected.
- Environment → runtime: `vulnerable` and `tokentimetolive` are read when the app starts; whoever controls the environment controls the security mode.

## 8\. Scope

No remediation yet. Later phases: pre-commit safeguards, containerization,  
CI/CD pipelines.

## 9\. Quick Start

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

### Run it

It is a Flask application so in order to run it you can install all requirements and then run the `app.py`.
To install all requirements simply run `pip3 install -r requirements.txt` and then `python3 app.py`.

Or if you prefer you can also run it through docker or docker compose.

#### Run it through Docker

- Available in [Dockerhub](https://hub.docker.com/r/erev0s/vampi)

```
docker run -p 5000:5000 erev0s/vampi:latest
```

[Note: if you run Docker on newer versions of the MacOS, use `-p 5001:5000` to avoid conflicting with the AirPlay Receiver service. Alternatively, you could disable the AirPlay Receiver service in your System Preferences -> Sharing settings.]

#### Run it through Docker Compose

`docker-compose` contains two instances, one instance with the secure configuration on port 5001 and another with insecure on port 5002:

```
docker-compose up -d
```

## Available Swagger UI :rocket:

Visit the path `/ui` where you are running the API and a Swagger UI will be available to help you get started!

```
http://127.0.0.1:5000/ui/
```
