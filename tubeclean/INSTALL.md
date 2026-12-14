## Install

You need **two** apps: the GmsCore APK (shown on the phone as "microG Services") and YouTube Clean.
Both APKs are attached to this release. GmsCore's official page is
https://github.com/ReVanced/GmsCore/releases/tag/v0.3.13.2.250932 (the version this build was tested with).

1. Install **GmsCore** (`app.revanced.android.gms-250932004-signed.apk`) and **open it once**.
2. **On Xiaomi/MIUI**, go to Settings → Apps → Manage apps → *microG Services*:
   - Autostart: **on**
   - Battery saver: **No restrictions**
   - Other permissions → *Display pop-up windows while running in the background*: **Allow**

   Give *YouTube Clean* the same pop-up permission.
3. In **microG Services** → Accounts → **Add Google account**, sign in.
   YouTube Clean can't use the Google accounts that belong to the phone's real Google
   Play Services; it only sees accounts added in microG.
4. Install **YouTube Clean**. It installs next to normal YouTube. Pick one file:
   - **Android 10 or newer:** `YouTube-tubeclean-<version>.apk` (newest YouTube).
   - **Android 9** (e.g. Redmi 6): `YouTube-tubeclean-<version>-android9.apk` (the last YouTube that runs on Android 9).

   Both are signed with the same key, so later releases install as normal updates.
   Builds from before 2026-12-13-r2 used other keys: uninstall those once first.
5. Open YouTube Clean → You → Sign in → pick the account.

Needs Android 9 or newer (see step 4 for which file).
