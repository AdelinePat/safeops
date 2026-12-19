"""Image checks, no HTTP needed: IC-01 to IC-04 (findings #18, #19, #26, #33).

They inspect the image given by APP_IMAGE (default vampi:ci) with the docker CLI.
Standard library only, so nothing has to be installed to run them:

    docker build -t vampi:ci .
    python3 -m unittest discover -s tests/image -v
"""
import json
import os
import subprocess
import unittest

IMAGE = os.environ.get("APP_IMAGE", "vampi:ci")

# never shipped: VCS data, secrets, CI files, tests, the database, scan reports (#19)
UNWANTED = (".git", ".env", ".github", "tests", "requirements-dev.txt",
            "database/database.db", "docs", "reports", "scan-output", "zap")


def docker(*args):
    return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=60)


def run_in_image(entrypoint, *args):
    return docker("run", "--rm", "--network", "none", "--entrypoint", entrypoint, IMAGE, *args)


class ImageTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        # a missing image is an error, not a skip: a green run must mean the image was checked
        result = docker("image", "inspect", IMAGE)
        if result.returncode != 0:
            raise RuntimeError(f"image {IMAGE} not found: build it with `docker build -t {IMAGE} .`")
        cls.config = json.loads(result.stdout)[0]["Config"]

    # IC-01: the container runs as UID 10001, not root (#18)
    def test_ic01_container_runs_as_non_root(self):
        self.assertEqual(self.config["User"].split(":")[0], "10001")
        result = run_in_image("id", "-u")
        self.assertEqual(result.stdout.strip(), "10001", result.stderr)

    # IC-02: no VCS data, secrets, database or test files baked into the image (#19)
    def test_ic02_unwanted_files_are_not_in_the_image(self):
        result = run_in_image("find", "/vampi", "-type", "f")
        self.assertEqual(result.returncode, 0, result.stderr)
        files = [line.removeprefix("/vampi/") for line in result.stdout.splitlines()]
        self.assertIn("app.py", files)  # the listing really is the application folder
        # .dockerignore patterns like reports/** keep an empty folder: only files count
        leaked = [f for f in files if any(f == path or f.startswith(path + "/") for path in UNWANTED)]
        self.assertEqual(leaked, [], f"files that must not be in the image: {leaked}")

    # IC-03: the image defines a HEALTHCHECK (#33)
    def test_ic03_image_has_a_healthcheck(self):
        test = (self.config.get("Healthcheck") or {}).get("Test")
        # ["NONE"] is what `HEALTHCHECK NONE` leaves: the check is disabled
        self.assertTrue(test and test != ["NONE"], "no HEALTHCHECK in the image")

    # IC-04: pip is removed from the final image (#26)
    def test_ic04_pip_is_not_in_the_image(self):
        result = run_in_image("python", "-m", "pip", "--version")
        self.assertNotEqual(result.returncode, 0, result.stdout)


if __name__ == "__main__":
    unittest.main()
