"""KBO 공식 경기 오프라인 적재기.

입력: Codex가 정규화한 `inningmate.kbo.games.v1` JSON 스냅샷.
네트워크 호출은 하지 않는다. 원본 응답(옵션)이 주어지면 SHA256을 검증한다.

전체-또는-없음 트랜잭션, 파라미터 바인딩, 샘플/실데이터 분리를 보장한다.
동일 파일을 두 번 적재해도 중복이 생기지 않는다(멱등 업서트).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, insert, select, update
from sqlalchemy.engine import Engine

from ..db import _migrate_games_columns, db_path, engine, games, init_db, stadiums, teams

SCHEMA_VERSION = "inningmate.kbo.games.v1"

ALLOWED_STATUS = {"final", "canceled", "postponed", "scheduled"}
ALLOWED_SOURCE_TYPES = {"kbo_official"}

REQUIRED_FIELDS = (
    "id", "season", "game_type", "game_date", "doubleheader_no",
    "home_team", "away_team", "status", "stadium_id",
    "source_type", "is_sample",
)


class ImportError_(Exception):
    pass


@dataclass
class ImportReport:
    file: str
    database: str
    dry_run: bool
    schema_version: str = ""
    raw_sha256: str = ""
    raw_sha_verified: bool = False
    fetched_at: str = ""
    source_url: str = ""
    total_source_rows: int = 0
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0
    rejected: int = 0
    status_counts: dict = field(default_factory=dict)
    missing_external_ids: int = 0
    draw_games: int = 0
    stadium_counts: dict = field(default_factory=dict)
    backup_path: str | None = None
    before_counts: dict = field(default_factory=dict)
    after_counts: dict = field(default_factory=dict)
    errors: list = field(default_factory=list)
    started_at: str = ""
    completed_at: str = ""

    def to_dict(self) -> dict:
        return {k: getattr(self, k) for k in self.__dataclass_fields__}


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _validate_payload(payload: dict) -> None:
    sv = payload.get("schema_version")
    if sv != SCHEMA_VERSION:
        raise ImportError_(f"지원하지 않는 schema_version: {sv!r} (expected {SCHEMA_VERSION})")
    if not isinstance(payload.get("games"), list):
        raise ImportError_("games 배열이 없습니다.")


def _validate_game(row: Any, idx: int, team_codes: set[str], stadium_ids: set[str]) -> None:
    if not isinstance(row, dict):
        raise ImportError_(f"[row {idx}] dict 아님")
    for f in REQUIRED_FIELDS:
        if f not in row:
            raise ImportError_(f"[row {idx}] 누락 필드: {f}")
    gid = row["id"]
    if not isinstance(gid, str) or not gid or len(gid) > 48:
        raise ImportError_(f"[row {idx}] id 형식 오류: {gid!r}")
    if not isinstance(row["season"], int):
        raise ImportError_(f"[row {idx}] season 정수 아님")
    gd = row["game_date"]
    if not (isinstance(gd, str) and len(gd) == 10 and gd[4] == "-" and gd[7] == "-"):
        raise ImportError_(f"[row {idx}] game_date 형식 오류")
    if not isinstance(row["doubleheader_no"], int) or row["doubleheader_no"] < 0:
        raise ImportError_(f"[row {idx}] doubleheader_no 오류")
    if row["home_team"] not in team_codes:
        raise ImportError_(f"[row {idx}] 알 수 없는 home_team: {row['home_team']!r}")
    if row["away_team"] not in team_codes:
        raise ImportError_(f"[row {idx}] 알 수 없는 away_team: {row['away_team']!r}")
    if row["home_team"] == row["away_team"]:
        raise ImportError_(f"[row {idx}] home==away")
    if row["stadium_id"] not in stadium_ids:
        raise ImportError_(f"[row {idx}] 알 수 없는 stadium_id: {row['stadium_id']!r}")
    if row["status"] not in ALLOWED_STATUS:
        raise ImportError_(f"[row {idx}] status 비허용: {row['status']!r}")
    if row["source_type"] not in ALLOWED_SOURCE_TYPES:
        raise ImportError_(f"[row {idx}] source_type 비허용: {row['source_type']!r}")
    if bool(row["is_sample"]) is not False:
        raise ImportError_(f"[row {idx}] 공식 데이터에 is_sample=true 금지")
    for score_key in ("home_score", "away_score"):
        v = row.get(score_key)
        if v is not None and (not isinstance(v, int) or v < 0 or v > 99):
            raise ImportError_(f"[row {idx}] {score_key} 정수 범위 오류: {v!r}")
    if row["status"] == "final":
        if row.get("home_score") is None or row.get("away_score") is None:
            raise ImportError_(f"[row {idx}] final 인데 점수 누락")
    ext = row.get("external_game_id")
    if ext is not None and not (isinstance(ext, str) and 0 < len(ext) <= 32):
        raise ImportError_(f"[row {idx}] external_game_id 형식 오류")


def _load_reference(eng) -> tuple[set[str], set[str]]:
    with eng.begin() as conn:
        tcodes = {r[0] for r in conn.execute(select(teams.c.code)).all()}
        sids = {r[0] for r in conn.execute(select(stadiums.c.id)).all()}
    return tcodes, sids


def _snapshot_copy_engine(src: Path) -> tuple[Engine, Path]:
    """Read-only SQLite backup of `src` into a temp file; return engine on the copy.

    Uses sqlite3.Connection.backup so we never write to the source bytes.
    The caller is responsible for disposing the engine and unlinking the temp.
    """
    fd, tmp_name = tempfile.mkstemp(prefix="inningmate-dryrun-", suffix=".sqlite3")
    os.close(fd)
    tmp = Path(tmp_name)
    src_conn = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
    dst_conn = sqlite3.connect(tmp)
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()
    eng = create_engine(
        f"sqlite:///{tmp}", future=True,
        connect_args={"check_same_thread": False},
    )
    return eng, tmp


def _backup_sqlite(src: Path, backup_dir: Path) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest = backup_dir / f"{src.stem}.{stamp}.sqlite3"
    # sqlite 백업 API: 서버가 쓰는 중이어도 일관된 스냅샷.
    src_conn = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
    dst_conn = sqlite3.connect(dest)
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()
    return dest


def _row_values_from_game(row: dict) -> dict:
    gd = row["game_date"]
    src_orig = row.get("original_date")
    if src_orig in (None, ""):
        original_date = gd
        inferred = 1
    else:
        original_date = src_orig
        inferred = 0
    return dict(
        id=row["id"],
        season=int(row["season"]),
        game_date=gd,
        original_date=original_date,
        doubleheader_no=int(row["doubleheader_no"]),
        home_team=row["home_team"],
        away_team=row["away_team"],
        stadium_id=row["stadium_id"],
        home_score=row.get("home_score"),
        away_score=row.get("away_score"),
        status=row["status"],
        game_type=row.get("game_type", "regular"),
        source_type=row["source_type"],
        is_sample=0,
        external_game_id=row.get("external_game_id"),
        source_sha256=row.get("source_sha256"),
        source_fetched_at=row.get("source_fetched_at"),
        source_url=row.get("source_url"),
        source_note=row.get("source_note"),
        source_row=row.get("source_row"),
        scheduled_start_at=row.get("scheduled_start_at"),
        end_at=row.get("end_at"),
        original_date_inferred=inferred,
        doubleheader_inferred=1 if bool(row.get("doubleheader_inferred", False)) else 0,
    )


def _count_games(conn) -> dict:
    rows = conn.execute(select(games.c.source_type, games.c.id)).all()
    out = {"total": len(rows), "sample": 0, "official": 0}
    for st, _gid in rows:
        if st == "sample":
            out["sample"] += 1
        else:
            out["official"] += 1
    return out


def run_import(
    file: Path,
    *,
    dry_run: bool = False,
    raw: Path | None = None,
    backup_dir: Path | None = None,
) -> ImportReport:
    """Ordering is load-bearing:

    1. Parse + schema-validate the payload (no I/O against target DB).
    2. Verify raw SHA256 if provided.
    3. Resolve the target DB path WITHOUT creating it.
    4. For dry-run, snapshot the target into a temp copy via SQLite backup API
       and run migrations/queries on the copy so the target bytes stay identical.
       If the target does not exist, refuse rather than create it.
    5. For real import, back up the target BEFORE any migrations, then migrate,
       then run the all-or-nothing load.
    """
    target = db_path()
    report = ImportReport(
        file=str(file),
        database=f"sqlite:///{target}",
        dry_run=dry_run,
        started_at=_utcnow_iso(),
    )

    payload = json.loads(file.read_text(encoding="utf-8"))
    _validate_payload(payload)

    report.schema_version = payload["schema_version"]
    report.raw_sha256 = payload.get("raw_sha256", "")
    report.fetched_at = payload.get("fetched_at", "")
    report.source_url = payload.get("source_url", "")

    if raw is not None:
        if not raw.exists():
            raise ImportError_(f"raw 파일이 없습니다: {raw}")
        actual = _sha256_file(raw)
        if report.raw_sha256 and actual != report.raw_sha256:
            raise ImportError_(
                f"raw SHA256 불일치: 선언={report.raw_sha256} 실제={actual}")
        report.raw_sha_verified = True

    rows = payload["games"]
    report.total_source_rows = len(rows)

    # Duplicates / aggregates derivable from payload alone (no DB needed).
    ids = [r["id"] for r in rows if isinstance(r, dict) and isinstance(r.get("id"), str)]
    if len(ids) != len(rows):
        # Row-level validation below will raise with a precise error.
        pass
    if len(set(ids)) != len(ids):
        raise ImportError_("games.id 중복")
    ext_ids = [r.get("external_game_id") for r in rows if isinstance(r, dict) and r.get("external_game_id")]
    if len(set(ext_ids)) != len(ext_ids):
        raise ImportError_("external_game_id 중복")

    status_counts: dict = {}
    draws = 0
    missing_ext = 0
    stadium_counts: dict = {}
    for r in rows:
        if not isinstance(r, dict):
            continue
        status_counts[r.get("status")] = status_counts.get(r.get("status"), 0) + 1
        stadium_counts[r.get("stadium_id")] = stadium_counts.get(r.get("stadium_id"), 0) + 1
        if r.get("external_game_id") is None:
            missing_ext += 1
        if (r.get("status") == "final" and r.get("home_score") is not None
                and r.get("home_score") == r.get("away_score")):
            draws += 1
    report.status_counts = status_counts
    report.stadium_counts = stadium_counts
    report.draw_games = draws
    report.missing_external_ids = missing_ext

    # Acquire an engine. For dry-run, work on a snapshot copy so the real
    # target file bytes stay identical (hash-verifiable).
    tmp_path: Path | None = None
    tmp_eng: Engine | None = None
    try:
        if dry_run:
            if not target.exists():
                raise ImportError_(
                    f"dry-run 대상 DB가 없습니다: {target} — dry-run은 파일을 생성하지 않습니다."
                )
            tmp_eng, tmp_path = _snapshot_copy_engine(target)
            _migrate_games_columns(tmp_eng)
            eng = tmp_eng
        else:
            # Real import: back up the existing target BEFORE migrations.
            if backup_dir is not None and target.exists():
                try:
                    report.backup_path = str(_backup_sqlite(target, backup_dir))
                except Exception as e:
                    raise ImportError_(f"백업 실패: {e}")
            init_db()
            eng = engine()

        team_codes, stadium_ids = _load_reference(eng)
        if not team_codes or not stadium_ids:
            raise ImportError_("teams/stadiums 레퍼런스가 비었습니다. 먼저 seed를 실행하세요.")

        for idx, row in enumerate(rows, start=1):
            _validate_game(row, idx, team_codes, stadium_ids)

        with eng.begin() as conn:
            report.before_counts = _count_games(conn)
            existing = conn.execute(
                select(games.c.id, games.c.source_type).where(games.c.id.in_(ids))
            ).all()
        collisions = [gid for gid, st in existing if st == "sample"]
        if collisions:
            raise ImportError_(
                f"공식 id가 샘플 id와 충돌: {collisions[:5]}... — 접두사/네임스페이스 확인 필요"
            )

        if dry_run:
            report.after_counts = report.before_counts
            report.completed_at = _utcnow_iso()
            return report

        inserted = updated = unchanged = 0
        try:
            with eng.begin() as conn:
                existing_rows = {
                    r[0]: dict(r._mapping)
                    for r in conn.execute(select(games).where(games.c.id.in_(ids))).all()
                }
                for row in rows:
                    values = _row_values_from_game(row)
                    gid = values["id"]
                    if gid in existing_rows:
                        prev = existing_rows[gid]
                        diff = {k: v for k, v in values.items() if prev.get(k) != v}
                        if diff:
                            conn.execute(
                                update(games).where(games.c.id == gid).values(**values)
                            )
                            updated += 1
                        else:
                            unchanged += 1
                    else:
                        conn.execute(insert(games).values(**values))
                        inserted += 1
        except Exception as e:
            raise ImportError_(f"적재 트랜잭션 실패(롤백됨): {e}")

        report.inserted = inserted
        report.updated = updated
        report.unchanged = unchanged

        with eng.begin() as conn:
            report.after_counts = _count_games(conn)
        report.completed_at = _utcnow_iso()
        return report
    finally:
        if tmp_eng is not None:
            tmp_eng.dispose()
        if tmp_path is not None:
            try:
                tmp_path.unlink()
            except OSError:
                pass


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="python -m app.importers.kbo_games",
        description="KBO 공식 월간 스냅샷 오프라인 적재기",
    )
    ap.add_argument("--file", required=True, help="정규화된 games-*.json 경로")
    ap.add_argument("--database", help="SQLite 파일 경로 (기본: INNINGMATE_DB 또는 data/inningmate.sqlite3)")
    ap.add_argument("--raw", help="원본 응답 파일 경로(옵션, SHA256 검증)")
    ap.add_argument("--backup-dir", help="적재 전 백업 디렉터리", default="data/backups")
    ap.add_argument("--report", help="JSON 리포트 저장 경로")
    ap.add_argument("--dry-run", action="store_true", help="DB를 변경하지 않는다")
    args = ap.parse_args(argv)

    if args.database:
        os.environ["INNINGMATE_DB"] = args.database

    file = Path(args.file)
    raw = Path(args.raw) if args.raw else None
    backup_dir = Path(args.backup_dir) if (args.backup_dir and not args.dry_run) else None

    try:
        report = run_import(file, dry_run=args.dry_run, raw=raw, backup_dir=backup_dir)
    except ImportError_ as e:
        sys.stderr.write(f"[import 실패] {e}\n")
        return 2
    except Exception as e:  # noqa: BLE001
        sys.stderr.write(f"[예기치 못한 오류] {e!r}\n")
        return 3

    out = json.dumps(report.to_dict(), ensure_ascii=False, indent=2, default=str)
    print(out)
    if args.report:
        Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report).write_text(out, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
