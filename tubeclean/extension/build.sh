#!/usr/bin/env bash
# Builds the Java extension into one classes.dex (CI: needs a JDK and the Android SDK).
# Stubs under stubs/ stand in for classes that exist inside the YouTube Music APK;
# they are compile-only and never end up in the dex.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=${1:-$here/build}
BT="$ANDROID_HOME/build-tools/$(ls "$ANDROID_HOME/build-tools" | sort -V | tail -1)"
JAR="$ANDROID_HOME/platforms/$(ls "$ANDROID_HOME/platforms" | sort -V | tail -1)/android.jar"
rm -rf "$out"; mkdir -p "$out/stubs" "$out/classes"
javac --release 8 -d "$out/stubs" $(find "$here/stubs" -name '*.java')
javac --release 8 -Xlint:all -Xlint:-options -d "$out/classes" -cp "$JAR:$out/stubs" $(find "$here/src" -name '*.java')
"$BT/d8" --release --min-api 26 --lib "$JAR" --classpath "$out/stubs" --output "$out" $(find "$out/classes" -name '*.class')
ls -la "$out/classes.dex"

# CI-only self-test (not added to the APK): $out/test/classes.dex
if [ -d "$here/test" ]; then
  mkdir -p "$out/testclasses" "$out/test"
  javac --release 8 -Xlint:-options -d "$out/testclasses" -cp "$JAR:$out/stubs:$out/classes" $(find "$here/test" -name '*.java')
  "$BT/d8" --release --min-api 26 --lib "$JAR" --classpath "$out/stubs" --classpath "$out/classes" --output "$out/test" $(find "$out/testclasses" -name '*.class')
  ls -la "$out/test/classes.dex"
fi
