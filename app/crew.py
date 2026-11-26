"""Crew (F1-09) domain: tables, constants, atomic SQL guards.

Contract: docs/crew-contract.md.

Design notes
------------
* Tables are registered on the shared ``app.db.metadata`` so ``init_db`` /
  ``reset_db`` create them additively (existing user/attendance/game rows are
  never touched). Importing this module is enough; ``app.main`` imports the
  router which imports this module.
* Membership rules that must hold under concurrency are enforced with a single
  conditional ``INSERT ... SELECT ... WHERE`` statement. SQLite serialises
  writers, so the guard and the write observe the same state:
    - crew not dissolved
    - crew size < MAX_MEMBERS
    - joining user is in < MAX_CREWS_PER_USER crews
    - inviter is still a member and still a mutual friend of the invitee
    - no block (either direction) between invitee and ANY current member
* Visibility of member records (rankings / calendar) reuses the single social
  policy ``app.social.record_visibility_where`` — crew membership never widens
  what a viewer may see. Rankings are therefore computed per viewer.
"""
from __future__ import annotations

import unicodedata

from sqlalchemy import (
    CheckConstraint, Column, DateTime, Index, Integer, String, Table,
    UniqueConstraint, text,
)

from .db import metadata


MIN_ACTIVE_MEMBERS = 3      # proposal F1-09: 3~20명. Below 3 → status "forming".
MAX_MEMBERS = 20
MAX_CREWS_PER_USER = 10     # product guard (not in proposal; see contract)
MAX_PENDING_INVITES_PER_CREW = 20
NAME_MIN = 2
NAME_MAX = 20
WINRATE_MIN_GAMES = 10      # proposal F1-08: 승률 랭킹은 10경기 이상만
CREW_SEASON = 2026

ROLE_OWNER = "owner"
ROLE_MEMBER = "member"
INVITE_PENDING = "pending"
INVITE_ACCEPTED = "accepted"
INVITE_DECLINED = "declined"
INVITE_CANCELED = "canceled"
VALID_METRICS = {"count", "winrate", "stadiums"}


crews = Table(
    "crews", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("name", String(40), nullable=False),
    Column("owner_id", Integer, nullable=False),
    Column("created_at", DateTime, nullable=False),
    Column("dissolved_at", DateTime, nullable=True),
)
Index("ix_crews_owner", crews.c.owner_id)

crew_members = Table(
    "crew_members", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("crew_id", Integer, nullable=False),
    Column("user_id", Integer, nullable=False),
    Column("role", String(16), nullable=False),
    Column("joined_at", DateTime, nullable=False),
    UniqueConstraint("crew_id", "user_id", name="uq_crew_member"),
    CheckConstraint("role IN ('owner','member')", name="ck_crew_role"),
)
Index("ix_crew_members_user", crew_members.c.user_id)

crew_invites = Table(
    "crew_invites", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("crew_id", Integer, nullable=False),
    Column("inviter_id", Integer, nullable=False),
    Column("invitee_id", Integer, nullable=False),
    Column("status", String(16), nullable=False),
    Column("created_at", DateTime, nullable=False),
    Column("responded_at", DateTime, nullable=True),
    CheckConstraint("inviter_id <> invitee_id", name="ck_crew_invite_not_self"),
    CheckConstraint(
        "status IN ('pending','accepted','declined','canceled')",
        name="ck_crew_invite_status"),
)
# At most one PENDING invite per (crew, invitee) — duplicate invites are
# idempotent. Historical rows (declined/canceled/accepted) are kept.
Index("ux_crew_invite_pending", crew_invites.c.crew_id, crew_invites.c.invitee_id,
      unique=True, sqlite_where=text("status = 'pending'"))
Index("ix_crew_invites_invitee", crew_invites.c.invitee_id, crew_invites.c.status)


# ---- validation -------------------------------------------------------------

