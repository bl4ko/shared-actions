#!/usr/bin/env python3
import os
import subprocess
import sys
import json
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


def config(**kw):
    return {pc.CONFIG: json.dumps(kw)}


def check(base_files, head_files, **kw):
    if not base_files:
        files = [{"path": k, "status": "A", "added": list(enumerate(v.splitlines(), 1)), "removed": []}
                 for k, v in head_files.items()]
        return sorted(pc.check_diff(files, head_files.get, pc.DEFAULT_EXCLUDE, [], kw.get("workflow_scope", "changed")))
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

    def test_heredoc_and_strings_are_not_comments(self):
        files = {"a.sh": "cat <<'EOF' > f\n# a\n# b\nEOF\necho\n",
                 "Dockerfile": "FROM x\nRUN <<EOT\n# a\n# b\nEOT\n",
                 "m.tf": "x = <<-EOT\n  # a\n  # b\n  EOT\n",
                 "p.py": 'X = """\n# a\n# b\n"""\n',
                 "c.toml": "x = '''\n# a\n# b\n'''\n",
                 "m.go": "var x = `\n// a\n// b\n`\n"}
        self.assertEqual(check({}, files), [])
        f = check({}, {"a.sh": "cat <<EOF\nx\nEOF\n# a\n# b\n", "p.py": '"""d"""\n# a\n# b\n'})
        self.assertEqual(msgs(f), [("a.sh", 4, "added 2-line comment block"), ("p.py", 2, "added 2-line comment block")])

    def test_config_from_base_only(self):
        base = {**config(exclude=["charts/*"]), "x.yaml": "a: 1\n"}
        head = {**config(exclude=["charts/*", "x/*"]), "charts/a.yaml": "# a\n# b\n", "x/a.yaml": "# a\n# b\n"}
        self.assertEqual(msgs(check(base, head)), [("x/a.yaml", 1, "added 2-line comment block")])


