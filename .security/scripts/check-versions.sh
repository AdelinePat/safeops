#!/usr/bin/env bash
# Check that every pinned tool version in the repository matches
# .github/versions.env (the single source of truth).
#
# Checks:
#   1. PYTHON_IMAGE      == every "FROM python:..." in the Dockerfiles
#   2. Semgrep, Gitleaks == the "rev:" (or image tag) in .pre-commit-config
#   3. Pinned image refs written literally anywhere else (docs, scripts,
#      workflows) must match versions.env
#   4. No second definition of a *_VERSION / *_IMAGE variable outside
#      versions.env
#
# Exit codes: 0 = all consistent, 1 = mismatch found, 2 = script/setup error.
# Usage: bash .security/scripts/check-versions.sh   (from anywhere inside the repo)

set -euo pipefail

cd "$(git rev-parse --show-toplevel)"

VERSIONS=.github/versions.env
DOCKERFILES=(Dockerfile tests/integration/Dockerfile)
errors=0

fail() { echo "  FAIL  $*" >&2; errors=$((errors + 1)); }
ok()   { echo "  ok    $*"; }

[ -f "$VERSIONS" ] || { echo "$VERSIONS not found" >&2; exit 2; }

# Read one key from versions.env without executing the file.
get() {
  local value
  value=$(grep -E "^$1=" "$VERSIONS" | head -n1 | cut -d= -f2- || true)
  if [ -z "$value" ]; then
    echo "$1 is missing from $VERSIONS" >&2
    exit 2
  fi
  printf '%s' "$value"
}

# Drop the "v" in ":v1.2.3" so "gitleaks:v8.30.1" and "gitleaks:8.30.1" compare equal.
norm() { sed -E 's/:v([0-9])/:\1/' <<<"$1"; }

SEMGREP_VERSION=$(get SEMGREP_VERSION)
TRIVY_VERSION=$(get TRIVY_VERSION)
GITLEAKS_VERSION=$(get GITLEAKS_VERSION)
HADOLINT_VERSION=$(get HADOLINT_VERSION)
ZAP_IMAGE=$(get ZAP_IMAGE)
PYTHON_IMAGE=$(get PYTHON_IMAGE)

# ---------------------------------------------------------------------------
echo "1. Python base image in the Dockerfiles (expected: $PYTHON_IMAGE)"
for file in "${DOCKERFILES[@]}"; do
  if [ ! -f "$file" ]; then
    fail "$file not found"
    continue
  fi
  found=0
  # First non-flag word after FROM (skips --platform=...). Aliases like
  # "FROM builder" are ignored: only python:* images are compared.
  while read -r image; do
    case "$image" in
      python:*)
        found=1
        if [ "$image" = "$PYTHON_IMAGE" ]; then
          ok "$file: $image"
        else
          fail "$file: FROM $image (expected $PYTHON_IMAGE)"
        fi
        ;;
    esac
  done < <(awk 'toupper($1)=="FROM" { for (i = 2; i <= NF; i++) if ($i !~ /^--/) { print $i; break } }' "$file")
  [ "$found" -eq 1 ] || fail "$file: no FROM python:* line found"
done

# ---------------------------------------------------------------------------
PRECOMMIT=""
for candidate in .pre-commit-config.yaml .pre-commit-config.yml; do
  if [ -f "$candidate" ]; then PRECOMMIT=$candidate; break; fi
done

