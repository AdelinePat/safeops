# Scan commands

Each tool runs in Docker, so nothing needs to be installed except
Docker. Run them from the repository root.

Run the relevant scan before and after each fix, so a PR can show its effect.
Trivy reports are saved in `reports/` (see [CONTRIBUTING.md](../../CONTRIBUTING.md)).
Every other output goes to `scan-output/`, which is git-ignored and must not be committed.

> This file is a working tool for the securing phase, not final documentation.
> The mechanisms and thresholds are described in [SECURITY.md](../../SECURITY.md).
> The same tools run in CI on every PR: see [PIPELINE.md](PIPELINE.md). CI is stricter
> (it fails on findings); the commands here are for local runs while fixing.

Image tags below are pinned. Replace `<tag>` with the version the team agreed on,
and bump it in a `chore/` PR so everyone scans with the same version.

## Trivy (vulnerabilities, misconfigurations, secrets)

Output: `reports/trivy-YYYY-MM-DD_HH-MM.txt`, **committed** (deliverable).

```bash
TRIVY_VERSION=0.77.0

DATE=$(date +%F_%H-%M)

docker run --rm \
  -v "$PWD:/src" \
  -v trivy-cache:/root/.cache/ \
  -w /src \
  aquasec/trivy:${TRIVY_VERSION} \
  fs \
    --scanners vuln,misconfig,secret \
    --format table \
    --output "reports/trivy-${DATE}.txt" \
    .
```
## Trivy (image)

Scans the built Docker image for vulnerabilities and secrets. The filesystem scan above looks at the repository files, this one looks at what is actually inside the image (base image, OS packages, Python dependencies).

Output: `scan-output/trivy-image.txt`, not committed.

Same flags as CI: only fixable CRITICAL findings, and a non-zero exit code if any is found.

```bash
TRIVY_VERSION=0.77.0

mkdir -p scan-output

# 1. Build the image (same tag as in CI)
docker build -t vampi:ci .

# 2. Scan it. The Docker socket lets Trivy read the local image.
docker run --rm \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -v trivy-cache:/root/.cache/ \
  -v "$PWD:/work" -w /work \
  aquasec/trivy:${TRIVY_VERSION} \
  image \
    --scanners vuln,misconfig,secret \
    --severity HIGH,CRITICAL \
    --image-config-scanners secret \
    --ignore-unfixed \
    --exit-code 1 \
    --format table \
    --output scan-output/trivy-image.txt \
    vampi:ci
```

To see more than CI blocks on, use `--severity HIGH,CRITICAL`, or remove `--ignore-unfixed` to also list vulnerabilities that have no fix yet.

## Semgrep (SAST)

Output: `scan-output/semgrep.sarif`, not committed.

```bash
SEMGREP_VERSION=1.188.0

mkdir -p scan-output

docker run --rm -v "$PWD:/src" -w /src \
  semgrep/semgrep:${SEMGREP_VERSION} \
  semgrep scan \
    --config auto \
    --config ./.semgrep \
    --severity ERROR \
    --sarif \
    -o scan-output/semgrep.sarif \
    .
```

Add `--config ./.semgrep` once custom rules exist in that folder.

## Gitleaks (secrets)

Output: `scan-output/gitleaks.json`, not committed. Secrets are redacted.

Working tree only:

```bash
GITLEAKS_VERSION=8.30.1

mkdir -p scan-output

docker run --rm \
  -v "$PWD:/repo" \
  ghcr.io/gitleaks/gitleaks:v${GITLEAKS_VERSION} \
  dir /repo --redact --verbose \
  --report-format json --report-path /repo/scan-output/gitleaks.json
```

Full git history (a secret removed from the code can still live in history):

```bash
GITLEAKS_VERSION=8.30.1

mkdir -p scan-output

docker run --rm \
  -v "$PWD:/repo" \
  ghcr.io/gitleaks/gitleaks:v${GITLEAKS_VERSION} \
  git /repo --redact --verbose \
  --report-format json --report-path /repo/scan-output/gitleaks-history.json
```

## Hadolint (Dockerfile lint)

Available once a Dockerfile exists (containerization phase). Output: terminal only.

```bash
HADOLINT_VERSION=2.16.1
docker run --rm -i hadolint/hadolint:v${HADOLINT_VERSION} hadolint --failure-threshold warning - < Dockerfile
```

## ZAP (DAST, API scan)

Starts the app with an empty database, registers a normal user (`name1`),
logs in, and scans every route of `openapi_specs/openapi3.yml` with that
user's token. Needs Docker Compose, `curl`, `jq` and `openssl`.

Script is written in [zap_scan.sh](./zap_scan.sh) and is executable in bash
```bash
chmod +x docs/zap_scan.sh
./docs/zap_scan.sh
```

Takes about 5 minutes and prints nothing while ZAP runs. Output:
`scan-output/zap-report.html`, `.json` and `.md` (not committed).

The scan plan is `zap/plan.tmpl.yaml`. The script and CI both fill in the
token and run it, so a local run and the pipeline do the same thing.

After the scan the script prints the alerts and the HTTP status codes the
app answered. If most codes are 401, the token was not accepted and the scan
tested nothing: stop and look at the login step.

The app is left running so you can read its logs
(`docker compose -f docker-compose.yaml -f docker-compose.dast.yaml logs vampi-secure`).
Stop it with the same command and `down -v`.

DAST reports findings but does not fail the CI job yet. Locally, nothing fails either.

## Tool versions

Set these once per shell session. To bump a version, edit this block in a `chore/` PR.

```bash
TRIVY_VERSION=0.77.0
SEMGREP_VERSION=1.188.0
HADOLINT_VERSION=2.16.1
GITLEAKS_VERSION=8.30.1
ZAP_IMAGE=ghcr.io/zaproxy/zaproxy@sha256:d0fa70b1d435b883ed66ab97f8b50a5406dc75e9fbaeef80a8884293c8f9437c
```
