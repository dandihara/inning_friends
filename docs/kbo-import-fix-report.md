# KBO 적재기 수정 보고 (Codex 리뷰 대응)

- 작성자: Claude (Opus 4.7 / 1M)
- 작성일(UTC): 2026-11-25
- 참조: `docs/kbo-import-review.md`, `tests/test_kbo_dry_run_legacy.py`

## 지적된 결함

Codex 가 독립 검수에서 재현한 결함은 두 가지였다.

1. `app/importers/kbo_games.run_import()` 첫 줄의 `init_db()` 가 **백업보다 먼저**
   대상 DB 에 `ALTER TABLE ADD COLUMN`/`CREATE INDEX` 를 실행했다. 즉
   `--dry-run` 이어도 사용자의 기존 파일이 변형됐고, 실제 적재 시의 "pre-import
   backup" 은 실질적으로 **post-migration** 스냅샷이었다.
2. `/v1/games` 응답에서 공식 수집분의 `original_date_inferred=1` 행이 레거시
   `original_date` 에는 fallback 값(= `game_date`)을 그대로 노출했다. 소비자가
   저장 fallback 을 "확정된 원본 편성일" 로 오인할 수 있었다. 더블헤더 번호를
   원본응답이 아니라 위치/순번에서 추정했는지도 응답에 드러나지 않았다.

## 적용한 수정

### 적재기 순서 재배치 (`app/importers/kbo_games.py`)

재작성한 `run_import()` 의 단계는 다음과 같다. 글로벌 `os.environ` 돌연변이는
도입하지 않았고 (CLI `main()` 의 `INNINGMATE_DB` 설정은 기존 그대로), 적재/드라이런
각각에 명시적 엔진 범위를 부여했다.

1. 페이로드 파싱 + 스키마/필드 검증 (DB 무접촉).
2. `raw` 지정 시 SHA-256 선검증.
3. `db_path()` 로 타겟 파일을 **생성 없이** 조회. 리포트의 `database` 는
   원본 URL (`sqlite:///<target>`) 로 보존.
4. `dry_run=True`:
   - 타겟 파일이 없으면 `ImportError_` (파일을 만들지 않는다).
   - 있으면 SQLite backup API 로 **메모리 밖 임시 사본**을 만든 뒤 사본에
     `_migrate_games_columns()` 적용. 모든 조회/카운트는 사본 엔진에서 수행하고
     `finally` 에서 엔진 dispose + 파일 unlink.
5. `dry_run=False`:
   - 타겟이 존재하고 `backup_dir` 이 있으면 SQLite backup API 로
     **스키마 마이그레이션 전** 스냅샷을 먼저 기록.
   - 그 다음에 `init_db()` → 마이그레이션 → 참조/충돌 검사 → 전체-또는-없음
     업서트 트랜잭션.

### 스키마 (`app/db.py`)

`games.doubleheader_inferred INTEGER NOT NULL DEFAULT 0` 컬럼과 동일한 ADD COLUMN
마이그레이션 엔트리를 추가했다. 정규화 payload 의 `doubleheader_inferred` 플래그가
보존된다.

### API (`app/main.py`)

`/v1/games` 의 공식 행에 대해 `original_date_inferred=1` 인 경우 응답의
`source_original_date` 뿐만 아니라 **레거시 `original_date` 도 `null`** 로 가린다.
모든 행에 `doubleheader_inferred: bool` 을 함께 노출한다. 샘플 행은 기존 의미
그대로 유지된다.

## 회귀 테스트

- `tests/test_kbo_dry_run_legacy.py`
  - `test_dry_run_preserves_legacy_database_bytes`: Codex 추가. 레거시 스키마
    파일을 만들어 dry-run 전후 SHA-256 동일함을 확인. 마이그레이션 후 레거시
    테이블에 `source_type` 등 신규 컬럼이 **추가되지 않았는지** PRAGMA 로 재검.
  - `test_dry_run_against_missing_target_does_not_create_file` (신규):
    `INNINGMATE_DB` 가 존재하지 않을 때 dry-run 이 `ImportError_` 로 중단하고
    파일을 만들지 않음을 확인.
- `tests/test_kbo_importer.py::test_api_official_source_filter` (보강):
  `original_date` 가 `null` 로 가려지고, canceled 4건은
  `external_game_id=null` + `doubleheader_inferred=true`, 공식ID 가 있는 104건은
  `doubleheader_inferred=false` 임을 확인.

전체 suite:

```
python -m pytest
# 62 passed, 6 warnings in ~18s
```

