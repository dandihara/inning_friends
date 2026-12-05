"""Official-channel Shorts cache for the home card feed.

Source: each club's official YouTube channel Shorts playlist, read through the
public RSS feed YouTube publishes for playlists
(``/feeds/videos.xml?playlist_id=UUSH<channel id without 'UC'>``). This is a
feed endpoint, not HTML scraping, needs no API key, and returns only
YouTube-classified Shorts, so we never guess "Shorts" from duration.

Only metadata and the public thumbnail URL are stored; the app links out to
youtube.com (no embedding/downloading — docs/joint-decisions.md §5).
"""
from __future__ import annotations

import os
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from typing import Callable, Iterable, Optional

from sqlalchemy import delete, insert, select

from .db import engine, meta_kv, team_clips

# Verified 2026-12-06 against each channel's RSS title / channel search.
TEAM_CHANNELS: dict[str, str] = {
    "KIA": "UCKp8knO8a6tSI1oaLjfd9XA",   # 기아타이거즈 KIA TIGERS
    "LG": "UCL6QZZxb-HR4hCh_eFAnQWA",    # LGTWINSTV
    "두산": "UCsebzRfMhwYfjeBIxNX1brg",   # BEARS TV
    "SSG": "UCt8iRtgjVqm5rJHNl1TUojg",   # SSG랜더스
    "NC": "UC8_FRgynMX8wlGsU6Jh3zKg",    # NC 다이노스
    "롯데": "UCAZQZdSY5_YrziMPqXi-Zfw",   # Giants TV (linked from giantsclub.com)
    "삼성": "UCMWAku3a3h65QpLm63Jf2pw",   # LionsTV
    "KT": "UCvScyjGkBUx2CJDMNAi9Twg",    # kt wiz - 위즈TV
    "한화": "UCdq4Ji3772xudYRUatdzRrg",   # Eagles TV
    "키움": "UC_MA8-XEaVmvyayPzG66IKg",   # 키움히어로즈
}

FEED_URL = "https://www.youtube.com/feeds/videos.xml?playlist_id={pl}"
REFRESH_TTL = timedelta(minutes=30)
FETCH_TIMEOUT_S = 6
MAX_FEED_BYTES = 2_000_000
KEEP_PER_TEAM = 60

_VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
_NS = {
    "a": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
    "media": "http://search.yahoo.com/mrss/",
}


def fetch_enabled() -> bool:
    return os.environ.get("CLIPS_FETCH_ENABLED", "true").strip().lower() not in {
        "0", "false", "no", "off"}


def shorts_playlist_id(channel_id: str) -> str:
    assert channel_id.startswith("UC") and len(channel_id) == 24
    return "UUSH" + channel_id[2:]


def _parse_dt(raw: str) -> Optional[datetime]:
    try:
        dt = datetime.fromisoformat(raw.strip())
    except (ValueError, AttributeError):
        return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def parse_feed(xml_bytes: bytes) -> list[dict]:
    """Parse an Atom playlist feed into clip dicts. Invalid entries skipped."""
    if len(xml_bytes) > MAX_FEED_BYTES or b"<!DOCTYPE" in xml_bytes[:2048].upper():
        return []
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return []
    out = []
    for e in root.findall("a:entry", _NS):
        vid = (e.findtext("yt:videoId", default="", namespaces=_NS) or "").strip()
        title = (e.findtext("a:title", default="", namespaces=_NS) or "").strip()
        pub = _parse_dt(e.findtext("a:published", default="", namespaces=_NS) or "")
        if not _VIDEO_ID_RE.match(vid) or not title or pub is None:
            continue
        # Build the thumbnail URL ourselves from the validated id instead of
        # trusting a URL inside the feed.
        out.append({
            "video_id": vid,
            "title": title[:255],
            "published_at": pub,
            "thumbnail_url": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
        })
    return out


def _http_get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "inningmate-clips/1.0"})
    with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT_S) as r:  # noqa: S310 (fixed https host)
        return r.read(MAX_FEED_BYTES + 1)


def _meta_key(team: str) -> str:
    return f"clips:{team}"


def last_fetched(conn, team: str) -> Optional[datetime]:
    row = conn.execute(select(meta_kv.c.value).where(meta_kv.c.key == _meta_key(team))).first()
    if not row:
        return None
    try:
        return datetime.fromisoformat(row[0])
    except ValueError:
        return None


def store_clips(team: str, clips: Iterable[dict], now: Optional[datetime] = None) -> int:
    now = now or datetime.utcnow()
    channel = TEAM_CHANNELS[team]
    n = 0
    with engine().begin() as conn:
        for c in clips:
            conn.execute(delete(team_clips).where(team_clips.c.video_id == c["video_id"]))
            conn.execute(insert(team_clips).values(
                video_id=c["video_id"], team_code=team, title=c["title"],
                published_at=c["published_at"], thumbnail_url=c["thumbnail_url"],
                channel_id=channel, fetched_at=now,
            ))
            n += 1
        # Trim to the newest KEEP_PER_TEAM per team.
        old = conn.execute(
            select(team_clips.c.video_id).where(team_clips.c.team_code == team)
            .order_by(team_clips.c.published_at.desc()).offset(KEEP_PER_TEAM)
        ).scalars().all()
        if old:
            conn.execute(delete(team_clips).where(team_clips.c.video_id.in_(old)))
        conn.execute(delete(meta_kv).where(meta_kv.c.key == _meta_key(team)))
        conn.execute(insert(meta_kv).values(key=_meta_key(team), value=now.isoformat()))
    return n


def refresh_team(team: str, *, force: bool = False,
                 getter: Callable[[str], bytes] = _http_get,
                 now: Optional[datetime] = None) -> str:
    """Refresh one team's cache. Returns 'fresh'|'refreshed'|'failed'|'disabled'."""
    if team not in TEAM_CHANNELS:
        raise KeyError(team)
    now = now or datetime.utcnow()
    with engine().begin() as conn:
        last = last_fetched(conn, team)
    if not force and last is not None and now - last < REFRESH_TTL:
        return "fresh"
    if not force and not fetch_enabled():
        return "disabled"
    url = FEED_URL.format(pl=shorts_playlist_id(TEAM_CHANNELS[team]))
    try:
        clips = parse_feed(getter(url))
    except Exception:
        return "failed"
    if not clips:
        return "failed"
    store_clips(team, clips, now=now)
    return "refreshed"


def list_clips(team: Optional[str], limit: int, before: Optional[tuple[datetime, str]] = None):
    """Newest-first clips for one team, or all teams when team is None."""
    stmt = select(team_clips)
    if team:
        stmt = stmt.where(team_clips.c.team_code == team)
    if before is not None:
        pub, vid = before
        from sqlalchemy import and_, or_
        stmt = stmt.where(or_(
            team_clips.c.published_at < pub,
            and_(team_clips.c.published_at == pub, team_clips.c.video_id < vid),
        ))
    stmt = stmt.order_by(team_clips.c.published_at.desc(),
                         team_clips.c.video_id.desc()).limit(limit)
    with engine().begin() as conn:
        return conn.execute(stmt).mappings().all()
