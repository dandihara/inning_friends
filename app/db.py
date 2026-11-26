"""SQLite + SQLAlchemy Core 엔진. 바인딩 파라미터만 사용한다.
엔진은 매번 환경변수를 다시 읽는다 (테스트 isolation)."""
from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy import (
    Column, DateTime, Index, Integer, MetaData, String, Table, Text, create_engine,
    UniqueConstraint, inspect, text,
)
from sqlalchemy.engine import Engine

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATA = ROOT / "data"
DEFAULT_DATA.mkdir(exist_ok=True)

metadata = MetaData()

users = Table(
    "users", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("nickname", String(32), nullable=False, unique=True),
    Column("birthdate", String(10), nullable=False),
    Column("team_code", String(8), nullable=False),
    Column("privacy", String(16), nullable=False, default="friends"),
    Column("created_at", DateTime, nullable=False),
)

teams = Table(
    "teams", metadata,
    Column("code", String(8), primary_key=True),
    Column("name_ko", String(32), nullable=False),
    Column("color_hex", String(8), nullable=False),
    Column("stadium_id", String(16), nullable=False),
)

stadiums = Table(
    "stadiums", metadata,
    Column("id", String(16), primary_key=True),
    Column("name_ko", String(40), nullable=False),
    Column("city", String(16), nullable=False),
)

games = Table(
    "games", metadata,
    Column("id", String(48), primary_key=True),
    Column("season", Integer, nullable=False),
    Column("game_date", String(10), nullable=False),
    Column("original_date", String(10), nullable=False),
    Column("doubleheader_no", Integer, nullable=False, default=0),
    Column("home_team", String(8), nullable=False),
    Column("away_team", String(8), nullable=False),
    Column("stadium_id", String(16), nullable=False),
    Column("home_score", Integer, nullable=True),
    Column("away_score", Integer, nullable=True),
    Column("status", String(16), nullable=False),
    Column("game_type", String(16), nullable=False, default="regular"),
    # Provenance / source separation. Existing seed rows default to sample.
    Column("source_type", String(16), nullable=False, default="sample"),
    Column("is_sample", Integer, nullable=False, default=1),
    Column("external_game_id", String(32), nullable=True),
    Column("source_sha256", String(64), nullable=True),
    Column("source_fetched_at", String(40), nullable=True),
    Column("source_url", String(255), nullable=True),
    Column("source_note", String(255), nullable=True),
    Column("source_row", Integer, nullable=True),
    Column("scheduled_start_at", String(40), nullable=True),
    Column("end_at", String(40), nullable=True),
    # When the official response has no original scheduled date, we fall back to
    # game_date and mark it inferred; API must not surface a fallback as a
    # confirmed original date.
    Column("original_date_inferred", Integer, nullable=False, default=0),
    Column("doubleheader_inferred", Integer, nullable=False, default=0),
)

# external_game_id must be unique when present (no source-id collisions).
Index("ix_games_external_id", games.c.external_game_id, unique=True,
      sqlite_where=text("external_game_id IS NOT NULL"))
Index("ix_games_source_type", games.c.source_type)

attendances = Table(
    "attendances", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("user_id", Integer, nullable=False),
    Column("game_id", String(24), nullable=False),
    Column("cheer_team", String(8), nullable=False),
    Column("seat", String(64), nullable=True),
    Column("seat_private", Integer, nullable=False, default=1),
    Column("memo", Text, nullable=True),
    Column("privacy", String(16), nullable=False, default="friends"),
    Column("verification", String(16), nullable=False, default="none"),
    Column("created_at", DateTime, nullable=False),
    UniqueConstraint("user_id", "game_id", name="uq_user_game"),
)

sessions = Table(
    "sessions", metadata,
    Column("token", String(64), primary_key=True),
    Column("user_id", Integer, nullable=False),
    Column("created_at", DateTime, nullable=False),
)

meta_kv = Table(
    "meta_kv", metadata,
    Column("key", String(32), primary_key=True),
    Column("value", String(128), nullable=False),
)


_engine: Engine | None = None
_engine_path: str | None = None


def db_path() -> Path:
    return Path(os.environ.get("INNINGMATE_DB", DEFAULT_DATA / "inningmate.sqlite3"))


def engine() -> Engine:
    global _engine, _engine_path
    target = str(db_path())
    if _engine is None or _engine_path != target:
        if _engine is not None:
            _engine.dispose()
        _engine = create_engine(
            f"sqlite:///{target}", future=True,
            connect_args={"check_same_thread": False},
        )
        _engine_path = target
    return _engine


_GAMES_ADDED_COLUMNS = [
    ("source_type", "VARCHAR(16) NOT NULL DEFAULT 'sample'"),
    ("is_sample", "INTEGER NOT NULL DEFAULT 1"),
    ("external_game_id", "VARCHAR(32)"),
    ("source_sha256", "VARCHAR(64)"),
    ("source_fetched_at", "VARCHAR(40)"),
    ("source_url", "VARCHAR(255)"),
    ("source_note", "VARCHAR(255)"),
    ("source_row", "INTEGER"),
    ("scheduled_start_at", "VARCHAR(40)"),
    ("end_at", "VARCHAR(40)"),
    ("original_date_inferred", "INTEGER NOT NULL DEFAULT 0"),
    ("doubleheader_inferred", "INTEGER NOT NULL DEFAULT 0"),
]


def _migrate_games_columns(eng: Engine) -> None:
    """Idempotent ADD COLUMN for provenance fields on existing games tables."""
    insp = inspect(eng)
    if "games" not in insp.get_table_names():
        return
    existing = {c["name"] for c in insp.get_columns("games")}
    with eng.begin() as conn:
        for name, ddl in _GAMES_ADDED_COLUMNS:
            if name not in existing:
                conn.execute(text(f"ALTER TABLE games ADD COLUMN {name} {ddl}"))
        # Create partial unique index (idempotent).
        conn.execute(text(
            "CREATE UNIQUE INDEX IF NOT EXISTS ix_games_external_id "
            "ON games(external_game_id) WHERE external_game_id IS NOT NULL"
        ))
        conn.execute(text(
            "CREATE INDEX IF NOT EXISTS ix_games_source_type ON games(source_type)"
        ))


def init_db() -> None:
    eng = engine()
    metadata.create_all(eng)
    _migrate_games_columns(eng)


def reset_db() -> None:
    metadata.drop_all(engine())
    metadata.create_all(engine())
