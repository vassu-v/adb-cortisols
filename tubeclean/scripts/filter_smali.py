#!/usr/bin/env python3
"""Copy only the smali files that match analysis markers (keeps CI dumps small).

  filter_smali.py <apktool_dir> <out_dir> <regex> [<regex> ...]
"""
import os
import re
import shutil
import sys

src, dst, pats = sys.argv[1], sys.argv[2], [re.compile(p) for p in sys.argv[3:]]
n = 0
for d in sorted(os.listdir(src)):
    if not (d == "smali" or d.startswith("smali_classes")):
        continue
    for dp, _, fs in os.walk(os.path.join(src, d)):
        for f in fs:
            p = os.path.join(dp, f)
            text = open(p, encoding="utf-8", errors="replace").read()
            if any(r.search(text) for r in pats):
                out = os.path.join(dst, os.path.relpath(p, src))
                os.makedirs(os.path.dirname(out), exist_ok=True)
                shutil.copyfile(p, out)
                n += 1
print(f"{n} files kept")
