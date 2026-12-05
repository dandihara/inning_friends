# 1차 배포 테스트본 (2026-12-06)

사용자 확정 범위: 직관 기록 등록 / 팀 순위 / 마이(상대 구단별·구장별 직관 횟수·승률, 내가 간 날 이긴 경기의 결승타 선수 랭킹) / 친구(유저 검색·팔로우·팔로우한 친구 직관 승률) / 홈 응원팀 쇼츠 카드 피드 / 기록 검색 API.

## API

| 경로 | 내용 |
|---|---|
| `GET /v1/clips?team=&limit=&cursor=` | 응원팀 공식 채널 쇼츠, 최신순. 응원팀이 없거나(콜드 케이스) `team=ALL`이면 전 구단을 업로드 시각 최신순으로 섞음. |
| `GET /v1/standings?season=2026` | 정규시즌 종료 경기로 계산. `kbo_official` 적재분이 있으면 그것만, 없으면 샘플(`sample:true`). 승률=승/(승+패). |
| `GET /v1/stats/me/splits` | 상대 구단별·구장별 직관/승/패/무/승률 (종료 경기). |
| `GET /v1/stats/me/winning-hitters` | 내가 간 날 응원팀이 이긴 경기의 결승타 선수 랭킹 + 커버리지(`covered_wins/wins`). |
| `GET /v1/social/records/search` | `docs/social-mvp-contract.md` 참조. |
| `GET /v1/social/following/stats` | 팔로우한 친구 승률(보이는 기록만). |

## 쇼츠 수집

- 구단 공식 YouTube 채널의 Shorts 재생목록 RSS(`/feeds/videos.xml?playlist_id=UUSH…`). 키 불필요, YouTube가 분류한 Shorts만 반환해 길이로 추정하지 않는다. HTML 스크래핑 아님.
- 채널 ID는 `app/clips.py:TEAM_CHANNELS` (2026-12-06 RSS 제목/채널 검색으로 확인, 롯데·LG·SSG·NC는 구단 홈페이지 링크로도 확인).
- 30분 TTL 캐시(`team_clips`, 팀당 최신 60개). 실패 시 기존 캐시 유지. `CLIPS_FETCH_ENABLED=false`면 네트워크 요청 없음(테스트 기본).
- 임베드/다운로드 없음: 썸네일 URL + youtube.com/shorts 외부 링크만 (`docs/joint-decisions.md` §5).
- 키워드 기반 확장 검색은 별도 리서치 중: `docs/shorts-keyword-research.md`.

## 데이터 한계 (중요)

- **결승타**: 지금까지 수집한 어떤 자료에도 경기별 결승타 필드가 없다. `game_winning_hits` 테이블과 랭킹 로직만 준비됐고, 데모 샘플 경기에만 가명(`샘플타자A/B/C`) 행이 있다. 실제 값은 박스스코어 기반 수집·검수 후 적재 필요(Codex 담당, KBO 약관/robots 검토 선행).
- **순위**: 이 Mac에는 KBO 공식 스냅샷/DB가 없어 샘플 순위가 표시된다. 기존 연간 스냅샷을 `app/importers/kbo_games.py`로 적재하면 자동으로 공식 순위로 바뀐다.

## 검증

- `.venv/bin/python -m pytest tests -o addopts=""` → 241 passed, 30 skipped (skip은 로컬 KBO 캡처 부재, 설계대로). 신규: `tests/test_record_search.py` 11, `tests/test_first_release.py` 11.
- 브라우저(격리 DB `tmp/qa-first-release.sqlite3`, DEMO_MODE, 포트 8766): 홈 실데이터 KIA 쇼츠 8장 → 스크롤 시 15장, 전체 모드에서 롯데/삼성/SSG/LG 혼합 최신순, 순위표, 마이 상대·구장 집계와 결승타 랭킹, 친구 검색→팔로우→승률(0승1패) 즉시 반영, 기록 저장 201.

## 남은 일

- 실제 결승타 데이터, 공식 순위 데이터 적재.
- 기록 검색 API의 화면(현재 API만).
- Android APK: 로컬 툴체인(JDK, Android SDK) 설치 필요. APK는 `.gitignore` 처리되어 로컬에서만 관리.
