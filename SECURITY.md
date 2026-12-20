# Security

What protects this repository and the application, and at which level a check blocks.

| Looking for                                      | Go to                                                |
| ------------------------------------------------ | ---------------------------------------------------- |
| Findings, fixes, accepted risks, false positives | [SECURITY_AUDIT.md](docs/security/SECURITY_AUDIT.md) |
| How the CI jobs are wired, reports, metrics      | [PIPELINE.md](docs/security/PIPELINE.md)             |
| Running the scans locally                        | [SCANS.md](docs/security/SCANS.md)                   |
| Setting up the hooks, branch protection          | [CONTRIBUTING.md](CONTRIBUTING.md)                   |

## 1. Mechanisms

### 1.1 Local (pre-commit)

Fast feedback before a commit exists. **Limit common to all rows:** hooks do nothing if not installed, and `--no-verify` skips them. CI (1.2) is the control that cannot be skipped.

Run every hook on the whole repository: `pre-commit run --all-files`.

| Mechanism         | Tool                                              | Stops                                                   | Limit                                                            |
| ----------------- | ------------------------------------------------- | ------------------------------------------------------- | ---------------------------------------------------------------- |
| File exclusion    | `.gitignore`                                      | `.env`, keys, SQLite database, caches in Git            | Filename patterns only; bypassed by `git add -f`                 |
| `main` protection | `no-commit-to-branch`                             | Local commits on `main`                                 | Commits only, not pushes; GitHub ruleset is the server-side part |
| Config validation | `check-yaml`, `check-json`                        | Broken configuration files                              | Syntax only                                                      |
| Private keys      | `detect-private-key`                              | SSH / PEM keys                                          | Key headers only                                                 |
| Secrets           | Gitleaks (working tree)                           | Hardcoded credentials                                   | Misses unusual secrets; false positives possible                 |
| Commit message    | `conventional-pre-commit`                         | Messages outside `feat fix docs ci chore refactor test` | Format only; merge commits made on GitHub skip it                |
| Commit hygiene    | `check-merge-conflict`, `check-added-large-files` | Conflict markers, files above 500 KB                    | A small file can still be sensitive                              |
| SAST              | Semgrep + `.security/.semgrep/` rules             | ERROR findings                                          | Only what the rules describe                                     |
| Tool versions     | `check-tool-versions`                             | Pinned versions drifting from `.github/versions.env`    | Only the tools listed in that file                               |

### 1.2 Server side (CI)

Runs on every pull request to `main` and on every push to `main`. Job wiring, reports and metrics: [PIPELINE.md](docs/security/PIPELINE.md).

