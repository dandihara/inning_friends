"""Social helpers: visibility predicate, projections, cursor encoding.

Visibility (contract: docs/social-mvp-contract.md):
  - self (viewer == target user) → always allow
  - otherwise:
      * any direction block (viewer→target OR target→viewer) → deny
      * if user profile privacy == 'private' OR record privacy == 'private' → deny
      * if either == 'friends' → require mutual follow
      * else (both public) → allow only if viewer follows the author (connected)

The predicate is expressed as a SQLAlchemy Core expression so it filters at the
SQL level BEFORE LIMIT, i.e. hidden rows cannot leak via pagination counts.
"""
from __future__ import annotations

import base64
import hmac
import re
from typing import Optional

from sqlalchemy import and_, exists, literal, or_, select

from .db import attendances, blocks, follows, games, users


MIN_SEARCH_Q = 2
MAX_SEARCH_Q = 32
MIN_LIMIT = 1
MAX_LIMIT = 50
DEFAULT_LIMIT = 20

VALID_PRIVACY = {"private", "friends", "public"}
VALID_REPORT_TARGETS = {"user", "attendance"}
VALID_REPORT_REASONS = {"spam", "harassment", "privacy", "other"}
REPORT_DETAIL_MAX = 1000
NICKNAME_MAX = 32


# ---- visibility predicates --------------------------------------------------

def blocked_either_direction(viewer_id: int, other_col):
    """EXISTS clause: a block exists viewer→other or other→viewer."""
    return exists(
        select(literal(1)).where(or_(
            and_(blocks.c.blocker_id == viewer_id, blocks.c.blocked_id == other_col),
            and_(blocks.c.blocker_id == other_col, blocks.c.blocked_id == viewer_id),
        ))
    )


def follows_exists(follower_col, followee_col):
    return exists(
        select(literal(1)).where(and_(
            follows.c.follower_id == follower_col,
            follows.c.followee_id == followee_col,
        ))
    )


def mutual_follow(viewer_id: int, other_col):
    return and_(
        follows_exists(literal(viewer_id), other_col),
        follows_exists(other_col, literal(viewer_id)),
    )


def record_visibility_where(viewer_id: int):
    """WHERE clause to apply to a query joining attendances + users
    (users.c.id == attendances.c.user_id). Hides rows the viewer cannot see."""
    author = users.c.id
    not_blocked = ~blocked_either_direction(viewer_id, author)
    # 2026-12-06 사용자 결정: 연결된 사람만 본다. public은 "나를 팔로우하는
    # 사람에게 공개"이고, 연결되지 않은 사람에게는 public이라도 보이지 않는다.
    both_public_and_connected = and_(
        users.c.privacy == "public", attendances.c.privacy == "public",
        follows_exists(literal(viewer_id), author),
    )
    neither_private = and_(users.c.privacy != "private",
                           attendances.c.privacy != "private")
    return or_(
        author == viewer_id,
        and_(
            not_blocked,
            neither_private,
            or_(both_public_and_connected, mutual_follow(viewer_id, author)),
        ),
    )


def user_visibility_where(viewer_id: int):
    """Minimal-profile visibility (search / profile lookup). Per contract only
    private profiles and blocked users are hidden from others. 'friends'
    profiles are still discoverable; record-level visibility is enforced
    separately by ``record_visibility_where``."""
    author = users.c.id
    not_blocked = ~blocked_either_direction(viewer_id, author)
    return or_(
        author == viewer_id,
        and_(not_blocked, users.c.privacy != "private"),
    )


# ---- relation projection ----------------------------------------------------

def compute_relation(conn, viewer_id: int, other_id: int) -> dict:
    if viewer_id == other_id:
        return {"following": False, "follows_you": False, "is_friend": False}
    rows = conn.execute(
        select(follows.c.follower_id, follows.c.followee_id).where(or_(
            and_(follows.c.follower_id == viewer_id,
                 follows.c.followee_id == other_id),
            and_(follows.c.follower_id == other_id,
                 follows.c.followee_id == viewer_id),
        ))
    ).all()
    following = any(r[0] == viewer_id and r[1] == other_id for r in rows)
    follows_you = any(r[0] == other_id and r[1] == viewer_id for r in rows)
    return {"following": following, "follows_you": follows_you,
            "is_friend": following and follows_you}


def project_user_minimal(row, relation: dict) -> dict:
    """Minimal public projection. No birthdate/email/session/source metadata."""
    return {
        "id": int(row["id"]),
        "nickname": row["nickname"],
        "team_code": row["team_code"],
        "relation": relation,
    }


