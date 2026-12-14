"""Feed / companion / shelf ads rendered through Litho ("Elements").

Server-driven UI arrives as elements built from .eml templates. Each element is
turned into a Litho Component by a converter that receives a ConversionContext
holding the element's identifier and the path of its ancestors (e.g.
"home.eml|...|ads_video_with_context.eml|"). We hook the converters: if the
identifier or path names an ad template, return Litho's EmptyComponent so the
ad cell collapses to nothing. Non-ad components are never touched.

Every obfuscated name is resolved from strings at patch time:
  ConversionContext  <- class whose toString() starts "ConversionContext{containerInternal="
  identifier field   <- String field appended right after ", identifierProperty="
  path field         <- the (only) StringBuilder field, printed as "pathBuilder="
  EmptyComponent     <- Component subclass whose d() returns "EmptyComponent"
  converters         <- methods (…ConversionContext…)Component containing the
                        converter error strings
"""
from __future__ import annotations

import re

from fingerprint import Fingerprint
from smali import Index, PatchError

HELPER = "Lapp/tubeclean/LithoAds;"

# Ad template names. Matched against the identifier and the ancestor path.
# "ad"/"ads" must be a whole underscore-separated word of a .eml name, so
# e.g. "download" or "header" never match.
AD_REGEX = (
    r"(?:^|[|/])(?:[a-z0-9]+_)*ads?(?:_[a-z0-9_]*)?\.eml"
    r"|promoted_(?:video|sparkles|item)"
    r"|compact_promoted"
    r"|statement_banner"
    r"|product_carousel|shopping_(?:carousel|item_card|drawer|overlay)"
    r"|video_display_full_buttoned_layout"
    r"|full_width_square_image_layout"
    r"|landscape_image_wide_button_layout"
    r"|brand_video_(?:shelf|singleton)"
)

CTX_TOSTRING = Fingerprint(
    name="litho ConversionContext.toString",
    strings=["ConversionContext{containerInternal=", ", identifierProperty="],
    returns="Ljava/lang/String;",
    params=[],
)
EMPTY = Fingerprint(
    name="litho EmptyComponent.d",
    strings=["EmptyComponent"],
    returns="Ljava/lang/String;",
    params=[],
    expect=(1, 3),
)
CONVERTER_STRINGS = [
    "Element missing correct type extension",
    "Component was not found because it was removed due to duplicate converter bindings.",
]


def _resolve_ctx(idx: Index):
    (ts,) = CTX_TOSTRING.find(idx)
    ctx = ts.cls
    f = ts.file
    sb = [ln.split()[-1] for ln in f.lines if ln.startswith(".field") and ln.endswith(":Ljava/lang/StringBuilder;")]
    if len(sb) != 1:
        raise PatchError(f"litho: expected one StringBuilder field in {ctx}, got {sb}")
    path_field = sb[0].split(":")[0]

    body = [ln.strip() for ln in ts.body if ln.strip() and not ln.strip().startswith(".line")]
    ident_field = None
    for i, s in enumerate(body):
        if s.startswith("const-string") and s.endswith('", identifierProperty="'):
            # next append(String) after appending the label
            appends = [b for b in body[i + 1:i + 6] if "->append(Ljava/lang/String;)" in b]
            if len(appends) < 2:
                break
            reg = re.search(r"\{\w+, (\w+)\}", appends[1]).group(1)
            for b in reversed(body[:i]):
                m = re.match(r"iget-object %s, \w+, %s->(\w+):Ljava/lang/String;" % (reg, re.escape(ctx)), b)
                if m:
                    ident_field = m.group(1)
                    break
                if re.match(r"\S+ %s(,|$)" % reg, b):  # register overwritten by something else
                    break
            break
    if not ident_field:
        raise PatchError("litho: could not trace identifierProperty field")
    return ctx, ident_field, path_field


def _resolve_empty(idx: Index) -> tuple[str, str]:
    """EmptyComponent: a Component whose name getter just returns "EmptyComponent".

    Older builds keep its public no-arg constructor; newer ones (21.x) have R8 strip
    it, so we add one that calls the superclass no-arg constructor."""
    for m in EMPTY.find(idx):
        f = m.file
        if m.opcodes() != ["const-string", "return-object"]:
            continue
        ctors = [ln.strip() for ln in f.lines if ln.startswith(".method") and " constructor <init>(" in ln]
        if ".method public constructor <init>()V" in ctors:
            return f.cls, f.super
        if ctors:
            continue  # has other constructors; not the stateless one
        sup = idx.file(f.super)
        if sup is None or not any(ln.startswith(".method") and " constructor <init>()V" in ln
                                  and " private " not in ln for ln in sup.lines):
            continue
        f.lines += ["", ".method public constructor <init>()V", "    .locals 0",
                    f"    invoke-direct {{p0}}, {f.super}-><init>()V", "    return-void", ".end method", ""]
        f.dirty = True
        f.reindex()
        return f.cls, f.super
    raise PatchError("litho: no usable EmptyComponent")


