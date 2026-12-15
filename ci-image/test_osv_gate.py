#!/usr/bin/env python3
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import osv_gate as og  # noqa: E402


def _results(vulns, pkg=None, groups=None):
    pkg = pkg or {"name": "pkg", "version": "1.0.0", "ecosystem": "Go"}
    return {"results": [{"source": {"path": "go.mod"}, "packages": [{"package": pkg, "groups": groups or [], "vulnerabilities": vulns}]}]}


class TestOsvGate(unittest.TestCase):
    def test_fixable_filtering(self):
        deb13 = {"affected": [{"package": {"ecosystem": "Debian:13"}, "versions": ["1"], "ranges": [{"events": [{"fixed": "2"}]}]}]}
        deb13_range_only = {"affected": [{"package": {"ecosystem": "Debian:13"}, "ranges": [{"events": [{"introduced": "0"}, {"fixed": "2"}]}]}]}
        go_fix = {"affected": [{"package": {"ecosystem": "Go"}, "ranges": [{"events": [{"introduced": "0"}, {"fixed": "1.2"}]}]}]}
        go_unfixed = {"affected": [{"package": {"ecosystem": "Go"}, "ranges": [{"events": [{"introduced": "0"}]}]}]}
        cases = [
            (deb13, {"name": "p", "version": "1", "ecosystem": "Debian:13"}, True),
            (deb13, {"name": "p", "version": "1", "ecosystem": "Debian:12"}, False),
            (deb13, {"name": "src", "os_package_name": "bin", "version": "2", "ecosystem": "Debian:13"}, False),
            (deb13_range_only, {"name": "src", "os_package_name": "bin", "version": "1", "ecosystem": "Debian:13"}, True),
            (go_fix, {"commit": "abc123"}, True),
            (go_unfixed, {"name": "m", "version": "1", "ecosystem": "Go"}, False),
        ]
        self.assertEqual([og.fixable(v, p) for v, p, _ in cases], [want for _, _, want in cases])

    def test_gate_thresholds_and_fail_closed(self):
        fix = [{"package": {"ecosystem": "Go"}, "ranges": [{"events": [{"fixed": "2"}]}]}]
        nofix = [{"package": {"ecosystem": "Go"}, "ranges": [{"events": [{"introduced": "0"}]}]}]
        data = _results(
            [
                {"id": "V-HIGH", "affected": fix},
                {"id": "V-NOFIX", "affected": nofix},
                {"id": "V-MOD", "database_specific": {"severity": "MODERATE"}, "affected": fix},
                {"id": "V-UNK", "affected": fix},
            ],
            groups=[{"ids": ["V-HIGH"], "max_severity": "7.5"}, {"ids": ["V-NOFIX"], "max_severity": "9.8"}],
        )
        blocking, warnings = og.evaluate(data, "high")
        self.assertEqual((len(blocking), len(warnings)), (2, 2))
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "osv.json")
            with open(p, "w", encoding="utf-8") as f:
                json.dump(data, f)
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                rcs = [og.main(args) for args in ([p, "high"], [p, "critical"], ["--count", p, "high"], [p, "bogus"], [p + ".missing", "high"])]
            self.assertEqual(rcs, [1, 1, 0, 2, 2])
            self.assertIn("2\n", out.getvalue())


if __name__ == "__main__":
    unittest.main()
