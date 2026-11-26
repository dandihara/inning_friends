"""Normalize the captured KBO monthly response offline; never makes network requests.

Collection and source review: Codex. Database import is delegated to Claude.
Keep raw cells/provenance and reject unrecognized formats instead of inventing scores.
"""
from __future__ import annotations

import csv
import hashlib
import html
import json
import re
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "data-import" / "kbo"
RAW = BASE / "raw" / "schedule-2026-09.json"
OUT = BASE / "normalized"
TEAM_CODES = {
    "LG": ("LG", "LG"), "두산": ("OB", "두산"), "KIA": ("HT", "KIA"),
    "SSG": ("SK", "SSG"), "삼성": ("SS", "삼성"), "NC": ("NC", "NC"),
    "KT": ("KT", "KT"), "롯데": ("LT", "롯데"), "한화": ("HH", "한화"),
    "키움": ("WO", "키움"),
}
STADIUMS = {
    "잠실": ("SJM", "서울 잠실야구장"), "대구": ("DGS", "대구 삼성라이온즈파크"),
    "수원": ("SWK", "수원 케이티위즈파크"), "창원": ("CWM", "창원 NC파크"),
    "고척": ("GGC", "고척 스카이돔"), "사직": ("BSS", "부산 사직야구장"),
    "문학": ("ICM", "인천 SSG랜더스필드"), "광주": ("GWJ", "광주-기아 챔피언스필드"),
    "대전": ("DJH", "대전 한화생명 볼파크"),
    "포항": ("PHG", "포항야구장"),
}
SOURCE = "https://www.koreabaseball.com/ws/Schedule.asmx/GetScheduleList"
PAGE = "https://www.koreabaseball.com/Schedule/Schedule.aspx?year=2026&month=09"


def text(value: str | None) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", value or "")).strip()


