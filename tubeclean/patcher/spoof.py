"""Stream spoofing: fix playback that stalls after about one minute.

YouTube's video servers (GVS) give an app only ~60 s of media unless its
requests carry a valid proof-of-origin token. Google's own app makes that token
through Play Integrity / DroidGuard, which a re-signed app on microG cannot pass,
so every track stops loading at 0:59.

Fix: when the app builds its streaming model for a track, swap in the
StreamingData (the list of audio/video URLs) from a second player request made
as a client that the servers do not ask for a token (see
extension/src/app/tubeclean/StreamSpoof.java). Everything else in the player
response - title, artwork, lyrics, queue, likes, account, playback stats - is
the app's own, so the app looks and behaves the same.

Hook point: the app's streaming-data model has a constructor that takes
(StreamingData, VideoDetails, ...) and copies videoDetails.videoId. Every
playback path builds one, so it is a single choke point. The class names are
obfuscated, but StreamingData keeps its real name because native code uses it.
"""
from __future__ import annotations

import re

from smali import Index, PatchError

SD = "Lcom/google/protos/youtube/api/innertube/StreamingDataOuterClass$StreamingData;"
HOOK = f"Lapp/tubeclean/StreamSpoof;->streamingData({SD}Ljava/lang/String;){SD}"
CTOR_PREFIX = f".method public constructor <init>({SD}L"
REG = r"[vp]\d+"


def _find_ctors(idx: Index):
    for cls in sorted(idx.files_containing([CTOR_PREFIX]).get(CTOR_PREFIX, [])):
        f = idx.file(cls)
        for m in f.methods:
            if m.name == "<init>" and m.params.startswith(SD + "L"):
                yield m


def _plan(m):
    """Work out the registers that hold StreamingData / VideoDetails and the
    videoId field. Returns (insert_index, sd_reg, vd_reg, vd_type, vid_field) or None."""
    lines = m.file.lines
    vd_type = m.param_types()[1]
    sd_reg = vd_reg = None
    for i in range(m.start + 1, m.end):
        s = lines[i].strip()
        mm = re.fullmatch(rf"move-object(?:/from16|/16)? ({REG}), p1", s)
        if mm and sd_reg is None:
            sd_reg = mm.group(1)
        mm = re.fullmatch(rf"move-object(?:/from16|/16)? ({REG}), p2", s)
        if mm and vd_reg is None:
            vd_reg = mm.group(1)
    sd_reg = sd_reg or "p1"
    vd_reg = vd_reg or "p2"
    # The first time the constructor stores StreamingData into its own field.
    store = re.compile(rf"iput-object {re.escape(sd_reg)}, {REG}, {re.escape(m.cls)}->\w+:{re.escape(SD)}$")
    vid = re.compile(rf"iget-object {REG}, {re.escape(vd_reg)}, {re.escape(vd_type)}->(\w+):Ljava/lang/String;$")
    insert_at = vid_field = None
    for i in range(m.start + 1, m.end):
        s = lines[i].strip()
        if insert_at is None and store.match(s):
            insert_at = i
        mm = vid.match(s)
        if mm and vid_field is None:
            vid_field = mm.group(1)
    if insert_at is None or vid_field is None:
        return None
    return insert_at, sd_reg, vd_reg, vd_type, vid_field


def _temp_register(m, before: int, avoid: set[str]) -> str:
    """A low local register that nothing writes before `before` (so it is free)."""
    locals_line = next((m.file.lines[i].split() for i in range(m.start + 1, m.end)
                        if m.file.lines[i].strip().startswith(".locals")), None)
    if not locals_line:
        raise PatchError(f"stream spoof: {m.ref} has no .locals")
    n = int(locals_line[1], 0)
    used = set(re.findall(r"\bv\d+\b", "\n".join(m.file.lines[m.start + 1:before]))) | avoid
    for k in range(min(n, 16)):
        if f"v{k}" not in used:
            return f"v{k}"
    raise PatchError(f"stream spoof: no free low register in {m.ref}")