def normalize_crew_name(raw: str) -> str | None:
    """NFC-normalise, collapse whitespace, reject control/format characters.
    Returns None when invalid."""
    if not isinstance(raw, str):
        return None
    name = unicodedata.normalize("NFC", raw)
    if any(unicodedata.category(ch) in {"Cc", "Cf", "Cs", "Co"} for ch in name):
        return None
    name = " ".join(name.split())
    if not (NAME_MIN <= len(name) <= NAME_MAX):
        return None
    return name


def crew_status(member_count: int) -> str:
    return "active" if member_count >= MIN_ACTIVE_MEMBERS else "forming"


# ---- atomic SQL --------------------------------------------------------------

# Block between :u and any CURRENT member of :c (either direction).
_BLOCK_WITH_ANY_MEMBER = (
    "EXISTS (SELECT 1 FROM blocks b JOIN crew_members m ON m.crew_id = :c "
    " WHERE (b.blocker_id = :u AND b.blocked_id = m.user_id) "
    "    OR (b.blocker_id = m.user_id AND b.blocked_id = :u))"
)
_MUTUAL = (
    "EXISTS (SELECT 1 FROM follows f1 WHERE f1.follower_id = :i AND f1.followee_id = :u) "
    "AND EXISTS (SELECT 1 FROM follows f2 WHERE f2.follower_id = :u AND f2.followee_id = :i)"
)

# Join via accepted invite. Parameters: c (crew), u (joining user),
# i (inviter), t (now), max_members, max_crews.
SQL_JOIN_VIA_INVITE = text(
    "INSERT INTO crew_members (crew_id, user_id, role, joined_at) "
    "SELECT :c, :u, 'member', :t "
    "WHERE EXISTS (SELECT 1 FROM crews WHERE id = :c AND dissolved_at IS NULL) "
    "  AND (SELECT COUNT(*) FROM crew_members WHERE crew_id = :c) < :max_members "
    "  AND (SELECT COUNT(*) FROM crew_members WHERE user_id = :u) < :max_crews "
    "  AND NOT EXISTS (SELECT 1 FROM crew_members WHERE crew_id = :c AND user_id = :u) "
    "  AND EXISTS (SELECT 1 FROM crew_members WHERE crew_id = :c AND user_id = :i) "
    f"  AND {_MUTUAL} "
    f"  AND NOT {_BLOCK_WITH_ANY_MEMBER}"
)

# Pending invite creation guard (inviter :i invites :u into :c).
SQL_CREATE_INVITE = text(
    "INSERT OR IGNORE INTO crew_invites "
    "(crew_id, inviter_id, invitee_id, status, created_at) "
    "SELECT :c, :i, :u, 'pending', :t "
    "WHERE EXISTS (SELECT 1 FROM crews WHERE id = :c AND dissolved_at IS NULL) "
    "  AND EXISTS (SELECT 1 FROM crew_members WHERE crew_id = :c AND user_id = :i) "
    "  AND NOT EXISTS (SELECT 1 FROM crew_members WHERE crew_id = :c AND user_id = :u) "
    "  AND (SELECT COUNT(*) FROM crew_invites WHERE crew_id = :c AND status = 'pending') "
    "      < :max_pending "
    f"  AND {_MUTUAL} "
    f"  AND NOT {_BLOCK_WITH_ANY_MEMBER}"
)


__all__ = [
    "MIN_ACTIVE_MEMBERS", "MAX_MEMBERS", "MAX_CREWS_PER_USER",
    "MAX_PENDING_INVITES_PER_CREW", "NAME_MIN", "NAME_MAX",
    "WINRATE_MIN_GAMES", "CREW_SEASON", "ROLE_OWNER", "ROLE_MEMBER",
    "INVITE_PENDING", "INVITE_ACCEPTED", "INVITE_DECLINED", "INVITE_CANCELED",
    "VALID_METRICS", "crews", "crew_members", "crew_invites",
    "normalize_crew_name", "crew_status",
    "SQL_JOIN_VIA_INVITE", "SQL_CREATE_INVITE",
]