def normalize(raw: Path = RAW, label: str = "2026-09", game_type: str = "regular", month: int | None = 9) -> dict:
    raw_bytes = raw.read_bytes()
    raw_hash = hashlib.sha256(raw_bytes).hexdigest()
    fetched_at = datetime.fromtimestamp(raw.stat().st_mtime, timezone.utc).isoformat()
    payload = json.loads(raw_bytes)
    source_page = PAGE if month else "https://www.koreabaseball.com/Schedule/Schedule.aspx?year=2026"
    records, rejected, non_games = [], [], []
    day = None
    for index, raw_row in enumerate(payload["rows"], start=1):
        cells = raw_row["row"]
        try:
            for cell in cells:
                if cell.get("Class") == "day":
                    match = re.fullmatch(r"(\d{2})\.(\d{2})\(([월화수목금토일])\)", text(cell["Text"]))
                    if not match:
                        raise ValueError("unknown date cell")
                    day = date(2026, int(match[1]), int(match[2]))
                    if "월화수목금토일"[day.weekday()] != match[3]:
                        raise ValueError("weekday mismatch")
            if day is None or (month is not None and day.month != month):
                raise ValueError("missing or wrong month date")
            if text(cells[-1]["Text"]) == "이동일":
                non_games.append({"source_row": index, "game_date": day.isoformat(), "kind": "travel_day"})
                continue
            play = next(c["Text"] for c in cells if c.get("Class") == "play")
            spans = [text(v) for v in re.findall(r"<span\b[^>]*>(.*?)</span>", play, re.S)]
            if len(spans) not in (3, 5):
                raise ValueError("unknown matchup cell")
            away, home = spans[0], spans[-1]
            away_source, away_code = TEAM_CODES[away]
            home_source, home_code = TEAM_CODES[home]
            if away_code == home_code:
                raise ValueError("same team matchup")
            note = text(cells[-1]["Text"])
            venue = text(cells[-2]["Text"])
            stadium_id, stadium_name = STADIUMS[venue]
            start_time = text(next(c["Text"] for c in cells if c.get("Class") == "time"))
            if not re.fullmatch(r"\d{2}:\d{2}", start_time):
                raise ValueError("unknown start time")
            scheduled_start = datetime.fromisoformat(f"{day.isoformat()}T{start_time}:00+09:00")
            links = re.findall(r"href=['\"]([^'\"]+)", " ".join(c.get("Text") or "" for c in cells))
            # Bare '&section' in the source is not '&sect;' (the section-sign entity).
            # Decode only escaped query separators, preserving literal parameter names.
            ids = {parse_qs(urlparse(link.replace("&amp;", "&")).query).get("gameId", [None])[0] for link in links}
            ids.discard(None)
            if len(ids) > 1:
                raise ValueError("conflicting source IDs")
            external_id = next(iter(ids), None)
            dh = 0
            if external_id:
                match = re.fullmatch(r"(\d{8})([A-Z]{2})([A-Z]{2})([012])", external_id)
                if not match or match[1] != day.strftime("%Y%m%d") or (match[2], match[3]) != (away_source, home_source):
                    raise ValueError("source ID/date/team mismatch")
                dh = int(match[4])
            score_away = score_home = None
            if len(spans) == 5:
                if spans[2].lower() != "vs":
                    raise ValueError("unknown score layout")
                score_away, score_home = int(spans[1]), int(spans[3])
                if min(score_away, score_home) < 0 or max(score_away, score_home) > 100:
                    raise ValueError("implausible score")
            if "취소" in note or note == "그라운드사정":
                status = "canceled"
                if score_away is not None:
                    raise ValueError("canceled game with scores")
            elif external_id and any("section=REVIEW" in link for link in links) and score_away is not None:
                status = "final"
            else:
                raise ValueError("unknown game status; needs review")
            generated_id = day.strftime("%Y%m%d") + away_source + home_source + str(dh)
            records.append({
                "id": "official:" + (external_id or generated_id),
                "season": 2026, "game_type": game_type, "game_date": day.isoformat(),
                "original_date": None, "scheduled_start_at": scheduled_start.isoformat(), "end_at": None,
                "doubleheader_no": dh, "doubleheader_inferred": external_id is None,
                "home_team": home_code, "away_team": away_code,
                "home_score": score_home, "away_score": score_away, "status": status,
                "stadium_id": stadium_id, "stadium_name": stadium_name,
                "source_type": "kbo_official", "is_sample": False,
                "external_game_id": external_id, "source_away_code": away_source,
                "source_home_code": home_source, "source_stadium_text": venue,
                "source_note": note, "source_row": index,
                "source_url": SOURCE, "source_page_url": source_page,
                "source_fetched_at": fetched_at, "source_sha256": raw_hash,
            })
        except (ValueError, KeyError, StopIteration, TypeError) as exc:
            rejected.append({"source_row": index, "error": str(exc), "raw_row": raw_row})
    ids = [r["id"] for r in records]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate local game key")
    final = [r for r in records if r["status"] == "final"]
    ties = sum(r["home_score"] == r["away_score"] for r in final)
    report = {
        "source_rows": len(payload["rows"]), "normalized_rows": len(records), "rejected_rows": len(rejected),
        "non_game_rows": len(non_games), "game_type": game_type,
        "status_counts": dict(Counter(r["status"] for r in records)), "draw_games": ties,
        "doubleheader_games_with_source_id": sum(r["doubleheader_no"] > 0 for r in records),
        "missing_external_game_id": sum(r["external_game_id"] is None for r in records),
        "date_min": min(r["game_date"] for r in records), "date_max": max(r["game_date"] for r in records),
        "stadiums": dict(Counter(r["stadium_id"] for r in records)),
        "unique_keys": len(set(ids)), "all_scores_valid": True, "all_weekdays_checked": True,
        "all_source_ids_checked_against_date_and_teams": True,
        "raw_sha256": raw_hash,
        "limits": [
            f"Captured scope={label}; no box scores or player records.",
            "Canceled rows without source IDs have inferred local keys/DH=0, not original IDs.",
            "Original scheduled date and game end time are unknown; never fabricated.",
            "KBO robots.txt and terms restrict collection; scope is a user-requested one-time snapshot, not permission for ongoing collection.",
            "Source authenticity is based on fetched official host; no independent score cross-check.",
            "No commercial reuse or bulk collection permission has been established.",
        ],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    envelope = {
        "schema_version": "inningmate.kbo.games.v1", "collection_owner": "Codex",
        "source_url": SOURCE, "source_page_url": source_page,
        "request": {"leId": "1", "srIdList": "0,9,6" if game_type == "regular" else "3,4,5,7", "seasonId": "2026", "gameMonth": f"{month:02d}" if month else "", "teamId": ""},
        "fetched_at": fetched_at, "raw_sha256": raw_hash, "games": records, "quality": report,
    }
    (OUT / f"games-{label}.json").write_text(json.dumps(envelope, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / f"quality-{label}.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / f"rejected-{label}.json").write_text(json.dumps(rejected, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / f"non-games-{label}.json").write_text(json.dumps(non_games, ensure_ascii=False, indent=2), encoding="utf-8")
    with (OUT / f"games-{label}.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if rejected:
        raise SystemExit("Rejected rows present; do not import without review.")
    return envelope


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--annual", action="store_true")
    args = parser.parse_args()
    if args.annual:
        normalize(BASE / "raw/schedule-2026-regular-annual.json", "2026-regular-annual", "regular", None)
        normalize(BASE / "raw/schedule-2026-postseason-annual.json", "2026-postseason-annual", "postseason", None)
    else:
        normalize()
