# KBO 1군 AI 자료 가용성·표본 검증

작성일: 2026-11-26. 수집·검증: Codex. 전 선수/전 연도 수집 완료 보고서가 아니라 공식 화면과 제한된 응답을 검사한 결과다.

## 보관 위치와 실제 수량

로컬 전용: services/ai/artifacts/kbo-records/2026-11-26/.

- normalized/player-game-sample.json 및 CSV: 2026 정규시즌 타자 114행, 투수 17행.
- normalized/player-season-sample.json 및 CSV: 타자·투수 각 1명, 시즌 요약 2행.
- normalized/hitter-career-sample.json 및 CSV: 타자 1명의 2015~2026년 시즌 기록 12행.
- raw/: 받은 HTML/robots 원문.
- audit-manifest.json: 최종 가용성 범위·SHA-256·수량·제외 응답.
- quality-report.json: 경기 수, 누적 기록 및 이닝 아웃 수 비교 결과.

타자는 구자욱(62404), 투수는 박준영(56709)이다. 일자별 131행의 날짜 범위는 2026-03-28~2026-10-04다. 타자 시즌 요약과 경력의 2026 행은 같은 선수·시즌이므로 독립 훈련 표본 두 개로 세지 않는다.

## 확인한 범위

공식 기록실 시즌 선택지는 1982~2026(45시즌), 개인 일자별 화면은 2001~2026(26시즌)이다. 9999 같은 집계 센티널은 연도에서 제외했다. 모든 연도의 실제 데이터와 전 선수 완전성은 확인하지 않았다.

기본 화면에 한국시리즈(7)가 선택되어 있어 일자별/경력 자료는 공개 폼에서 정규시즌(0)을 명시해 조회했고, 반환 선택값을 확인했다. 선수·시즌 단위의 응답에서 월별 표를 함께 얻을 수 있음을 확인했다. API 키나 유료 자료 계약을 사용하지 않았다.

## 품질 검사

- 일자별 타자 114행 = 시즌 G 114. PA/AB/R/H/2B/3B/HR/RBI/SB/CS/BB/HBP/SO/GDP 합계 비교 통과.
- 일자별 투수 17행 = 시즌 G 17. TBF/H/HR/BB/SO/R/ER 합계 비교 통과.
- 투수 IP의 분수 표기를 아웃 수로 변환해 합계 150아웃 = 50이닝 검증. 투수 요약에 HBP 열이 없어 그 항목의 시즌 교차 검증은 하지 않았다.
- 시즌 경력의 2015~2026 12개 연도 확인.
- 전체 프로필 문서의 최근 10경기 표와 정규시즌 전체 일자별 표를 구분.
- 탐색 중 TeamRankDaily 링크가 잡힌 응답 2개는 팀 순위 자료로 판정해 제외. 최종 투수 일자별 자료는 파일명에 pitcher-daily-player를 사용한다.

일자별 표에는 검증된 공식 game_id가 없어 null로 보관한다. 동일 날짜 순번은 원문 행 구분용이며, 공식 더블헤더 번호로 주장하지 않는다. 이적 선수의 당시 팀과 경기 매칭은 추가 검증 대상이다. 원시 수치·결측을 유지하고 임의 보정값을 공식 기록으로 넣지 않았다.

## 학습에 쓰려면 추가로 필요한 것

두 선수 표본은 연결·정규화 가능성 검증용이다. 정확한 예측에는 여러 해의 전 선수 기록과 선수 ID/나이/역할/기회, 리그·구장 환경 및 시간순 검증 데이터가 필요하다. 미래 라벨, 이적 분할, 미출장/자료 누락과 선수·연도 중복을 정리해야 한다.

공식 사이트의 일반 robots 규칙은 User-agent:* / Disallow:/다. 반복 자동 수집을 시작하지 않았다. 대량 제공·학습·상업 재사용 범위는 확정하지 않았으며, 현재 원문과 정규화 데이터는 Git에서 제외해 로컬 보관한다. 전체 선수/다년 자료 확장은 허용되는 제공 경로와 누락 점검을 포함해 별도로 정한다.

출처: [타자 기록실](https://www.koreabaseball.com/Record/Player/HitterBasic/Basic1.aspx), [구자욱 기본 기록](https://www.koreabaseball.com/Record/Player/HitterDetail/Basic.aspx?playerId=62404), [일자별 기록](https://www.koreabaseball.com/Record/Player/HitterDetail/Daily.aspx?playerId=62404), [통산 기록](https://www.koreabaseball.com/Record/Player/HitterDetail/Total.aspx?playerId=62404), [박준영 기본 기록](https://www.koreabaseball.com/Record/Player/PitcherDetail/Basic.aspx?playerId=56709), [일자별 기록](https://www.koreabaseball.com/Record/Player/PitcherDetail/Daily.aspx?playerId=56709).
