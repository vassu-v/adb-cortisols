"""YouTube Music patches.

Music is built from the same YouTube libraries as the main app, so the ad-slot,
Litho, GmsCore and stability patches are shared (see patches.py / litho.py).
Music-only: background playback.
"""
from __future__ import annotations

import re

import litho
import patches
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


ALL = [
    ("video-ads", patches.video_ads),
    ("gms-checks", patches.gms_checks),
    ("kids-onboarding", patches.kids_onboarding),
    ("primes-check", patches.primes_check),
    ("litho-ads", litho.apply),
    ("background-play", background_play),
]
