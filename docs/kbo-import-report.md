# KBO 공식 2026-09 스냅샷 적재 보고

- 실행자: Claude (Opus 4.7 / 1M).
- 적재일(UTC): 2026-11-25.
- 데이터 수집자: Codex. 범위는 2026-09 월간 1건, 전체 시즌·박스스코어·선수 로그 아님.
- 수집 정책: KBO robots.txt 는 일반 에이전트에 Disallow: /. 추가 자동 수집은 중단 상태. 본 적재는 Codex 가 확보해둔 오프라인 스냅샷만을 입력으로 사용한다.

## 입력 파일

- 정규화: `data-import/kbo/normalized/games-2026-09.json`
  - 스키마: `inningmate.kbo.games.v1`
  - 행 수: 108 (final 104 / canceled 4, 무승부 2, 원본ID 누락 4)
- 원본 응답: `data-import/kbo/raw/schedule-2026-09.json`
  - 선언 SHA-256: `c42a5f1938bca307cfaed83134be7d9659ea81cf164bc0b53f22cec6d424be02`
  - 적재기 검증 결과: 일치 (raw_sha_verified=true)

## 적재 대상 DB

- `data/inningmate.sqlite3` (로컬 작업 디렉터리 기준)
- 백업 (sqlite backup API, 서버 가동 중에도 일관):
  - `data/backups/inningmate.20261125T083341Z.sqlite3` (1차 적재 "전" — 단, 당시
    적재기 결함으로 `init_db()` 가 이미 선행된 **post-schema-init** 스냅샷이다.
    자세한 연대기는 `docs/kbo-import-fix-report.md` 참조.)
  - `data/backups/inningmate.20261125T083346Z.sqlite3` (2차 멱등 확인 전; 역시 post-init)
  - `data/backups/inningmate.20261125T084048Z.sqlite3` (수정 후 3차 — 진짜 pre-migration)
  - `data/backups/inningmate.20261125T084054Z.sqlite3` (수정 후 4차 — 멱등 확인 전)

## 스키마 확장 (무파괴)

`games` 테이블에 `ALTER TABLE ADD COLUMN` 으로 provenance 컬럼을 추가했다. 기존 18개 샘플·사용자 12건 직관·1명 사용자·세션은 그대로 보존됐다.

추가된 컬럼: `source_type, is_sample, external_game_id, source_sha256, source_fetched_at, source_url, source_note, source_row, scheduled_start_at, end_at, original_date_inferred`.

부분 유니크 인덱스 `ix_games_external_id` 로 공식 `external_game_id` 중복 적재를 DB 레벨에서 차단한다.

## 실행 결과

| 단계 | inserted | updated | unchanged | total(sample/official) |
|---|---:|---:|---:|---|
| dry-run | 0 | 0 | 0 | 18 / 0 |
| 1차 적재 | **108** | 0 | 0 | 18 / 108 |
| 2차 적재 (멱등) | 0 | 0 | **108** | 18 / 108 |

보고 JSON: `docs/kbo-import-report-run1.json`, `docs/kbo-import-report-run2.json`.
수정 적재기 (Codex 리뷰 대응 후) 재적재 JSON: `docs/kbo-import-report-run3.json`
(inserted=0, updated=4 — 신규 `doubleheader_inferred` 컬럼 반영),
`docs/kbo-import-report-run4.json` (unchanged=108, 완전 멱등). 공식 108/샘플 18/
attendances 12/users 1 은 모두 보존됐다. 상세는 `docs/kbo-import-fix-report.md`.

## 확인한 불변식

- 공식/샘플 id 충돌 없음 (공식은 `official:` 접두사).
- 샘플 18건, 사용자 1명, attendances 12건, sessions 0건 적재 전후 동일.
- 공식 108건 상태: final 104 (무승부 2 포함) + canceled 4.
- 원본 경기 ID 없는 canceled 4건은 `external_game_id=NULL`, `original_date_inferred=1` 로 플래그됨 — 추정값을 공식값으로 표시하지 않는다.
- 전체 공식 108건은 응답에 원본 편성일이 없어 `original_date_inferred=1`. API 는 이 경우 `source_original_date=null` 과 함께 **레거시 `original_date` 도 `null`** 로 가린다 (소비자가 저장 fallback 을 확정값으로 오인 금지).
- `doubleheader_inferred` 플래그를 응답에 노출한다. 원본ID 가 없는 canceled 4건은 `true`, 공식ID 가 있는 104건은 `false`.
- 구장 분포: SJM 21, DGS 12, SWK 12, CWM 12, BSS 12, GWJ 12, ICM 11, GGC 8, DJH 8 — quality 리포트와 일치.

## 조회 예시

```
# 샘플 (기본, 기존 디자인/데모 화면 유지)
curl 'http://127.0.0.1:8765/v1/games?month=2026-09'

# 공식 수집분만
curl 'http://127.0.0.1:8765/v1/games?month=2026-09&source=official'

# 둘 다 (응답 각 행에 source_type/is_sample 포함)
curl 'http://127.0.0.1:8765/v1/games?month=2026-09&source=all'
```

sqlite 직접 확인:

```
sqlite3 data/inningmate.sqlite3 \
  "select source_type, count(*) from games group by source_type;"
```

## 테스트 실행

- `python -m pytest tests/test_kbo_importer.py tests/test_kbo_dry_run_legacy.py` → 20/20 통과 (Codex 레거시 회귀 포함).
- 전체 suite: `python -m pytest` → 62/62 통과.
- 테스트는 임시 DB 에서만 실행되며 (`tests/conftest.py`) 운영 DB 를 건드리지 않는다.

## 커버리지·정책 한계

- 이번 수집은 2026-09 월간 1건이다. 2026 시즌 전체(대략 720 경기)·박스스코어·선수 기록·점수의 독립 교차 검증은 포함되지 않는다.
- KBO robots.txt Disallow 및 공식 이용약관 제14조 차항(자동 대량 수집 제한)을 Codex 측에서 검토한 뒤 추가 자동 요청을 중단했다. 재배포·상업적 활용·전체 시즌 반복 백필 허가가 확보됐다는 뜻이 아니다.
- 원본 응답의 `fetched_at` 은 저장 시각이며 제공자 측 확정 시각이 아니다. 종료 시각/원본 편성일 미제공분은 날조하지 않고 null 로 둔다.
- 범위 확장은 공식 제공/내보내기 경로와 허용 범위를 확인한 뒤 연결한다.

## 서버 재기동 안내

- 코드 변경(`app/db.py`, `app/main.py`, `app/seed.py`, `app/importers/*`)이 포함됐으므로 로컬에서 띄워 둔 앱 서버(포트 8765)는 최신 코드 반영을 위해 소유 프로세스만 재시작한다. Claude 는 해당 프로세스를 종료하지 않았다.
- QA 서버(포트 8766, `tmp/repaired.sqlite3`) 는 이번 적재 대상이 아니다.
