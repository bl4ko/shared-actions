#!/usr/bin/env python3
import argparse
import fnmatch
import os
import re
import subprocess
import sys
from collections import Counter

HASH_EXT = {".yml", ".yaml", ".sh", ".bash", ".py"}
C_EXT = {".c", ".h", ".cc", ".cpp"}
TF_EXT = {".tf", ".tfvars"}
SLASH_EXT = {".go", ".rs", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".swift"}
DEFAULT_EXCLUDE = ["*.min.js", "vendor/*", "*/vendor/*", "node_modules/*", "*/node_modules/*"]
YAML_RE = re.compile(r"\.ya?ml(\.j2)?$")
WORKFLOW_RE = re.compile(r"^\.github/workflows/[^/]+\.ya?ml$")
ACTION_RE = re.compile(r"(^|/)action\.ya?ml$")
BLOCK_SCALAR_RE = re.compile(r"(^|[:-])\s*[|>][1-9]?[-+]?[1-9]?\s*(#.*)?$")
MARKER_RE = re.compile(r"^(#+|//+|/\*+|\*+/?|--)\s*")
DIRECTIVE_RE = re.compile(
    r"^(renovate:|syntax=|escape=|check=|yaml-language-server:|shellcheck\s|hadolint\s|yamllint\s"
    r"|noqa|#?nosec|type:\s*ignore|pylint:|ruff:|fmt:\s|isort:|tflint-ignore|trivy:ignore|checkov:skip"
    r"|zizmor:|gitleaks:allow|-\*-|HELP\s|TYPE\s|go:|\+build|\+goose|SAFETY:|nolint|eslint-|@ts-"
    r"|swiftlint:|biome-ignore|prettier-ignore|SPDX-|v\d+(\.\d+)*\S*$)"
)
LOCKFILES = {"package-lock.json", "yarn.lock"}
SUPERPOWERS_RE = re.compile(r"(^|/)docs/superpowers/")
NPM_RE = re.compile(r"\bnpm\s+(i|install|ci)\b|\bnpx\s")
PIP_RE = re.compile(r"(?<!uv )\bpip3?\s+install\b")
CURL_SH_RE = re.compile(r"\b(curl|wget)\b[^|]*\|\s*(sudo\s+)?(ba|z)?sh\b")
CURL_SH_ALLOW = ("https://claude.ai/install.sh",)
HARBOR_PROXY_RE = re.compile(r"^\s*(-\s+)?image:\s*[\"']?harbor\.xqx\.uk/[\w.-]+-proxy/")
IMAGE_CONTEXT_RE = re.compile(
    r"^\s*(-\s+)?[\w.-]*image\s*[:=]|^\s*FROM\s|--from=|\b(docker|podman|nerdctl)\s+(run|pull)\b", re.I
)
CADDY_RE = re.compile(r"(?<![\w./-])((?:[\w.-]+(?::\d+)?/)*caddy(?:-[\w-]+)?)(?=[:@\s\"']|$)")
CADDY_OK_RE = re.compile(r"^ghcr\.io/bl4ko/caddy-(cloudflare|crowdsec)$")
CLOUDSMITH_CADDY = "dl.cloudsmith.io/public/caddy"
BITNAMI_RE = re.compile(r"bitnami", re.I)
MARKER_WORD_RE = re.compile(r"\b(TO[D]O|FIX[M]E|HA[C]K)\b")
TYPES = "feat|fix|docs|style|refactor|test|chore|perf|ci|build|revert"
TITLE_RE = re.compile(rf"^({TYPES})(\([^()]+\))?!?: \S")
TITLE_MAX = 72

MSG = {
    "comment": "added {n}-line comment block; keep at most one line for a non-obvious why, put rationale in the PR description",
    "lockfile": "{name} is banned; use pnpm (pnpm-lock.yaml)",
    "superpowers": "docs/superpowers/ is never committed; delete it and add it to .gitignore",
    "npm": "npm/npx in a workflow; use pnpm install --frozen-lockfile or pnpm dlx",
    "pip": "pip install is banned; use uv pip install, uv sync or uvx, or add the path to the pip-allow input",
    "curl": "piping a download into a shell is banned; download to a file, verify its sha256, then run it",
    "harbor": "harbor *-proxy/ image path; use the canonical upstream ref, containerd already pulls through Harbor",
    "caddy": "caddy image must be ghcr.io/bl4ko/caddy-cloudflare or ghcr.io/bl4ko/caddy-crowdsec",
    "bitnami": "Bitnami is banned; use CloudPirates charts (oci://ghcr.io/cloudpirates-io/helm-charts/<chart>)",
    "marker": "{word} marker; do the work now or defer it as an Olympus Todo (todo skill)",
    "concurrency": "workflow has no top-level concurrency; add concurrency: {group: ${{ github.workflow }}-${{ github.ref }}, cancel-in-progress: true}",
    "timeout": "job '{job}' has no timeout-minutes; add one sized to its normal run",
    "title_format": "PR title must be type(scope)!: subject with type one of " + TYPES + "; edit the title",
    "title_length": "PR title is {n} chars (max " + str(TITLE_MAX) + "); shorten it and move detail to the body",
    "title_period": "PR title ends with a period; remove it",
}


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True, errors="replace").stdout


