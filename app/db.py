"""SQLite + SQLAlchemy Core 엔진. 바인딩 파라미터만 사용한다.
엔진은 매번 환경변수를 다시 읽는다 (테스트 isolation)."""
from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy import (
    CheckConstraint, Column, DateTime, Index, Integer, MetaData, String, Table,
    Text, create_engine, UniqueConstraint, inspect, text,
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
    # Cookie sessions (kind='cookie'):
    #   ``token`` = short random lookup id (NOT the credential by itself)
    #   ``secret_hash`` = SHA-256(session_secret) — the actual authenticator
    #   ``csrf_hash``   = SHA-256(csrf_token)
    # Cookie value is ``id.secret``; the server looks up by id then
    # constant-time compares SHA-256(secret) against ``secret_hash``. A DB
    # read never reveals a reusable cookie.
    # Legacy bearer rows (kind='bearer') still use ``token`` as the secret.
    # ``token_hash`` is retained as a legacy column (older unpublished cookie
    # sessions stored csrf hash there); it is NEVER used for authentication.
    Column("token_hash", String(64), nullable=True),
    Column("secret_hash", String(64), nullable=True),
    Column("csrf_hash", String(64), nullable=True),
    Column("kind", String(16), nullable=False, default="bearer"),
    Column("expires_at", DateTime, nullable=True),
    Column("revoked_at", DateTime, nullable=True),
)

user_identities = Table(
    "user_identities", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("user_id", Integer, nullable=False),
    Column("provider", String(16), nullable=False),
    Column("subject", String(255), nullable=False),
    Column("email", String(255), nullable=True),
    Column("email_verified", Integer, nullable=False, default=0),
    Column("display_name", String(255), nullable=True),
    Column("linked_at", DateTime, nullable=False),
    Column("last_login_at", DateTime, nullable=True),
    UniqueConstraint("provider", "subject", name="uq_identity_provider_subject"),
)

# Short-lived server-side challenges for in-flight social logins. Rows are
# single-use: ``used_at`` is set atomically on claim. Each row is bound to the
# browser that initiated the attempt via ``binding_hash`` (sha256 of the
# HttpOnly binding cookie value), so a different browser possessing a leaked
# pending_id+csrf cannot finalise registration.
pending_registrations = Table(
    "pending_registrations", metadata,
    Column("id", String(64), primary_key=True),
    Column("provider", String(16), nullable=False),
    Column("subject", String(255), nullable=False),
    Column("email", String(255), nullable=True),
    Column("email_verified", Integer, nullable=False, default=0),
    Column("display_name", String(255), nullable=True),
    Column("csrf_hash", String(64), nullable=False),
    Column("binding_hash", String(64), nullable=True),
    Column("created_at", DateTime, nullable=False),
    Column("expires_at", DateTime, nullable=False),
    Column("used_at", DateTime, nullable=True),
)


# Server-stored in-flight Google login attempts. A row is created BEFORE the
# browser initialises GIS; the browser proves possession via (a) a server-set
# HttpOnly ``im_attempt`` binding cookie and (b) an unpredictable CSRF header
# echoed from JSON state. The row is single-use (``used_at IS NULL`` guard on
# a conditional UPDATE) and short-lived (``expires_at``).
login_attempts = Table(
    "login_attempts", metadata,
    Column("id", String(64), primary_key=True),
    Column("nonce", String(64), nullable=False),
    Column("csrf_hash", String(64), nullable=False),
    Column("binding_hash", String(64), nullable=False),
    Column("created_at", DateTime, nullable=False),
    Column("expires_at", DateTime, nullable=False),
    Column("used_at", DateTime, nullable=True),
)

meta_kv = Table(
    "meta_kv", metadata,
    Column("key", String(32), primary_key=True),
    Column("value", String(128), nullable=False),
)


# ---- social (SNS MVP) -------------------------------------------------------
# Additive tables. Existing demo DB keeps working; init_db() creates these
# idempotently without touching existing user/attendance/game rows.

follows = Table(
    "follows", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("follower_id", Integer, nullable=False),
    Column("followee_id", Integer, nullable=False),
    Column("created_at", DateTime, nullable=False),
    UniqueConstraint("follower_id", "followee_id", name="uq_follow_pair"),
    CheckConstraint("follower_id <> followee_id", name="ck_follow_not_self"),
)
Index("ix_follows_followee", follows.c.followee_id)
Index("ix_follows_follower", follows.c.follower_id)

blocks = Table(
    "blocks", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("blocker_id", Integer, nullable=False),
    Column("blocked_id", Integer, nullable=False),
    Column("created_at", DateTime, nullable=False),
    UniqueConstraint("blocker_id", "blocked_id", name="uq_block_pair"),
    CheckConstraint("blocker_id <> blocked_id", name="ck_block_not_self"),
)
Index("ix_blocks_blocker", blocks.c.blocker_id)
Index("ix_blocks_blocked", blocks.c.blocked_id)

reports = Table(
    "reports", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("reporter_id", Integer, nullable=False),
    Column("target_type", String(16), nullable=False),
    Column("target_id", Integer, nullable=False),
    Column("reason", String(16), nullable=False),
    Column("detail", Text, nullable=True),
    Column("status", String(16), nullable=False, default="received"),
    Column("created_at", DateTime, nullable=False),
)
Index("ix_reports_reporter", reports.c.reporter_id)
Index("ix_reports_target", reports.c.target_type, reports.c.target_id)


