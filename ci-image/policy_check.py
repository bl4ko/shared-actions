#!/usr/bin/env python3
import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys
from collections import Counter

CHECKED_EXT = {".yml", ".yaml", ".sh", ".bash", ".py", ".toml", ".mk", ".tf", ".tfvars", ".hcl", ".go", ".rs",
               ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".swift", ".sql", ".j2"}
CHECKED_NAMES = {"Makefile", "GNUmakefile", "makefile"}
DEFAULT_EXCLUDE = ["*.min.js", "vendor/*", "*/vendor/*", "node_modules/*", "*/node_modules/*"]
CONFIG = ".github/policy-check.json"
DEFAULT_BOTS = ["Ren0v8r", "bl4ko-gitops-pin[bot]", "bl4ko-release-bot[bot]"]
SELF = os.path.realpath(__file__)
SELF_TEST = os.path.join(os.path.dirname(SELF), "test_" + os.path.basename(SELF))
YAML_RE = re.compile(r"\.ya?ml(\.j2)?$")
WORKFLOW_RE = re.compile(r"^\.github/workflows/[^/]+\.ya?ml$")
ACTION_RE = re.compile(r"(^|/)action\.ya?ml$")
HUNK_RE = re.compile(r"^@@ -(\d+)(?:,\d+)? \+(\d+)")
LOCKFILES = {"package-lock.json", "yarn.lock"}
SUPERPOWERS_RE = re.compile(r"(^|/)docs/superpowers/")
NPM_RE = re.compile(r"\bnpm\s+(i|install|ci)\b|\bnpx\s")
PIP_RE = re.compile(r"(?<!uv )\bpip3?\s+install\b")
FETCH = r"\b(?:curl|wget)\b"
SH = r"\b(?:ba|z|da|k)?sh\b"
PY_STDIN = r"\bpython[\d.]*(?:\s+-[IuBsEOqSv]+)*(?:\s+-)?\s*(?=$|[;&|)\"'`])"
RUNNER = rf"(?:sudo(?:\s+-\S+)*\s+)?(?:\S*/)?(?:env\s+)?(?:{SH}|{PY_STDIN})"
CURL_SH_RE = re.compile(
    rf"{FETCH}.*(?<![|>])\|(?!\|)\s*{RUNNER}"
    rf"|(?:{SH}|\bpython[\d.]*|\bsource|(?:^|(?<=[\s;&|(]))\.)\s+(?:<\s*)?<\(\s*{FETCH}"
    rf"|(?:{SH}\s+-c|\beval)\s+[\"']?(?:\$\(|`)\s*{FETCH}"
)
CURL_SH_ALLOW_RE = re.compile(r"curl -fsSL https://claude\.ai/install\.sh \| bash(?: -s (?:stable|latest|\d[\w.-]*))?")
COMMAND_SPLIT_RE = re.compile(r"&&|\|\||;")
COMMAND_WRAPPER_RE = re.compile(r"^(?:-\s+)?(?:[\w.-]+:\s+)?(?:RUN\s+)?")
HARBOR_PROXY_RE = re.compile(r"^\s*(-\s+)?image:\s*[\"']?harbor\.xqx\.uk/[\w.-]+-proxy/")
IMAGE_CONTEXT_RE = re.compile(r"^\s*(-\s+)?[\w.-]*image\s*[:=]|\b(docker|podman|nerdctl)\s+(run|pull)\b", re.I)
FROM_RE = re.compile(r"^\s*FROM\s", re.I)
CADDY_RE = re.compile(r"(?<![\w./-])((?:[\w.-]+(?::\d+)?/)*caddy(?:-[\w-]+)?)(?::([\w.-]+))?(?=[@\s\"']|$)")
CADDY_OK_RE = re.compile(r"^ghcr\.io/bl4ko/caddy-(cloudflare|crowdsec)$")
CLOUDSMITH_CADDY = "dl.cloudsmith.io/public/caddy"
BITNAMI_RE = re.compile(r"[^\s\"'\[\],=]*bitnami[^\s\"'\[\],]*", re.I)
REF_CONTEXT_RE = re.compile(
    r"^\s*(-\s+)?([\w.-]*(image|chart|repoURL|repository|repo)\s*[:=]|FROM\s)"
    r"|\bhelm\s+(repo\s+add|install|upgrade|pull|template)\b|\b(docker|podman|nerdctl)\s+(run|pull)\b", re.I
)
REF_URL_RE = re.compile(r"^(oci://|https?://charts\.bitnami\.com)", re.I)
MARKER_WORD_RE = re.compile(r"\b(TO[D]O|FIX[M]E|HA[C]K)\b")
TYPES = "feat|fix|docs|style|refactor|test|chore|perf|ci|build|revert"
TITLE_RE = re.compile(rf"^({TYPES})(\([^()]+\))?!?: \S")
REVERT_RE = re.compile(r'^Revert "(.+)"$')
TITLE_MAX = 72