def kind(path):
    base = os.path.basename(path)
    if base.endswith(".j2"):
        inner = os.path.splitext(base[:-3])[1]
        if inner in C_EXT:
            return None
        return kind(base[:-3]) or "hash"
    if base in ("Dockerfile", "Containerfile") or base.startswith("Dockerfile.") or base.endswith(".Dockerfile"):
        return "hash"
    ext = os.path.splitext(base)[1]
    if ext in HASH_EXT:
        return "hash"
    if ext in TF_EXT:
        return "tf"
    if ext in SLASH_EXT:
        return "slash"
    if ext == ".sql":
        return "sql"
    return None


def comment_lines(path, lines):
    k = kind(path)
    yaml = bool(YAML_RE.search(path))
    found = {}
    block_indent = None
    in_c = False
    for n, raw in enumerate(lines, 1):
        s = raw.strip()
        indent = len(raw) - len(raw.lstrip(" "))
        if yaml:
            if block_indent is not None:
                if not s or indent > block_indent:
                    continue
                block_indent = None
            if not s.startswith("#") and BLOCK_SCALAR_RE.search(raw.split(" #")[0].rstrip()):
                block_indent = indent
                continue
        if k in ("tf", "slash"):
            if in_c:
                found[n] = s
                in_c = "*/" not in s
                continue
            if s.startswith("/*"):
                found[n] = s
                in_c = "*/" not in s[2:]
                continue
            if s.startswith("//") or (k == "tf" and s.startswith("#")):
                found[n] = s
        elif k == "hash" and s.startswith("#") and not (n == 1 and s.startswith("#!")):
            found[n] = s
        elif k == "sql" and s.startswith("--"):
            found[n] = s
    return found


def is_directive(text):
    return bool(DIRECTIVE_RE.match(MARKER_RE.sub("", text, count=1)))


def parse_diff(text):
    files = []
    cur = None
    new_no = 0
    for line in text.splitlines():
        if line.startswith("diff --git "):
            cur = {"path": line.rsplit(" b/", 1)[-1], "status": "M", "added": [], "removed": []}
            files.append(cur)
        elif cur is None:
            continue
        elif line.startswith("new file mode"):
            cur["status"] = "A"
        elif line.startswith("deleted file mode"):
            cur["status"] = "D"
        elif line.startswith("rename to "):
            cur["path"] = line[len("rename to "):]
        elif line.startswith("+++ "):
            if line != "+++ /dev/null":
                cur["path"] = line[len("+++ b/"):].rstrip("\t")
        elif line.startswith("--- "):
            continue
        elif line.startswith("@@"):
            new_no = int(re.match(r"@@ -\S+ \+(\d+)", line).group(1))
        elif line.startswith("+"):
            cur["added"].append((new_no, line[1:]))
            new_no += 1
        elif line.startswith("-"):
            cur["removed"].append(line[1:])
    return files


def workflow_findings(path, lines):
    out = []
    if not re.search(r"^concurrency:", "\n".join(lines), re.M) and "workflow_call" not in triggers(lines):
        out.append((1, MSG["concurrency"]))
    for name, n, props in jobs(lines):
        keys = {p.split(":", 1)[0].strip() for p in props}
        if "uses" not in keys and "timeout-minutes" not in keys:
            out.append((n, MSG["timeout"].format(job=name)))
    return out


def top_section(lines, key):
    for i, raw in enumerate(lines):
        m = re.match(rf"^[\"']?{key}[\"']?:\s*(.*)$", raw)
        if m:
            body = []
            for nxt in lines[i + 1:]:
                if nxt.strip() and not nxt.startswith((" ", "#")):
                    break
                body.append(nxt)
            return i, m.group(1).split(" #")[0].strip(), body
    return None, "", []


def child_indent(body):
    for raw in body:
        if raw.strip() and not raw.strip().startswith("#"):
            return len(raw) - len(raw.lstrip(" "))
    return None


def triggers(lines):
    _, inline, body = top_section(lines, "on")
    if inline:
        return {t for t in re.split(r"[\[\],\s]+", inline) if t}
    ind = child_indent(body)
    return {raw.strip().split(":")[0] for raw in body if ind is not None and raw.strip()
            and not raw.strip().startswith("#") and len(raw) - len(raw.lstrip(" ")) == ind}


def jobs(lines):
    start, _, body = top_section(lines, "jobs")
    ind = child_indent(body)
    if ind is None:
        return []
    found = []
    for off, raw in enumerate(body):
        if raw.strip() and not raw.strip().startswith("#") and len(raw) - len(raw.lstrip(" ")) == ind:
            found.append([raw.strip().rstrip(":"), start + off + 2, []])
        elif found and raw.strip() and not raw.strip().startswith("#"):
            found[-1][2].append(raw)
    result = []
    for name, n, job_body in found:
        pind = child_indent(job_body)
        result.append((name, n, [r for r in job_body if len(r) - len(r.lstrip(" ")) == pind]))
    return result


