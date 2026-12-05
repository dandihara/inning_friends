"""격리된 임시 DB로 테스트 실행.
conftest 모듈 import 시점(테스트 모듈 import보다 먼저)에 환경변수를 설정해
app.db가 임시 DB 경로를 채택하게 한다. 실제 데모 DB(data/inningmate.sqlite3)는 절대 건드리지 않는다."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

# 모든 테스트 모듈 import 이전에 임시 DB 경로를 고정한다.
_TMP = Path(tempfile.mkdtemp(prefix="inningmate-test-"))
os.environ["INNINGMATE_DB"] = str(_TMP / "test.sqlite3")
os.environ["DEMO_MODE"] = "true"
# 테스트는 YouTube RSS 네트워크 요청을 절대 보내지 않는다.
os.environ["CLIPS_FETCH_ENABLED"] = "false"
# fixed clock to make age tests deterministic
os.environ.setdefault("INNINGMATE_FIXED_CLOCK", "2026-11-25")

import pytest  # noqa: E402

from app.db import db_path  # noqa: E402

# 데모 DB가 데이터 폴더에 있다면 그 경로와 다른지 안전 체크
_PRODUCTION_DB = Path(__file__).resolve().parent.parent / "data" / "inningmate.sqlite3"
assert db_path() != _PRODUCTION_DB, "tests must not touch production DB"


@pytest.fixture(autouse=True)
def _clean_db():
    """각 테스트 간 DB를 완전히 초기화."""
    from app.db import reset_db
    reset_db()
    yield
