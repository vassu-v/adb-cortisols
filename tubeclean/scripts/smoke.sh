#!/usr/bin/env bash
# Install the patched APK on a running emulator, launch it, and fail on crashes.
# Usage: smoke.sh <dir-with-apk>
set -u
PKG=app.revanced.android.youtube
mkdir -p smoke
APK=$(ls "$1"/*.apk | head -1)
adb wait-for-device
if [ -n "${GMSCORE_APK:-}" ]; then
  adb install -r "$GMSCORE_APK" || { echo "GmsCore install failed"; exit 1; }
fi
adb install -r "$APK" || { echo "install failed"; exit 1; }
adb logcat -c
adb shell monkey -p "$PKG" -c android.intent.category.LAUNCHER 1 >/dev/null
for t in 15 30 60; do
  sleep 15
  adb exec-out screencap -p > "smoke/screen-${t}s.png"
done
PID=$(adb shell pidof "$PKG" | tr -d '\r')
adb logcat -d > smoke/logcat.txt
adb logcat -d -b crash > smoke/crash.txt
grep -E "tubeclean|LithoAds" smoke/logcat.txt | head -200 > smoke/tubeclean.txt || true
echo "litho elements blocked: $(grep -c 'blocked ' smoke/tubeclean.txt)"
echo "pid after launch: ${PID:-<not running>}"
FAIL=0
if grep -qE "VerifyError|NoSuchFieldError|NoSuchMethodError|IncompatibleClassChangeError" smoke/logcat.txt; then
  echo "::error::class verification problem (bad smali patch):"
  grep -m5 -E -A3 "VerifyError|NoSuchFieldError|NoSuchMethodError|IncompatibleClassChangeError" smoke/logcat.txt
  FAIL=1
fi
if grep -q "Process: $PKG" smoke/crash.txt; then
  echo "::error::app crashed:"; grep -A20 -m1 "Process: $PKG" smoke/crash.txt
  FAIL=1
fi
[ -z "$PID" ] && { echo "::error::app not running 60s after launch"; FAIL=1; }
exit $FAIL
