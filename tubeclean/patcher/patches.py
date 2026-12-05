"""The actual patches. Ads only, plus the minimum GmsCore needs to start.

Each patch finds its target with a Fingerprint (strings + shape), never by
obfuscated class/method names, so it survives YouTube re-obfuscation as long
as the behaviour (and its log strings) stays.
"""
from __future__ import annotations

import re

from fingerprint import Fingerprint
from smali import Index, Method, PatchError


# ---------------------------------------------------------------- video ads
# YouTube schedules every ad (pre/mid/post-roll, in-player overlays, survey,
# below-player companions) as a "slot" that is entered when its trigger
# activates. The slot director processes activated triggers in one method;
# returning from it means no ad slot ever fills or enters.
AD_TRIGGERS = Fingerprint(
    name="ad slot trigger activation",
    strings=["TriggerBundle doesn't have the required metadata specified by the trigger "],
    returns="V",
    params=["Ljava/util/List;"],
)


def video_ads(idx: Index, report) -> None:
    (m,) = AD_TRIGGERS.find(idx)
    m.insert_at_start("return-void")
    report.ok("video-ads", f"ad trigger activation disabled: {m.ref}")


# ------------------------------------------------------- GmsCore start-up
# Play services availability: GooglePlayServicesUtilLight.isGooglePlayServicesAvailable
# compares the GMS package signature against Google's keys. GmsCore is signed
# by someone else, so report SUCCESS (0).
GMS_AVAILABLE = Fingerprint(
    name="play services availability",
    strings=["Google Play services out of date for "],
    returns="I",
    params=["Landroid/content/Context;", "I"],
    static=True,
)

# GoogleSignatureVerifier.isGoogleSigned(PackageInfo, allowTestKeys): treat the
# (renamed) GMS package as Google-signed.
GMS_SIGNED = Fingerprint(
    name="google signature check",
    strings=["com.android.vending", "com.google.android.gms"],
    returns="Z",
    params=["Landroid/content/pm/PackageInfo;", "Z"],
    static=True,
)


def gms_checks(idx: Index, report) -> None:
    (m,) = GMS_AVAILABLE.find(idx)
    m.ensure_locals(1)
    m.insert_at_start("const/4 v0, 0x0\nreturn v0")
    report.ok("gmscore", f"play services availability -> SUCCESS: {m.ref}")
    (m,) = GMS_SIGNED.find(idx)
    m.ensure_locals(1)
    m.insert_at_start("const/4 v0, 0x1\nreturn v0")
    report.ok("gmscore", f"GMS package treated as Google-signed: {m.ref}")


# When the kids-onboarding status cannot be fetched (it goes through Play
# services) YouTube closes itself with finishAffinity(). Drop those calls.
KIDS_FINISH = Fingerprint(
    name="kids onboarding finish",
    strings=["Failed to fetch kids onboarding status, finishing the App."],
    expect=(1, 4),
)
FINISH_RE = re.compile(r"^\s*invoke-virtual \{[vp]\d+\}, L[^;]+;->finishAffinity\(\)V$")


def kids_onboarding(idx: Index, report) -> None:
    """Only finishAffinity() calls shortly after the failure message is logged."""
    msg = KIDS_FINISH.strings[0]
    removed = 0
    for m in KIDS_FINISH.find(idx):
        lines = m.file.lines
        regs = set()
        for i in range(m.start, m.end):
            s = lines[i].strip()
            if s.startswith("const-string") and msg.replace("'", "\\'") in s:
                regs.add(s.split()[1].rstrip(","))
        for i in range(m.start, m.end):
            s = lines[i].strip()
            used = re.match(r"invoke-static \{([vp]\d+)\}, L[^;]+;->\w+\(Ljava/lang/String;\)V", s)
            if not (used and used.group(1) in regs):
                continue
            for j in range(i + 1, min(i + 40, m.end)):
                if FINISH_RE.match(lines[j]):
                    lines[j] = "    # tubeclean: finishAffinity() removed (kids onboarding needs real Play services)"
                    removed += 1
                    break
        m.file.dirty = True
    if not removed:
        raise PatchError("kids onboarding: no finishAffinity() call next to the log string")
    report.ok("gmscore", f"kids-onboarding exit removed ({removed} call(s))")


ALL = [
    ("video-ads", video_ads),
    ("gms-checks", gms_checks),
    ("kids-onboarding", kids_onboarding),
]
