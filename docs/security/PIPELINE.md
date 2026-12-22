# CI/CD pipeline

What the GitHub Actions pipeline runs, when, and why it is built this way.

| Looking for                               | Go to                                                 |
| ----------------------------------------- | ----------------------------------------------------- |
| Which findings block, and why             | [SECURITY.md](../../SECURITY.md#2-threshold-strategy) |
| Running the scans locally                 | [SCANS.md](SCANS.md)                                  |
| Findings, accepted risks, false positives | [SECURITY_AUDIT.md](SECURITY_AUDIT.md)                |
| Tool versions                             | `.github/versions.env`                                |

## 1. Overview

### Source repository and school mirror

The school gave us a private repository in its organization. We are not admins there, so we cannot protect its `main`, and its self-hosted runners are shared with the other students and configured differently.

The project therefore lives in **this repository, the source of truth**, which the teacher can see. `mirror.yml` copies it to the school repository. This is why every pipeline has an execution condition: it runs here, and never on the mirror ([D4](#d4-opt-in-switch-nothing-runs-on-the-school-mirror)).

### The two pipelines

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

### Files

The entry workflows only decide what runs and in which order. The work is done by the reusable workflows they call, whose names start with `_`.

| File                                | Kind             | What it does                                                                             |
| ----------------------------------- | ---------------- | ---------------------------------------------------------------------------------------- |
| `.github/workflows/sec_ci.yml`      | Entry workflow   | Calls the `_ci-*.yml` workflows                                                          |
| `.github/workflows/sec_cd.yml`      | Entry workflow   | Calls `sec_ci.yml`, then the `_cd-*.yml` workflows                                       |
| `.github/workflows/mirror.yml`      | Entry workflow   | Copies branches and tags to the school repository                                        |
| `.github/cached-image/action.yml`   | Composite action | Restores a tool image from the Actions cache, or pulls it once                           |
| `.github/scan-report/action.yml`    | Composite action | Timestamps and uploads the reports of a scan                                             |
| `.github/versions.env`              | Configuration    | Tool versions, single source                                                             |
| `.github/dependabot.yml`            | Configuration    | One grouped PR a month to update the actions, never to a release younger than 14 days    |

#### CI

| File (`.github/workflows/`) | Job             | Tool                                  | What it does                                                                          |
| --------------------------- | --------------- | ------------------------------------- | ------------------------------------------------------------------------------------- |
| `_ci-scan-static.yml`       | `version-check` | `.security/scripts/check-versions.sh` | Looks for tool versions repeated outside `versions.env`                               |
| `_ci-scan-static.yml`       | `semgrep`       | Semgrep + `.security/.semgrep/` rules | Scans the source code, the Dockerfile and the workflows                               |
| `_ci-scan-static.yml`       | `trivy-fs`      | Trivy (vuln, misconfig, secret)       | Scans the files of the repository                                                     |
| `_ci-scan-static.yml`       | `gitleaks`      | Gitleaks                              | Scans the full Git history                                                            |
| `_ci-scan-static.yml`       | `hadolint`      | Hadolint                              | Checks the Dockerfile                                                                 |
| `_ci-build-image.yml`       | `build`         | Docker                                | Builds `vampi:ci` and shares it with the next jobs as an artifact                     |
| `_ci-integration-tests.yml` | `integration`   | Docker Compose + pytest               | Tests the running app from the outside, then the rate limit apart, on a fresh container |
| `_ci-scan-image.yml`        | `image-scan`    | Trivy (vuln, secret)                  | Scans the built image                                                                 |
| `_ci-image-tests.yml`       | `image-tests`   | Python `unittest`                     | Tests the built image itself                                                          |
| `_ci-dast.yml`              | `dast`          | OWASP ZAP                             | Attacks the running app, from the OpenAPI spec ([steps](SCANS.md#zap))                |

#### CD

| File (`.github/workflows/`) | Job          | Tool                          | What it does                                                                                            |
| --------------------------- | ------------ | ----------------------------- | ------------------------------------------------------------------------------------------------------- |
| `_cd-publish.yml`           | `publish`    | Docker                        | Pushes the CI image to `ghcr.io/adelinepat/safeops:<commit SHA>` and passes its digest to the next jobs |
| `_cd-sign.yml`              | `sign`       | Cosign                        | Signs the digest, keyless                                                                               |
| `_cd-sbom.yml`              | `sbom`       | Trivy + Cosign                | Lists the components (CycloneDX), attaches the signed list to the image                                 |
| `_cd-provenance.yml`        | `provenance` | `attest-build-provenance`     | Attests which commit and workflow built the image                                                       |
| `_cd-verify.yml`            | `verify`     | Cosign + `gh attestation`     | Checks the signature, the SBOM attestation and the provenance                                           |
| `_cd-tag.yml`               | `tag`        | Docker Buildx                 | Adds `latest`, plus the version when the run was started on a Git tag                                   |

What each proof guarantees, and how to check them yourself: [SECURITY.md](../../SECURITY.md#13-on-the-published-image-cd).

## 2. What runs when

| Event                                                        | Runs                                                                |
| ------------------------------------------------------------ | ------------------------------------------------------------------- |
| Push to a feature branch, no PR                              | nothing ([D1](#d1-no-scan-on-feature-branch-pushes))                |
| Draft PR to `main`                                           | nothing until it is marked ready for review                         |
| PR to `main`, and every new commit on it                     | CI                                                                  |
| Merge to `main`                                              | CI, then CD. In parallel, the mirror to the school                  |
| Manual run (`workflow_dispatch`)                             | `ci`, `cd` or the mirror, on the chosen branch or tag               |
| School mirror and forks (`SAFEOPS_CI_ENABLED` is not `true`) | nothing ([D4](#d4-opt-in-switch-nothing-runs-on-the-school-mirror)) |

The CI runs again on `main` for two reasons: the CD publishes the image built in that run, and GitHub Code Scanning compares the alerts of a PR to those of `main`.

### Publish a version

Push a Git tag, then start the CD on it. Pushing the tag alone runs nothing.

On GitHub: Actions, `cd`, "Run workflow", then choose the tag. Or with the GitHub CLI:

```bash
gh workflow run sec_cd.yml --ref v1.0.0
```

### Repository variables

| Variable             | Value  | Used by                                                      |
| -------------------- | ------ | ------------------------------------------------------------ |
| `SAFEOPS_CI_ENABLED` | `true` | The execution condition of every pipeline                    |
| `CI_MIN_TIMEOUT`     | `2`    | Static scans, image scan, image tests, all CD jobs (minutes) |
| `CI_MAX_TIMEOUT`     | `10`   | `build`, `integration`, `dast` (minutes)                     |

Set them in Settings → Secrets and variables → Actions → Variables. A fork that wants the pipeline defines all three. If a timeout is missing or is not a number, the jobs fail at startup with a `fromJSON` error.

### Where to find the results

| Output                                  | Where                                                               |
| --------------------------------------- | ------------------------------------------------------------------- |
| Findings per severity                   | Run summary                                                         |
| Full reports, `<tool>-<UTC date>.<ext>` | Artifact `<tool>-report` (ZAP: 14 days, others: repository default) |
| Alerts (SARIF)                          | GitHub Security tab, one category per tool. Not ZAP                 |
| List of components                      | Artifact `sbom-report`, and attached to the image                   |

## 3. Decisions and trade-offs

### D1: No scan on feature branch pushes

- **Context:** the CI could start on every push, or only once a PR exists.
- **Decision:** it starts with a PR that is ready for review.
- **Why:** the hooks already give earlier feedback, a scan on push would run twice once the PR is open, and only the PR run can block a merge.
- **Risk:** a branch without a PR, or with a draft PR, is only checked by the [local hooks](../../SECURITY.md#11-local-pre-commit).

### D2: One build, one image

- **Context:** four CI jobs need the image, and the CD publishes it.
- **Decision:** `build` exports the image as an artifact, the other jobs load it. Nothing rebuilds it: Compose runs with `--no-build`, so a missing image fails the job.
- **Why:** what is scanned, tested, published and signed is the same image.
- **Risk:** passing the artifact around takes longer than parallel builds (2m02 instead of 1m37 when measured). It only lives for one day, so the CD must run the CI again rather than reuse the PR's image.

### D3: No gate job, required checks listed individually

- **Context:** GitHub counts a skipped check as passed.
- **Decision:** the ruleset lists each [required job](#4-required-checks), without a final job that sums them up.
- **Why:** a summary job would have to either fail on normal skips or tolerate them.
- **Risk:** `build` must stay in the list: if it fails, the jobs that need it are skipped, so they count as passed. Renaming a job also means renaming its check in the ruleset.

### D4: Opt-in switch, nothing runs on the school mirror

- **Context:** the [mirror](#source-repository-and-school-mirror) receives the workflows along with the code, and would run them on the school's runners.
- **Decision:** `static`, `build` and `mirror` only run if the [repository variable](#repository-variables) `SAFEOPS_CI_ENABLED` is `true`. All the other jobs, CD included, depend on them.
- **Why:** the mirror copies commits, not settings. The variable does not exist at the school or in a fork, so everything is skipped there without using a runner.
- **Risk:** if the variable is deleted here, every check is skipped and counts as passed (D3). A PR where everything is skipped means the variable is missing.

### D5: Pinned versions and least privilege

- **Context:** the actions and the scanners are third-party code that runs inside our pipeline.
- **Decision:** actions are pinned to a commit SHA, scanners to a version, ZAP and the Python base image to a digest. Scanners run with `docker run`, not with marketplace actions. The token is read-only by default, each job asks for what it needs, and no checkout leaves it on disk (`persist-credentials: false`).
- **Why:** a tag can be moved to malicious code, a SHA or a digest cannot. Without marketplace actions, there is one less third party to trust. Results are the same today and tomorrow, locally and in CI. A compromised job can do little: only the CD can write packages.
- **Risk:** pins get old. Dependabot updates the actions, but `versions.env` is bumped by hand, in one `chore/` PR, together with its copies: `.pre-commit-config.yaml`, and both Dockerfiles for the Python image. `version-check` fails if one was forgotten.

### D6: Authenticated DAST

- **Context:** most routes need a logged-in user. Without a token, ZAP would only test the public ones.
- **Decision:** ZAP attacks the API as a normal logged-in user, with the same plan locally and in CI. The steps are in [SCANS.md](SCANS.md#zap).
- **Why:** the token is checked before the scan, so a failed login stops the job instead of giving a green scan that tested nothing.
- **Risk:** only what this user can reach is tested, see the [known limits](#5-known-limits-and-future-work).

### D7: Every scan reports, gate or not

- **Context:** a failing run is precisely when the report is needed, and the reports are the evidence of the remediation work.
- **Decision:** each scan runs in four steps: scan without failing, upload the reports, print a table per severity in the run summary, and only then apply the threshold. ZAP is the exception: it sets the result itself, and the report steps run anyway.
- **Why:** the reports exist even when the job fails, and one scan is enough: Trivy writes JSON, the SARIF and text reports are converted from it.
- **Risk:** the figures are not shown on the PR itself, someone has to open the [run](#where-to-find-the-results).

### D8: Under 10 minutes

- **Context:** the project brief asks for a pipeline under 10 minutes, made of small separate jobs. A GitHub incident also left a one-minute job hanging for 45 minutes.
- **Decision:** independent jobs run in parallel, most tool images are cached, and every CI and CD job has a timeout.
- **Why:** measured on 2026-12-22, the CI takes about 4 minutes, 3 of them for the DAST, and under 6 minutes with the CD.
- **Risk:** many small jobs use more runner minutes in total than one long job.

### D9: Mirror only on merge to main

- **Context:** each run of the mirror costs runner minutes.
- **Decision:** the school repository is updated on each merge to `main`, or by a manual run.
- **Why:** it only needs the merged state.
- **Risk:** a branch or a tag pushed alone reaches the school at the next merge.

### D10: `latest` only after verification

- **Context:** the image must already be on GHCR to be signed and attested.
- **Decision:** it is first published under its commit SHA. `latest` moves at the very end, once the signature, the SBOM and the provenance are verified.
- **Why:** if a CD step fails, users of `latest` keep the previous verified image.
- **Risk:** an image that failed the verification stays on GHCR under its commit SHA.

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
