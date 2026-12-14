#!/usr/bin/env python3
"""tubeclean: patch an apktool-decoded YouTube tree in place.

  python3 tubeclean.py <decoded_dir> [--report report.md] [--skip NAME ...]

Order matters: fingerprint patches run first (they match on stock strings),
the GmsCore string rewrite runs last. Any patch that fails to match aborts the
build - a silently half-patched APK is worse than no APK.
"""
from __future__ import annotations

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import dexsplit  # noqa: E402
import gmscore  # noqa: E402
import litho  # noqa: E402
import patches  # noqa: E402
from smali import Index  # noqa: E402


class Report:
    def __init__(self):
        self.lines: list[str] = []

    def ok(self, group: str, msg: str) -> None:
        line = f"- [x] **{group}**: {msg}"
        print(line)
        self.lines.append(line)

    def detail(self, group: str, msg: str) -> None:
        self.lines.append(f"  - {group}: {msg}")

    def fail(self, group: str, msg: str) -> None:
        line = f"- [ ] **{group}**: FAILED - {msg}"
        print(line, file=sys.stderr)
        self.lines.append(line)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--report")
    ap.add_argument("--skip", nargs="*", default=[])
    ap.add_argument("--app", choices=["youtube", "music"], default="youtube")
    a = ap.parse_args()
    gmscore.configure(a.app)

    t0 = time.time()
    idx = Index(a.root)
    print(f"{len(idx.paths)} classes in {', '.join(idx.dirs)}")
    report = Report()
    if a.app == "music":
        import music  # noqa: E402
        steps = music.ALL
    else:
        steps = patches.ALL + [("litho-ads", litho.apply)]
    steps = steps + [("gmscore", lambda i, r: gmscore.apply(a.root, i, r))]
    failed = []
    for name, fn in steps:
        if name in a.skip:
            report.lines.append(f"- [ ] **{name}**: skipped")
            continue
        try:
            fn(idx, report)
        except Exception as e:  # noqa: BLE001 - report every failure, then abort
            report.fail(name, f"{type(e).__name__}: {e}")
            failed.append(name)
    n = idx.save_all()
    print(f"{n} smali files written in {time.time() - t0:.0f}s")
    if dexsplit.rebalance(a.root):
        report.lines.append("- [x] **dex**: an over-full dex was split (64K reference limit)")
    if a.report:
        with open(a.report, "w", encoding="utf-8") as f:
            f.write("## tubeclean patch report\n\n" + "\n".join(report.lines) + "\n")
    if failed:
        print(f"FAILED: {', '.join(failed)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
