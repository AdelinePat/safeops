# Running the scans locally

Same tools and versions as the [CI](PIPELINE.md#ci), to check a fix before pushing it. What blocks in CI, and why: [SECURITY.md](../../SECURITY.md#22-what-blocks).

From the repository root:

```bash
./.security/scripts/scans.sh help      # list the scans
./.security/scripts/scans.sh <scan>
```

Every scanner runs in Docker, there is no scanner to install. The exact commands and options are in [scans.sh](../../.security/scripts/scans.sh). Only `zap` also calls `curl`, `jq` and `openssl` on your machine, to create the scan user.

## Reports

| Folder         | Content                                    | In Git                                                                    |
| -------------- | ------------------------------------------ | ------------------------------------------------------------------------- |
| `reports/`     | `trivy-fs`                                 | Yes: add the new report to the PR when a change affects the findings      |
| `scan-output/` | `trivy-image`, `semgrep`, `gitleaks`, `zap` | No, ignored                                                              |

The other scans print their result in the terminal.

## Differences with the CI

- `trivy-fs`, `semgrep` and `zap` never fail on a finding: read the report.
- `trivy-image` is stricter: it also fails on HIGH.
- `actionlint` only runs locally.

## Unfixed vulnerabilities

The CI hides the CVEs without a patched version ([why](../../SECURITY.md#23-unfixed-vulnerabilities)). Check them when updating the base image or the dependencies:

- **Repository:** `trivy-fs` shows them, with an empty "Fixed Version".
- **Image:** remove `--ignore-unfixed` from `trivy_image` in `scans.sh` for one run of `trivy-image`, without committing the change. It lists HIGH and CRITICAL only.

## ZAP

> **Deletes your local database:** the scan removes the Compose volumes to start from an empty application.

The CI job follows the same steps, on the image it has just built.

| Step               | Detail                                                                                                                    |
| ------------------ | ------------------------------------------------------------------------------------------------------------------------- |
| 1. Start the app   | With `.security/docker-compose.dast.yml`: longer token, and rate limiter off, otherwise ZAP mostly gets 429 answers. Production and development keep it on |
| 2. Create the user | `name1`, a normal user with a random password, then log in                                                                |
| 3. Check the token | `GET /me` must answer 200, otherwise the scan stops ([why](PIPELINE.md#d6-authenticated-dast))                                    |
| 4. Add a book      | So that ZAP has a private resource to attack                                                                              |
| 5. Scan            | ZAP follows `.security/zap/plan.tmpl.yaml` and the OpenAPI spec. About 4 minutes, and nothing is printed in the middle     |
| 6. Report          | Alerts found, and status codes of the app. Mostly 401 means the scan tested nothing                                       |

The plan that contains the token is deleted at the end. In CI, the password and the token are also masked in the logs, and the fixed admin password of the job only exists in the throwaway container.

Locally, the application keeps running so that you can read its logs. To read them, then stop it:

```bash
docker compose -f docker-compose.yml -f .security/docker-compose.dast.yml logs vampi-secure
docker compose -f docker-compose.yml -f .security/docker-compose.dast.yml down -v
```
