# SNS 첫 구현 범위와 계약

2026-11-26. 사용자 SNS 추가 요청. Codex 설계·검수, Claude 구현.

이번 범위: 실제 사용자 검색, 팔로우/맞팔 친구, 직관 기록 피드, 공개범위, 차단, 신고 접수. 크루 멤버십·실시간 채팅·사진·좋아요/댓글·알림은 이번 완료 범위로 주장하지 않는다.

## 권한

모든 /v1/social 경로는 기존 require_user를 사용한다. 쿠키 변경 요청의 CSRF/Origin 검사를 그대로 적용하고, 사용자의 ID를 요청 본문에서 신뢰하지 않는다.

기록 조회는 단일 정책을 재사용한다. 본인은 조회 가능. 그 외에는 양방향 차단이 없어야 하고, 프로필 privacy 또는 기록 privacy 중 하나라도 private이면 숨긴다. 둘 중 하나가 friends이면 맞팔 친구여야 한다. 나머지 public 기록은 로그인 사용자에게 공개한다. 검색/공개 프로필은 최소한의 id/nickname/team_code/관계만 반환하며 생년월일·이메일·세션을 절대 반환하지 않는다. private 프로필은 타인 검색/조회에서 숨긴다. 비공개 좌석은 모든 타인 응답에서 null로 만든다.

차단은 양방향 조회·검색·피드와 새 팔로우를 막고 기존 양방향 팔로우를 제거한다. 해제해도 관계를 복구하지 않는다. 접근 불가 사용자/기록은 404로 처리한다. 요청마다 현재 공개범위·차단을 적용한다.

## API (프런트·백엔드 공통)

User: {id, nickname, team_code, relation:{following, follows_you, is_friend}}.
List: {items:[...], next_cursor:null|string}. 오류는 기존 FastAPI detail.

- GET /v1/social/users?q=&limit=20&cursor=: 닉네임 부분 검색, 최소 2자, 자기 제외, 공개된 최소 프로필.
- GET /v1/social/users/{user_id}: 최소 프로필/관계.
- PUT /v1/social/follows/{user_id}: 팔로우, User 반환. 자기 자신/차단·접근 불가 대상 거부. 멱등.
- DELETE /v1/social/follows/{user_id}: 언팔로우, 204. 멱등.
- GET /v1/social/connections?kind=friends|following|followers&limit=20&cursor=: 본인 관계 목록, User List.
- GET /v1/social/feed?scope=friends|following&limit=20&cursor=: 기본 friends, 본인 기록 포함. friends는 맞팔, following은 내가 팔로우한 사람. (all은 2026-12-06 제거.) 조회 정책을 SQL 단계에서 적용한 후 limit.
- GET /v1/social/users/{user_id}/attendances?limit=20&cursor=: 단일 정책을 적용한 기록 List.
- GET /v1/social/attendances/{attendance_id}: 접근 가능한 기록 하나.
- GET /v1/social/blocks: 본인이 차단한 사용자 최소 목록 {items:[{id,nickname,team_code}],next_cursor:null}.
- PUT /v1/social/blocks/{user_id}: 차단, {ok:true}.
- DELETE /v1/social/blocks/{user_id}: 차단 해제, 204.
- POST /v1/social/reports: {target_type:user|attendance,target_id,reason:spam|harassment|privacy|other,detail?:최대1000자}, 201 {id,status:received}. 실제 저장하며 관리자 처리 기능은 아직 없다.

FeedItem:
{id,created_at,author:{id,nickname,team_code},game:{id,game_date,home_team,away_team,home_score,away_score,status,stadium_id,doubleheader_no},cheer_team,result,memo,privacy,seat,seat_private,verification}.

타인 seat_private=true면 seat=null. own이면 원래 좌석 허용. result는 기존 game_result_for를 재사용한다.
피드 정렬은 created_at DESC,id DESC. 커서는 크기/스키마/형식을 검증하고, 사용자/공개범위 필터를 우회하지 못한다. 관계·검색은 user_id ASC 기반 커서로 충분하다. 가입/팔로우 순서가 아닌 사용자 ID 정렬임을 명시한다.

## UI와 검증

클럽하우스 피드/친구 패널을 실제 API로 연결한다. 샘플은 capture=1 디자인 전용에만 유지한다. 빈 피드·로딩·오류·페이지 더 보기, 팔로우/친구 상태·언팔로우, 차단/해제·신고를 제공한다. 공개범위 설명을 사용자 말로 표시한다. 실시간 푸시로 꾸미지 않고 명시적 새로고침으로 반영한다. 크루/랭킹의 남은 샘플 상태를 실제 SNS로 오인시키지 않는다.

기존 DB 사용자1/기록12/경기825와 Google 로그인·사진 비공개 기본값을 보존한다. 테스트는 격리 DB에서 3명 이상의 관계·공개/친구/비공개·양방향 차단·커서·CSRF를 교차 검증한다. 실제 DOM으로 사용자 검색→팔로우→맞팔→피드→차단을 검증한다.

## 1차 배포 추가 API (2026-12-06)

- GET /v1/social/records/search?scope=me|friends|following(기본)&author_id=&team=&cheer_team=&stadium_id=&game_id=&date_from=&date_to=&result=W|L|D&q=&limit=&cursor=: 내 기록 + 내가 볼 수 있는 남의 기록 검색. 단일 공개범위 정책을 SQL 단계에서 먼저 적용하므로 필터는 결과를 좁히기만 한다. 숨김/차단/비공개 author_id는 404. FeedItem List.
- GET /v1/social/following/stats: 내가 팔로우한 사람의 직관 승률. 내가 볼 수 있는 기록만으로 계산(비공개·맞팔 아닌 friends 기록 제외). User + {visible_games,wins,losses,draws,winrate_pct,winrate_n}.
- GET /v1/social/rankings/friends?metric=winrate|count|stadiums: 나 + 팔로잉, 보이는 기록만.
- 정책 변경(2026-12-06): 피드·기록 검색의 scope=all(전체 공개) 제거. 연결된 사람 기록만 노출.
