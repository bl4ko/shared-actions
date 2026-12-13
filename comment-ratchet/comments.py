import argparse
import fnmatch
import json
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import tree_sitter_language_pack as tslp

BASELINE = ".comment-baseline.json"
IGNORE = ".commentignore"

EXT = {
    "go": "go", "rs": "rust", "py": "python", "pyi": "python",
    "js": "javascript", "mjs": "javascript", "cjs": "javascript", "jsx": "javascript",
    "ts": "typescript", "mts": "typescript", "cts": "typescript", "tsx": "tsx",
    "swift": "swift", "kt": "kotlin", "kts": "kotlin", "java": "java",
    "c": "c", "h": "c", "cc": "cpp", "cpp": "cpp", "hpp": "cpp", "cs": "csharp",
    "rb": "ruby", "php": "php", "lua": "lua",
    "sh": "bash", "bash": "bash", "zsh": "bash",
    "yaml": "yaml", "yml": "yaml", "toml": "toml",
    "tf": "hcl", "tfvars": "hcl", "hcl": "hcl",
    "css": "css", "scss": "scss", "html": "html", "htm": "html",
    "sql": "sql", "nix": "nix", "proto": "proto",
}
NAMES = {"Dockerfile": "dockerfile", "Containerfile": "dockerfile", "Makefile": "make", "GNUmakefile": "make"}
J2_EXT = {
    "cfg": "ini", "ini": "ini",
    "service": "ini", "timer": "ini", "socket": "ini", "container": "ini",
    "conf": "bash", "rules": "bash", "nft": "bash", "env": "bash", "tmpfiles": "bash", "exports": "bash",
    "prom": "prom", "alloy": "alloy",
}
PARSERS = {"prom": "bash", "alloy": "go"}
JINJA_COMMENT = re.compile(rb"\{#.*?#\}", re.S)
JINJA_STMT = re.compile(rb"\{%.*?%\}", re.S)
JINJA_EXPR = re.compile(rb"\{\{.*?\}\}", re.S)
PROM_DIRECTIVE = re.compile(r"^#\s*(?:HELP|TYPE|UNIT)\s")

SKIP = [
    "*/vendor/*", "*/node_modules/*", "*/third_party/*", "*/thirdparty/*", "*/testdata/*",
    "*/__snapshots__/*", "*/fixtures/*", "*/migrations/*", "*/migration/*", "*/dist/*",
    "*.min.*", "*.pb.go", "*_pb2.py", "*zz_generated*", "*_generated.*", "*.gen.*", "*.g.*",
]
GENERATED = re.compile(rb"Code generated .* DO NOT EDIT|@generated|DO NOT EDIT")

PREFIX = r"^(?://|/\*+!?|\#+|--|<!--|;|\{\#-?)?\s*(?:"
DIRECTIVE = re.compile(PREFIX + r"""
    nolint|lint:ignore|eslint|biome-ignore|@ts-|prettier-ignore|istanbul|[cv]8\s+ignore|stylelint|noqa|pragma|-\*-|vim?:
    |shellcheck|hadolint|cloud-config|yamllint|zizmor|actionlint|tflint-ignore
    |renovate[\w-]*:|yaml-language-server|kics|checkov:|tfsec:|trivy:|nosec|gitleaks:allow|cspell|spell-checker
    |swiftlint:|swift-format-ignore|swiftformat:|swift-tools-version|periphery:
    |SPDX-License-Identifier|Copyright|@license|@preserve
    |@schema|x-release-please|\{"\$imagepolicy|kpt-set|:schema|\{\{-?\s*ansible_managed\b
    )""", re.X | re.I)
LANG_DIRECTIVE = {
    "go": r"go:\w|\+build\b|\+[a-z][\w.-]*[:=]?|export\s|line\s|extern\s",
    "python": r"type:\s|pyright:|mypy:|pylint:|ruff:|fmt:\s*(?:on|off|skip)|isort:",
    "dockerfile": r"syntax=|escape=|check=",
    "sql": r"\+goose|migrate:|name:\s*\w+\s+:(?:one|many|exec)",
    "rust": r"SAFETY:",
    "javascript": r"@vite-ignore|webpack|[\#@]__PURE__|@jsx|<reference|@flow",
    "typescript": r"@vite-ignore|webpack|[\#@]__PURE__|@jsx|<reference",
    "tsx": r"@vite-ignore|webpack|[\#@]__PURE__|@jsx|<reference",
}
LANG_DIRECTIVE = {k: re.compile(PREFIX + v + ")", re.I) for k, v in LANG_DIRECTIVE.items()}
PEP723 = re.compile(rb"^# /// script$.*?^# ///$", re.M | re.S)
JSDOC_TYPES = re.compile(r"@(?:type|typedef|satisfies|import|template|callback)\b|@param\s*\{|@returns?\s*\{")
PINNED = re.compile(rb"@[0-9a-f]{40}\b|@sha256:[0-9a-f]{64}|sha256:[0-9a-f]{64}")
HELM_DOC = re.compile(r"^#\s*--\s")
LICENSE = re.compile(r"SPDX-License-Identifier|Copyright (?:\(c\)|\d{4})", re.I)


