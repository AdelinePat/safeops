# Running the scans locally

Same tools and versions as the [CI](PIPELINE.md#ci), to check a fix before pushing it. What blocks in CI, and why: [SECURITY.md](../../SECURITY.md#22-what-blocks).

From the repository root:

```bash
./.security/scripts/scans.sh <command>
```

Every tool runs in Docker, there is no scanner to install. Only `zap` also calls `curl`, `jq` and `openssl` on your machine, to create the scan user.

## Commands

| Command          | Scans                                                         | Report                                        | Local result                                         |
| ---------------- | ------------------------------------------------------------- | --------------------------------------------- | ---------------------------------------------------- |
| `trivy-fs`       | Repository: dependencies, misconfigurations, secrets          | `reports/trivy-<date>.txt`                    | Never fails. Shows unfixed CVEs too, unlike the CI   |
| `trivy-image`    | Builds `vampi:ci`, then scans it: base image, packages, secrets | `scan-output/trivy-image-<date>.txt`        | Fails on fixable HIGH and CRITICAL, stricter than the CI |
| `semgrep`        | Source code, with the public rules (Python, Flask, Dockerfile, GitHub Actions, secrets, OWASP Top 10) and ours in `.security/.semgrep/` | `scan-output/semgrep-<date>.sarif`            | Never fails                                          |
| `gitleaks`       | Full Git history. Secrets are redacted in the report          | `scan-output/gitleaks-history-<date>.json`    | Fails on any leak                                    |
| `hadolint`       | `Dockerfile`                                                  | Terminal                                      | Same as the CI                                       |
| `zap`            | Running API, as a logged-in user ([details](#zap))            | `scan-output/zap-<date>.{html,json,md}`       | Never fails: read the alerts it prints               |
| `actionlint`     | GitHub Actions workflows. Not run in CI                       | Terminal                                      | Fails on any error                                   |
| `check-versions` | Tool versions repeated outside `.github/versions.env`         | Terminal                                      | Same as the CI                                       |
| `all`            | Everything above except `check-versions`                      |                                               |                                                      |
| `help`           | Usage                                                         |                                               |                                                      |

- `reports/` is committed: add the new Trivy report to the PR when a change affects the findings.
- `scan-output/` is ignored by Git.

## Unfixed vulnerabilities

The CI hides the CVEs without a patched version ([why](../../SECURITY.md#23-unfixed-vulnerabilities)). Check them when updating the base image or the dependencies.

| Where      | How to list them                                                      |
| ---------- | --------------------------------------------------------------------- |
| Repository | `trivy-fs`: the rows with an empty "Fixed Version"                    |
| Image      | The command below, after `docker build -t vampi:ci .`                 |

```bash
source .github/versions.env
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock -v trivy-cache:/root/.cache/ \
  "aquasec/trivy:${TRIVY_VERSION}" image --ignore-status fixed vampi:ci
```

## ZAP

Deletes the local Compose volumes, starts the application with an empty database, then runs the same plan as the CI ([how it works](PIPELINE.md#d6-authenticated-dast)). It takes about 4 minutes and prints nothing in the middle.

At the end it prints the alerts and the HTTP status codes of the application, to read as in the [CI report](PIPELINE.md#d6-authenticated-dast).

The application keeps running so that you can read its logs. To read them, then stop it:

```bash
docker compose -f docker-compose.yml -f .security/docker-compose.dast.yml logs vampi-secure
docker compose -f docker-compose.yml -f .security/docker-compose.dast.yml down -v
```