MSG = {
    "lockfile": "{name} is banned; use pnpm (pnpm-lock.yaml)",
    "superpowers": "docs/superpowers/ is never committed; delete it and add it to .gitignore",
    "npm": "npm/npx in a workflow; use pnpm install --frozen-lockfile or pnpm dlx",
    "pip": "pip is banned; use uv pip install, uv sync or uvx, or add the path to pip-allow in " + CONFIG,
    "curl": "piping a download into a shell is banned; download to a file, verify its sha256, then run it",
    "harbor": "harbor *-proxy/ image path; use the canonical upstream ref, containerd already pulls through Harbor",
    "caddy": "caddy image must be ghcr.io/bl4ko/caddy-cloudflare or ghcr.io/bl4ko/caddy-crowdsec",
    "bitnami": "Bitnami is banned; use CloudPirates charts (oci://ghcr.io/cloudpirates-io/helm-charts/<chart>)",
    "marker": "{word} marker; do the work now or defer it as an Olympus Todo (todo skill)",
    "concurrency": "workflow has no top-level concurrency; add concurrency: {group: ${{ github.workflow }}-${{ github.ref }}, cancel-in-progress: true}",
    "timeout": "job '{job}' has no timeout-minutes; add one sized to its normal run",
    "title_format": "PR title must be type(scope)!: subject with type one of " + TYPES
                    + "; edit the title (a revert is revert: <subject> or Revert \"<valid title>\")",
    "title_length": "PR title is {n} chars (max " + str(TITLE_MAX) + "); shorten it and move detail to the body",
    "title_period": "PR title ends with a period; remove it",
}


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True, errors="replace").stdout


def is_dockerfile(base):
    return base in ("Dockerfile", "Containerfile") or base.startswith("Dockerfile.") or base.endswith(".Dockerfile")


def checked(path):
    base = os.path.basename(path)
    return is_dockerfile(base.removesuffix(".j2")) or base in CHECKED_NAMES or os.path.splitext(base)[1] in CHECKED_EXT


def parse_diff(text):
    files = []
    cur = None
    header = False
    old_no = new_no = 0
    for line in text.splitlines():
        if line.startswith("diff --git "):
            path = line.rsplit(" b/", 1)[-1]
            cur = {"path": path, "old": path, "status": "M", "added": [], "removed": []}
            files.append(cur)
            header = True
        elif cur is None:
            continue
        elif header:
            if line.startswith("new file mode"):
                cur["status"] = "A"
            elif line.startswith("deleted file mode"):
                cur["status"] = "D"
            elif line.startswith("rename from "):
                cur["old"] = line[len("rename from "):]
            elif line.startswith("rename to "):
                cur["path"] = line[len("rename to "):]
                cur["status"] = "R"
            elif line.startswith("--- ") and line != "--- /dev/null":
                cur["old"] = line[len("--- a/"):].rstrip("\t")
            elif line.startswith("+++ ") and line != "+++ /dev/null":
                cur["path"] = line[len("+++ b/"):].rstrip("\t")
            elif line.startswith("@@"):
                header = False
        if not header and line.startswith("@@"):
            m = HUNK_RE.match(line)
            assert m, line
            old_no, new_no = int(m.group(1)), int(m.group(2))
        elif not header and line.startswith("+"):
            cur["added"].append((new_no, line[1:]))
            new_no += 1
        elif not header and line.startswith("-"):
            cur["removed"].append((old_no, line[1:]))
            old_no += 1
    return files