# rev: values of the repo block whose "repo:" line matches the regex $1
precommit_revs() {
  awk -v pat="$1" '
    /^[[:space:]]*-?[[:space:]]*repo:/ { repo = $0 }
    /^[[:space:]]*rev:/ && repo ~ pat {
      sub(/^[^:]*:[[:space:]]*/, "")
      sub(/[[:space:]]*#.*/, "")
      gsub(/[[:space:]"\047]/, "")
      print
    }' "$PRECOMMIT"
}

# $1 label, $2 repo-URL regex, $3 image-name regex, $4 expected version
check_precommit_tool() {
  local label=$1 repo_re=$2 image_re=$3 expected=$4 found=0 rev
  while read -r rev; do
    [ -n "$rev" ] || continue
    found=1
    if [ "${rev#v}" = "$expected" ]; then
      ok "$PRECOMMIT: $label rev $rev"
    else
      fail "$PRECOMMIT: $label rev is $rev (expected $expected)"
    fi
  done < <(precommit_revs "$repo_re")

  if [ "$found" -eq 0 ]; then
    # Local hook running Docker: the tag is checked by step 3.
    if grep -qE "${image_re}:v?[0-9]" "$PRECOMMIT"; then
      ok "$PRECOMMIT: $label pinned by image tag (checked in step 3)"
    else
      fail "$PRECOMMIT: no $label version found (no rev: and no image tag)"
    fi
  fi
}

echo "2. Pre-commit hooks (${PRECOMMIT:-no config found})"
if [ -z "$PRECOMMIT" ]; then
  fail ".pre-commit-config.yaml not found"
else
  check_precommit_tool "semgrep"  'semgrep'  'semgrep/semgrep'      "$SEMGREP_VERSION"
  check_precommit_tool "gitleaks" 'gitleaks' 'gitleaks/gitleaks'    "$GITLEAKS_VERSION"
fi

# ---------------------------------------------------------------------------
# Literal pinned references anywhere in tracked files, compared with the
# expected one. ${VAR} usages are not matched (the regex needs a digit).
# $1 label, $2 grep -E regex of the reference, $3 expected reference
sweep() {
  local label=$1 regex=$2 expected=$3 file lineno ref found=0
  while IFS=: read -r file lineno ref; do
    found=1
    if [ "$(norm "$ref")" = "$(norm "$expected")" ]; then
      ok "$file:$lineno $ref"
    else
      fail "$file:$lineno has $ref (expected $expected)"
    fi
  done < <(git grep -noE "$regex" -- . ':!.github/versions.env' ':!.security/scripts/check-versions.sh' || true)
  [ "$found" -eq 1 ] && return 0
  echo "  ok    no literal $label reference outside versions.env"
}

echo "3. Literal image references outside versions.env"
sweep "semgrep"  'semgrep/semgrep:v?[0-9][0-9A-Za-z.]*'            "semgrep/semgrep:$SEMGREP_VERSION"
sweep "trivy"    'aquasec/trivy:v?[0-9][0-9A-Za-z.]*'              "aquasec/trivy:$TRIVY_VERSION"
sweep "gitleaks" 'gitleaks/gitleaks:v?[0-9][0-9A-Za-z.]*'          "ghcr.io/gitleaks/gitleaks:v$GITLEAKS_VERSION"
sweep "hadolint" 'hadolint/hadolint:v?[0-9][0-9A-Za-z.]*'          "hadolint/hadolint:v$HADOLINT_VERSION"
sweep "zap"      'ghcr\.io/zaproxy/zaproxy@sha256:[0-9a-f]{64}'    "$ZAP_IMAGE"

# ---------------------------------------------------------------------------
echo "4. No second definition of a pinned version"
stray=$(git grep -nE '\b(SEMGREP|TRIVY|GITLEAKS|HADOLINT)_VERSION[[:space:]]*[=:][[:space:]]*[^[:space:]$]|\b(ZAP|PYTHON)_IMAGE[[:space:]]*[=:][[:space:]]*[^[:space:]$]' \
  -- . ':!.github/versions.env' ':!.security/scripts/check-versions.sh' || true)
if [ -n "$stray" ]; then
  while IFS= read -r line; do
    fail "defined outside versions.env: $line"
  done <<<"$stray"
else
  echo "  ok    versions are defined only in $VERSIONS"
fi

# ---------------------------------------------------------------------------
echo
if [ "$errors" -gt 0 ]; then
  echo "$errors version mismatch(es). Fix them, or update $VERSIONS and the others together." >&2
  exit 1
fi
echo "All pinned versions are consistent."