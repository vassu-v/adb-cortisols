"""YouTube Music patches.

Music is built from the same YouTube libraries as the main app, so the ad-slot,
Litho, GmsCore and stability patches are shared (see patches.py / litho.py).
Music-only: background playback, promo cards, stream spoofing (spoof.py).
"""
from __future__ import annotations

import re

import litho
import patches
import spoof
from fingerprint import Fingerprint
from smali import Index, Method, PatchError

# ------------------------------------------------------ background playback
# The player asks the player response whether the track may keep playing when
# the app is in the background: playabilityStatus -> backgroundability renderer
# -> playableInBackground. The server sets it only for Premium accounts. The
# check is a static (PlayerResponse)Z method: tests a presence bit (& 0x800) of
# playabilityStatus, compares the renderer's oneof case with the extension field
# number 64657230 (0x3da974e), then returns the renderer's boolean.
BG_FIELD = "0x3da974e"


def _is_bg_check(m: Method) -> bool:
    body = [ln.strip() for ln in m.body]
    return (any(re.fullmatch(r"const [vp]\d+, %s" % BG_FIELD, s) for s in body)
            and any(s.startswith("and-int/lit16") and s.endswith(", 0x800") for s in body)
            and any(s.startswith("iget-boolean ") for s in body))


def background_play(idx: Index, report) -> None:
    hits = []
    for cls in sorted(idx.files_containing([BG_FIELD]).get(BG_FIELD, [])):
        for m in idx.file(cls).methods:
            if ("static" in m.flags and m.ret == "Z" and len(m.param_types()) == 1
                    and m.param_types()[0].startswith("L") and _is_bg_check(m)):
                hits.append(m)
    if len(hits) != 1:
        raise PatchError(f"background play: expected 1 playableInBackground check, got {[h.ref for h in hits]}")
    (m,) = hits
    m.replace_body("const/4 v0, 0x1\n    return v0", locals_=1)
    report.ok("background-play", f"playableInBackground always true: {m.ref}")


# ------------------------------------------------------ promo mealbar cards
# YT Music's own "mealbar" (bottom promo card: Premium offers, feature promos) is a
# Snackbar-style view class. Its show() hands (duration, callback, token) to the
# mealbar queue manager; skipping that call means the card is never displayed.
MEALBAR_ANCHOR = "No suitable parent found from the given view. Please provide a valid view."
MEALBAR_LAYOUT_TYPE = "/mealbar/MusicMealbar$MealbarLayout;"
SHOW_RE = re.compile(r"invoke-virtual \{[vp]\d+, [vp]\d+, [vp]\d+, [vp]\d+\}, L[^;]+;->\w+\(IL[^;]+;L[^;]+;\)V$")


def promo_mealbar(idx: Index, report) -> None:
    hits = []
    for cls in sorted(idx.string_classes(MEALBAR_ANCHOR)):
        f = idx.file(cls)
        if not any(ln.startswith(".field") and ln.endswith(MEALBAR_LAYOUT_TYPE) for ln in f.lines):
            continue
        for m in f.methods:
            if m.ret != "V" or m.param_types() or "static" in m.flags:
                continue
            body = [ln.strip() for ln in m.body]
            if any(SHOW_RE.match(s) for s in body) and any(re.match(r"iget [vp]\d+, p0, \S+:I$", s) for s in body):
                hits.append(m)
    if len(hits) != 1:
        raise PatchError(f"promo mealbar: expected 1 show() method, got {[h.ref for h in hits]}")
    hits[0].insert_at_start("return-void")
    report.ok("premium-popups", f"promo mealbar cards never shown: {hits[0].ref}")


ALL = [
    ("video-ads", patches.video_ads),
    ("gms-checks", patches.gms_checks),
    ("kids-onboarding", patches.kids_onboarding),
    ("primes-check", patches.primes_check),
    ("litho-ads", litho.apply),
    ("background-play", background_play),
    ("premium-popups", promo_mealbar),
    ("stream-spoof", spoof.apply_all),
]