def workflow_findings(path, lines):
    out = []
    job_list = jobs(lines)
    all_jobs_have_concurrency = bool(job_list) and all(
        "concurrency" in {p.split(":", 1)[0].strip() for p in props}
        for _, _, props in job_list
    )
    if (
        not re.search(r"^concurrency:", "\n".join(lines), re.M)
        and not all_jobs_have_concurrency
        and "workflow_call" not in triggers(lines)
    ):
        out.append((1, MSG["concurrency"]))
    for name, n, props in job_list:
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
    return 0, "", []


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


def is_self(path):
    return os.path.realpath(path) in (SELF, SELF_TEST)


def continued(line):
    return line.rstrip().endswith("\\")


def logical_lines(lines, numbers):
    out = {}
    for n in numbers:
        start = n
        while start > 1 and continued(lines[start - 2]):
            start -= 1
        if start in out or start > len(lines):
            continue
        end = start
        while end < len(lines) and continued(lines[end - 1]):
            end += 1
        out[start] = (n, " ".join(raw.rstrip().removesuffix("\\").strip() for raw in lines[start - 1:end]))
    return out


def ban_findings(path, lines, numbers, pip_allow):
    final_from = 0
    if is_dockerfile(os.path.basename(path).removesuffix(".j2")):
        final_from = max((n for n, raw in enumerate(lines, 1) if FROM_RE.match(raw)), default=0)
    return [(n, m) for start, (n, text) in logical_lines(lines, numbers).items()
            for m in line_findings(path, text, pip_allow, start == final_from)]


def check_diff(files, read, read_base, exclude, pip_allow, workflow_scope):
    findings = []
    for f in files:
        path, status = f["path"], f["status"]
        if status == "D" or is_self(path):
            continue
        if status in ("A", "R") and os.path.basename(path) in LOCKFILES:
            findings.append((path, 1, MSG["lockfile"].format(name=os.path.basename(path))))
        if SUPERPOWERS_RE.search(path):
            findings.append((path, 1, MSG["superpowers"]))
        if excluded(path, exclude) or not checked(path) or not f["added"]:
            continue
        lines = read(path).splitlines()
        old = Counter()
        if f["removed"]:
            base_lines = read_base(f["old"]).splitlines()
            old = Counter(m for _, m in ban_findings(f["old"], base_lines, [n for n, _ in f["removed"]], pip_allow))
        for n, m in ban_findings(path, lines, [n for n, _ in f["added"]], pip_allow):
            if old[m] > 0:
                old[m] -= 1
            else:
                findings.append((path, n, m))
        if WORKFLOW_RE.match(path) and (status == "A" or workflow_scope == "changed"):
            findings.extend((path, n, m) for n, m in workflow_findings(path, lines))
    return findings


def curl_to_shell(text):
    for seg in COMMAND_SPLIT_RE.split(text):
        if CURL_SH_RE.search(seg):
            cmd = COMMAND_WRAPPER_RE.sub("", seg.strip()).strip().strip("\"'").strip()
            if not CURL_SH_ALLOW_RE.fullmatch(cmd):
                return True
    return False


def caddy_banned(text, final_from):
    if CLOUDSMITH_CADDY in text:
        return True
    if not (IMAGE_CONTEXT_RE.search(text) or (final_from and FROM_RE.match(text))):
        return False
    return any(not CADDY_OK_RE.match(name) and "builder" not in tag for name, tag in CADDY_RE.findall(text))


def bitnami_ref(text):
    refs = [t for t in BITNAMI_RE.findall(text) if not set(t) & set("*!?{}()$|")]
    return bool(refs) and bool(REF_CONTEXT_RE.search(text) or any(REF_URL_RE.match(t) for t in refs))


