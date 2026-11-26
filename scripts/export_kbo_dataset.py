"""Offline exporter for the consolidated KBO first-team record snapshot.

Combines Claude's consolidated regular-season ``all_records.csv`` with the
accepted postseason legacy CSVs (``postseason/hitting_legacy.csv``,
``postseason/pitching_legacy.csv``) into a single wide-union
``kbo_all_season_records.csv`` plus a postseason-only reuse file, writes an
``export-summary.json`` and ``EXPORT_README.md``, and packages a strict
whitelist of accepted artefacts into ``kbo-first-team-records-1982-2026.zip``.

Hard preconditions (fail before any mutation):
  * root ``collection-manifest.json`` and ``postseason/collection-manifest.json``
    both have ``passed: true`` and ``issues: []``.
  * ``daily-quality-2026.json`` has ``mismatches: []`` and >=660 completed
    player-level matches.
  * Root ``all_records.csv`` is non-empty.
  * Both postseason legacy CSVs exist (either may legitimately be empty at the
    row level per round that was not held, but at least one accepted row must
    exist across both files).

Postseason normalization rules:
  * Accepted series_id ∈ {3, 4, 5, 7}. Series 0 is NEVER postseason.
  * ``source_url`` must be the BasicOld.aspx legacy form.
  * Rows with G > 20 are rejected as regular-season mislabels.
  * record_type is normalized to ``hitter_season`` / ``pitcher_season`` to
    match root wide-union values; ``series_name`` is added. Pitchers gain
    ``ip_outs`` parsed from ``IP`` via :func:`ip_to_outs` (imported from
    ``consolidate_kbo_records`` when available, else a fractions-based
    fallback with identical semantics).
  * Values (including rate statistics) are preserved verbatim.

Deduplication: ``(record_type, season, series_id, player_id, 팀명, POS)``
where POS is only populated for fielding rows. Rates are NEVER averaged.
Duplicates are rejected (not merged) and listed in the summary.

This script performs no network I/O. The raw/ and rejected*/ folders are
NEVER included in any export output or archive.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import os
import sys
import zipfile
from collections import Counter
from fractions import Fraction
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Tuple

PS_SERIES_NAMES = {
    "3": "준플레이오프",
    "4": "와일드카드",
    "5": "플레이오프",
    "7": "한국시리즈",
}
VALID_PS_SERIES = set(PS_SERIES_NAMES)
PS_MAX_G = 20
REGULAR_SERIES = "0"
REGULAR_SERIES_NAME = "정규시즌"
HITTER = "hitter_season"
PITCHER = "pitcher_season"
FIELDING = "fielding"
RUNNING = "running"
MIN_DAILY_COMPLETED = 660

ARCHIVE_NAME = "kbo-first-team-records-1982-2026.zip"
CHECKSUM_NAME = ARCHIVE_NAME + ".sha256"
EXPORT_SUMMARY = "export-summary.json"
EXPORT_README = "EXPORT_README.md"
UNIFIED_CSV = "kbo_all_season_records.csv"
PS_UNIFIED_CSV = "player_season_records.csv"

ROOT_META_WHITELIST = (
    "README.md",
    EXPORT_README,
    "quality-report.json",
    "collection-manifest.json",
    "daily-quality-2026.json",
    "fielding-repair-report.json",
    "daily-independent-audit.json",
    "request-errors.json",
    EXPORT_SUMMARY,
)
PS_META_WHITELIST = ("collection-manifest.json",)

ALLOWED_REGULAR_RECORD_TYPES = {HITTER, PITCHER, FIELDING, RUNNING}

LEGACY_HITTER_URL_PREFIX = (
    "https://www.koreabaseball.com/Record/Player/HitterBasic/BasicOld.aspx"
)
LEGACY_PITCHER_URL_PREFIX = (
    "https://www.koreabaseball.com/Record/Player/PitcherBasic/BasicOld.aspx"
)

DAILY_YEAR = 2026
DAILY_SERIES = 0
DAILY_HITTER_CSV = "hitter_games_2026.csv"
DAILY_PITCHER_CSV = "pitcher_games_2026.csv"


# ---------------------------------------------------------------------------
# IP parsing
# ---------------------------------------------------------------------------

def _ip_to_outs_fallback(value: Optional[str]) -> Optional[int]:
    """Fractions-based IP parser with identical semantics to the consolidator."""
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
    num_s, sep, den_s = frac.partition("/")
    if not sep or not num_s.isdigit() or not den_s.isdigit():
        return None
    try:
        f = Fraction(int(num_s), int(den_s))
    except (ValueError, ZeroDivisionError):
        return None
    if f.denominator != 3 or f.numerator not in (0, 1, 2):
        return None
    return whole * 3 + f.numerator


def _load_ip_fn() -> Callable[[Optional[str]], Optional[int]]:
    script = Path(__file__).resolve().parent / "consolidate_kbo_records.py"
    if script.exists():
        try:
            spec = importlib.util.spec_from_file_location(
                "_consolidate_for_export", script)
            if spec and spec.loader:
                mod = importlib.util.module_from_spec(spec)
                sys.modules["_consolidate_for_export"] = mod
                spec.loader.exec_module(mod)
                fn = getattr(mod, "ip_to_outs", None)
                if callable(fn):
                    return fn
        except Exception:
            pass
    return _ip_to_outs_fallback


# ---------------------------------------------------------------------------
# CSV helpers
# ---------------------------------------------------------------------------

def read_csv_dicts(path: Path) -> Tuple[List[str], List[Dict[str, str]]]:
    if not path.exists():
        return [], []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fields = list(reader.fieldnames or [])
        rows = [dict(r) for r in reader]
    return fields, rows


def write_csv_dicts(path: Path, fieldnames: List[str],
                    rows: Iterable[Dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})
    tmp.replace(path)


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def _require_manifest_passed(manifest: Dict, label: str) -> List[str]:
    errs: List[str] = []
    if manifest.get("passed") is not True:
        errs.append(f"{label} manifest passed != true")
    issues = manifest.get("issues", [])
    if issues:
        errs.append(f"{label} manifest has {len(issues)} issues")
    return errs


def _validate_quality_report(qr: Dict, root: Path) -> List[str]:
    """quality-report.json must have zero_issue true and issues[] empty.
    Compare regular all_records record_type counts against the report's
    consolidated_counts / outputs, and category-level source_counts against
    each root category CSV when the report advertises those."""
    errs: List[str] = []
    if qr.get("zero_issue") is not True:
        errs.append("quality-report zero_issue != true")
    issues = qr.get("issues", [])
    if issues:
        errs.append(f"quality-report has {len(issues)} issues")

    cc = qr.get("consolidated_counts") or {}
    outputs = qr.get("outputs") or {}

    _, reg_rows = read_csv_dicts(root / "all_records.csv")
    rt_counts: Counter = Counter()
    for r in reg_rows:
        rt_counts[r.get("record_type", "")] += 1

    expected_all = outputs.get("all_records", {}).get("rows")
    if expected_all is None:
        expected_all = cc.get("all_records")
    if expected_all is not None and expected_all != len(reg_rows):
        errs.append(
            f"quality-report all_records rows {expected_all} != actual {len(reg_rows)}")

    # Per-record-type counts from consolidated_counts
    cc_check_map = {
        "fielding": FIELDING,
        "running": RUNNING,
        "hitter_seasons": HITTER,
        "pitcher_seasons": PITCHER,
    }
    for cc_key, rt in cc_check_map.items():
        expected = outputs.get(cc_key, {}).get("rows")
        if expected is None:
            expected = cc.get(cc_key)
        if expected is not None and expected != rt_counts.get(rt, 0):
            errs.append(
                f"quality-report {cc_key} {expected} != all_records {rt} count "
                f"{rt_counts.get(rt, 0)}")

    # source_counts should match row counts of the per-category CSVs in root
    source_counts = qr.get("source_counts") or {}
    for cat, expected in source_counts.items():
        p = root / f"{cat}.csv"
        if not p.exists():
            continue
        _, rows = read_csv_dicts(p)
        if expected != len(rows):
            errs.append(
                f"quality-report source_counts[{cat}]={expected} != csv rows {len(rows)}")
    return errs


def _validate_daily(daily: Dict, root: Path) -> List[str]:
    """Daily must report year=2026 series=0, each completed entry must have
    games_match=True and rows==expected_G, (kind, player_id) must be unique,
    and the row count per (kind, player_id) must equal between the
    per-kind daily CSVs and the report. Reject if mismatches[] is wrongly
    empty when games_match is False — do not trust the top-level mismatch
    list alone.
    """
    errs: List[str] = []
    if daily.get("year") != DAILY_YEAR:
        errs.append(f"daily year != {DAILY_YEAR} (got {daily.get('year')})")
    if daily.get("series") != DAILY_SERIES:
        errs.append(f"daily series != {DAILY_SERIES} (got {daily.get('series')})")

    completed = daily.get("completed", []) or []
    mismatches = daily.get("mismatches", []) or []
    if mismatches:
        errs.append(f"daily mismatches not empty ({len(mismatches)})")
    if len(completed) < MIN_DAILY_COMPLETED:
        errs.append(
            f"daily completed {len(completed)} < {MIN_DAILY_COMPLETED}")

    seen_keys: Dict[Tuple[str, str], int] = {}
    per_kind_expected: Dict[Tuple[str, str], int] = {}
    kind_counts: Counter = Counter()
    bad_match = 0
    for e in completed:
        kind = e.get("kind", "")
        pid = str(e.get("player_id", ""))
        rows = e.get("rows")
        exp_g = e.get("expected_G")
        gm = e.get("games_match")
        if gm is not True:
            bad_match += 1
            continue
        if rows != exp_g:
            errs.append(
                f"daily entry {kind}/{pid}: rows {rows} != expected_G {exp_g}")
            continue
        if kind not in ("hitter", "pitcher"):
            errs.append(f"daily entry unknown kind: {kind!r}")
            continue
        key = (kind, pid)
        if key in seen_keys:
            errs.append(f"daily duplicate (kind, player_id): {key}")
            continue
        seen_keys[key] = int(rows or 0)
        per_kind_expected[key] = int(rows or 0)
        kind_counts[kind] += 1
    if bad_match:
        errs.append(
            f"daily {bad_match} completed entries with games_match != true")

    # Validate per-player CSV row counts match the report. Group by (kind, player_id).
    for kind, csv_name in (("hitter", DAILY_HITTER_CSV),
                           ("pitcher", DAILY_PITCHER_CSV)):
        p = root / csv_name
        if not p.exists():
            errs.append(f"daily per-game CSV missing: {csv_name}")
            continue
        _, rows = read_csv_dicts(p)
        per_player: Counter = Counter()
        seen_date: set = set()
        for r in rows:
            pid = str(r.get("player_id", ""))
            per_player[pid] += 1
            date = r.get("game_date") or r.get("date") or ""
            sequence = r.get("same_date_sequence") or "1"
            seen_date.add((pid, date, sequence))
        # Doubleheaders legitimately repeat dates; only a repeated source
        # occurrence within the same date is a duplicate appearance key.
        if len(seen_date) != len(rows):
            errs.append(
                f"daily per-game CSV {csv_name}: duplicate (player_id, date, same_date_sequence) rows")
        expected_players = {pid for (k, pid) in per_kind_expected if k == kind}
        if set(per_player) != expected_players:
            errs.append(f"daily per-game CSV {csv_name}: player inventory differs from report")
        for (k, pid), expected in per_kind_expected.items():
            if k != kind:
                continue
            actual = per_player.get(pid, 0)
            if actual != expected:
                errs.append(
                    f"daily per-game {csv_name} player {pid}: "
                    f"csv rows {actual} != report rows {expected}")

    return errs


def validate_inputs(root: Path) -> Tuple[Optional[Dict], Optional[Dict],
                                         Optional[Dict], Optional[Dict], List[str]]:
    errs: List[str] = []
    rm_path = root / "collection-manifest.json"
    pm_path = root / "postseason" / "collection-manifest.json"
    dq_path = root / "daily-quality-2026.json"
    qr_path = root / "quality-report.json"
    ar_path = root / "all_records.csv"
    ph_path = root / "postseason" / "hitting_legacy.csv"
    pp_path = root / "postseason" / "pitching_legacy.csv"
    for p in (rm_path, pm_path, dq_path, qr_path, ar_path, ph_path, pp_path):
        if not p.exists():
            errs.append(f"required file missing: {p.relative_to(root)}")
    if errs:
        return None, None, None, None, errs
    try:
        root_manifest = json.loads(rm_path.read_text(encoding="utf-8"))
        ps_manifest = json.loads(pm_path.read_text(encoding="utf-8"))
        daily = json.loads(dq_path.read_text(encoding="utf-8"))
        quality = json.loads(qr_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        return None, None, None, None, [f"manifest JSON decode error: {e}"]

    errs.extend(_require_manifest_passed(root_manifest, "root"))
    errs.extend(_require_manifest_passed(ps_manifest, "postseason"))
    errs.extend(_validate_quality_report(quality, root))
    errs.extend(_validate_daily(daily, root))

    _, reg_rows = read_csv_dicts(ar_path)
    if not reg_rows:
        errs.append("root/all_records.csv is empty")

    _, hrows = read_csv_dicts(ph_path)
    _, prows = read_csv_dicts(pp_path)
    if not hrows and not prows:
        errs.append("postseason legacy CSVs contain zero accepted rows")

    return root_manifest, ps_manifest, daily, quality, errs


def cross_check_task_rows(base: Path, manifest: Dict,
                          label: str = "root") -> List[str]:
    """Each manifest complete_task row count must match the category CSV rows
    for (category, year, series). ``base`` is the directory holding the
    category CSVs (root for the regular manifest, root/postseason for the
    postseason manifest).
    """
    issues: List[str] = []
    per_cat: Dict[Tuple[str, int, int], int] = {}
    categories = sorted({t.get("category", "")
                         for t in manifest.get("complete_tasks", []) or []})
    for cat in categories:
        if not cat:
            continue
        csv_path = base / f"{cat}.csv"
        if not csv_path.exists():
            continue
        _, rows = read_csv_dicts(csv_path)
        for r in rows:
            try:
                key = (cat, int(r.get("season", "")),
                       int(r.get("series_id", "")))
            except ValueError:
                continue
            per_cat[key] = per_cat.get(key, 0) + 1
    for t in manifest.get("complete_tasks", []) or []:
        cat = t.get("category", "")
        if not (base / f"{cat}.csv").exists():
            continue
        try:
            key = (cat, int(t.get("year", -1)), int(t.get("series", -1)))
        except (TypeError, ValueError):
            issues.append(f"[{label}] unparseable task key: {t}")
            continue
        expected = int(t.get("rows", 0))
        actual = per_cat.get(key, 0)
        if actual != expected:
            issues.append(
                f"[{label}] task row count mismatch {key}: "
                f"manifest={expected} csv={actual}")
    return issues


# ---------------------------------------------------------------------------
# Normalization
# ---------------------------------------------------------------------------

def normalize_postseason(
    root: Path, ip_to_outs: Callable[[Optional[str]], Optional[int]],
) -> Tuple[List[str], List[Dict[str, str]],
           List[str], List[Dict[str, str]], List[Dict[str, str]]]:
    """Return (hitter_fields, hitter_rows, pitcher_fields, pitcher_rows, rejects).

    Rejections are reported as issue dicts; they do NOT abort normalization —
    the caller aggregates them and refuses to publish if any are present.
    """
    rejects: List[Dict[str, str]] = []
    hf, hrows = read_csv_dicts(root / "postseason" / "hitting_legacy.csv")
    pf, prows = read_csv_dicts(root / "postseason" / "pitching_legacy.csv")

    def _validate_common(row: Dict[str, str], kind: str) -> Optional[str]:
        sid = str(row.get("series_id", "")).strip()
        if sid not in VALID_PS_SERIES:
            return f"invalid_postseason_series_id:{sid or '<empty>'}"
        src = row.get("source_url", "")
        expected_prefix = (LEGACY_HITTER_URL_PREFIX if kind == "hitter"
                           else LEGACY_PITCHER_URL_PREFIX)
        if not src.startswith(expected_prefix):
            return f"non_legacy_source_url:{src}"
        g_raw = row.get("G", "")
        try:
            g = int(g_raw) if g_raw not in ("", None) else 0
        except ValueError:
            return f"non_integer_G:{g_raw!r}"
        if g > PS_MAX_G:
            return f"postseason_G_exceeds_{PS_MAX_G}:{g}"
        season_raw = str(row.get("season", "")).strip()
        if not season_raw.isdigit():
            return f"non_numeric_season:{season_raw!r}"
        pid = str(row.get("player_id", "")).strip()
        if not pid:
            return "empty_player_id"
        return None

    accepted_h: List[Dict[str, str]] = []
    for row in hrows:
        reason = _validate_common(row, "hitter")
        if reason:
            rejects.append({"side": "postseason_hitter", "reason": reason,
                            "player_id": row.get("player_id", ""),
                            "season": row.get("season", ""),
                            "series_id": row.get("series_id", "")})
            continue
        out = dict(row)
        out["record_type"] = HITTER
        out["series_name"] = PS_SERIES_NAMES[str(row.get("series_id", "")).strip()]
        accepted_h.append(out)

    accepted_p: List[Dict[str, str]] = []
    for row in prows:
        reason = _validate_common(row, "pitcher")
        if reason:
            rejects.append({"side": "postseason_pitcher", "reason": reason,
                            "player_id": row.get("player_id", ""),
                            "season": row.get("season", ""),
                            "series_id": row.get("series_id", "")})
            continue
        ip_raw = row.get("IP", "")
        ip_str = (ip_raw or "").strip()
        if ip_str and ip_str != "-":
            outs = ip_to_outs(ip_raw)
            if outs is None:
                rejects.append({"side": "postseason_pitcher",
                                "reason": f"invalid_IP:{ip_raw!r}",
                                "player_id": row.get("player_id", ""),
                                "season": row.get("season", ""),
                                "series_id": row.get("series_id", "")})
                continue
        else:
            outs = None
        out = dict(row)
        out["record_type"] = PITCHER
        out["series_name"] = PS_SERIES_NAMES[str(row.get("series_id", "")).strip()]
        out["ip_outs"] = "" if outs is None else str(outs)
        accepted_p.append(out)

    return hf, accepted_h, pf, accepted_p, rejects


def _dedupe_key(row: Dict[str, str]) -> Tuple[str, str, str, str, str, str]:
    pos = row.get("POS", "") if row.get("record_type") == FIELDING else ""
    return (
        row.get("record_type", ""),
        row.get("season", ""),
        row.get("series_id", ""),
        row.get("player_id", ""),
        row.get("팀명", ""),
        pos,
    )


CORE_ORDER = ["record_type", "season", "series_id", "series_name",
              "player_id", "팀명", "선수명"]


def _ordered_union(all_fields: List[str], extra: Iterable[str]) -> List[str]:
    for c in extra:
        if c not in all_fields:
            all_fields.append(c)
    return all_fields


def build_unified(
    root: Path, ps_hitter: List[Dict[str, str]], ps_pitcher: List[Dict[str, str]],
    ps_h_fields: List[str], ps_p_fields: List[str],
) -> Tuple[Optional[List[str]], Optional[List[Dict[str, str]]], List[Dict[str, str]]]:
    reg_fields, reg_rows = read_csv_dicts(root / "all_records.csv")
    issues: List[Dict[str, str]] = []

    filtered_reg: List[Dict[str, str]] = []
    for r in reg_rows:
        sid = str(r.get("series_id", "")).strip()
        rt = r.get("record_type", "")
        pid = str(r.get("player_id", "")).strip()
        season_raw = str(r.get("season", "")).strip()
        if sid != REGULAR_SERIES:
            issues.append({"side": "regular_all_records",
                           "reason": f"unexpected_series_id:{sid}",
                           "player_id": pid, "record_type": rt})
            continue
        if rt not in ALLOWED_REGULAR_RECORD_TYPES:
            issues.append({"side": "regular_all_records",
                           "reason": f"unknown_record_type:{rt!r}",
                           "player_id": pid})
            continue
        if not season_raw.isdigit():
            issues.append({"side": "regular_all_records",
                           "reason": f"non_numeric_season:{season_raw!r}",
                           "player_id": pid, "record_type": rt})
            continue
        if not pid:
            issues.append({"side": "regular_all_records",
                           "reason": "empty_player_id", "record_type": rt})
            continue
        # Regular season may legitimately have G up to ~144 for hitters; the
        # PS G>20 guard applies only to postseason rows.
        r2 = dict(r)
        r2["series_name"] = REGULAR_SERIES_NAME
        filtered_reg.append(r2)

    all_fields: List[str] = list(CORE_ORDER)
    _ordered_union(all_fields, reg_fields)
    _ordered_union(all_fields, ps_h_fields)
    _ordered_union(all_fields, ps_p_fields)
    for extra in ("series_name", "ip_outs"):
        if extra not in all_fields:
            all_fields.append(extra)

    seen: Dict[Tuple[str, str, str, str, str, str], Dict[str, str]] = {}
    combined: List[Dict[str, str]] = []
    for r in filtered_reg + ps_hitter + ps_pitcher:
        k = _dedupe_key(r)
        if k in seen:
            issues.append({"side": "dedupe", "reason": "duplicate_natural_key",
                           "key": "|".join(k)})
            continue
        seen[k] = r
        combined.append(r)

    combined.sort(key=lambda r: (
        r.get("record_type", ""), r.get("season", ""), r.get("series_id", ""),
        r.get("player_id", ""), r.get("팀명", ""), r.get("POS", "")))
    return all_fields, combined, issues


def build_postseason_combined(
    ps_hitter: List[Dict[str, str]], ps_pitcher: List[Dict[str, str]],
    ps_h_fields: List[str], ps_p_fields: List[str],
) -> Tuple[List[str], List[Dict[str, str]]]:
    fields: List[str] = list(CORE_ORDER)
    _ordered_union(fields, ps_h_fields)
    _ordered_union(fields, ps_p_fields)
    for extra in ("series_name", "ip_outs"):
        if extra not in fields:
            fields.append(extra)
    rows = list(ps_hitter) + list(ps_pitcher)
    rows.sort(key=lambda r: (
        r.get("record_type", ""), r.get("season", ""), r.get("series_id", ""),
        r.get("player_id", ""), r.get("팀명", "")))
    return fields, rows


# ---------------------------------------------------------------------------
# Summary & README
# ---------------------------------------------------------------------------

def _daily_csv_counts(root: Path) -> Dict[str, Dict[str, int]]:
    """Derive per-kind daily row + unique player counts from the actual
    per-game CSVs rather than hardcoded README numbers."""
    out: Dict[str, Dict[str, int]] = {}
    for kind, csv_name in (("hitter", DAILY_HITTER_CSV),
                           ("pitcher", DAILY_PITCHER_CSV)):
        p = root / csv_name
        if not p.exists():
            out[kind] = {"rows": 0, "distinct_players": 0}
            continue
        _, rows = read_csv_dicts(p)
        players = {r.get("player_id", "") for r in rows if r.get("player_id")}
        out[kind] = {"rows": len(rows), "distinct_players": len(players)}
    return out


def build_summary(
    unified_rows: List[Dict[str, str]],
    ps_hitter: List[Dict[str, str]], ps_pitcher: List[Dict[str, str]],
    daily: Dict, issues: List[Dict[str, str]],
    root: Optional[Path] = None,
) -> Dict:
    rt_counts: Counter = Counter()
    series_counts: Counter = Counter()
    appearance: Counter = Counter()
    for r in unified_rows:
        rt = r.get("record_type", "")
        sid = r.get("series_id", "")
        rt_counts[rt] += 1
        series_counts[f"{rt}|{sid}"] += 1
        pid = r.get("player_id", "")
        if pid:
            appearance[pid] += 1

    season_values = {r.get("season", "") for r in unified_rows if r.get("season")}
    seasons_int = sorted(int(s) for s in season_values if s.isdigit())
    regular_rows = sum(1 for r in unified_rows
                       if r.get("series_id", "") == REGULAR_SERIES)
    ps_rows = len(ps_hitter) + len(ps_pitcher)

    daily_kind_counts: Counter = Counter()
    for e in daily.get("completed", []) or []:
        k = e.get("kind", "")
        if k:
            daily_kind_counts[k] += 1

    daily_csv_counts: Dict[str, Dict[str, int]] = (
        _daily_csv_counts(root) if root is not None else {})

    return {
        "regular_rows": regular_rows,
        "postseason_rows": ps_rows,
        "total_rows": len(unified_rows),
        "counts_by_record_type": dict(sorted(rt_counts.items())),
        "counts_by_record_type_and_series": dict(sorted(series_counts.items())),
        "unique_player_ids": len(appearance),
        "appearance_counts": {
            "max": max(appearance.values()) if appearance else 0,
            "min": min(appearance.values()) if appearance else 0,
            "distinct_players": len(appearance),
            "top10": appearance.most_common(10),
        },
        "quality_checks": {
            "daily_completed": len(daily.get("completed", [])),
            "daily_mismatches": len(daily.get("mismatches", [])),
            "daily_completed_by_kind": dict(sorted(daily_kind_counts.items())),
            "daily_rowcounts_by_kind": daily_csv_counts,
            "export_issues": len(issues),
        },
        "season_range": [seasons_int[0], seasons_int[-1]] if seasons_int else [None, None],
        "archive_sha256": None,
        "archive_sha256_note": (
            f"computed after archive creation; see external {CHECKSUM_NAME}. "
            "The sha IS NOT embedded in the zipped copy of export-summary.json "
            "to avoid self-reference."
        ),
    }


README_TEMPLATE = """# KBO 1군 공식 기록 스냅샷 — 내보내기 (Export)

