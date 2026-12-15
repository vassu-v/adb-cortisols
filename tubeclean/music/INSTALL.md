## Install

You need **two** apps: the GmsCore APK (shown on the phone as "microG Services") and YouTube Music Clean.
Both are attached to this release. If you already set up microG for YouTube Clean, skip steps 1-3.

1. Install **GmsCore** (`app.revanced.android.gms-250932004-signed.apk`) and **open it once**.
2. **On Xiaomi/MIUI**, Settings → Apps → Manage apps → *microG Services*: Autostart **on**,
   Battery saver **No restrictions**, *Display pop-up windows while running in the background* **Allow**.
   Give *YouTube Music Clean* the same pop-up permission and **No restrictions** battery saver
   (so music keeps playing with the screen off).
3. In **microG Services** → Accounts → **Add Google account**, sign in.
4. Install **YouTube Music Clean**. It installs next to normal YouTube Music. Pick one file:
   - **64-bit phones (almost all phones from 2019 on):** `YouTubeMusic-tubeclean-<version>.apk`
   - **32-bit phones** (e.g. Redmi 6): `YouTubeMusic-tubeclean-<version>-android9.apk` (only in releases that include it)
5. Open it → profile picture / Sign in → pick the account.

What it changes: no audio/video ads, music keeps playing in the background and with the
screen off, Google sign-in through microG, and full-length playback (older builds stopped
at 1:00; this one fetches the track's audio the way YouTube's iOS app does, everything else
is unchanged). Downloads/offline stay a Premium feature.

If a song still stops at 1:00, connect the phone with USB debugging and send the output of
`adb logcat -s tubeclean.spoof` while playing it.
