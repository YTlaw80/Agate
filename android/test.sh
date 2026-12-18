#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
ADB=(adb -s emulator-5580)
[[ "$("${ADB[@]}" emu avd name | tr -d '\r' | head -1)" = Agate15 ]]
bash build.sh debug
bash build.sh preview
BT="$ANDROID_HOME/build-tools/35.0.0"
JAR="$ANDROID_HOME/platforms/android-35/android.jar"
work=$(mktemp -d "$PWD/build/tests.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/classes" "$work/gen" "$work/dex" "$work/test-classes"
mkdir -p "$work/assets"
python3 test/fixtures.py "$work/assets"
"$BT/aapt2" link -I "$JAR" -A "$work/assets" --manifest test/AndroidManifest.xml -o "$work/test.apk"
"$BT/aapt2" compile --dir res -o build/res.zip
"$BT/aapt2" link -I "$JAR" --manifest AndroidManifest.xml --java "$work/gen" -o "$work/main.apk" build/res.zip
javac --release 8 -encoding UTF-8 -cp "$JAR" -d "$work/classes" $(find "$work/gen" src -name '*.java')
javac --release 8 -encoding UTF-8 -cp "$JAR:$work/classes" -d "$work/test-classes" $(find test -name '*.java')
jar cf "$work/test.jar" -C "$work/test-classes" .
"$BT/d8" --lib "$JAR" --classpath "$work/classes" --min-api 29 --output "$work/dex" "$work/test.jar"
zip -qj "$work/test.apk" "$work/dex/classes.dex"
"$BT/zipalign" -f 4 "$work/test.apk" "$work/aligned.apk"
"$BT/apksigner" sign --ks build/debug.keystore --ks-pass pass:android --out "$work/test-signed.apk" "$work/aligned.apk"
"${ADB[@]}" install -r build/Agate-0.1.1-debug.apk
"${ADB[@]}" install -r "$work/test-signed.apk"
pkg=com.ytlaw80.agate
"${ADB[@]}" shell run-as "$pkg" mkdir -p cache/checks
python3 test/samples.py "$work"
COPYFILE_DISABLE=1 tar -C "$work" -cf - android32 android64 | "${ADB[@]}" shell -T run-as "$pkg" tar -C cache/checks -xf -
"${ADB[@]}" shell am instrument -w com.ytlaw80.agate.tests/com.ytlaw80.agate.Checks | tee build/test.log
for x in start report folder search results library; do
  "${ADB[@]}" exec-out run-as "$pkg" cat cache/checks/$x.png > build/$x.png
done
grep -q 'PASS reload verified library' build/test.log
"${ADB[@]}" uninstall com.ytlaw80.agate.tests
"${ADB[@]}" shell run-as "$pkg" rm -r cache/checks
"${ADB[@]}" install -r build/Agate-0.1.1-preview.apk
"${ADB[@]}" shell am start -W -n "$pkg/.Main" | tee build/launch.log
grep -q 'Status: ok' build/launch.log
"${ADB[@]}" shell pidof "$pkg"
