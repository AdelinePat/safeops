# CI/CD pipeline

This document describes what the GitHub Actions pipeline runs, when it runs, and why it is built this way. Tool versions and local scan commands are in [SCANS.md](SCANS.md). Findings are tracked in [SECURITY_AUDIT.md](SECURITY_AUDIT.md).

> **Scope:** this document covers the **CI** (`sec_ci.yml`) and the school mirror (`mirror.yml`). The **CD** (`sec_cd.yml`: publish, SBOM, signature, provenance) is not implemented yet; see section 5.

## 1. Overview

**Workflow:** GitHub flow. There is one long-lived branch, `main`, which is protected. Every change reaches it through a pull request (PR) that needs one approval from someone else. There is no `develop` or release branch.

**Pipeline:** one entry workflow, `.github/workflows/sec_ci.yml` (named `ci`), which calls six reusable workflows:

```mermaid
flowchart LR
    static["static<br/>(semgrep, trivy-fs, gitleaks, hadolint)"]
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

### Files

| File                                       | Kind              | Job(s)                                        | Role                                                                                                                                                         |
| ------------------------------------------ | ----------------- | --------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `.github/workflows/sec_ci.yml`             | Entry workflow    | `static`, `build`, `integration`, `image-scan`, `image-tests`, `dast` | Decides what runs and in which order. Contains no logic, only `uses:` and `needs:`.                                                |
| `.github/workflows/_scan-static.yml`       | Reusable workflow | `semgrep`, `trivy-fs`, `gitleaks`, `hadolint` | Static analysis of the repository. No image needed.                                                                                                          |
| `.github/workflows/_build-image.yml`       | Reusable workflow | `build`                                       | Builds the image once (`vampi:ci`) and uploads it as a workflow artifact (1 day).                                                                            |
| `.github/workflows/_integration-tests.yml` | Reusable workflow | `integration`                                 | Loads the artifact, starts the app with Docker Compose, runs the integration test container, then a separate rate-limit test on a fresh container.          |
| `.github/workflows/_scan-image.yml`        | Reusable workflow | `scan`                                        | Loads the artifact and scans it with Trivy.                                                                                                                  |
| `.github/workflows/_image-tests.yml`       | Reusable workflow | `image-tests`                                 | Loads the artifact and runs the tests in `tests/image` (Python standard library only, nothing to install on the runner).                                    |
| `.github/workflows/_dast.yml`              | Reusable workflow | `zap`                                         | Loads the artifact, starts the app, and runs an authenticated ZAP Automation Framework scan against it using the OpenAPI specification.                      |
| `.github/workflows/mirror.yml`             | Standalone        | `mirror`                                      | Mirrors branches and tags to the school repository (see D4).                                                                                                 |
| `.github/cached-image/action.yml`          | Composite action  | n/a                                           | Restores a Docker image from the Actions cache, or pulls it once and caches it (see D8).                                                                     |
| `.github/scan-report/action.yml`           | Composite action  | n/a                                           | Timestamps a scan's report files, uploads them as an artifact, and optionally uploads the SARIF (see D7).                                                    |

`static` and `build` start in parallel. `integration`, `image-scan`, `image-tests` and `dast` all wait for `build` and then run in parallel. Nothing downstream rebuilds the image: they download and `docker load` the one produced by `build`.

## 2. What runs when

| Event                                                                     | Workflow     | Jobs                                                                               |
| ------------------------------------------------------------------------- | ------------ | ---------------------------------------------------------------------------------- |
| Push to a feature branch, no PR                                           | none         | nothing (see D1)                                                                   |
| PR targeting `main` (opened, and on every new commit)                     | `sec_ci.yml` | `static`, `build`, `integration`, `image-scan`, `image-tests`, `dast`              |
| Push to `main` (the merge)                                                | `sec_ci.yml` | same six, plus `mirror.yml`                                                        |
| Manual run (`workflow_dispatch`)                                          | `sec_ci.yml` | same six, on the chosen branch                                                     |
| Any event where `SAFEOPS_CI_ENABLED` is not `true` (school mirror, forks) | none         | everything skipped (see D4)                                                        |

Since `main` only receives merged PRs, the run on `main` is not a second review. It gives a baseline: GitHub Code Scanning compares PR alerts to the results of the default branch, so without it every alert would look new.

### What each job checks, and when it fails the job

| Job           | Tool                            | Scope                                | Fails the job when                                                           |
| ------------- | ------------------------------- | ------------------------------------ | ---------------------------------------------------------------------------- |
| `semgrep`     | Semgrep + `.semgrep/` rules     | Source code, Dockerfile, workflows   | a finding of severity ERROR (but see the limitation on `--error` in section 5) |
| `trivy-fs`    | Trivy (vuln, misconfig, secret) | Repository files                     | a fixable HIGH or CRITICAL finding                                           |
| `gitleaks`    | Gitleaks                        | Full git history                     | any leak found                                                               |
| `hadolint`    | Hadolint                        | Dockerfile                           | a warning or worse                                                           |
| `integration` | Docker Compose + test container | Running app, from the outside        | any failing integration test, or the rate-limit test fails                   |
| `image-scan`  | Trivy (vuln, secret)            | Built image                          | a fixable CRITICAL finding                                                   |
| `image-tests` | Python `unittest`               | Built image                          | any failing test in `tests/image`                                            |
| `dast`        | OWASP ZAP Automation Framework  | Running app, using the OpenAPI spec  | the app or authentication setup fails, or the scan cannot complete           |

Every scan job writes a timestamped report, uploads it as an artifact, and prints a per-severity table in the run summary (see D7). Static results are also uploaded as SARIF to the GitHub Security tab, one category per tool. ZAP reports are uploaded as a 14-day artifact and not as SARIF.

These thresholds are the CI ones. The commands in [SCANS.md](SCANS.md) are for local runs while fixing a finding and are less strict on purpose (no exit code, no severity filter for Trivy).

## 3. Decisions and trade-offs

### D1: PR-only triggers, no scan on feature branch pushes

**Decision:** the pipeline runs on PRs to `main` and on pushes to `main`. A push to a feature branch without a PR runs nothing.

**Options considered:**

1. Pipeline for PRs only (chosen).
2. Add a second workflow running `static` on every push outside `main`, to catch issues earlier.

**Why we chose option 1:**

- **It would not prevent exposure.** Every commit is mirrored to the school repository. A secret found by a branch-push scan is already on two remotes and must be rotated anyway. The scan would only tell us sooner.
- **The early-feedback need is already covered locally.** The pre-commit hooks already run Gitleaks, `detect-private-key` and Semgrep before a commit exists (see [SECURITY.md](../../SECURITY.md)). The Semgrep hook uses the same version, rules and severity threshold as the CI job. That is cheaper and earlier than any CI run.
- **Duplication.** Once a PR is open, each commit would trigger `static` twice (branch push and `pull_request`) for the same code, and two trigger files would need to stay in sync.
- **Only the PR run can be enforced.** Branch protection requires checks from the PR run. A push-time scan would be informational only.
- **The window is short.** In GitHub flow a branch exists to become a PR. Opening a draft PR early gives the same feedback from `sec_ci.yml`, with no extra workflow.

**Trade-off we accept:** someone who pushes a branch without opening a PR gets no automated feedback until the PR exists. Local hooks are the only control until then, and they can be skipped with `--no-verify` (see the limitation in [SECURITY.md](../../SECURITY.md)). CI is the control that cannot be skipped.

**Revisit if:** the team grows, runner minutes stop being a constraint, or branches start living long without PRs.

### D2: Build the image once, scan and test the same artifact

**Decision:** `build` creates the image, exports it with `docker save`, and uploads it as an artifact (retention: 1 day, it is only needed during the run). `integration`, `image-scan`, `image-tests` and `dast` download it and `docker load` it. Docker Compose runs with `--no-build`, so it fails if the image is missing instead of silently rebuilding. For the integration tests, the Compose file's `build:` line is rewritten to `image: vampi:ci` at run time, so the tests and the scans target the same bytes.

**Why:**

- **Same bytes.** Trivy, ZAP and the tests check exactly the same image, not several builds that could differ (unpinned packages, a moving base tag).
- **Less compute.** One build instead of one per job.

**Measured effect (at the time DAST was the only consumer):** total run time went from 1m37 (two parallel builds) to 2m02 (build, transfer, then scans). We saved compute minutes, not waiting time. We kept the change for the guarantee above.

**Limit for publishing:** the artifact lives for one day and only inside one workflow run, so a later CD run cannot reuse it. The CD builds its own image and scans that exact image before publishing it (see section 5).

### D3: No gate job, required checks listed individually

**Decision:** branch protection lists each required job by name. There is no aggregating `gate` job.

**Why:** the pipeline decides what runs from its triggers and conditions. A job that is skipped because its condition was not met is not a failure, and GitHub counts a skipped required check as passing. A gate that fails on skipped jobs would contradict that, and a gate that tolerates skips adds a job and a rule for little value.

**Consequence:** `build` must be in the required list. Without it, `build` failing would skip `integration`, `image-scan`, `image-tests` and `dast`, those skips would count as passing, and a PR with a broken build could be merged.

**Cost:** if a job is renamed, the required check must be renamed in the ruleset too. A gate job would have hidden that.

### D4: Opt-in switch, nothing runs on the school mirror

**Decision:** `static` and `build` have `if: vars.SAFEOPS_CI_ENABLED == 'true'`, and so does the `mirror` job. `integration`, `image-scan`, `image-tests` and `dast` inherit it through `needs: build`. The variable is defined as a repository variable (Settings, Secrets and variables, Actions, Variables) on the GitHub repository only.

**Why:** `mirror.yml` copies every branch and tag to the school repository, which uses self-hosted runners. The mirror copies commits, not repository settings, so on the school repository the variable does not exist and the condition is `false`. The condition is evaluated by GitHub before any runner is assigned, so the jobs show as skipped and nothing executes on the school infrastructure. The default is "do nothing". The switch also survives renaming or transferring the repository, and forks do not inherit it either. A fork that wants to run the pipeline has to define the variable itself.

**Related variables:** job timeouts come from two repository variables, `CI_MIN_TIMEOUT` (light jobs: static scans, image scan, image tests) and `CI_MAX_TIMEOUT` (build, integration, DAST). They are read with `fromJSON(vars.…)`, so they must exist on the main repository and hold a number.

**Risk:** these switches live in the repository settings, not in git, so a change to them is not visible in a PR review. If `SAFEOPS_CI_ENABLED` is deleted or changed on the main repository, every job is skipped and, as D3 says, skipped required checks count as passing. A PR where every check shows as skipped means the variable is missing.

### D5: Pinned versions and action SHAs

**Decision:**

- Third-party actions are pinned to a full commit SHA, with the version in a comment. This includes the actions used inside the two composite actions.
- Scanner images are pinned to an exact version (Semgrep, Trivy, Gitleaks, Hadolint), and the ZAP image is pinned by SHA256 digest.
- The workflow default `permissions` is `contents: read`. Each job asks for what it needs, and `security-events: write` is granted only to jobs that upload SARIF.
- Checkouts use `persist-credentials: false`.
- Scanners run as `docker run` of the pinned image rather than through a marketplace action, which removes a third-party action from the trusted code path.

**Why:** a moving tag in a security pipeline is a supply chain risk and makes results impossible to reproduce. This is also finding #23 in [SECURITY_AUDIT.md](SECURITY_AUDIT.md).

**Maintenance cost:** scanner versions are written in the workflow files, in [SCANS.md](SCANS.md) and, for Semgrep and Gitleaks, in `.pre-commit-config.yaml`. They must be bumped together, in a `chore/` PR.

### D6: Authenticated DAST with the ZAP Automation Framework

**Decision:** the DAST workflow runs ZAP against the application as a normal registered user, using an Automation Framework plan and the current OpenAPI specification. The ZAP container shares the network namespace of the running app container (`--network container:vampi-secure`).

**How it works:**

1. The workflow downloads and loads the image produced by `build`, then starts `vampi-secure` with `docker-compose.dast.yml` and `--no-build`. That override file uses the CI image, sets a longer token lifetime (`tokentimetolive: 3600`) and turns the rate limiter off, because ZAP would otherwise get mostly `429` responses and stop testing what is behind them. Production and dev keep the limiter on (#13).
2. It waits for the application to respond before preparing the scan.
3. It registers a dedicated scan account (`name1`) with a randomly generated password, then logs in to obtain an authentication token.
4. It checks the token against `GET /me`. If the request is not accepted with HTTP 200, the job stops rather than silently running an unauthenticated scan.
5. It creates a book using the scan user's token so that the scan has an authenticated resource to discover and exercise.
6. It renders the ZAP plan from `zap/plan.tmpl.yaml`, substituting the token, and runs `zap.sh -cmd -autorun`.
7. It adds two things to the run summary: the number of alert types and instances per ZAP risk level, and the HTTP status codes the app answered (a wall of 401 means the scan tested nothing). It uploads the HTML, JSON and Markdown reports as a 14-day artifact, and cleans up the rendered plan and the Compose environment.

**Security controls:**

- The ZAP container image is pinned by digest rather than a moving tag.
- The application `SECRET_KEY`, scan password and authentication token are generated for the run; the password and token are masked in GitHub Actions logs.
- The rendered plan contains the authentication token, so it is removed at the end of the job (`if: always()`) before the reports are uploaded.
- The workflow has only `contents: read` permission because it does not publish SARIF.
- The administrator credentials in the workflow environment are bootstrap credentials for the disposable CI application only; they are not used by ZAP. They must not be reused outside this isolated test environment.

**Why:** an unauthenticated scan cannot exercise endpoints that require a logged-in user. Validating the token before launching ZAP makes authentication failure explicit and prevents a misleading scan that appears successful but tests only public endpoints.

### D7: Reports and metrics are produced by every scan, gate or not

**Decision:** every scan job follows the same four steps:

1. **Scan once, never gate in the scan step.** The scan writes its full output to `scan-output/`. For Trivy, the JSON is the source of truth and the SARIF and text formats are derived from it with `trivy convert`, so there is no second scan.
2. **Report** (composite action `scan-report`, runs with `if: always()`): renames the files to `<tool>-<YYYY-MM-DD_HH_MM>.<ext>` (UTC), uploads them as the artifact `<tool>-report`, and uploads the SARIF to the Security tab under the category `<tool>`.
3. **Metrics:** a job summary step reads the timestamped JSON with `jq` and writes a table of findings per severity (per risk level for ZAP, per level for Hadolint) to the run summary.
4. **Gate:** a separate last step reads the same JSON and fails the job if the threshold is exceeded.

**Why:** the report and the metrics must exist even when the job fails, because a failing run is exactly when someone needs them. Splitting scan, report and gate also makes the threshold one readable line per job, and the reports are the evidence of remediation work the project must show.

**Limits:** the metrics are in the run summary and in the artifacts, not in a PR comment or a badge. Artifacts follow the repository retention setting, except ZAP (14 days).

### D8: Minutes budget: caching and parallel jobs

**Decision:**

- Scanner images are cached as `docker save` tarballs in the Actions cache by the `cached-image` composite action (key: the image reference). A hit is a `docker load`, a miss pulls once and saves.
- Independent jobs run in parallel, and each has a `timeout-minutes` so a hung job cannot burn minutes.
- The artifact that carries the image is kept for 1 day.

**Trade-off:** runner time is billed per job, so splitting the pipeline into many parallel jobs costs more total minutes than one sequential job. We accept it because the subject asks for small separated jobs under 10 minutes, and because the cache removes most of the per-job setup time.

**Not cached yet:** the ZAP image and the Gitleaks image are pulled on every run.

## 4. Required checks

These names go in the branch protection ruleset for `main` (see [CONTRIBUTING.md](../../CONTRIBUTING.md#6-branch-protection-rules)). A called workflow's check is named `<caller job> / <called job>`:

| Required check          |
| ----------------------- |
| `static / semgrep`      |
| `static / trivy-fs`     |
| `static / gitleaks`     |
| `static / hadolint`     |
| `build / build`         |
| `integration / integration` |
| `image-scan / scan`     |
| `image-tests / image-tests` |
| `dast / zap`            |

The names above are the ones shown in the job graph of a run in the Actions tab. A check only shows up in the ruleset's search box once it has run in the repository recently, so run the pipeline at least once before adding them.

## 5. Known limitations and future work

- **CD is not implemented.** Planned: `sec_cd.yml`, triggered by a version tag (`v*.*.*`) pushed on a commit of `main`, which checks that CI passed on that commit, builds and scans the image, publishes it to GHCR, generates the SBOM, signs the image keylessly with Cosign, attests the provenance, verifies the signature, and creates the release. See the CD section once it is written.
- **The Semgrep `--error` flag is stricter than the documented gate.** The scan step runs `semgrep scan --error`, which exits non-zero on any finding, whatever its severity. A WARNING-level finding therefore fails the scan step before the "fail on ERROR" gate step is reached. Either drop `--error` so the gate step decides, or document "any finding fails" as the policy.
- **The image scan does not use the Trivy ignore file.** `trivy-fs` reads `.trivyignore.yaml`; `image-scan` does not, so an accepted finding can still block the image scan. Pass the same file to both, or document why not.
- **DAST findings are reported, but they do not fail the job.** The workflow fails when the app or authentication setup fails, or when ZAP cannot complete. A successful run is not proof that the API has no vulnerabilities. Findings are in the ZAP reports and the run summary. Which ZAP rules or risk levels should fail the build is a separate policy decision (see [SECURITY_TESTING_TODO.md](SECURITY_TESTING_TODO.md)).
- **DAST coverage depends on the plan and OpenAPI specification.** Authenticated scanning exercises the API operations represented in the specification and configured in `zap/plan.tmpl.yaml`; it does not guarantee coverage of every application path or user role.
- **The scan uses one normal user account.** It does not establish coverage for administrator-only functionality or authorization differences between multiple roles.
- **`--ignore-unfixed` hides findings.** Both Trivy scans leave out vulnerabilities with no patched version. This is documented in [SCANS.md](SCANS.md); the reports do not show the full exposure.
- **No scan on pushes to feature branches** (D1). Revisit if the team grows.
- **The guard depends on repository settings** (D4): `SAFEOPS_CI_ENABLED` and the two timeout variables. Check them first if a PR shows every check as skipped, or if a job fails at startup on a `fromJSON` error.
- **Scanner versions are duplicated** between the workflows, [SCANS.md](SCANS.md) and `.pre-commit-config.yaml` (D5).
- **Jobs have no explicit `name:`.** Steps are named; jobs only have an id. Adding `name:` to jobs would also change the required check names in section 4.
- **Metrics are not shown on the PR itself.** They are in the run summary and the artifacts (D7).
- **Draft PRs run the full pipeline.** We could skip the heavy jobs on drafts if runner cost becomes a concern.
- **The tag mirror is lazy.** `mirror.yml` runs on pushes to `main` only, so a tag pushed alone reaches the school repository at the next push to `main` or a manual run.

## 6. Related docs

- [Scanning tools, versions and thresholds: SCANS.md](SCANS.md)
- [Findings from scans: SECURITY_AUDIT.md](SECURITY_AUDIT.md)
- [Security tests backlog: SECURITY_TESTING_TODO.md](SECURITY_TESTING_TODO.md)
- [Security mechanisms: SECURITY.md](../../SECURITY.md)