본 디렉터리는 Codex가 KBO 공식 공개 페이지에서 수집하고 Claude가 오프라인으로
통합·검증한 1군 기록 스냅샷을 로컬 CSV와 압축파일로 정리한 결과입니다.

## 파일 목록

- `{unified_csv}` : 정규시즌 + 포스트시즌 통합 와이드 테이블.
  `record_type ∈ {{hitter_season, pitcher_season, fielding, running}}`.
  `series_id`로 정규(0)/포스트시즌(3/4/5/7)을 구분하며, `series_name`이
  사람이 읽기 좋은 라벨입니다.
- `postseason/{ps_unified_csv}` : 포스트시즌만 분리한 재사용용 CSV.
- `all_records.csv`, `hitter_seasons.csv`, `pitcher_seasons.csv`,
  `fielding.consolidated.csv`, `running.consolidated.csv`, `players.csv`,
  `player_seasons_inventory.csv`, `coverage.csv`,
  `hitter_games_2026.csv`, `pitcher_games_2026.csv`,
  `hitter_career_totals.csv`, `pitcher_career_totals.csv` : 원본 통합 산출물.
- `quality-report.json`, `collection-manifest.json`,
  `postseason/collection-manifest.json`, `daily-quality-2026.json`,
  `{export_summary}` : 품질/수집 메타데이터.

