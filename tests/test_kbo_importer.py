"""KBO 공식 스냅샷 적재기 테스트. 임시 DB만 사용한다."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import attendances, engine, games, users
from app.importers.kbo_games import ImportError_, run_import
from app.main import app
from app.seed import seed_all

ROOT = Path(__file__).resolve().parent.parent
SNAPSHOT = ROOT / "data-import" / "kbo" / "normalized" / "games-2026-09.json"
RAW = ROOT / "data-import" / "kbo" / "raw" / "schedule-2026-09.json"

# 공식 9월 스냅샷은 공개 저장소에 포함하지 않는다. 로컬에 없으면 통합 테스트는 건너뛴다.
pytestmark = pytest.mark.skipif(
    not (SNAPSHOT.exists() and RAW.exists()),
    reason="9월 KBO 스냅샷(raw/normalized) 미존재 — 로컬 적재 후 재실행",
)


@pytest.fixture
def snapshot_path():
    assert SNAPSHOT.exists(), f"스냅샷 없음: {SNAPSHOT}"
    return SNAPSHOT


@pytest.fixture
def seeded():
    seed_all(reset=False)


def _make_tmp_snapshot(tmp_path: Path, mutator) -> Path:
    data = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    mutator(data)
    p = tmp_path / "snap.json"
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return p


def test_dry_run_no_changes(seeded, snapshot_path):
    with engine().begin() as conn:
        before = conn.execute(select(games)).all()
    report = run_import(snapshot_path, dry_run=True)
    assert report.total_source_rows == 108
    assert report.status_counts == {"final": 104, "canceled": 4}
    assert report.draw_games == 2
    assert report.missing_external_ids == 4
    assert report.inserted == 0 and report.updated == 0
    with engine().begin() as conn:
        after = conn.execute(select(games)).all()
    assert len(before) == len(after)


def test_first_import_inserts_108(seeded, snapshot_path):
    with engine().begin() as conn:
        before = conn.execute(select(games)).all()
    report = run_import(snapshot_path, dry_run=False)
    assert report.inserted == 108
    assert report.updated == 0
    with engine().begin() as conn:
        official = conn.execute(select(games).where(games.c.source_type == "kbo_official")).all()
        sample = conn.execute(select(games).where(games.c.source_type == "sample")).all()
    assert len(official) == 108
    assert len(sample) == len(before)  # 샘플 보존


def test_second_import_is_idempotent(seeded, snapshot_path):
    run_import(snapshot_path, dry_run=False)
    with engine().begin() as conn:
        count_after_first = conn.execute(select(games)).all()
    report2 = run_import(snapshot_path, dry_run=False)
    assert report2.inserted == 0
    assert report2.updated == 0
    assert report2.unchanged == 108
    with engine().begin() as conn:
        count_after_second = conn.execute(select(games)).all()
    assert len(count_after_first) == len(count_after_second)


def test_sample_and_official_ids_do_not_collide(seeded, snapshot_path):
    run_import(snapshot_path, dry_run=False)
    with engine().begin() as conn:
        sample_ids = {r[0] for r in conn.execute(
            select(games.c.id).where(games.c.source_type == "sample")).all()}
        official_ids = {r[0] for r in conn.execute(
            select(games.c.id).where(games.c.source_type == "kbo_official")).all()}
    assert sample_ids.isdisjoint(official_ids)
    assert all(gid.startswith("official:") for gid in official_ids)


def test_provenance_preserved(seeded, snapshot_path):
    run_import(snapshot_path, dry_run=False)
    with engine().begin() as conn:
        row = conn.execute(
            select(games).where(games.c.id == "official:20260901LGOB0")
        ).mappings().first()
    assert row["source_sha256"] == "c42a5f1938bca307cfaed83134be7d9659ea81cf164bc0b53f22cec6d424be02"
    assert row["source_fetched_at"] is not None
    assert row["source_url"] is not None
    assert row["source_row"] == 1
    assert row["external_game_id"] == "20260901LGOB0"
    assert row["is_sample"] == 0


def test_canceled_without_source_id_flagged(seeded, snapshot_path):
    run_import(snapshot_path, dry_run=False)
    with engine().begin() as conn:
        canceled = conn.execute(
            select(games).where(games.c.source_type == "kbo_official")
            .where(games.c.status == "canceled")
        ).mappings().all()
    assert len(canceled) == 4
    for r in canceled:
        assert r["external_game_id"] is None
        assert r["original_date_inferred"] == 1  # 원본 편성일 알 수 없음


def test_existing_attendance_and_users_preserved(seeded, snapshot_path):
    with engine().begin() as conn:
        att_before = conn.execute(select(attendances)).all()
        users_before = conn.execute(select(users)).all()
    run_import(snapshot_path, dry_run=False)
    with engine().begin() as conn:
        att_after = conn.execute(select(attendances)).all()
        users_after = conn.execute(select(users)).all()
    assert len(att_before) == len(att_after) > 0
    assert len(users_before) == len(users_after) > 0


def test_invalid_row_rollbacks_all(seeded, snapshot_path, tmp_path):
    def mutate(d):
        d["games"][5]["home_team"] = "존재하지않는팀"
    p = _make_tmp_snapshot(tmp_path, mutate)
    with pytest.raises(ImportError_):
        run_import(p, dry_run=False)
    with engine().begin() as conn:
        official = conn.execute(
            select(games).where(games.c.source_type == "kbo_official")
        ).all()
    assert len(official) == 0


def test_bad_schema_version_rejected(seeded, tmp_path):
    def mutate(d):
        d["schema_version"] = "nope.v0"
    p = _make_tmp_snapshot(tmp_path, mutate)
    with pytest.raises(ImportError_):
        run_import(p, dry_run=False)


def test_duplicate_external_id_rejected(seeded, tmp_path):
    def mutate(d):
        d["games"][1]["external_game_id"] = d["games"][0]["external_game_id"]
    p = _make_tmp_snapshot(tmp_path, mutate)
    with pytest.raises(ImportError_):
        run_import(p, dry_run=False)


def test_final_without_score_rejected(seeded, tmp_path):
    def mutate(d):
        d["games"][0]["home_score"] = None
    p = _make_tmp_snapshot(tmp_path, mutate)
    with pytest.raises(ImportError_):
        run_import(p, dry_run=False)


def test_raw_sha_verification_mismatch(seeded, tmp_path):
    snap = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    p = tmp_path / "snap.json"
    p.write_text(json.dumps(snap), encoding="utf-8")
    bogus_raw = tmp_path / "raw.bin"
    bogus_raw.write_bytes(b"not the real response")
    with pytest.raises(ImportError_):
        run_import(p, raw=bogus_raw, dry_run=False)


def test_raw_sha_verification_ok(seeded, snapshot_path):
    assert RAW.exists(), f"raw 파일 없음: {RAW}"
    report = run_import(snapshot_path, raw=RAW, dry_run=False)
    assert report.raw_sha_verified is True


def test_api_default_source_sample_only(seeded, snapshot_path):
    run_import(snapshot_path, dry_run=False)
    client = TestClient(app)
    r = client.get("/v1/games", params={"month": "2026-09"})
    assert r.status_code == 200
    data = r.json()
    # 기본은 샘플. 공식 108건이 들어와 있어도 안 보여야 한다.
    assert all(row["source_type"] == "sample" for row in data)
    assert all(row["is_sample"] == 1 for row in data)


def test_api_official_source_filter(seeded, snapshot_path):
    run_import(snapshot_path, dry_run=False)
    client = TestClient(app)
    r = client.get("/v1/games", params={"month": "2026-09", "source": "official"})
    assert r.status_code == 200
    data = r.json()
    assert len(data) == 108
    assert all(row["source_type"] == "kbo_official" for row in data)
    # 원본 편성일을 알 수 없는 공식 경기는 source_original_date=null 로 노출
    unknown = [row for row in data if row["original_date_inferred"]]
    assert len(unknown) == 108
    assert all(row["source_original_date"] is None for row in unknown)
    # 레거시 original_date 도 null 로 가려서 소비자가 fallback 을 확정값으로 오인하지 않게 한다.
    assert all(row["original_date"] is None for row in unknown)
    # canceled 4건은 external_game_id 없음 + doubleheader_inferred=true 로 명시
    canceled = [row for row in data if row["status"] == "canceled"]
    assert len(canceled) == 4
    assert all(row["external_game_id"] is None for row in canceled)
    assert all(row["doubleheader_inferred"] is True for row in canceled)
    # 공식 ID 가 있는 경기는 doubleheader_inferred=false
    with_ext = [row for row in data if row["external_game_id"]]
    assert all(row["doubleheader_inferred"] is False for row in with_ext)
    # external_game_id 및 fetched_at 포함
    has_ext = [row for row in data if row["external_game_id"]]
    assert len(has_ext) == 104
    assert all(row["source_fetched_at"] for row in data)


def test_api_all_source_mixed(seeded, snapshot_path):
    run_import(snapshot_path, dry_run=False)
    client = TestClient(app)
    r = client.get("/v1/games", params={"month": "2026-09", "source": "all"})
    data = r.json()
    types = {row["source_type"] for row in data}
    assert types == {"sample", "kbo_official"}


def test_api_source_param_rejected_bad_value(seeded):
    client = TestClient(app)
    r = client.get("/v1/games", params={"source": "fake"})
    assert r.status_code == 422


def test_stats_and_calendar_unaffected_by_official_import(seeded, snapshot_path):
    """공식 경기 108개를 적재해도 기존 샘플 attendance 집계가 바뀌지 않는다."""
    client = TestClient(app)
    token = client.post("/v1/auth/demo").json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    before = client.get("/v1/stats/me", headers=headers).json()
    cal_before = client.get("/v1/calendar", params={"month": "2026-09"}, headers=headers).json()
    run_import(snapshot_path, dry_run=False)
    after = client.get("/v1/stats/me", headers=headers).json()
    cal_after = client.get("/v1/calendar", params={"month": "2026-09"}, headers=headers).json()
    assert before == after
    assert len(cal_before) == len(cal_after)