AI service 테스트 (`tests/test_ai_client.py`) 포함 모두 통과.

## 실제 DB (`data/inningmate.sqlite3`) 조치

### Dry-run SHA 검증

적재기 수정 후 실제 파일에 대해 `dry_run=True` + raw SHA 검증을 수행했다.

- 실행 전 SHA-256: `da7895b27827e990777a77d3baf1be97d61531f943688b174c7f822adf5ed2a5`
- 실행 후 SHA-256: `da7895b27827e990777a77d3baf1be97d61531f943688b174c7f822adf5ed2a5`
- 동일(IDENTICAL=True). `raw_sha_verified=true`, `total_source_rows=108`.

### 재적재 (idempotent)

이번에는 **스키마 마이그레이션 전** 백업이 실제로 기록된다.

| 실행 | 리포트 | 백업 | inserted | updated | unchanged | 전/후 counts |
|---|---|---|---:|---:|---:|---|
| 3차 (수정 후 1회차) | `docs/kbo-import-report-run3.json` | `data/backups/inningmate.20261125T084048Z.sqlite3` | 0 | 4 | 104 | 18/108 → 18/108 |
| 4차 (수정 후 2회차) | `docs/kbo-import-report-run4.json` | `data/backups/inningmate.20261125T084054Z.sqlite3` | 0 | 0 | 108 | 18/108 → 18/108 |

3차의 `updated=4` 는 신규 컬럼 `doubleheader_inferred` 가 ADD COLUMN 되면서 기존
공식 108행이 DEFAULT 0 으로 채워졌고, 4건의 canceled (원본ID 없음) 행이
정규화 payload 의 `doubleheader_inferred=true` 와 일치하도록 1 로 갱신됐기 때문.
4차는 완전 멱등 (`unchanged=108`).

공식 108 / 샘플 18 / attendances 12 / users 1 / sessions 는 변경 없음.

## 백업 연대기 (정직한 기록)

- `data/backups/inningmate.20261125T083341Z.sqlite3` — 최초 1차 적재 전.
  **Codex 지적대로** 이 파일은 `init_db()` 가 이미 신규 컬럼을 추가한 **이후**의
  스냅샷이며, 원래의 레거시 스키마 상태가 아니다. 수정 전 적재기의 결함 결과다.
  데이터(샘플 18, users 1, attendances 12) 자체는 유효한 snapshot 이므로 삭제하지
  않고 보존한다.
- `data/backups/inningmate.20261125T083346Z.sqlite3` — 2차 멱등 확인 전.
  마찬가지로 post-schema-init. 보존.
- `data/backups/inningmate.20261125T084048Z.sqlite3` — 수정 후 3차 적재 전.
  이번이 **진짜 pre-migration backup**. 다만 이 시점의 DB 는 이미 과거 버그로
  신규 provenance 컬럼이 들어가 있는 상태였으므로, 백업은 "doubleheader_inferred
  추가 직전 스키마" 의 스냅샷이다. 완전한 원시 레거시 상태로 되돌리지 않았음을
  명시한다.
- `data/backups/inningmate.20261125T084054Z.sqlite3` — 수정 후 4차 적재 전.
  모든 컬럼/인덱스/데이터가 현재 운영과 동일.

이전 보고서가 "일관된 pre-import backup" 이라 표현한 부분은 실제로는 post-init
였다. 본 보고서가 정정한다.

## 변경 파일

- `app/db.py` — `games.doubleheader_inferred` 컬럼 + 마이그레이션.
- `app/importers/kbo_games.py` — `run_import()` 순서 재배치, 임시 사본 엔진,
  명시적 엔진 범위, 백업-선행.
- `app/main.py` — `/v1/games` 응답 마스킹 + `doubleheader_inferred` 노출.
- `tests/test_kbo_dry_run_legacy.py` — 레거시 스키마/존재하지 않는 타겟 2종 회귀.
- `tests/test_kbo_importer.py::test_api_official_source_filter` — API 마스킹/플래그 보강.

## 범위 외 (손대지 않은 것)

- UI/assets/services/ai 코드는 변경하지 않았다.
- KBO 수집은 재수행하지 않았다. 정규화 JSON / raw JSON 은 그대로.
- 이전 backup 파일은 보존했다.

## 서버 재기동

로컬에서 띄워 둔 앱 서버(포트 8765)는 본 변경 이후 최신 코드 반영을 위해 소유 프로세스만 재시작한다.
Claude 는 해당 프로세스를 종료하지 않았다.
