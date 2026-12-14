"""Non-root support: run the re-signed app against GmsCore (app.revanced.android.gms).

A re-signed YouTube cannot talk to real Google Play services (signature
mismatch), and cannot share a package name with the stock app. So:

1. Rename the package (manifest package=, resources keep the stock name) and every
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
# Launcher / app-info name, so it is distinguishable from stock YouTube installed alongside.
APP_LABEL = "YouTube Clean"

# Per-app settings (package names, Google signing cert, label). configure() switches them.
PROFILES = {
    "youtube": dict(stock="com.google.android.youtube", new="app.revanced.android.youtube",
                    cert_sha1="24bb24c05e47e0aefa68a58a766179d9b613a600", label="YouTube Clean"),
    "music": dict(stock="com.google.android.apps.youtube.music",
                  new="app.revanced.android.apps.youtube.music",
                  cert_sha1="afb0fed5eeaebdd86f56a97742f4b6b33ef59875", label="YouTube Music Clean"),
}


def configure(app: str) -> None:
    global STOCK_PACKAGE, NEW_PACKAGE, YOUTUBE_CERT_SHA1, APP_LABEL
    p = PROFILES[app]
    STOCK_PACKAGE, NEW_PACKAGE, YOUTUBE_CERT_SHA1, APP_LABEL = p["stock"], p["new"], p["cert_sha1"], p["label"]


def relabel(root: str, label: str | None = None) -> int:
    """Set a literal label on <application> and every launcher activity/alias.

    Only the manifest changes; YouTube's own string resources (used inside the
    app) are left alone.
    """
    label = label or APP_LABEL
    path = os.path.join(root, "AndroidManifest.xml")
    text = open(path, encoding="utf-8").read()

    def set_label(tag: str) -> str:
        if 'android:label="' in tag:
            return re.sub(r'android:label="[^"]*"', f'android:label="{label}"', tag, count=1)
        return re.sub(r"(<[\w-]+)", rf'\1 android:label="{label}"', tag, count=1)

    text, n = re.subn(r"<application\b[^>]*>", lambda m: set_label(m.group(0)), text, count=1)
    if n != 1:
        raise RuntimeError("no <application> tag to relabel")
    count = 0
    # Walk backwards so earlier offsets stay valid while tags grow.
    for m in reversed(list(re.finditer(r"android\.intent\.category\.LAUNCHER", text))):
        start = max(text.rfind("<activity ", 0, m.start()), text.rfind("<activity-alias ", 0, m.start()))
        end = text.find(">", start) + 1
        tag = text[start:end]
        new = set_label(tag)
        text = text[:start] + new + text[end:]
        count += 1
    if count == 0:
        raise RuntimeError("no launcher activity found to relabel")
    open(path, "w", encoding="utf-8", newline="\n").write(text)
    return count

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
    # Google account type: GmsCore's authenticator is registered as "app.revanced".
    # Without this, AccountManager.addAccount("com.google") finds no authenticator
    # and sign-in silently does nothing.
    for old, new in m.get("account_types", []):
        out[old] = new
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
    # <memory-budget> (newer Android memory hint) uses attributes apktool's framework
    # does not know yet, so aapt2 cannot rebuild it. It is only a hint; drop it.
    text, n = re.subn(r"<memory-budget\b[^>]*?(?:/>|>.*?</memory-budget>)", "", text, flags=re.S)
    if n:
        log.append(f"manifest: removed {n} <memory-budget> hint(s)")
    open(path, "w", encoding="utf-8", newline="\n").write(text)
    log.append("manifest: GmsCore spoof meta-data added")
    return log


def rename_package(root: str) -> None:
    """Rename the package in the manifest *and* the resource table.

    YouTube resolves server-driven icons/animations by name with
    getIdentifier(name, "drawable", context.getPackageName()). Android matches
    that package against the resource table's package name, so the table must
    carry the new name too - with the stock name every such lookup returns 0
    and icons/buttons vanish (seen on device: Shorts and watch-page actions).
    apktool 3 links the table under the manifest package unless
    resourcesInfo.packageName is set, so we make sure it isn't pinned to the
    stock name. Resource IDs are unchanged; all component names in YouTube's
    manifest are fully qualified, so no class moves.
    """
    mpath = os.path.join(root, "AndroidManifest.xml")
    text = open(mpath, encoding="utf-8").read()
    if re.search(r'android:name="\.', text):
        raise RuntimeError("manifest has relative component names; package rename would break them")
    text, n = re.subn(r'(<manifest\b[^>]*\bpackage=")%s(")' % re.escape(STOCK_PACKAGE), r"\g<1>%s\2" % NEW_PACKAGE, text, count=1)
    if n != 1:
        raise RuntimeError("manifest package attribute not found")
    open(mpath, "w", encoding="utf-8", newline="\n").write(text)

    ypath = os.path.join(root, "apktool.yml")
    y = open(ypath, encoding="utf-8").read()
    if not re.search(r"^resourcesInfo:", y, re.M):
        raise RuntimeError("apktool.yml has no resourcesInfo section (apktool version changed?)")
    if re.search(r"^  packageName:", y, re.M):
        y = re.sub(r"^  packageName:.*$", f"  packageName: {NEW_PACKAGE}", y, flags=re.M)
    open(ypath, "w", encoding="utf-8", newline="\n").write(y)


def rewrite(val: str, smap: dict[str, str]) -> str | None:
    """Exact names, plus content:// URIs with a path under a mapped authority."""
    if val in smap:
        return smap[val]
    if val.startswith("content://"):
        auth, sep, rest = val[len("content://"):].partition("/")
        if sep and auth in smap:
            return f"content://{smap[auth]}/{rest}"
    return None


def patch_code_strings(idx: Index, smap: dict[str, str]) -> int:
    """Rewrite const-string literals that name a GMS/GSF/YouTube package resource."""
    classes = set()
    for val in idx.all_strings():
        if rewrite(val, smap) is not None:
            classes |= idx.string_classes(val)
    changed = 0
    for cls in sorted(classes):
        f = idx.file(cls)
        for i, ln in enumerate(f.lines):
            m = CONST_STRING_RE.match(ln)
            if not m:
                continue
            new = rewrite(unescape(m.group(1)), smap)
            if new is not None:
                f.lines[i] = ln.replace(f'"{m.group(1)}"', f'"{new}"')
                f.dirty = True
                changed += 1
    return changed


def apply(root: str, idx: Index, report) -> None:
    manifest = open(os.path.join(root, "AndroidManifest.xml"), encoding="utf-8").read()
    own = own_manifest_names(manifest)
    smap = build_string_map(own)
    for line in patch_manifest(root, smap):
        report.detail("gmscore", line)
    rename_package(root)
    n_launch = relabel(root)
    report.detail("gmscore", f'app label -> "{APP_LABEL}" ({n_launch} launcher entr{"y" if n_launch == 1 else "ies"})')
    n = patch_code_strings(idx, smap)
    if n == 0:
        raise RuntimeError("gmscore: no GMS strings found in code - fingerprint drift?")
    report.ok("gmscore", f"package -> {NEW_PACKAGE}; {len(own)} own names renamed; {n} code strings redirected")
