#!/usr/bin/env python3
import os
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import policy_check as pc  # noqa: E402

WF_OK = """name: ok
on:
  pull_request:
concurrency:
  group: x
  cancel-in-progress: true
jobs:
  a:
    runs-on: x
    timeout-minutes: 2
    steps:
      - run: |
          # shell comment
          # second shell comment
          echo hi
  b:
    uses: ./.github/workflows/r.yml
"""


class Repo:
    def __init__(self, files):
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = os.getcwd()
        os.chdir(self.tmp.name)
        self.git("init", "-q", "-b", "main")
        self.commit(files)
        self.base = self.git("rev-parse", "HEAD").strip()

    def git(self, *args):
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                   GIT_COMMITTER_EMAIL="t@t", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        return subprocess.run(["git", *args], check=True, capture_output=True, text=True, env=env).stdout

    def commit(self, files):
        for path, content in files.items():
            if content is None:
                os.remove(path)
                continue
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            with open(path, "w") as f:
                f.write(content)
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "c")

    def close(self):
        os.chdir(self.cwd)
        self.tmp.cleanup()


def check(base_files, head_files, **kw):
    repo = Repo(base_files)
    try:
        repo.commit(head_files)
        return pc.collect(repo.base, "HEAD", **kw)
    finally:
        repo.close()


def msgs(findings):
    return [(p, n, m.split(";")[0]) for p, n, m in findings]


class CommentTest(unittest.TestCase):
    def test_block_and_single(self):
        f = check({}, {"a.yml": "x: 1\n# one\n# two\ny: 2\n# lone\n"})
        self.assertEqual(msgs(f), [("a.yml", 2, "added 2-line comment block")])

    def test_yaml_block_scalar_is_not_comment(self):
        self.assertEqual(check({}, {"a.yaml": "s: |\n  # HELP x\n  # foo\n  # bar\nt: 1\n"}), [])

    def test_directives(self):
        files = {"Dockerfile": "# syntax=docker/dockerfile:1\n# check=error=true\nFROM x\n"
                               "# renovate: datasource=github-releases depName=a/b\nARG V=1\n",
                 "s.sh": "#!/bin/sh\n# shellcheck disable=SC2086\n# why\necho\n",
                 "m.go": "//go:build linux\n// SAFETY: fine\npackage m\n",
                 "m.sql": "-- +goose Up\n-- +goose StatementBegin\nselect 1;\n",
                 "p.py": "# SPDX-License-Identifier: MIT\n# noqa\n# HELP x y\n# TYPE x gauge\n"}
        self.assertEqual(check({}, files), [])

    def test_moved_and_reindented(self):
        base = {"a.py": "x = 1\n# keep this\n# and this\n"}
        head = {"a.py": "x = 1\n", "b.py": "def f():\n    # keep this\n    # and this\n    pass\n"}
        self.assertEqual(check(base, head), [])

    def test_existing_block_untouched(self):
        base = {"a.tf": "# one\n# two\nx = 1\n"}
        self.assertEqual(check(base, {"a.tf": "# one\n# two\nx = 2\n"}), [])

    def test_c_block_and_jinja(self):
        f = check({}, {"a.ts": "/*\n * doc\n */\nlet a = 1\n", "t.j2": "{# a #}\n{# b #}\nx\n",
                       "l.c.j2": "#include <a.h>\n#include <b.h>\n"})
        self.assertEqual(msgs(f), [("a.ts", 1, "added 3-line comment block")])

    def test_exclude(self):
        self.assertEqual(check({}, {"charts/x/a.yaml": "# a\n# b\n"}, exclude=["charts/*"]), [])


