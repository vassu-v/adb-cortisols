"""Self-tests on small synthetic smali trees (no APK needed)."""
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "patcher"))

import dexsplit  # noqa: E402
import litho  # noqa: E402
import music  # noqa: E402
import patches  # noqa: E402
from fingerprint import Fingerprint, FingerprintError  # noqa: E402
from smali import Index  # noqa: E402


class Rep:
    def __init__(self):
        self.ok_lines = []

    def ok(self, g, m):
        self.ok_lines.append((g, m))

    def detail(self, g, m):
        pass


def tree(files: dict) -> str:
    root = tempfile.mkdtemp(prefix="tc-")
    for rel, text in files.items():
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    return root


TRIGGER = """.class public final Lzcp;
.super Ljava/lang/Object;

.method public final t(Ljava/util/List;)V
    .locals 2
    .annotation runtime Ljava/lang/Deprecated;
    .end annotation

    .param p1, "x"    # Ljava/util/List;

    .line 1
    const-string v0, "TriggerBundle doesn\\'t have the required metadata specified by the trigger "
    return-void
.end method

.method public final u(Ljava/util/List;)I
    .locals 1
    const-string v0, "TriggerBundle doesn\\'t have the required metadata specified by the trigger "
    const/4 v0, 0x0
    return v0
.end method
"""

KIDS = """.class public final Lafuo;
.super Ljava/lang/Object;

.method public final nY(Labhg;)V
    .locals 4
    const-string p1, "Failed to fetch kids onboarding status, finishing the App."
    invoke-static {p1}, Labqx;->c(Ljava/lang/String;)V
    iget-object p1, p0, Lafuo;->b:Ljava/lang/Object;
    check-cast p1, Lca;
    invoke-virtual {p1}, Lca;->finishAffinity()V
    return-void
.end method

.method public final other()V
    .locals 1
    invoke-virtual {p0}, Lca;->finishAffinity()V
    return-void
.end method
"""

CTX = """.class public final Ltrk;
.super Ljava/lang/Object;

.field public final m:Ljava/lang/StringBuilder;
.field public final o:Ljava/lang/String;
.field public final D:Ljava/lang/String;

.method public final toString()Ljava/lang/String;
    .locals 8
    iget-object v3, v0, Ltrk;->D:Ljava/lang/String;
    iget-object v3, v0, Ltrk;->o:Ljava/lang/String;
    new-instance v6, Ljava/lang/StringBuilder;
    const-string v7, "ConversionContext{containerInternal="
    invoke-direct {v6, v7}, Ljava/lang/StringBuilder;-><init>(Ljava/lang/String;)V
    const-string v4, ", identifierProperty="
    invoke-virtual {v6, v4}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v6, v3}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v6}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v0
    return-object v0
.end method
"""

EMPTY = """.class final Lght;
.super Lfxf;

.method public constructor <init>()V
    .locals 0
    invoke-direct {p0}, Lfxf;-><init>()V
    return-void
.end method

.method public final d()Ljava/lang/String;
    .locals 1
    const-string v0, "EmptyComponent"
    return-object v0
.end method
"""

CONVERTER = """.class public final Lsmo;
.super Ljava/lang/Object;

.method public final a(Lfxk;Ltrk;Ltbg;)Lfxf;
    .locals 3
    const-string v2, "Element missing correct type extension"
    const/4 v0, 0x0
    return-object v0
.end method
"""

CONVERTER2 = """.class public final Lsgo;
.super Ljava/lang/Object;

.method public final d(Lfxk;Ltrk;)Lfxf;
    .locals 0
    const-string p1, "Component was not found because it was removed due to duplicate converter bindings."
    const/4 p1, 0x0
    return-object p1
.end method
"""


EMPTY_NOCTOR = """.class final Lhnr;
.super Lheb;

.method public final c()Ljava/lang/String;
    .locals 0
    const-string p0, "EmptyComponent"
    return-object p0
.end method
"""

HEB = """.class public abstract Lheb;
.super Ljava/lang/Object;

.method public constructor <init>()V
    .locals 0
    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    return-void
.end method
"""