| Mechanism                      | Tool                                                                                                       | Detects                                                                              | Limit                                                                                                                                  |
| ------------------------------ | ---------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------- |
| Branch protection              | GitHub ruleset                                                                                             | Unreviewed or failing changes reaching `main`                                        | Lives in repository settings, not in Git ([PIPELINE.md](docs/security/PIPELINE.md#d3-no-gate-job-required-checks-listed-individually)) |
| Secrets (full history)         | Gitleaks                                                                                                   | Leaks anywhere in history                                                            | Runs after the push: a leak found is already remote and must be rotated                                                                |
| SAST                           | Semgrep                                                                                                    | Vulnerabilities and bad practices in code, Dockerfile, workflows                     | Rules only; no runtime view                                                                                                            |
| SCA, misconfig, secrets (repo) | Trivy `fs`                                                                                                 | Vulnerable dependencies (CVE + severity), misconfigurations                          | Known CVEs only; unpatched ones hidden (see 2.3)                                                                                       |
| Dockerfile lint                | Hadolint                                                                                                   | Bad practices in the Dockerfile                                                      | Dockerfile only, not the built image                                                                                                   |
| Image scan                     | Trivy `image`                                                                                              | CVEs and secrets in the built image                                                  | Same limits as `fs`; includes the base image (see 2.2)                                                                                 |
| Image tests                    | `unittest` (`tests/image`)                                                                                 | Hardening regressions: non-root user, no repo data or secrets, no pip, `HEALTHCHECK` | Fixed list of checks                                                                                                                   |
| Integration tests              | pytest (`tests/integration`)                                                                               | Fixed findings coming back (one test per finding)                                    | External behaviour only; accepted risk #17 has no test                                                                                 |
| DAST                           | OWASP ZAP (API scan)                                                                                       | Runtime weaknesses (headers, leaks, authentication)                                  | Does not fail on findings; spec routes and one user only                                                                               |
| Version check                  | `version-check` job                                                                                        | Pinned versions drifting from `.github/versions.env`                                 | Same as the hook                                                                                                                       |
| Pipeline hardening             | SHA-pinned actions, least-privilege token, `persist-credentials: false`, scanners run as pinned containers | Supply-chain attacks on the pipeline itself                                          | Details and trade-offs: [PIPELINE.md D5](docs/security/PIPELINE.md#d5-pinned-versions-and-action-shas)                                 |

Test details (IT-01 to IT-17, IC-01 to IC-04): [tests/README.md](tests/README.md).

## 2. Threshold strategy

### 2.1 Principle

A blocking gate must mean **"something can be fixed now"**. Everything else is still reported (timestamped report, severity table in the run summary, Security tab) but does not block. Too strict, and developers bypass the gate; too loose, and it protects nothing.

### 2.2 What blocks

| Gate                      | Tool                | Blocks when                | Why this level                                                      |
| ------------------------- | ------------------- | -------------------------- | ------------------------------------------------------------------- |
| Secrets                   | Gitleaks            | any leak                   | A leaked secret must be rotated: there is no acceptable level       |
| SAST                      | Semgrep             | ERROR                      | WARNING and INFO are mostly hardening hints: reported, not blocking |
| SCA + misconfig + secrets | Trivy `fs`          | fixable HIGH or CRITICAL   | We control our dependencies: a fix exists and is ours to apply      |
| Dockerfile                | Hadolint            | warning or worse           | Cheap to fix, few false positives                                   |
| Image                     | Trivy `image`       | fixable CRITICAL           | Includes the base image, which we cannot upgrade (below)            |
| Tests                     | image + integration | any failing test           | A failing test is a regression of a fixed finding                   |
| DAST                      | ZAP                 | setup or scan failure only | Findings are reported; which ones should block is not decided yet   |

**Why the image gate is CRITICAL only.** The image contains the base image's OS
packages. Most findings there are fixed by updating packages, and we do it. Some can
only be fixed by moving to a newer base image, which means upgrading the whole stack
and rewriting the application: out of scope. A HIGH gate could then fail every run
with no fix we can apply, so only CRITICAL blocks. HIGH findings are still reported on
every run and are fixed whenever a package update is enough. When it is not, they are
recorded with a reason and an expiry date in
[SECURITY_AUDIT.md](docs/security/SECURITY_AUDIT.md#3-false-positives-and-accepted-risks).

### 2.3 Unfixed vulnerabilities

Both Trivy scans use `--ignore-unfixed`: a CVE with no patched version cannot be fixed, so gating on it would block every PR without a way out. **Accepted risk:** the reports do not show the full exposure. Commands to list what CI hides: [SCANS.md](docs/security/SCANS.md#unfixed-vulnerabilities). An unfixed CVE that hits a component the application really uses is recorded as security debt in the audit (CVE, risk for this application, reason it cannot be fixed).

### 2.4 Which mechanisms block

| Level                  | Blocking                          | Can be bypassed                    |
| ---------------------- | --------------------------------- | ---------------------------------- |
| Pre-commit             | Yes, on the commit                | Yes (`--no-verify`, not installed) |
| CI + branch protection | Yes, required checks before merge | No (except by repository admins)   |
| CD                     | To be defined with the CD work    |                                    |

### 2.5 False positives

- A false positive is suppressed **one finding at a time**; a global threshold is never lowered.
- Every suppression has a written reason, in the ignore file (`.security/.trivyignore.yaml`, `.security/.gitleaks.toml`, `nosemgrep` comments).
- Trivy suppressions carry an expiry (`expired_at`); the others are reviewed in the PR that changes them.
- The list of suppressions and why each one is not a real weakness: [SECURITY_AUDIT.md](docs/security/SECURITY_AUDIT.md#3-false-positives-and-accepted-risks).

## 3. Trust boundaries

| Boundary              | Trust                                                                                                                                                                                                                                            |
| --------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Client → API          | All input untrusted                                                                                                                                                                                                                              |
| API → SQLite          | Trusted, unprotected                                                                                                                                                                                                                             |
| Environment → runtime | Read at startup. Whoever controls it can forge tokens, choose the admin credentials, expose the ports beyond the host, or enable development mode (`/createdb`, Swagger UI, demo accounts). Variables: [README](README.md#environment-variables) |