def line_findings(path, text, pip_allow, final_from=False):
    out = []
    if (WORKFLOW_RE.match(path) or ACTION_RE.search(path)) and NPM_RE.search(text):
        out.append(MSG["npm"])
    if PIP_RE.search(text) and not excluded(path, pip_allow):
        out.append(MSG["pip"])
    if curl_to_shell(text):
        out.append(MSG["curl"])
    if YAML_RE.search(path) and HARBOR_PROXY_RE.search(text):
        out.append(MSG["harbor"])
    if caddy_banned(text, final_from):
        out.append(MSG["caddy"])
    if bitnami_ref(text):
        out.append(MSG["bitnami"])
    word = MARKER_WORD_RE.search(text)
    if word:
        out.append(MSG["marker"].format(word=word.group(1)))
    return out


def load_config(base):
    try:
        if base:
            text = git("show", f"{base}:{CONFIG}")
        else:
            with open(CONFIG) as f:
                text = f.read()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return {}
    return json.loads(text)


def show(rev, path):
    try:
        return git("show", f"{rev}:{path}")
    except subprocess.CalledProcessError:
        return ""


def collect(base, head="HEAD", workflow_scope="changed"):
    cfg = load_config(base)
    cmd = ["-c", "core.quotePath=false", "diff", "--text", "--no-color", "--no-ext-diff", "--no-textconv", "-M",
           "-U0", "--src-prefix=a/", "--dst-prefix=b/"]
    if base:
        diff = git(*cmd, f"{base}...{head}")
        old = git("merge-base", base, head).strip()
        read, read_base = (lambda p: show(head, p)), (lambda p: show(old, p))
    else:
        diff = git(*cmd, "--cached")
        read, read_base = (lambda p: show("", p)), (lambda p: show("HEAD", p))
    exclude = DEFAULT_EXCLUDE + cfg.get("exclude", [])
    return sorted(check_diff(parse_diff(diff), read, read_base, exclude, cfg.get("pip-allow", []), workflow_scope))


def is_bot(author, base):
    return bool(author) and author in DEFAULT_BOTS + load_config(base).get("bot-authors", [])


def check_title(title):
    m = REVERT_RE.match(title)
    if m:
        return check_title(m.group(1))
    out = []
    if not TITLE_RE.match(title):
        out.append(MSG["title_format"])
    if len(title) > TITLE_MAX:
        out.append(MSG["title_length"].format(n=len(title)))
    if title.endswith("."):
        out.append(MSG["title_period"])
    return out


def report(findings):
    gha = os.environ.get("GITHUB_ACTIONS") == "true"
    for path, n, msg in findings:
        if not path:
            print(f"::error title=PR title::{msg}" if gha else f"PR title: {msg}")
        else:
            print(f"::error file={path},line={n}::{msg}" if gha else f"{path}:{n}: {msg}")
    return 1 if findings else 0


def main(argv=None):
    p = argparse.ArgumentParser(description="Diff-only repository policy check; config " + CONFIG + " is read from --base.")
    p.add_argument("--base", help="diff base ref; default PRE_COMMIT_FROM_REF, else the staged diff")
    p.add_argument("--head", default=None)
    p.add_argument("--workflow-scope", choices=["changed", "added"], default="changed")
    p.add_argument("--bot", metavar="AUTHOR", help="exit 0 if AUTHOR is a bot in the base config, else 1")
    p.add_argument("--pr-title")
    a = p.parse_args(argv)
    if a.pr_title is not None:
        return report([("", 0, m) for m in check_title(a.pr_title)])
    base = a.base or os.environ.get("PRE_COMMIT_FROM_REF")
    if a.bot is not None:
        return 0 if is_bot(a.bot, base) else 1
    head = a.head or os.environ.get("PRE_COMMIT_TO_REF") or "HEAD"
    return report(collect(base, head, a.workflow_scope))


if __name__ == "__main__":
    sys.exit(main())
