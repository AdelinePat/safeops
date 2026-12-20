# Scan commands

All local security scans are available through `.security/scripts/scans.sh`.

Each tool runs in Docker, so nothing needs to be installed except Docker (and the additional utilities required by ZAP). Run commands from the repository root.

```bash
./.security/scripts/scans.sh <command>
```

Run the relevant scan before and after each fix, so a PR can show its effect.

Trivy reports are saved in `reports/` (see [CONTRIBUTING.md](../../CONTRIBUTING.md)).

All other scan outputs go into `scan-output/`, which is git-ignored and must not be committed.

> This file is a working tool for the securing phase, not final documentation.
> The mechanisms and thresholds are described in [SECURITY.md](../../SECURITY.md).
> The same tools run in CI on every PR: see [PIPELINE.md](PIPELINE.md).
> CI is stricter (it fails on findings); the commands here are for local runs while fixing.

## Available scans

### Trivy (filesystem)

Scans repository files for:

- Vulnerabilities
- Misconfigurations
- Exposed secrets

**Command:**

```bash
./.security/scripts/scans.sh trivy
```

**Output:** `reports/trivy-YYYY-MM-DD_HH-MM.txt` (committed deliverable).

### Trivy (image)

Scans the built Docker image for vulnerabilities and secrets. Unlike the filesystem scan, this examines what is actually inside the image, including the base image, OS packages and Python dependencies.

**Command:**

```bash
./.security/scripts/scans.sh trivy-image
```

**Output:** `scan-output/trivy-image.txt` (not committed).

Uses the same flags as CI: only fixable CRITICAL findings, with a non-zero exit code if any are found.

### Unfixed vulnerabilities

Both Trivy scans in CI (filesystem and image) use `--ignore-unfixed`. Trivy therefore excludes vulnerabilities for which no patched version is available.

**Why we do it:** a failing gate should mean there is something to fix. An unfixed CVE has no available upstream patch, so gating on it could block every PR without providing a way to unblock it.

**The risk we accept:** reports do not show the full exposure of the application. A package with a known, unpatched CVE may be absent from our artifacts. This is a documented limitation, not a claim that these vulnerabilities do not exist.

**How we keep it visible:** use the following commands to list vulnerabilities that CI excludes:

```bash
./.security/scripts/scans.sh trivy-unfixed
./.security/scripts/scans.sh trivy-image-unfixed
```

Review these findings when updating the base image or dependencies.

If an unfixed CVE affects a component the application actually uses, document it as security debt:

- CVE identifier.
- Risk for this application.
- Why it cannot be fixed yet (no upstream patch).

### Semgrep (SAST)

Static Application Security Testing. Analyzes source code for security issues using Python, Flask, Dockerfile, GitHub Actions, secrets and OWASP rulesets.

**Command:**

```bash
./.security/scripts/scans.sh semgrep
```

**Output:** `scan-output/semgrep.sarif` (not committed).

Custom rules can be added to `.security/.semgrep`.

### Gitleaks (secrets)

Scans for accidentally committed secrets.

**Working tree scan:**

```bash
./.security/scripts/scans.sh gitleaks
```

**Full Git history scan:**

```bash
./.security/scripts/scans.sh gitleaks-history
```

**Outputs:**

- `scan-output/gitleaks.json`
- `scan-output/gitleaks-history.json`

Reports redact detected secrets and are not committed.

A secret removed from the current source code may still exist in Git history, which is why both scans are useful.

### Hadolint (Dockerfile lint)

Checks Dockerfiles for common mistakes and best practices.

**Command:**

```bash
./.security/scripts/scans.sh hadolint
```

Available once a Dockerfile exists. Uses the warning failure threshold.

### ZAP (DAST, API scan)

Dynamic Application Security Testing against the running application.

Starts the application with an empty database, registers a normal user (`name1`), logs in, and scans the routes described in `openapi_specs/openapi3.yml` using that user's token.

**Command:**

```bash
./.security/scripts/scans.sh zap
```

**Requirements:** Docker, Docker Compose, `curl`, `jq` and `openssl`.

**Output:**

- `scan-output/zap-report.html`
- `scan-output/zap-report.json`
- `scan-output/zap-report.md`

Reports are not committed.

The scan plan is `./securityzap/plan.tmpl.yaml`. The script and CI both fill in the token and run it, so local and pipeline scans use the same plan.

The script prints the alerts and HTTP status codes returned by the application after the scan.

If most HTTP codes are 401, the token was not accepted and the scan did not properly test the API. Check the login step.

The application is left running so you can inspect its logs:

```bash
docker compose -f docker-compose.yml -f .security/docker-compose.dast.yml logs vampi-secure
```

Stop the application and remove its database with:

```bash
docker compose -f docker-compose.yml -f .security/docker-compose.dast.yml down -v
```

DAST reports findings but does not fail the CI job yet. Locally, findings do not automatically fail the scan either.

### Actionlint

Checks GitHub Actions workflow syntax.

**Command:**

```bash
./.security/scripts/scans.sh actionlint
```

Local only.

## Tool versions

All pinned tool versions and image references are centralized in:

`.github/versions.env`

The scan script loads this file automatically. Do not define or duplicate tool versions in this documentation or individual scan scripts.

To update a tool version, edit `versions.env` and update any other references that genuinely require synchronization, in a `chore/` PR.

## Running all scans

```bash
./.security/scripts/scans.sh all
```

For available commands and usage:

```bash
./.security/scripts/scans.sh help
```
