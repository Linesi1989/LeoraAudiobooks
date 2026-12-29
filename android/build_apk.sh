#!/usr/bin/env bash
set -euo pipefail

export JAVA_HOME=/home/leonardo/.local/share/android-dev/jdk17
export ANDROID_HOME=/home/leonardo/.local/share/android-dev/sdk
export PATH="$JAVA_HOME/bin:$ANDROID_HOME/build-tools/34.0.0:$PATH"

PROJ=/home/leonardo/LeoraAudiobooks-Android
GRADLE=/home/leonardo/.local/share/android-dev/gradle-8.7/bin/gradle
KEYSTORE=/home/leonardo/LeoraDeck-Android/leoradeck-release.jks

cd "$PROJ"
"$GRADLE" --no-daemon -Dorg.gradle.native.dir=/tmp/gradle-native :app:assembleRelease

UNSIGNED="$PROJ/app/build/outputs/apk/release/app-release-unsigned.apk"
ALIGNED="$PROJ/app/build/outputs/apk/release/app-release-aligned.apk"
OUT_APK="$PROJ/LeoraAudiobooks-Android.apk"

rm -f "$ALIGNED" "$OUT_APK" "$OUT_APK.idsig"
zipalign -p -f -v 4 "$UNSIGNED" "$ALIGNED" >/dev/null
apksigner sign \
  --ks "$KEYSTORE" \
  --ks-pass pass:leoradeck2026 \
  --key-pass pass:leoradeck2026 \
  --ks-key-alias leoradeck \
  --out "$OUT_APK" \
  "$ALIGNED"

apksigner verify --verbose "$OUT_APK"
mkdir -p /home/leonardo/leoos-build/apks /home/leonardo/LeoraOS-Web/site/downloads
cp -f "$OUT_APK" /home/leonardo/leoos-build/apks/LeoraAudiobooks-Android.apk
cp -f "$OUT_APK" /home/leonardo/LeoraOS-Web/site/downloads/LeoraAudiobooks-Android.apk
ls -lh "$OUT_APK"