# ---- 1차 배포: 공식 채널 쇼츠 캐시 / 결승타 -------------------------------------
# Additive tables, created idempotently by init_db().

# Public Shorts-playlist RSS entries of each club's official YouTube channel.
# Only metadata + external link; no video/image bytes are stored.
team_clips = Table(
    "team_clips", metadata,
    Column("video_id", String(16), primary_key=True),
    Column("team_code", String(8), nullable=False),
    Column("title", String(255), nullable=False),
    Column("published_at", DateTime, nullable=False),
    Column("thumbnail_url", String(255), nullable=True),
    Column("channel_id", String(32), nullable=False),
    Column("fetched_at", DateTime, nullable=False),
)
Index("ix_team_clips_team_pub", team_clips.c.team_code, team_clips.c.published_at)
Index("ix_team_clips_pub", team_clips.c.published_at)

# Per-game player lines used by "내 승리의 주역" (승리투수/세이브/홈런/안타).
# Filled from reviewed box-score data; sample rows exist only for demo games.
game_player_stats = Table(
    "game_player_stats", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("game_id", String(48), nullable=False),
    Column("team_code", String(8), nullable=False),
    Column("player_name", String(32), nullable=False),
    Column("player_id", String(16), nullable=True),
    Column("hits", Integer, nullable=False, default=0),
    Column("home_runs", Integer, nullable=False, default=0),
    Column("win_pitcher", Integer, nullable=False, default=0),
    Column("save", Integer, nullable=False, default=0),
    Column("source_type", String(16), nullable=False, default="sample"),
    UniqueConstraint("game_id", "team_code", "player_name", name="uq_game_player"),
)
Index("ix_game_player_stats_game", game_player_stats.c.game_id)

# One row per game: the player credited with the game-winning RBI (결승타)
# for the winning team. Filled by scripts/import_winning_hits.py from a
# reviewed CSV; sample rows exist only for is_sample demo games.
game_winning_hits = Table(
    "game_winning_hits", metadata,
    Column("game_id", String(48), primary_key=True),
    Column("team_code", String(8), nullable=False),
    Column("player_name", String(32), nullable=False),
    Column("player_id", String(16), nullable=True),
    Column("source_type", String(16), nullable=False, default="sample"),
    Column("source_url", String(255), nullable=True),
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


_SESSIONS_ADDED_COLUMNS = [
    ("token_hash", "VARCHAR(64)"),
    ("secret_hash", "VARCHAR(64)"),
    ("csrf_hash", "VARCHAR(64)"),
    ("kind", "VARCHAR(16) NOT NULL DEFAULT 'bearer'"),
    ("expires_at", "DATETIME"),
    ("revoked_at", "DATETIME"),
]

_PENDING_ADDED_COLUMNS = [
    ("binding_hash", "VARCHAR(64)"),
]


def _migrate_sessions_columns(eng: Engine) -> None:
    insp = inspect(eng)
    if "sessions" not in insp.get_table_names():
        return
    existing = {c["name"] for c in insp.get_columns("sessions")}
    with eng.begin() as conn:
        for name, ddl in _SESSIONS_ADDED_COLUMNS:
            if name not in existing:
                conn.execute(text(f"ALTER TABLE sessions ADD COLUMN {name} {ddl}"))
        conn.execute(text(
            "CREATE INDEX IF NOT EXISTS ix_sessions_token_hash "
            "ON sessions(token_hash) WHERE token_hash IS NOT NULL"
        ))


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


def _migrate_pending_columns(eng: Engine) -> None:
    insp = inspect(eng)
    if "pending_registrations" not in insp.get_table_names():
        return
    existing = {c["name"] for c in insp.get_columns("pending_registrations")}
    with eng.begin() as conn:
        for name, ddl in _PENDING_ADDED_COLUMNS:
            if name not in existing:
                conn.execute(text(f"ALTER TABLE pending_registrations ADD COLUMN {name} {ddl}"))


def _invalidate_legacy_cookie_sessions(eng: Engine) -> None:
    """Older unpublished cookie-session rows stored only a csrf hash in
    token_hash and the cookie value as ``token`` (effectively a plaintext
    credential). Those rows are not reusable under the new scheme (secret_hash
    is NULL) but we also mark them revoked so a DB dump of legacy rows can
    never be replayed if the auth code ever tolerates NULL secret_hash."""
    insp = inspect(eng)
    if "sessions" not in insp.get_table_names():
        return
    cols = {c["name"] for c in insp.get_columns("sessions")}
    if "secret_hash" not in cols or "revoked_at" not in cols:
        return
    with eng.begin() as conn:
        conn.execute(text(
            "UPDATE sessions SET revoked_at = CURRENT_TIMESTAMP "
            "WHERE kind='cookie' AND secret_hash IS NULL AND revoked_at IS NULL"
        ))


def init_db() -> None:
    eng = engine()
    metadata.create_all(eng)
    _migrate_games_columns(eng)
    _migrate_sessions_columns(eng)
    _migrate_pending_columns(eng)
    _invalidate_legacy_cookie_sessions(eng)


def reset_db() -> None:
    metadata.drop_all(engine())
    metadata.create_all(engine())
