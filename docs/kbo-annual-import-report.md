# 2026 KBO 연간 스냅샷 적재 보고서

작성: 2026-11-25 Asia/Seoul. 담당: Claude (DB 적재). 수집/정규화: Codex.

## 범위

사용자가 월간(9월) 파일럿을 2026 시즌 전체로 확장할 것을 요청했다. Codex가
`GetScheduleList` 엔드포인트에 **`gameMonth=""`** 로 1회성 연간 응답을 두 번
(regular / postseason) 확보했다. 재귀적 월별 백필이 아니며, 상업적 재사용·지속
수집 허가는 받지 않았다.

입력 파일:

| 파일 | 행 | SHA-256 |
|---|---|---|
| `data-import/kbo/raw/schedule-2026-regular-annual.json` | 793 | `982740ac88aff0ea1fb7fb7c26b2de332ca66a6cb358e5cb1f65f65d752d0a55` |
| `data-import/kbo/raw/schedule-2026-postseason-annual.json` | 25 (14 경기 + 11 이동일) | `46d0a9c02d80a67fd236ca785ef1e6bf4b0aa5053bab6d8561fba49d268b7af6` |

정규화 산출물: `data-import/kbo/normalized/games-2026-regular-annual.json`,
`games-2026-postseason-annual.json`, `annual-completeness.json`.

## 신규 구장

`PHG / 포항야구장 / 포항`을 `app/seed.py` STADIUMS 에 추가. 기존 9구장은 수정
없이 유지. 디자인 PNG/보드/토큰 어떤 자산도 변경하지 않았다. 본 추가 전후로
`SELECT id FROM stadiums` 비교:

- before: `BSS, CWM, DGS, DJH, GGC, GWJ, ICM, SJM, SWK`
- after:  `BSS, CWM, DGS, DJH, GGC, GWJ, ICM, PHG, SJM, SWK`

attendance 재삽입 없음(기존 12건 보존).

## 실행 단계

1. 정규화 결과 형상 테스트 추가: `tests/test_kbo_annual_import.py`.
2. `pytest tests/` — **74 passed** (기존 60 + 신규 14).
3. `dry-run` 두 파일: 대상 DB 파일 바이트 변경 없음 확인(`_snapshot_copy_engine` 경로).
4. `backup-dir=data/backups` 지정 실제 적재: regular → postseason 순서.
   SQLite 백업 API 가 마이그레이션보다 먼저 수행됨.
5. 재적재로 멱등성 검증(0 inserted / 0 updated / 전부 unchanged).

## 결과 수치 (실측)

| 항목 | 값 |
|---|---|
| `games` 총합 | **825** |
| └ `source_type = sample` | 18 |
| └ `source_type = kbo_official` | **807** |
| 공식 final | **734** (regular 720 + postseason 14) |
| 공식 canceled | **73** |
| 공식 `game_type = regular` | 793 |
| 공식 `game_type = postseason` | 14 |
| 10구단 각 regular final 경기 수 | 144 (전팀) |
| `attendances` | 12 (문득야구) — 변경 없음 |

레포트 JSON:

- 사전 dry-run: `docs/reports/kbo-regular-annual-dryrun.json`, `docs/reports/kbo-postseason-annual-dryrun.json`
- 1차 적재: `docs/reports/kbo-regular-annual-import.json`, `docs/reports/kbo-postseason-annual-import.json`
- 2차 적재(멱등성): `docs/reports/kbo-regular-annual-reimport.json`, `docs/reports/kbo-postseason-annual-reimport.json`

## 백업

실제 DB(`data/inningmate.sqlite3`)는 각 적재 직전에 SQLite 백업 API로
`data/backups/` 아래에 타임스탬프 파일로 복사됐다. 정규 적재 전 백업은
`inningmate.20261125T084906Z.sqlite3`, 포스트시즌 적재 전은
`inningmate.20261125T084910Z.sqlite3`.

## API 변경

- `/v1/games` 기본 `source=sample` 유지(디자인/캡처 재현 보존).
- `source=official` 이면 807행 전부 노출. `game_type=regular|postseason`
  옵션 필터 추가. 알 수 없는 값은 422.
- `original_date_inferred=1` 인 공식 행은 `original_date` / `source_original_date`
  둘 다 null 로 마스킹. `doubleheader_inferred` 는 bool 로 노출.

## 테스트

`tests/test_kbo_annual_import.py` 신규 14건 포함 총 74 통과:

```
tests/test_kbo_annual_import.py
  test_regular_annual_shape                      PASS
  test_postseason_annual_shape                   PASS
  test_regular_dry_run_no_changes                PASS
  test_postseason_dry_run_no_changes             PASS
  test_import_both_annual_files_matches_807_official  PASS
  test_annual_import_is_idempotent               PASS
  test_september_subset_upserts_without_duplicates    PASS
  test_travel_day_rows_not_imported              PASS
  test_api_default_still_sample_only_after_annual_import  PASS
  test_api_official_source_exposes_whole_2026    PASS
  test_api_official_game_type_filter             PASS
  test_phg_stadium_present_in_master             PASS
```

## 미수집·미완

- 선수 로그/박스스코어/WPA/승리기여도 — 미수집.
- 박스스코어 기반 좌석·관중 수 — 미수집.
- AI 추천 모델(`services/ai`) — 모델 구성 없음, `/health` configured=false 유지.
- 실데이터에 대한 샘플 attendance 자동 생성은 수행하지 않는다.
- KBO 약관/robots 제약으로 추가 자동 백필·지속 크롤 금지. 이번 연간 응답 2건은
  사용자 승인에 따른 1회성 스냅샷.

## 재개 명령(참고)

```
.venv/Scripts/python.exe -m app.importers.kbo_games \
  --file data-import/kbo/normalized/games-2026-regular-annual.json \
  --raw data-import/kbo/raw/schedule-2026-regular-annual.json \
  --backup-dir data/backups \
  --report docs/reports/kbo-regular-annual-import.json

.venv/Scripts/python.exe -m app.importers.kbo_games \
  --file data-import/kbo/normalized/games-2026-postseason-annual.json \
  --raw data-import/kbo/raw/schedule-2026-postseason-annual.json \
  --backup-dir data/backups \
  --report docs/reports/kbo-postseason-annual-import.json
```
