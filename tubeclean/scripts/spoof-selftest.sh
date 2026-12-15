# Sourced by smoke.sh / smoke-music.sh (needs A, OUT; EXT_DIR = dir with classes.dex + test/classes.dex).
# Runs the stream-spoof extension on the emulator with app_process: fetch a track's streams
# like the patched app does, then read a chunk 60% into the audio (past the 1:00 cutoff).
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
  elif grep -q " OK$" "$OUT/selftest.txt"; then SELFTEST=ok
  elif grep -q "NO-CLIENT" "$OUT/selftest.txt"; then SELFTEST=no-client; fi
fi
echo "stream spoof self-test: $SELFTEST"

spoof_check() {
  case "$SELFTEST" in
    fail) echo "::error::stream spoof self-test failed (see selftest.txt)"; FAIL=1;;
    no-client) echo "::warning::stream spoof: no client answered from the CI network (bot check?) - code path not proven";;
  esac
  grep -E "tubeclean\.spoof" "$OUT/logcat.txt" | head -100 > "$OUT/spoof.txt" || true
}