def project_feed_item(row, viewer_id: int, author_id: int) -> dict:
    is_self = (author_id == viewer_id)
    seat_private = bool(row["seat_private"])
    seat = row["seat"] if (is_self or not seat_private) else None
    from .utils import game_result_for
    result = game_result_for(
        row["cheer_team"], row["home_team"], row["away_team"],
        row["home_score"], row["away_score"], row["status"],
    )
    return {
        "id": int(row["att_id"]),
        "created_at": row["att_created_at"].isoformat() if row["att_created_at"] else None,
        "author": {
            "id": int(row["author_id"]),
            "nickname": row["author_nickname"],
            "team_code": row["author_team_code"],
        },
        "game": {
            "id": row["game_id"],
            "game_date": row["game_date"],
            "home_team": row["home_team"],
            "away_team": row["away_team"],
            "home_score": row["home_score"],
            "away_score": row["away_score"],
            "status": row["status"],
            "stadium_id": row["stadium_id"],
            "doubleheader_no": int(row["doubleheader_no"]),
        },
        "cheer_team": row["cheer_team"],
        "result": result,
        "memo": row["memo"],
        "privacy": row["privacy"],
        "seat": seat,
        "seat_private": seat_private,
        "verification": row["verification"],
    }


# ---- cursor encoding --------------------------------------------------------
# Opaque base64url strings with a short version tag. Validated on decode so a
# forged/tampered cursor cannot inject SQL or escape the owning filter.

_CURSOR_MAX_LEN = 256
_ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?$")


def _b64enc(raw: str) -> str:
    return base64.urlsafe_b64encode(raw.encode("utf-8")).rstrip(b"=").decode("ascii")


def _b64dec(cursor: str) -> Optional[str]:
    if not cursor or len(cursor) > _CURSOR_MAX_LEN:
        return None
    try:
        pad = "=" * (-len(cursor) % 4)
        return base64.urlsafe_b64decode(cursor + pad).decode("utf-8")
    except Exception:
        return None


def encode_user_cursor(user_id: int) -> str:
    return _b64enc(f"u1|{int(user_id)}")


def decode_user_cursor(cursor: Optional[str]) -> Optional[int]:
    if cursor is None or cursor == "":
        return None
    raw = _b64dec(cursor)
    if not raw or not raw.startswith("u1|"):
        return None
    tail = raw[3:]
    if not tail.isdigit() or len(tail) > 12:
        return None
    return int(tail)


def encode_feed_cursor(created_at_iso: str, att_id: int) -> str:
    return _b64enc(f"f1|{created_at_iso}|{int(att_id)}")


def decode_feed_cursor(cursor: Optional[str]) -> Optional[tuple[str, int]]:
    if cursor is None or cursor == "":
        return None
    raw = _b64dec(cursor)
    if not raw or not raw.startswith("f1|"):
        return None
    parts = raw.split("|")
    if len(parts) != 3:
        return None
    _, iso, idtxt = parts
    if not _ISO_RE.match(iso) or not idtxt.isdigit() or len(idtxt) > 12:
        return None
    return iso, int(idtxt)


# ---- search helpers ---------------------------------------------------------

_LIKE_ESCAPE = "\\"


def escape_like(q: str) -> str:
    """Escape SQL LIKE wildcards. Reject control characters implicitly by
    trimming whitespace and limiting length (caller enforces min/max)."""
    out = []
    for ch in q:
        if ch in ("\\", "%", "_"):
            out.append(_LIKE_ESCAPE + ch)
        else:
            out.append(ch)
    return "".join(out)


def clamp_limit(raw: Optional[int]) -> int:
    if raw is None:
        return DEFAULT_LIMIT
    try:
        n = int(raw)
    except (TypeError, ValueError):
        return DEFAULT_LIMIT
    if n < MIN_LIMIT:
        return MIN_LIMIT
    if n > MAX_LIMIT:
        return MAX_LIMIT
    return n


__all__ = [
    "MIN_SEARCH_Q", "MAX_SEARCH_Q", "MIN_LIMIT", "MAX_LIMIT", "DEFAULT_LIMIT",
    "VALID_PRIVACY", "VALID_REPORT_TARGETS", "VALID_REPORT_REASONS",
    "REPORT_DETAIL_MAX", "NICKNAME_MAX",
    "blocked_either_direction", "follows_exists", "mutual_follow",
    "record_visibility_where", "user_visibility_where",
    "compute_relation", "project_user_minimal", "project_feed_item",
    "encode_user_cursor", "decode_user_cursor",
    "encode_feed_cursor", "decode_feed_cursor",
    "escape_like", "clamp_limit",
]
