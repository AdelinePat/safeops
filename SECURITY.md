# Security mechanisms

Known vulnerabilities of the application are listed in [README.md](README.md), section 6.

How and when the CI pipeline runs the checks below is described in [docs/security/PIPELINE.md](docs/security/PIPELINE.md).

## Overview

| #   | Mechanism           | Tool                                              | Runs         | Blocking         |
| --- | ------------------- | ------------------------------------------------- | ------------ | ---------------- |
| 1   | File exclusion      | `.gitignore`                                      | `git add`    | Yes              |
| 2   | `main` protection   | pre-commit (`no-commit-to-branch`), GitHub        | Commit, push | Yes              |
| 3   | Config validation   | `check-yaml`, `check-json`                        | Commit       | Yes              |
| 4   | Secret detection    | Gitleaks, `detect-private-key`                    | Commit, CI   | Yes              |
| 5   | Commit message rule | `conventional-pre-commit`                         | Commit       | Yes              |
| 6   | Commit hygiene      | `check-merge-conflict`, `check-added-large-files` | Commit       | Yes              |
| 7   | SAST                | Semgrep + `.security/.semgrep/` rules                       | Commit, CI   | Yes              |
| 8   | Vulnerability scan  | Trivy (repository files, built image)             | CI, manual   | Yes (CI)         |
| 9   | Dockerfile lint     | Hadolint                                          | CI           | Yes              |
| 10  | DAST                | OWASP ZAP                                         | CI           | Partial (see 10) |
| 11  | Integration tests   | pytest (`tests/integration`), Docker Compose      | CI, manual   | Yes (CI)         |
| 12  | Image tests         | `unittest` + docker CLI (`tests/image`)           | CI, manual   | Yes (CI)         |

Setup: see [CONTRIBUTING.md](CONTRIBUTING.md), section 5. Run every hook on the whole repository with:

```
pre-commit run --all-files
```

**Common limitation:** pre-commit hooks run locally. They do nothing if they are not installed, and `--no-verify` skips them. The CI checks (4 and 7 to 12) run on every pull request to `main` and cannot be skipped by the author, see [docs/security/PIPELINE.md](docs/security/PIPELINE.md).

## 1. File exclusion

- **Purpose:** keep sensitive or useless files (`.env`, keys, SQLite database, caches) out of the repository.
- **Method and tool:** filename pattern matching with `.gitignore`.
- **Limitations:** does not read file contents, ignores files that are already tracked, bypassed by `git add -f`.

## 2. `main` protection

