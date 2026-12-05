#!/usr/bin/env python3
"""Download a stock YouTube APK and verify it is signed by Google.

Usage:
  fetch_apk.py --base tubeclean/youtube/base.json --out base.apk   # pinned default
  fetch_apk.py --version 20.47.62 --out base.apk                   # APKMirror
  fetch_apk.py --url https://example/youtube.apk --out base.apk

With --base the providers are tried in order: the repo's private draft release
"base-apks" (needs GH_TOKEN), APKPure, APKMirror. Whatever the source, the file
is rejected unless its v2/v3 signing certificate is YouTube's official one, and
with --base it must also match the pinned sha256.
"""
import json
import os
import argparse
import hashlib
import html
import re
import struct
import subprocess
import sys
import zipfile

# SHA-256 of the certificate Google signs com.google.android.youtube with.
YOUTUBE_CERT_SHA256 = "3d7a1223019aa39d9ea0e3436ab7c0896bfb4fb679f4de5fe7c23f326c8f994a"
UA = "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0"
BASE = "https://www.apkmirror.com"


class FetchError(Exception):
    pass


def curl(url, out=None, referer=None):
    cmd = ["curl", "-sSLf", "--retry", "4", "--retry-all-errors", "-A", UA]
    if referer:
        cmd += ["-e", referer]
    if out:
        cmd += ["-o", out]
    cmd.append(url)
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0:
        raise FetchError(f"download failed ({r.returncode}): {url}: {r.stderr.decode().strip()[-200:]}")
    return r.stdout.decode("utf8", "replace")


def apkmirror_link(version):
    slug = version.replace(".", "-")
    rel = f"{BASE}/apk/google-inc/youtube/youtube-{slug}-release/"
    page = curl(rel)
    # Pick the variant row that is a plain APK (not BUNDLE) and universal/nodpi.
    rows = page.split('class="table-row headerFont"')
    variant = None
    for row in rows:
        text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", row))
        m = re.search(r'href="(/apk/google-inc/youtube/youtube-%s-release/[^"#]+-download/)"' % slug, row)
        if m and " APK " in f" {text} " and "BUNDLE" not in text and "universal" in text:
            variant = m.group(1)
            break
    if not variant:
        raise FetchError(f"no universal APK variant for YouTube {version} on APKMirror")
    vpage = curl(BASE + variant)
    m = re.search(r'href="([^"]*/download/\?key=[^"]+)"', vpage)
    if not m:
        raise FetchError("no download button on variant page")
    dl = BASE + html.unescape(m.group(1))
    dpage = curl(dl)
    m = re.search(r'href="(/wp-content/themes/APKMirror/download\.php\?[^"]+)"', dpage)
    if not m:
        raise FetchError("no final download link")
    return BASE + html.unescape(m.group(1)), dl


def signing_certs(path):
    """SHA-256 of every signer certificate in the APK v2/v3 signing block."""
    data = open(path, "rb").read()
    eocd = data.rfind(b"PK\x05\x06")
    cd = struct.unpack("<I", data[eocd + 16:eocd + 20])[0]
    if data[cd - 16:cd] != b"APK Sig Block 42":
        return set()
    size = struct.unpack("<Q", data[cd - 24:cd - 16])[0]
    block = data[cd - size - 8:cd - 24]

    def lp(buf, off):
        n = struct.unpack("<I", buf[off:off + 4])[0]
        return buf[off + 4:off + 4 + n], off + 4 + n

    out, off = set(), 8
    while off < len(block):
        n, ident = struct.unpack("<QI", block[off:off + 12])
        val = block[off + 12:off + 8 + n]
        off += 8 + n
        if ident in (0x7109871A, 0xF05368C0):  # v2, v3
            signers, _ = lp(val, 0)
            pos = 0
            while pos < len(signers):
                signer, pos = lp(signers, pos)
                signed, _ = lp(signer, 0)
                _, q = lp(signed, 0)          # digests
                certs, _ = lp(signed, q)
                cpos = 0
                while cpos < len(certs):
                    cert, cpos = lp(certs, cpos)
                    out.add(hashlib.sha256(cert).hexdigest())
    return out


def from_draft_release(version, out):
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not repo or not os.environ.get("GH_TOKEN"):
        raise FetchError("no GITHUB_REPOSITORY/GH_TOKEN for draft release lookup")
    name = f"youtube-{version}.apk"
    r = subprocess.run(["gh", "release", "download", "base-apks", "-R", repo, "-p", name,
                        "-O", out, "--clobber"], capture_output=True)
    if r.returncode != 0:
        raise FetchError(f"draft release: {r.stderr.decode().strip()[-200:]}")


def from_apkpure(pkg, code, out):
    for host in ("d.apkpure.com", "d.apkpure.net"):
        try:
            curl(f"https://{host}/b/APK/{pkg}?versionCode={code}", out=out)
            return
        except FetchError as e:
            last = e
    raise last


def from_apkmirror(version, out):
    link, ref = apkmirror_link(version)
    curl(link, out=out, referer=ref)


def check(path, sha=None):
    if not zipfile.is_zipfile(path):
        raise FetchError("not a zip/APK (maybe an XAPK or an HTML error page)")
    with zipfile.ZipFile(path) as z:
        if "AndroidManifest.xml" not in z.namelist():
            raise FetchError("zip has no AndroidManifest.xml (XAPK bundle?)")
    certs = signing_certs(path)
    if YOUTUBE_CERT_SHA256 not in certs:
        raise FetchError(f"REJECTED: not signed by Google (certs: {certs or 'none'})")
    got = hashlib.sha256(open(path, "rb").read()).hexdigest()
    if sha and got != sha:
        raise FetchError(f"sha256 mismatch: got {got}, pinned {sha}")
    return got


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--base", help="pinned base.json")
    g.add_argument("--version")
    g.add_argument("--url")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    if a.url:
        attempts = [("url", lambda: curl(a.url, out=a.out), None)]
    elif a.version:
        attempts = [("apkmirror", lambda: from_apkmirror(a.version, a.out), None)]
    else:
        b = json.load(open(a.base))
        attempts = [
            ("draft-release", lambda: from_draft_release(b["version"], a.out), b["sha256"]),
            ("apkpure", lambda: from_apkpure(b["package"], b["versionCode"], a.out), b["sha256"]),
            ("apkmirror", lambda: from_apkmirror(b["version"], a.out), b["sha256"]),
        ]
    for name, fn, sha in attempts:
        try:
            fn()
            got = check(a.out, sha)
            print(f"ok via {name}: {a.out} sha256={got}")
            return
        except FetchError as e:
            print(f"[{name}] {e}", file=sys.stderr)
    sys.exit("all providers failed")


if __name__ == "__main__":
    main()