## 스냅샷 카운트

- 정규시즌 행 수: **{regular_rows}**
- 포스트시즌 행 수: **{postseason_rows}**
- 전체 행 수: **{total_rows}**
- 고유 player_id: **{unique_player_ids}**
- 시즌 범위: **{season_range}**

## 데이터 범위와 한계 (중요)

- 타격·투구 시즌 기록 조회 범위: **1982–2026**.
- 수비/주루: KBO 공식 페이지 상 **2001년부터만 제공**.
- Daily 일별 로그: **2026 정규시즌에 한정**. 과거 연도 Daily 로그는
  포함되지 않으며, 포스트시즌 Daily 로그도 포함되지 않습니다.
- 포스트시즌: BasicOld.aspx(레거시 폼)에서만 신뢰 가능한 공식 수치를
  얻을 수 있어 **핵심 counting stat**만 담깁니다. 모던 Basic1/2는
  포스트시즌 요청에 대해 정규시즌 144경기 행을 되돌려 주어 거부되었습니다
  (`rejected-postseason-probe/` 는 로컬에만 보관되며 배포에 포함되지 않음).
- 타자 세부 지표(Basic2: IBB/RISP/PH-BA/MH 등)는 **2026 부분만** 확보.
- 선수별 Daily 응답에는 **게임 ID가 없어 해당 열을 비워 두었습니다**.
  시즌 합계는 랭킹 페이지 값이 신뢰 기준입니다.
