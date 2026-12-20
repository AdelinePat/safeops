#!/usr/bin/env bash

# Run from the repo root, whatever directory the script is launched from
cd "$(git rev-parse --show-toplevel)"

# Step 1: variables
source .github/versions.env   # provides ZAP_IMAGE (and the other pinned versions)
DATE=$(date +%F_%H-%M)
SCAN="${1:-help}"

function trivy_fs() {
    docker run --rm \
    -v "$PWD:/src" \
    -v trivy-cache:/root/.cache/ \
    -w /src \
    aquasec/trivy:${TRIVY_VERSION} \
    fs \
        --scanners vuln,misconfig,secret \
        --ignorefile .security/.trivyignore.yaml \
        --format table \
        --output "reports/trivy-${DATE}.txt" \
        .
}

function trivy_image() {
    mkdir -p scan-output

    # 1. Build the image (same tag as in CI)
    # docker build -t vampi:ci .
    docker build \
    --platform linux/amd64 \
    --no-cache \
    -t vampi:ci .

    # 2. Scan it. The Docker socket lets Trivy read the local image.
    docker run --rm \
    -v /var/run/docker.sock:/var/run/docker.sock \
    -v trivy-cache:/root/.cache/ \
    -v "$PWD:/work" -w /work \
    aquasec/trivy:${TRIVY_VERSION} \
    image \
        --scanners vuln,misconfig,secret \
        --severity HIGH,CRITICAL \
        --image-config-scanners secret \
        --ignore-unfixed \
        --exit-code 1 \
        --format table \
        --output scan-output/trivy-image-${DATE}.txt \
        vampi:ci
}


function semgrep() {
    mkdir -p scan-output

    echo "Custom Semgrep rules:"
    ls -la ./.security/.semgrep

    docker run --rm -v "$PWD:/src" -w /src \
        semgrep/semgrep:${SEMGREP_VERSION} \
        semgrep scan \
        --config p/python \
        --config p/flask \
        --config p/dockerfile \
        --config p/github-actions \
        --config p/secrets \
        --config p/owasp-top-ten \
        --config ./.security/.semgrep \
        --sarif \
        -o scan-output/semgrep-${DATE}.sarif \
        .
}

function gitleaks() {
    mkdir -p scan-output

    docker run --rm \
    -v "$PWD:/repo" \
    ghcr.io/gitleaks/gitleaks:v${GITLEAKS_VERSION} \
    git /repo --redact --verbose \
    --report-format json --report-path /repo/scan-output/gitleaks-history-${DATE}.json
}

function hadolint() {
    docker run --rm -i hadolint/hadolint:v${HADOLINT_VERSION} hadolint --failure-threshold warning - < Dockerfile
}


function zap_scan() {
    chmod +x docs/zap_scan.sh
    ./.security/scripts/zap_scan.sh $DATE
}

function actionlint() {
    docker run --rm -v "$PWD:/repo" -w /repo rhysd/actionlint:${ACTIONLINT_VERSION}
}

function check_versions() {
    chmod +x ./.security/scripts/check-versions.sh
    ./.security/scripts/check-versions.sh
}


show_help() {
    cat << EOF
Security Scan Runner
===================

Run local security scans using Docker.

USAGE:
    $0 <command>

AVAILABLE COMMANDS:

    trivy-fs        Scan repository files for vulnerabilities,
                    misconfigurations and secrets.

    trivy-image     Scan the built Docker image for vulnerabilities
                    and secrets.

    semgrep         Run static application security analysis (SAST).

    gitleaks        Scan the working tree for exposed secrets.

    hadolint        Lint Dockerfiles for best practices and issues.

    zap             Run dynamic application security testing (DAST)
                    against the API using OWASP ZAP.

    actionlint      Validate GitHub Actions workflow files.

    check-versions   Check duplicate declaration of tool versions

    all             Run all available security scans.

OPTIONS:

    help            Display this help message.
    --help
    -h

EXAMPLES:

    # Scan repository files
    $0 trivy-fs

    # Scan the Docker image
    $0 trivy-image

    # Search for exposed secrets
    $0 gitleaks

    # Run all scans
    $0 all

NOTES:

    - Run commands from the repository root.
    - Docker is required.
    - Tool versions are centralized in .github/versions.env.
    - Trivy reports are saved in reports/.
    - Other scan outputs are saved in scan-output/.

EOF
}

case "$SCAN" in
    trivy-fs)
        trivy_fs
        ;;
    trivy-image)
        trivy_image
        ;;
    semgrep)
        semgrep
        ;;
    gitleaks)
        gitleaks
        ;;
    hadolint)
        hadolint
        ;;
    zap)
        zap_scan
        ;;
    actionlint)
        actionlint
        ;;
    check-versions)
        check_versions
        ;;
    all)
        trivy_fs
        trivy_image
        semgrep
        gitleaks
        hadolint
        zap_scan
        actionlint
        ;;
    help|--help|-h)
        show_help
        exit 0
        ;;
    *)
        echo "Error: Unknown command '$SCAN'"
        echo "Run '$0 help' to see available commands."
        exit 1
        ;;
esac
