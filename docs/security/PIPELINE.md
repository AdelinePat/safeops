# CI/CD pipeline

What the GitHub Actions pipeline runs, when, and why it is built this way.

| Looking for                               | Go to                                                 |
| ----------------------------------------- | ----------------------------------------------------- |
| Which findings block, and why             | [SECURITY.md](../../SECURITY.md#2-threshold-strategy) |
| Running the scans locally                 | [SCANS.md](SCANS.md)                                  |
| Findings, accepted risks, false positives | [SECURITY_AUDIT.md](SECURITY_AUDIT.md)                |
| Tool versions                             | `.github/versions.env`                                |

## 1. Overview

**CI** (`sec_ci.yml`) builds the image once, then scans and tests it. **CD** (`sec_cd.yml`) runs that same CI on `main`, then publishes the tested image, signs it, verifies it, and only then moves `latest`.

```mermaid
flowchart LR
    subgraph CI["CI (sec_ci.yml)"]
        static["static<br/>5 scans of the repository"]
        build["build<br/>image, once"]
        build --> integration
        build --> scan["image-scan"]
        build --> itests["image-tests"]
        build --> dast
    end
    subgraph CD["CD (sec_cd.yml, main only)"]
        publish["publish<br/>tag = commit SHA"]
        publish --> sign
        publish --> sbom
        publish --> provenance
        sign --> verify
        sbom --> verify
        provenance --> verify
        verify --> tag["tag<br/>latest"]
    end
    CI -->|all green| publish
```

### What runs when

| Event                                                          | Runs                                                       |
| -------------------------------------------------------------- | ---------------------------------------------------------- |
| Push to a feature branch, no PR                                | nothing ([D1](#d1-no-scan-on-feature-branch-pushes))       |
| Draft PR to `main`                                             | nothing until it is marked ready for review                |
| PR to `main`, and every new commit on it                       | CI                                                         |
| Merge to `main`                                                | CI, then CD. In parallel, the mirror to the school         |
| Manual run (`workflow_dispatch`)                               | `ci`, `cd` or the mirror, on the chosen branch or tag      |
| School mirror and forks (`SAFEOPS_CI_ENABLED` is not `true`)   | nothing ([D4](#d4-opt-in-switch-nothing-runs-on-the-school-mirror)) |

The CI runs again on `main` for two reasons: the CD publishes the image built in that run, and GitHub Code Scanning compares the alerts of a PR to those of `main`.

## 2. Jobs

The two entry workflows contain no logic, only the order of the jobs. Each job lives in its own reusable workflow.

### CI

| Job             | File (`.github/workflows/`) | Tool                                  | Works on                                                                             |
| --------------- | --------------------------- | ------------------------------------- | ------------------------------------------------------------------------------------ |
| `version-check` | `_ci-scan-static.yml`       | `.security/scripts/check-versions.sh` | Tool versions repeated outside `.github/versions.env`                                |
| `semgrep`       | `_ci-scan-static.yml`       | Semgrep + `.security/.semgrep/` rules | Source code, Dockerfile, workflows                                                   |
| `trivy-fs`      | `_ci-scan-static.yml`       | Trivy (vuln, misconfig, secret)       | Repository files                                                                     |
| `gitleaks`      | `_ci-scan-static.yml`       | Gitleaks                              | Full Git history                                                                     |
| `hadolint`      | `_ci-scan-static.yml`       | Hadolint                              | Dockerfile                                                                           |
| `build`         | `_ci-build-image.yml`       | Docker                                | Builds `vampi:ci` and shares it as an artifact ([D2](#d2-one-build-one-image))       |
| `integration`   | `_ci-integration-tests.yml` | Docker Compose + pytest               | Running app, from the outside. The rate-limit test runs apart, on a fresh container  |
| `image-scan`    | `_ci-scan-image.yml`        | Trivy (vuln, secret)                  | Built image                                                                          |
| `image-tests`   | `_ci-image-tests.yml`       | Python `unittest`                     | Built image                                                                          |
| `dast`          | `_ci-dast.yml`              | OWASP ZAP                             | Running app, from the OpenAPI spec ([D6](#d6-authenticated-dast))                    |

### CD

| Job          | File (`.github/workflows/`) | What it does                                                                                       |
| ------------ | --------------------------- | -------------------------------------------------------------------------------------------------- |
| `publish`    | `_cd-publish.yml`           | Pushes the CI image to `ghcr.io/adelinepat/safeops:<commit SHA>` and passes its digest to the next jobs |
| `sign`       | `_cd-sign.yml`              | Signs the digest with Cosign, keyless                                                              |
| `sbom`       | `_cd-sbom.yml`              | Lists the components with Trivy (CycloneDX), attaches the signed list to the image                 |
| `provenance` | `_cd-provenance.yml`        | Attests which commit and workflow built the image                                                  |
| `verify`     | `_cd-verify.yml`            | Checks the signature, the SBOM attestation and the provenance                                      |
| `tag`        | `_cd-tag.yml`               | Adds `latest`, plus the version when the run was started on a Git tag                              |

What each proof guarantees, and how to check them yourself: [SECURITY.md](../../SECURITY.md#13-on-the-published-image-cd).

**Publish a version:** push a Git tag, then start the CD on it. Pushing the tag alone runs nothing.

On GitHub: Actions, `cd`, "Run workflow", then choose the tag. Or with the GitHub CLI:

```bash
gh workflow run sec_cd.yml --ref v1.0.0
```

### Shared files

| File                              | Role                                                                             |
| --------------------------------- | -------------------------------------------------------------------------------- |
| `.github/versions.env`            | Tool versions, single source ([D5](#d5-pinned-versions-and-least-privilege))     |
| `.github/cached-image/action.yml` | Restores a tool image from the Actions cache, or pulls it once                   |
| `.github/scan-report/action.yml`  | Timestamps and uploads the reports of a scan ([D7](#d7-every-scan-reports-gate-or-not)) |
| `.github/workflows/mirror.yml`    | Copies branches and tags to the school repository ([D9](#d9-mirror-only-on-merge-to-main)) |
| `.github/dependabot.yml`          | One grouped PR a month to update the actions, never to a release younger than 14 days |

## 3. Decisions and trade-offs

### D1: No scan on feature branch pushes

- **Decision:** the CI starts with a PR that is ready for review.
- **Why:** the hooks already give earlier feedback, a scan on push would run twice once the PR is open, and only the PR run can block a merge.
- **Trade-off:** a branch without a PR, or with a draft PR, is only checked by the [local hooks](../../SECURITY.md#11-local-pre-commit).

### D2: One build, one image

- **Decision:** `build` exports the image as an artifact. Every other job loads it, and the CD publishes it. Nothing rebuilds it: Compose runs with `--no-build`, so a missing image fails the job.
- **Why:** what is scanned, tested, published and signed is the same image.
- **Trade-off:** passing the artifact around takes longer than parallel builds (2m02 instead of 1m37 when measured), and it only lives for one day. The CD must therefore run the CI again rather than reuse the PR's image.

### D3: No gate job, required checks listed individually

- **Decision:** the ruleset lists each required job, without a final job that sums them up.
- **Why:** GitHub counts a skipped check as passed. A summary job would have to either fail on normal skips or tolerate them.
- **Consequence:** `build` must be required. If it fails, the jobs that need it are skipped, so they count as passed.
- **Trade-off:** renaming a job means renaming its check in the ruleset.

### D4: Opt-in switch, nothing runs on the school mirror

- **Context:** we are not admins of the school repository, so we cannot protect its `main`, and its shared runners are configured differently. The project therefore lives in this repository, which the teacher can see, and the school gets a copy.
- **Decision:** `static`, `build` and `mirror` only run if the repository variable `SAFEOPS_CI_ENABLED` is `true`. All the other jobs, CD included, depend on them.
- **Why:** the mirror copies commits, not settings. The variable does not exist at the school or in a fork, so everything is skipped there without using a runner.
- **Risk:** if the variable is deleted here, every check is skipped and counts as passed (D3). A PR where everything is skipped means the variable is missing.

| Repository variable  | Value  | Used by                                                                     |
| -------------------- | ------ | --------------------------------------------------------------------------- |
| `SAFEOPS_CI_ENABLED` | `true` | The switch above                                                            |
| `CI_MIN_TIMEOUT`     | `2`    | Static scans, image scan, image tests, all CD jobs (minutes)                |
| `CI_MAX_TIMEOUT`     | `10`   | `build`, `integration`, `dast` (minutes)                                    |

Set them in Settings → Secrets and variables → Actions → Variables. A fork that wants the pipeline defines all three. If a timeout is missing or is not a number, the jobs fail at startup with a `fromJSON` error.

### D5: Pinned versions and least privilege

| Rule                                                                   | Why                                                                |
| ---------------------------------------------------------------------- | ------------------------------------------------------------------ |
| Actions pinned to a commit SHA                                         | A tag can be moved to malicious code                               |
| Scanners pinned to a version, ZAP and the Python base to a digest      | Same result today and tomorrow, locally and in CI                  |
| Scanners run with `docker run`, not with marketplace actions           | One less third party in the trusted path                           |
| Read-only token by default, each job asks for what it needs            | A compromised job can do little: only the CD can write packages    |
| `persist-credentials: false` on every checkout                         | The token does not stay on disk                                    |

**Maintenance:** Dependabot updates the actions. The versions in `versions.env` are bumped by hand, in one `chore/` PR, together with their copies: `.pre-commit-config.yaml`, and both Dockerfiles for the Python image. `version-check` fails if one was forgotten.

### D6: Authenticated DAST

- **Decision:** ZAP attacks the API as a normal logged-in user, following `.security/zap/plan.tmpl.yaml` and the OpenAPI spec.
- **Why:** without a token, ZAP would only test the public routes.

| Step                | Detail                                                                                                                    |
| ------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| 1. Start the app    | CI image with `.security/docker-compose.dast.yml`: longer token, rate limiter off, otherwise ZAP mostly gets 429 answers. Production and development keep it on |
| 2. Create the user  | `name1` with a random password, then log in                                                                               |
| 3. Check the token  | `GET /me` must answer 200, otherwise the job stops instead of scanning unauthenticated                                    |
| 4. Add a book       | So that ZAP has a private resource to attack                                                                              |
| 5. Scan             | ZAP runs the plan from the network of the app container. Its exit code fails the job, see the [thresholds](../../SECURITY.md#22-what-blocks)                      |
| 6. Report           | Alerts per risk level and status codes of the app. Mostly 401 means the scan tested nothing                               |

The scan password and the token are generated for each run and masked in the logs. The plan that contains the token is deleted before the upload. The fixed admin password of this job only exists in the throwaway container.

### D7: Every scan reports, gate or not

- **Decision:** each scan runs in four steps: scan without failing, upload the reports, print a table per severity in the run summary, and only then apply the threshold. ZAP is the exception: it sets the result itself, and the report steps run anyway.
- **Why:** a failing run is precisely when the report is needed, and the reports are the evidence of the remediation work.
- **One scan, several formats:** Trivy writes JSON, and the SARIF and text reports are converted from it.
- **Trade-off:** the figures are not shown on the PR itself.

| Output                                  | Where                                                              |
| --------------------------------------- | ------------------------------------------------------------------ |
| Findings per severity                   | Run summary                                                        |
| Full reports, `<tool>-<UTC date>.<ext>` | Artifact `<tool>-report` (ZAP: 14 days, others: repository default) |
| Alerts (SARIF)                          | GitHub Security tab, one category per tool. Not ZAP                |
| List of components                      | Artifact `sbom-report`, and attached to the image                  |

### D8: Under 10 minutes

- **Decision:** independent jobs run in parallel, most tool images are cached, and every job has a timeout.
- **Why:** the project brief asks for a pipeline under 10 minutes, made of small separate jobs. The timeouts come from a GitHub incident that left a one-minute job hanging for 45 minutes.
- **Measured on 2026-12-22:** about 4 minutes for the CI, 3 of them for the DAST, and under 6 minutes with the CD.
- **Trade-off:** many small jobs use more runner minutes in total than one long job.

### D9: Mirror only on merge to main

- **Decision:** the school repository is updated on each merge to `main`, or by a manual run.
- **Why:** it only needs the merged state, and each run costs runner minutes.
- **Trade-off:** a branch or a tag pushed alone reaches the school at the next merge.

### D10: `latest` only after verification

- **Decision:** the image is first published under its commit SHA. `latest` moves at the very end, once the signature, the SBOM and the provenance are verified.
- **Why:** if a CD step fails, users of `latest` keep the previous verified image.
- **Trade-off:** an image that failed the verification stays on GHCR under its commit SHA.

## 4. Required checks

To list in the ruleset of `main` ([its other rules](../../CONTRIBUTING.md#6-protection-of-main)):

| Required check                                                 |
| -------------------------------------------------------------- |
| `SAST / Check pinned tool versions match .github/versions.env` |
| `SAST / Semgrep scan`                                          |
| `SAST / Vulnerability scan on filesystem`                      |
| `SAST / Secret scan on full history`                           |
| `SAST / Dockerfile scan`                                       |
| `Build / Build VAmPI image`                                    |
| `Tests / Integration regression tests`                         |
| `Image scan / Container image scan`                            |
| `Image tests / Image security tests`                           |
| `DAST / DAST scan with ZAP`                                    |

> **Status on 2026-12-22:** the list is still empty in the ruleset. A red check is visible on the PR but does not stop the merge yet: the reviewer does.

The names come from the `name:` fields: `<job of sec_ci.yml> / <job of the called workflow>`. The ruleset only suggests a check once it has run in the repository.

## 5. Known limits and future work

| Limit                                                                                                          | Next step                                                                                                  |
| -------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------- |
| The DAST lets Medium alerts through ([why](../../SECURITY.md#22-what-blocks))                                  | Filter the Medium alerts explained in the [audit](SECURITY_AUDIT.md#3-false-positives-and-accepted-risks), then block on Medium |
| The DAST scans as one normal user: admin routes and differences between roles are only covered by the tests    | Second scan with another user                                                                              |
| The DAST only knows the routes of the OpenAPI spec                                                             | Check in a report that every route was reached                                                             |
| Nothing runs between two merges, so a new CVE goes unnoticed                                                   | Weekly scheduled run on `main`                                                                             |
| A manual CD run on another branch publishes that branch and moves `latest` to it                               | Restrict the `tag` job to `main` and version tags                                                          |
| Dependabot does not follow pip packages or the base image                                                      | Add the `pip` and `docker` ecosystems                                                                      |
| ZAP and Gitleaks images are pulled on every run                                                                | Use `cached-image` for them                                                                                |
