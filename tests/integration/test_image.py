"""Image checks, no HTTP needed: IC-01, IC-02, IC-03 (findings #18, #19, #26, #33).

They run the image given by APP_IMAGE (default vampi:ci) with the docker CLI,
and are skipped when docker or the image is not available.
"""
import json
import os
import shutil
import subprocess

import pytest

IMAGE = os.environ.get("APP_IMAGE", "vampi:ci")


def docker(*args):
    return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=60)


@pytest.fixture(scope="module")
def image_config():
    if not shutil.which("docker"):
        pytest.skip("docker CLI not available")
    result = docker("image", "inspect", IMAGE)
    if result.returncode != 0:
        pytest.skip(f"image {IMAGE} not found: build it with `docker build -t {IMAGE} .`")
    return json.loads(result.stdout)[0]["Config"]


def run_in_image(entrypoint, *args):
    return docker("run", "--rm", "--network", "none", "--entrypoint", entrypoint, IMAGE, *args)


# IC-01: the container runs as UID 10001, not root (#18)
def test_ic01_container_runs_as_non_root(image_config):
    assert image_config["User"].split(":")[0] == "10001"
    result = run_in_image("id", "-u")
    assert result.stdout.strip() == "10001", result.stderr


# IC-02: no VCS data, secrets, database or test files baked into the image (#19)
@pytest.mark.parametrize("path", [".git", ".env", ".github", "tests", "requirements-dev.txt",
                                  "database/database.db", "reports", "scan-output"])
def test_ic02_unwanted_files_are_not_in_the_image(image_config, path):
    # .dockerignore patterns like reports/** keep an empty folder: only files count
    result = run_in_image("find", f"/vampi/{path}", "-type", "f")
    assert result.stdout.strip() == "", f"files from /vampi/{path} are in the image:\n{result.stdout}"


# IC-03: the image defines a HEALTHCHECK (#33)
def test_ic03_image_has_a_healthcheck(image_config):
    healthcheck = image_config.get("Healthcheck") or {}
    assert healthcheck.get("Test"), "no HEALTHCHECK in the image"


# #26: pip is removed from the final image
def test_pip_is_not_in_the_image(image_config):
    result = run_in_image("python", "-m", "pip", "--version")
    assert result.returncode != 0, result.stdout
