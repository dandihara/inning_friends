# KBO 1군 기록 수집 및 CSV 내보내기

2026-11-26에 Codex가 공식 공개 기록 폼에서 수집하고 Claude와 통합 코드를 검토한 로컬 스냅샷이다. 원본 데이터와 생성 파일은 `services/ai/artifacts/kbo-full/2026-11-26/`에 있으며 Git에서 제외한다.

## 검증한 범위

| 자료 | 기간 | 행 수 |
|---|---|---:|
| 정규시즌 타격 | 1982–2026 | 11,996 |
| 정규시즌 투구 | 1982–2026 | 7,971 |
| 정규시즌 수비, 포지션별 | 2001–2026 | 18,904 |
| 정규시즌 주루 | 2001–2026 | 8,348 |
| 포스트시즌 타격, 라운드별 | 1982–2026 조회 | 4,047 |
| 포스트시즌 투구, 라운드별 | 1982–2026 조회 | 2,425 |
| 타자 경기별 출전 기록 | 2026 정규시즌 | 18,816 |
| 투수 경기별 출전 기록 | 2026 정규시즌 | 7,105 |

시즌 통합 CSV는 53,691행·74열, 고유 선수 ID는 3,626개다. 경기별 기록은 시즌 행에 섞지 않는다. 2026년 경기별 자료의 고유 선수는 591명이며 타자/투수 역할별 대조 항목은 660개다. 과거 연도와 포스트시즌의 경기별 로그는 포함하지 않는다. 타자 Basic2 추가 지표는 2026만 확보했으며, 2025 요청 오류와 그 외 연도의 미수집은 구분한다.

## 공식 경로와 수집 방식

- 정규시즌: `https://www.koreabaseball.com/Record/Player/HitterBasic/Basic1.aspx`, `BasicOld.aspx`, `Basic2.aspx` 및 대응하는 `PitcherBasic` 페이지.
- 수비·주루: `https://www.koreabaseball.com/Record/Player/Defense/Basic.aspx`, `/Record/Player/Runner/Basic.aspx`.
- 경기별 로그: `/Record/Player/HitterDetail/Daily.aspx?playerId=...` 및 대응하는 `PitcherDetail` 페이지.
- 포스트시즌은 타자·투수 `BasicOld.aspx`만 사용한다. 현대 Basic1/2 화면은 시리즈 선택값을 표시하면서 정규시즌 행을 반환하는 사례가 확인되어 수집기가 거부한다.
- 일반 ASP.NET 공개 폼의 쿠키·hidden 필드·실제 선택 옵션을 사용한다. 요청 간격을 두고 오류 응답에서 중단하며, 성공한 응답은 재사용한다.
- 규정타석/이닝 미달 선수도 포함한다. 수비는 `POS_SC` 정렬로 같은 선수의 여러 포지션이 페이지 경계에서 뒤섞이는 문제를 피한다. 반복 페이지나 중복 자연키를 발견하면 완전 수집으로 인정하지 않는다.

## 실행 순서

프로젝트의 Python 가상환경에서 실행한다. 기본 수집은 검증된 정규시즌 핵심 항목이며, 추가 지표와 포스트시즌은 명시적으로 분리한다.

```powershell
.venv/Scripts/python.exe scripts/collect_kbo_records.py
.venv/Scripts/python.exe scripts/collect_kbo_records.py --years 2026:2026 --categories hitting_basic2
.venv/Scripts/python.exe scripts/collect_kbo_daily.py
.venv/Scripts/python.exe scripts/collect_kbo_records.py --root services/ai/artifacts/kbo-full/2026-11-26/postseason --categories hitting_legacy,pitching_legacy --series 4,3,5,7
.venv/Scripts/python.exe scripts/audit_kbo_collection.py --root services/ai/artifacts/kbo-full/2026-11-26
.venv/Scripts/python.exe scripts/audit_kbo_collection.py --root services/ai/artifacts/kbo-full/2026-11-26/postseason
.venv/Scripts/python.exe scripts/consolidate_kbo_records.py --root services/ai/artifacts/kbo-full/2026-11-26
.venv/Scripts/python.exe scripts/summarize_kbo_careers.py --root services/ai/artifacts/kbo-full/2026-11-26
.venv/Scripts/python.exe scripts/profile_kbo_statistics.py --root services/ai/artifacts/kbo-full/2026-11-26
.venv/Scripts/python.exe scripts/audit_kbo_daily.py --root services/ai/artifacts/kbo-full/2026-11-26
.venv/Scripts/python.exe scripts/export_kbo_dataset.py --root services/ai/artifacts/kbo-full/2026-11-26
```

원본 수집기가 모두 끝난 뒤 감사·통합·내보내기를 실행한다. 이전 G 정렬 수비 자료에서 페이지 중복이 확인된 경우 `repair_kbo_fielding.py --root ...`가 포지션 정렬로 해당 연도를 재조회한다. 예상 전체 행 수, 자연키 유일성, 기존의 모든 공통 통계 값이 일치해야만 교체하며 이전 자료는 격리한다.

## 품질과 해석

- 원본 응답의 체크섬, CSV 값·행 수, 연도·시리즈, 페이지 범위, 자연키를 대조한다. 최초 Windows 텍스트 저장의 줄바꿈 변환은 정확한 원본 텍스트 SHA-256이 일치할 때만 복원했다.
- 시즌 표는 선수·연도·시리즈·팀 기준으로 결합하며 수비에는 포지션을 추가한다. 중복키를 조용히 제거하거나 다대다 결합하지 않는다.
- 타율·출루율·장타율·OPS·ERA·WHIP 등 비율을 합하거나 평균 내지 않는다. 통산 값은 누적 개수와 아웃 수로 다시 계산한다. 이닝의 `1/3`, `2/3`은 소수점 이닝으로 해석하지 않는다.
- `metric_coverage.csv`에서 결측 및 전원 0인 항목을 확인한다. 과거 전원 0 항목을 임의로 완전한 관측값으로 간주하지 않는다.
- 경기별 CSV의 `same_date_sequence`는 원본에서 같은 날짜가 반복된 순서이며 공식 더블헤더 번호가 아니다. 원본에 게임 ID가 없어 비워 둔다.
- 독립 대조에서 2026년 역할별 660개 선수의 출전 수·누적 지표·투구 아웃 수가 일치했고, 별도 보관한 구자욱의 12시즌 기록 204개 값도 일치했다.
- 최종 ZIP은 명시된 CSV와 품질/설명 파일만 담는다. 원본 HTML, 오류 응답, 페이지 중복 이전 자료, 프로젝트 환경변수, 앱 DB는 포함하지 않는다.

## 회귀 검증

```powershell
.venv/Scripts/python.exe -m pytest tests/test_kbo_record_collection.py tests/test_consolidate_kbo_records.py tests/test_summarize_kbo_careers.py tests/test_export_kbo_dataset.py -q
```

검증은 실제 발견한 페이지 블록 경계, 중복 키, 잘못된 포스트시즌 응답, 세 표 결합, 이닝 분수, 비율 재계산, 정규/포스트시즌 매니페스트 경로, 더블헤더, 품질 실패 시 내보내기 거부와 ZIP 허용 목록을 다룬다.
