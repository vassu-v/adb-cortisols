#!/usr/bin/env python3
"""Download a stock YouTube APK and verify it is signed by Google.

Usage:
  fetch_apk.py --version 20.47.62 --out base.apk
  fetch_apk.py --url https://example/youtube.apk --out base.apk

With --version the APK comes from APKMirror (the universal "APK" variant, not a
bundle). Whatever the source, the file is rejected unless its v2/v3 signing
certificate is YouTube's official one, so a mirror can never feed us a
tampered base.
"""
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


def curl(url, out=None, referer=None):
    cmd = ["curl", "-sSLf", "--retry", "4", "--retry-all-errors", "-A", UA]
    if referer:
        cmd += ["-e", referer]
    if out:
        cmd += ["-o", out]
    cmd.append(url)
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0:
        sys.exit(f"download failed ({r.returncode}): {url}\n{r.stderr.decode()}")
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
        sys.exit(f"no universal APK variant for YouTube {version} on APKMirror")
    vpage = curl(BASE + variant)
    m = re.search(r'href="([^"]*/download/\?key=[^"]+)"', vpage)
    if not m:
        sys.exit("no download button on variant page")
    dl = BASE + html.unescape(m.group(1))
    dpage = curl(dl)
    m = re.search(r'href="(/wp-content/themes/APKMirror/download\.php\?[^"]+)"', dpage)
    if not m:
        sys.exit("no final download link")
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


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--version")
    g.add_argument("--url")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    if a.url:
        curl(a.url, out=a.out)
    else:
        link, ref = apkmirror_link(a.version)
        curl(link, out=a.out, referer=ref)

    if not zipfile.is_zipfile(a.out):
        sys.exit("downloaded file is not an APK")
    certs = signing_certs(a.out)
    if YOUTUBE_CERT_SHA256 not in certs:
        sys.exit(f"REJECTED: not signed by Google (certs: {certs or 'none'})")
    print(f"ok: {a.out} ({hashlib.sha256(open(a.out, 'rb').read()).hexdigest()})")


if __name__ == "__main__":
    main()
