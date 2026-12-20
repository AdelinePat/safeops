# ---------- Builder: install dependencies ----------
FROM python:3.12.16-alpine AS builder

# Upgrade Alpine OS packages to patched versions
RUN apk update && apk upgrade --no-cache

WORKDIR /build

# Isolated venv so everything we need is in ONE directory we can copy
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ---------- Runtime: app only, non-root ----------
FROM python:3.12.16-alpine AS runtime

# Upgrade Alpine OS packages to patched versions
RUN apk update && apk upgrade --no-cache

ARG UID=10001
RUN addgroup -S -g ${UID} vampi-user && adduser -S -u ${UID} -G vampi-user vampi-user

WORKDIR /vampi

# Bring over the installed deps (no pip, no build tooling)
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy app code, owned by the non-root user directly (replaces the separate chown layer)
COPY --chown=${UID}:${UID} . .

# hadolint ignore=DL3064
ENV tokentimetolive=60
ENV ENVIRONMENT=production
ENV SERVER_IP=0.0.0.0

# Liveness probe: GET / answers 200 as long as the Flask process serves requests (busybox wget ships with alpine)
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
  CMD ["/bin/sh", "-c", "wget -qO /dev/null http://127.0.0.1:5000/ || exit 1"]

# Remove pip from both the venv and the base image (last root-level action)
RUN /opt/venv/bin/python -m pip uninstall -y pip \
 && /usr/local/bin/python -m pip uninstall -y pip
 
USER ${UID}:${UID}
ENTRYPOINT ["python"]
CMD ["app.py"]