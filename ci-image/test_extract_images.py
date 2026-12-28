#!/usr/bin/env python3
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIGEST = "sha256:" + "a" * 64
VALUES = f"""\
image:
  registry: harbor.xqx.uk
  repository: infra/keycloak
  tag: "26.8.4@{DIGEST}"
sidecar:
  image:
    repository: ghcr.io/bl4ko/sidecar
    tag: 1.2.3
initContainers:
  - name: copy
    image: ghcr.io/bl4ko/init:1.0.0@{DIGEST}
env:
  - name: HOOK_IMAGE
    value: harbor.xqx.uk/infra/hook:2.0.0
  - name: URL
    value: https://example.com:8080/path
"""
EXPECTED = [
    f"ghcr.io/bl4ko/init:1.0.0@{DIGEST}",
    "ghcr.io/bl4ko/sidecar:1.2.3",
    "harbor.xqx.uk/infra/hook:2.0.0",
    f"harbor.xqx.uk/infra/keycloak:26.8.4@{DIGEST}",
]


def parser(workflow):
    with open(os.path.join(ROOT, ".github/workflows", workflow), encoding="utf-8") as f:
        body = f.read().split("extract_images.py\" <<'PYTHON'\n", 1)[1]
    lines = []
    for line in body.splitlines():
        if line.strip() == "PYTHON":
            return textwrap.dedent("\n".join(lines)) + "\n"
        lines.append(line)
    raise AssertionError(f"no parser in {workflow}")


class ExtractImages(unittest.TestCase):
    def run_parser(self, workflow, argument):
        with tempfile.TemporaryDirectory() as tmp:
            script = os.path.join(tmp, "extract_images.py")
            values = os.path.join(tmp, "values.yaml")
            with open(script, "w", encoding="utf-8") as f:
                f.write(parser(workflow))
            with open(values, "w", encoding="utf-8") as f:
                f.write(VALUES)
            result = subprocess.run(
                [sys.executable, script, argument],
                input=values.encode() + b"\0",
                cwd=tmp,
                capture_output=True,
            )
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        return result.stdout.decode().splitlines()

    def test_validate_images(self):
        self.assertEqual(self.run_parser("validate_images.yml", "0"), EXPECTED)
        self.assertEqual(
            self.run_parser("validate_images.yml", "1"),
            [image for image in EXPECTED if DIGEST in image],
        )

    def test_scan_images(self):
        rows = self.run_parser("scan_images.yml", "HEAD")
        self.assertEqual([row.split("\t")[0] for row in rows], EXPECTED)


if __name__ == "__main__":
    unittest.main()