- 전체 행 수는 "관측된 (선수-팀-시즌-시리즈)"의 합입니다. 고유 선수 수와
  다릅니다. 수비는 포지션 단위로 복수 행이 생깁니다.

## 사용 방법

```python
import pandas as pd
df = pd.read_csv("{unified_csv}", encoding="utf-8-sig")
hitters = df[df.record_type == "hitter_season"]
postseason = df[df.series_id.isin([3, 4, 5, 7])]
```

비율 지표(AVG, OBP, SLG, OPS, ERA, WHIP, WPCT, FPCT, SB%)는 시즌/시리즈별
단위이며, 커리어 합산 시 counting stat 합계로부터 재계산해야 합니다.

## 포함되지 않은 것

- 원본 HTML 응답(`raw/`), 거부된 포스트시즌 탐지 결과(`rejected-*`),
  내부 로그/프롬프트/`.env`, 앱 데이터베이스, 사용자 세션 기록.
"""


def write_export_readme(root: Path, summary: Dict) -> None:
    body = README_TEMPLATE.format(
        unified_csv=UNIFIED_CSV,
        ps_unified_csv=PS_UNIFIED_CSV,
        export_summary=EXPORT_SUMMARY,
        regular_rows=summary["regular_rows"],
        postseason_rows=summary["postseason_rows"],
        total_rows=summary["total_rows"],
        unique_player_ids=summary["unique_player_ids"],
        season_range=f"{summary['season_range'][0]}–{summary['season_range'][1]}"
            if summary["season_range"][0] is not None else "unknown",
    )
    (root / EXPORT_README).write_text(body, encoding="utf-8")


# ---------------------------------------------------------------------------
# Archive
# ---------------------------------------------------------------------------

def _collect_archive_members(root: Path) -> List[Tuple[Path, str]]:
    """Explicit whitelist. Globs ONLY the top-level root/*.csv and
    postseason/*.csv — never recursive, never anything under raw/ or
    rejected*. Returns (absolute_path, arcname) pairs sorted by arcname.
    """
    members: List[Tuple[Path, str]] = []
    for csv_path in sorted(root.glob("*.csv")):
        if csv_path.is_file():
            members.append((csv_path, csv_path.name))
    for name in ROOT_META_WHITELIST:
        p = root / name
        if p.is_file():
            members.append((p, name))
    ps_dir = root / "postseason"
    if ps_dir.is_dir():
        for csv_path in sorted(ps_dir.glob("*.csv")):
            if csv_path.is_file():
                members.append((csv_path, f"postseason/{csv_path.name}"))
        for name in PS_META_WHITELIST:
            p = ps_dir / name
            if p.is_file():
                members.append((p, f"postseason/{name}"))
    # Final safety: reject any arcname that leaks raw/rejected content.
    forbidden_prefixes = ("raw/", "rejected", "postseason/raw/",
                          "postseason/rejected")
    filtered: List[Tuple[Path, str]] = []
    for abs_path, arc in members:
        if any(arc.startswith(fp) for fp in forbidden_prefixes):
            continue
        filtered.append((abs_path, arc))
    filtered.sort(key=lambda t: t[1])
    return filtered


def build_archive(root: Path) -> Tuple[Path, str, List[str]]:
    """Create the archive with deterministic member order and a fixed
    date_time. Returns (archive_path, sha256_hex, arcnames)."""
    members = _collect_archive_members(root)
    archive_path = root / ARCHIVE_NAME
    tmp = archive_path.with_suffix(archive_path.suffix + ".tmp")
    arcnames: List[str] = []
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED,
                         allowZip64=True) as zf:
        for abs_path, arc in members:
            zi = zipfile.ZipInfo(filename=arc, date_time=(2026, 11, 26, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            with abs_path.open("rb") as f:
                zf.writestr(zi, f.read())
            arcnames.append(arc)
    tmp.replace(archive_path)
    sha = hashlib.sha256(archive_path.read_bytes()).hexdigest()
    (root / CHECKSUM_NAME).write_text(
        f"{sha}  {ARCHIVE_NAME}\n", encoding="utf-8")
    return archive_path, sha, arcnames


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------

class ExportError(Exception):
    pass


def run_export(root: Path, *, skip_archive: bool = False) -> Dict:
    root_manifest, ps_manifest, daily, quality, errs = validate_inputs(root)
    if errs:
        raise ExportError("pre-validation failed: " + "; ".join(errs))
    assert (root_manifest is not None and ps_manifest is not None
            and daily is not None and quality is not None)

    task_issues = cross_check_task_rows(root, root_manifest, label="root")
    task_issues.extend(cross_check_task_rows(
        root / "postseason", ps_manifest, label="postseason"))
    if task_issues:
        raise ExportError("task row cross-check failed: " + "; ".join(task_issues))

    ip_to_outs = _load_ip_fn()
    hf, ps_hitter, pf, ps_pitcher, ps_rejects = normalize_postseason(root, ip_to_outs)
    if ps_rejects:
        raise ExportError(
            "postseason rows rejected during normalization (fail-closed): "
            + json.dumps(ps_rejects[:5], ensure_ascii=False))
    if not ps_hitter and not ps_pitcher:
        raise ExportError("no accepted postseason rows after normalization")

    unified_fields, unified_rows, union_issues = build_unified(
        root, ps_hitter, ps_pitcher, hf, pf)
    if union_issues:
        raise ExportError(
            "unified build rejected rows (fail-closed): "
            + json.dumps(union_issues[:5], ensure_ascii=False))
    assert unified_fields is not None and unified_rows is not None

    ps_fields, ps_rows = build_postseason_combined(ps_hitter, ps_pitcher, hf, pf)

    write_csv_dicts(root / UNIFIED_CSV, unified_fields, unified_rows)
    write_csv_dicts(root / "postseason" / PS_UNIFIED_CSV, ps_fields, ps_rows)

    summary = build_summary(unified_rows, ps_hitter, ps_pitcher, daily,
                            issues=union_issues, root=root)
    write_export_readme(root, summary)
    (root / EXPORT_SUMMARY).write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )

    archive_info: Dict[str, object] = {}
    if not skip_archive:
        archive_path, sha, arcnames = build_archive(root)
        archive_info = {
            "archive": archive_path.name,
            "sha256": sha,
            "members": arcnames,
            "member_count": len(arcnames),
        }

    return {
        "summary": summary,
        "unified_rows": len(unified_rows),
        "postseason_rows": len(ps_rows),
        "archive": archive_info,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True,
                        help="Artefact root (e.g. services/ai/artifacts/kbo-full/2026-11-26)")
    parser.add_argument("--skip-archive", action="store_true",
                        help="Produce CSV/summary/README only; do not create the zip")
    args = parser.parse_args(argv)
    root = Path(args.root)
    if not root.is_dir():
        print(f"ERROR: --root is not a directory: {root}", file=sys.stderr)
        return 2
    try:
        result = run_export(root, skip_archive=args.skip_archive)
    except ExportError as e:
        print(f"EXPORT_FAILED: {e}", file=sys.stderr)
        return 1
    print(json.dumps({
        "root": str(root),
        "unified_rows": result["unified_rows"],
        "postseason_rows": result["postseason_rows"],
        "archive": result.get("archive"),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
