# Security

What protects this repository, its pipeline and its image, and at which level a check blocks. Everything else: [documentation map](README.md#6-documentation-map).

## 1. Mechanisms

### 1.1 Local (pre-commit)

Fast feedback before a commit exists. **Limit common to all rows:** hooks do nothing if not installed, and `--no-verify` skips them. The CI (1.2) does not depend on the developer's machine.

| Mechanism         | Tool                                              | Stops                                                   | Limit                                                            |
| ----------------- | ------------------------------------------------- | ------------------------------------------------------- | ---------------------------------------------------------------- |
| File exclusion    | `.gitignore`                                      | `.env`, keys, SQLite database, caches in Git            | Filename patterns only; bypassed by `git add -f`                 |
| `main` protection | `no-commit-to-branch`                             | Local commits on `main`                                 | Commits only, not pushes; GitHub ruleset is the server-side part |
| Config validation | `check-yaml`, `check-json`                        | Broken configuration files                              | Syntax only                                                      |
| Private keys      | `detect-private-key`                              | SSH / PEM keys                                          | Key headers only                                                 |
| Secrets           | Gitleaks (working tree)                           | Hardcoded credentials                                   | Misses unusual secrets; false positives possible                 |
| Commit message    | `conventional-pre-commit`                         | Messages outside the [commit convention](CONTRIBUTING.md#3-commit-messages) | Format only; merge commits made on GitHub skip it |
| Commit hygiene    | `check-merge-conflict`, `check-added-large-files` | Conflict markers, files above 500 KB                    | A small file can still be sensitive                              |
| SAST              | Semgrep + `.security/.semgrep/` rules             | ERROR findings                                          | Only what the rules describe                                     |
| Tool versions     | `check-tool-versions`                             | Pinned versions drifting from `.github/versions.env`    | Only the tools listed in that file                               |

### 1.2 On every pull request and merge (CI)

| Mechanism                      | Tool                                                     | Detects                                                          | Blocks on                             | Limit                                                                   |
| ------------------------------ | -------------------------------------------------------- | ---------------------------------------------------------------- | ------------------------------------- | ----------------------------------------------------------------------- |
| Protection of `main`           | [GitHub ruleset](CONTRIBUTING.md#6-protection-of-main)   | Unreviewed changes, force pushes                                 | always                                | Lives in repository settings, not in Git: an admin can change it        |
| Secrets (full history)         | Gitleaks                                                 | Leaks anywhere in history                                        | any leak                              | Runs after the push: a leak found is already remote and must be rotated |
| SAST                           | Semgrep                                                  | Vulnerabilities and bad practices in code, Dockerfile, workflows | ERROR                                 | Rules only; no runtime view                                             |
| SCA, misconfig, secrets (repo) | Trivy `fs`                                               | Vulnerable dependencies, misconfigurations                       | fixable HIGH or CRITICAL              | Known CVEs only; [unfixed ones hidden](#23-unfixed-vulnerabilities)     |
| Dockerfile lint                | Hadolint                                                 | Bad practices in the Dockerfile                                  | warning or worse                      | Dockerfile only, not the built image                                    |
| Image scan                     | Trivy `image`                                            | CVEs and secrets in the built image, base image included         | fixable CRITICAL                      | Same as Trivy `fs`                                                      |
| Image tests                    | [`tests/image`](tests/README.md#image-tests)             | Hardening of the image coming undone                             | any failing test                      | Fixed list of checks                                                    |
| Integration tests              | [`tests/integration`](tests/README.md#integration-tests) | Fixed findings coming back                                       | any failing test                      | External behaviour only                                                 |
| DAST                           | OWASP ZAP, logged in as a normal user                    | Runtime weaknesses (headers, leaks, injection)                   | High alert, failed login or crash     | Partial coverage ([known limits](docs/security/PIPELINE.md#5-known-limits-and-future-work)) |
| Tool versions                  | `version-check`                                          | Same as the hook (1.1)                                           | any drift                             | Same as the hook                                                        |
| Pipeline hardening             | Pinned actions and scanners, least-privilege tokens      | Supply-chain attacks on the pipeline itself                      | not a check                           | Pins get old ([D5](docs/security/PIPELINE.md#d5-pinned-versions-and-least-privilege)) |
| Action updates                 | Dependabot                                               | Outdated GitHub Actions                                          | not a check, opens a PR               | Actions only, on purpose ([D11](docs/security/PIPELINE.md#d11-dependabot-on-the-actions-only)) |

### 1.3 On the published image (CD)

| Mechanism        | Tool                                   | Guarantees                                                               | Limit                                           |
| ---------------- | -------------------------------------- | ------------------------------------------------------------------------ | ----------------------------------------------- |
| CI before CD     | `needs: ci`                            | The published image is the one the CI just scanned and tested            | None of the CI's own limits disappear           |
| Signature        | Cosign, keyless (GitHub OIDC identity) | The image was signed by our workflow. No private key to store or leak    | Proves the origin, not the absence of flaws     |
| SBOM             | Trivy (CycloneDX), attested by Cosign  | Signed list of every component in the image                              | True at build time; new CVEs appear later       |
| Build provenance | GitHub attestation (SLSA)              | Which commit and which workflow built the image                          | Trusts GitHub's runners                         |
| Verification     | Cosign, `gh attestation`               | The three proofs above are valid before `latest` moves                   | The image is already published under its commit SHA ([D10](docs/security/PIPELINE.md#d10-latest-only-after-verification)) |

To check an image yourself: [VERIFY_IMAGE.md](docs/security/VERIFY_IMAGE.md).

## 2. Threshold strategy

### 2.1 Principle

A blocking gate must mean **"something can be fixed now"**. Everything else is still [reported](docs/security/PIPELINE.md#d7-every-scan-reports-gate-or-not) but does not block. Too strict, and developers bypass the gate; too loose, and it protects nothing.

### 2.2 What blocks

The level of each check is in the "Blocks on" column of [1.2](#12-on-every-pull-request-and-merge-ci). Why these levels:

- **Secrets, any leak:** a leaked secret must be rotated, there is no acceptable level.
- **SAST, ERROR only:** WARNING and INFO are mostly hardening hints.
- **Dockerfile, from warning:** cheap to fix, few false positives.
- **Dependencies, from HIGH:** we choose them, so the fix is ours to apply.
- **Image, CRITICAL only:** a fix for a base image package only reaches us when that image is rebuilt upstream. A HIGH gate could fail every run while we wait. HIGH findings are fixed by bumping the base image digest, or recorded in the [audit](docs/security/SECURITY_AUDIT.md#accepted-risks) if no newer base exists.
- **DAST, High only:** the Medium alerts left are [accepted or false positives](docs/security/SECURITY_AUDIT.md#3-false-positives-and-accepted-risks).

### 2.3 Unfixed vulnerabilities

Both Trivy scans use `--ignore-unfixed`: a CVE without a patched version cannot be fixed, so gating on it would block every PR with no way out.

**Accepted risk:** the CI reports do not show the full exposure. To list what they hide: [SCANS.md](docs/security/SCANS.md#unfixed-vulnerabilities). An unfixed CVE in a component the application really uses goes in the audit: CVE, risk for this application, why it cannot be fixed.

### 2.4 Where it blocks

A failure stops:

- **in a hook:** the commit;
- **in the CI of a PR:** the merge, for the [required checks](docs/security/PIPELINE.md#4-required-checks);
- **in the CI on `main`:** the publication, nothing is pushed to GHCR;
- **in the CD:** the move of the `latest` tag.

### 2.5 False positives

- A false positive is suppressed **one finding at a time**; a global threshold is never lowered.
- Every suppression has a written reason, in `.security/.trivyignore.yaml`, `.security/.gitleaks.toml` or a `nosemgrep` comment.
- Trivy suppressions expire (`expired_at`); the others are reviewed in the PR that changes them.
- The list, and why each one is not a real weakness: [SECURITY_AUDIT.md](docs/security/SECURITY_AUDIT.md#false-positives).

## 3. Trust boundaries

| Boundary              | Trust                                                                                                                                                                                                                                            |
| --------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Client → API          | All input untrusted                                                                                                                                                                                                                              |
| API → SQLite          | Trusted, unprotected                                                                                                                                                                                                                             |
| Environment → runtime | Read at startup. Whoever controls it can forge tokens, choose the admin credentials, expose the ports beyond the host, or enable development mode (`/createdb`, Swagger UI, demo accounts). Variables: [README](README.md#environment-variables) |
