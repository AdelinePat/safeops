# CI/CD pipeline

What the GitHub Actions pipeline runs, when, and why it is built this way.

| Looking for                                         | Go to                                                    |
| --------------------------------------------------- | -------------------------------------------------------- |
| Which findings block, and why                       | [SECURITY.md](../../SECURITY.md#2-threshold-strategy)    |
| Running the scans locally                           | [SCANS.md](SCANS.md)                                     |
| Findings, accepted risks, false positives           | [SECURITY_AUDIT.md](SECURITY_AUDIT.md)                   |
| Tool versions                                       | `.github/versions.env` (single source)                   |

> **Scope:** this document covers the **CI** (`sec_ci.yml`) and the school mirror (`mirror.yml`). The **CD** (`sec_cd.yml`: publish, SBOM, signature, provenance) is not implemented yet; see section 5.

## 1. Overview

**Workflow:** GitHub flow. One long-lived branch, `main`, protected. Every change reaches it through a pull request (PR) that needs one approval from someone else. No `develop` or release branch.

**Pipeline:** one entry workflow, `.github/workflows/sec_ci.yml` (named `ci`), which calls six reusable workflows:

```mermaid
flowchart LR
    static["static<br/>(version-check, semgrep, trivy-fs, gitleaks, hadolint)"]
    build["build<br/>(build image once, export as artifact)"]
    integ["integration<br/>(Compose + integration tests)"]
    scan["image-scan<br/>(Trivy on the image)"]
    itests["image-tests<br/>(checks on the image itself)"]
    dast["dast<br/>(authenticated ZAP API scan)"]
    build --> integ
    build --> scan
    build --> itests
    build --> dast
```

`static` and `build` start in parallel. `integration`, `image-scan`, `image-tests` and `dast` wait for `build`, then run in parallel. Nothing downstream rebuilds the image: they download and `docker load` the one produced by `build`.

### Files

| File                                       | Kind              | Job(s)                                                                | Role                                                                                                                                               |
| ------------------------------------------ | ----------------- | --------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------- |
| `.github/workflows/sec_ci.yml`             | Entry workflow    | `static`, `build`, `integration`, `image-scan`, `image-tests`, `dast` | Decides what runs and in which order. Contains no logic, only `uses:` and `needs:`.                                                                |
| `.github/workflows/_scan-static.yml`       | Reusable workflow | `version-check`, `semgrep`, `trivy-fs`, `gitleaks`, `hadolint`        | Static analysis of the repository. No image needed.                                                                                                |
| `.github/workflows/_build-image.yml`       | Reusable workflow | `build`                                                               | Builds the image once (`vampi:ci`) and uploads it as a workflow artifact (1 day).                                                                  |
| `.github/workflows/_integration-tests.yml` | Reusable workflow | `integration`                                                         | Loads the artifact, starts the app with Docker Compose, runs the integration test container, then a separate rate-limit test on a fresh container. |
| `.github/workflows/_scan-image.yml`        | Reusable workflow | `scan`                                                                | Loads the artifact and scans it with Trivy.                                                                                                        |
| `.github/workflows/_image-tests.yml`       | Reusable workflow | `image-tests`                                                         | Loads the artifact and runs the tests in `tests/image` (Python standard library only, nothing to install on the runner).                           |
| `.github/workflows/_dast.yml`              | Reusable workflow | `zap`                                                                 | Loads the artifact, starts the app, and runs an authenticated ZAP Automation Framework scan against it using the OpenAPI specification.            |
| `.github/workflows/mirror.yml`             | Standalone        | `mirror`                                                              | Mirrors branches and tags to the school repository (see D4).                                                                                       |
| `.github/cached-image/action.yml`          | Composite action  | n/a                                                                   | Restores a Docker image from the Actions cache, or pulls it once and caches it (see D8).                                                           |
| `.github/scan-report/action.yml`           | Composite action  | n/a                                                                   | Timestamps a scan's report files, uploads them as an artifact, and optionally uploads the SARIF (see D7).                                          |

## 2. What runs when

| Event                                                                     | Workflow     | Jobs                                                                  |
| ------------------------------------------------------------------------- | ------------ | --------------------------------------------------------------------- |
| Push to a feature branch, no PR                                           | none         | nothing (see D1)                                                      |
| PR targeting `main` (opened, and on every new commit)                     | `sec_ci.yml` | `static`, `build`, `integration`, `image-scan`, `image-tests`, `dast` |
| Push to `main` (the merge)                                                | `sec_ci.yml` | same six, plus `mirror.yml`                                           |
| Manual run (`workflow_dispatch`)                                          | `sec_ci.yml` | same six, on the chosen branch                                        |
| Any event where `SAFEOPS_CI_ENABLED` is not `true` (school mirror, forks) | none         | everything skipped (see D4)                                           |

Since `main` only receives merged PRs, the run on `main` is not a second review. It gives a baseline: GitHub Code Scanning compares PR alerts to the results of the default branch, so without it every alert would look new.

### What each job does

| Job             | Tool                                  | Scope                               |
| --------------- | ------------------------------------- | ----------------------------------- |
| `version-check` | `.security/scripts/check-versions.sh` | Tool versions declared outside `.github/versions.env`. Only `.pre-commit-config.yaml` may repeat them. |
| `semgrep`       | Semgrep + `.security/.semgrep/` rules | Source code, Dockerfile, workflows  |
| `trivy-fs`      | Trivy (vuln, misconfig, secret)       | Repository files                    |
| `gitleaks`      | Gitleaks                              | Full git history                    |
| `hadolint`      | Hadolint                              | Dockerfile                          |
| `integration`   | Docker Compose + test container       | Running app, from the outside       |
| `image-scan`    | Trivy (vuln, secret)                  | Built image                         |
| `image-tests`   | Python `unittest`                     | Built image                         |
| `dast`          | OWASP ZAP Automation Framework        | Running app, using the OpenAPI spec |

Which findings fail each job, and why those levels: [SECURITY.md](../../SECURITY.md#2-threshold-strategy).

Every scan job writes a timestamped report, uploads it as an artifact, and prints a per-severity table in the run summary (see D7). Static results are also uploaded as SARIF to the GitHub Security tab, one category per tool. ZAP reports are uploaded as a 14-day artifact and not as SARIF.

## 3. Decisions and trade-offs

### D1: PR-only triggers, no scan on feature branch pushes

**Decision:** the pipeline runs on PRs to `main` and on pushes to `main`. A push to a feature branch without a PR runs nothing.

**Options considered:**

1. Pipeline for PRs only (chosen).
2. A second workflow running `static` on every push outside `main`, to catch issues earlier.

**Why option 1:**

- **It would not prevent exposure.** Every commit is mirrored to the school repository. A secret found by a branch-push scan is already on two remotes and must be rotated anyway. The scan would only tell us sooner.
- **Early feedback is already covered locally.** The pre-commit hooks run Gitleaks, `detect-private-key` and Semgrep before a commit exists (see [SECURITY.md](../../SECURITY.md#11-local-pre-commit)). The Semgrep hook uses the same version and severity threshold as the CI job. That is cheaper and earlier than any CI run.
- **Duplication.** Once a PR is open, each commit would trigger `static` twice (branch push and `pull_request`) for the same code, and two trigger files would need to stay in sync.
- **Only the PR run can be enforced.** Branch protection requires checks from the PR run. A push-time scan would be informational only.
- **The window is short.** In GitHub flow a branch exists to become a PR. Opening a draft PR early gives the same feedback from `sec_ci.yml`, with no extra workflow.

**Trade-off:** someone who pushes a branch without a PR gets no automated feedback until the PR exists. Local hooks are the only control until then, and `--no-verify` skips them. CI is the control that cannot be skipped.

**Revisit if:** the team grows, runner minutes stop being a constraint, or branches start living long without PRs.

### D2: Build the image once, scan and test the same artifact

**Decision:** `build` creates the image, exports it with `docker save`, and uploads it as an artifact (retention: 1 day, it is only needed during the run). `integration`, `image-scan`, `image-tests` and `dast` download it and `docker load` it. Docker Compose runs with `--no-build`, so it fails if the image is missing instead of silently rebuilding. For the integration tests, the Compose file's `build:` line is rewritten to `image: vampi:ci` at run time, so tests and scans target the same bytes.

**Why:**

- **Same bytes.** Trivy, ZAP and the tests check exactly the same image, not several builds that could differ (unpinned packages, a moving base tag).
- **Less compute.** One build instead of one per job.

**Measured effect (at the time DAST was the only consumer):** total run time went from 1m37 (two parallel builds) to 2m02 (build, transfer, then scans). We saved compute minutes, not waiting time. We kept the change for the guarantee above.

**Limit for publishing:** the artifact lives for one day and only inside one workflow run, so a later CD run cannot reuse it. The CD builds its own image and scans that exact image before publishing it (see section 5).

### D3: No gate job, required checks listed individually

**Decision:** branch protection lists each required job by name. There is no aggregating `gate` job.

**Why:** the pipeline decides what runs from its triggers and conditions. A job skipped because its condition was not met is not a failure, and GitHub counts a skipped required check as passing. A gate that fails on skipped jobs would contradict that, and a gate that tolerates skips adds a job and a rule for little value.

**Consequence:** `build` must be in the required list. Without it, a failing `build` would skip `integration`, `image-scan`, `image-tests` and `dast`, those skips would count as passing, and a PR with a broken build could be merged.

**Cost:** if a job is renamed, the required check must be renamed in the ruleset too. A gate job would have hidden that.

### D4: Opt-in switch, nothing runs on the school mirror

**Context:** the school repository is a private organization repository. We are not admins there, so we cannot configure branch protection, which the project requires. The pipeline therefore lives in a **personal GitHub repository, the source of truth** (the teacher is a contributor and can see it). The school repository is a mirror of it. The school uses self-hosted runners with their own configuration, so the pipeline would not run the same way there, and failing runs would use runner time that other students need.

**Decision:** `static` and `build` have `if: vars.SAFEOPS_CI_ENABLED == 'true'`, and so does the `mirror` job. `integration`, `image-scan`, `image-tests` and `dast` inherit it through `needs: build`. The variable is a repository variable (Settings, Secrets and variables, Actions, Variables) on the personal repository only.

**Why it works:** `mirror.yml` copies commits, not repository settings, so on the school repository the variable does not exist and the condition is `false`. GitHub evaluates the condition before any runner is assigned: the jobs show as skipped and nothing runs on the school infrastructure. The default is "do nothing". The switch survives renaming or transferring the repository, and forks do not inherit it: a fork that wants the pipeline defines the variable itself.

**Related variables:** job timeouts come from two repository variables, read with `fromJSON(vars.…)`, so they must exist on the personal repository and hold a number:

| Variable         | Value (minutes) | Jobs                                                |
| ---------------- | --------------- | --------------------------------------------------- |
| `CI_MIN_TIMEOUT` | 2               | Light jobs: static scans, image scan, image tests   |
| `CI_MAX_TIMEOUT` | 10              | `build`, `integration`, DAST                        |

**Risk:** these settings live in the repository, not in Git, so a change is not visible in a PR review. If `SAFEOPS_CI_ENABLED` is deleted or changed, every job is skipped and, as D3 says, skipped required checks count as passing. A PR where every check shows as skipped means the variable is missing.

### D5: Pinned versions and action SHAs

**Decision:**

- Third-party actions are pinned to a full commit SHA, with the version in a comment. This includes the actions inside the two composite actions.
- Scanner images are pinned to an exact version (Semgrep, Trivy, Gitleaks, Hadolint), and the ZAP image by SHA256 digest.
- The default `permissions` is `contents: read`. Each job asks for what it needs, and `security-events: write` goes only to jobs that upload SARIF.
- Checkouts use `persist-credentials: false`.
- Scanners run as `docker run` of the pinned image rather than through a marketplace action, which removes a third-party action from the trusted code path.

**Why:** a moving tag in a security pipeline is a supply chain risk and makes results impossible to reproduce. This is finding #23 in [SECURITY_AUDIT.md](SECURITY_AUDIT.md).

**Maintenance:** scanner versions are declared in `.github/versions.env`; `.pre-commit-config.yaml` is the only other place that repeats them. The `version-check` job (and a pre-commit hook) fails when they drift. A bump is one `chore/` PR.

### D6: Authenticated DAST with the ZAP Automation Framework

**Decision:** the DAST workflow runs ZAP against the application as a normal registered user, using an Automation Framework plan and the current OpenAPI specification. The ZAP container shares the network namespace of the running app container (`--network container:vampi-secure`).

**How it works:**

1. The workflow loads the image produced by `build`, then starts `vampi-secure` with `.security/docker-compose.dast.yml` and `--no-build`. That override file uses the CI image, sets a longer token lifetime (`tokentimetolive: 3600`) and turns the rate limiter off: ZAP would otherwise get mostly `429` responses and stop testing what is behind them. Production and dev keep the limiter on (#13).
2. It waits for the application to respond.
3. It registers a dedicated scan account (`name1`) with a random password, then logs in to obtain a token.
4. It checks the token against `GET /me`. If the answer is not HTTP 200, the job stops rather than silently running an unauthenticated scan.
5. It creates a book with the scan user's token so the scan has an authenticated resource to exercise.
6. It renders the ZAP plan from `.security/zap/plan.tmpl.yaml`, substituting the token, and runs `zap.sh -cmd -autorun`.
7. It adds to the run summary the number of alert types and instances per ZAP risk level, and the HTTP status codes the app answered (a wall of 401 means the scan tested nothing). It uploads the HTML, JSON and Markdown reports as a 14-day artifact, and cleans up the rendered plan and the Compose environment.

**Security controls:**

- The ZAP image is pinned by digest.
- `SECRET_KEY`, the scan password and the token are generated for the run; password and token are masked in the logs.
- The rendered plan contains the token, so it is removed at the end of the job (`if: always()`) before the reports are uploaded.
- The workflow only has `contents: read`, because it does not publish SARIF.
- The administrator credentials in the workflow environment bootstrap the disposable CI application only. ZAP does not use them, and they must not be reused anywhere else.

**Why:** an unauthenticated scan cannot exercise endpoints that need a logged-in user. Validating the token first makes an authentication failure explicit instead of producing a scan that looks successful but only tested public endpoints.

### D7: Reports and metrics are produced by every scan, gate or not

**Decision:** every scan job follows the same four steps:

1. **Scan once, never gate in the scan step.** The full output goes to `scan-output/`. For Trivy, the JSON is the source of truth and the SARIF and text formats are derived with `trivy convert`: no second scan.
2. **Report** (composite action `scan-report`, `if: always()`): renames files to `<tool>-<YYYY-MM-DD_HH_MM>.<ext>` (UTC), uploads them as the artifact `<tool>-report`, and uploads the SARIF to the Security tab under the category `<tool>`.
3. **Metrics:** a summary step reads the timestamped JSON with `jq` and writes a findings-per-severity table to the run summary (per risk level for ZAP, per level for Hadolint).
4. **Gate:** a separate last step reads the same JSON and fails the job if the threshold is exceeded ([thresholds](../../SECURITY.md#2-threshold-strategy)).

**Why:** the report and metrics must exist even when the job fails, because a failing run is when someone needs them. Splitting scan, report and gate also keeps each threshold to one readable line, and the reports are the evidence of remediation work.

**Limits:** metrics are in the run summary and the artifacts, not in a PR comment or a badge. Artifacts follow the repository retention setting, except ZAP (14 days).

### D8: Minutes budget: caching, parallel jobs, timeouts

**Decision:**

- Scanner images are cached as `docker save` tarballs in the Actions cache by the `cached-image` action (key: the image reference). A hit is a `docker load`, a miss pulls once and saves.
- Independent jobs run in parallel. Each has a `timeout-minutes` (D4) so a hung job cannot burn minutes: one job once ran for 45 minutes because of a GitHub infrastructure incident, when it normally takes about a minute.
- The artifact that carries the image is kept for 1 day.

**Measured:** most jobs take about 1 minute; the longest, DAST, about 3m30. The subject asks for less than 10 minutes.

**Trade-off:** runner time is billed per job, so many small parallel jobs cost more total minutes than one sequential job. We accept it because the subject asks for small separated jobs, and the cache removes most of the per-job setup time.

**Not cached yet:** the ZAP and Gitleaks images are pulled on every run.

### D9: Mirror only on merge to main

**Decision:** `mirror.yml` runs on pushes to `main` and on manual dispatch, not on every branch push.

**Why:** every mirror run costs runner minutes on a free account, and the school repository only needs the merged state.

**Trade-off:** feature branches and tags reach the school repository at the next merge to `main` (or a manual run).

## 4. Required checks

These go in the branch protection ruleset for `main` (setup: [CONTRIBUTING.md](../../CONTRIBUTING.md#6-branch-protection-rules)). GitHub names a called workflow's check `<caller job name> / <called job name>`, using the `name:` fields:

| Required check                                                              |
| --------------------------------------------------------------------------- |
| `SAST / Check pinned tool versions match .github/versions.env`              |
| `SAST / Semgrep scan`                                                       |
| `SAST / Vulnerability scan on filesystem`                                   |
| `SAST / Secret scan on full history`                                        |
| `SAST / Dockerfile scan`                                                    |
| `Build / Build VAmPI image`                                                 |
| `Tests / Integration regression tests`                                      |
| `Image scan / Container image scan`                                         |
| `Image tests / Image security tests`                                        |
| `DAST / DAST scan with ZAP`                                                 |

A check only shows in the ruleset's search box once it has run in the repository, so run the pipeline once before adding them. Renaming a job (`name:`) requires renaming its check here and in the ruleset.

## 5. Known limitations and future work

- **CD is not implemented.** Planned: `sec_cd.yml`, run on pushes to `main` and when a version tag (`v*.*.*`) is pushed. It checks that CI passed on that commit, builds and scans the image, publishes it to GHCR, generates the SBOM, signs the image keylessly with Cosign, attests the provenance, verifies the signature, and creates the release. A CD section will be added here once it exists.
- **DAST findings are reported, but do not fail the job.** The job fails when the app or authentication setup fails, or when ZAP cannot complete. A green run does not prove the API has no vulnerabilities. Which ZAP rules or risk levels should block is not decided ([SECURITY.md](../../SECURITY.md#22-what-blocks)).
- **DAST coverage depends on the plan and the OpenAPI specification.** Only the operations in the specification and in `.security/zap/plan.tmpl.yaml` are exercised.
- **The scan uses one normal user.** Administrator-only functionality and differences between roles are not covered.
- **`--ignore-unfixed` hides findings.** Both Trivy scans leave out vulnerabilities with no patched version ([why, and how to list them](../../SECURITY.md#23-unfixed-vulnerabilities)).
- **No scan on pushes to feature branches** (D1).
- **The guard depends on repository settings** (D4): `SAFEOPS_CI_ENABLED` and the two timeout variables. Check them first if a PR shows every check as skipped, or if a job fails at startup on a `fromJSON` error.
- **Metrics are not shown on the PR itself.** They are in the run summary and the artifacts (D7).
- **Draft PRs run the full pipeline.** Heavy jobs could be skipped on drafts if runner cost becomes a concern.
- **The tag mirror is lazy.** `mirror.yml` runs on pushes to `main` only, so a tag pushed alone reaches the school repository at the next push to `main` or a manual run.

## 6. Related docs

- [SECURITY.md](../../SECURITY.md): mechanisms and threshold strategy
- [SECURITY_AUDIT.md](SECURITY_AUDIT.md): findings, accepted risks, false positives
- [SCANS.md](SCANS.md): running the scans locally