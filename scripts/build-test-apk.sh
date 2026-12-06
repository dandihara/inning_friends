#!/bin/sh
# 1차 테스트본 APK(디버그 서명)를 로컬에서 만든다. 결과물은 dist-apk/ (git 제외).
#   scripts/build-test-apk.sh                 # 서버 주소 = 이 맥의 Wi-Fi IP:8766
#   scripts/build-test-apk.sh http://1.2.3.4:8766
set -eu
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
: "${JAVA_HOME:=$HOME/.local/toolchains/jdk/Contents/Home}"
: "${ANDROID_HOME:=$HOME/Library/Android/sdk}"
GRADLE="${GRADLE:-$HOME/.local/toolchains/gradle-8.10.2/bin/gradle}"
export JAVA_HOME ANDROID_HOME

if [ $# -ge 1 ]; then
  SERVER_URL="$1"
else
  IP="$(ipconfig getifaddr en0 2>/dev/null || true)"
  [ -n "$IP" ] || IP="10.0.2.2"
  SERVER_URL="http://$IP:8766"
fi
printf 'sdk.dir=%s\n' "$ANDROID_HOME" > "$ROOT/android/local.properties"

cd "$ROOT/android"
"$GRADLE" --no-daemon -q assembleDebug -PinningServerUrl="$SERVER_URL"

mkdir -p "$ROOT/dist-apk"
OUT="$ROOT/dist-apk/inningmate-test1-$(date +%Y%m%d-%H%M).apk"
cp app/build/outputs/apk/debug/app-debug.apk "$OUT"
echo "APK: $OUT"
echo "기본 서버 주소: $SERVER_URL  (앱에서 뒤로가기 → '서버 주소 변경'으로 바꿀 수 있음)"