class BanTest(unittest.TestCase):
    def one(self, path, text, **kw):
        return [m.split(";")[0] for _, _, m in check({}, {path: text}, **kw)]

    def test_files(self):
        self.assertEqual(self.one("web/package-lock.json", "{}\n", exclude=["web/*"]),
                         ["package-lock.json is banned"])
        self.assertEqual(self.one("docs/superpowers/plan.md", "x\n"),
                         ["docs/superpowers/ is never committed"])

    def test_npm_only_in_workflows(self):
        self.assertEqual(self.one(".github/actions/x/action.yml", "run: npx foo\n"), ["npm/npx in a workflow"])
        self.assertEqual(self.one("build.sh", "npm ci\n"), [])

    def test_pip(self):
        self.assertEqual(self.one("Dockerfile", "RUN pip install x\n"), ["pip install is banned"])
        self.assertEqual(self.one("Dockerfile", "RUN uv pip install x\n"), [])
        self.assertEqual(self.one("img/Dockerfile", "RUN python3 -m pip install x\n", pip_allow=["img/*"]), [])

    def test_curl_sh(self):
        self.assertEqual(self.one("a.sh", "curl -fsSL https://x.io/i.sh | bash\n"),
                         ["piping a download into a shell is banned"])
        self.assertEqual(self.one("a.sh", "curl -fsSL https://claude.ai/install.sh | bash\n"), [])

    def test_harbor_proxy_only_image_fields(self):
        self.assertEqual(self.one("p.yaml", "  - image: harbor.xqx.uk/docker-proxy/library/redis:7\n"),
                         ["harbor *-proxy/ image path"])
        self.assertEqual(self.one("p.yaml", "  args: [pull, harbor.xqx.uk/docker-proxy/x]\n"), [])

    def test_caddy(self):
        self.assertEqual(self.one("d.yaml", "image: caddy:2.8\n"), ["caddy image must be ghcr.io/bl4ko/caddy-cloudflare or ghcr.io/bl4ko/caddy-crowdsec"])
        self.assertEqual(self.one("d.yaml", "caddy_image: docker.io/library/caddy:2\n")[0][:5], "caddy")
        self.assertEqual(self.one("d.yaml", "image: ghcr.io/bl4ko/caddy-crowdsec:2@sha256:ab\nname: caddy\n"), [])

    def test_bitnami_and_markers(self):
        self.assertEqual(self.one("v.yaml", "chart: oci://registry-1.docker.io/bitnamicharts/redis\n"),
                         ["Bitnami is banned"])
        word = "TO" + "DO"
        self.assertEqual(self.one("a.py", f"x = 1  # {word} later\n"), [f"{word} marker"])


class WorkflowTest(unittest.TestCase):
    def test_new_workflow(self):
        wf = "name: x\non: [push]\njobs:\n  a:\n    runs-on: x\n    steps:\n      - run: echo\n"
        f = msgs(check({}, {".github/workflows/x.yml": wf}))
        self.assertEqual(f, [(".github/workflows/x.yml", 1, "workflow has no top-level concurrency"),
                             (".github/workflows/x.yml", 4, "job 'a' has no timeout-minutes")])

    def test_ok_and_reusable(self):
        reusable = "on:\n  workflow_call:\n  schedule:\njobs:\n  a:\n    runs-on: x\n    timeout-minutes: 1\n"
        self.assertEqual(check({}, {".github/workflows/ok.yml": WF_OK, ".github/workflows/r.yml": reusable}), [])

    def test_changed_scope(self):
        old = "on: push\njobs:\n  a:\n    runs-on: x\n"
        head = {".github/workflows/o.yml": old.replace("x\n", "y\n")}
        self.assertEqual(len(check({".github/workflows/o.yml": old}, head)), 2)
        self.assertEqual(check({".github/workflows/o.yml": old}, head, workflow_scope="added"), [])


class TitleTest(unittest.TestCase):
    def test_title(self):
        self.assertEqual(pc.check_title("feat(ci)!: add lint workflow"), [])
        self.assertEqual(pc.check_title("revert: undo x"), [])
        self.assertEqual([m.split(";")[0] for m in pc.check_title("Add lint workflow.")],
                         ["PR title must be type(scope)!: subject with type one of " + pc.TYPES,
                          "PR title ends with a period"])
        self.assertEqual(pc.check_title("fix: " + "x" * 68)[0].split(";")[0], "PR title is 73 chars (max 72)")


if __name__ == "__main__":
    unittest.main()
