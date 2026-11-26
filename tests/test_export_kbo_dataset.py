"""Offline tests for scripts/export_kbo_dataset.py.

Focus: the behaviours whose silent failure would publish a misleading
export archive — key ambiguity / dedupe, postseason series_id validation
(no 0, only 3/4/5/7, G<=20), rate values preserved verbatim, pre-mutation
refusal on bad manifest / failed daily quality, and ZIP whitelist
excluding raw/ and rejected*/.
"""
from __future__ import annotations

import csv
import importlib.util
import json
import sys
import zipfile
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "export_kbo_dataset.py"


def _load():
    spec = importlib.util.spec_from_file_location("export_kbo_dataset", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules["export_kbo_dataset"] = mod
    spec.loader.exec_module(mod)
    return mod


mod = _load()


def _write_csv(path: Path, fieldnames, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            w.writerow(r)


LEGACY_H_FIELDS = ["season", "series_id", "record_type", "player_id",
                   "순위", "선수명", "팀명",
                   "AVG", "G", "PA", "AB", "H", "2B", "3B", "HR", "RBI",
                   "SB", "CS", "BB", "HBP", "SO", "GDP", "E",
                   "source_url", "source_page"]
LEGACY_P_FIELDS = ["season", "series_id", "record_type", "player_id",
                   "순위", "선수명", "팀명",
                   "ERA", "G", "CG", "SHO", "W", "L", "SV", "HLD", "WPCT",
                   "TBF", "IP", "H", "HR", "BB", "HBP", "SO", "R", "ER",
                   "source_url", "source_page"]
LEGACY_H_URL = "https://www.koreabaseball.com/Record/Player/HitterBasic/BasicOld.aspx"
LEGACY_P_URL = "https://www.koreabaseball.com/Record/Player/PitcherBasic/BasicOld.aspx"

# Minimal all_records row — a regular-season hitter.
ALL_RECORDS_FIELDS = ["record_type", "season", "series_id", "player_id",
                      "팀명", "선수명", "AVG", "G", "PA", "AB", "H", "HR", "RBI",
                      "ERA", "IP", "ip_outs", "POS",
                      "source_url_basic1", "source_page_basic1",
                      "source_url_legacy", "source_page_legacy",
                      "source_url_basic2", "source_page_basic2",
                      "source_url", "source_page"]


def _blank(fields, overrides):
    d = {k: "" for k in fields}
    d.update(overrides)
    return d


def _write_good_root(root: Path, *, extra_all_rows=None, extra_ps_h=None,
                     extra_ps_p=None, daily_completed=660,
                     daily_mismatches=0, root_passed=True, root_issues=None,
                     ps_passed=True, ps_issues=None, task_count_override=None,
                     quality_zero_issue=True, quality_issues=None,
                     quality_overrides=None, ps_complete_tasks=None,
                     ps_extra_category_rows=None,
                     daily_entry_overrides=None,
                     daily_hitter_rows=None, daily_pitcher_rows=None,
                     daily_year=2026, daily_series=0,
                     include_quality_report=True,
                     write_fielding_repair_report=False):
    root.mkdir(parents=True, exist_ok=True)
    (root / "postseason").mkdir(exist_ok=True)

    hitting_rows = [_blank(ALL_RECORDS_FIELDS, {
        "record_type": "hitter_season", "season": "2026", "series_id": "0",
        "player_id": "100", "팀명": "LG", "선수명": "홍길동",
        "AVG": "0.321", "G": "144", "PA": "600", "AB": "550",
        "H": "177", "HR": "25", "RBI": "90",
        "source_url_basic1": "https://.../Basic1.aspx", "source_page_basic1": "1",
    })]
    if extra_all_rows:
        hitting_rows.extend(extra_all_rows)
    _write_csv(root / "all_records.csv", ALL_RECORDS_FIELDS, hitting_rows)

    hitting_cat_rows = [{"season": "2026", "series_id": "0", "record_type": "hitting_basic1",
                         "player_id": "100", "선수명": "홍길동", "팀명": "LG",
                         "source_url": "https://.../Basic1.aspx", "source_page": "1"}]
    _write_csv(root / "hitting_basic1.csv",
               ["season", "series_id", "record_type", "player_id",
                "선수명", "팀명", "source_url", "source_page"],
               hitting_cat_rows)

    ps_h_rows = extra_ps_h if extra_ps_h is not None else [
        _blank(LEGACY_H_FIELDS, {
            "season": "2026", "series_id": "7", "record_type": "hitting_legacy",
            "player_id": "200", "선수명": "김포", "팀명": "LG",
            "AVG": "0.400", "G": "5", "PA": "20", "AB": "15",
            "H": "6", "HR": "1", "RBI": "4",
            "source_url": LEGACY_H_URL, "source_page": "1",
        })
    ]
    _write_csv(root / "postseason" / "hitting_legacy.csv", LEGACY_H_FIELDS, ps_h_rows)

    ps_p_rows = extra_ps_p if extra_ps_p is not None else [
        _blank(LEGACY_P_FIELDS, {
            "season": "2026", "series_id": "7", "record_type": "pitching_legacy",
            "player_id": "300", "선수명": "박투", "팀명": "LG",
            "ERA": "1.50", "G": "2", "W": "1", "L": "0", "IP": "6 1/3",
            "H": "4", "ER": "1", "SO": "7",
            "source_url": LEGACY_P_URL, "source_page": "1",
        })
    ]
    _write_csv(root / "postseason" / "pitching_legacy.csv", LEGACY_P_FIELDS, ps_p_rows)

    (root / "collection-manifest.json").write_text(json.dumps({
        "passed": root_passed,
        "issues": root_issues or [],
        "complete_tasks": [
            {"category": "hitting_basic1", "year": 2026, "series": 0,
             "rows": task_count_override if task_count_override is not None else 1,
             "pages": 1},
        ],
        "source_files": [],
    }), encoding="utf-8")

    def _derive_tasks(cat, rows_list):
        from collections import Counter
        c = Counter()
        for r in rows_list:
            try:
                key = (int(r.get("season", "")), int(r.get("series_id", "")))
            except (TypeError, ValueError):
                continue
            c[key] += 1
        return [{"category": cat, "year": y, "series": s, "rows": n, "pages": 1}
                for (y, s), n in sorted(c.items())]
    default_ps_tasks = (_derive_tasks("hitting_legacy", ps_h_rows)
                        + _derive_tasks("pitching_legacy", ps_p_rows))
    (root / "postseason" / "collection-manifest.json").write_text(json.dumps({
        "passed": ps_passed, "issues": ps_issues or [],
        "complete_tasks": (ps_complete_tasks
                           if ps_complete_tasks is not None else default_ps_tasks),
        "source_files": [],
    }), encoding="utf-8")

    # Default completed entries now carry games_match/rows/expected_G/kind.
    default_completed = []
    for i in range(daily_completed):
        kind = "hitter" if i < max(1, daily_completed // 2) else "pitcher"
        rows_n = 100 + (i % 45)
        default_completed.append({
            "player_id": str(i), "kind": kind,
            "rows": rows_n, "expected_G": rows_n, "games_match": True,
        })
    if daily_entry_overrides:
        for idx, patch in daily_entry_overrides.items():
            default_completed[idx].update(patch)

    (root / "daily-quality-2026.json").write_text(json.dumps({
        "year": daily_year, "series": daily_series,
        "completed": default_completed,
        "mismatches": [{"player_id": "x"} for _ in range(daily_mismatches)],
        "failures": [],
    }), encoding="utf-8")

    # Per-game daily CSVs matching the completed entries.
    daily_h_fields = ["player_id", "game_date", "kind"]
    daily_p_fields = ["player_id", "game_date", "kind"]
    h_rows_out = []
    p_rows_out = []
    if daily_hitter_rows is not None:
        h_rows_out = daily_hitter_rows
    else:
        for e in default_completed:
            if e.get("kind") != "hitter" or e.get("games_match") is not True:
                continue
            for d in range(int(e.get("rows", 0))):
                h_rows_out.append({"player_id": str(e["player_id"]),
                                   "game_date": f"2026-04-{d+1:03d}",
                                   "kind": "hitter"})
    if daily_pitcher_rows is not None:
        p_rows_out = daily_pitcher_rows
    else:
        for e in default_completed:
            if e.get("kind") != "pitcher" or e.get("games_match") is not True:
                continue
            for d in range(int(e.get("rows", 0))):
                p_rows_out.append({"player_id": str(e["player_id"]),
                                   "game_date": f"2026-04-{d+1:03d}",
                                   "kind": "pitcher"})
    _write_csv(root / "hitter_games_2026.csv", daily_h_fields, h_rows_out)
    _write_csv(root / "pitcher_games_2026.csv", daily_p_fields, p_rows_out)

    if include_quality_report:
        qr = {
            "zero_issue": quality_zero_issue,
            "issues": quality_issues or [],
            "consolidated_counts": {
                "all_records": len(hitting_rows),
                "hitter_seasons": sum(
                    1 for r in hitting_rows if r.get("record_type") == "hitter_season"),
                "pitcher_seasons": sum(
                    1 for r in hitting_rows if r.get("record_type") == "pitcher_season"),
                "fielding": sum(
                    1 for r in hitting_rows if r.get("record_type") == "fielding"),
                "running": sum(
                    1 for r in hitting_rows if r.get("record_type") == "running"),
            },
            "outputs": {
                "all_records": {"rows": len(hitting_rows), "columns": 10},
            },
            "source_counts": {"hitting_basic1": 1},
        }
        if quality_overrides:
            qr.update(quality_overrides)
        (root / "quality-report.json").write_text(
            json.dumps(qr), encoding="utf-8")

    if write_fielding_repair_report:
        (root / "fielding-repair-report.json").write_text(json.dumps({
            "passed": True, "repairs": [],
        }), encoding="utf-8")

    # Allow caller to seed additional postseason category CSVs under
    # root/postseason/ to exercise the postseason task cross-check.
    if ps_extra_category_rows:
        for cat, (fields, rows_data) in ps_extra_category_rows.items():
            _write_csv(root / "postseason" / f"{cat}.csv", fields, rows_data)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_ip_to_outs_fallback_matches_consolidator_semantics():
    f = mod._ip_to_outs_fallback
    assert f("0") == 0
    assert f("12") == 36
    assert f("1/3") == 1
    assert f("2/3") == 2
    assert f("4 2/3") == 14
    assert f("") is None
    assert f(None) is None
    assert f("-") is None
    assert f("1/4") is None
    assert f("1 3/3") is None


def test_happy_path_preserves_rates_and_dedupes(tmp_path):
    _write_good_root(tmp_path)
    result = mod.run_export(tmp_path, skip_archive=False)

    unified = tmp_path / mod.UNIFIED_CSV
    with unified.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    by_pid = {r["player_id"]: r for r in rows}
    # rates preserved verbatim (no averaging / coercion)
    assert by_pid["100"]["AVG"] == "0.321"
    assert by_pid["200"]["AVG"] == "0.400"
    assert by_pid["300"]["ERA"] == "1.50"
    # ip_outs derived from IP="6 1/3" -> 19
    assert by_pid["300"]["ip_outs"] == "19"
    # series_name labels present
    assert by_pid["100"]["series_name"] == mod.REGULAR_SERIES_NAME
    assert by_pid["200"]["series_name"] == mod.PS_SERIES_NAMES["7"]

    # postseason combined file written separately
    ps_file = tmp_path / "postseason" / mod.PS_UNIFIED_CSV
    assert ps_file.exists()
    with ps_file.open(encoding="utf-8-sig", newline="") as f:
        ps_rows = list(csv.DictReader(f))
    assert {r["player_id"] for r in ps_rows} == {"200", "300"}

    # summary counts
    summary = json.loads((tmp_path / mod.EXPORT_SUMMARY).read_text(encoding="utf-8"))
    assert summary["regular_rows"] == 1
    assert summary["postseason_rows"] == 2
    assert summary["total_rows"] == 3
    assert summary["archive_sha256"] is None  # external checksum file

    # archive created with external sha
    assert (tmp_path / mod.ARCHIVE_NAME).exists()
    assert (tmp_path / mod.CHECKSUM_NAME).exists()
    assert result["archive"]["sha256"] == \
        __import__("hashlib").sha256((tmp_path / mod.ARCHIVE_NAME).read_bytes()).hexdigest()


def test_dedupe_rejects_ambiguous_duplicate_key(tmp_path):
    dup = _blank(LEGACY_H_FIELDS, {
        "season": "2026", "series_id": "7", "record_type": "hitting_legacy",
        "player_id": "200", "선수명": "김포", "팀명": "LG",
        "AVG": "0.999", "G": "5",  # different AVG — must NOT be averaged
        "source_url": LEGACY_H_URL, "source_page": "1",
    })
    good = _blank(LEGACY_H_FIELDS, {
        "season": "2026", "series_id": "7", "record_type": "hitting_legacy",
        "player_id": "200", "선수명": "김포", "팀명": "LG",
        "AVG": "0.400", "G": "5",
        "source_url": LEGACY_H_URL, "source_page": "1",
    })
    _write_good_root(tmp_path, extra_ps_h=[good, dup])
    with pytest.raises(mod.ExportError) as exc:
        mod.run_export(tmp_path, skip_archive=True)
    assert "duplicate_natural_key" in str(exc.value)
    # mutation must not have happened: unified CSV not written
    assert not (tmp_path / mod.UNIFIED_CSV).exists()


@pytest.mark.parametrize("bad_series", ["0", "1", "2", "6", "8", "", "abc"])
def test_postseason_series_validation_rejects_bad_series(tmp_path, bad_series):
    bad_row = _blank(LEGACY_H_FIELDS, {
        "season": "2026", "series_id": bad_series, "record_type": "hitting_legacy",
        "player_id": "999", "선수명": "x", "팀명": "LG",
        "AVG": "0.100", "G": "1",
        "source_url": LEGACY_H_URL, "source_page": "1",
    })
    _write_good_root(tmp_path, extra_ps_h=[bad_row])
    with pytest.raises(mod.ExportError) as exc:
        mod.run_export(tmp_path, skip_archive=True)
    assert "invalid_postseason_series_id" in str(exc.value)


def test_postseason_rejects_G_exceeding_20(tmp_path):
    mislabel = _blank(LEGACY_H_FIELDS, {
        "season": "2026", "series_id": "7", "record_type": "hitting_legacy",
        "player_id": "999", "선수명": "x", "팀명": "LG",
        "AVG": "0.300", "G": "144",  # regular-season full-season mislabel
        "source_url": LEGACY_H_URL, "source_page": "1",
    })
    _write_good_root(tmp_path, extra_ps_h=[mislabel])
    with pytest.raises(mod.ExportError) as exc:
        mod.run_export(tmp_path, skip_archive=True)
    assert "postseason_G_exceeds_20" in str(exc.value)


def test_postseason_rejects_non_legacy_source_url(tmp_path):
    modern = _blank(LEGACY_H_FIELDS, {
        "season": "2026", "series_id": "7", "record_type": "hitting_legacy",
        "player_id": "999", "선수명": "x", "팀명": "LG",
        "AVG": "0.300", "G": "5",
        "source_url": "https://www.koreabaseball.com/Record/Player/HitterBasic/Basic1.aspx",
        "source_page": "1",
    })
    _write_good_root(tmp_path, extra_ps_h=[modern])
    with pytest.raises(mod.ExportError) as exc:
        mod.run_export(tmp_path, skip_archive=True)
    assert "non_legacy_source_url" in str(exc.value)


def test_expected_row_count_cross_check_catches_manifest_drift(tmp_path):
    # Manifest claims 5 rows for hitting_basic1 but the CSV has only 1.
    _write_good_root(tmp_path, task_count_override=5)
    with pytest.raises(mod.ExportError) as exc:
        mod.run_export(tmp_path, skip_archive=True)
    assert "task row count mismatch" in str(exc.value)


def test_export_refuses_when_root_manifest_not_passed(tmp_path):
    _write_good_root(tmp_path, root_passed=False)
    with pytest.raises(mod.ExportError) as exc:
        mod.run_export(tmp_path, skip_archive=True)
    assert "passed != true" in str(exc.value)


def test_export_refuses_when_manifest_has_issues(tmp_path):
    _write_good_root(tmp_path, ps_issues=[{"issue": "noncontiguous_pages"}])
    with pytest.raises(mod.ExportError) as exc:
        mod.run_export(tmp_path, skip_archive=True)
    assert "has 1 issues" in str(exc.value)


def test_export_refuses_when_daily_has_mismatches(tmp_path):
    _write_good_root(tmp_path, daily_mismatches=3)
    with pytest.raises(mod.ExportError) as exc:
        mod.run_export(tmp_path, skip_archive=True)
    assert "mismatches not empty" in str(exc.value)


def test_export_refuses_when_daily_completed_short(tmp_path):
    _write_good_root(tmp_path, daily_completed=10)
    with pytest.raises(mod.ExportError) as exc:
        mod.run_export(tmp_path, skip_archive=True)
    assert "completed 10 < 660" in str(exc.value)


def test_archive_excludes_raw_and_rejected(tmp_path):
    _write_good_root(tmp_path)
    # Plant raw and rejected content that MUST NOT appear in the archive.
    (tmp_path / "raw").mkdir()
    (tmp_path / "raw" / "evil.html").write_text("secret", encoding="utf-8")
    (tmp_path / "raw" / "evil.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    (tmp_path / "rejected-postseason-probe").mkdir()
    (tmp_path / "rejected-postseason-probe" / "probe.csv").write_text(
        "a,b\n1,2\n", encoding="utf-8")
    (tmp_path / "postseason" / "raw").mkdir()
    (tmp_path / "postseason" / "raw" / "x.html").write_text("x", encoding="utf-8")
    (tmp_path / ".env").write_text("SECRET=1\n", encoding="utf-8")

    mod.run_export(tmp_path, skip_archive=False)
    with zipfile.ZipFile(tmp_path / mod.ARCHIVE_NAME) as zf:
        names = zf.namelist()

    assert names == sorted(names), "archive member list must be sorted"
    for forbidden in (".env",):
        assert forbidden not in names
    for name in names:
        assert not name.startswith("raw/"), name
        assert not name.startswith("rejected"), name
        assert "/raw/" not in name, name
        assert "/rejected" not in name, name
        assert "evil" not in name and "probe" not in name, name

    # Required files present
    assert mod.UNIFIED_CSV in names
    assert f"postseason/{mod.PS_UNIFIED_CSV}" in names
    assert mod.EXPORT_README in names
    assert mod.EXPORT_SUMMARY in names


def test_archive_sha_matches_external_checksum(tmp_path):
    _write_good_root(tmp_path)
    result = mod.run_export(tmp_path, skip_archive=False)
    checksum_line = (tmp_path / mod.CHECKSUM_NAME).read_text(encoding="utf-8")
    assert result["archive"]["sha256"] in checksum_line
    assert mod.ARCHIVE_NAME in checksum_line
    # The sha is NOT embedded in the zipped copy of export-summary.json
    with zipfile.ZipFile(tmp_path / mod.ARCHIVE_NAME) as zf:
        summary_in_zip = json.loads(zf.read(mod.EXPORT_SUMMARY).decode("utf-8"))
    assert summary_in_zip["archive_sha256"] is None


def test_ps_cross_check_catches_mismatch_in_postseason_dir(tmp_path):
    """PS manifest complete_tasks are now cross-checked against CSVs under
    root/postseason/, not against root/. A PS task that lies about row
    counts must be caught even when a same-named CSV exists at the root."""
    # Plant a "root/hitting_legacy.csv" (regular) with DIFFERENT shape
    # (series 0, many rows) — must NOT be used for the PS cross-check.
    regular_legacy = [
        _blank(LEGACY_H_FIELDS, {
            "season": "2026", "series_id": "0",
            "record_type": "hitting_legacy",
            "player_id": str(1000 + i), "선수명": f"r{i}", "팀명": "LG",
            "AVG": "0.300", "G": "144",
            "source_url": LEGACY_H_URL, "source_page": "1",
        }) for i in range(50)
    ]
    _write_good_root(tmp_path)
    _write_csv(tmp_path / "hitting_legacy.csv", LEGACY_H_FIELDS, regular_legacy)

    # Inject a PS complete_tasks entry that claims 99 rows for series=7
    # but the actual postseason/hitting_legacy.csv (written by the fixture
    # from ps_h_rows default) has 1 row.
    ps_tasks = [
        {"category": "hitting_legacy", "year": 2026, "series": 7,
         "rows": 99, "pages": 1},
        {"category": "pitching_legacy", "year": 2026, "series": 7,
         "rows": 1, "pages": 1},
    ]
    (tmp_path / "postseason" / "collection-manifest.json").write_text(
        json.dumps({"passed": True, "issues": [], "complete_tasks": ps_tasks,
                    "source_files": []}), encoding="utf-8")

    with pytest.raises(mod.ExportError) as exc:
        mod.run_export(tmp_path, skip_archive=True)
    assert "[postseason] task row count mismatch" in str(exc.value)
    assert "manifest=99" in str(exc.value)


def test_missing_quality_report_rejected(tmp_path):
    _write_good_root(tmp_path, include_quality_report=False)
    with pytest.raises(mod.ExportError) as exc:
        mod.run_export(tmp_path, skip_archive=True)
    assert "quality-report.json" in str(exc.value)


def test_quality_report_zero_issue_false_rejected(tmp_path):
    _write_good_root(tmp_path, quality_zero_issue=False)
    with pytest.raises(mod.ExportError) as exc:
        mod.run_export(tmp_path, skip_archive=True)
    assert "zero_issue" in str(exc.value)


def test_quality_report_stale_counts_rejected(tmp_path):
    _write_good_root(tmp_path, quality_overrides={
        "zero_issue": True, "issues": [],
        "consolidated_counts": {"all_records": 999999},
        "outputs": {"all_records": {"rows": 999999, "columns": 10}},
        "source_counts": {"hitting_basic1": 1},
    })
    with pytest.raises(mod.ExportError) as exc:
        mod.run_export(tmp_path, skip_archive=True)
    assert "quality-report all_records rows" in str(exc.value)


def test_daily_false_games_match_rejected_even_with_empty_mismatches(tmp_path):
    # mismatches list wrongly empty, but one completed entry has games_match
    # false. The exporter must refuse.
    _write_good_root(tmp_path, daily_entry_overrides={
        0: {"games_match": False, "rows": 100, "expected_G": 144},
    })
    with pytest.raises(mod.ExportError) as exc:
        mod.run_export(tmp_path, skip_archive=True)
    assert "games_match" in str(exc.value)


def test_daily_wrong_series_rejected(tmp_path):
    _write_good_root(tmp_path, daily_series=7)
    with pytest.raises(mod.ExportError) as exc:
        mod.run_export(tmp_path, skip_archive=True)
    assert "series != 0" in str(exc.value)


def test_daily_csv_row_count_mismatch_rejected(tmp_path):
    # Report claims player 0 has 100 games; CSV omits them entirely.
    _write_good_root(tmp_path, daily_hitter_rows=[])
    with pytest.raises(mod.ExportError) as exc:
        mod.run_export(tmp_path, skip_archive=True)
    assert "csv rows" in str(exc.value)


def test_summary_derives_daily_rowcounts_from_csvs(tmp_path):
    _write_good_root(tmp_path)
    mod.run_export(tmp_path, skip_archive=True)
    summary = json.loads(
        (tmp_path / mod.EXPORT_SUMMARY).read_text(encoding="utf-8"))
    counts = summary["quality_checks"]["daily_rowcounts_by_kind"]
    # distinct_players matches the number of completed entries of each kind.
    assert counts["hitter"]["distinct_players"] == 330
    assert counts["pitcher"]["distinct_players"] == 330
    kind_split = summary["quality_checks"]["daily_completed_by_kind"]
    assert kind_split == {"hitter": 330, "pitcher": 330}


def test_ps_source_url_exact_host_required(tmp_path):
    # Mirror host that contains BasicOld.aspx but is NOT the official host.
    spoof = _blank(LEGACY_H_FIELDS, {
        "season": "2026", "series_id": "7", "record_type": "hitting_legacy",
        "player_id": "999", "선수명": "x", "팀명": "LG",
        "AVG": "0.200", "G": "3",
        "source_url": "https://evil.example.com/Record/Player/HitterBasic/BasicOld.aspx",
        "source_page": "1",
    })
    _write_good_root(tmp_path, extra_ps_h=[spoof])
    with pytest.raises(mod.ExportError) as exc:
        mod.run_export(tmp_path, skip_archive=True)
    assert "non_legacy_source_url" in str(exc.value)


def test_ps_pitcher_source_url_wrong_path_rejected(tmp_path):
    # Pitcher row that references the Hitter BasicOld page — even on the
    # official host, that mismatched path must be rejected.
    bad_path = _blank(LEGACY_P_FIELDS, {
        "season": "2026", "series_id": "7", "record_type": "pitching_legacy",
        "player_id": "999", "선수명": "x", "팀명": "LG",
        "ERA": "1.00", "G": "1", "IP": "3",
        "source_url": LEGACY_H_URL, "source_page": "1",
    })
    _write_good_root(tmp_path, extra_ps_p=[bad_path])
    with pytest.raises(mod.ExportError) as exc:
        mod.run_export(tmp_path, skip_archive=True)
    assert "non_legacy_source_url" in str(exc.value)


def test_ps_invalid_ip_cell_rejected(tmp_path):
    bad_ip = _blank(LEGACY_P_FIELDS, {
        "season": "2026", "series_id": "7", "record_type": "pitching_legacy",
        "player_id": "888", "선수명": "x", "팀명": "LG",
        "ERA": "1.50", "G": "1", "IP": "garbage",
        "source_url": LEGACY_P_URL, "source_page": "1",
    })
    _write_good_root(tmp_path, extra_ps_p=[bad_ip])
    with pytest.raises(mod.ExportError) as exc:
        mod.run_export(tmp_path, skip_archive=True)
    assert "invalid_IP" in str(exc.value)


def test_ps_blank_and_dash_ip_accepted(tmp_path):
    """IP = "" or "-" is allowed (position player relief appearance etc)
    — only non-blank, non-'-' unparseable cells must reject."""
    dash_ip = _blank(LEGACY_P_FIELDS, {
        "season": "2026", "series_id": "7", "record_type": "pitching_legacy",
        "player_id": "777", "선수명": "x", "팀명": "LG",
        "ERA": "0.00", "G": "1", "IP": "-",
        "source_url": LEGACY_P_URL, "source_page": "1",
    })
    _write_good_root(tmp_path, extra_ps_p=[dash_ip])
    mod.run_export(tmp_path, skip_archive=True)  # must not raise


def test_regular_unknown_record_type_rejected(tmp_path):
    sneaky = _blank(ALL_RECORDS_FIELDS, {
        "record_type": "unknown_thing", "season": "2026", "series_id": "0",
        "player_id": "501", "팀명": "LG", "선수명": "x",
    })
    _write_good_root(tmp_path, extra_all_rows=[sneaky])
    with pytest.raises(mod.ExportError) as exc:
        mod.run_export(tmp_path, skip_archive=True)
    assert "unknown_record_type" in str(exc.value)


def test_regular_empty_player_id_rejected(tmp_path):
    sneaky = _blank(ALL_RECORDS_FIELDS, {
        "record_type": "hitter_season", "season": "2026", "series_id": "0",
        "player_id": "", "팀명": "LG", "선수명": "x",
    })
    _write_good_root(tmp_path, extra_all_rows=[sneaky])
    with pytest.raises(mod.ExportError) as exc:
        mod.run_export(tmp_path, skip_archive=True)
    assert "empty_player_id" in str(exc.value)


def test_regular_non_numeric_season_rejected(tmp_path):
    sneaky = _blank(ALL_RECORDS_FIELDS, {
        "record_type": "hitter_season", "season": "abcd", "series_id": "0",
        "player_id": "502", "팀명": "LG", "선수명": "x",
    })
    _write_good_root(tmp_path, extra_all_rows=[sneaky])
    with pytest.raises(mod.ExportError) as exc:
        mod.run_export(tmp_path, skip_archive=True)
    assert "non_numeric_season" in str(exc.value)


def test_archive_includes_fielding_repair_report_when_present(tmp_path):
    _write_good_root(tmp_path, write_fielding_repair_report=True)
    mod.run_export(tmp_path, skip_archive=False)
    with zipfile.ZipFile(tmp_path / mod.ARCHIVE_NAME) as zf:
        names = zf.namelist()
    assert "fielding-repair-report.json" in names


def test_archive_omits_fielding_repair_report_when_absent(tmp_path):
    _write_good_root(tmp_path, write_fielding_repair_report=False)
    mod.run_export(tmp_path, skip_archive=False)
    with zipfile.ZipFile(tmp_path / mod.ARCHIVE_NAME) as zf:
        names = zf.namelist()
    assert "fielding-repair-report.json" not in names


def test_regular_row_with_bogus_series_id_is_rejected(tmp_path):
    # If root all_records has a non-zero series_id (shouldn't happen in
    # practice), the exporter refuses rather than silently passing it through.
    sneaky = _blank(ALL_RECORDS_FIELDS, {
        "record_type": "hitter_season", "season": "2026", "series_id": "7",
        "player_id": "500", "팀명": "LG", "선수명": "x",
        "AVG": "0.300", "G": "5",
    })
    _write_good_root(tmp_path, extra_all_rows=[sneaky])
    # Manifest row count still matches (we only populated hitting_basic1
    # from the regular row), so this reaches the unified build step.
    with pytest.raises(mod.ExportError) as exc:
        mod.run_export(tmp_path, skip_archive=True)
    assert "unexpected_series_id" in str(exc.value)


@pytest.mark.parametrize('second_sequence,valid', [('2', True), ('1', False)])
def test_daily_doubleheader_uses_source_occurrence_in_key(tmp_path, monkeypatch, second_sequence, valid):
    monkeypatch.setattr(mod, 'MIN_DAILY_COMPLETED', 2)
    _write_good_root(tmp_path, daily_completed=2,
                     daily_entry_overrides={0: {'rows': 2, 'expected_G': 2},
                                            1: {'rows': 1, 'expected_G': 1}})
    _write_csv(tmp_path / 'hitter_games_2026.csv',
               ['player_id', 'game_date', 'same_date_sequence'],
               [{'player_id': '0', 'game_date': '2026-04-01', 'same_date_sequence': '1'},
                {'player_id': '0', 'game_date': '2026-04-01', 'same_date_sequence': second_sequence}])
    daily = json.loads((tmp_path / 'daily-quality-2026.json').read_text(encoding='utf-8'))
    errors = mod._validate_daily(daily, tmp_path)
    assert (not errors) == valid
