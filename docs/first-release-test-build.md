# 1차 배포 테스트본 (2026-12-06)

사용자 확정 범위: 직관 기록 등록 / 팀 순위 / 마이(상대 구단별·구장별 직관 횟수·승률, 내가 간 날 이긴 경기의 결승타 선수 랭킹) / 친구(유저 검색·팔로우·팔로우한 친구 직관 승률) / 홈 응원팀 쇼츠 카드 피드 / 기록 검색 API.

## API

| 경로 | 내용 |
|---|---|
| `GET /v1/clips?team=&limit=&cursor=` | 응원팀 공식 채널 쇼츠, 최신순. 응원팀이 없거나(콜드 케이스) `team=ALL`이면 전 구단을 업로드 시각 최신순으로 섞음. |
| `GET /v1/standings?season=2026` | 정규시즌 종료 경기로 계산. `kbo_official` 적재분이 있으면 그것만, 없으면 샘플(`sample:true`). 승률=승/(승+패). |
| `GET /v1/stats/me/splits` | 상대 구단별·구장별 직관/승/패/무/승률 (종료 경기). |
| `GET /v1/stats/me/winning-hitters` | 내가 간 날 응원팀이 이긴 경기의 결승타 선수 랭킹 + 커버리지(`covered_wins/wins`). |
| `GET /v1/stats/me/win-heroes?kind=win\|save\|hr\|hit` | 선수탐색 '내 승리의 주역': 내가 간 날 응원팀이 이긴 경기의 응원팀 선수 승리투수·세이브·홈런·안타 합계 랭킹 + 커버리지. (기존 '간이 활약' 대체) |
| `GET /v1/social/records/search` | `docs/social-mvp-contract.md` 참조. |
| `GET /v1/social/following/stats` | 팔로우한 친구 승률(보이는 기록만). |
| `GET /v1/social/rankings/friends?metric=winrate\|count\|stadiums` | 친구 랭킹: 나 + 내가 팔로우한 사람, 보이는 기록만. 샘플 없음. |

## 공개 범위 정책 (2026-12-06 사용자 결정)

- 내 기록과 나와 연결된 사람(맞팔/팔로잉)의 기록만 본다. 피드와 기록 검색에서 `scope=all`(전체 공개)을 없앴다(422).
- 랭킹은 **친구 랭킹**과 **크루 내 랭킹**을 따로 둔다. 크루 랭킹은 기존 `GET /v1/crews/{id}/rankings`를 쓰며, `FEATURE_CREWS=false`인 1차 테스트본에서는 '크루 기능과 함께 열려요' 안내가 나온다. 기존 샘플 `/v1/rankings`는 화면에서 더 이상 쓰지 않는다.
- 프로필·기록 상세도 같은 정책: public 기록은 나를 팔로우한(연결된) 사람에게만, friends 기록은 맞팔에게만 보인다. 연결되지 않은 사람은 public이라도 404(`app/social.py:record_visibility_where`). 크루 랭킹도 같은 정책을 따른다.

## 쇼츠 수집

- 구단 공식 YouTube 채널의 Shorts 재생목록 RSS(`/feeds/videos.xml?playlist_id=UUSH…`). 키 불필요, YouTube가 분류한 Shorts만 반환해 길이로 추정하지 않는다. HTML 스크래핑 아님.
- 채널 ID는 `app/clips.py:TEAM_CHANNELS` (2026-12-06 RSS 제목/채널 검색으로 확인, 롯데·LG·SSG·NC는 구단 홈페이지 링크로도 확인).
- 30분 TTL 캐시(`team_clips`, 팀당 최신 60개). 실패 시 기존 캐시 유지. `CLIPS_FETCH_ENABLED=false`면 네트워크 요청 없음(테스트 기본).
- 앱 내 재생: 카드를 누르면 세로 전체화면 플레이어(YouTube 공식 임베드)가 열리고 ▲▼·스와이프·휠·방향키로 넘긴다. 다운로드/저장 없음 (`docs/joint-decisions.md` §6 변경 기록).
- 키워드 기반 확장 검색은 별도 리서치 중: `docs/shorts-keyword-research.md`.

## 디자인·캐릭터

- 아이콘·UI 폴리싱(디자인 세션): 앱 아이콘 원본 `design/app-icon/`, 파비콘·PWA 아이콘 `web/assets/icons/`, `manifest.webmanifest`.
- 10개 구단 응원 캐릭터(가칭, 공식 마스코트와 무관): `design/characters/`(README에 팀별 컨셉), 앱용 `web/assets/characters/<SLUG>{,-win,-lose}.svg`. 마이 프로필에 응원팀 캐릭터, 홈 시즌 티켓에 최근 직관 결과(승/패)에 따른 표정.

## 데이터 한계 (중요)

- **승리투수·세이브·홈런·안타(경기별)**: `game_player_stats` 테이블과 랭킹만 준비. 데모 경기에만 가명 샘플(`샘플투수/샘플타자/샘플마무리`). 실제 값은 결승타와 같이 박스스코어 적재 필요.
- **결승타**: 지금까지 수집한 어떤 자료에도 경기별 결승타 필드가 없다. `game_winning_hits` 테이블과 랭킹 로직만 준비됐고, 데모 샘플 경기에만 가명(`샘플타자A/B/C`) 행이 있다. 실제 값은 박스스코어 기반 수집·검수 후 적재 필요(Codex 담당, KBO 약관/robots 검토 선행).
- **순위**: 이 Mac에는 KBO 공식 스냅샷/DB가 없어 샘플 순위가 표시된다. 기존 연간 스냅샷을 `app/importers/kbo_games.py`로 적재하면 자동으로 공식 순위로 바뀐다.

## 검증

- `.venv/bin/python -m pytest tests -o addopts=""` → 244 passed (공개범위·주역 변경 후), 이전 241 passed, 30 skipped (skip은 로컬 KBO 캡처 부재, 설계대로). 신규: `tests/test_record_search.py` 11, `tests/test_first_release.py` 11.
- 브라우저(격리 DB `tmp/qa-first-release.sqlite3`, DEMO_MODE, 포트 8766): 홈 실데이터 KIA 쇼츠 8장 → 스크롤 시 15장, 전체 모드에서 롯데/삼성/SSG/LG 혼합 최신순, 순위표, 마이 상대·구장 집계와 결승타 랭킹, 친구 검색→팔로우→승률(0승1패) 즉시 반영, 기록 저장 201.

## 남은 일

- 실제 결승타 데이터, 공식 순위 데이터 적재.
- 기록 검색 API의 화면(현재 API만).
- Android APK: 로컬 툴체인(JDK, Android SDK) 설치 필요. APK는 `.gitignore` 처리되어 로컬에서만 관리.
