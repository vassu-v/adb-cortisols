# tubeclean: status report (updated 2026-12-15)

## Bottom line
- **Now built on the newest YouTube, 21.49.128 (Android 10+).** YouTube had started asking
  for an update. A second APK built on 20.47.62 is still released for Android 9 phones
  such as the Redmi 6. Both are tested on emulators (Android 11 and Android 9) on every build.
- **Premium promo pop-ups are blocked.** The bottom cards ("Try YouTube Premium", trials,
  feature promos) never show. Pause-screen ads use the same ad-slot system that is
  already switched off (not verifiable in CI, see below).
- **The ad-free YouTube APK is built, signed and tested on an Android 9 emulator.**
  It launches, browses, blocks ads and reaches Google sign-in with no crashes.
- **Google login was broken before because of an account-type mismatch, now fixed.**
  GmsCore registers Google accounts as `app.revanced`; YouTube asked Android for
  `com.google`. Android found no provider for that type, so "Add account" silently
  did nothing. The patcher now redirects the account type. In the test, tapping
  **Sign in** opens GmsCore's Google sign-in screen.
- **Not tested on the Redmi 6, and no real account was signed in.** Claude may not
  enter Google passwords. The last step (your email and password) is yours.

## The APK
| | |
|---|---|
| Files | `YouTube-tubeclean-21.49.128.apk` (Android 10+) and `YouTube-tubeclean-20.47.62-android9.apk` (Android 9) |
| Release | https://github.com/vassu-v/adb-cortisols/releases/tag/yt-2026-12-15-r1 (Music: ytm-2026-12-15-r3) |
| sha256 | listed in each release's notes |
| Runs on | Both include all CPU types (arm64, armeabi-v7a, x86, x86_64) |
| Package | `app.revanced.android.youtube`, shown as **"YouTube Clean"**. Installs **next to** normal YouTube |
| Needs | GmsCore v0.3.13.2 (`app.revanced.android.gms`) installed **and opened once** |
| Built by | GitHub Actions on branch `tubeclean` of vassu-v/adb-cortisols |

### Install (Redmi 6)
1. Install **GmsCore** and **open it once**. Without that first launch Android won't
   use it for accounts.
2. Uninstall any older ad-free YouTube with package `app.revanced.android.youtube`.
   It has a different signature, and Android refuses to install over it.
3. Copy the APK to the phone (`adb push … /sdcard/Download/`) and install from Files.
   MIUI blocks `adb install`.
4. Open it, then go to **You → Sign in → Add account → Sign in** and log in in GmsCore's
   Google page.

## What is changed in YouTube (ads only + what non-root needs)
| Change | Why |
|---|---|
| Ad slots never trigger | No pre/mid/post-roll video ads, overlays, surveys or companion slots |
| Promo mealbar cards never shown | The bottom pop-ups for YouTube Premium, free trials and other promos |
| Ad layouts → empty | Feed, search and shelf ads (display carousels, grid ads, promoted, shopping) collapse to nothing. 13 blocked on one search page in the test |
| GmsCore redirect | Google services, accounts, push and settings go to GmsCore instead of Google Play services |
| Account type `com.google` → `app.revanced` | **The login fix** |
| Play-services checks accept GmsCore | Otherwise YouTube refuses to run with a non-Google-signed GmsCore |
| Kids-onboarding exit removed | YouTube closed itself when it couldn't reach Google for this |
| Google telemetry crash check off | It crashed YouTube when a link opened the app (seen in testing) |
| Package rename + label "YouTube Clean" | So it sits next to stock YouTube and is easy to tell apart (launcher/app-info name only; in-app text unchanged) |

No UI, theme or layout changes. Every change is found by searching the app's code for
what it *does* (strings and method shapes), so the build fails loudly if YouTube
changes rather than shipping a half-working APK.

## Security checks (run on every build)
- The base APK must be signed by Google's YouTube certificate and match a pinned hash.
- **Permissions are identical to stock YouTube.** CI fails if any permission is added.
  The only differences are the renamed GmsCore ones.
- The output signature is verified. The only added code is a small ad-filter class,
  which logs blocked elements to logcat (`tubeclean` tag) and has no network or storage access.
- No third-party patch bundles. GmsCore is the official ReVanced release, pinned by hash.

