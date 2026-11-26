"""Pydantic 요청/응답 스키마. extra='forbid'로 undeclared field 거부."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class SignupIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nickname: str = Field(min_length=2, max_length=16)
    birthdate: str
    team_code: str


class AttendanceIn(BaseModel):
    """사용자는 verification을 지정할 수 없다. 서버 발급만 가능."""
    model_config = ConfigDict(extra="forbid")
    game_id: str
    cheer_team: str
    seat: str | None = None
    seat_private: bool = True
    memo: str | None = None
    privacy: str = "friends"


class AttendancePatch(BaseModel):
    """verification은 patch 대상이 아니다."""
    model_config = ConfigDict(extra="forbid")
    seat: str | None = None
    seat_private: bool | None = None
    memo: str | None = None
    privacy: str | None = None
    cheer_team: str | None = None


class TokenOut(BaseModel):
    token: str
    user_id: int
    nickname: str


class GoogleCredentialIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    credential: str = Field(min_length=10, max_length=8192)
    attempt_id: str = Field(min_length=10, max_length=128)


class PendingCompleteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pending_id: str = Field(min_length=10, max_length=128)
    nickname: str = Field(min_length=2, max_length=16)
    birthdate: str
    team_code: str
