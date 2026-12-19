# CI/CD pipeline

This document describes what the GitHub Actions pipeline runs, when it runs, and why it is built this way. Tool versions and local scan commands are in [SCANS.md](SCANS.md). Findings are tracked in [SECURITY_AUDIT.md](SECURITY_AUDIT.md).

## 1. Overview

**Workflow:** GitHub flow. There is one long-lived branch, `main`, which is protected. Every change reaches it through a pull request (PR) that needs one approval from someone else. There is no `develop` or release branch.

**Pipeline:** one entry workflow, `.github/workflows/ci.yaml`, which calls four reusable workflows:

```mermaid
flowchart LR
    static["static<br/>(semgrep, trivy-fs, gitleaks, hadolint)"]
    build["build<br/>(build image once, export as artifact)"]
    scan["image-scan<br/>(Trivy on the image)"]
    dast["dast<br/>(authenticated ZAP API scan)"]
    build --> scan
    build --> dast
```

| Reusable workflow  | Job(s)                                        | Role                                                                                                                                                        |
| ------------------ | --------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `_scan-static.yml` | `semgrep`, `trivy-fs`, `gitleaks`, `hadolint` | Static analysis of the repository. No image needed.                                                                                                         |
| `_build-image.yml` | `build`                                       | Builds the image once and uploads it as a workflow artifact.                                                                                                |
| `_scan-image.yml`  | image scan job                                | Loads the artifact and scans it with Trivy.                                                                                                                 |
| `_dast.yml`        | `zap`                                         | Loads the artifact, starts the app with Docker Compose, and runs an authenticated ZAP Automation Framework scan against it using the OpenAPI specification. |

`static` and `build` start in parallel. `image-scan` and `dast` wait for `build` and then run in parallel.

The DAST workflow is reusable (`workflow_call`). It downloads and loads the image built earlier in the pipeline; it does not build a second image.

## 2. What runs when

| Event                                                                     | Workflow  | Jobs                                                          |
| ------------------------------------------------------------------------- | --------- | ------------------------------------------------------------- |
| Push to a feature branch, no PR                                           | none      | nothing (see D1)                                              |
| PR targeting `main` (opened, and on every new commit)                     | `ci.yaml` | `static`, `build`, `image-scan`, `dast`                       |
| Push to `main` (the merge)                                                | `ci.yaml` | `static`, `build`, `image-scan`, `dast`                       |
| Manual run (`workflow_dispatch`)                                          | `ci.yaml` | `static`, `build`, `image-scan`, `dast`, on the chosen branch |
| Any event where `SAFEOPS_CI_ENABLED` is not `true` (school mirror, forks) | none      | everything skipped (see D4)                                   |

Since `main` only receives merged PRs, the run on `main` is not a second review. It gives a baseline: GitHub Code Scanning compares PR alerts to the results of the default branch, so without it every alert would look new.

### What each job checks, and when it fails the job

| Job          | Tool                            | Scope                               | Fails the job when                                                 |
| ------------ | ------------------------------- | ----------------------------------- | ------------------------------------------------------------------ |
| `semgrep`    | Semgrep + `.semgrep/` rules     | Source code                         | a finding of severity ERROR                                        |
| `trivy-fs`   | Trivy (vuln, misconfig, secret) | Repository files                    | a fixable HIGH or CRITICAL finding                                 |
| `gitleaks`   | Gitleaks                        | Full git history                    | any leak found                                                     |
| `hadolint`   | Hadolint                        | Dockerfile                          | a warning or worse                                                 |
| `image-scan` | Trivy (vuln, secret)            | Built image                         | a fixable CRITICAL finding                                         |
| `dast`       | OWASP ZAP Automation Framework  | Running app, using the OpenAPI spec | the app or authentication setup fails, or the scan cannot complete |

Static results are uploaded as SARIF to the GitHub Security tab, one category per tool. ZAP reports are uploaded as a workflow artifact (14 days) and added to the run summary.

These thresholds are the CI ones. The commands in [SCANS.md](SCANS.md) are for local runs while fixing a finding and are less strict on purpose (no exit code, no severity filter for Trivy).

## 3. Decisions and trade-offs

### D1: PR-only triggers, no scan on feature branch pushes

**Decision:** the pipeline runs on PRs to `main` and on pushes to `main`. A push to a feature branch without a PR runs nothing.

**Options considered:**

1. Pipeline for PRs only (chosen).
2. Add a second workflow (`ci-branches.yml`) running `static` on every push outside `main`, to catch issues earlier.

