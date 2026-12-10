# Scan commands

Each tool runs in Docker, so nothing needs to be installed except
Docker. Run them from the repository root.

Run the relevant scan before and after each fix, so a PR can show its effect.
Trivy reports are saved in `reports/` (see [CONTRIBUTING.md](../CONTRIBUTING.md)).
Every other output goes to `scan-output/`, which is git-ignored and must not be committed.

> This file is a working tool for the securing phase, not final documentation.
> The mechanisms and thresholds are described in [SECURITY.md](../SECURITY.md).

Image tags below are pinned. Replace `<tag>` with the version the team agreed on,
and bump it in a `chore/` PR so everyone scans with the same version.

## Trivy (vulnerabilities, misconfigurations, secrets)

Output: `reports/trivy-YYYY-MM-DD_HH-MM.txt`, **committed** (deliverable).

```bash
DATE=$(date +%F_%H-%M)

docker run --rm \
  -v "$PWD:/src" \
  -v trivy-cache:/root/.cache/ \
  -w /src \
  aquasec/trivy:0.77.0 \
  fs \
    --scanners vuln,misconfig,secret \
    --format table \
    --output "reports/trivy-${DATE}.txt" \
    .
```

## Semgrep (SAST)

Output: `scan-output/semgrep.sarif`, not committed.

```bash
mkdir -p scan-output

docker run --rm -v "$PWD:/src" -w /src \
  semgrep/semgrep:1.188.0 \
  semgrep scan \
    --config auto \
    --config ./.semgrep \
    --severity ERROR \
    --sarif \
    -o scan-output/semgrep.sarif \
    .
```

Add `--config ./.semgrep` once custom rules exist in that folder.

## Run hadolint
```bash
docker run --rm -i hadolint/hadolint hadolint --failure-threshold warning - < Dockerfile
```

## Gitleaks (secrets)

Output: `scan-output/gitleaks.json`, not committed. Secrets are redacted.

Working tree only:

```bash
mkdir -p scan-output

docker run --rm \
  -v "$PWD:/repo" \
  ghcr.io/gitleaks/gitleaks:v8.30.1 \
  dir /repo --redact --verbose \
  --report-format json --report-path /repo/scan-output/gitleaks.json
```

Full git history (a secret removed from the code can still live in history):

```bash
docker run --rm \
  -v "$PWD:/repo" \
  ghcr.io/gitleaks/gitleaks:v8.30.1 \
  git /repo --redact --verbose \
  --report-format json --report-path /repo/scan-output/gitleaks-history.json
```

## Hadolint (Dockerfile lint)

Available once a Dockerfile exists (containerization phase). Output: terminal only.

```bash
docker run --rm -i hadolint/hadolint:2.16.1 hadolint --failure-threshold warning - < Dockerfile
```

## Tool versions

Set these once per shell session. To bump a version, edit this block in a `chore/` PR.

```bash
TRIVY_VERSION=0.77.0
SEMGREP_VERSION=1.188.0
HADOLINT_VERSION=2.16.1
GITLEAKS_VERSION=8.30.1
```