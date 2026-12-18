#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
SDK="${ANDROID_HOME:?Set ANDROID_HOME}"
BT="$SDK/build-tools/35.0.0"
JAR="$SDK/platforms/android-35/android.jar"
umask 077
mkdir -p build
variant=${1:-preview}
case "$variant" in
    debug) flag=--debug-mode ;;
    preview) flag= ;;
    *) echo "Usage: bash build.sh [debug|preview]"; exit 2 ;;
esac
apk="build/Agate-0.1.1-$variant.apk"
work=$(mktemp -d "$PWD/build/temp.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
if [[ ! -f build/debug.keystore ]]; then
    keytool -genkeypair -keystore build/debug.keystore -storepass android -keypass android -alias androiddebugkey -keyalg RSA -keysize 2048 -validity 3650 -dname 'CN=Android Debug,O=Agate,C=KR'
fi
mkdir -p "$work/classes" "$work/gen" "$work/dex"
"$BT/aapt2" compile --dir res -o "$work/res.zip"
"$BT/aapt2" link $flag -I "$JAR" --manifest AndroidManifest.xml --java "$work/gen" -o "$work/base.apk" "$work/res.zip"
javac --release 8 -encoding UTF-8 -cp "$JAR" -d "$work/classes" $(find "$work/gen" src -name '*.java')
jar cf "$work/classes.jar" -C "$work/classes" .
"$BT/d8" --lib "$JAR" --min-api 28 --output "$work/dex" "$work/classes.jar"
zip -qj "$work/base.apk" "$work/dex/classes.dex"
"$BT/zipalign" -f 4 "$work/base.apk" "$work/aligned.apk"
"$BT/apksigner" sign --ks build/debug.keystore --ks-pass pass:android --out "$apk" "$work/aligned.apk"
"$BT/apksigner" verify --verbose "$apk"