**Why we chose option 1:**

- **It would not prevent exposure.** Every commit is mirrored to the school repository. A secret found by a branch-push scan is already on two remotes and must be rotated anyway. The scan would only tell us sooner.
- **The early-feedback need is already covered locally.** The pre-commit hooks already run Gitleaks, `detect-private-key` and Semgrep before a commit exists (see [SECURITY.md](../../SECURITY.md)). The Semgrep hook uses the same version, rules and severity threshold as the CI job. That is cheaper and earlier than any CI run.
- **Duplication.** Once a PR is open, each commit would trigger `static` twice (branch push and `pull_request`) for the same code, and two trigger files would need to stay in sync.
- **Only the PR run can be enforced.** Branch protection requires checks from the PR run. A push-time scan would be informational only.
- **The window is short.** In GitHub flow a branch exists to become a PR. Opening a draft PR early gives the same feedback from `ci.yaml`, with no extra workflow.

**Trade-off we accept:** someone who pushes a branch without opening a PR gets no automated feedback until the PR exists. Local hooks are the only control until then, and they can be skipped with `--no-verify` (see the limitation in [SECURITY.md](../../SECURITY.md)). CI is the control that cannot be skipped.

**Revisit if:** the team grows, runner minutes stop being a constraint, or branches start living long without PRs.

### D2: Build the image once, scan and test the same artifact

**Decision:** `build` creates the image, exports it with `docker save`, and uploads it as an artifact. `image-scan` and `dast` download it and `docker load` it. Docker Compose in the DAST job runs with `--no-build`, so it fails if the image is missing instead of silently rebuilding.

**Why:**

- **Same bytes.** Trivy and ZAP check exactly the same image, not two builds that could differ (unpinned packages, a moving base tag).
- **Less compute.** One build instead of two.
- **Ready for publishing.** Later we can promote this same image to GHCR instead of rebuilding it.

**Measured effect:** total run time went from 1m37 (two parallel builds) to 2m02 (build, transfer, then scans). We save compute minutes, not waiting time: the old layout built in parallel, the new one adds a serial step and the artifact transfer. We keep the change for the guarantee above. The time gap should shrink as the build gets heavier.

### D3: No gate job, required checks listed individually

**Decision:** branch protection lists each required job by name. There is no aggregating `gate` job.

**Why:** the pipeline decides what runs from its triggers and conditions. A job that is skipped because its condition was not met is not a failure, and GitHub counts a skipped required check as passing. A gate that fails on skipped jobs would contradict that, and a gate that tolerates skips adds a job and a rule for little value.

**Consequence:** `build` must be in the required list. Without it, `build` failing would skip `image-scan` and `dast`, those skips would count as passing, and a PR with a broken build could be merged.

**Cost:** if a job is renamed, the required check must be renamed in the ruleset too. A gate job would have hidden that.

### D4: Opt-in switch, nothing runs on the school mirror

**Decision:** `static` and `build` have `if: vars.SAFEOPS_CI_ENABLED == 'true'`. `image-scan` and `dast` inherit it through `needs: build`. The variable is defined as a repository variable (Settings, Secrets and variables, Actions, Variables) on the GitHub repository only.

**Why:** an action mirrors every commit to the school repository, which uses self-hosted runners. The mirror copies commits, not repository settings, so on the school repository the variable does not exist and the condition is `false`. The condition is evaluated by GitHub before any runner is assigned, so the jobs show as skipped and nothing executes on the school infrastructure. The default is "do nothing". The switch also survives renaming or transferring the repository, and forks do not inherit it either. A fork that wants to run the pipeline has to define the variable itself.

**Risk:** the switch lives in the repository settings, not in git, so a change to it is not visible in a PR review. If the variable is deleted or changed on the main repository, every job is skipped and, as D3 says, skipped required checks count as passing. A PR where every check shows as skipped means the variable is missing.

### D5: Pinned versions and action SHAs

**Decision:**

- Third-party actions are pinned to a full commit SHA, with the version in a comment.
- Scanner images are pinned to an exact version (Semgrep, Trivy, Gitleaks, Hadolint), and the ZAP image is pinned by SHA256 digest.
- Workflow `permissions` default to `contents: read`. `security-events: write` is granted only to jobs that upload SARIF.
- Checkouts use `persist-credentials: false`.

**Why:** a moving tag in a security pipeline is a supply chain risk and makes results impossible to reproduce. This is also finding #23 in [SECURITY_AUDIT.md](SECURITY_AUDIT.md).

