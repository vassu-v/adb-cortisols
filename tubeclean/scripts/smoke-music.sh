#!/usr/bin/env bash
# Emulator smoke test for the patched YouTube Music APK.
#   1. install GmsCore + patched Music, launch -> must not crash / VerifyError
#   2. open a song, go to the home screen -> media session state (background play evidence)
#   3. sign-in flow -> should hand off to GmsCore's Google login
# Usage: GMSCORE_APK=gmscore.apk smoke-music.sh <dir-with-apk>
set -u
PKG=app.revanced.android.apps.youtube.music
GMS=app.revanced.android.gms
OUT=smoke
mkdir -p "$OUT"
APK=$(ls "$1"/*.apk | head -1)
A() { timeout 60 adb "$@"; }
shot() { timeout 30 adb exec-out screencap -p > "$OUT/$1.png" || true; }
resumed() { A shell dumpsys activity activities | grep -m1 -E "topResumedActivity|mResumedActivity|ResumedActivity" | tr -d '\r'; }
tap() {
  A shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1
  A pull /sdcard/ui.xml "$OUT/ui.xml" >/dev/null 2>&1 || return 1
  xy=$(python3 - "$OUT/ui.xml" "$1" <<'PY'
import re, sys
xml = open(sys.argv[1], encoding="utf-8", errors="replace").read()
rx = re.compile(sys.argv[2], re.I)
for n in re.finditer(r'<node [^>]*>', xml):
    s = n.group(0)
    t = re.search(r' text="([^"]*)"', s); d = re.search(r'content-desc="([^"]*)"', s)
    if rx.search((t.group(1) if t else "")) or rx.search((d.group(1) if d else "")):
        b = list(map(int, re.findall(r'\d+', re.search(r'bounds="([^"]*)"', s).group(1))))
        print((b[0] + b[2]) // 2, (b[1] + b[3]) // 2); break
PY
)
  [ -n "$xy" ] || return 1
  A shell input tap $xy; return 0
}
session() { A shell dumpsys media_session | tr -d '\r' | grep -A12 "package=$PKG" | grep -m1 -oE "state=PlaybackState \{state=[0-9]+" || echo "no session"; }

A wait-for-device
A shell getprop ro.product.cpu.abilist
if [ -n "${GMSCORE_APK:-}" ]; then A install -r "$GMSCORE_APK" || { echo "::error::GmsCore install failed"; exit 1; }; fi
A install -r "$APK" || { echo "::error::install failed"; exit 1; }
A shell monkey -p "$GMS" -c android.intent.category.LAUNCHER 1 >/dev/null 2>&1 || true
sleep 12; shot gmscore-first-run
A shell input keyevent KEYCODE_HOME
A logcat -G 16M || true
A logcat -c

echo "== stream spoof self-test (extension code on the device, no sign-in needed)"
SELFTEST=skipped
if [ -n "${EXT_DIR:-}" ] && [ -f "$EXT_DIR/classes.dex" ] && [ -f "$EXT_DIR/test/classes.dex" ]; then
  A push "$EXT_DIR/classes.dex" /data/local/tmp/ext.dex >/dev/null
  A push "$EXT_DIR/test/classes.dex" /data/local/tmp/selftest.dex >/dev/null
  SELFTEST=fail
  for v in dQw4w9WgXcQ kJQP7kiw5Fk 60ItHLz5WEA; do
    A shell "CLASSPATH=/data/local/tmp/ext.dex:/data/local/tmp/selftest.dex app_process /system/bin app.tubeclean.SelfTest $v" 2>&1 | tr -d '\r' | tee -a "$OUT/selftest.txt"
  done
  if grep -q "FAIL\|Exception\|Error" "$OUT/selftest.txt"; then SELFTEST=fail
  elif grep -q "range@2min=HTTP 2" "$OUT/selftest.txt"; then SELFTEST=ok
  elif grep -q "NO-CLIENT" "$OUT/selftest.txt"; then SELFTEST=no-client; fi
fi
echo "stream spoof self-test: $SELFTEST"
A logcat -c

echo "== launch"
A shell monkey -p "$PKG" -c android.intent.category.LAUNCHER 1 >/dev/null
sleep 30; shot home
A shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1; A pull /sdcard/ui.xml "$OUT/ui-home.xml" >/dev/null 2>&1 || true

echo "== song + background"
A shell am start -a android.intent.action.VIEW -d "https://music.youtube.com/watch?v=dQw4w9WgXcQ" "$PKG" >/dev/null
sleep 25; shot song
echo "foreground: $(session)"
A shell input keyevent KEYCODE_HOME
sleep 15
echo "background after 15s: $(session)" | tee "$OUT/background.txt"
A shell monkey -p "$PKG" -c android.intent.category.LAUNCHER 1 >/dev/null; sleep 8

echo "== sign-in flow"
LOGIN=no
for i in 1 2 3 4 5 6 7 8; do
  R=$(resumed); echo "resumed: $R"
  case "$R" in *"$GMS"*) LOGIN=gmscore; break;; esac   # must be microG, not real Play services
  case "$R" in *"$PKG"*) ;; *) A shell monkey -p "$PKG" -c android.intent.category.LAUNCHER 1 >/dev/null; sleep 6;; esac
  tap '^(Sign in|Add account|Continue|Add)$' >/dev/null 2>&1 || tap '(Account|Sign in|profile)' >/dev/null 2>&1 || true
  sleep 7; shot "signin-$i"
done
echo "sign-in handoff: $LOGIN"
sleep 5; shot signin-later

A logcat -d > "$OUT/logcat.txt"
A logcat -d -b crash > "$OUT/crash.txt"
grep -E " tubeclean ?:" "$OUT/logcat.txt" | head -300 > "$OUT/tubeclean.txt" || true
grep -E "SpoofUtils|GmsAuth|AuthManager|LoginActivity|AccountManager" "$OUT/logcat.txt" | head -100 > "$OUT/gmscore-auth.txt" || true

FAIL=0
if grep -qE "VerifyError|NoSuchFieldError|NoSuchMethodError|IncompatibleClassChangeError" "$OUT/logcat.txt"; then
  echo "::error::class verification problem (bad smali patch):"
  grep -m5 -E -A3 "VerifyError|NoSuchFieldError|NoSuchMethodError|IncompatibleClassChangeError" "$OUT/logcat.txt"
  FAIL=1
fi
if grep -q "Process: $PKG" "$OUT/crash.txt"; then
  echo "::error::app crashed:"; grep -A25 -m1 "Process: $PKG" "$OUT/crash.txt"; FAIL=1
fi
case "$SELFTEST" in
  fail) echo "::error::stream spoof self-test failed (see selftest.txt)"; FAIL=1;;
  no-client) echo "::warning::stream spoof: no client answered from the CI network (bot check?) - code path not proven";;
esac
grep -E "tubeclean\.spoof" "$OUT/logcat.txt" | head -100 > "$OUT/spoof.txt" || true
[ "$LOGIN" = gmscore ] || { echo "::error::sign-in did not reach GmsCore's Google login"; FAIL=1; }
exit $FAIL
