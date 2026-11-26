"""Offline tests for scripts/consolidate_kbo_records.py.

Focus: the behaviours whose silent failure would corrupt downstream analysis.
- IP fraction parsing — refuse malformed cells (do not coerce to zero).
- basic1/basic2 merge — fail closed when duplicate keys make a side ambiguous.
- all_records.csv — wide union (one row per consolidated record), no JSON.
- players.csv — exactly one row per player_id, with name aliases + teams.
- coverage.csv — pre-2001 fielding/running marked not_available_in_source.
"""
from __future__ import annotations

import csv
import importlib.util
import json
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "consolidate_kbo_records.py"


def _load():
    spec = importlib.util.spec_from_file_location("consolidate_kbo_records", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules["consolidate_kbo_records"] = mod
    spec.loader.exec_module(mod)
    return mod


mod = _load()


def test_ip_to_outs_valid_forms():
    assert mod.ip_to_outs("0") == 0
    assert mod.ip_to_outs("12") == 36
    assert mod.ip_to_outs("1/3") == 1
    assert mod.ip_to_outs("2/3") == 2
    assert mod.ip_to_outs("4 2/3") == 14
    assert mod.ip_to_outs("56 1/3") == 169
    assert mod.ip_to_outs("0/3") == 0


def test_ip_to_outs_rejects_bad_input():
    assert mod.ip_to_outs("") is None
    assert mod.ip_to_outs(None) is None
    assert mod.ip_to_outs("-") is None
    assert mod.ip_to_outs("-5") is None
    assert mod.ip_to_outs("1/4") is None
    assert mod.ip_to_outs("1 3/3") is None
    assert mod.ip_to_outs("abc") is None
    assert mod.ip_to_outs("1 2 3/3") is None
    assert mod.ip_to_outs("1 2") is None


def _write(path: Path, fieldnames, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            w.writerow(r)


def _empty_placeholders(root: Path, *, skip: tuple = ()) -> None:
    for name, cols in (
        ("hitting_basic1.csv", ["season", "series_id", "record_type", "player_id",
                                 "선수명", "팀명", "source_url", "source_page"]),
        ("hitting_basic2.csv", ["season", "series_id", "record_type", "player_id",
                                 "선수명", "팀명", "source_url", "source_page"]),
        ("hitting_legacy.csv", ["season", "series_id", "record_type", "player_id",
                                 "선수명", "팀명", "source_url", "source_page"]),
        ("pitching_basic1.csv", ["season", "series_id", "record_type", "player_id",
                                  "선수명", "팀명", "IP", "source_url", "source_page"]),
        ("pitching_basic2.csv", ["season", "series_id", "record_type", "player_id",
                                  "선수명", "팀명", "source_url", "source_page"]),
        ("fielding.csv", ["season", "series_id", "record_type", "player_id",
                           "선수명", "팀명", "POS", "source_url", "source_page"]),
        ("running.csv", ["season", "series_id", "record_type", "player_id",
                          "선수명", "팀명", "source_url", "source_page"]),
    ):
        if name in skip:
            continue
        _write(root / name, cols, [])


def test_merge_refuses_on_duplicate_basic1_keys(tmp_path: Path):
    """Duplicate keys on either side must ABORT the aggregate (not dedup)."""
    root = tmp_path
    h1_fields = ["season", "series_id", "record_type", "player_id", "순위",
                 "선수명", "팀명", "AVG", "H", "source_url", "source_page"]
    _write(root / "hitting_basic1.csv", h1_fields, [
        {"season": "2024", "series_id": "0", "record_type": "hitting_basic1",
         "player_id": "1", "순위": "1", "선수명": "A", "팀명": "LG",
         "AVG": "0.300", "H": "150", "source_url": "u1", "source_page": "1"},
        {"season": "2024", "series_id": "0", "record_type": "hitting_basic1",
         "player_id": "1", "순위": "1", "선수명": "A", "팀명": "LG",
         "AVG": "0.301", "H": "151", "source_url": "u1", "source_page": "1"},
    ])
    _empty_placeholders(root, skip=("hitting_basic1.csv",))

    mod.consolidate(root)

    assert not (root / "hitter_seasons.csv").exists(), (
        "hitter_seasons.csv must NOT be written when basic1 keys are ambiguous"
    )
    report = json.loads((root / "quality-report.json").read_text(encoding="utf-8"))
    dup_issues = [i for i in report["issues"]
                  if i.get("issue") == "duplicate_keys_basic1"]
    assert dup_issues and dup_issues[0]["action"] == "aggregate_aborted"
    assert report["outputs"]["hitter_seasons"].get("aborted") is True
    assert report["zero_issue"] is False

    with (root / "hitting_basic1.csv").open("r", encoding="utf-8-sig") as f:
        preserved = list(csv.DictReader(f))
    assert len(preserved) == 2, "source rawcategory CSV must stay intact"


def test_merge_flags_overlapping_metric_mismatch(tmp_path: Path):
    root = tmp_path
    h1_fields = ["season", "series_id", "record_type", "player_id", "선수명",
                 "팀명", "H", "source_url", "source_page"]
    h2_fields = ["season", "series_id", "record_type", "player_id", "선수명",
                 "팀명", "H", "SLG", "source_url", "source_page"]
    _write(root / "hitting_basic1.csv", h1_fields, [{
        "season": "2024", "series_id": "0", "record_type": "hitting_basic1",
        "player_id": "1", "선수명": "A", "팀명": "LG", "H": "150",
        "source_url": "u1", "source_page": "1",
    }])
    _write(root / "hitting_basic2.csv", h2_fields, [{
        "season": "2024", "series_id": "0", "record_type": "hitting_basic2",
        "player_id": "1", "선수명": "A", "팀명": "LG", "H": "151", "SLG": "0.5",
        "source_url": "u2", "source_page": "1",
    }])
    _empty_placeholders(root, skip=("hitting_basic1.csv", "hitting_basic2.csv"))
    mod.consolidate(root)
    report = json.loads((root / "quality-report.json").read_text(encoding="utf-8"))
    mismatches = [i for i in report["issues"] if i.get("issue") == "overlap_mismatch"]
    assert mismatches and mismatches[0]["field"] == "H"


def test_rerun_is_deterministic(tmp_path: Path):
    root = tmp_path
    _write(root / "hitting_basic1.csv",
           ["season", "series_id", "record_type", "player_id", "선수명", "팀명", "H",
            "source_url", "source_page"],
           [{"season": "2024", "series_id": "0", "record_type": "hitting_basic1",
             "player_id": "1", "선수명": "A", "팀명": "LG", "H": "150",
             "source_url": "u", "source_page": "1"}])
    _write(root / "pitching_basic1.csv",
           ["season", "series_id", "record_type", "player_id", "선수명", "팀명", "IP",
            "source_url", "source_page"],
           [{"season": "2024", "series_id": "0", "record_type": "pitching_basic1",
             "player_id": "2", "선수명": "B", "팀명": "LG", "IP": "56 1/3",
             "source_url": "u", "source_page": "1"}])
    _empty_placeholders(root, skip=("hitting_basic1.csv", "pitching_basic1.csv"))

    mod.consolidate(root)
    first_pitcher = (root / "pitcher_seasons.csv").read_bytes()
    first_all = (root / "all_records.csv").read_bytes()
    first_cov = (root / "coverage.csv").read_bytes()
    first_players = (root / "players.csv").read_bytes()
    mod.consolidate(root)
    assert (root / "pitcher_seasons.csv").read_bytes() == first_pitcher
    assert (root / "all_records.csv").read_bytes() == first_all
    assert (root / "coverage.csv").read_bytes() == first_cov
    assert (root / "players.csv").read_bytes() == first_players

    with (root / "pitcher_seasons.csv").open("r", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    assert rows[0]["IP"] == "56 1/3"
    assert rows[0]["ip_outs"] == "169"


def test_all_records_is_wide_not_json(tmp_path: Path):
    """all_records.csv must have individual stat columns, no JSON payload,
    and must count each consolidated hitter season once (not basic1+basic2)."""
    root = tmp_path
    h1_fields = ["season", "series_id", "record_type", "player_id", "선수명",
                 "팀명", "H", "source_url", "source_page"]
    h2_fields = ["season", "series_id", "record_type", "player_id", "선수명",
                 "팀명", "SLG", "source_url", "source_page"]
    _write(root / "hitting_basic1.csv", h1_fields, [{
        "season": "2024", "series_id": "0", "record_type": "hitting_basic1",
        "player_id": "1", "선수명": "A", "팀명": "LG", "H": "150",
        "source_url": "u1", "source_page": "1",
    }])
    _write(root / "hitting_basic2.csv", h2_fields, [{
        "season": "2024", "series_id": "0", "record_type": "hitting_basic2",
        "player_id": "1", "선수명": "A", "팀명": "LG", "SLG": "0.5",
        "source_url": "u2", "source_page": "1",
    }])
    _empty_placeholders(root, skip=("hitting_basic1.csv", "hitting_basic2.csv"))
    mod.consolidate(root)

    with (root / "all_records.csv").open("r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        header = reader.fieldnames
        rows = list(reader)
    assert "payload" not in (header or []), "wide format — no JSON payload column"
    assert "H" in header and "SLG" in header, "basic1 and basic2 stats both as columns"
    hitter_rows = [r for r in rows if r["record_type"] == "hitter_season"]
    assert len(hitter_rows) == 1, "one consolidated row per player-season, not two"
    assert hitter_rows[0]["H"] == "150" and hitter_rows[0]["SLG"] == "0.5"


def test_players_csv_one_row_per_player(tmp_path: Path):
    root = tmp_path
    h1_fields = ["season", "series_id", "record_type", "player_id", "선수명",
                 "팀명", "H", "source_url", "source_page"]
    _write(root / "hitting_basic1.csv", h1_fields, [
        {"season": "2023", "series_id": "0", "record_type": "hitting_basic1",
         "player_id": "1", "선수명": "홍길동", "팀명": "LG", "H": "100",
         "source_url": "u", "source_page": "1"},
        {"season": "2024", "series_id": "0", "record_type": "hitting_basic1",
         "player_id": "1", "선수명": "홍길동", "팀명": "두산", "H": "120",
         "source_url": "u", "source_page": "1"},
        {"season": "2025", "series_id": "0", "record_type": "hitting_basic1",
         "player_id": "1", "선수명": "洪吉童", "팀명": "두산", "H": "130",
         "source_url": "u", "source_page": "1"},
    ])
    _empty_placeholders(root, skip=("hitting_basic1.csv",))
    mod.consolidate(root)

    with (root / "players.csv").open("r", encoding="utf-8-sig") as f:
        players = list(csv.DictReader(f))
    assert len(players) == 1
    p = players[0]
    assert p["player_id"] == "1"
    assert set(p["names"].split(",")) == {"홍길동", "洪吉童"}
    assert set(p["teams"].split(",")) == {"LG", "두산"}
    assert p["first_season"] == "2023" and p["last_season"] == "2025"

    inv_path = root / "player_seasons_inventory.csv"
    assert inv_path.exists()
    with inv_path.open("r", encoding="utf-8-sig") as f:
        inv = list(csv.DictReader(f))
    assert len(inv) == 3


def test_three_way_hitter_merge_fills_from_legacy_and_basic2(tmp_path: Path):
    """basic1 provides core counts; legacy fills SB/CS; basic2 adds advanced."""
    root = tmp_path
    b1_fields = ["season", "series_id", "record_type", "player_id", "선수명",
                 "팀명", "AVG", "H", "AB", "source_url", "source_page"]
    lg_fields = ["season", "series_id", "record_type", "player_id", "선수명",
                 "팀명", "AVG", "H", "SB", "CS", "BB", "HBP",
                 "source_url", "source_page"]
    b2_fields = ["season", "series_id", "record_type", "player_id", "선수명",
                 "팀명", "RISP", "PH-BA", "source_url", "source_page"]
    _write(root / "hitting_basic1.csv", b1_fields, [{
        "season": "2024", "series_id": "0", "record_type": "hitting_basic1",
        "player_id": "1", "선수명": "A", "팀명": "LG",
        "AVG": "0.300", "H": "150", "AB": "500",
        "source_url": "u1", "source_page": "1",
    }])
    _write(root / "hitting_legacy.csv", lg_fields, [{
        "season": "2024", "series_id": "0", "record_type": "hitting_legacy",
        "player_id": "1", "선수명": "A", "팀명": "LG",
        "AVG": "0.300", "H": "150", "SB": "20", "CS": "3",
        "BB": "50", "HBP": "5",
        "source_url": "u-legacy", "source_page": "1",
    }])
    _write(root / "hitting_basic2.csv", b2_fields, [{
        "season": "2024", "series_id": "0", "record_type": "hitting_basic2",
        "player_id": "1", "선수명": "A", "팀명": "LG",
        "RISP": "0.330", "PH-BA": "0.200",
        "source_url": "u2", "source_page": "1",
    }])
    _empty_placeholders(root, skip=("hitting_basic1.csv", "hitting_legacy.csv",
                                     "hitting_basic2.csv"))
    mod.consolidate(root)

    with (root / "hitter_seasons.csv").open("r", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 1
    r = rows[0]
    assert r["AVG"] == "0.300" and r["H"] == "150" and r["AB"] == "500"
    assert r["SB"] == "20" and r["CS"] == "3" and r["BB"] == "50"
    assert r["RISP"] == "0.330" and r["PH-BA"] == "0.200"
    assert set(r["present_in"].split(",")) == {"basic1", "legacy", "basic2"}
    assert r["source_url_basic1"] == "u1"
    assert r["source_url_legacy"] == "u-legacy"
    assert r["source_url_basic2"] == "u2"

    report = json.loads((root / "quality-report.json").read_text(encoding="utf-8"))
    assert report["outputs"]["hitter_seasons"]["rows"] == 1
    assert "basic1,legacy,basic2" in report["outputs"]["hitter_seasons"]["by_present_in"]


def test_three_way_hitter_merge_fails_closed_on_legacy_duplicates(tmp_path: Path):
    root = tmp_path
    lg_fields = ["season", "series_id", "record_type", "player_id", "선수명",
                 "팀명", "H", "source_url", "source_page"]
    _write(root / "hitting_legacy.csv", lg_fields, [
        {"season": "2024", "series_id": "0", "record_type": "hitting_legacy",
         "player_id": "1", "선수명": "A", "팀명": "LG", "H": "100",
         "source_url": "u", "source_page": "1"},
        {"season": "2024", "series_id": "0", "record_type": "hitting_legacy",
         "player_id": "1", "선수명": "A", "팀명": "LG", "H": "101",
         "source_url": "u", "source_page": "1"},
    ])
    _empty_placeholders(root, skip=("hitting_legacy.csv",))
    mod.consolidate(root)
    assert not (root / "hitter_seasons.csv").exists()
    report = json.loads((root / "quality-report.json").read_text(encoding="utf-8"))
    dup = [i for i in report["issues"]
           if i.get("issue") == "duplicate_keys_legacy"]
    assert dup and dup[0]["action"] == "aggregate_aborted"


def test_three_way_merge_flags_legacy_vs_basic1_mismatch(tmp_path: Path):
    root = tmp_path
    b1_fields = ["season", "series_id", "record_type", "player_id", "선수명",
                 "팀명", "H", "source_url", "source_page"]
    lg_fields = ["season", "series_id", "record_type", "player_id", "선수명",
                 "팀명", "H", "source_url", "source_page"]
    _write(root / "hitting_basic1.csv", b1_fields, [{
        "season": "2024", "series_id": "0", "record_type": "hitting_basic1",
        "player_id": "1", "선수명": "A", "팀명": "LG", "H": "150",
        "source_url": "u1", "source_page": "1"}])
    _write(root / "hitting_legacy.csv", lg_fields, [{
        "season": "2024", "series_id": "0", "record_type": "hitting_legacy",
        "player_id": "1", "선수명": "A", "팀명": "LG", "H": "151",
        "source_url": "ul", "source_page": "1"}])
    _empty_placeholders(root, skip=("hitting_basic1.csv", "hitting_legacy.csv"))
    mod.consolidate(root)
    report = json.loads((root / "quality-report.json").read_text(encoding="utf-8"))
    mm = [i for i in report["issues"]
          if i.get("issue") == "overlap_mismatch" and i.get("field") == "H"]
    assert mm and {mm[0]["source_a"], mm[0]["source_b"]} == {"basic1", "legacy"}
    # basic1 wins the final value.
    with (root / "hitter_seasons.csv").open("r", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    assert rows[0]["H"] == "150"


def test_basic2_2025_request_error_distinguished_from_missing(tmp_path: Path):
    root = tmp_path
    _empty_placeholders(root)
    (root / "collection-manifest.json").write_text(json.dumps({
        "requested_years": [1982, 2026], "series": "0", "complete_tasks": [],
        "failures": [{"category": "hitting_basic2", "year": 2025, "series": 0,
                      "error": "KBO returned an error page"}],
    }), encoding="utf-8")
    mod.consolidate(root)
    with (root / "coverage.csv").open("r", encoding="utf-8-sig") as f:
        cov = {(r["season"], r["category"]): r["status"]
               for r in csv.DictReader(f)}
    assert cov[("2025", "hitting_basic2")] == "request_error"
    assert cov[("2024", "hitting_basic2")] == "missing"  # NOT not_available
    assert cov[("2024", "hitting_legacy")] == "missing"  # expected all years


def test_coverage_marks_pre_2001_fielding_running_as_not_available(tmp_path: Path):
    root = tmp_path
    _empty_placeholders(root)
    _write(root / "hitting_basic1.csv",
           ["season", "series_id", "record_type", "player_id", "선수명", "팀명",
            "source_url", "source_page"],
           [{"season": "1995", "series_id": "0", "record_type": "hitting_basic1",
             "player_id": "1", "선수명": "A", "팀명": "LG",
             "source_url": "u", "source_page": "1"}])
    # Manifest declares fielding 2010 was processed but produced empty rows.
    (root / "collection-manifest.json").write_text(json.dumps({
        "requested_years": [1982, 2026],
        "series": "0",
        "complete_tasks": [
            {"category": "fielding", "year": 2010, "series": 0, "rows": 0, "pages": 0},
        ],
        "failures": [],
    }), encoding="utf-8")
    mod.consolidate(root)

    with (root / "coverage.csv").open("r", encoding="utf-8-sig") as f:
        cov = list(csv.DictReader(f))
    by = {(r["season"], r["category"]): r["status"] for r in cov}
    assert by[("1995", "fielding")] == "not_available_in_source"
    assert by[("1995", "running")] == "not_available_in_source"
    assert by[("1995", "hitting_basic1")] == "present"
    assert by[("1995", "hitting_basic2")] == "missing"
    assert by[("2010", "fielding")] == "task_completed_empty"
    assert any(r["series_id"] == "0" for r in cov), "coverage must include series_id"