**Maintenance cost:** scanner versions are written in the workflow files, in [SCANS.md](SCANS.md) and, for Semgrep and Gitleaks, in `.pre-commit-config.yaml`. They must be bumped together, in a `chore/` PR.

### D6: Authenticated DAST with the ZAP Automation Framework

**Decision:** the DAST workflow runs ZAP against the application as a normal registered user, using an Automation Framework plan and the current OpenAPI specification. The ZAP container uses the same application network as the running app.

**How it works:**

1. The workflow downloads and loads the image produced by `build`, then starts `vampi-secure` with the DAST Docker Compose configuration and `--no-build`.
2. It waits for the application to respond before preparing the scan.
3. It registers a dedicated scan account (`name1`) with a randomly generated password, then logs in to obtain an authentication token.
4. It checks the token against `GET /me`. If the request is not accepted with HTTP 200, the job stops rather than silently running an unauthenticated scan.
5. It creates a book using the scan user's token so that the scan has an authenticated resource to discover and exercise.
6. It renders the ZAP Automation Framework plan from `zap/plan.tmpl.yaml`, substituting the token, and runs `zap.sh -cmd -autorun`.
7. It adds the ZAP Markdown report and observed application status codes to the GitHub Actions run summary, uploads the HTML, JSON and Markdown reports as a 14-day artifact, and cleans up the rendered plan and Compose environment.

**Security controls:**

- The ZAP container image is pinned by digest rather than a moving tag.
- The application `SECRET_KEY`, scan password and authentication token are generated for the run; the password and token are masked in GitHub Actions logs.
- The rendered plan contains the authentication token, so it is removed at the end of the job and is not included in the uploaded report artifact.
- The workflow has only `contents: read` permission because it does not need to publish SARIF.
- The administrator credentials in the workflow environment are bootstrap credentials for the disposable CI application only; they are not used by ZAP. They must not be reused outside this isolated test environment.

**Why:** an unauthenticated scan cannot exercise endpoints that require a logged-in user. Validating the token before launching ZAP makes authentication failure explicit and prevents a misleading scan that appears successful but tests only public endpoints.

## 4. Required checks

These names go in the branch protection ruleset for `main` (see [CONTRIBUTING.md](../../CONTRIBUTING.md#6-branch-protection-rules)). A called workflow's check is named `<caller job> / <called job>`:

| Required check      |
| ------------------- |
| `static / semgrep`  |
| `static / trivy-fs` |
| `static / gitleaks` |
| `static / hadolint` |
| `build / build`     |
| `image-scan / scan` |
| `dast / zap`        |

The names above are the ones shown in the job graph of a run in the Actions tab. A check only shows up in the ruleset's search box once it has run in the repository recently, so run the pipeline at least once before adding them.

## 5. Known limitations and future work

- **DAST findings are reported, but the workflow's failure policy must be checked against the Automation Framework plan.** The workflow fails when the app or authentication setup fails, or when ZAP cannot complete. Do not interpret a successful scan as proof that the API has no vulnerabilities unless the plan and job explicitly enforce the required alert thresholds. Findings are available in the ZAP reports and the run summary. Define which ZAP rules or risk levels should fail the build as a separate policy decision.
- **DAST coverage depends on the plan and OpenAPI specification.** Authenticated scanning exercises the API operations represented in the specification and configured in `zap/plan.tmpl.yaml`; it does not guarantee coverage of every application path or user role.
- **No publishing yet.** Planned: a final job that pushes the image to GHCR, tagged with the commit SHA, only on `main` and only if every check passed.
- **No scan on pushes to feature branches** (D1). Revisit if the team grows.
- **The guard depends on a repository setting** (D4). If `SAFEOPS_CI_ENABLED` is deleted or not `true` on the main repository, all jobs are skipped and required checks pass. Check the variable first if a PR shows every check as skipped.
- **Scanner versions are duplicated** between the workflows, [SCANS.md](SCANS.md) and `.pre-commit-config.yaml` (D5).
- **Draft PRs run the full pipeline.** We could skip the heavy jobs on drafts if runner cost becomes a concern.
- **The scan uses one normal user account.** It does not currently establish coverage for administrator-only functionality or authorization differences between multiple roles.

## 6. Related docs

- [Scanning tools, versions and thresholds: SCANS.md](SCANS.md)
- [Findings from scans: SECURITY_AUDIT.md](SECURITY_AUDIT.md)
- [Security mechanisms: SECURITY.md](../../SECURITY.md)