- **Purpose:** prevent unreviewed code from reaching `main`.
- **Method and tool:** local branch check with the `no-commit-to-branch` hook. GitHub branch protection (Pull Request, one approval and the required CI checks) is the server-side counterpart.
- **Limitations:** the hook only blocks local commits, not pushes, and is skipped by `--no-verify`. GitHub protection is enforced on this repository using rulesets (more on [CONTRIBUTING](./CONTRIBUTING.md#6-branch-protection-rules)).

## 3. Config validation

- **Purpose:** prevent broken configuration files from being committed.
- **Method and tool:** syntax check with the `check-yaml` and `check-json` hooks.
- **Limitations:** checks syntax only. A valid file can still hold an insecure configuration.

## 4. Secret detection

- **Purpose:** prevent credential leaks (tokens, passwords, keys) in the Git history.
- **Method and tool:** pattern matching and entropy analysis of staged changes with the `gitleaks` hook (Gitleaks), plus private key header detection with `detect-private-key`. In CI, Gitleaks also scans the full Git history on every pull request.
- **Limitations:** misses weak or unusual secrets, can raise false positives. The commit hook only sees staged changes. The CI scan covers the full history, but it runs after the push: a secret it finds is already on the remote and must be rotated.

## 5. Commit message rule

- **Purpose:** keep the history readable and traceable, so every change can be linked to its type and reviewed.
- **Method and tool:** Conventional Commits format check on the commit message with `conventional-pre-commit` (allowed types: feat, fix, docs, ci, chore, refactor, test).
- **Limitations:** checks the format only, not whether the message describes the change. Skipped by `--no-verify` and by merge commits made on GitHub.

## 6. Commit hygiene

- **Purpose:** prevent broken files (leftover conflict markers) and large binaries (dumps, databases, archives) from entering the history.
- **Method and tool:** `check-merge-conflict` detects conflict markers, `check-added-large-files` refuses files above 500 KB.
- **Limitations:** a file under 500 KB can still be sensitive or useless. Conflict detection only looks for standard markers.

## 7. SAST

- **Purpose:** find vulnerabilities in the application code (SQL injection, broken authorization, weak authentication).
- **Method and tool:** static application security testing (SAST) with Semgrep and the custom rules in `.security/.semgrep/`. It runs as a pre-commit hook and as a CI job, with the same version, rules and threshold (findings of severity ERROR fail).
- **Limitations:** only finds what the rules describe, does not see runtime behaviour.

## 8. Vulnerability scan

- **Purpose:** identify vulnerable dependencies, misconfigurations and exposed secrets.
- **Method and tool:** software composition analysis (SCA), misconfiguration and secret scanning with Trivy. In CI it scans the repository files (fails on fixable HIGH and CRITICAL findings) and the built Docker image (fails on fixable CRITICAL findings). Locally, reports are saved in `reports/`, see [docs/security/SCANS.md](docs/security/SCANS.md).
- **Limitations:** detects known CVEs only, ignores vulnerabilities that have no fix yet, does not find flaws in the application logic, only valid at the date of the scan.

## 9. Dockerfile lint

- **Purpose:** catch bad practices in the Dockerfile (unpinned versions, unneeded layers, missing options) before an image is built from it.
- **Method and tool:** static lint with Hadolint in CI. Warnings and above fail the job.
- **Limitations:** checks the Dockerfile only, not the content of the built image (that is mechanisms 8 and 12). Not available as a pre-commit hook.

## 10. DAST

- **Purpose:** find weaknesses that only show on the running application (missing security headers, information leaks, authentication problems).
- **Method and tool:** dynamic application security testing (DAST) with the OWASP ZAP API scan in CI. The scanned image is the one built and checked earlier in the same run. It is started with Docker Compose, then ZAP tests the routes of the OpenAPI spec while logged in with a token.
- **Limitations:** warnings do not fail the job, so the check only proves that the scan ran, not that no finding exists. Reports must be read by hand (workflow artifact and run summary). Only covers the routes described in the spec. Open findings are tracked in [SECURITY_AUDIT](docs/security/SECURITY_AUDIT.md).

See [SECURITY_AUDIT](docs/security/SECURITY_AUDIT.md#2-remediations) for more details on the mitigations

## 11. Integration tests

- **Purpose:** prove that the fixed findings stay fixed (broken authorization, mass assignment, token checks, password policy, hidden debug routes, security headers, rate limiting), which no scanner checks again.
- **Method and tool:** black-box pytest suite in [tests/integration](docs/tests/README.md). The test runner is its own container (`tests` service of `docker-compose.yml`) and talks over HTTP to `vampi-secure`, which in CI is the image built earlier in the same run. One test per finding, named after it (IT-01 to IT-17). The rate-limit test (IT-13) runs in a second step, against a fresh container with the limiter on.
- **Limitations:** covers the logic visible from outside only: password storage, code patterns and dependencies stay with Semgrep, Trivy and review. Token revocation (#17, accepted risk) has no test. The main suite runs with the rate limiter off, because it logs in and registers far more than 5 times a minute.

## 12. Image tests

- **Purpose:** prove that the image hardening stays in place: non-root user (#18), no repository data, secrets, tests or database in the image (#19), no pip (#26), a `HEALTHCHECK` (#33). Trivy looks for known CVEs and secrets in the image, Hadolint reads the Dockerfile: neither checks what the built image really contains and runs as.
- **Method and tool:** four checks (IC-01 to IC-04) in [tests/image](docs/tests/README.md#image-tests), written with `unittest` and the docker CLI. They use the standard library only, so the CI job installs nothing. They inspect the image built earlier in the same run, the one Trivy scans and ZAP attacks.
- **Limitations:** a fixed list of checks: a new kind of unwanted file must be added to the list by hand. Checks the image, not how it is run (Compose options, published ports, volumes).
