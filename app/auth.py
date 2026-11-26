"""로컬 데모 인증. DEMO_MODE=true일 때만 세션/가입 엔드포인트가 열린다.
운영 인증이 아니다. docs/compose에서 localhost 바인딩을 권장한다."""
from __future__ import annotations

import os
import secrets
from datetime import datetime

from fastapi import Header, HTTPException, status
from sqlalchemy import insert, select

from .db import engine, sessions, users


def demo_mode_enabled() -> bool:
    return os.environ.get("DEMO_MODE", "true").lower() in {"1", "true", "yes"}


def issue_token(user_id: int) -> str:
    token = secrets.token_hex(24)
    with engine().begin() as conn:
        conn.execute(insert(sessions).values(
            token=token, user_id=user_id, created_at=datetime.utcnow(),
        ))
    return token


def require_user(authorization: str | None = Header(default=None)) -> int:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "토큰이 필요합니다.")
    token = authorization.split(" ", 1)[1].strip()
    with engine().begin() as conn:
        row = conn.execute(
            select(sessions.c.user_id).where(sessions.c.token == token)
        ).first()
        if not row:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "유효하지 않은 토큰입니다.")
        uid = int(row[0])
        urow = conn.execute(select(users.c.id).where(users.c.id == uid)).first()
        if not urow:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "사용자를 찾을 수 없습니다.")
    return uid


def require_demo_mode() -> None:
    if not demo_mode_enabled():
        raise HTTPException(status.HTTP_403_FORBIDDEN, "DEMO_MODE가 꺼져 있습니다.")
