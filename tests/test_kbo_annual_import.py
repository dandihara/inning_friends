"""2026 연간(정규+포스트) KBO 스냅샷 적재기 테스트.

Codex가 수집한 `inningmate.kbo.games.v1` 연간 스냅샷 두 개(regular/postseason)를
임시 DB에 적재해 월간 파일럿이 아닌 전체 시즌 커버리지를 보장한다.

- 네트워크 호출 금지. 네임스페이스 분리된 임시 SQLite만 사용.
- 각 테스트는 기존 샘플(문득야구) 데이터를 보존해야 한다.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import attendances, engine, games
from app.importers.kbo_games import run_import
from app.main import app
from app.seed import seed_all

ROOT = Path(__file__).resolve().parent.parent
NORM = ROOT / "data-import" / "kbo" / "normalized"
RAW = ROOT / "data-import" / "kbo" / "raw"

REG = NORM / "games-2026-regular-annual.json"
POST = NORM / "games-2026-postseason-annual.json"
REG_RAW = RAW / "schedule-2026-regular-annual.json"
POST_RAW = RAW / "schedule-2026-postseason-annual.json"

# 공식 연간 스냅샷은 공개 저장소에 포함하지 않는다(KBO 재사용 권한 미확정).
# 로컬에 파일이 없으면 통합 테스트는 건너뛴다. 재현하려면 docs/WORKLOG.md 참고.
pytestmark = pytest.mark.skipif(
    not (REG.exists() and POST.exists() and REG_RAW.exists() and POST_RAW.exists()),
    reason="연간 KBO 스냅샷(raw/normalized) 미존재 — 로컬 적재 후 재실행",
)


@pytest.fixture
def seeded():
    seed_all(reset=False)


def _load_count(file: Path) -> int:
    return len(json.loads(file.read_text(encoding="utf-8"))["games"])


def test_regular_annual_shape():
    data = json.loads(REG.read_text(encoding="utf-8"))
    games_ = data["games"]
    assert len(games_) == 793
    status = {}
    for g in games_:
        status[g["status"]] = status.get(g["status"], 0) + 1
    assert status == {"final": 720, "canceled": 73}
    # 73 취소는 공식 id 없음, 로컬 키 + inferred 플래그
    canceled = [g for g in games_ if g["status"] == "canceled"]
    assert all(g["external_game_id"] is None for g in canceled)
    assert all(g.get("doubleheader_inferred") is True for g in canceled)
    # 10개 구단 × 144경기(정규 final)
    per_team = {}
    for g in games_:
        if g["status"] != "final":
            continue
        for key in ("home_team", "away_team"):
            per_team[g[key]] = per_team.get(g[key], 0) + 1
    assert len(per_team) == 10
    assert all(v == 144 for v in per_team.values())


def test_postseason_annual_shape():
    data = json.loads(POST.read_text(encoding="utf-8"))
    g = data["games"]
    # travel-day 비경기 11행은 정규화 단계에서 제외됐어야 한다
    assert len(g) == 14
    assert all(row["status"] == "final" for row in g)
    assert all(row["game_type"] == "postseason" for row in g)


def test_regular_dry_run_no_changes(seeded):
    with engine().begin() as conn:
        before = conn.execute(select(games)).all()
    report = run_import(REG, dry_run=True)
    assert report.total_source_rows == 793
    assert report.status_counts == {"final": 720, "canceled": 73}
    assert report.inserted == 0 and report.updated == 0
    with engine().begin() as conn:
        after = conn.execute(select(games)).all()
    assert len(before) == len(after)


def test_postseason_dry_run_no_changes(seeded):
    report = run_import(POST, dry_run=True)
    assert report.total_source_rows == 14
    assert report.status_counts == {"final": 14}
    assert report.inserted == 0 and report.updated == 0


def test_import_both_annual_files_matches_807_official(seeded):
    with engine().begin() as conn:
        att_before = conn.execute(select(attendances)).all()
        sample_before = conn.execute(select(games).where(games.c.source_type == "sample")).all()

    r1 = run_import(REG, dry_run=False)
    r2 = run_import(POST, dry_run=False)
    assert r1.inserted + r1.updated == 793
    assert r2.inserted + r2.updated == 14

    with engine().begin() as conn:
        official = conn.execute(select(games).where(games.c.source_type == "kbo_official")).all()
        sample_after = conn.execute(select(games).where(games.c.source_type == "sample")).all()
        att_after = conn.execute(select(attendances)).all()
        final_official = conn.execute(select(games).where(
            games.c.source_type == "kbo_official").where(games.c.status == "final")).all()
        canceled_official = conn.execute(select(games).where(
            games.c.source_type == "kbo_official").where(games.c.status == "canceled")).all()
        postseason = conn.execute(select(games).where(
            games.c.source_type == "kbo_official").where(games.c.game_type == "postseason")).all()
        regular = conn.execute(select(games).where(
            games.c.source_type == "kbo_official").where(games.c.game_type == "regular")).all()

    assert len(official) == 807
    assert len(final_official) == 734  # 720 regular + 14 postseason
    assert len(canceled_official) == 73
    assert len(postseason) == 14
    assert len(regular) == 793

    # 샘플/attendance 보존
    assert len(sample_before) == len(sample_after)
    assert len(att_before) == len(att_after)


def test_annual_import_is_idempotent(seeded):
    run_import(REG, dry_run=False)
    run_import(POST, dry_run=False)
    r1 = run_import(REG, dry_run=False)
    r2 = run_import(POST, dry_run=False)
    assert r1.inserted == 0 and r1.updated == 0
    assert r1.unchanged == 793
    assert r2.inserted == 0 and r2.updated == 0
    assert r2.unchanged == 14


def test_september_subset_upserts_without_duplicates(seeded):
    """9월 파일럿(108) → 연간(793) 재적재해도 물리 경기가 중복되지 않는다."""
    sep = NORM / "games-2026-09.json"
    run_import(sep, dry_run=False)
    with engine().begin() as conn:
        after_sep = conn.execute(select(games).where(
            games.c.source_type == "kbo_official")).all()
    assert len(after_sep) == 108

    run_import(REG, dry_run=False)
    with engine().begin() as conn:
        after_reg = conn.execute(select(games).where(
            games.c.source_type == "kbo_official")).all()
    # 793 전체 공식 regular; 9월 108은 그 안의 UPSERT여야 한다
    assert len(after_reg) == 793


def test_travel_day_rows_not_imported():
    """포스트시즌 25행 중 11개 travel-day 비경기 행은 정규화에서 제거됐어야 한다."""
    raw = json.loads(POST_RAW.read_text(encoding="utf-8"))
    norm = json.loads(POST.read_text(encoding="utf-8"))
    # 원본 응답은 25개의 행(경기 + travel) 포함, 정규화 후 14경기만 남는다
    # (정확한 원본 구조는 수집 스냅샷에 종속되므로 수치만 확인)
    assert len(norm["games"]) == 14
    assert len(norm["games"]) < 25
    # 재확인: 정규화 산출물에 travel/비경기 섞이지 않았다
    for g in norm["games"]:
        assert g["status"] == "final"
        assert g["external_game_id"] is not None


def test_api_default_still_sample_only_after_annual_import(seeded):
    run_import(REG, dry_run=False)
    run_import(POST, dry_run=False)
    client = TestClient(app)
    r = client.get("/v1/games")  # 기본 source=sample
    assert r.status_code == 200
    data = r.json()
    assert all(row["source_type"] == "sample" for row in data)
    assert all(row["is_sample"] == 1 for row in data)


def test_api_official_source_exposes_whole_2026(seeded):
    run_import(REG, dry_run=False)
    run_import(POST, dry_run=False)
    client = TestClient(app)
    r = client.get("/v1/games", params={"source": "official"})
    assert r.status_code == 200
    rows = r.json()
    assert len(rows) == 807
    # original_date_inferred=1 이면 original_date/source_original_date 모두 null
    inferred = [row for row in rows if row["original_date_inferred"]]
    assert all(row["original_date"] is None for row in inferred)
    assert all(row["source_original_date"] is None for row in inferred)
    # doubleheader_inferred 는 bool 로 노출
    assert all(isinstance(row["doubleheader_inferred"], bool) for row in rows)


def test_api_official_game_type_filter(seeded):
    run_import(REG, dry_run=False)
    run_import(POST, dry_run=False)
    client = TestClient(app)
    r = client.get("/v1/games", params={"source": "official", "game_type": "postseason"})
    assert r.status_code == 200
    assert len(r.json()) == 14
    r = client.get("/v1/games", params={"source": "official", "game_type": "regular"})
    assert r.status_code == 200
    assert len(r.json()) == 793
    r = client.get("/v1/games", params={"game_type": "bogus"})
    assert r.status_code == 422


def test_phg_stadium_present_in_master(seeded):
    """포항(PHG) 신규 구장 마스터가 삭제/덮어쓰기 없이 추가되어 있다."""
    client = TestClient(app)
    r = client.get("/v1/stadiums")
    assert r.status_code == 200
    ids = {s["id"] for s in r.json()}
    assert "PHG" in ids
    # 기존 9구장이 모두 유지되는지
    for s in ["GWJ", "SJM", "ICM", "CWM", "BSS", "DGS", "SWK", "DJH", "GGC"]:
        assert s in ids
