"""Keep every smali dir under the 64K method/field reference limit of one dex.

YouTube's dex files are packed close to the limit; a few patch references can
push one over, and smali then fails ("Unsigned short value out of range").
Android loads any number of classesN.dex natively (API 21+), so classes are
moved from an overfull smali dir into a new smali_classesN dir.

The reference count here over-estimates, so CI only runs this after a rebuild
actually failed:  python3 dexsplit.py <decoded_dir>
"""
from __future__ import annotations

import os
import re
import shutil

LIMIT = 65000  # a little headroom under 65535
METHOD_REF = re.compile(r"(L[^;\s()]+;)->([\w$<>-]+\([^)]*\)\S+)")
FIELD_REF = re.compile(r"(L[^;\s()]+;)->([\w$-]+):(\S+)")


def _refs(path: str) -> tuple[set, set]:
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    cls = re.search(r"^\.class .*?(L\S+;)$", text, re.M).group(1)
    methods, fields = set(), set()
    for m in re.finditer(r"^\.method .*?([\w$<>-]+\([^)]*\)\S+)$", text, re.M):
        methods.add(f"{cls}->{m.group(1)}")
    for m in re.finditer(r"^\.field .*?([\w$-]+):(\S+?)(?: = .*)?$", text, re.M):
        fields.add(f"{cls}->{m.group(1)}:{m.group(2)}")
    for m in METHOD_REF.finditer(text):
        methods.add(m.group(0))
    for m in FIELD_REF.finditer(text):
        fields.add(m.group(0))
    return methods, fields


def rebalance(root: str, log=print, only: set[str] | None = None) -> int:
    """Split over-full dirs. `only`: dirs we changed (untouched dirs came from a valid dex)."""
    dirs = sorted((d for d in os.listdir(root) if d == "smali" or d.startswith("smali_classes")),
                  key=lambda d: 1 if d == "smali" else int(d[len("smali_classes"):]))
    moved_total = 0
    for d in list(dirs):
        if only is not None and d not in only:
            continue
        files = []
        for dp, _, fs in os.walk(os.path.join(root, d)):
            files += [os.path.join(dp, f) for f in fs if f.endswith(".smali")]
        files.sort()
        refs = {f: _refs(f) for f in files}

        def count(fs):
            ms, fl = set(), set()
            for f in fs:
                ms |= refs[f][0]
                fl |= refs[f][1]
            return len(ms), len(fl)

        m, f = count(files)
        if m <= LIMIT and f <= LIMIT:
            continue
        # Move classes from the end until what stays fits.
        keep = list(files)
        move = []
        while (m > LIMIT or f > LIMIT) and len(keep) > 1:
            step = max(1, len(keep) // 20)
            move += keep[-step:]
            keep = keep[:-step]
            m, f = count(keep)
        n = max(int(x[len("smali_classes"):]) for x in dirs if x != "smali") + 1 if len(dirs) > 1 else 2
        new = f"smali_classes{n}"
        dirs.append(new)
        for src in move:
            dst = os.path.join(root, new, os.path.relpath(src, os.path.join(root, d)))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.move(src, dst)
        log(f"dexsplit: {d} over the 64K limit; moved {len(move)} classes to {new} (now {m} methods, {f} fields)")
        moved_total += len(move)
    return moved_total


if __name__ == "__main__":
    import sys
    print(f"moved {rebalance(sys.argv[1])} classes")
