# Security

What protects this repository, its pipeline and its image, and at which level a check blocks.

| Looking for                                      | Go to                                                |
| ------------------------------------------------ | ---------------------------------------------------- |
| Findings, fixes, accepted risks, false positives | [SECURITY_AUDIT.md](docs/security/SECURITY_AUDIT.md) |
| How the jobs are wired, reports, metrics         | [PIPELINE.md](docs/security/PIPELINE.md)             |
| Running the scans locally                        | [SCANS.md](docs/security/SCANS.md)                   |
| Setting up the hooks, protection of `main`       | [CONTRIBUTING.md](CONTRIBUTING.md)                   |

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

| Mechanism                      | Tool                                                                 | Detects                                                                              | Limit                                                                   |
| ------------------------------ | -------------------------------------------------------------------- | ------------------------------------------------------------------------------------ | ----------------------------------------------------------------------- |
| Protection of `main`           | [GitHub ruleset](CONTRIBUTING.md#6-protection-of-main)               | Unreviewed changes, force pushes                                                     | Lives in repository settings, not in Git                                |
| Secrets (full history)         | Gitleaks                                                             | Leaks anywhere in history                                                            | Runs after the push: a leak found is already remote and must be rotated |
| SAST                           | Semgrep                                                              | Vulnerabilities and bad practices in code, Dockerfile, workflows                     | Rules only; no runtime view                                             |
| SCA, misconfig, secrets (repo) | Trivy `fs`                                                           | Vulnerable dependencies, misconfigurations                                           | Known CVEs only; [unfixed ones hidden](#23-unfixed-vulnerabilities)     |
| Dockerfile lint                | Hadolint                                                             | Bad practices in the Dockerfile                                                      | Dockerfile only, not the built image                                    |
| Image scan                     | Trivy `image`                                                        | CVEs and secrets in the built image, base image included                             | Same as Trivy `fs`                                                      |
| Image tests                    | [`tests/image`](tests/README.md#image-tests)                         | Hardening of the image coming undone                                                 | Fixed list of checks                                                    |
| Integration tests              | [`tests/integration`](tests/README.md#integration-tests)             | Fixed findings coming back                                                           | External behaviour only                                                 |
| DAST                           | OWASP ZAP, logged in as a normal user                                | Runtime weaknesses (headers, leaks, injection)                                       | Partial coverage ([known limits](docs/security/PIPELINE.md#5-known-limits-and-future-work)) |
| Tool versions                  | `version-check`                                                      | Same as the hook (1.1)                                                               | Same as the hook                                                        |
| Pipeline hardening             | Actions pinned by SHA, scanners pinned, least-privilege tokens ([D5](docs/security/PIPELINE.md#d5-pinned-versions-and-least-privilege)) | Supply-chain attacks on the pipeline itself | Pins must be updated |
| Action updates                 | Dependabot                                                           | Outdated GitHub Actions                                                              | Actions only ([known limits](docs/security/PIPELINE.md#5-known-limits-and-future-work)) |

### 1.3 On the published image (CD)

| Mechanism        | Tool                                   | Guarantees                                                               | Limit                                           |
| ---------------- | -------------------------------------- | ------------------------------------------------------------------------ | ----------------------------------------------- |
| CI before CD     | `needs: ci`                            | The published image is the one the CI just scanned and tested            | None of the CI's own limits disappear           |
| Signature        | Cosign, keyless (GitHub OIDC identity) | The image was signed by our workflow. No private key to store or leak    | Proves the origin, not the absence of flaws     |
| SBOM             | Trivy (CycloneDX), attested by Cosign  | Signed list of every component in the image                              | True at build time; new CVEs appear later       |
| Build provenance | GitHub attestation (SLSA)              | Which commit and which workflow built the image                          | Trusts GitHub's runners                         |
| Verification     | Cosign, `gh attestation`               | `latest` only moves once the three proofs above are verified             | The image is already published under its commit SHA ([D10](docs/security/PIPELINE.md#d10-latest-only-after-verification)) |

#### Check the published image yourself

Needs [Cosign](https://docs.sigstore.dev/cosign/system_config/installation/) 3 or later and the [GitHub CLI](https://cli.github.com/), logged in.

```bash
IMAGE=ghcr.io/adelinepat/safeops:latest
WORKFLOWS=https://github.com/AdelinePat/safeops/.github/workflows
ISSUER=https://token.actions.githubusercontent.com

# signature
cosign verify "$IMAGE" --certificate-oidc-issuer "$ISSUER" \
  --certificate-identity "$WORKFLOWS/_cd-sign.yml@refs/heads/main"

# SBOM
cosign verify-attestation "$IMAGE" --type cyclonedx --certificate-oidc-issuer "$ISSUER" \
  --certificate-identity "$WORKFLOWS/_cd-sbom.yml@refs/heads/main" > /dev/null

# build provenance
gh attestation verify "oci://$IMAGE" --repo AdelinePat/safeops
```

## 2. Threshold strategy

### 2.1 Principle

A blocking gate must mean **"something can be fixed now"**. Everything else is still [reported](docs/security/PIPELINE.md#d7-every-scan-reports-gate-or-not) but does not block. Too strict, and developers bypass the gate; too loose, and it protects nothing.

### 2.2 What blocks

| Gate                      | Tool                | Fails on                               | Why this level                                                       |
| ------------------------- | ------------------- | -------------------------------------- | -------------------------------------------------------------------- |
| Secrets                   | Gitleaks            | any leak                               | A leaked secret must be rotated: there is no acceptable level        |
| SAST                      | Semgrep             | ERROR                                  | WARNING and INFO are mostly hardening hints                          |
| SCA + misconfig + secrets | Trivy `fs`          | fixable HIGH or CRITICAL               | We control our dependencies: the fix is ours to apply                |
| Dockerfile                | Hadolint            | warning or worse                       | Cheap to fix, few false positives                                    |
| Image                     | Trivy `image`       | fixable CRITICAL                       | Base image packages are not ours to upgrade (below)                  |
| Tests                     | image + integration | any failing test                       | A failing test is a fixed finding coming back                        |
| DAST                      | ZAP                 | High alert, failed login or crash      | The Medium alerts left are [accepted or false positives](docs/security/SECURITY_AUDIT.md#3-false-positives-and-accepted-risks) |
| Tool versions             | `version-check`     | any drift from `.github/versions.env`  | Local and CI scans must give the same result                         |

**Why the image gate is CRITICAL only.** A fix for a base image package only reaches us when that image is rebuilt upstream. A HIGH gate could fail every run while we wait. HIGH findings are fixed by bumping the base image digest, or recorded in the [audit](docs/security/SECURITY_AUDIT.md#accepted-risks) if no newer base exists.

### 2.3 Unfixed vulnerabilities

Both Trivy scans use `--ignore-unfixed`: a CVE without a patched version cannot be fixed, so gating on it would block every PR with no way out.

**Accepted risk:** the CI reports do not show the full exposure. To list what they hide: [SCANS.md](docs/security/SCANS.md#unfixed-vulnerabilities). An unfixed CVE in a component the application really uses goes in the audit: CVE, risk for this application, why it cannot be fixed.

### 2.4 Where it blocks

| Level      | A failure stops                                                                                                | Can be bypassed                    |
| ---------- | -------------------------------------------------------------------------------------------------------------- | ---------------------------------- |
| Pre-commit | The commit                                                                                                     | Yes (`--no-verify`, not installed) |
| CI on a PR | The merge, for the checks [listed as required](docs/security/PIPELINE.md#4-required-checks)                    | Only by a repository admin, who can edit the ruleset |
| CI on `main` | The publication: nothing is pushed to GHCR                                                                   | No                                 |
| CD         | The move of the `latest` tag                                                                                   | No                                 |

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