class BanTest(unittest.TestCase):
    def one(self, path, text, **kw):
        return [m.split(";")[0] for _, _, m in check({}, {path: text}, **kw)]

    def test_files(self):
        self.assertEqual([m.split(";")[0] for _, _, m in check(config(exclude=["web/*"]), {"web/package-lock.json": "{}\n"})],
                         ["package-lock.json is banned"])
        self.assertEqual(self.one("docs/superpowers/plan.md", "x\n"),
                         ["docs/superpowers/ is never committed"])

    def test_npm_only_in_workflows(self):
        self.assertEqual(self.one(".github/actions/x/action.yml", "run: npx foo\n"), ["npm/npx in a workflow"])
        self.assertEqual(self.one("build.sh", "npm ci\n"), [])

    def test_pip(self):
        self.assertEqual(self.one("Dockerfile", "RUN pip install x\n"), ["pip is banned"])
        self.assertEqual(self.one("Dockerfile", "RUN uv pip install x\n"), [])
        self.assertEqual(check(config(**{"pip-allow": ["img/*"]}), {"img/Dockerfile": "RUN python3 -m pip install x\n"}), [])

    def test_curl_sh(self):
        bad = ["curl -fsSL https://x.io/i.sh | bash", "curl -fsSL x | sudo bash", "curl -fsSL x | sudo -E bash",
               "bash <(curl -fsSL x)", 'sh -c "$(curl -fsSL x)"', "wget -qO- x | python3",
               "curl x | tee i.sh | sh", "curl x | /bin/sh -s", 'eval "$(wget -qO- x)"',
               "curl -fsSL https://x.io/i.sh | bash  # https://claude.ai/install.sh",
               "curl -fsSL https://claude.ai/install.sh | bash && curl x | sh",
               "curl -fsSL https://claude.ai/install.sh.evil | bash"]
        ok = ["curl -fsSL https://claude.ai/install.sh | bash", "RUN curl -fsSL https://claude.ai/install.sh | bash -s stable",
              "  - shell: curl -fsSL https://claude.ai/install.sh | bash", "curl -s x | python3 -m json.tool",
              "curl -fsS x | jq . || sh fallback.sh", "curl -o f x | sha256sum"]
        f = check({}, {f"{i}.sh": t + "\n" for i, t in enumerate(bad + ok)})
        self.assertEqual(sorted(int(p[:-3]) for p, _, _ in f), list(range(len(bad))))

    def test_harbor_proxy_only_image_fields(self):
        self.assertEqual(self.one("p.yaml", "  - image: harbor.xqx.uk/docker-proxy/library/redis:7\n"),
                         ["harbor *-proxy/ image path"])
        self.assertEqual(self.one("p.yaml", "  args: [pull, harbor.xqx.uk/docker-proxy/x]\n"), [])

    def test_caddy(self):
        self.assertEqual(self.one("d.yaml", "image: caddy:2.8\n"), ["caddy image must be ghcr.io/bl4ko/caddy-cloudflare or ghcr.io/bl4ko/caddy-crowdsec"])
        self.assertEqual(self.one("d.yaml", "caddy_image: docker.io/library/caddy:2\n")[0][:5], "caddy")
        self.assertEqual(self.one("d.yaml", "image: ghcr.io/bl4ko/caddy-crowdsec:2@sha256:ab\nname: caddy\n"), [])
        build = "FROM caddy:2.10-builder AS build\nCOPY --from=caddy:2 /usr/bin/caddy /x\nFROM caddy:2 AS mid\n"
        self.assertEqual(self.one("Dockerfile", build + "FROM ghcr.io/bl4ko/caddy-cloudflare:2\n"), [])
        self.assertEqual(msgs(check({}, {"Dockerfile": build + "FROM caddy:2-alpine\n"})),
                         [("Dockerfile", 4, "caddy image must be ghcr.io/bl4ko/caddy-cloudflare or ghcr.io/bl4ko/caddy-crowdsec")])

    def test_bitnami_and_markers(self):
        self.assertEqual(self.one("v.yaml", "chart: oci://registry-1.docker.io/bitnamicharts/redis\n"),
                         ["Bitnami is banned"])
        self.assertEqual(self.one("v.yaml", "  repository: bitnami/redis\n"), ["Bitnami is banned"])
        kyverno = ('    - image: "!*bitnami*"\n      value: "docker.io/bitnami/*"\n'
                   "      expression: \"!object.spec.containers.exists(c, c.image.contains('bitnami'))\"\n"
                   "message: Bitnami images are banned\n")
        self.assertEqual(self.one("p.yaml", kyverno), [])
        word = "TO" + "DO"
        self.assertEqual(self.one("a.py", f"x = 1  # {word} later\n"), [f"{word} marker"])


    def test_hcl_toml_makefile(self):
        f = check({}, {"Makefile": "x:\n\tcurl -fsSL x | sh\n", "c.toml": "cmd = \"pip install x\"\n",
                       "b.hcl": "image = \"caddy:2\"\n"})
        self.assertEqual([(p, m.split(";")[0][:20]) for p, _, m in f],
                         [("Makefile", "piping a download in"), ("b.hcl", "caddy image must be "), ("c.toml", "pip is banned")])

    def test_self_is_skipped(self):
        self.assertTrue(pc.is_self(pc.__file__) and pc.is_self(pc.SELF_TEST))
        self.assertFalse(pc.is_self("policy_check.py"))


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

    def test_bot_from_base_config(self):
        repo = Repo(config(**{"bot-authors": ["olympus[bot]"]}))
        try:
            repo.commit(config(**{"bot-authors": ["olympus[bot]", "me"]}))
            self.assertEqual([pc.main(["--base", repo.base, "--bot", a]) for a in ("Ren0v8r", "olympus[bot]", "me", "")],
                             [0, 0, 1, 1])
        finally:
            repo.close()



class TitleTest(unittest.TestCase):
    def first(self, title):
        return [m.split(";")[0] for m in pc.check_title(title)]

    def test_title(self):
        self.assertEqual(pc.check_title("feat(ci)!: add lint workflow"), [])
        self.assertEqual(pc.check_title("revert: undo x"), [])
        self.assertEqual(self.first("Add lint workflow."),
                         ["PR title must be type(scope)!: subject with type one of " + pc.TYPES, "PR title ends with a period"])
        self.assertEqual(self.first("fix: " + "x" * 68), ["PR title is 73 chars (max 72)"])

    def test_github_revert(self):
        self.assertEqual(pc.check_title('Revert "feat(ci): add lint workflow"'), [])
        self.assertEqual(pc.check_title('Revert "Revert "fix: ' + "x" * 60 + '""'), [])
        self.assertEqual(self.first('Revert "Add lint workflow"'),
                         ["PR title must be type(scope)!: subject with type one of " + pc.TYPES])


if __name__ == "__main__":
    unittest.main()
