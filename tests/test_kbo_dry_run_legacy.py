"""Codex review regression: a dry run must not migrate an existing user's DB.

Uses a synthetic, in-test-constructed KBO snapshot so the test is
self-contained and runs on a fresh clone without any captured KBO data.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

import pytest

from app.importers.kbo_games import ImportError_, SCHEMA_VERSION, run_import
from app.seed import KBO_TEAMS, STADIUMS


LEGACY_SCHEMA = """
    CREATE TABLE teams(code TEXT PRIMARY KEY, name_ko TEXT, color_hex TEXT, stadium_id TEXT);
    CREATE TABLE stadiums(id TEXT PRIMARY KEY, name_ko TEXT, city TEXT);
    CREATE TABLE games(
        id TEXT PRIMARY KEY, season INTEGER NOT NULL, game_date TEXT NOT NULL,
        original_date TEXT NOT NULL, doubleheader_no INTEGER NOT NULL DEFAULT 0,
        home_team TEXT NOT NULL, away_team TEXT NOT NULL, stadium_id TEXT NOT NULL,
        home_score INTEGER, away_score INTEGER, status TEXT NOT NULL,
        game_type TEXT NOT NULL DEFAULT 'regular'
    );
"""


def _synthetic_snapshot(tmp_path: Path) -> tuple[Path, Path, int]:
    """Write a tiny, obviously-synthetic normalized+raw snapshot pair.

    Uses the existing KBO team/stadium reference values so the importer
    accepts the rows, but all identifiers are prefixed with "synthetic:" and
    scores/dates are hand-authored. No scraped KBO content is involved.
    """
    rows = [
        {
            "id": "synthetic:game-001",
            "season": 2099,
            "game_type": "regular",
            "game_date": "2099-04-01",
            "original_date": "2099-04-01",
            "scheduled_start_at": "2099-04-01T18:30:00+09:00",
            "end_at": None,
            "doubleheader_no": 0,
            "doubleheader_inferred": False,
            "home_team": "두산",
            "away_team": "LG",
            "home_score": 1,
            "away_score": 2,
            "status": "final",
            "stadium_id": "SJM",
            "stadium_name": "서울 잠실야구장",
            "source_type": "kbo_official",
            "is_sample": False,
            "external_game_id": "SYN00000001",
            "source_row": 1,
        },
        {
            "id": "synthetic:game-002",
            "season": 2099,
            "game_type": "regular",
            "game_date": "2099-04-02",
            "original_date": "2099-04-02",
            "scheduled_start_at": "2099-04-02T18:30:00+09:00",
            "end_at": None,
            "doubleheader_no": 0,
            "doubleheader_inferred": False,
            "home_team": "삼성",
            "away_team": "롯데",
            "home_score": 3,
            "away_score": 3,
            "status": "final",
            "stadium_id": "DGS",
            "stadium_name": "대구 삼성라이온즈파크",
            "source_type": "kbo_official",
            "is_sample": False,
            "external_game_id": "SYN00000002",
            "source_row": 2,
        },
    ]
    raw_payload = {"synthetic": True, "rows": rows}
    raw_path = tmp_path / "synthetic-raw.json"
    raw_bytes = json.dumps(raw_payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    raw_path.write_bytes(raw_bytes)
    raw_sha = hashlib.sha256(raw_bytes).hexdigest()

    normalized = {
        "schema_version": SCHEMA_VERSION,
        "collection_owner": "test-fixture",
        "source_url": "test://synthetic",
        "fetched_at": "2099-01-01T00:00:00Z",
        "raw_sha256": raw_sha,
        "games": rows,
    }
    norm_path = tmp_path / "synthetic-normalized.json"
    norm_path.write_text(json.dumps(normalized, ensure_ascii=False), encoding="utf-8")
    return norm_path, raw_path, len(rows)


def test_dry_run_preserves_legacy_database_bytes(tmp_path, monkeypatch):
    legacy = tmp_path / "legacy.sqlite3"
    with sqlite3.connect(legacy) as conn:
        conn.executescript(LEGACY_SCHEMA)
        conn.executemany("INSERT INTO teams VALUES(?,?,?,?)", KBO_TEAMS)
        conn.executemany("INSERT INTO stadiums VALUES(?,?,?)", STADIUMS)
    before = hashlib.sha256(legacy.read_bytes()).hexdigest()

    monkeypatch.setenv("INNINGMATE_DB", str(legacy))
    norm, raw, total = _synthetic_snapshot(tmp_path)
    report = run_import(norm, dry_run=True, raw=raw)

    assert report.total_source_rows == total
    assert report.raw_sha_verified is True
    assert hashlib.sha256(legacy.read_bytes()).hexdigest() == before, (
        "dry-run changed legacy DB schema/content; do not call init_db/migrations on target before backup"
    )
    with sqlite3.connect(legacy) as conn:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(games)").fetchall()}
    assert "source_type" not in cols, "legacy games table gained columns during dry-run"


def test_dry_run_against_missing_target_does_not_create_file(tmp_path, monkeypatch):
    missing = tmp_path / "does_not_exist.sqlite3"
    monkeypatch.setenv("INNINGMATE_DB", str(missing))
    norm, _raw, _total = _synthetic_snapshot(tmp_path)

    with pytest.raises(ImportError_):
        run_import(norm, dry_run=True)

    assert not missing.exists(), "dry-run must not create a missing target DB file"
