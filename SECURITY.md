# Security mechanisms

Known vulnerabilities of the application are listed in [README.md](README.md), section 6.

## Overview


| #   | Mechanism                   | Tool                                       | Runs         | Blocking |
| --- | --------------------------- | ------------------------------------------ | ------------ | -------- |
| 1   | File exclusion              | `.gitignore`                               | `git add`    | Yes      |
| 2   | `main` protection           | pre-commit (`no-commit-to-branch`), GitHub | Commit, push | Yes      |
| 3   | Config file validation      | pre-commit (`check-yaml`, `check-json`)    | Commit       | Yes      |
| 4   | Secret detection            | pre-commit (`gitleaks`)                    | Commit       | Yes      |
| 5   | Static code analysis (SAST) | Semgrep                                    | Manual       | No       |
| 6   | Vulnerability scan          | Trivy                                      | Manual       | No       |


Setup: see [CONTRIBUTING.md](CONTRIBUTING.md), section 5. Run every hook on the whole repository with:

```bash
pre-commit run --all-files
```

**Common limitation:** pre-commit hooks run locally. They do nothing if they are not installed, and `--no-verify` skips them.

## 1. File exclusion

- **Purpose:** keep sensitive or useless files (`.env`, keys, SQLite database, caches) out of the repository.
- **Method and tool:** filename pattern matching with `.gitignore`.
- **Limitations:** does not read file contents, ignores files that are already tracked, bypassed by `git add -f`.



## 2. `main` protection

- **Purpose:** prevent unreviewed code from reaching `main`.
- **Method and tool:** local branch check with the `no-commit-to-branch` hook, and GitHub branch protection (Pull Request and one approval required).
- **Limitations:** the hook only blocks local commits, not pushes. GitHub requires an approval but cannot guarantee the quality of the review.



## 3. Config file validation

- **Purpose:** prevent broken configuration files from being committed.
- **Method and tool:** syntax check with the `check-yaml` and `check-json` hooks.
- **Limitations:** checks syntax only. A valid file can still hold an insecure configuration.



## 4. Secret detection

- **Purpose:** prevent credential leaks (tokens, passwords, keys) in the Git history.
- **Method and tool:** pattern matching and entropy analysis of staged changes with the `gitleaks` hook (Gitleaks).
- **Limitations:** misses weak or unusual secrets, can raise false positives, does not scan existing history at commit time.



## 5. Static code analysis (SAST)

- **Purpose:** find vulnerabilities in the application code (SQL injection, broken authorization, weak authentication).
- **Method and tool:** static application security testing (SAST) with Semgrep and the custom rules in `.semgrep/`.
- **Limitations:** only finds what the rules describe, does not see runtime behaviour, must be run by hand.



## 6. Vulnerability scan

- **Purpose:** identify vulnerable dependencies, misconfigurations and exposed secrets.
- **Method and tool:** software composition analysis (SCA), misconfiguration and secret scanning with Trivy. Reports are saved in `reports/`.
- **Limitations:** detects known CVEs only, does not find flaws in the application logic, only valid at the date of the scan.



## First commit of the application code


| Hook | File | Problem | Fix  |
| ---- | ---- | ------- | ---- |
| TODO | TODO | TODO    | TODO |


