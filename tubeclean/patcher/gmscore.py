"""Non-root support: run the re-signed app against GmsCore (app.revanced.android.gms).

A re-signed YouTube cannot talk to real Google Play services (signature
mismatch), and cannot share a package name with the stock app. So:

1. Rename the package (apktool's renameManifestPackage) and every
   authority / permission YouTube declares under its own name, so the patched
   app installs next to stock YouTube.
2. Point Google-services lookups at GmsCore: the GMS package name and the
   authorities / permissions GmsCore re-declares under "app.revanced.".
   (The list is derived from GmsCore's own manifest: youtube/gmscore_map.json.)
   Intent *actions* stay "com.google.android.*" - GmsCore listens on those.
3. Ask GmsCore to present us as stock YouTube (spoofed name + signature
   meta-data, keys taken from GmsCore's PackageSpoofUtils).
"""
from __future__ import annotations

import json
import os
import re

from smali import CONST_STRING_RE, Index, unescape

STOCK_PACKAGE = "com.google.android.youtube"
NEW_PACKAGE = "app.revanced.android.youtube"
GMSCORE = "app.revanced.android.gms"
YOUTUBE_CERT_SHA1 = "24bb24c05e47e0aefa68a58a766179d9b613a600"

HERE = os.path.dirname(os.path.abspath(__file__))
MAP_FILE = os.path.join(HERE, "..", "youtube", "gmscore_map.json")


def to_gmscore(name: str) -> str:
    assert name.startswith("com.google.")
    return "app.revanced." + name[len("com.google."):]


def build_string_map(own_names: set[str]) -> dict[str, str]:
    """Exact string -> replacement, for both code and manifest."""
    m = json.load(open(MAP_FILE))
    out = {m["gms_package"][0]: m["gms_package"][1]}
    for a in m["authorities"]:
        out[a] = to_gmscore(a)
        out["content://" + a] = "content://" + to_gmscore(a)
    for p in m["permissions"]:
        out[p] = to_gmscore(p)
    for n in own_names:
        out[n] = NEW_PACKAGE + n[len(STOCK_PACKAGE):]
        out["content://" + n] = "content://" + out[n]
    return out


def own_manifest_names(manifest: str) -> set[str]:
    """Authorities and permissions YouTube declares under its own package."""
    names = set()
    for a in re.findall(r'android:authorities="([^"]+)"', manifest):
        names.update(x for x in a.split(";") if x.startswith(STOCK_PACKAGE))
    for p in re.findall(r'<permission\b[^>]*android:name="([^"]+)"', manifest):
        if p.startswith(STOCK_PACKAGE):
            names.add(p)
    # Permissions that are used but defined under our package elsewhere (e.g. *.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION)
    for p in re.findall(r'android:(?:name|permission)="(%s\.[^"]*permission[^"]*)"' % re.escape(STOCK_PACKAGE), manifest, re.I):
        names.add(p)
    return names


def patch_manifest(root: str, smap: dict[str, str]) -> list[str]:
    path = os.path.join(root, "AndroidManifest.xml")
    text = open(path, encoding="utf-8").read()
    log = []

    def sub_attr(match):
        attr, val = match.group(1), match.group(2)
        if attr == "authorities":
            parts = [smap.get(x, x) for x in val.split(";")]
            new = ";".join(parts)
        else:
            new = smap.get(val, val)
        if new != val:
            log.append(f"manifest {attr}: {val} -> {new}")
        return f'android:{attr}="{new}"'

    text = re.sub(r'android:(authorities|name|permission|readPermission|writePermission)="([^"]+)"', sub_attr, text)

    # Spoof metadata for GmsCore, inserted as first children of <application>.
    meta = (f'<meta-data android:name="{GMSCORE}.SPOOFED_PACKAGE_NAME" android:value="{STOCK_PACKAGE}"/>'
            f'<meta-data android:name="{GMSCORE}.SPOOFED_PACKAGE_SIGNATURE" android:value="{YOUTUBE_CERT_SHA1}"/>')
    text, n = re.subn(r"(<application\b[^>]*>)", r"\1" + meta, text, count=1)
    if n != 1:
        raise RuntimeError("no <application> tag")
    # A re-signed split-less APK must not demand splits from Play.
    text = re.sub(r'\s+android:(requiredSplitTypes|splitTypes)="[^"]*"', "", text)
    text = re.sub(r'\s+android:isSplitRequired="true"', "", text)
    text = re.sub(r'<meta-data android:name="com\.android\.vending\.splits(\.required)?"[^>]*/>', "", text)
    open(path, "w", encoding="utf-8", newline="\n").write(text)
    log.append("manifest: GmsCore spoof meta-data added")
    return log


def patch_apktool_yml(root: str) -> None:
    """Rename the package at link time (aapt rename-manifest-package)."""
    path = os.path.join(root, "apktool.yml")
    y = open(path, encoding="utf-8").read()
    if "renameManifestPackage:" in y:
        y = re.sub(r"renameManifestPackage:.*", f"renameManifestPackage: {NEW_PACKAGE}", y)
    elif "packageInfo:" in y:
        y = y.replace("packageInfo:", f"packageInfo:\n  renameManifestPackage: {NEW_PACKAGE}", 1)
    else:
        y += f"\npackageInfo:\n  renameManifestPackage: {NEW_PACKAGE}\n"
    open(path, "w", encoding="utf-8", newline="\n").write(y)


def patch_code_strings(idx: Index, smap: dict[str, str]) -> int:
    """Rewrite const-string literals that exactly equal a mapped name."""
    classes = sorted({c for k in smap for c in idx.string_classes(k)})
    changed = 0
    for cls in classes:
        f = idx.file(cls)
        for i, ln in enumerate(f.lines):
            m = CONST_STRING_RE.match(ln)
            if not m:
                continue
            val = unescape(m.group(1))
            if val in smap:
                f.lines[i] = ln.replace(f'"{m.group(1)}"', f'"{smap[val]}"')
                f.dirty = True
                changed += 1
    return changed


def apply(root: str, idx: Index, report) -> None:
    manifest = open(os.path.join(root, "AndroidManifest.xml"), encoding="utf-8").read()
    own = own_manifest_names(manifest)
    smap = build_string_map(own)
    for line in patch_manifest(root, smap):
        report.detail("gmscore", line)
    patch_apktool_yml(root)
    n = patch_code_strings(idx, smap)
    if n == 0:
        raise RuntimeError("gmscore: no GMS strings found in code - fingerprint drift?")
    report.ok("gmscore", f"package -> {NEW_PACKAGE}; {len(own)} own names renamed; {n} code strings redirected")
