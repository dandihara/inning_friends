from __future__ import annotations

import os
import sys
from pathlib import Path

# services/ai/src 를 sys.path 에 추가하여 패키지 설치 없이도 테스트 가능하게 한다.
SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

# 기본 설정: unconfigured.
os.environ.setdefault("INNINGMATE_AI_MODEL_PROVIDER", "unconfigured")
