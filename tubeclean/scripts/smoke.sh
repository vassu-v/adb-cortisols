#!/usr/bin/env bash
# Emulator smoke test for the patched APK.
#   1. install GmsCore + patched YouTube, launch -> must not crash / VerifyError
#   2. search page + watch page (ads evidence: screenshots, Litho "blocked" log)
#   3. sign-in flow: You -> Sign in -> must hand off to GmsCore's Google login
# Usage: GMSCORE_APK=gmscore.apk smoke.sh <dir-with-apk>
set -u
PKG=app.revanced.android.youtube
GMS=app.revanced.android.gms
OUT=smoke
mkdir -p "$OUT"
APK=$(ls "$1"/*.apk | head -1)
A() { timeout 60 adb "$@"; }          # never let one adb call hang the job
shot() { timeout 30 adb exec-out screencap -p > "$OUT/$1.png" || true; }
resumed() { A shell dumpsys activity activities | grep -m1 -E "mResumedActivity|ResumedActivity" | tr -d '\r'; }
# Tap the first UI node whose text/content-desc matches a regex. Returns 1 if none.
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

A wait-for-device
if [ -n "${GMSCORE_APK:-}" ]; then A install -r "$GMSCORE_APK" || { echo "::error::GmsCore install failed"; exit 1; }; fi
A install -r "$APK" || { echo "::error::install failed"; exit 1; }
A shell pm list permissions -g >/dev/null 2>&1
# GmsCore must have been started once, or Android will not bind its account authenticator.
A shell monkey -p "$GMS" -c android.intent.category.LAUNCHER 1 >/dev/null 2>&1 || true
sleep 12; shot gmscore-first-run
A shell input keyevent KEYCODE_HOME
A shell dumpsys account > "$OUT/dumpsys-account.txt" 2>&1 || true
grep -n "com.google" "$OUT/dumpsys-account.txt" | head -5
A logcat -G 16M || true
A logcat -c

. "$(dirname "$0")/spoof-selftest.sh"

echo "== launch"
A shell monkey -p "$PKG" -c android.intent.category.LAUNCHER 1 >/dev/null
sleep 30; shot home

echo "== search page"
A shell am start -a android.intent.action.VIEW -d "https://www.youtube.com/results?search_query=smartphone" "$PKG" >/dev/null
sleep 25; shot search
A shell input swipe 160 500 160 150 300; sleep 8; shot search-scrolled

echo "== watch page"
A shell am start -a android.intent.action.VIEW -d "https://www.youtube.com/watch?v=jNQXAC9IVRw" "$PKG" >/dev/null
sleep 20; shot watch-20s
tap '^Cancel$' >/dev/null 2>&1 || true   # YouTube's "confirm you're not a bot" (datacenter IP)
sleep 6; shot watch-actions
echo "== shorts"
A shell input keyevent KEYCODE_BACK; sleep 2
A shell monkey -p "$PKG" -c android.intent.category.LAUNCHER 1 >/dev/null; sleep 6
tap '^Shorts$' || echo "no Shorts tab"
sleep 20; tap '^Cancel$' >/dev/null 2>&1 || true
sleep 6; shot shorts
A shell input keyevent KEYCODE_BACK; sleep 2; A shell input keyevent KEYCODE_BACK; sleep 2

echo "== sign-in flow"
A shell monkey -p "$PKG" -c android.intent.category.LAUNCHER 1 >/dev/null; sleep 8
LOGIN=no
if tap '^You$'; then
  sleep 6; shot you-tab
  if tap '^Sign in$'; then
    for i in 1 2 3 4 5 6; do
      sleep 8
      R=$(resumed); echo "resumed: $R"
      case "$R" in *"$GMS"*|*accounts.google*|*"com.google.android.gms"*) LOGIN=gmscore; break;; esac
      # YouTube may show its own account picker first ("Add account")
      tap '^(Add account|Sign in|Continue|Add)$' >/dev/null 2>&1 || true
    done
    shot signin
  else
    echo "no 'Sign in' button found on You tab"
  fi
else
  echo "no 'You' tab found"
fi
echo "sign-in handoff: $LOGIN"
sleep 10; shot signin-later

PID=$(A shell pidof "$PKG" | tr -d '\r')
A logcat -d > "$OUT/logcat.txt"
A logcat -d -b crash > "$OUT/crash.txt"
grep -E " tubeclean ?:" "$OUT/logcat.txt" | head -300 > "$OUT/tubeclean.txt" || true
# Every Litho element name seen (for finding new ad/upsell templates).
grep -E " tubeclean\.seen ?:" "$OUT/logcat.txt" | sed -E 's/.*tubeclean\.seen ?: //' | sort -u > "$OUT/seen.txt" || true
echo "litho element names seen: $(wc -l < "$OUT/seen.txt")"
grep -E "SpoofUtils|GmsAuth|AuthManager|LoginActivity|AccountManager" "$OUT/logcat.txt" | head -100 > "$OUT/gmscore-auth.txt" || true
echo "litho elements blocked: $(grep -c 'blocked ' "$OUT/tubeclean.txt")"
echo "gmscore spoof log lines: $(grep -c 'spoofed to com.google.android.youtube' "$OUT/logcat.txt")"
echo "pid at end: ${PID:-<not running>}"

FAIL=0
if grep -qE "VerifyError|NoSuchFieldError|NoSuchMethodError|IncompatibleClassChangeError" "$OUT/logcat.txt"; then
  echo "::error::class verification problem (bad smali patch):"
  grep -m5 -E -A3 "VerifyError|NoSuchFieldError|NoSuchMethodError|IncompatibleClassChangeError" "$OUT/logcat.txt"
  FAIL=1
fi
if grep -q "Process: $PKG" "$OUT/crash.txt"; then
  echo "::error::app crashed:"; grep -A25 -m1 "Process: $PKG" "$OUT/crash.txt"; FAIL=1
fi
spoof_check
[ "$LOGIN" = gmscore ] || { echo "::error::sign-in did not reach GmsCore's Google login"; FAIL=1; }
exit $FAIL
