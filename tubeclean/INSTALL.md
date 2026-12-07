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
4. Install **YouTube Clean** (`YouTube-tubeclean-*.apk`). It installs next to normal YouTube.
   If you have an older build signed with a different key, uninstall that first.
5. Open YouTube Clean → You → Sign in → pick the account.

Needs Android 9 or newer.
