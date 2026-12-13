# No need for multistage image since we don't remove anything from the earlier step
FROM python:3.12.16-alpine
# Create a user with an UID so we can use the numeric UID later and prove it's non root - use of a high UID to avoid collision with a potential existing user
ARG UID=10001
RUN addgroup -S -g ${UID} vampi-user && adduser -S -u ${UID} -G vampi-user vampi-user

WORKDIR /vampi

COPY requirements.txt .
# Silence warning as it doesn't apply to image: "Running pip as the 'root' user can result in broken permissions and conflicting behaviour with the system package manager"
ENV PIP_ROOT_USER_ACTION=ignore
RUN pip install --no-cache-dir -r requirements.txt && pip uninstall -y pip

# dockerignore ignore unwanted files
COPY . . 

# database/ is a package (has __init__.py), so it exists at build time
RUN chown ${UID}:${UID} /vampi/database

# hadolint ignore=DL3064
ENV tokentimetolive=60
ENV ENVIRONMENT=production
ENV SERVER_IP=0.0.0.0

# Liveness probe: GET / answers 200 as long as the Flask process serves requests (busybox wget ships with alpine)
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
  CMD ["/bin/sh", "-c", "wget -qO /dev/null http://127.0.0.1:5000/ || exit 1"]

USER ${UID}:${UID}
ENTRYPOINT ["python"]
CMD ["app.py"]