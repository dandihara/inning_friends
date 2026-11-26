"""Tests for scripts/summarize_kbo_careers.py.

Focus on the maths that would silently corrupt downstream reporting:
- rates (AVG/SLG/OBP/OPS/ERA/WHIP) must be RECOMPUTED from summed counts,
  not summed from per-season rate values;
- a player with multiple same-season team stints must ABORT (ambiguous);
- missing counting columns leave rates blank and are listed in
  `incomplete_count_columns`, never silently zeroed.
"""
from __future__ import annotations

import csv
import importlib.util
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "summarize_kbo_careers.py"
COLLECT = ROOT / "scripts" / "collect_kbo_records.py"


def _import_summarize():
    sys.path.insert(0, str(ROOT / "scripts"))
    spec = importlib.util.spec_from_file_location("summarize_kbo_careers", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def _write_hitter_seasons(root: Path, rows):
    cols = sorted({k for r in rows for k in r})
    with (root / "hitter_seasons.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def _run(root: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(root)],
        capture_output=True, text=True, cwd=str(ROOT),
    )


def test_career_rates_recomputed_from_summed_counts(tmp_path: Path):
    # Two seasons with different AVGs; career AVG must be total H / total AB,
    # not the average of per-season AVGs.
    _write_hitter_seasons(tmp_path, [
        {"season": "2023", "series_id": "0", "player_id": "1", "선수명": "A",
         "팀명": "LG", "G": "100", "PA": "400", "AB": "350", "R": "50",
         "H": "100", "2B": "20", "3B": "2", "HR": "10", "TB": "154",
         "RBI": "50", "SAC": "0", "SF": "5", "SB": "5", "CS": "1",
         "BB": "40", "IBB": "0", "HBP": "5", "SO": "60", "GDP": "5", "E": "3"},
        {"season": "2024", "series_id": "0", "player_id": "1", "선수명": "A",
         "팀명": "LG", "G": "120", "PA": "500", "AB": "450", "R": "80",
         "H": "180", "2B": "30", "3B": "4", "HR": "20", "TB": "278",
         "RBI": "90", "SAC": "0", "SF": "5", "SB": "10", "CS": "2",
         "BB": "40", "IBB": "0", "HBP": "5", "SO": "90", "GDP": "5", "E": "5"},
    ])
    result = _run(tmp_path)
    assert result.returncode == 0, result.stderr

    with (tmp_path / "hitter_career_totals.csv").open("r", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 1
    r = rows[0]
    assert r["H"] == "280" and r["AB"] == "800"
    # AVG = 280/800 = 0.35, NOT (0.286+0.4)/2
    assert abs(float(r["AVG"]) - 0.35) < 1e-6
    # SLG = (154+278)/800 = 0.54
    assert abs(float(r["SLG"]) - (432 / 800)) < 1e-6
    # OBP = (H+BB+HBP)/(AB+BB+HBP+SF) = (280+80+10)/(800+80+10+10)=370/900
    assert abs(float(r["OBP"]) - (370 / 900)) < 1e-6
    assert abs(float(r["OPS"]) - (float(r["OBP"]) + float(r["SLG"]))) < 1e-6
    assert r["season_count"] == "2"
    assert r["first_season"] == "2023" and r["last_season"] == "2024"
    assert r["incomplete_count_columns"] == ""


def test_career_aggregation_refuses_ambiguous_team_stints(tmp_path: Path):
    # Same (season, player_id) on two teams — summing would double-count or
    # pick arbitrarily. Must abort the whole script.
    _write_hitter_seasons(tmp_path, [
        {"season": "2024", "series_id": "0", "player_id": "1", "선수명": "A",
         "팀명": "LG", "G": "60", "PA": "250", "AB": "220", "H": "60",
         "AB_dup": ""},
        {"season": "2024", "series_id": "0", "player_id": "1", "선수명": "A",
         "팀명": "두산", "G": "60", "PA": "240", "AB": "210", "H": "55",
         "AB_dup": ""},
    ])
    result = _run(tmp_path)
    assert result.returncode != 0
    assert "Ambiguous" in (result.stderr + result.stdout)


def test_incomplete_count_columns_leaves_rates_blank(tmp_path: Path):
    # SF missing for one season → OBP must be blank and SF listed as incomplete.
    _write_hitter_seasons(tmp_path, [
        {"season": "2023", "series_id": "0", "player_id": "1", "선수명": "A",
         "팀명": "LG", "G": "100", "PA": "400", "AB": "350", "H": "100",
         "TB": "150", "BB": "40", "HBP": "5", "SO": "60", "SF": "",
         "2B": "10", "3B": "2", "HR": "10", "RBI": "40", "SAC": "0",
         "SB": "0", "CS": "0", "IBB": "0", "GDP": "0", "E": "0", "R": "0"},
    ])
    result = _run(tmp_path)
    assert result.returncode == 0, result.stderr
    with (tmp_path / "hitter_career_totals.csv").open("r", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    assert rows[0]["OBP"] == ""
    assert rows[0]["OPS"] == ""
    # AVG and SLG only depend on H,AB,TB — all present — must still compute.
    assert float(rows[0]["AVG"]) > 0
    assert float(rows[0]["SLG"]) > 0
    assert "SF" in rows[0]["incomplete_count_columns"].split(",")


def test_pitcher_era_whip_from_outs(tmp_path: Path):
    # ERA = 27*ER/outs, WHIP = 3*(H+BB)/outs — recomputed, not averaged.
    cols = ["season", "series_id", "player_id", "선수명", "팀명",
            "G", "W", "L", "SV", "HLD", "ip_outs", "H", "HR", "BB", "HBP",
            "SO", "R", "ER", "CG", "SHO", "QS", "BSV", "TBF", "NP",
            "2B", "3B", "SAC", "SF", "IBB", "WP", "BK"]
    rows = [{c: "0" for c in cols} for _ in range(2)]
    for i, (season, outs, er, h, bb) in enumerate((
        ("2023", "300", "30", "80", "20"),
        ("2024", "600", "90", "180", "40"),
    )):
        rows[i].update({"season": season, "series_id": "0", "player_id": "1",
                        "선수명": "B", "팀명": "LG",
                        "ip_outs": outs, "ER": er, "H": h, "BB": bb})
    with (tmp_path / "pitcher_seasons.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    result = _run(tmp_path)
    assert result.returncode == 0, result.stderr
    with (tmp_path / "pitcher_career_totals.csv").open("r", encoding="utf-8-sig") as f:
        p = list(csv.DictReader(f))[0]
    # outs=900, ER=120, H=260, BB=60
    assert abs(float(p["ERA"]) - (27 * 120 / 900)) < 1e-6
    assert abs(float(p["WHIP"]) - (3 * (260 + 60) / 900)) < 1e-6
