# Architecture

How the application is built. To run it, see the [README](../README.md). Trust boundaries are in [SECURITY.md](../SECURITY.md#3-trust-boundaries).

## Components

| Component              | Role                                                                                                                                                                                                              |
| ---------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `app.py`               | Entrypoint. Creates missing tables and the accounts defined in the environment, then starts uvicorn on port 5000 (`SERVER_IP`). No interactive debugger.                                                          |
| `config.py`            | Builds the Connexion app, DB connection, `SECRET_KEY` (required), `IS_DEVELOPMENT` (only place that reads `ENVIRONMENT`), error handlers, loads the OpenAPI spec                                  |
| `openapi_specs/`       | API definition. Routes are generated from it; protected routes declare `security: bearerAuth`.                                                                                                                    |
| `api_views/`           | Handlers: `main.py` (home, `/createdb`), `users.py` (auth, users, JWT check, `get_current_user` / `get_admin_user`), `books.py`, `json_schemas.py` (request body schemas)                                         |
| `models/`              | SQLAlchemy models: `user_model.py` (User, password hashing, JWT, `bearer_info`, accounts from the environment), `books_model.py` (Book, one user has many books)                                                  |
| `database/database.db` | SQLite store for users and books, kept in a Docker volume                                                                                                                                                         |
| `Dockerfile`           | Two stages: the builder installs the dependencies in a virtual environment, the runtime copies it with the code. The runtime has no pip and runs as a non-root user (UID 10001)                                   |
| `docker-compose.yml`   | `vampi-secure` (production), `vampi-dev` (development, `test` profile), `tests` (integration runner). Two separate networks: production and tests, development. Ports and commands: [README](../README.md#32-run) |
| `tests/`               | Black-box tests over HTTP and checks on the built image, never copied into the image. See [tests/README.md](../tests/README.md)                                                                                   |

## Data flow

```
Client ──HTTP :5000──▶ Connexion (routes vs OpenAPI, bearer token check)
                          │
                          ▼
                     Flask handlers (jsonschema body check, get_current_user / get_admin_user)
                          │
                          ▼
                     SQLAlchemy ──▶ SQLite file

startup  → missing tables + admin account (and demo accounts in development)
register → login (JWT HS256 signed with SECRET_KEY) → Bearer token on later calls
         → POST /books/v1 → book + secret stored, linked to the user
```

- On routes with `security: bearerAuth`, Connexion checks the JWT through `User.bearer_info` and answers 401 before the handler runs.
- Handlers load the user with `get_current_user` (`get_admin_user` on admin routes, 403 for a non-admin) and validate the body with `jsonschema`.
- Configuration enters through environment variables: the Dockerfile sets defaults, Compose overrides them and passes the secrets from `.env`.
