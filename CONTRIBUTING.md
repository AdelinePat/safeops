# Contributing

Nobody pushes directly to `main`. Every change goes through a dedicated branch and a Pull Request reviewed by another team member. Everything (commits, PRs, docs) is written in English.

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
5. The remote branch is deleted on GitHub. Clean up locally, then start the next change from a fresh branch:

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

The PR description is pre-filled by `.github/pull_request_template.md`. It has three sections:

- **What and why**: what changes and the reason.
- **How to test**: commands and the expected result.
- **Security impact**: new exposure, fixed vulnerability, new scan, or "none".

Review rules:

- At least one approval from someone other than the author.
- A PR with an empty or deleted template is not approved.
- Reviewers check that the change does what it says, adds no secret or new vulnerability, and that `README.md` and `SECURITY.md` stay up to date.
- Comments are resolved before merge.

Checklist before asking for a review:

- [ ] pre-commit hooks pass
- [ ] docs updated if behaviour changed
- [ ] new Trivy report added if the change affects security findings
- [ ] no secrets in the diff

## 5. Security rules

- Never commit secrets (tokens, passwords, keys, `.env` files). Use environment variables.
  If a secret is committed, revoke it first, then clean it from history.
- Install the pre-commit hooks once after cloning and never bypass them
  (`--no-verify` is forbidden):

    ```bash
    brew install pre-commit        # macOS
    sudo apt install pre-commit    # Debian/Ubuntu
    pre-commit install
    ```

- Scan reports go in `reports/` and are named `trivy-YYYY-MM-DD_HH-MM.txt`.
- The security mechanisms are documented in [SECURITY.md](SECURITY.md).

Check that everything works:

```bash
pre-commit run --all-files
```

### Secret scanning with Gitleaks

By default, secrets are detected by Gitleaks running in a Docker container
(`gitleaks-docker` hook). Nothing to install except Docker:

- Docker must be **running** when you commit (Docker Desktop on macOS/Windows,
  the daemon on Linux). Otherwise the hook fails with
  `Cannot connect to the Docker daemon`: start Docker and commit again.
- The first run pulls the image, so it needs network access and is slower.

### Switching to a local Gitleaks

If you prefer not to use Docker, there are two options. Edit the `gitleaks`
block in `.pre-commit-config.yaml`.

**Option A: let pre-commit build it (no install needed).** Change one line:

```yaml
- repo: https://github.com/gitleaks/gitleaks
  rev: v8.30.1
  hooks:
      - id: gitleaks # was: gitleaks-docker
```

The first run is slow (pre-commit downloads Go and builds Gitleaks), then it is cached.

**Option B: use a Gitleaks binary installed on your machine.** Install it:

```bash
# macOS
brew install gitleaks

# Arch Linux
sudo pacman -S gitleaks

# Debian/Ubuntu
# (not in the default apt repos on most versions, use the binary install below)

# Any Linux: download the binary from the releases page
VERSION=8.30.1
ARCH=x64                       # use arm64 on ARM machines (check with: uname -m)
curl -sSL "https://github.com/gitleaks/gitleaks/releases/download/v${VERSION}/gitleaks_${VERSION}_linux_${ARCH}.tar.gz" -o gitleaks.tar.gz
tar -xzf gitleaks.tar.gz gitleaks
sudo mv gitleaks /usr/local/bin/
rm gitleaks.tar.gz

# Check the install (all systems)
gitleaks version
```

Then replace the whole gitleaks block with a local hook:

```yaml
- repo: local
  hooks:
      - id: gitleaks-local
        name: Detect hardcoded secrets (local gitleaks)
        entry: gitleaks git --pre-commit --redact --staged --verbose
        language: system
        pass_filenames: false
```

With option B, the installed version is not pinned by the config, so
make sure it is not older than the version used by the team (`v8.30.1`).

Rules for any change to this block:

- It is a team-wide change: make it in a `chore/` branch and a reviewed PR,
  never as a local edit committed by accident.
- Do not disable the hook with `SKIP=...` or `--no-verify`.

## 6. Branch Protection Rules

The following branch protection rules must be enforced:

- **Pull Requests are mandatory:** All changes must be submitted through a Pull Request (PR), with at least one approval required before merging.
- **Force pushes are forbidden:** Force pushing is prohibited on all branches.
- **Direct commits to main are forbidden:** All changes targeting main must go through an approved Pull Request.
- **Branch deletion is forbidden:** The main branch must never be deleted.