def git_files(root):
    out = subprocess.run(["git", "-c", "safe.directory=*", "-C", str(root), "ls-files", "-z"], capture_output=True, check=True).stdout
    return [p for p in out.decode().split("\0") if p]


def ignores(root):
    f = root / IGNORE
    pats = list(SKIP)
    if f.exists():
        pats += [l.strip() for l in f.read_text().splitlines() if l.strip() and not l.startswith("#")]
    return pats


def language(path):
    name = Path(path).name
    is_j2 = name.endswith(".j2")
    if is_j2:
        name = name[:-3]
    for k, v in NAMES.items():
        if name == k or name.startswith(k + ".") or name.endswith("." + k.lower()):
            return v
    if name.endswith(".mk"):
        return "make"
    ext = name.rsplit(".", 1)[-1] if "." in name else ""
    lang = EXT.get(ext) or (J2_EXT.get(ext) if is_j2 else None)
    return lang or ("jinja" if is_j2 else None)


_parsers = {}


def parser(lang):
    ts_lang = PARSERS.get(lang, lang)
    if ts_lang not in _parsers:
        try:
            _parsers[ts_lang] = tslp.get_parser(ts_lang)
        except Exception as e:
            print(f"warn: no parser for {ts_lang}: {e}", file=sys.stderr)
            _parsers[ts_lang] = None
    return _parsers[ts_lang]


def _mask(src, rx, ch):
    return rx.sub(lambda m: re.sub(rb"[^\n]", ch, m.group(0)), src)


def _byte_point(src, offset):
    return (src.count(b"\n", 0, offset), offset - (src.rfind(b"\n", 0, offset) + 1))


def walk(node, out):
    if node.type.endswith("comment") or node.type == "docstring":
        out.append(node)
        return
    for c in node.children:
        walk(c, out)


def directive(text, lang, line_text, row):
    first = text.strip().splitlines()[0] if text.strip() else ""
    if row == 0 and first.startswith("#!"):
        return True
    if DIRECTIVE.match(first) or LICENSE.search(text):
        return True
    if lang in LANG_DIRECTIVE and LANG_DIRECTIVE[lang].match(first):
        return True
    if lang == "go" and re.match(r"//[a-z]+:", first):
        return True
    if lang == "javascript" and JSDOC_TYPES.search(text):
        return True
    if lang == "make" and first.startswith("##"):
        return True
    if lang == "yaml" and HELM_DOC.match(first):
        return True
    if lang == "prom" and PROM_DIRECTIVE.match(first):
        return True
    if PINNED.search(line_text):
        return True
    return False


def scan_file(root, path, with_nodes=False):
    lang = language(path)
    if not lang:
        return None
    try:
        src = (root / path).read_bytes()
    except (FileNotFoundError, IsADirectoryError):
        return None
    if GENERATED.search(src[:600]):
        return None
    is_j2 = Path(path).name.endswith(".j2")
    lines = src.split(b"\n")
    found = []
    if is_j2:
        for m in JINJA_COMMENT.finditer(src):
            n = SimpleNamespace(
                start_byte=m.start(),
                end_byte=m.end(),
                start_point=_byte_point(src, m.start()),
                end_point=_byte_point(src, m.end()),
                type="comment",
                parent=None,
            )
            found.append((n, "jinja"))
    if lang != "jinja":
        p = parser(lang)
        if p is None:
            if not is_j2:
                return None
        else:
            parse_src = _mask(_mask(_mask(src, JINJA_COMMENT, b" "), JINJA_STMT, b" "), JINJA_EXPR, b"x") if is_j2 else src
            tree = p.parse(parse_src)
            nodes = []
            walk(tree.root_node, nodes)
            found.extend((n, lang) for n in nodes)
    pep723 = set()
    if lang == "python":
        for m in PEP723.finditer(src):
            a = src.count(b"\n", 0, m.start())
            pep723.update(range(a, a + m.group().count(b"\n") + 1))
    res = []
    for n, nlang in sorted(found, key=lambda x: x[0].start_byte):
        text = src[n.start_byte:n.end_byte].decode(errors="replace")
        row, col = n.start_point
        erow, ecol = n.end_point
        if erow > row and ecol == 0:
            erow -= 1
            ecol = len(lines[erow])
        own = not lines[row][:col].strip() and not lines[erow][ecol:].strip()
        if row in pep723 or directive(text, nlang, lines[row], row):
            continue
        item = {"path": path, "line": row + 1, "end": erow + 1, "own_line": own, "kind": "docstring" if n.type == "docstring" else "comment", "lang": nlang, "text": text}
        res.append((item, n) if with_nodes else item)
    return (res, src) if with_nodes else res