def helper_smali(ctx: str, ident: str, path: str) -> str:
    regex = AD_REGEX.replace("\\", "\\\\")
    return f""".class public final {HELPER}
.super Ljava/lang/Object;
.source "tubeclean"

# Generated by tubeclean/patcher/litho.py - decides whether a Litho element is an ad.

.field private static final AD:Ljava/util/regex/Pattern;

.field private static final SEEN:Ljava/util/concurrent/ConcurrentHashMap;

.method static constructor <clinit>()V
    .locals 1
    const-string v0, "{regex}"
    invoke-static {{v0}}, Ljava/util/regex/Pattern;->compile(Ljava/lang/String;)Ljava/util/regex/Pattern;
    move-result-object v0
    sput-object v0, {HELPER}->AD:Ljava/util/regex/Pattern;
    new-instance v0, Ljava/util/concurrent/ConcurrentHashMap;
    invoke-direct {{v0}}, Ljava/util/concurrent/ConcurrentHashMap;-><init>()V
    sput-object v0, {HELPER}->SEEN:Ljava/util/concurrent/ConcurrentHashMap;
    return-void
.end method

# Logs each element identifier the first time it is seen (logcat tag "tubeclean.seen"),
# so new ad/upsell templates can be found with: adb logcat -s tubeclean.seen
.method private static seen(Ljava/lang/String;Ljava/lang/String;)V
    .locals 3
    if-eqz p0, :done
    sget-object v0, {HELPER}->SEEN:Ljava/util/concurrent/ConcurrentHashMap;
    invoke-virtual {{v0, p0, p0}}, Ljava/util/concurrent/ConcurrentHashMap;->putIfAbsent(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;
    move-result-object v0
    if-nez v0, :done
    new-instance v1, Ljava/lang/StringBuilder;
    invoke-direct {{v1}}, Ljava/lang/StringBuilder;-><init>()V
    invoke-virtual {{v1, p0}}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string v2, " @ "
    invoke-virtual {{v1, v2}}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {{v1, p1}}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {{v1}}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v1
    const-string v2, "tubeclean.seen"
    invoke-static {{v2, v1}}, Landroid/util/Log;->v(Ljava/lang/String;Ljava/lang/String;)I
    :done
    return-void
.end method

.method private static isAd(Ljava/lang/String;)Z
    .locals 2
    if-eqz p0, :no
    invoke-virtual {{p0}}, Ljava/lang/String;->isEmpty()Z
    move-result v0
    if-nez v0, :no
    sget-object v0, {HELPER}->AD:Ljava/util/regex/Pattern;
    invoke-virtual {{v0, p0}}, Ljava/util/regex/Pattern;->matcher(Ljava/lang/CharSequence;)Ljava/util/regex/Matcher;
    move-result-object v0
    invoke-virtual {{v0}}, Ljava/util/regex/Matcher;->find()Z
    move-result v0
    return v0
    :no
    const/4 v0, 0x0
    return v0
.end method

.method public static block({ctx})Z
    .locals 4
    :try_start
    iget-object v0, p0, {ctx}->{ident}:Ljava/lang/String;
    const/4 v1, 0x0
    iget-object v2, p0, {ctx}->{path}:Ljava/lang/StringBuilder;
    if-eqz v2, :no_path
    invoke-virtual {{v2}}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v1
    :no_path
    invoke-static {{v0}}, {HELPER}->isAd(Ljava/lang/String;)Z
    move-result v3
    if-nez v3, :blocked
    invoke-static {{v1}}, {HELPER}->isAd(Ljava/lang/String;)Z
    move-result v3
    if-nez v3, :blocked
    invoke-static {{v0, v1}}, {HELPER}->seen(Ljava/lang/String;Ljava/lang/String;)V
    :try_end
    .catch Ljava/lang/Throwable; {{:try_start .. :try_end}} :failed
    const/4 v0, 0x0
    return v0

    :blocked
    new-instance v2, Ljava/lang/StringBuilder;
    invoke-direct {{v2}}, Ljava/lang/StringBuilder;-><init>()V
    const-string v3, "blocked "
    invoke-virtual {{v2, v3}}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {{v2, v0}}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string v3, " @ "
    invoke-virtual {{v2, v3}}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {{v2, v1}}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {{v2}}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v2
    const-string v3, "tubeclean"
    invoke-static {{v3, v2}}, Landroid/util/Log;->d(Ljava/lang/String;Ljava/lang/String;)I
    const/4 v0, 0x1
    return v0

    :failed
    const/4 v0, 0x0
    return v0
.end method
"""


def apply(idx: Index, report) -> None:
    ctx, ident, path = _resolve_ctx(idx)
    empty, component = _resolve_empty(idx)
    report.detail("litho-ads", f"ConversionContext={ctx} identifier={ident} path={path} Empty={empty} Component={component}")

    hooked = []
    for s in CONVERTER_STRINGS:
        fp = Fingerprint(name=f"litho converter [{s[:30]}]", strings=[s], returns=component,
                         extra=lambda m: ctx in m.param_types(), expect=(1, 2))
        for m in fp.find(idx):
            if m.ref in {h.ref for h in hooked}:
                continue
            reg = f"p{m.param_types().index(ctx) + (0 if 'static' in m.flags else 1)}"
            m.ensure_locals(1)
            m.insert_at_start(f"""
                invoke-static/range {{{reg} .. {reg}}}, {HELPER}->block({ctx})Z
                move-result v0
                if-eqz v0, :tubeclean_keep
                new-instance v0, {empty}
                invoke-direct {{v0}}, {empty}-><init>()V
                return-object v0
                :tubeclean_keep
            """)
            hooked.append(m)
    if not hooked:
        raise PatchError("litho: no converter hooked")
    idx.add_class(helper_smali(ctx, ident, path))
    report.ok("litho-ads", f"ad elements -> EmptyComponent in {len(hooked)} converter(s): "
                           + ", ".join(h.ref for h in hooked))
