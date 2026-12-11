# Security mechanisms

Known vulnerabilities of the application are listed in [README.md](README.md), section 6.

## Overview

| # | Mechanism | Tool | Runs | Blocking |
| --- | --- | --- | --- | --- |
| 1 | File exclusion | `.gitignore` | `git add` | Yes |
| 2 | `main` protection | pre-commit (`no-commit-to-branch`), GitHub | Commit, push | Yes |
| 3 | Config validation | `check-yaml`, `check-json` | Commit | Yes |
| 4 | Secret detection | Gitleaks, `detect-private-key` | Commit | Yes |
| 5 | Commit message rule | `conventional-pre-commit` | Commit | Yes |
| 6 | Commit hygiene | `check-merge-conflict`, `check-added-large-files` | Commit | Yes |
| 7 | SAST | Semgrep + `.semgrep/` rules | Manual | No |
| 8 | Vulnerability scan | Trivy | Manual | No |

Setup: see [CONTRIBUTING.md](CONTRIBUTING.md), section 5. Run every hook on the whole repository with:

```
pre-commit run --all-files
```

**Common limitation:** pre-commit hooks run locally. They do nothing if they are not installed, and `--no-verify` skips them.

## 1\. File exclusion

*   **Purpose:** keep sensitive or useless files (`.env`, keys, SQLite database, caches) out of the repository.
*   **Method and tool:** filename pattern matching with `.gitignore`.
*   **Limitations:** does not read file contents, ignores files that are already tracked, bypassed by `git add -f`.

## 2\. `main` protection

*   **Purpose:** prevent unreviewed code from reaching `main`.
*   **Method and tool:** local branch check with the `no-commit-to-branch` hook. GitHub branch protection (Pull Request and one approval required) is the server-side counterpart.
*   **Limitations:** the hook only blocks local commits, not pushes, and is skipped by `--no-verify`. GitHub protection is enforced on this repository using rulesets (more on [CONTRIBUTING](./CONTRIBUTING.md#6-branch-protection-rules)).

## 3\. Config validation

*   **Purpose:** prevent broken configuration files from being committed.
*   **Method and tool:** syntax check with the `check-yaml` and `check-json` hooks.
*   **Limitations:** checks syntax only. A valid file can still hold an insecure configuration.

## 4\. Secret detection

*   **Purpose:** prevent credential leaks (tokens, passwords, keys) in the Git history.
*   **Method and tool:** pattern matching and entropy analysis of staged changes with the `gitleaks` hook (Gitleaks), plus private key header detection with `detect-private-key`.
*   **Limitations:** misses weak or unusual secrets, can raise false positives, does not scan existing history at commit time.

## 5\. Commit message rule

*   **Purpose:** keep the history readable and traceable, so every change can be linked to its type and reviewed.
*   **Method and tool:** Conventional Commits format check on the commit message with `conventional-pre-commit` (allowed types: feat, fix, docs, ci, chore, refactor, test).
*   **Limitations:** checks the format only, not whether the message describes the change. Skipped by `--no-verify` and by merge commits made on GitHub.

## 6\. Commit hygiene

*   **Purpose:** prevent broken files (leftover conflict markers) and large binaries (dumps, databases, archives) from entering the history.
*   **Method and tool:** `check-merge-conflict` detects conflict markers, `check-added-large-files` refuses files above 500 KB.
*   **Limitations:** a file under 500 KB can still be sensitive or useless. Conflict detection only looks for standard markers.

## 7\. SAST

*   **Purpose:** find vulnerabilities in the application code (SQL injection, broken authorization, weak authentication).
*   **Method and tool:** static application security testing (SAST) with Semgrep and the custom rules in `.semgrep/`.
*   **Limitations:** only finds what the rules describe, does not see runtime behaviour, must be run by hand.

## 8\. Vulnerability scan

*   **Purpose:** identify vulnerable dependencies, misconfigurations and exposed secrets.
*   **Method and tool:** software composition analysis (SCA), misconfiguration and secret scanning with Trivy. Reports are saved in `reports/`.
*   **Limitations:** detects known CVEs only, does not find flaws in the application logic, only valid at the date of the scan.

## First commit of the application code

| Hook            | File                                                                                                  | Problem                                                                                                                                                                                                                                                               | Fix                                                                                                                                                                                                                                                                                                                                                                                  |
| --------------- | ----------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| gitleaks-docker | `openapi_specs/openapi3.yml` line 193                                                                 | Real expired token used as example                                                                                                                                                                                                                                    | Use a placeholder rather than enforcing a strict ignore rule in `.gitleaksignore` or unsafely excluding the entire file.                                                                                                                                                                                                                                                             |
| semgrep         | `app.py` line 17                                                                                      | Debugger is enabled (debug=True) while the server is bound to 0.0.0.0.                                                                                                                                                                                                | Use environment variables `ENVIRONMENT` and `SERVER_IP` to configure the application. Disable the debugger in production (`ENVIRONMENT=production`) and enable it only in development. Set `SERVER_IP` to `127.0.0.1` by default. Explicitly reject the configuration when `ENVIRONMENT=production` and `SERVER_IP=0.0.0.0` to prevent exposing the application debugger externally. |
| semgrep         | `config.py` line 13                                                                                   | `SECRET_KEY` is hardcoded to the weak, predictable value `'random'`.                                                                                                                                                                                                  | Use environment variable `SECRET_KEY` to define a 32 minimum characters secret, raise error if environment variable is missing or too short                                                                                                                                                                                                                                          |
| semgrep         | `api_views/users.py` (lines 60, 61, 93, 102, 108, 187, 189, 195) and `models/user_model.py` (line 24) | Passwords were stored in plaintext and compared directly against database values. User authentication and authorization checks were insufficient, and the registration endpoint allowed privilege escalation by assigning admin privileges to newly registered users. | Implemented password hashing and verification in `models/user_model.py` using Werkzeug security utilities. Added verification of the current password before allowing password changes. Removed the admin privilege assignment during registration to prevent privilege escalation.                                                                                                  |
| semgrep | `books.py` | Possible bola, never filters by the authenticated identify. | add an queries to authenticate the user before the queries to get books. |
| semgrep | `Dockerfile` line 16, 17 | The application is running as the root user. Additionally, the builder stage installs unnecessary dependencies (e.g., g++, nano, and bash) that are not required by the application. | Remove unnecessary build steps and dependencies. Create a dedicated non-root user with a fixed UID and run the application under this user. Grant read-only access to application files, allowing write access only where required (e.g., the database). Also, complete the .dockerignore file to exclude unnecessary files from the Docker build context. |
| semgrep | `models/user_model.py` line 67 | possible bopla excessive data exposure. | remove password property. |
| semgrep | `models/user_model.py` line 80,81 | SQL injection | remove vuln branch, get\_user() now always uses the SQLALchemy ORM. |

