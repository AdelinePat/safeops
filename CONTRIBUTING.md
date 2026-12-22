# Contributing

We follow GitHub flow: `main` is the only long-lived branch, with no `develop` or release branch, and nobody pushes directly to it. Every change goes through a dedicated branch and a Pull Request reviewed by another team member. Everything (commits, PRs, docs) is written in English.

## 1. Workflow

```bash
git clone <repo-url> && cd <repo>
git checkout main && git pull                  # start from an up-to-date main
git checkout -b <prefix>/<short-description>   # one branch per change
# ...work, commit...
git push -u origin <prefix>/<short-description>
```

1. On GitHub, open a Pull Request from `<prefix>/<short-description>` to `main`.
2. Fill in the PR template.
3. Another team member reviews and approves it. All checks must be green.
4. The **author** merges, using a regular merge commit (no squash, no rebase).
5. GitHub deletes the remote branch. Clean up locally, then start the next change from a fresh branch:

```bash
git checkout main && git pull
git branch -d <prefix>/<short-description>
```

If `main` moves while your branch is open, merge it into your branch. Never rebase.

```bash
git checkout <prefix>/<short-description>
git pull --no-rebase origin main
```

## 2. Branch names

Format: `<prefix>/<short-description>`, lowercase, words separated by hyphens, one branch per task.

| Prefix     | Use                                   |
| ---------- | ------------------------------------- |
| `feat`     | New feature or new security mechanism |
| `fix`      | Bug or vulnerability fix              |
| `docs`     | Documentation only                    |
| `ci`       | GitHub Actions workflows              |
| `chore`    | Tooling, configuration, dependencies  |
| `refactor` | Code change with no behaviour change  |
| `test`     | Tests only                            |

Examples: `docs/inspection`, `feat/docker-compose`, `fix/jwt-secret`.

## 3. Commit messages

Format: `<prefix>: <description>`

- Same prefixes as branches, lowercase.
- Imperative verb, short and descriptive, no period at the end.
- No scope. Keep the branch prefix and the commit prefix consistent
  (`fix/jwt-secret` contains `fix: ...` commits).
- Every commit follows the convention, including small ones.
  No "wip" or "fix typo": write `docs: fix typo in readme` instead.
- One logical change per commit.

Examples:

- `docs: map application components and data flows`
- `chore: add initial trivy scan report`
- `fix: read secret key from environment`

Merge commits keep the default GitHub title (`Merge pull request #N from ...`). Do not edit it.

## 4. Pull Requests

The PR description is pre-filled by [the template](.github/pull_request_template.md). Fill in every section and tick the checklist before asking for a review.

| Section         | Write                                                        |
| --------------- | ------------------------------------------------------------ |
| What and why    | What changes, and the reason                                 |
| How to test     | Commands and the expected result                             |
| Security impact | New exposure, fixed vulnerability, new scan, or "none"       |

The reviewer checks that:

- the template is filled in, with a way to test the change;
- the change does what it says, and adds no secret or new vulnerability;
- the documentation is up to date. Each piece of information lives in one file, the others link to it: see the [documentation map](README.md#6-documentation-map).

## 5. Security rules

- Never commit secrets (tokens, passwords, keys, `.env` files). Use environment variables. If a secret is committed, revoke it first, then clean it from history.
- Install the pre-commit hooks once after cloning. Never bypass them with `--no-verify` or `SKIP=...`.
- Run the scan that found a vulnerability before and after the fix, so that the PR can show the effect: [SCANS.md](docs/security/SCANS.md).

Install pre-commit:

| System                     | Command                                                                                                       |
| -------------------------- | ------------------------------------------------------------------------------------------------------------- |
| macOS                      | `brew install pre-commit`                                                                                     |
| Debian, Ubuntu             | `sudo apt install pre-commit`                                                                                 |
| Fedora                     | `sudo dnf install pre-commit`                                                                                 |
| Arch Linux                 | `sudo pacman -S pre-commit`                                                                                   |
| Windows, any other system  | `uv tool install pre-commit`, with [uv](https://docs.astral.sh/uv/getting-started/installation/). It brings its own Python |

Then, from the project root:

```bash
pre-commit install             # once per clone
pre-commit run --all-files     # check that everything works
```

The first run is slow: pre-commit downloads and builds the tools, then keeps them in its cache. Docker is not needed. What each hook checks: [SECURITY.md](SECURITY.md#11-local-pre-commit).

## 6. Protection of main

Enforced by GitHub (`protect-main` and `no-force-push` rulesets):

| Rule                   | Setting                                                            |
| ---------------------- | ------------------------------------------------------------------ |
| Direct push            | Forbidden, every change goes through a PR                          |
| Approval               | 1, from someone other than the author                              |
| Review comments        | All resolved before the merge                                      |
| Merge method           | Merge commit only                                                  |
| Deletion               | Forbidden                                                          |
| Force push             | Forbidden, on every branch of the repository                       |
| Branch up to date      | Must contain the latest `main`, once required checks are listed    |
| Required checks        | List and status in [PIPELINE.md](docs/security/PIPELINE.md#4-required-checks) |
