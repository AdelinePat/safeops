# Checking the published image

How to check, before running it, that the image on GHCR really comes from this repository. Needs Docker only: nothing to install, no login.

From the repository root:

```bash
./.security/scripts/verify-image.sh            # ghcr.io/adelinepat/safeops:latest
./.security/scripts/verify-image.sh <image>    # another tag or digest
```

A valid image gives:

```
ok    signature
ok    SBOM
ok    build provenance
Verified: ghcr.io/adelinepat/safeops@sha256:...
```

- **What each proof guarantees:** [SECURITY.md](../../SECURITY.md#13-on-the-published-image-cd).
- **`FAIL`:** the script stops on the first proof that is missing or invalid. Do not run the image.
- **Accepted origin:** only the CD run on `main` or on a Git tag. An image published from another branch fails, even if it is signed.
- **Exact commands:** in [verify-image.sh](../../.security/scripts/verify-image.sh).