MEALBAR = """.class public final Lkig;
.super Lkgy;

.method protected final e(Landroid/view/ViewGroup;)Landroid/view/View;
    .locals 1
    const v0, 0x7f0e0452
    const/4 v0, 0x0
    return-object v0
.end method

.method protected final synthetic j(Laxau;)Z
    .locals 3
    const-string v0, "input_method"
    invoke-virtual {p0}, Landroid/view/inputmethod/InputMethodManager;->isAcceptingText()Z
    invoke-static {v2}, Landroid/text/TextUtils;->isEmpty(Ljava/lang/CharSequence;)Z
    invoke-static {v2}, Landroid/text/TextUtils;->isEmpty(Ljava/lang/CharSequence;)Z
    const/4 v0, 0x1
    return v0
.end method
"""

PUBLIC = """<resources>
    <public type="layout" name="mealbar" id="0x7f0e0452" />
</resources>
"""

KIDS21 = """.class public final Laddo;
.super Ljava/lang/Object;

.method public final sc(Lafym;)V
    .locals 1
    const-string v0, "Failed to fetch kids onboarding status, finishing the App."
    invoke-interface {p1, v0}, Lbbav;->s(Ljava/lang/String;)V
    iget-object p0, p0, Laddo;->d:Lcg;
    invoke-virtual {p0}, Lcg;->finishAffinity()V
    return-void
.end method
"""


BGCHECK = """.class public final Laaqk;
.super Ljava/lang/Object;

.method public static l(Lammo;)Z
    .locals 3
    const/4 v0, 0x0
    if-eqz p0, :cond_4
    iget v1, p0, Lammo;->b:I
    and-int/lit16 v1, v1, 0x800
    if-eqz v1, :cond_4
    iget-object v1, p0, Lammo;->m:Lammg;
    iget v1, v1, Lammg;->b:I
    const v2, 0x3da974e
    if-ne v1, v2, :cond_4
    iget-object p0, p0, Lammg;->c:Ljava/lang/Object;
    check-cast p0, Lajzy;
    iget-boolean p0, p0, Lajzy;->c:Z
    if-eqz p0, :cond_4
    const/4 v0, 0x1
    :cond_4
    return v0
.end method
"""

SD_T = "Lcom/google/protos/youtube/api/innertube/StreamingDataOuterClass$StreamingData;"
STREAMMODEL = """.class public final Lwly;
.super Ljava/lang/Object;

.field public d:%(sd)s
.field public e:Lammz;
.field public g:Ljava/lang/String;

.method public constructor <init>(%(sd)sLammz;[BLapea;JJLwlt;Ljava/lang/String;IZZLehm;ZZZ)V
    .locals 24
    .annotation runtime Ljava/lang/Deprecated;
    .end annotation

    move-object/from16 v0, p0
    move-object/from16 v1, p1
    move-object/from16 v2, p2
    move-object/from16 v3, p4
    invoke-direct {v0}, Ljava/lang/Object;-><init>()V
    const/4 v6, 0x0
    invoke-virtual {v1}, Ljava/lang/Object;->getClass()Ljava/lang/Class;
    iput-object v1, v0, Lwly;->d:%(sd)s
    invoke-virtual {v2}, Ljava/lang/Object;->getClass()Ljava/lang/Class;
    iput-object v2, v0, Lwly;->e:Lammz;
    iget-object v6, v2, Lammz;->c:Ljava/lang/String;
    iput-object v6, v0, Lwly;->g:Ljava/lang/String;
    return-void
.end method
""" % {"sd": SD_T}


BUILDER = """.class public final Lbpg;
.super Ljava/lang/Object;

.field public a:Landroid/net/Uri;
.field public d:I
.field public e:[B
.field public f:Ljava/util/Map;

.method public constructor <init>(Lbph;)V
    .locals 2
    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    iget-object v0, p1, Lbph;->a:Landroid/net/Uri;
    iput-object v0, p0, Lbpg;->a:Landroid/net/Uri;
    iget v0, p1, Lbph;->d:I

    .line 4
    iput v0, p0, Lbpg;->d:I
    iget-object v0, p1, Lbph;->e:[B
    iput-object v0, p0, Lbpg;->e:[B
    iget-object v0, p1, Lbph;->f:Ljava/util/Map;
    iput-object v0, p0, Lbpg;->f:Ljava/util/Map;
    return-void
.end method

.method public final a()Lbph;
    .locals 1
    const/4 v0, 0x0
    return-object v0
.end method
"""