def excluded(path, patterns):
    return any(fnmatch.fnmatch(path, p) for p in patterns)


def check_diff(files, read, exclude, pip_allow, workflow_scope):
    findings = []
    moved = Counter(r.strip() for f in files for r in f["removed"])
    for f in files:
        path, status = f["path"], f["status"]
        if status == "D":
            continue
        if status == "A" and os.path.basename(path) in LOCKFILES:
            findings.append((path, 1, MSG["lockfile"].format(name=os.path.basename(path))))
        if SUPERPOWERS_RE.search(path):
            findings.append((path, 1, MSG["superpowers"]))
        if excluded(path, exclude) or kind(path) is None or not f["added"]:
            continue
        lines = read(path).splitlines()
        comments = comment_lines(path, lines)
        counted = []
        for n, text in f["added"]:
            t = text.strip()
            if n in comments and not is_directive(t):
                if moved[t] > 0:
                    moved[t] -= 1
                else:
                    counted.append(n)
            findings.extend((path, n, m) for m in line_findings(path, text, pip_allow))
        for start, size in runs(counted):
            if size >= 2:
                findings.append((path, start, MSG["comment"].format(n=size)))
        if WORKFLOW_RE.match(path) and (status == "A" or workflow_scope == "changed"):
            findings.extend((path, n, m) for n, m in workflow_findings(path, lines))
    return findings


def runs(numbers):
    out = []
    for n in numbers:
        if out and out[-1][0] + out[-1][1] == n:
            out[-1][1] += 1
        else:
            out.append([n, 1])
    return out


def line_findings(path, text, pip_allow):
    out = []
    if (WORKFLOW_RE.match(path) or ACTION_RE.search(path)) and NPM_RE.search(text):
        out.append(MSG["npm"])
    if PIP_RE.search(text) and not excluded(path, pip_allow):
        out.append(MSG["pip"])
    if CURL_SH_RE.search(text) and not any(a in text for a in CURL_SH_ALLOW):
        out.append(MSG["curl"])
    if YAML_RE.search(path) and HARBOR_PROXY_RE.search(text):
        out.append(MSG["harbor"])
    if CLOUDSMITH_CADDY in text or (IMAGE_CONTEXT_RE.search(text) and any(
            not CADDY_OK_RE.match(m) for m in CADDY_RE.findall(text))):
        out.append(MSG["caddy"])
    if BITNAMI_RE.search(text):
        out.append(MSG["bitnami"])
    word = MARKER_WORD_RE.search(text)
    if word:
        out.append(MSG["marker"].format(word=word.group(1)))
    return out


def check_title(title):
    out = []
    if not TITLE_RE.match(title):
        out.append(MSG["title_format"])
    if len(title) > TITLE_MAX:
        out.append(MSG["title_length"].format(n=len(title)))
    if title.endswith("."):
        out.append(MSG["title_period"])
    return out


def collect(base, head="HEAD", exclude=(), pip_allow=(), workflow_scope="changed"):
    cmd = ["-c", "core.quotePath=false", "diff", "--no-color", "--no-ext-diff", "-M", "-U0",
           "--src-prefix=a/", "--dst-prefix=b/"]
    if base:
        diff = git(*cmd, f"{base}...{head}")
        read = lambda path: git("show", f"{head}:{path}")
    else:
        diff = git(*cmd, "--cached")
        read = lambda path: git("show", f":{path}")
    return sorted(check_diff(parse_diff(diff), read, DEFAULT_EXCLUDE + list(exclude), list(pip_allow), workflow_scope))


def report(findings):
    gha = os.environ.get("GITHUB_ACTIONS") == "true"
    for path, n, msg in findings:
        if not path:
            print(f"::error title=PR title::{msg}" if gha else f"PR title: {msg}")
        else:
            print(f"::error file={path},line={n}::{msg}" if gha else f"{path}:{n}: {msg}")
    return 1 if findings else 0


def split_globs(values):
    return [g for v in values for g in v.split()]


def main(argv=None):
    p = argparse.ArgumentParser(description="Diff-only repository policy check.")
    p.add_argument("--base", help="diff base ref; default PRE_COMMIT_FROM_REF, else the staged diff")
    p.add_argument("--head", default=None)
    p.add_argument("--exclude", action="append", default=[], help="fnmatch globs skipped by content checks")
    p.add_argument("--pip-allow", action="append", default=[], help="fnmatch globs where pip install is allowed")
    p.add_argument("--workflow-scope", choices=["changed", "added"], default="changed")
    p.add_argument("--pr-title")
    a = p.parse_args(argv)
    if a.pr_title is not None:
        return report([("", 0, m) for m in check_title(a.pr_title)])
    base = a.base or os.environ.get("PRE_COMMIT_FROM_REF")
    head = a.head or os.environ.get("PRE_COMMIT_TO_REF") or "HEAD"
    return report(collect(base, head, split_globs(a.exclude), split_globs(a.pip_allow), a.workflow_scope))


if __name__ == "__main__":
    sys.exit(main())
