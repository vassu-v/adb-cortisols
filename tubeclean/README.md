# tubeclean

Ad-free YouTube for non-rooted Android, built from the stock Google APK by a
hand-written smali patcher. No prebuilt patch bundles, no UI changes. Only ads
are removed, plus the minimum needed to run re-signed without root (GmsCore).

| | |
|---|---|
| Base | YouTube **21.49.128** (Android 10+), plus **20.47.62** for Android 9 (`-android9.apk`) |
| Package | `app.revanced.android.youtube`, label "YouTube Clean" (installs next to stock YouTube) |
| Needs | [GmsCore](https://github.com/ReVanced/GmsCore/releases) (`app.revanced.android.gms`) for sign-in |
| Builds | GitHub Actions: `.github/workflows/tubeclean.yml` |
| Releases | `yt-YYYY-MM-DD-rN` |

## What is patched

| Patch | What it does |
|---|---|
| video-ads | Disables ad-slot trigger activation: pre/mid/post-rolls, in-player overlays, surveys, companion slots never fill or enter. |
| litho-ads | Feed/shelf/companion ad *elements* (`ads_video_with_context`, `ad_badge`, promoted, shopping, statement banner…) are converted to Litho's EmptyComponent. |
| gmscore | Package rename, own authorities/permissions renamed, GMS package/authorities/permissions pointed at GmsCore, spoofed package name + signature meta-data, Play-services availability / Google-signature checks pass, kids-onboarding `finishAffinity()` exit removed. |

Every target is found by a **fingerprint** (strings + method shape), not by
obfuscated names. If YouTube changes and a fingerprint stops matching, the
build fails with the patch name instead of shipping a half-patched APK.

## Build

- Push to `tubeclean/**` on `tubeclean`/`main` builds the APK as an artifact.
  Put `[release]` in the commit message to also publish a dated release.
- Or run the workflow manually (`workflow_dispatch`). `apk_url` takes any
  Google-signed YouTube APK, and `release` publishes.

The stock APK comes from the repo's **draft** release `base-apks` (invisible
to the public). APKMirror is the fallback; it rate-limits CI runners.
Every download must carry Google's YouTube certificate
(`3d7a1223…8f994a`), and the pinned one must match `youtube/base.json`.

### Signing key (one-time)

Releases must always be signed with the same key, or Android refuses the update.
The key is at `D:\editnstuff\keys\tubeclean.p12`, with its password in
`tubeclean.pass.txt`. Back both up. Add them as repo secrets:

```powershell
[Convert]::ToBase64String([IO.File]::ReadAllBytes("D:\editnstuff\keys\tubeclean.p12")) | gh secret set TUBECLEAN_KEYSTORE_B64
Get-Content D:\editnstuff\keys\tubeclean.pass.txt | gh secret set TUBECLEAN_KEYSTORE_PASS
```

Without them, CI signs with a throwaway key and says so in the release notes.

## Install

Every release attaches **both** APKs (YouTube Clean and the GmsCore build it was tested with).
GmsCore/microG is not on the Play Store; its official source is
https://github.com/ReVanced/GmsCore/releases. The step-by-step guide shown in each
release is [INSTALL.md](INSTALL.md), including the MIUI settings sign-in needs.

### Notes for Redmi 6 / MIUI, non-root

MIUI blocks `adb install` (`INSTALL_FAILED_USER_RESTRICTED`), so push the APK and install from the phone:

```powershell
D:\editnstuff\tools\platform-tools\adb.exe push YouTube-tubeclean-21.49.128.apk /sdcard/Download/
```

1. Install GmsCore first and open it once.
2. Install the tubeclean APK from Files → Download.
3. If an older ad-free YouTube with the same package name but a different
   signature is installed, uninstall it first.

Debug: `adb logcat -s tubeclean` shows every ad element the Litho filter blocks.

## Layout

```
tubeclean/
  patcher/      smali model, fingerprints, patches (video ads, litho, gmscore)
  scripts/      fetch_apk.py (cert-checked download), filter_smali.py (analysis dumps)
  youtube/      base.json (pinned base), gmscore_map.json (from GmsCore's manifest)
  tests/        unit tests on synthetic smali (run in CI before building)
```
