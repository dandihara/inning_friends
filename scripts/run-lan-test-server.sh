#!/bin/sh
# 휴대폰 테스트용: 같은 Wi-Fi의 기기가 접속할 수 있게 이 맥의 IP로 데모 서버를 띄운다.
# DEMO_MODE(데모 로그인)이므로 믿을 수 있는 사설 Wi-Fi에서만 켜고, 끝나면 Ctrl+C.
set -eu
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
IP="${1:-$(ipconfig getifaddr en0)}"
PORT="${PORT:-8766}"
cd "$ROOT"
mkdir -p tmp
echo "휴대폰 앱 서버 주소: http://$IP:$PORT"
DEMO_MODE=true INNINGMATE_DB="${INNINGMATE_DB:-tmp/qa-first-release.sqlite3}" \
APP_ORIGIN="http://$IP:$PORT" \
  exec .venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port "$PORT"