def apply(idx: Index, report) -> None:
    plans = []
    for m in _find_ctors(idx):
        p = _plan(m)
        if p:
            plans.append((m, p))
    if len(plans) != 1:
        raise PatchError(f"stream spoof: expected 1 streaming-data constructor, got {[m.ref for m, _ in plans]}")
    m, (at, sd_reg, vd_reg, vd_type, vid_field) = plans[0]
    for r in (sd_reg, vd_reg):
        if not re.fullmatch(r"v([0-9]|1[0-5])", r):
            raise PatchError(f"stream spoof: register {r} in {m.ref} is not a low local")
    tmp = _temp_register(m, at, {sd_reg, vd_reg})
    code = [
        f"if-eqz {vd_reg}, :tubeclean_spoof_skip",
        f"iget-object {tmp}, {vd_reg}, {vd_type}->{vid_field}:Ljava/lang/String;",
        f"invoke-static {{{sd_reg}, {tmp}}}, {HOOK}",
        f"move-result-object {sd_reg}",
        ":tubeclean_spoof_skip",
    ]
    m.file.lines[at:at] = ["    " + c for c in code] + [""]
    m.file.dirty = True
    m.file.reindex()
    report.ok("stream-spoof", f"StreamingData replaced per track: {m.ref} (videoId {vd_type}->{vid_field})")


# ------------------------------------------------ media requests for swapped URLs
# The player's network data source rewrites every /videoplayback request into the
# "UMP" form (POST, &ump=1, protobuf body carrying the app's client info and token).
# The servers answer that with HTTP 400 for URLs issued to another client, so the
# swapped streams never start. The same data source has a pass-through path (a plain
# GET with a Range header) that it uses when its wrapped source is not Cronet; take
# that path for swapped URLs only. Anchors: method b(DataSpec)J with "ump" and
# "/videoplayback", starting with `iget-boolean vA, p0, <useUmp>` / `if-nez vA`.
PLAIN = "Lapp/tubeclean/StreamSpoof;->plainRequest(Landroid/net/Uri;)Z"


def ump_passthrough(idx: Index, report) -> None:
    hits = []
    for cls in sorted(idx.string_classes("ump") & idx.string_classes("/videoplayback")):
        f = idx.file(cls)
        for m in f.methods:
            if m.ret != "J" or len(m.param_types()) != 1 or "static" in m.flags:
                continue
            strs = m.strings()
            if "ump" not in strs or "/videoplayback" not in strs:
                continue
            code = [(i, m.file.lines[i].strip()) for i in range(m.start + 1, m.end)
                    if m.file.lines[i].strip() and not m.file.lines[i].strip().startswith((".", "#"))]
            if len(code) < 3:
                continue
            first = re.fullmatch(rf"iget-boolean (v\d+), p0, {re.escape(cls)}->\w+:Z", code[0][1])
            if not first:
                continue
            reg = first.group(1)
            if not any(re.fullmatch(rf"if-nez {reg}, :\w+", s) for _, s in code[1:4]):
                continue
            uri = next((mm.group(1) for _, s in code
                        if (mm := re.fullmatch(rf"iget-object v\d+, p1, (L[^;]+;->\w+):Landroid/net/Uri;", s))), None)
            if uri:
                hits.append((m, code[0][0], reg, uri))
    if len(hits) != 1:
        raise PatchError(f"stream spoof: expected 1 UMP data source, got {[h[0].ref for h in hits]}")
    m, at, reg, uri = hits[0]
    tmp = "v1" if reg != "v1" else "v2"
    code = [
        f"if-eqz {reg}, :tubeclean_plain_done",
        f"move-object/from16 {tmp}, p1",
        f"iget-object {tmp}, {tmp}, {uri}:Landroid/net/Uri;",
        f"invoke-static {{{tmp}}}, {PLAIN}",
        f"move-result {tmp}",
        f"if-eqz {tmp}, :tubeclean_plain_done",
        f"const/4 {reg}, 0x0",
        ":tubeclean_plain_done",
    ]
    m.file.lines[at + 1:at + 1] = ["    " + c for c in code]
    m.file.dirty = True
    m.file.reindex()
    report.ok("stream-spoof-requests", f"swapped URLs fetched as plain GET: {m.ref}")


def apply_all(idx: Index, report) -> None:
    apply(idx, report)
    ump_passthrough(idx, report)
