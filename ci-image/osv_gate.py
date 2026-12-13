#!/usr/bin/env python3
import argparse
import json
import sys

ORDER = {"low": 0, "medium": 1, "high": 2, "critical": 3}


def bucket_score(value):
    try:
        score = float(value)
    except (TypeError, ValueError):
        return None
    if score >= 9.0:
        return "critical"
    if score >= 7.0:
        return "high"
    if score >= 4.0:
        return "medium"
    return "low" if score > 0 else None


def bucket_label(label):
    if not label:
        return None
    norm = str(label).strip().upper()
    if norm == "MODERATE":
        return "medium"
    low = norm.lower()
    return low if low in ORDER else None


def fixable(vulnerability, package):
    ecosystem = package.get("ecosystem")
    version = package.get("version")
    source_mapped = package.get("os_package_name") not in (None, package.get("name"))
    for affected in vulnerability.get("affected", []):
        aff_eco = affected.get("package", {}).get("ecosystem")
        if ecosystem and aff_eco and aff_eco != ecosystem:
            continue
        versions = affected.get("versions", [])
        if version is not None and (versions or source_mapped) and version not in versions:
            continue
        if any(e.get("fixed") for r in affected.get("ranges", []) for e in r.get("events", [])):
            return True
    return False


def evaluate(data, threshold):
    blocking, warnings = [], []
    for res in data.get("results", []):
        src = res.get("source", {}).get("path", "")
        for pkg in res.get("packages", []):
            pkg_data = pkg.get("package", {})
            name = pkg_data.get("name", "?")
            ver = pkg_data.get("version", "?")
            scores = {i: g.get("max_severity") for g in pkg.get("groups", []) for i in g.get("ids", [])}
            for v in pkg.get("vulnerabilities", []):
                vid = v.get("id", "?")
                sev = bucket_score(scores.get(vid)) or bucket_label(v.get("database_specific", {}).get("severity"))
                fx = fixable(v, pkg_data)
                rank = ORDER[threshold] if (fx and sev is None) else ORDER.get(sev or "", -1)
                loc = f" [{src}]" if src else ""
                line = f"  {sev or 'unknown':<8} {'fixable' if fx else 'no-fix':<7} {name}@{ver} {vid}{loc}"
                (blocking if fx and rank >= ORDER[threshold] else warnings).append(line)
    return blocking, warnings


def main(argv=None):
    ap = argparse.ArgumentParser(prog="osv-gate")
    ap.add_argument("--count", action="store_true")
    ap.add_argument("results")
    ap.add_argument("threshold")
    a = ap.parse_args(argv)

    thr = a.threshold.lower()
    if thr not in ORDER:
        print(f"::error::invalid threshold '{thr}'", file=sys.stderr)
        return 2
    try:
        with open(a.results, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        print(f"::error::no parseable scan results ({e}); failing closed", file=sys.stderr)
        return 2

    blocking, warnings = evaluate(data, thr)
    if a.count:
        print(len(blocking))
        return 0
    if warnings:
        print(f"::group::OSV warnings (not blocking) - {len(warnings)}")
        print("\n".join(warnings))
        print("::endgroup::")
    if blocking:
        print(f"::error::OSV gate: {len(blocking)} fixable {thr}+ vuln(s) must be patched:")
        print("\n".join(blocking))
        return 1
    print(f"OSV gate passed: no fixable {thr}+ vulnerabilities ({len(warnings)} warning(s) ignored).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
