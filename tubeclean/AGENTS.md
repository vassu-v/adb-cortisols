# AGENTS.md: tubeclean

Notes for whoever (human or agent) works on this next.

## Ground rules (from the owner)
- Ads only. No UI/theme/layout changes beyond what non-root GmsCore support needs.
- Hand-written patcher. Never pull in ReVanced `.rvp`/patch bundles or other prebuilt patches.
  GmsCore's *app* is a runtime dependency on the phone, and its manifest is used as data.
- No unprompted local tool installs. Local tools: only `D:\editnstuff\tools\platform-tools` (adb).
  No JDK locally. Decompile, patch and build all run in GitHub Actions.
- Pushes only to the `tubeclean` branch of `vassu-v/adb-cortisols`. `main` needs the owner's OK.
  No Claude co-author trailers.

## Why things are the way they are
- **Two bases**: `youtube/base.json` = newest YouTube (21.49.128, universal APK, Android 10+);
  `youtube/base-android9.json` = 20.47.62, the last one for Android 9 (Redmi 6: cereus,
  armeabi-v7a). CI builds both (matrix); the release ships both. Bump only `base.json`.
  Pick APKMirror's "APK … universal … nodpi" variant, never a BUNDLE.
- **dexsplit**: 21.x dex files are at the 64K reference limit, so `patcher/dexsplit.py`
  moves classes into new `smali_classesN` dirs after patching. Its ref count is an
  over-estimate, so it splits more than strictly needed; that is harmless.
- **Draft release `base-apks`**: APKMirror returns 429 to GitHub runners. APKPure/Uptodown
  are behind Cloudflare challenges (and we don't bypass bot checks). To add a base,
  upload `youtube-<ver>.apk` to that draft release (`gh release upload base-apks …`)
  and update `base.json` (version, versionCode, sha256).
- **Slow network here**: big artifact downloads from Azure blob often reset. Use the
  filtered dump (`tubeclean-dump.yml` + `scripts/filter_smali.py`). It's about 2.5 MB and keeps only
  files that match the regexes you pass, so add regexes rather than dumping everything.

## How the patches find their targets (20.47.62 names in brackets; 21.49 names differ)
| Patch | Anchor | Target |
|---|---|---|
| premium-popups | method with `"input_method"` + `isAcceptingText()` + 2x `TextUtils.isEmpty` in the class that uses layout `mealbar` | promo mealbar shouldShow [21.49: `Lkig;->j(Laxau;)Z`] → `return false` |
| video-ads | `"TriggerBundle doesn't have the required metadata specified by the trigger "` in a `(List)V` method | slot director trigger activation [`Lzcp;->t`] → `return-void` |
| gms availability | `"Google Play services out of date for "`, static `(Context,I)I` | [`Lqjf;->b`] → `return 0` |
| gms signature | `"com.android.vending"` + `"com.google.android.gms"`, static `(PackageInfo,Z)Z` | [`Lqjg;->d`] → `return true` |
| kids onboarding | `"Failed to fetch kids onboarding status, finishing the App."` | `finishAffinity()` within 40 lines after that log call is removed [`Lafuo`] |
| litho ctx | toString with `"ConversionContext{containerInternal="` | identifier = String field appended after `", identifierProperty="` [`o`], path = only StringBuilder field [`m`] in [`Ltrk;`] |
| litho empty | `d()` returning `"EmptyComponent"`, public no-arg ctor | [`Lght;` extends `Lfxf;`] |
| litho converters | `"Element missing correct type extension"` / `"Component was not found because it was removed due to duplicate converter bindings."`, returns Component, takes ConversionContext | [`Lsmo;->a`, `Lsgo;->d`] get a prologue calling `Lapp/tubeclean/LithoAds;->block(ctx)` |
| stream-spoof (Music) | constructor whose params start `(…StreamingDataOuterClass$StreamingData;L<VideoDetails>;…)` and that stores StreamingData in a field; videoId = first String `iget` from VideoDetails | before that store: `StreamingData = app.tubeclean.StreamSpoof.streamingData(sd, videoId)` [9.50.51: `Lwly;-><init>`, `Lammz;->c`]. Java code in `extension/`, built to a dex by `extension/build.sh` and appended as the next `classesN.dex` by `scripts/add_dex.py` |
| gmscore strings | exact const-strings from `youtube/gmscore_map.json` + YouTube's own authorities/permissions | rewritten. Intent **actions** stay `com.google.android.*`, because GmsCore listens on those |

GmsCore spoof meta-data keys come from GmsCore's `PackageSpoofUtils.kt`:
`app.revanced.android.gms.SPOOFED_PACKAGE_NAME` / `…SPOOFED_PACKAGE_SIGNATURE`
(the value is the SHA-1 of YouTube's cert, `24bb24c05e47e0aefa68a58a766179d9b613a600`).

## Fixing drift
1. CI fails at "Patch" with the name of the failing fingerprint.
2. Push a change to `tubeclean-dump.yml` with a filter regex for the anchor string, then
   download the small artifact.
3. Find the new method, then adjust the fingerprint (strings/shape), not hard-coded names.
4. Add or adjust a case in `tests/test_patcher.py`.

## Device testing
- MIUI blocks `adb install`: push to `/sdcard/Download/` and install by hand.
- `adb logcat -s tubeclean` logs each blocked Litho element (`blocked <id> @ <path>`).
  Use it to tune `litho.AD_REGEX`. A false positive shows up as something missing that isn't an ad.
- Crash triage: `adb logcat -b crash` and `adb logcat | grep -i -E "VerifyError|tubeclean|AndroidRuntime"`.

## CI smoke test (`smoke` job)
Android 9 x86_64 emulator (AOSP, no Google apps) with pinned GmsCore v0.3.13.2 installed.
It installs the build, launches, opens a search page and a watch page, takes screenshots,
and fails on VerifyError/NoSuch*Error or a crash of `app.revanced.android.youtube`.
Artifacts: `tubeclean-smoke` (screens, logcat, `tubeclean.txt` = blocked Litho elements).
Without GmsCore the app dies on `app.revanced.android.gsf.gservices`, which shows the
redirect works. `GmsClient: unable to connect … phenotype` warnings are normal with GmsCore.

## Login (the old failure)
GmsCore's authenticator is registered as accountType `app.revanced` (play-services-core
res/xml/authenticator.xml). YouTube asks for `com.google`, so AccountManager finds no
authenticator ("bind attempt failed … accountType com.google") and sign-in does nothing.
`gmscore_map.json` → `account_types` maps it. GmsCore must also be opened once.

## Status / open items
- Emulator: launches, 13 ad elements blocked on search, sign-in reaches GmsCore LoginActivity,
  no crashes. Video playback is blocked in CI by YouTube's "confirm you're not a bot" (datacenter IP).
- Fixed: Primes `CrashOnBadPrimesConfiguration` crash when a link cold-starts UrlActivity.
- Not yet tested on the real Redmi 6 (no phone was available when this was written).
- Unverified: GmsCore sign-in, the litho path format on real feeds (tune `AD_REGEX` from
  `adb logcat -s tubeclean`), and whether any companion ad still renders.