def scan(root, paths=None):
    pats = ignores(root)
    files = paths or git_files(root)
    out = []
    for f in files:
        if any(fnmatch.fnmatch("/" + f, pat) or fnmatch.fnmatch(f, pat.lstrip("*/")) for pat in pats):
            continue
        r = scan_file(root, f)
        if r:
            out += r
    return out


def counts(items):
    c = {}
    for i in items:
        c[i["path"]] = c.get(i["path"], 0) + 1
    return dict(sorted(c.items()))


def cmd_list(root, a):
    items = scan(root, a.paths)
    for i in items:
        if a.json:
            print(json.dumps(i))
        else:
            t = i["text"].strip().splitlines()[0][:160]
            print(f"{i['path']}:{i['line']}\t{'own' if i['own_line'] else 'trail'}\t{t}")


def cmd_stats(root, a):
    items = scan(root, a.paths)
    own = sum(i["end"] - i["line"] + 1 for i in items if i["own_line"])
    by = {}
    for i in items:
        by[i["lang"]] = by.get(i["lang"], 0) + 1
    print(json.dumps({"comments": len(items), "files": len(counts(items)), "own_lines": own,
                      "trailing": sum(1 for i in items if not i["own_line"]), "by_lang": dict(sorted(by.items(), key=lambda x: -x[1]))}))


def cmd_update(root, a):
    (root / BASELINE).write_text(json.dumps(counts(scan(root)), indent=2) + "\n")
    print(f"wrote {BASELINE}")


def cmd_check(root, a):
    base_f = root / BASELINE
    base = json.loads(base_f.read_text()) if base_f.exists() else {}
    items = scan(root)
    now = counts(items)
    bad, stale = [], []
    for f, n in now.items():
        if n > base.get(f, 0):
            bad.append((f, base.get(f, 0), n))
    for f, n in base.items():
        if now.get(f, 0) < n:
            stale.append((f, n, now.get(f, 0)))
    for f, was, n in bad:
        print(f"::error file={f}::comments {was} -> {n}; delete the new comment (record a decision in docs/adr/)")
        for i in items:
            if i["path"] == f:
                print(f"  {f}:{i['line']}: {i['text'].strip().splitlines()[0][:120]}")
    for f, was, n in stale:
        print(f"::error file={f}::comments {was} -> {n}; baseline is stale, run: comments.py update")
    total = sum(now.values())
    print(f"comments: {total} (baseline {sum(base.values())})")
    return 1 if bad or stale else 0


def strip_file(root, f, rows):
    found = scan_file(root, f, with_nodes=True)
    if not found:
        return 0
    items, src = found
    lines = src.split(b"\n")
    drop, cuts, n_done = set(), [], 0
    for item, n in items:
        if item["line"] not in rows:
            continue
        row, erow = item["line"] - 1, item["end"] - 1
        if item["kind"] == "docstring":
            block = n.parent
            if len([c for c in block.named_children if c.type != "comment"]) == 1:
                indent = lines[row][: len(lines[row]) - len(lines[row].lstrip())]
                lines[row] = indent + b"pass"
                drop.update(range(row + 1, erow + 1))
                n_done += 1
                continue
        if item["own_line"] or item["kind"] == "docstring":
            drop.update(range(row, erow + 1))
        elif row == erow:
            cuts.append(n)
        else:
            print(f"skip {f}:{row + 1}: multi-line trailing comment", file=sys.stderr)
            continue
        n_done += 1
    for n in sorted(cuts, key=lambda n: -n.start_point[1]):
        row = n.start_point[0]
        line, col, ecol = lines[row], n.start_point[1], n.end_point[1]
        lines[row] = line[:col].rstrip() if not line[ecol:].strip() else line[:col] + line[ecol:].lstrip()
    out = []
    for i, l in enumerate(lines):
        if i in drop:
            continue
        if not l.strip() and (i - 1) in drop and (not out or not out[-1].strip()):
            continue
        out.append(l)
    (root / f).write_bytes(b"\n".join(out))
    return n_done


def cmd_strip(root, a):
    want = {}
    for l in sys.stdin:
        l = l.split("\t")[0].strip()
        if l:
            f, n = l.rsplit(":", 1)
            want.setdefault(f, set()).add(int(n))
    print(f"stripped {sum(strip_file(root, f, rows) for f, rows in want.items())} comments")


def main():
    ap = argparse.ArgumentParser(prog="comments.py")
    ap.add_argument("-C", dest="root", default=".")
    sub = ap.add_subparsers(dest="cmd", required=True)
    l = sub.add_parser("list")
    l.add_argument("--json", action="store_true")
    l.add_argument("paths", nargs="*")
    s = sub.add_parser("stats")
    s.add_argument("paths", nargs="*")
    sub.add_parser("check")
    sub.add_parser("update")
    sub.add_parser("strip")
    a = ap.parse_args()
    root = Path(a.root).resolve()
    rc = {"list": cmd_list, "stats": cmd_stats, "check": cmd_check, "update": cmd_update, "strip": cmd_strip}[a.cmd](root, a)
    sys.exit(rc or 0)


if __name__ == "__main__":
    main()
