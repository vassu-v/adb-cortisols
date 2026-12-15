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
# The player sends /videoplayback requests as "UMP": a POST whose protobuf body carries
# the app's own client info and token. The servers answer that with HTTP 400 for URLs
# issued to another client, so swapped streams never start (seen on a real phone:
# fmt 140, rc 400, er 2004). For swapped URLs only, the request is rebuilt as a plain
# GET without a body (the server accepts that) and sent down the data source's
# pass-through path, which skips the UMP rewrite.
# Anchors: data source method b(DataSpec)J with "ump" and "/videoplayback" that starts
# `iget-boolean vA, p0, <useUmp>` / `if-nez vA`; DataSpec = its parameter type; the
# DataSpec builder = the class with a constructor taking a DataSpec and a no-arg method
# returning one; method/body/headers = the first I / [B / Map fields it copies.
PLAIN = "Lapp/tubeclean/StreamSpoof;->plainRequest(Landroid/net/Uri;)Z"
LOGREQ = "Lapp/tubeclean/StreamSpoof;->logRequest(Ljava/lang/Object;I[BLjava/util/Map;)V"


def _builder(idx: Index, spec: str):
    needle = f".method public constructor <init>({spec})V"
    found = []
    for cls in sorted(idx.files_containing([needle]).get(needle, [])):
        f = idx.file(cls)
        ctor = next((m for m in f.methods if m.name == "<init>" and m.params == spec), None)
        build = next((m for m in f.methods if m.ret == spec and not m.params and "static" not in m.flags), None)
        if not ctor or not build:
            continue
        copied = {}
        body = [ln.strip() for ln in ctor.body if ln.strip() and not ln.strip().startswith((".", "#"))]
        for i, ln in enumerate(body):
            mm = re.fullmatch(rf"iget(?:-object)? (v\d+), p1, {re.escape(spec)}->(\w+):(I|\[B|Ljava/util/Map;)", ln)
            if not mm or mm.group(3) in copied:
                continue
            nxt = next((b for b in body[i + 1:i + 4] if b.startswith("iput")), "")
            m2 = re.fullmatch(rf"iput(?:-object)? {mm.group(1)}, p0, {re.escape(cls)}->(\w+):{re.escape(mm.group(3))}", nxt)
            if m2:
                copied[mm.group(3)] = (mm.group(2), m2.group(1))
        if set(copied) == {"I", "[B", "Ljava/util/Map;"}:
            found.append((cls, build.name, copied))
    if len(found) != 1:
        raise PatchError(f"stream spoof: expected 1 DataSpec builder for {spec}, got {[f[0] for f in found]}")
    return found[0]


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
            # optional prologue copying p0/p1 into locals (20.x does this)
            this, aliases, k = "p0", ["p1"], 0
            while k < len(code) and (mm := re.fullmatch(r"move-object(?:/from16|/16)? (v\d+), (p0|p1)", code[k][1])):
                if mm.group(2) == "p0":
                    this = mm.group(1)
                else:
                    aliases.append(mm.group(1))
                k += 1
            if len(code) < k + 3:
                continue
            first = re.fullmatch(rf"iget-boolean (v\d+), {this}, {re.escape(cls)}->\w+:Z", code[k][1])
            if not first:
                continue
            reg = first.group(1)
            if not any(re.fullmatch(rf"if-nez {reg}, :\w+", s) for _, s in code[k + 1:k + 4]):
                continue
            alias_re = "|".join(re.escape(a) for a in aliases)
            uri = next((mm.group(1) for _, s in code
                        if (mm := re.fullmatch(rf"iget-object v\d+, (?:{alias_re}), (L[^;]+;->\w+):Landroid/net/Uri;", s))), None)
            if uri:
                hits.append((m, code[k][0], reg, uri, [a for a in aliases if a != "p1"], this))
    if len(hits) != 1:
        raise PatchError(f"stream spoof: expected 1 UMP data source, got {[h[0].ref for h in hits]}")
    m, at, reg, uri, spec_locals, this = hits[0]
    spec = m.param_types()[0]
    bld, build, copied = _builder(idx, spec)
    (s_meth, b_meth), (s_body, b_body), (s_hdr, _) = copied["I"], copied["[B"], copied["Ljava/util/Map;"]
    busy = {reg, this, *spec_locals}
    t1, t2, t3, t4 = [f"v{n}" for n in range(1, 12) if f"v{n}" not in busy][:4]
    code = [
        f"if-eqz {reg}, :tubeclean_plain_done",
        f"move-object/from16 {t1}, p1",
        f"iget-object {t2}, {t1}, {uri}:Landroid/net/Uri;",
        f"invoke-static {{{t2}}}, {PLAIN}",
        f"move-result {t2}",
        f"if-eqz {t2}, :tubeclean_plain_done",
        f"iget {t2}, {t1}, {spec}->{s_meth}:I",
        f"iget-object {t3}, {t1}, {spec}->{s_body}:[B",
        f"iget-object {t4}, {t1}, {spec}->{s_hdr}:Ljava/util/Map;",
        f"invoke-static {{{t1}, {t2}, {t3}, {t4}}}, {LOGREQ}",
        f"new-instance {t2}, {bld}",
        f"invoke-direct {{{t2}, {t1}}}, {bld}-><init>({spec})V",
        f"const/4 {t3}, 0x1",
        f"iput {t3}, {t2}, {bld}->{b_meth}:I",
        f"const/4 {t3}, 0x0",
        f"iput-object {t3}, {t2}, {bld}->{b_body}:[B",
        f"invoke-virtual {{{t2}}}, {bld}->{build}(){spec}",
        f"move-result-object {t2}",
        f"move-object/from16 p1, {t2}",
        *[f"move-object {a}, {t2}" for a in spec_locals],
        f"const/4 {reg}, 0x0",
        ":tubeclean_plain_done",
    ]
    m.file.lines[at + 1:at + 1] = ["    " + c for c in code]
    m.file.dirty = True
    m.file.reindex()
    report.ok("stream-spoof-requests",
              f"swapped URLs sent as plain GET without body: {m.ref} (DataSpec {spec}, builder {bld})")


def apply_all(idx: Index, report) -> None:
    apply(idx, report)
    ump_passthrough(idx, report)
