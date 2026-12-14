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
            # logger.log(msg): static call (20.x) or interface/virtual call on a logger (21.x)
            used = re.match(r"invoke-(?:static|interface|virtual) \{(?:[vp]\d+, )?([vp]\d+)\}, L[^;]+;->\w+\(Ljava/lang/String;\)V", s)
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


# Primes (Google's internal perf telemetry) deliberately crashes the app
# ("CrashOnBadPrimesConfiguration") when it sees activity lifecycle events
# before it was initialised - which happens with the renamed package when a
# youtube.com link cold-starts UrlActivity. The check only logs or crashes, so
# skip it. Telemetry-only; no behaviour or UI change.
PRIMES_CHECK = Fingerprint(
    name="primes lifecycle crash check",
    strings=["Primes did not observe lifecycle events in the expected order. %s is not initializing in Application#onCreate"],
    returns="V",
    params=[],
)


def primes_check(idx: Index, report) -> None:
    (m,) = PRIMES_CHECK.find(idx)
    m.insert_at_start("return-void")
    report.ok("stability", f"Primes bad-configuration crash disabled: {m.ref}")


# ------------------------------------------------------- Premium/promo popups
# "Mealbars" are the bottom pop-up cards YouTube uses for promotions ("Try YouTube
# Premium", free-trial offers, feature promos). One controller inflates the
# "mealbar" layout and asks a single shouldShow(model) check before showing a
# card; the check is the method that tests isAcceptingText() and the card's
# texts. Returning false means no mealbar card is ever shown.
def _resource_id(idx: Index, rtype: str, name: str) -> str | None:
    import os
    pub = os.path.join(idx.root, "res", "values", "public.xml")
    if not os.path.exists(pub):
        return None
    m = re.search(r'<public type="%s" name="%s" id="(0x[0-9a-f]+)"' % (rtype, re.escape(name)),
                  open(pub, encoding="utf-8").read())
    return m.group(1) if m else None


def premium_popups(idx: Index, report) -> None:
    layout = _resource_id(idx, "layout", "mealbar")
    if not layout:
        raise PatchError("premium popups: no 'mealbar' layout resource")
    lit = re.compile(r"const(?:/high16|/16)? [vp]\d+, %s$" % layout)

    def is_should_show(m: Method) -> bool:
        if not any(lit.search(ln.strip()) for ln in m.file.lines):
            return False
        body = "\n".join(m.body)
        return ("InputMethodManager;->isAcceptingText()Z" in body
                and body.count("Landroid/text/TextUtils;->isEmpty(Ljava/lang/CharSequence;)Z") >= 2)

    fp = Fingerprint(name="mealbar shouldShow", strings=["input_method"], returns="Z",
                     params=["L*"], static=False, extra=is_should_show)
    (m,) = fp.find(idx)
    m.replace_body("const/4 v0, 0x0\n    return v0", locals_=1)
    report.ok("premium-popups", f"promo mealbar cards never shown: {m.ref}")


ALL = [
    ("video-ads", video_ads),
    ("gms-checks", gms_checks),
    ("kids-onboarding", kids_onboarding),
    ("primes-check", primes_check),
    ("premium-popups", premium_popups),
]
