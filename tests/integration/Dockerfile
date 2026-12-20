FROM python:3.12.16-alpine

# Upgrade Alpine OS packages to patched versions
RUN apk update && apk upgrade --no-cache

ENV PYTHONDONTWRITEBYTECODE=1 \
PIP_NO_CACHE_DIR=1

ARG UID=10001
RUN addgroup -S -g ${UID} tester && adduser -S -u ${UID} -G tester tester

WORKDIR /tests
COPY requirements-dev.txt .
RUN pip install --no-cache-dir -r requirements-dev.txt && pip uninstall -y pip

USER ${UID}:${UID}
# the tests are mounted, not copied: editing one needs no rebuild.
# no cache provider: the mount is read-only.
ENTRYPOINT ["pytest", "-p", "no:cacheprovider"]
CMD ["-m", "not ratelimit"]