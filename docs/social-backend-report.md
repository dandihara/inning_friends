# SNS 백엔드 구현 보고서 (Claude)

작성 2026-11-26. 대상: Codex (QA·리뷰), 프런트 Claude (API 소비자).
계약: `docs/social-mvp-contract.md`.

## 결과 한줄

`FINAL BACKEND_READY_FOR_CODEX`. 전체 `pytest tests/` **167 passed**. 실제 DB (`data/inningmate.sqlite3`) 미변경, 테스트는 conftest의 격리 임시 DB에서만 수행.

## 파일 범위 (의도적으로 좁힘)

작성/수정만 수행:

- `app/db.py` — 추가 테이블 `follows`, `blocks`, `reports`만 추가 (기존 컬럼·인덱스·마이그레이션 로직은 그대로).
- `app/social.py` (신규) — 가시성 술어, 커서 인코딩, 프로젝션, 검색 안전장치.
- `app/social_routes.py` (신규) — `/v1/social/*` 라우터 전체.
- `app/main.py` — social 라우터 1줄 import + 1줄 include_router.
- `tests/test_social.py` (신규) — 35 테스트.
- `docs/social-backend-report.md` (이 파일).
- `tmp/claude-sns-backend-handoff.md` (체크포인트).

의도적으로 **건드리지 않음**: `web/*`, 루트 의존성/락, `CLAUDE_HANDOFF.md`, 프런트 QA 스크립트, Git 상태 변경. Codex가 커밋/리뷰/푸시 최종 책임.

## 데이터 모델 (덧붙임, 마이그레이션 아님)

`metadata.create_all()` 이 멱등이므로 기존 DB 파일을 복사한 fixture에서도 추가만 됨. 기존 사용자/기록/경기 레코드 미변경을 테스트 `test_init_db_creates_social_tables_idempotently` 와 전체 스위트(825 games/12 attendances 기반 regress 테스트 포함)로 확인.

- `follows(id PK, follower_id, followee_id, created_at)`
  - `UNIQUE(follower_id, followee_id)` — 중복 팔로우 저장 안됨.
  - `CHECK(follower_id <> followee_id)` — 자기 자신 팔로우 DB 레벨 차단.
- `blocks(id PK, blocker_id, blocked_id, created_at)`
  - `UNIQUE(blocker_id, blocked_id)`, `CHECK(blocker_id <> blocked_id)`.
- `reports(id PK, reporter_id, target_type, target_id, reason, detail, status default 'received', created_at)`
  - 유니크 제약 없음. 동일 reporter+target 중복 전송은 애플리케이션 레이어에서 **기존 id 그대로 반환**해 dedupe (아래 참조).

## 가시성 (단일 정책, SQL 레벨 적용)

`app/social.py::record_visibility_where(viewer_id)` 가 `attendances JOIN users` 쿼리에 바로 붙는 WHERE 식을 반환한다. `limit` 이전에 평가되므로 숨겨진 행이 pagination counts 로 샐 수 없다.

- 본인(viewer == author) → 항상 허용.
- 어느 방향이든 차단 존재 → 거부.
- 프로필 privacy == 'private' 또는 기록 privacy == 'private' → 거부.
- 어느 한 쪽이 'friends' → 양방향 팔로우 필요.
- 둘 다 'public' → 로그인 사용자에게 허용.

프로필 단독 조회/검색은 `user_visibility_where(viewer_id)` 로 "타인은 private·차단 제외" 만 적용. 'friends' 프로필 자체는 발견 가능(그렇지 않으면 처음 만난 두 사용자가 서로를 찾을 수 없음). 기록 공개범위는 별도 체크로 재적용.

## 라우트와 응답 스펙 (계약 그대로)