## Test evidence (CI emulator, Android 9)
- Launch → Home: OK. No crashes and no code-verification errors.
- Search page: 10–13 ad elements blocked per run, no visible ads (screenshot checked).
- Sign-in: YouTube → account picker → **GmsCore LoginActivity** reached.
- Video ads: **not verifiable in CI**. YouTube shows "Sign in to confirm you're not a
  bot" to cloud servers, so playback needs your phone or a signed-in session.

## Fixed 2026-12-13: missing icons / buttons
On the phone, Shorts showed counts without icons and the watch page lost its action
buttons. Cause: the patcher kept the resource table named `com.google.android.youtube`
while the app is `app.revanced.android.youtube`. YouTube loads server-driven icons with
`getIdentifier(name, "drawable", getPackageName())`, which then always failed. The table
now follows the new package, and CI checks it on every build. The ad filter was not
involved: in every test it only removed ad layouts.
CI can't show the watch-page buttons, because YouTube's bot check blocks cloud IPs, so
please confirm on the phone.

## GmsCore after login
Keep GmsCore installed and allowed in the background. YouTube keeps asking it for
fresh tokens and notifications while you're signed in. You never have to open it yourself.

## Things you need to know / do
1. **Signing key: done (2026-12-13).** Every build is now signed with the permanent key
   (cert SHA-256 `b2ecc967…1d016e`), so new releases install as normal updates. CI refuses to
   publish a release without it. Builds before `yt-2026-12-13-r2` used throwaway keys, so
   uninstall those once. Keep a backup of `D:\editnstuff\keys\`: losing it means a
   one-time reinstall later.
2. **YouTube versions are pinned** in `tubeclean/youtube/base.json` (newest, 21.49.128) and
   `base-android9.json` (20.47.62, the last one for Android 9). To move to a newer YouTube:
   upload its Google-signed universal APK to the private `base-apks` draft release and
   update the version and hash in `base.json`. APKMirror blocks GitHub's servers, so CI
   can't fetch new versions on its own.
3. **Getting new builds:** push to `tubeclean` with `[release]` in the commit message,
   or run the workflow manually once it's on `main`. Releases are tagged
   `yt-YYYY-MM-DD-rN`.
4. Work lives on branch **`tubeclean`**, not merged to `main`.

## 2026-12-14: laggy scroll
- Ad filter now matches the element path in place (no string copy per feed element).
- Dex splitting only runs when the rebuild actually hits the 64K limit (21.49 needs it,
  20.47.62 no longer gets extra dex files).
- Biggest likely cause is not the patches: a modified APK loses Play's pre-compile profile,
  so Android runs the hot code un-compiled at first. Fix on the phone:
  `adb shell cmd package compile -m speed -f app.revanced.android.youtube` (same for
  `app.revanced.android.apps.youtube.music`), again after each update.
- Released as `yt-2026-12-14-r2`.

## 2026-12-14: YouTube Music Clean
- Same project, same patcher (`patcher/music.py`, `music/base*.json`), own workflow
  `.github/workflows/tubeclean-music.yml`, releases tagged `ytm-YYYY-MM-DD-rN` (YouTube stays
  the repo's "Latest" release).
- Package `app.revanced.android.apps.youtube.music`, label **"YouTube Music Clean"**; installs
  next to normal YT Music; signs in through the same microG. Same permanent signing key.
- Changes: ad slots off, Litho ad layouts emptied, **background play** (the player's
  `playableInBackground` check always says yes), GmsCore redirect + checks, kids-onboarding
  exit and Primes crash check removed. Permissions identical to stock.
- Builds: **latest** = 9.50.51, 64-bit (arm64) only, built on every push. **android9** =
  9.49.53, the newest 32-bit (armeabi-v7a) build, built only on demand (Actions → "tubeclean
  YouTube Music" → Run workflow → variant `android9` or `both`).
- Tested on emulators: launches, no crashes, Sign in opens microG's Google login. Playback
  and background play can't be checked in CI (needs a signed-in account), so confirm on the phone.
- Emulator note: the Android 11 image's ARM translator crashes in Music's network library
  (SIGILL in Cronet). The 64-bit build is tested on Android 14 instead. Not an app problem.
- `ytm-2026-12-14-r2` (64-bit only): YT Music's own bottom promo cards ("mealbar") are never
  shown. YT Music also has a full-screen promo overlay (`interstitial_promo_view`), which is not
  blocked yet. Blocking it blind could leave an empty overlay on screen, so it waits for a
  screenshot of the pop-up that still shows.
- **Offline downloads are not possible by patching.** The server only issues offline
  licences/streams to Premium accounts; unlocking the button would just give failing downloads.

## 2026-12-15: YT Music stopped after 1:00 (stream spoofing)
- Symptom: every track plays ~59 s, then loads forever. Cause: YouTube's media servers only
  serve about a minute of a track unless the app's requests carry a proof-of-origin token,
  which Google's app makes through Play Integrity/DroidGuard. A re-signed app on microG can't
  pass that, so the servers cut it off (HTTP 403). Not related to the ad patches.
- Checked live (2026-12-15) by asking for a chunk ~2 min into a song: Android VR client
  → 403 (it has been blocked since Aug 2026, which is why ReVanced users see the fix "stop
  working"); iOS Producer → OK on every track; visionOS → OK, but often hits "confirm you're
  not a bot". The web clients (web, web_music, mweb) all need the token, so "pretend to be
  web" can't work.
- Releases: Music `ytm-2026-12-15-r3`, YouTube `yt-2026-12-15-r1` (both builds each).
  (`ytm-2026-12-15-r1`/`-r2` are broken: playback never started. Don't use them.)
- **Confirmed on a real phone (Samsung M36, Android 16) on 2026-12-15:** YT Music plays a track
  past 2:00, and YouTube plays a video past 1:30, stepping up to 1080p. No stalls, no errors.
- Second half of the fix: the player sends media requests as "UMP" (a POST with a ~1.6 KB
  protobuf body holding the app's own client info). The servers answer that with HTTP 400
  for links issued to another client (seen on the phone: fmt 140, rc 400). For swapped links
  only, the request is rebuilt as a plain GET without a body and skips the UMP rewrite
  (`spoof.ump_passthrough`). `adb logcat -s tubeclean.spoof` logs the first few rewritten
  requests (method, body size, header names).
- Fix (`patcher/spoof.py` + `extension/`): when the app builds a track's streaming model, the
  list of media URLs is swapped for the one iOS Producer gets (visionOS as fallback). Only
  that list changes; title, artwork, lyrics, queue, likes, account and history stay the
  app's own. The server-driven streaming URL (SABR) is removed from the swapped list so the
  player uses the plain URLs. If both clients fail, the app keeps its original streams
  (same as before: stops at 1:00).
- Known limits: audio is AAC 128 kbps from iOS Producer (the same quality a free account
  gets); "Made for kids" tracks and tracks that need sign-in fall back to the original
  streams. YouTube changes these rules every few months, so a client may need swapping
  later; the list is in `extension/src/app/tubeclean/StreamSpoof.java`.
- Logs on the phone: `adb logcat -s tubeclean.spoof` shows which client served each track.
- CI runs the extension's network code on the emulator (`extension/test/SelfTest.java`):
  fetches a track and downloads a chunk 60% of the way into the audio. From GitHub's servers YouTube
  often answers "confirm you're not a bot" for some tracks; that only skips those tracks.

## 2026-12-14: newest YouTube + promo pop-ups
- 21.49.128 needed three fixes: the empty-element class lost its constructor (the patcher
  adds one), the kids-onboarding log call changed shape, and the new `<memory-budget>`
  manifest hint can't be rebuilt by apktool (dropped; it is only a hint).
- Its code files sit right at Android's 64K-method-per-file limit. After patching, the
  patcher moves classes into extra code files when needed (`patcher/dexsplit.py`).
  Android loads these natively.
- Each build logs every UI element name once (`adb logcat -s tubeclean.seen`), so new
  ad or promo layouts can be found and added quickly.
- Pause ads: YouTube schedules them as an ad-break slot
  (`OPPORTUNITY_TYPE_PAUSE_AD_BREAK…`), the same system our video-ad patch shuts off.
  CI can't play videos (bot check), so please confirm on the phone.

## Open items
- Premium promos inside the feed or the You tab (as opposed to pop-ups) only show to
  signed-in users. If one shows, run `adb logcat -s tubeclean.seen` and add its name to
  the filter.
- First real-phone test on the Redmi 6, including the actual Google sign-in and video ads.
- Tune the ad-layout list from `adb logcat -s tubeclean` if any ad or false positive shows up.
- The small blank strip where a collapsed ad was at the top of search results.
