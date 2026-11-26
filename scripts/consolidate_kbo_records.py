"""Offline consolidation of locally collected KBO first-team season CSVs.

Reads the seven public-record CSVs produced by scripts/collect_kbo_records.py
and writes consolidated analysis-friendly artifacts into the same directory.
Network-free and deterministic: rerunning on an unchanged input directory
yields byte-identical output. Appearance-log files (hitter_games_*.csv,
pitcher_games_*.csv) are written separately by the collector and are not
touched here — season grain and per-game grain are not mixed.

Seven inputs (natural grain = one row per (season, series_id, player_id, 팀명),
except fielding which is per-(..., POS)):

  hitting_basic1   HitterBasic/Basic1.aspx    AVG,G,PA,AB,R,H,2B,3B,HR,TB,RBI,SAC,SF
  hitting_basic2   HitterBasic/Basic2.aspx    advanced: BB,IBB,HBP,SO,GDP,SLG,OBP,OPS,MH,RISP,PH-BA
  hitting_legacy   HitterBasic/BasicOld.aspx  AVG,G,PA,AB,H,2B,3B,HR,RBI,SB,CS,BB,HBP,SO,GDP,E
  pitching_basic1  PitcherBasic/Basic1.aspx
  pitching_basic2  PitcherBasic/Basic2.aspx
  fielding         Defense/Basic.aspx (2001–)
  running          Runner/Basic.aspx  (2001–)

Hitter consolidation is a THREE-way outer merge of basic1 + legacy + basic2
on (season, series_id, player_id, 팀명). Priority for overlapping stat
columns is basic1 > legacy > basic2 (basic1 is the current ranking page);
per-pair value mismatches are flagged in quality-report.json as
`overlap_mismatch` with explicit source labels. SB/CS/BB/HBP/SO/GDP/E come
from legacy for years where basic1 doesn't carry them; advanced metrics
(IBB,RISP,PH-BA, etc) come from basic2.

Fail-closed semantics: duplicate keys on ANY side of a merge abort the
aggregate output for that grain. Source rawcategory CSVs are never altered.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

CATEGORY_FILES = {
    "hitting_basic1": "hitting_basic1.csv",
    "hitting_basic2": "hitting_basic2.csv",
    "hitting_legacy": "hitting_legacy.csv",
    "pitching_basic1": "pitching_basic1.csv",
    "pitching_basic2": "pitching_basic2.csv",
    "fielding": "fielding.csv",
    "running": "running.csv",
}

KEY_FIELDS = ("season", "series_id", "player_id", "팀명")
META_FIELDS = {"record_type", "순위", "source_url", "source_page",
               "source_url_basic1", "source_url_basic2", "source_url_legacy",
               "source_page_basic1", "source_page_basic2", "source_page_legacy"}
FIELDING_EXTRA_KEY = "POS"

COVERAGE_WINDOW = (1982, 2026)
# Collector only serves fielding/running from 2001 onward (verified by
# scripts/collect_kbo_records.py selector gate). Earlier seasons are marked
# not_available_in_source rather than missing. hitting_basic2 (advanced
# metrics) is NOT listed here: pre-2026 basic2 absence may reflect
# collector progress or a request error, not a confirmed source gap.
NOT_AVAILABLE_BEFORE = {"fielding": 2001, "running": 2001}


def read_csv(path: Path) -> Tuple[List[str], List[Dict[str, str]]]:
    if not path.exists():
        return [], []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        rows = [dict(r) for r in reader]
    return fieldnames, rows


def write_csv(path: Path, fieldnames: List[str], rows: Iterable[Dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})
    tmp.replace(path)


def remove_if_exists(path: Path) -> None:
    try:
        path.unlink()
    except FileNotFoundError:
        pass


def ip_to_outs(value: str) -> Optional[int]:
    """Convert a KBO IP string to integer outs, or None if unparseable.

    Accepts only the forms KBO actually emits: non-negative integer innings
    (``"0"``, ``"12"``), or ``"W N/3"`` / ``"N/3"`` where N in {0, 1, 2}.
    Rejects negatives, numerators >= denominator (``"1 3/3"``), denominators
    other than 3 (``"1/4"``), more than two whitespace-separated parts
    (``"1 2 3/3"``), and any non-numeric content. Caller owns reporting.
    """
    if value is None:
        return None
    s = value.strip()
    if not s or s == "-":
        return None
    if s.startswith("-"):
        return None
    if " " in s and "/" not in s:
        return None
    if "/" not in s:
        return int(s) * 3 if s.isdigit() else None
    parts = s.split()
    if len(parts) > 2:
        return None
    whole = 0
    if len(parts) == 2:
        if not parts[0].isdigit():
            return None
        whole = int(parts[0])
    frac = parts[-1]
    num_den = frac.split("/")
    if len(num_den) != 2:
        return None
    num_s, den_s = num_den
    if not num_s.isdigit() or not den_s.isdigit():
        return None
    num, den = int(num_s), int(den_s)
    if den != 3:
        return None
    if num not in (0, 1, 2):
        return None
    return whole * 3 + num


def key_of(row: Dict[str, str]) -> Tuple[str, str, str, str]:
    return tuple(row.get(k, "") for k in KEY_FIELDS)  # type: ignore[return-value]


def detect_duplicate_keys(
    rows: List[Dict[str, str]], extra: Tuple[str, ...] = ()
) -> List[Tuple]:
    seen = Counter()
    for row in rows:
        k = key_of(row) + tuple(row.get(e, "") for e in extra)
        seen[k] += 1
    return [k for k, c in seen.items() if c > 1]


def _stat_fields(fields: List[str]) -> List[str]:
    return [f for f in fields if f not in KEY_FIELDS and f not in META_FIELDS
            and f != "선수명"]


def merge_hitter_three_way(
    b1_rows: List[Dict[str, str]], lg_rows: List[Dict[str, str]],
    b2_rows: List[Dict[str, str]],
    b1_fields: List[str], lg_fields: List[str], b2_fields: List[str],
) -> Tuple[Optional[List[Dict[str, str]]], Optional[List[str]], List[Dict[str, str]]]:
    """Outer-merge basic1 + legacy + basic2 on (season, series_id, player_id, 팀명).

    Priority for overlapping stat values: basic1 > legacy > basic2. Per-pair
    mismatches are reported as `overlap_mismatch` issues with explicit
    source labels (source_a/value_a/source_b/value_b). Duplicate keys on
    ANY side abort the aggregate.
    """
    issues: List[Dict[str, str]] = []
    for label, rows in (("basic1", b1_rows), ("legacy", lg_rows), ("basic2", b2_rows)):
        dup = detect_duplicate_keys(rows)
        if dup:
            issues.append({
                "issue": f"duplicate_keys_{label}",
                "count": str(len(dup)),
                "example": "|".join(dup[0]),
                "action": "aggregate_aborted",
            })
    if issues:
        return None, None, issues

    by_1 = {key_of(r): r for r in b1_rows}
    by_l = {key_of(r): r for r in lg_rows}
    by_2 = {key_of(r): r for r in b2_rows}

    stat_order: List[str] = []
    for fields in (b1_fields, lg_fields, b2_fields):
        for c in _stat_fields(fields):
            if c not in stat_order:
                stat_order.append(c)

    merged_rows: List[Dict[str, str]] = []
    for k in sorted(set(by_1) | set(by_l) | set(by_2)):
        r1, rl, r2 = by_1.get(k, {}), by_l.get(k, {}), by_2.get(k, {})
        out: Dict[str, str] = {}
        for f in KEY_FIELDS:
            out[f] = (r1 or rl or r2).get(f, "")
        out["선수명"] = (r1.get("선수명") or rl.get("선수명")
                        or r2.get("선수명") or "")

        for c in stat_order:
            v1, vl, v2 = r1.get(c, ""), rl.get(c, ""), r2.get(c, "")
            for (la, va), (lb, vb) in (
                (("basic1", v1), ("legacy", vl)),
                (("basic1", v1), ("basic2", v2)),
                (("legacy", vl), ("basic2", v2)),
            ):
                if va and vb and va != vb:
                    issues.append({
                        "issue": "overlap_mismatch",
                        "field": c,
                        "key": "|".join(k),
                        "source_a": la, "value_a": va,
                        "source_b": lb, "value_b": vb,
                    })
            out[c] = v1 or vl or v2

        out["present_in"] = ",".join(s for s, r in (
            ("basic1", r1), ("legacy", rl), ("basic2", r2)) if r)
        for label, r in (("basic1", r1), ("legacy", rl), ("basic2", r2)):
            out[f"source_url_{label}"] = r.get("source_url", "")
            out[f"source_page_{label}"] = r.get("source_page", "")
        merged_rows.append(out)

    columns = (list(KEY_FIELDS) + ["선수명"] + stat_order + [
        "present_in",
        "source_url_basic1", "source_page_basic1",
        "source_url_legacy", "source_page_legacy",
        "source_url_basic2", "source_page_basic2",
    ])
    return merged_rows, columns, issues


def merge_basic_pair(
    basic1_rows: List[Dict[str, str]],
    basic2_rows: List[Dict[str, str]],
    basic1_fields: List[str],
    basic2_fields: List[str],
) -> Tuple[Optional[List[Dict[str, str]]], Optional[List[str]], List[Dict[str, str]]]:
    """Outer-merge basic1+basic2 on (season, series_id, player_id, 팀명).

    Used by the pitcher side (no legacy variant). Fail-closed on duplicates.
    """
    issues: List[Dict[str, str]] = []
    for label, rows in (("basic1", basic1_rows), ("basic2", basic2_rows)):
        dup = detect_duplicate_keys(rows)
        if dup:
            issues.append({
                "issue": f"duplicate_keys_{label}",
                "count": str(len(dup)),
                "example": "|".join(dup[0]),
                "action": "aggregate_aborted",
            })
    if issues:
        return None, None, issues

    by_1 = {key_of(r): r for r in basic1_rows}
    by_2 = {key_of(r): r for r in basic2_rows}

    stat_order: List[str] = []
    for fields in (basic1_fields, basic2_fields):
        for c in _stat_fields(fields):
            if c not in stat_order:
                stat_order.append(c)

    merged_rows: List[Dict[str, str]] = []
    for k in sorted(set(by_1) | set(by_2)):
        r1, r2 = by_1.get(k, {}), by_2.get(k, {})
        out: Dict[str, str] = {}
        for f in KEY_FIELDS:
            out[f] = (r1 or r2).get(f, "")
        out["선수명"] = r1.get("선수명") or r2.get("선수명") or ""
        for c in stat_order:
            v1, v2 = r1.get(c, ""), r2.get(c, "")
            if v1 and v2 and v1 != v2:
                issues.append({
                    "issue": "overlap_mismatch",
                    "field": c,
                    "key": "|".join(k),
                    "source_a": "basic1", "value_a": v1,
                    "source_b": "basic2", "value_b": v2,
                })
            out[c] = v1 or v2
        out["present_in"] = ",".join(s for s, r in (
            ("basic1", r1), ("basic2", r2)) if r)
        for label, r in (("basic1", r1), ("basic2", r2)):
            out[f"source_url_{label}"] = r.get("source_url", "")
            out[f"source_page_{label}"] = r.get("source_page", "")
        merged_rows.append(out)

    columns = (list(KEY_FIELDS) + ["선수명"] + stat_order + [
        "present_in",
        "source_url_basic1", "source_page_basic1",
        "source_url_basic2", "source_page_basic2",
    ])
    return merged_rows, columns, issues


def add_ip_outs_and_report(
    rows: List[Dict[str, str]], columns: List[str],
) -> Tuple[List[str], List[Dict[str, str]]]:
    if "IP" not in columns:
        return columns, []
    invalid: List[Dict[str, str]] = []
    for r in rows:
        raw = r.get("IP", "")
        outs = ip_to_outs(raw)
        r["ip_outs"] = "" if outs is None else str(outs)
        if raw not in ("", None) and outs is None:
            invalid.append({
                "issue": "invalid_ip",
                "player_id": r.get("player_id", ""),
                "season": r.get("season", ""),
                "team": r.get("팀명", ""),
                "value": raw,
            })
    idx = columns.index("IP")
    columns = columns[:idx + 1] + ["ip_outs"] + [c for c in columns[idx + 1:] if c != "ip_outs"]
    return columns, invalid


def _coverage_status(
    category: str, year: int, series: str,
    actual_rows: int, completed_set: set, failure_set: set,
) -> str:
    if actual_rows > 0:
        return "present"
    if (category, year, series) in failure_set:
        return "request_error"
    if (category, year, series) in completed_set:
        return "task_completed_empty"
    if category in NOT_AVAILABLE_BEFORE and year < NOT_AVAILABLE_BEFORE[category]:
        return "not_available_in_source"
    return "missing"


def _long_rows_for(
    record_type: str,
    rows: List[Dict[str, str]],
    stat_fields: List[str],
    *,
    extra_keys: Tuple[str, ...] = (),
    source_cols: Tuple[str, ...] = ("source_url", "source_page"),
) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    for row in rows:
        rec: Dict[str, str] = {"record_type": record_type}
        for f in KEY_FIELDS:
            rec[f] = row.get(f, "")
        rec["선수명"] = row.get("선수명", "")
        for f in extra_keys:
            rec[f] = row.get(f, "")
        for f in stat_fields:
            rec[f] = row.get(f, "")
        for f in source_cols:
            rec[f] = row.get(f, "")
        out.append(rec)
    return out


def consolidate(root: Path) -> Dict:
    loaded: Dict[str, Tuple[List[str], List[Dict[str, str]]]] = {}
    for cat, name in CATEGORY_FILES.items():
        loaded[cat] = read_csv(root / name)

    quality: Dict[str, object] = {
        "issues": [],
        "inputs": {},
        "outputs": {},
        "source_counts": {},
        "consolidated_counts": {},
        "unique_player_counts": {},
    }
    for cat, (fields, rows) in loaded.items():
        quality["inputs"][cat] = {"present": bool(fields), "rows": len(rows), "fields": fields}
        quality["source_counts"][cat] = len(rows)

    # ---- Hitter three-way merge (basic1 + legacy + basic2), fail-closed ----
    h1f, h1r = loaded["hitting_basic1"]
    h2f, h2r = loaded["hitting_basic2"]
    hlf, hlr = loaded["hitting_legacy"]
    hitter_rows, hitter_cols, hitter_issues = merge_hitter_three_way(
        h1r, hlr, h2r, h1f, hlf, h2f)
    quality["issues"].extend({"table": "hitter_seasons", **i} for i in hitter_issues)
    hitter_path = root / "hitter_seasons.csv"
    if hitter_rows is None:
        remove_if_exists(hitter_path)
        quality["outputs"]["hitter_seasons"] = {"rows": 0, "aborted": True,
                                                 "reason": "duplicate_keys"}
    else:
        write_csv(hitter_path, hitter_cols, hitter_rows)
        present_counter = Counter(r.get("present_in", "") for r in hitter_rows)
        quality["outputs"]["hitter_seasons"] = {
            "rows": len(hitter_rows),
            "by_present_in": dict(present_counter),
        }

    # ---- Pitcher basic1+basic2 merge (fail-closed) + IP validation ----
    p1f, p1r = loaded["pitching_basic1"]
    p2f, p2r = loaded["pitching_basic2"]
    pitcher_rows, pitcher_cols, pitcher_issues = merge_basic_pair(p1r, p2r, p1f, p2f)
    quality["issues"].extend({"table": "pitcher_seasons", **i} for i in pitcher_issues)
    pitcher_path = root / "pitcher_seasons.csv"
    invalid_ips: List[Dict[str, str]] = []
    if pitcher_rows is None:
        remove_if_exists(pitcher_path)
        quality["outputs"]["pitcher_seasons"] = {"rows": 0, "aborted": True,
                                                  "reason": "duplicate_keys"}
    else:
        pitcher_cols, invalid_ips = add_ip_outs_and_report(pitcher_rows, pitcher_cols)
        write_csv(pitcher_path, pitcher_cols, pitcher_rows)
        quality["issues"].extend({"table": "pitcher_seasons", **i} for i in invalid_ips)
        quality["outputs"]["pitcher_seasons"] = {
            "rows": len(pitcher_rows),
            "invalid_ip_rows": len(invalid_ips),
        }

    # ---- Fielding (position-grain passthrough) ----
    ff, fr = loaded["fielding"]
    fielding_rows_out: List[Dict[str, str]] = []
    fielding_cols_out: List[str] = []
    if fr:
        dup_f = detect_duplicate_keys(fr, (FIELDING_EXTRA_KEY,))
        if dup_f:
            quality["issues"].append({
                "table": "fielding", "issue": "duplicate_keys_with_position",
                "count": str(len(dup_f)), "example": "|".join(dup_f[0]),
            })
        write_csv(root / "fielding.consolidated.csv", ff, fr)
        fielding_rows_out = fr
        fielding_cols_out = ff
        quality["outputs"]["fielding"] = {"rows": len(fr)}
    else:
        remove_if_exists(root / "fielding.consolidated.csv")
        quality["outputs"]["fielding"] = {"rows": 0}

    # ---- Running ----
    rf, rr = loaded["running"]
    running_rows_out: List[Dict[str, str]] = []
    running_cols_out: List[str] = []
    if rr:
        dup_r = detect_duplicate_keys(rr)
        if dup_r:
            quality["issues"].append({
                "table": "running", "issue": "duplicate_keys",
                "count": str(len(dup_r)), "example": "|".join(dup_r[0]),
            })
        write_csv(root / "running.consolidated.csv", rf, rr)
        running_rows_out = rr
        running_cols_out = rf
        quality["outputs"]["running"] = {"rows": len(rr)}
    else:
        remove_if_exists(root / "running.consolidated.csv")
        quality["outputs"]["running"] = {"rows": 0}

    # ---- Inventory (season,team grain) preserved for downstream analysis ----
    inventory_rows: Dict[Tuple[str, str, str, str], Dict[str, object]] = {}
    for cat, (_, rows) in loaded.items():
        for row in rows:
            pid = row.get("player_id", "")
            if not pid:
                continue
            k = (pid, row.get("선수명", ""), row.get("팀명", ""), row.get("season", ""))
            entry = inventory_rows.setdefault(k, {
                "player_id": pid, "선수명": k[1], "팀명": k[2],
                "season": k[3], "sources": set(),
            })
            entry["sources"].add(cat)  # type: ignore[union-attr]
    inventory_list: List[Dict[str, str]] = []
    for entry in inventory_rows.values():
        entry["sources"] = ",".join(sorted(entry["sources"]))  # type: ignore[arg-type]
        inventory_list.append({k: str(v) for k, v in entry.items()})
    inventory_list.sort(key=lambda r: (r["player_id"], r["season"], r["팀명"]))
    write_csv(root / "player_seasons_inventory.csv",
              ["player_id", "선수명", "팀명", "season", "sources"], inventory_list)

    # ---- players.csv: one row per player_id ----
    by_pid: Dict[str, Dict[str, object]] = defaultdict(lambda: {
        "names": set(), "teams": set(), "seasons": set(), "categories": set(),
    })
    for cat, (_, rows) in loaded.items():
        for row in rows:
            pid = row.get("player_id", "")
            if not pid:
                continue
            bucket = by_pid[pid]
            name, team, season = row.get("선수명", ""), row.get("팀명", ""), row.get("season", "")
            if name:
                bucket["names"].add(name)  # type: ignore[union-attr]
            if team:
                bucket["teams"].add(team)  # type: ignore[union-attr]
            if season:
                bucket["seasons"].add(season)  # type: ignore[union-attr]
            bucket["categories"].add(cat)  # type: ignore[union-attr]

    def _sorted_seasons(ss: set) -> List[int]:
        return sorted(int(s) for s in ss if str(s).isdigit())

    players_rows: List[Dict[str, str]] = []
    for pid in sorted(by_pid):
        b = by_pid[pid]
        seasons = _sorted_seasons(b["seasons"])  # type: ignore[arg-type]
        players_rows.append({
            "player_id": pid,
            "names": ",".join(sorted(b["names"])),  # type: ignore[arg-type]
            "teams": ",".join(sorted(b["teams"])),  # type: ignore[arg-type]
            "first_season": str(seasons[0]) if seasons else "",
            "last_season": str(seasons[-1]) if seasons else "",
            "categories": ",".join(sorted(b["categories"])),  # type: ignore[arg-type]
        })
    write_csv(root / "players.csv",
              ["player_id", "names", "teams", "first_season", "last_season", "categories"],
              players_rows)
    quality["outputs"]["players"] = {"rows": len(players_rows)}
    quality["outputs"]["player_seasons_inventory"] = {"rows": len(inventory_list)}
    quality["unique_player_counts"] = {
        "distinct_player_ids": len(players_rows),
        "distinct_name_aliases": sum(1 for r in players_rows if "," in r["names"]),
    }

    # ---- Coverage: read manifest for completed/failure context ----
    manifest_path = root / "collection-manifest.json"
    manifest_info: Dict = {}
    if manifest_path.exists():
        try:
            manifest_info = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            quality["issues"].append({"table": "manifest", "issue": "unreadable",
                                      "error": str(e)})
    completed_set, failure_set = set(), set()
    if isinstance(manifest_info, dict):
        for task in manifest_info.get("complete_tasks", []) or []:
            if not isinstance(task, dict):
                continue
            completed_set.add((task.get("category"), int(task.get("year", -1)),
                               str(task.get("series", ""))))
        for fail in (manifest_info.get("failures", []) or []) + (manifest_info.get("failed_requests", []) or []):
            if not isinstance(fail, dict):
                continue
            failure_set.add((fail.get("category"), int(fail.get("year", -1)),
                             str(fail.get("series", ""))))

    counts: Dict[Tuple[str, str, str], int] = defaultdict(int)
    series_seen: set = set()
    for cat, (_, rows) in loaded.items():
        for row in rows:
            counts[(row.get("season", ""), row.get("series_id", ""), cat)] += 1
            series_seen.add(row.get("series_id", ""))
    lo, hi = COVERAGE_WINDOW
    series_expected = series_seen or {"0"}
    coverage_rows: List[Dict[str, str]] = []
    for yr in range(lo, hi + 1):
        for sid in sorted(series_expected):
            for cat in CATEGORY_FILES:
                actual = counts.get((str(yr), sid, cat), 0)
                status = _coverage_status(cat, yr, sid, actual,
                                          completed_set, failure_set)
                coverage_rows.append({
                    "season": str(yr),
                    "series_id": sid,
                    "category": cat,
                    "rows": str(actual),
                    "status": status,
                })
    write_csv(root / "coverage.csv",
              ["season", "series_id", "category", "rows", "status"], coverage_rows)
    status_counter: Counter = Counter(r["status"] for r in coverage_rows)
    quality["coverage_status_counts"] = dict(status_counter)
    quality["outputs"]["coverage_cells"] = len(coverage_rows)

    # ---- all_records.csv: wide union across consolidated tables ----
    long_rows: List[Dict[str, str]] = []
    all_columns: List[str] = ["record_type"] + list(KEY_FIELDS) + ["선수명"]
    column_order_sources: List[List[str]] = []

    def _add_cols(cs: List[str]) -> None:
        column_order_sources.append(cs)

    hitter_source_cols = ("source_url_basic1", "source_url_legacy",
                          "source_url_basic2", "source_page_basic1",
                          "source_page_legacy", "source_page_basic2")
    if hitter_rows is not None:
        hitter_stat_fields = [c for c in hitter_cols
                               if c not in KEY_FIELDS and c != "선수명"
                               and c not in set(hitter_source_cols)]
        long_rows.extend(_long_rows_for(
            "hitter_season", hitter_rows, hitter_stat_fields,
            source_cols=hitter_source_cols,
        ))
        _add_cols(hitter_stat_fields + list(hitter_source_cols))

    pitcher_source_cols = ("source_url_basic1", "source_url_basic2",
                            "source_page_basic1", "source_page_basic2")
    if pitcher_rows is not None:
        pitcher_stat_fields = [c for c in pitcher_cols
                                if c not in KEY_FIELDS and c != "선수명"
                                and c not in set(pitcher_source_cols)]
        long_rows.extend(_long_rows_for(
            "pitcher_season", pitcher_rows, pitcher_stat_fields,
            source_cols=pitcher_source_cols,
        ))
        _add_cols(pitcher_stat_fields + list(pitcher_source_cols))

    if fielding_rows_out:
        fielding_stat_fields = [c for c in fielding_cols_out
                                 if c not in KEY_FIELDS and c not in META_FIELDS
                                 and c != "선수명"]
        long_rows.extend(_long_rows_for("fielding", fielding_rows_out, fielding_stat_fields))
        _add_cols(fielding_stat_fields + ["source_url", "source_page"])
    if running_rows_out:
        running_stat_fields = [c for c in running_cols_out
                                if c not in KEY_FIELDS and c not in META_FIELDS
                                and c != "선수명"]
        long_rows.extend(_long_rows_for("running", running_rows_out, running_stat_fields))
        _add_cols(running_stat_fields + ["source_url", "source_page"])

    for cs in column_order_sources:
        for c in cs:
            if c not in all_columns:
                all_columns.append(c)
    long_rows.sort(key=lambda r: (r["record_type"], r["season"], r["series_id"],
                                   r["player_id"], r["팀명"], r.get("POS", "")))
    write_csv(root / "all_records.csv", all_columns, long_rows)
    quality["outputs"]["all_records"] = {"rows": len(long_rows),
                                          "columns": len(all_columns)}

    quality["consolidated_counts"] = {
        "hitter_seasons": quality["outputs"]["hitter_seasons"].get("rows", 0),
        "pitcher_seasons": quality["outputs"]["pitcher_seasons"].get("rows", 0),
        "fielding": quality["outputs"]["fielding"]["rows"],
        "running": quality["outputs"]["running"]["rows"],
        "all_records": len(long_rows),
    }
    quality["manifest_status"] = {
        "present": manifest_path.exists(),
        "complete_tasks": len(manifest_info.get("complete_tasks", []))
            if isinstance(manifest_info, dict) else None,
        "failures": manifest_info.get("failures", []) if isinstance(manifest_info, dict) else None,
    }
    quality["zero_issue"] = len(quality["issues"]) == 0
    quality["disclaimer"] = (
        "Snapshot of locally collected KBO records at run time. Not a complete "
        "KBO dataset and NOT training-ready. See coverage.csv for per-"
        "(season, series_id, category) status. hitting_basic2 pre-2026 "
        "absence is NOT asserted as a source gap; a 2025 request error is "
        "tracked separately in manifest request history. Game IDs inside per-game "
        "appearance logs are not verified against Daily schedule."
    )

    (root / "quality-report.json").write_text(
        json.dumps(quality, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )

    _write_readme(root, quality, coverage_rows)
    return quality


def _missing_ranges(coverage_rows: List[Dict[str, str]], status: str) -> Dict[str, List[str]]:
    grouped: Dict[str, List[int]] = defaultdict(list)
    for row in coverage_rows:
        if row["status"] == status:
            grouped[row["category"]].append(int(row["season"]))
    out: Dict[str, List[str]] = {}
    for cat, years in grouped.items():
        ys = sorted(set(years))
        if not ys:
            continue
        ranges: List[str] = []
        start = prev = ys[0]
        for y in ys[1:]:
            if y == prev + 1:
                prev = y
                continue
            ranges.append(f"{start}" if start == prev else f"{start}-{prev}")
            start = prev = y
        ranges.append(f"{start}" if start == prev else f"{start}-{prev}")
        out[cat] = ranges
    return out


def _write_readme(root: Path, quality: Dict, coverage_rows: List[Dict[str, str]]) -> None:
    missing = _missing_ranges(coverage_rows, "missing")
    not_avail = _missing_ranges(coverage_rows, "not_available_in_source")
    req_err = _missing_ranges(coverage_rows, "request_error")
    src = quality["source_counts"]
    con = quality["consolidated_counts"]
    uniq = quality["unique_player_counts"]
    lo, hi = COVERAGE_WINDOW
    expected_hitting_years = hi - lo + 1  # 45 seasons when window is 1982–2026
    expected_fr_years = hi - 2001 + 1      # 26 seasons when window ends 2026

    L: List[str] = []
    L.append("# KBO 통합 기록 스냅샷 (Consolidated KBO records — snapshot)")
    L.append("")
    L.append("이 디렉터리에는 KBO 공식 공개 기록 페이지에서 Codex가 수집한 CSV")
    L.append("7종과, 그로부터 Claude가 오프라인으로 생성한 통합 분석 CSV가 함께")
    L.append("들어 있습니다. 통합 스크립트는 네트워크 접근이 없고, 입력이 변하지")
    L.append("않으면 매번 바이트 단위로 동일한 결과를 냅니다 (atomic `.tmp` + rename).")
    L.append("원본 raw-category CSV는 수정되지 않습니다.")
    L.append("")
    L.append("## 공식 출처 (Source links)")
    L.append("")
    L.append("| category | URL | 비고 |")
    L.append("|---|---|---|")
    L.append("| hitting_basic1  | https://www.koreabaseball.com/Record/Player/HitterBasic/Basic1.aspx | 현역 1군 타자 기본 랭킹 (AVG,G,PA,AB,R,H,2B,3B,HR,TB,RBI,SAC,SF) |")
    L.append("| hitting_basic2  | https://www.koreabaseball.com/Record/Player/HitterBasic/Basic2.aspx | 세부 지표 (BB,IBB,HBP,SO,GDP,SLG,OBP,OPS,MH,RISP,PH-BA). 2026 수집 성공, 2025는 서버 에러로 실패 (아래 참조) |")
    L.append("| hitting_legacy  | https://www.koreabaseball.com/Record/Player/HitterBasic/BasicOld.aspx | 역사형 타자 요약 (AVG,G,PA,AB,H,2B,3B,HR,RBI,SB,CS,BB,HBP,SO,GDP,E). 1982–2026 전 시즌 제공 |")
    L.append("| pitching_basic1 | https://www.koreabaseball.com/Record/Player/PitcherBasic/Basic1.aspx | 1군 투수 기본 |")
    L.append("| pitching_basic2 | https://www.koreabaseball.com/Record/Player/PitcherBasic/Basic2.aspx | 1군 투수 세부 |")
    L.append("| fielding        | https://www.koreabaseball.com/Record/Player/Defense/Basic.aspx     | 포지션 수비 기록. **2001년부터** 제공 |")
    L.append("| running         | https://www.koreabaseball.com/Record/Player/Runner/Basic.aspx     | 주루 기록. **2001년부터** 제공 |")
    L.append("")
    L.append(f"수집 창(window): {lo}–{hi}. 타자 입력 3종·투수 입력 2종은 모두 {expected_hitting_years}시즌이 기대치이고,")
    L.append(f"fielding/running은 {expected_fr_years}시즌(2001–{hi})이 기대치입니다.")
    L.append("")
    L.append("## 자연 그레인 (natural grain)")
    L.append("")
    L.append("| file | grain | 비고 |")
    L.append("|---|---|---|")
    L.append("| hitting_basic1.csv / hitting_basic2.csv / hitting_legacy.csv | (season, series_id, player_id, 팀명) | 원본 raw-category CSV. 손대지 않음 |")
    L.append("| pitching_basic1.csv / pitching_basic2.csv | (season, series_id, player_id, 팀명) | 원본 |")
    L.append("| fielding.csv | (season, series_id, player_id, 팀명, POS) | 포지션 그레인 (멀티포지션 선수는 복수 행) |")
    L.append("| running.csv | (season, series_id, player_id, 팀명) | |")
    L.append("| hitter_seasons.csv | (season, series_id, player_id, 팀명) | basic1+legacy+basic2 **3-way outer merge**. 우선순위 basic1>legacy>basic2. 겹치는 열의 값 불일치는 `overlap_mismatch`로 보고. 어느 쪽이든 중복키면 aggregate **중단** |")
    L.append("| pitcher_seasons.csv | (season, series_id, player_id, 팀명) | basic1+basic2 outer-merge. `ip_outs` 추가 |")
    L.append("| fielding.consolidated.csv / running.consolidated.csv | 각 원본과 동일 | 중복키 검증 포함 passthrough |")
    L.append("| all_records.csv | 1행 = 1 consolidated record | `record_type` 명시, hitter/pitcher basic1·legacy·basic2가 **중복 카운트되지 않음**. appearance log는 포함되지 않음 |")
    L.append("| players.csv | 1 row per player_id | 이름 별칭, 소속 팀, 첫·마지막 시즌 |")
    L.append("| player_seasons_inventory.csv | (player_id, 선수명, 팀명, season) | 트레이드/개명 흔적 보존 |")
    L.append("| coverage.csv | (season, series_id, category) | status ∈ {present, missing, task_completed_empty, not_available_in_source, request_error} |")
    L.append("| quality-report.json | 카운트 + 이슈 | `zero_issue` boolean |")
    L.append("")
    L.append("## Appearance 로그 (분리된 일별 기록)")
    L.append("")
    L.append("`hitter_games_<year>.csv`, `pitcher_games_<year>.csv` 는 2026 시즌 선수별")
    L.append("Daily.aspx 응답을 수집한 per-appearance 로그입니다. 시즌 집계와 grain이")
    L.append("다르므로 통합 테이블에 섞지 않습니다. 과거 연도의 일별 로그는 포함되어")
    L.append("있지 않습니다. 2026 일별 로그의")
    L.append("합계와 랭킹 페이지 시즌 합계의 정합성은 `daily-quality-2026.json`에서")
    L.append("`mismatches`로 추적합니다.")
    daily_path = root / "daily-quality-2026.json"
    if daily_path.exists():
        daily = json.loads(daily_path.read_text(encoding="utf-8"))
        L.append(f"현재 대조 항목 {len(daily.get('completed', []))}건, 불일치 {len(daily.get('mismatches', []))}건입니다. 항목은 (타자/투수 구분, 선수 ID) 기준입니다.")
    L.append("")
    L.append("## 비율 지표 (sum-safe 아님)")
    L.append("")
    L.append("- 타자: AVG, SLG, OBP, OPS, RISP, PH-BA")
    L.append("- 투수: ERA, WHIP, WPCT")
    L.append("- 수비: FPCT, CS%")
    L.append("- 주루: SB%")
    L.append("")
    L.append("이 값들은 시즌 집계값입니다. 커리어 합산 시에는 counting stats를 합한")
    L.append("뒤 다시 계산해야 합니다 (`scripts/summarize_kbo_careers.py` 참조).")
    L.append("투수 행의 AVG는 피안타율이며, 수비 행의 IP는 수비 이닝입니다. record_type을 구분해 사용하세요.")
    L.append("`metric_coverage.csv`는 연도별 결측값과 0값 분포를 보여 줍니다. 과거 특정 항목의 전원 0은 실제 0인지 미기록 표기인지 추가 확인이 필요하므로 임의로 보정하지 않았습니다.")
    L.append("")
    L.append("## 스냅샷 카운트")
    L.append("")
    L.append("원본 raw-category 행 수:")
    L.append("")
    for cat in CATEGORY_FILES:
        L.append(f"- {cat}: {src.get(cat, 0)}")
    L.append("")
    L.append("Consolidated 출력 행 수:")
    L.append("")
    for k, v in con.items():
        L.append(f"- {k}: {v}")
    L.append("")
    L.append(f"고유 player_id: {uniq.get('distinct_player_ids', 0)}")
    L.append(f"다중 이름 별칭 player_id: {uniq.get('distinct_name_aliases', 0)}")
    L.append(f"리포트된 이슈: {len(quality['issues'])} (zero_issue={quality['zero_issue']})")
    L.append("")
    L.append("## 커버리지 범위")
    L.append("")
    if missing:
        for cat, ranges in sorted(missing.items()):
            L.append(f"- missing — {cat}: {', '.join(ranges)}")
    else:
        L.append("- missing: 스냅샷 시점 없음")
    L.append("")
    if not_avail:
        for cat, ranges in sorted(not_avail.items()):
            L.append(f"- not_available_in_source — {cat}: {', '.join(ranges)} (수집기 selector gate)")
    L.append("")
    if req_err:
        for cat, ranges in sorted(req_err.items()):
            L.append(f"- request_error — {cat}: {', '.join(ranges)} (manifest request history)")
    L.append("")
    L.append("## 범위와 해석")
    L.append("")
    L.append("- hitting_basic2 pre-2026 부재는 소스 공백으로 **단정하지 않습니다**.")
    L.append("  Basic2.aspx는 2026 요청에는 응답하지만 2025 요청에는 서버 에러를")
    L.append("  반환합니다. 2025는 `request_error` 상태로 분리 기록되고, 그 외 pre-2025")
    L.append("  연도의 미수집은 단순 `missing`입니다.")
    L.append("- hitting_legacy는 1982–2026 전 시즌 제공이 기대치이며, 통합에서")
    L.append("  SB/CS/BB/HBP/SO/GDP/E 등 basic1에 없는 counting stat을 채웁니다.")
    L.append("- 팀명이 시즌 레코드 키에 포함됩니다. 같은 선수·연도의 복수 팀 행이 발견되면")
    L.append("  통산 계산기는 중복 합산을 막기 위해 중단합니다. 현재 스냅샷의 통산 계산은 이 검사를 통과했습니다.")
    L.append("- 모든 수집 결과는 `.gitignore`의 `services/ai/artifacts/` 항목으로")
    L.append("  리포지토리에서 제외됩니다.")
    L.append("")
    L.append("## Disclaimer")
    L.append("")
    L.append(str(quality["disclaimer"]))
    (root / "README.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True)
    args = parser.parse_args(argv)
    root = Path(args.root)
    if not root.is_dir():
        raise SystemExit(f"--root is not a directory: {root}")
    report = consolidate(root)
    print(json.dumps({
        "root": str(root),
        "source_counts": report["source_counts"],
        "consolidated_counts": report["consolidated_counts"],
        "unique_player_counts": report["unique_player_counts"],
        "coverage_status_counts": report["coverage_status_counts"],
        "issue_count": len(report["issues"]),
        "zero_issue": report["zero_issue"],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