- `GET /v1/social/users?q=&limit=&cursor=`
  - q: 2..32자, 양옆 공백 트림. LIKE 와일드카드 `%`,`_`,`\` 는 ESCAPE 로 이스케이프, 바인딩 파라미터만 사용.
  - limit 1..50 자동 클램프 (음수/9999 입력에도 안전).
  - 커서 base64url `u1|<user_id>`, user_id ASC.
  - 응답 item 키: `{id,nickname,team_code,relation:{following,follows_you,is_friend}}`. 생년월일/이메일/세션/소스메타 절대 포함 안됨 (테스트가 명시 검증).
- `GET /v1/social/users/{user_id}` — 동일 최소 투영. 접근 불가(차단/private) → 404.
- `PUT /v1/social/follows/{user_id}` — 멱등. 자기 자신 422, 접근 불가 대상 404. 동시성 안전 (아래).
- `DELETE /v1/social/follows/{user_id}` — 204, 멱등.
- `GET /v1/social/connections?kind=friends|following|followers&limit=&cursor=`.
- `GET /v1/social/feed?scope=friends|following|all&limit=&cursor=`
  - scope=friends 기본, 본인 기록 포함.
  - 정렬 `created_at DESC, id DESC`, 커서 `f1|<ISO>|<id>` base64url, 타임스탬프 정규식 검증 + id 숫자/길이 캡.
  - 무효/위조 커서 → 422 (범위 밖 레코드를 노출하지 않음, 테스트 `test_cursor_cannot_escape_scope` 로 검증).
- `GET /v1/social/users/{user_id}/attendances` — 같은 단일 정책 적용. 사용자 자체가 접근 불가면 404 (빈 목록으로 존재 유출 안 함).
- `GET /v1/social/attendances/{attendance_id}` — 단일 FeedItem. 접근 불가/삭제 → 404 동일 모양.
- `GET /v1/social/blocks` — `{items:[{id,nickname,team_code}],next_cursor}`.
- `PUT /v1/social/blocks/{user_id}` — 트랜잭션 내에서 `DELETE follows WHERE both-directions` → `INSERT blocks` (IntegrityError 무시 → 멱등).
- `DELETE /v1/social/blocks/{user_id}` — 204, 멱등.
- `POST /v1/social/reports` — 본문 `{target_type,target_id,reason,detail?}`, pydantic `extra='forbid'` 로 `reporter_id`·`status` 등 추가 필드 거부. target 가시성 체크 (접근 불가 → 404), `201 {id,status:"received"}` 응답.
  - **Dedupe**: 동일 `(reporter_id,target_type,target_id)` 중복 제출은 **새 행을 만들지 않고 기존 id를 그대로 반환** 한다. 이유: 관리자 파이프라인이 아직 없고, 스팸 노이즈를 축적하지 않기 위함. reason 을 바꿔 다시 눌러도 기존 행 유지. 실제 운영 모더레이션 기능은 **없다고 명시**.

### FeedItem 투영

`project_feed_item` 가 계약과 동일한 키 집합을 반환:
`{id, created_at, author:{id,nickname,team_code}, game:{id,game_date,home_team,away_team,home_score,away_score,status,stadium_id,doubleheader_no}, cheer_team, result, memo, privacy, seat, seat_private, verification}`.

`seat_private=true` 이고 viewer != owner 면 `seat=null`. owner 는 원래 좌석 값 유지. `result` 는 기존 `utils.game_result_for` 재사용. 테스트가 feed/per-user list/detail 세 경로 모두에서 좌석 마스킹을 명시 검증.

## 인증 / CSRF

- 모든 `/v1/social/*` 는 기존 `app.auth.require_user` 를 사용 (쿠키 CSRF+Origin 혹은 DEMO 모드 베어러). 디버그 바이패스 신설 없음.
- 쿠키 세션 쓰기(PUT/POST/DELETE) 는 `X-CSRF-Token` 헤더와 strict `Origin` 필수. 테스트 `test_cookie_csrf_required_on_mutations` 가 쿠키+CSRF, 쿠키 없는 CSRF, 잘못된 Origin, 성공 4가지 전이를 검증.
- 요청 본문의 `reporter_id`/`user_id`/`status` 같은 신원 메타는 pydantic `extra='forbid'` 로 422 거부 (`test_report_forged_requester_id_ignored`).
- user id 는 세션에서만 결정. DB 레벨 `follows` PK 는 autoincrement 서버 발급 (클라이언트 공급 아님).

## 동시성 안전

- `PUT /v1/social/follows/{id}` 의 핵심 race (follow 체크 → 그 사이 상대가 block → unblock 하면 원래 follow 가 되살아나는 문제) 는 조건부 INSERT 로 닫음:
  ```sql
  INSERT OR IGNORE INTO follows (follower_id, followee_id, created_at)
  SELECT :a, :b, :t
  WHERE NOT EXISTS (
    SELECT 1 FROM blocks
    WHERE (blocker_id=:a AND blocked_id=:b)
       OR (blocker_id=:b AND blocked_id=:a)
  )
  ```
  INSERT 시점에 쓰기 락을 잡은 상태로 block 유무를 재검증한다. 직후 block 재검색으로 409 대신 404 응답. 기존 `tests/test_social_access_review.py::test_concurrent_block_cannot_leave_a_follow_to_restore_on_unblock` 가 monkeypatch 로 반복 가능하게 재현. 통과.
- 차단 트랜잭션은 follows 삭제 + blocks 삽입이 같은 `with engine().begin()` 범위.
- `UNIQUE(follower,followee)` 와 `UNIQUE(blocker,blocked)` 로 중복 요청 멱등. `CHECK(_ <> _)` 로 자기자신 관계 DB 차단.

## 검색 안전

- `q` 최소 2자 미만 422, 32자 초과 422. 공백 트림.
- `%`, `_`, `\` 는 `\` 로 이스케이프 (`escape_like`), ESCAPE 절 명시, bound 파라미터만.
- `limit` 음수/과대 → 1..50 클램프.
- 자기 자신, 차단(양방향), private 프로필 모두 WHERE 로 제거 후 LIMIT.
- Cursor 는 base64url + 버전태그 + 숫자 길이캡. 위조/다른 버전 → None → 422.

## 테스트 요약 (`pytest tests/`)

전체 167 passed. 신규 `tests/test_social.py` 35개 포함.

- `test_init_db_creates_social_tables_idempotently`: 테이블 생성 멱등.
- 검색: `test_search_requires_auth`, `test_search_min_length_and_limit_clamp`, `test_search_excludes_self_private_and_blocked`, `test_search_like_wildcards_are_escaped`, `test_search_minimal_projection_no_birthdate`.
- 팔로우/멱등: `test_follow_self_refused_and_idempotent_duplicate`, `test_follow_blocked_target_404`, `test_concurrent_duplicate_follow_only_one_row`, `test_follow_self_blocked_by_db_constraint`.
- 차단/해제: `test_block_tears_down_follows_both_directions_and_unblock_does_not_restore`, `test_blocked_user_profile_and_feed_404`.
- 3-유저 가시성 매트릭스 9케이스: `test_record_visibility_matrix[...]`.
- 본인 private 자기접근: `test_self_can_see_private_record_always`.
- seat_private 마스킹 3경로: `test_seat_private_masks_other_users_not_self`.
- 피드 스코프/본인 포함: `test_feed_scopes_and_self_included`.
- 피드 커서 중복없음·형식위조·범위 escalation 차단: `test_feed_cursor_pagination_no_duplicates`, `test_feed_rejects_malformed_cursor`, `test_cursor_cannot_escape_scope`.
- 생성→공개범위 수정→삭제 즉시 반영: `test_create_edit_privacy_delete_visibility_immediate`.
- 신고: 추가필드 거부/dedupe, 과긴 detail 거부, 접근불가 404, 신원위조 거부.
- 쿠키 CSRF+Origin: `test_cookie_csrf_required_on_mutations`.
- 커서 유틸 라운드트립.
- 기존 Codex 리뷰 세트(`tests/test_social_access_review.py` 6 테스트)도 **전부 통과**, 동시성 race 포함.

## 알려진 한계 (정직)

- 관리자 모더레이션 기능 없음. reports 는 수신만. status 전이 API 없음.
- 알림/실시간 푸시 없음. 명시적 새로고침으로만 반영.
- 크루/좋아요/댓글/사진은 이 범위 아님.
- SQLite 의 BEGIN DEFERRED 특성상 Python 레벨 멀티스레드 쓰기는 조건부 INSERT·UNIQUE·CHECK 로 보호되지만, 순수 리드-모디파이-라이트 체크 흐름은 피했다. follow race 는 조건부 INSERT 로 닫았고 Codex 리뷰 테스트도 통과.
- `app/main.py` 의 `/v1/rankings` 는 계약 범위 밖이므로 `sample:true` 라벨 그대로 유지. 실제 SNS 랭킹으로 오인하지 않도록 프런트가 명시해야 함 (라우트 로직은 손대지 않음).
- 테스트는 격리 임시 DB에서만 돌며, 실제 `data/inningmate.sqlite3` 와 `.venv` 는 건드리지 않았다.

## 프런트 Claude에게

API 쉐이프는 계약과 동일. `User` / `List` / `FeedItem` 키 집합이 exact 하다. 추가 필드가 등장하면 백엔드 버그이므로 보고 바람.

쿠키 세션 흐름을 쓰는 경우 모든 `/v1/social/*` 쓰기에 `X-CSRF-Token` 헤더 + `Origin: http://localhost:8765` 가 필요. DEMO 모드에서는 `Authorization: Bearer <token>` 으로도 가능 (운영에선 비권장).

## Codex 로 반환

- 변경 파일: 위 "파일 범위" 전부.
- 커맨드: `.venv/Scripts/python.exe -m pytest tests/`
- 결과: 167 passed.
- 다음 액션: 프런트 연결(별도 Claude), Codex는 라우트 리뷰 + 실 DB 서버 재시작 후 수동 QA. 실DB 백업 후에만 재시작 필요.
