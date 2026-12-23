#!/usr/bin/env bash
# Check that an image published on GHCR was built and signed by this repository.
# Same three checks as .github/workflows/_cd-verify.yml, with nothing to install
# and no login: Cosign and Python run in Docker.
#
# Usage: ./.security/scripts/verify-image.sh [image]
#        default image: ghcr.io/adelinepat/safeops:latest
# Exit codes: 0 = the three proofs are valid, 1 = one is missing or invalid.

set -euo pipefail
export MSYS_NO_PATHCONV=1     # Git Bash on Windows: do not rewrite container paths

cd "$(git rev-parse --show-toplevel)"
source .github/versions.env   # provides COSIGN_VERSION and PYTHON_IMAGE

IMAGE="${1:-ghcr.io/adelinepat/safeops:latest}"
ISSUER=https://token.actions.githubusercontent.com

# Run Cosign. Its messages are only shown on the terminal when the check fails.
cosign() {
    local output
    output=$(docker run --rm -v "$PWD/scan-output:/work:ro" \
        "ghcr.io/sigstore/cosign/cosign:v${COSIGN_VERSION}" "$@" 2>&1) \
        || { echo "$output" >&2; return 1; }
    echo "$output"
}

# The workflow allowed to produce a proof, run on main or on a version tag.
signed_by() { echo "^https://github\.com/AdelinePat/safeops/\.github/workflows/$1\.yml@refs/(heads/main|tags/.+)$"; }

# One attestation per line, from the public GitHub API.
provenance_of() {
    docker run --rm --platform linux/amd64 "$PYTHON_IMAGE" python -c '
import json, sys, urllib.request
url = "https://api.github.com/repos/AdelinePat/safeops/attestations/" + sys.argv[1]
for item in json.load(urllib.request.urlopen(url))["attestations"]:
    print(json.dumps(item["bundle"]))
' "$1"
}

fail() { echo "FAIL  $*" >&2; exit 1; }

echo "Checking $IMAGE"
mkdir -p scan-output

# 1. Signature
signature=$(cosign verify "$IMAGE" \
    --certificate-oidc-issuer "$ISSUER" \
    --certificate-identity-regexp "$(signed_by _cd-sign)") || fail "signature"
[[ "$signature" =~ \"docker-manifest-digest\":\"(sha256:[0-9a-f]{64})\" ]] || fail "signature: no digest in the output"
digest="${BASH_REMATCH[1]}"
echo "ok    signature"

# The next checks use the digest: a tag could move in the meantime.
name="${IMAGE%@*}"
name="${name%:*}"

# 2. SBOM
cosign verify-attestation "$name@$digest" --type cyclonedx \
    --certificate-oidc-issuer "$ISSUER" \
    --certificate-identity-regexp "$(signed_by _cd-sbom)" > /dev/null || fail "SBOM"
echo "ok    SBOM"

# 3. Build provenance
bundles=$(provenance_of "$digest") || fail "build provenance: no attestation found"
valid=false
while IFS= read -r bundle; do
    echo "$bundle" > scan-output/provenance.json
    if cosign verify-blob-attestation --bundle /work/provenance.json --type slsaprovenance1 \
        --digest "${digest#sha256:}" --digestAlg sha256 \
        --certificate-oidc-issuer "$ISSUER" \
        --certificate-identity-regexp "$(signed_by _cd-provenance)" > /dev/null; then
        valid=true
        break
    fi
done <<<"$bundles"
[ "$valid" = true ] || fail "build provenance"
echo "ok    build provenance"

echo "Verified: $name@$digest"
