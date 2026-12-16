### ② Branch B: `fix/api-input-output` (not yet assigned)

This branch affects `json_schemas.py`, `users.py`, `books.py`, `main.py`, and `user_model.py`.

- [ ] **#12** Add `maxLength` to all schema fields. Currently, only `update_password_schema` has it (128). It is missing from `register`, `login`, `update_email` (254), and `add_book`.
- [ ] **#16** Replace the f-string in `User.__repr__` with a standard `repr` implementation.
- [ ] **#24** Replace the four bare `except:` clauses: `users.py` lines 117, 124, and 162, and `books.py` line 23.
- [ ] **Bug:** `/` returns invalid JSON (`main.py`), and the specification still documents a `vulnerable` field.
- [ ] Use a raw string for the email regex (`users.py:169`) to eliminate the `SyntaxWarning`.
- [ ] **204 status codes are being sent with a response body** (`users.py`, lines 180 and 214). Uvicorn does not crash; it simply discards the body. A decision needs to be made: either return `200` with a body or `204` without one.
- [ ] **Error response format:** 404 responses for unknown routes and 405 responses still use `application/problem+json`, with `title` and `detail` fields. This is notably the case for `/createdb` in production. To standardize the responses, we can add an exception handler for Connexion3 HTTP exceptions. `/createdb` must behave exactly like an unknown route.
- [ ] **Optional:** Switch `update_email` and `update_password` to use `get_current_user()`, and consolidate `create_all` and `init_db_users` into a single `init_db()` function.

### ② bis. New Branch H: `fix/security-headers` (small task, easy to delegate)

This branch affects `config.py` and potentially the Dockerfile or Docker Compose configuration.

- [ ] **#34** Add the `X-Content-Type-Options: nosniff` header.
- [ ] **#36** Add the `Cross-Origin-Resource-Policy: same-origin` header.
- [ ] **#35** The `Server` header now reports `uvicorn`, without a version number. The version disclosure described in the finding (Werkzeug and Python) no longer exists. To remove the header entirely, simply pass `--no-server-header` to Uvicorn or set `server_header=False`.
- [ ] ⚠️ With Connexion 3, these headers must be added using ASGI middleware (`vuln_app.add_middleware`), not Flask's `after_request` hook. Otherwise, responses generated directly by Connexion (security-related 401 responses and 404 responses for unknown routes) would not include these headers.

### ③ Branch F: `feat/rate-limiting` (after B)

- [ ] **#13** Implement rate limiting on `login`, `register`, and `update_password`, returning a `429` response using the application's standard response format.
- [ ] ⚠️ The choice of tool needs to be reconsidered because of the migration. Flask-Limiter is tightly integrated with Flask, but under Connexion 3, some requests are handled by the ASGI layer before reaching Flask. We need to verify whether Flask-Limiter still works correctly or whether we should use ASGI middleware instead. We will discuss this before starting implementation.

### ④ Branch D: `docs/security-audit-update` (last)

- [ ] **#28** Mark as Fixed, using the remediation line currently in your stash (database stored in a volume, `.gitignore`, `.dockerignore`).
- [ ] **Your `stash@{0}`:** #23 and #25 have already been marked as Fixed thanks to your colleague. Keep only #28 and, if B has been merged, the line for #12. The rest of the stash will cause merge conflicts, so it is better to copy those lines manually.
- [ ] **#17 Accepted risk:** 60-second tokens in production; implementing a denylist would be disproportionate. This is the only remaining accepted risk.
- [ ] **#35** Correct the description, which still mentions "Werkzeug/2.2.3", depending on what branch H ends up doing.
- [ ] **README:** Add the "Database" subsection we discussed (startup, reset, and changing the admin password).
- [ ] Mark as Fixed everything that branches B, H, and F will have addressed.