UMPSRC = """.class public final Lysi;
.super Lbov;

.field private final c:Z

.method public final b(Lbph;)J
    .locals 13

    iget-boolean v0, p0, Lysi;->c:Z
    const/4 v1, 0x1
    if-nez v0, :cond_0
    invoke-interface {v0, p1}, Lbpv;->b(Lbph;)J
    move-result-wide v2
    return-wide v2
    :cond_0
    iget-object v0, p1, Lbph;->a:Landroid/net/Uri;
    const-string v3, "/videoplayback"
    const-string v4, "ump"
    const-wide/16 v2, 0x0
    return-wide v2
.end method
"""


class PatcherTests(unittest.TestCase):
    def tearDown(self):
        for r in getattr(self, "roots", []):
            shutil.rmtree(r, ignore_errors=True)

    def mk(self, files):
        r = tree(files)
        self.roots = getattr(self, "roots", []) + [r]
        return Index(r)

    def test_video_ads_matches_shape_and_inserts_after_prologue(self):
        idx = self.mk({"smali/zcp.smali": TRIGGER})
        patches.video_ads(idx, Rep())
        idx.save_all()
        f = idx.file("Lzcp;")
        t = next(m for m in f.methods if m.name == "t")
        body = [ln.strip() for ln in t.body if ln.strip()]
        # annotations / .param stay first, then our return-void, then original code
        self.assertEqual(body.index("return-void") , body.index('.param p1, "x"    # Ljava/util/List;') + 1)
        u = next(m for m in f.methods if m.name == "u")
        self.assertNotIn("return-void", [ln.strip() for ln in u.body])

    def test_fingerprint_count_mismatch_raises(self):
        idx = self.mk({"smali/zcp.smali": TRIGGER})
        fp = Fingerprint("x", strings=["TriggerBundle doesn't have the required metadata specified by the trigger "])
        with self.assertRaises(FingerprintError):
            fp.find(idx)  # two methods contain the string, expect=1

    def test_kids_only_removes_finish_after_log(self):
        idx = self.mk({"smali/afuo.smali": KIDS})
        patches.kids_onboarding(idx, Rep())
        idx.save_all()
        f = idx.file("Lafuo;")
        ny = next(m for m in f.methods if m.name == "nY")
        other = next(m for m in f.methods if m.name == "other")
        self.assertFalse(any("finishAffinity" in ln and not ln.strip().startswith("#") for ln in ny.body))
        self.assertTrue(any("finishAffinity" in ln for ln in other.body))

    def test_litho_resolution_and_hooks(self):
        idx = self.mk({"smali/trk.smali": CTX, "smali_classes2/ght.smali": EMPTY,
                       "smali_classes2/smo.smali": CONVERTER, "smali_classes2/sgo.smali": CONVERTER2})
        self.assertEqual(litho._resolve_ctx(idx), ("Ltrk;", "o", "m"))
        self.assertEqual(litho._resolve_empty(idx), ("Lght;", "Lfxf;"))
        litho.apply(idx, Rep())
        idx.save_all()
        smo = idx.file("Lsmo;").methods[0]
        self.assertIn("invoke-static/range {p2 .. p2}, Lapp/tubeclean/LithoAds;->block(Ltrk;)Z",
                      [ln.strip() for ln in smo.body])
        sgo = idx.file("Lsgo;").methods[0]
        self.assertIn("    .locals 1", idx.file("Lsgo;").lines)
        self.assertTrue(any("LithoAds;->block" in ln for ln in sgo.body))
        self.assertIsNotNone(idx.file("Lapp/tubeclean/LithoAds;"))

    def test_empty_component_gets_constructor(self):
        idx = self.mk({"smali/hnr.smali": EMPTY_NOCTOR, "smali/heb.smali": HEB})
        self.assertEqual(litho._resolve_empty(idx), ("Lhnr;", "Lheb;"))
        self.assertIn(".method public constructor <init>()V", idx.file("Lhnr;").lines)
        self.assertIn("    invoke-direct {p0}, Lheb;-><init>()V", idx.file("Lhnr;").lines)

    def test_premium_popups_mealbar_never_shows(self):
        idx = self.mk({"smali/kig.smali": MEALBAR, "res/values/public.xml": PUBLIC})
        patches.premium_popups(idx, Rep())
        j = next(m for m in idx.file("Lkig;").methods if m.name == "j")
        self.assertEqual([ln.strip() for ln in j.body if ln.strip()], [".locals 1", "const/4 v0, 0x0", "return v0"])

    def test_kids_interface_logger(self):
        idx = self.mk({"smali/addo.smali": KIDS21})
        patches.kids_onboarding(idx, Rep())
        sc = idx.file("Laddo;").methods[0]
        self.assertFalse(any("finishAffinity" in ln and not ln.strip().startswith("#") for ln in sc.body))

    def test_dexsplit_moves_classes_out_of_full_dex(self):
        files = {}
        for i in range(10):
            files[f"smali_classes2/c{i}.smali"] = (f".class public final Lc{i};\n.super Ljava/lang/Object;\n"
                + "".join(f".method public m{j}()V\n    return-void\n.end method\n" for j in range(5)))
        files["smali/a.smali"] = ".class public final La;\n.super Ljava/lang/Object;\n"
        r = tree(files)
        self.roots = getattr(self, "roots", []) + [r]
        old = dexsplit.LIMIT
        dexsplit.LIMIT = 30
        try:
            moved = dexsplit.rebalance(r, log=lambda *_: None)
        finally:
            dexsplit.LIMIT = old
        self.assertGreater(moved, 0)
        self.assertEqual(len(os.listdir(os.path.join(r, "smali_classes2"))) + len(os.listdir(os.path.join(r, "smali_classes3"))), 10)
        self.assertLessEqual(len(os.listdir(os.path.join(r, "smali_classes2"))) * 5, 30)

    def test_spoof_ump_passthrough(self):
        import spoof
        idx = self.mk({"smali_classes2/ysi.smali": UMPSRC, "smali/bpg.smali": BUILDER})
        spoof.ump_passthrough(idx, Rep())
        idx.save_all()
        body = [ln.strip() for ln in idx.file("Lysi;").methods[0].body if ln.strip()]
        self.assertEqual(body[1], "iget-boolean v0, p0, Lysi;->c:Z")
        i = body.index(":tubeclean_plain_done")
        self.assertEqual(body[2], "if-eqz v0, :tubeclean_plain_done")
        self.assertIn("invoke-static {v2}, " + spoof.PLAIN, body[2:i])
        self.assertIn("iput v3, v2, Lbpg;->d:I", body[2:i])          # method = GET
        self.assertIn("iput-object v3, v2, Lbpg;->e:[B", body[2:i])  # body = null
        self.assertIn("invoke-virtual {v2}, Lbpg;->a()Lbph;", body[2:i])
        self.assertEqual(body[i - 2:i], ["move-object/from16 p1, v2", "const/4 v0, 0x0"])
        self.assertEqual(body[i + 1], "const/4 v1, 0x1")

    def test_music_stream_spoof_hook(self):
        import spoof
        idx = self.mk({"smali_classes2/wly.smali": STREAMMODEL})
        spoof.apply(idx, Rep())
        idx.save_all()
        body = [ln.strip() for ln in idx.file("Lwly;").methods[0].body if ln.strip()]
        i = body.index("if-eqz v2, :tubeclean_spoof_skip")
        self.assertEqual(body[i + 1], "iget-object v4, v2, Lammz;->c:Ljava/lang/String;")
        self.assertEqual(body[i + 2], "invoke-static {v1, v4}, " + spoof.HOOK)
        self.assertEqual(body[i + 3], "move-result-object v1")
        self.assertEqual(body[i + 4], ":tubeclean_spoof_skip")
        self.assertTrue(body[i + 5].startswith("iput-object v1, v0, Lwly;->d:"))
        # hook sits after the null check of StreamingData (getClass) and the super constructor
        self.assertLess(body.index("invoke-direct {v0}, Ljava/lang/Object;-><init>()V"), i)

    def test_music_background_play(self):
        idx = self.mk({"smali/aaqk.smali": BGCHECK})
        music.background_play(idx, Rep())
        body = [ln.strip() for ln in idx.file("Laaqk;").methods[0].body if ln.strip()]
        self.assertEqual(body, [".locals 1", "const/4 v0, 0x1", "return v0"])

    def test_gmscore_uri_rewrite(self):
        import gmscore
        smap = gmscore.build_string_map({"com.google.android.youtube.fileprovider"})
        self.assertEqual(gmscore.rewrite("com.google.android.gms", smap), "app.revanced.android.gms")
        self.assertEqual(gmscore.rewrite("content://com.google.android.gsf.gservices/prefix", smap),
                         "content://app.revanced.android.gsf.gservices/prefix")
        self.assertEqual(gmscore.rewrite("content://com.google.android.gms.phenotype/", smap),
                         "content://app.revanced.android.gms.phenotype/")
        self.assertEqual(gmscore.rewrite("com.google.android.youtube.fileprovider", smap),
                         "app.revanced.android.youtube.fileprovider")
        self.assertEqual(gmscore.rewrite("com.google", smap), "app.revanced")
        self.assertIsNone(gmscore.rewrite("com.google.work", smap))
        # class names and intent actions are left alone
        self.assertIsNone(gmscore.rewrite("com.google.android.gms.phenotype.service.START", smap))
        self.assertIsNone(gmscore.rewrite("com.google.android.gms.common.api.GoogleApiActivity", smap))

    def test_rename_keeps_resource_table_in_sync(self):
        """Icons are looked up via getPackageName(); the table must not keep the stock name."""
        import gmscore
        root = tree({
            "AndroidManifest.xml": '<manifest package="com.google.android.youtube"><application/></manifest>',
            "apktool.yml": "version: 3.0.3\nresourcesInfo:\n  packageId: 127\n",
        })
        self.roots = getattr(self, "roots", []) + [root]
        gmscore.rename_package(root)
        m = open(os.path.join(root, "AndroidManifest.xml"), encoding="utf-8").read()
        y = open(os.path.join(root, "apktool.yml"), encoding="utf-8").read()
        self.assertIn('package="app.revanced.android.youtube"', m)
        self.assertNotIn("com.google.android.youtube", y)

    def test_relabel(self):
        import gmscore
        root = tree({"AndroidManifest.xml": (
            '<manifest package="x"><application android:label="@string/application_name" android:icon="@m/i">'
            '<activity-alias android:name="a.Home" android:targetActivity="a.Main"><intent-filter>'
            '<action android:name="android.intent.action.MAIN"/><category android:name="android.intent.category.LAUNCHER"/>'
            '</intent-filter></activity-alias>'
            '<activity android:name="a.Other" android:label="@string/x"><intent-filter>'
            '<category android:name="android.intent.category.LAUNCHER"/></intent-filter></activity>'
            '</application></manifest>')})
        self.roots = getattr(self, "roots", []) + [root]
        self.assertEqual(gmscore.relabel(root, "YouTube Clean"), 2)
        m = open(os.path.join(root, "AndroidManifest.xml"), encoding="utf-8").read()
        self.assertEqual(m.count('android:label="YouTube Clean"'), 3)
        self.assertNotIn("@string/application_name", m)
        self.assertIn('<activity-alias android:label="YouTube Clean" android:name="a.Home"', m)

    def test_ad_regex(self):
        import re
        rx = re.compile(litho.AD_REGEX)
        for s in ["home.eml|abc|ads_video_with_context.eml|", "x|ad_badge.eml", "feed|in_feed_ad.eml|",
                  "statement_banner.eml", "compact_promoted_item.eml"]:
            self.assertTrue(rx.search(s), s)
        for s in ["home.eml|download_button.eml|", "video_with_context.eml|header.eml",
                  "shorts_shelf.eml|reel_item.eml", "add_to_playlist.eml", "thread.eml|load_more.eml"]:
            self.assertFalse(rx.search(s), s)


if __name__ == "__main__":
    unittest.main()
