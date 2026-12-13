# tubeclean: status report (2026-12-05)

## Bottom line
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
| File | `D:\editnstuff\tubeclean-apk\YouTube-tubeclean-20.47.62.apk` |
| Release | https://github.com/vassu-v/adb-cortisols/releases/tag/yt-2026-12-13-r1 |
| sha256 | `ce2fb8b3932a4d63b2ddec5da422f5e2318c62af6e8c01eaf4e64824c5bee15e` |
| Runs on | Android 9 and newer. All CPU types (arm64, armeabi-v7a/Redmi 6, x86, x86_64) |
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
1. **Signing key (one-time, important for updates).** This APK is signed with a
   *throwaway* CI key, because I'm not allowed to add GitHub secrets. Add the
   stable key once, and every build after that installs as an update:
   ```powershell
   [Convert]::ToBase64String([IO.File]::ReadAllBytes("D:\editnstuff\keys\tubeclean.p12")) | gh secret set TUBECLEAN_KEYSTORE_B64 -R vassu-v/adb-cortisols
   ```
   ```powershell
   Get-Content D:\editnstuff\keys\tubeclean.pass.txt | gh secret set TUBECLEAN_KEYSTORE_PASS -R vassu-v/adb-cortisols
   ```
   After that you'll uninstall this throwaway-signed build once. Back up `D:\editnstuff\keys\`.
2. **YouTube version is pinned at 20.47.62**, the last release that supports Android 9
   with 32-bit (Redmi 6). Newer releases need Android 10+.
3. **Getting new builds:** push to `tubeclean` with `[release]` in the commit message,
   or run the workflow manually once it's on `main`. Releases are tagged
   `yt-YYYY-MM-DD-rN`.
4. Work lives on branch **`tubeclean`**, not merged to `main`.

## Open items
- First real-phone test on the Redmi 6, including the actual Google sign-in and video ads.
- Tune the ad-layout list from `adb logcat -s tubeclean` if any ad or false positive shows up.
- The small blank strip where a collapsed ad was at the top of search results.
