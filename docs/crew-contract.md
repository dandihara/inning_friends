# 크루(F1-09) 백엔드 계약

2026-11-26. Claude 구현, Codex 검수 대상. 채팅(F1-10)은 이 계약 범위 밖이다.

## 규칙

- 크루 인원 3~20명(원안 F1-09). 1~2명은 `status:"forming"`, 3명 이상 `"active"`. 기능은 forming에서도 동작하고 상태만 표시한다(결정 근거: 초대 수락 전까지 3명을 만들 방법이 없음).
- 정원 20명은 초대 생성과 수락 양쪽에서 검사. 수락 시점 검사는 단일 조건부 `INSERT…SELECT…WHERE` 로 원자 처리.
- 초대는 **맞팔 친구에게만**(원안). 초대자는 크루원이면 누구나 가능하나, 자기 맞팔 친구만 초대할 수 있다.
- 초대 대상이 **현재 크루원 누구와든 양방향 차단 관계**면 초대·수락 모두 거부. 사유는 일반 메시지로만 응답(차단 여부 탐지 방지).
- 수락 시점에 다시 검사: 크루 해산 여부, 정원, 사용자 크루 수(최대 10, 제품 가드), 초대자 잔류, 맞팔 유지, 차단. 실패 시 409, 초대는 pending 유지.
- 역할: owner/member. owner만 이름 변경·내보내기·위임·해산·모든 초대 취소. 초대자 본인도 자기 초대 취소 가능.
- owner는 다른 크루원이 있으면 탈퇴 불가(409, 위임 또는 해산). 혼자면 탈퇴=해산.
- 탈퇴/내보내기 시 그 사람이 보낸 pending 초대는 취소. 해산 시 크루원 삭제 + pending 초대 전부 취소, 크루 행은 `dissolved_at` 으로 보존.
- 차단은 크루에서 내보내지 않는다(원안 F1-11은 피드·채팅 숨김). 상세 응답의 `members[].blocked` 로 클라이언트가 숨김 처리.
- 비멤버는 크루 관련 모든 조회/변경에서 404.

## 가시성

랭킹·공동 캘린더는 기존 단일 정책 `record_visibility_where(viewer)` 를 그대로 적용한다. 크루 소속이 열람 범위를 넓히지 않는다. 따라서 같은 크루라도 보는 사람마다 집계가 다를 수 있고, 응답에 `basis:"viewer_visible_records"` 를 명시한다. 차단 관계 크루원은 랭킹에서 제외. 메모·좌석·생년월일은 응답에 없다.

## API

| 메서드 | 경로 | 설명 |
|---|---|---|
| POST | /v1/crews `{name}` | 생성(이름 NFC·공백정리·2~20자·제어문자 금지). 201 CrewDetail |
| GET | /v1/crews | 내 크루 목록 `{items:[CrewSummary],next_cursor:null}` |
| GET | /v1/crews/{id} | CrewDetail(멤버 포함) |
| PATCH | /v1/crews/{id} `{name}` | owner 이름 변경 |
| DELETE | /v1/crews/{id} | owner 해산, 204 |
| PUT | /v1/crews/{id}/owner `{user_id}` | owner 위임 |
| DELETE | /v1/crews/{id}/members/me | 탈퇴, 204 |
| DELETE | /v1/crews/{id}/members/{user_id} | owner 내보내기, 204 |
| POST | /v1/crews/{id}/invites `{user_id}` | 초대, 201 Invite(멱등: 같은 pending 반환) |
| GET | /v1/crews/{id}/invites | 크루의 pending 초대 |
| DELETE | /v1/crews/{id}/invites/{invite_id} | 초대 취소(초대자/owner), 204 |
| GET | /v1/crew-invites | 내가 받은 pending 초대(해산·차단 관계 제외) |
| POST | /v1/crew-invites/{id}/accept | 수락 → CrewDetail |
| POST | /v1/crew-invites/{id}/decline | 거절, 204 |
| GET | /v1/crews/{id}/rankings?metric=count\|winrate\|stadiums | 크루 내 랭킹. 승률은 10경기 이상만 순위, 나머지 rank null |
| GET | /v1/crews/{id}/calendar?month=YYYY-MM | 날짜→경기→참석 크루원, `verified_count`, `crew_confirmed`(인증 2명↑, F1-18 보조표시) |

CrewSummary: `{id,name,owner_id,my_role,member_count,max_members,min_active_members,status,created_at}`
CrewDetail: CrewSummary + `members:[{id,nickname,team_code,role,joined_at,blocked}]`
Invite: `{id,status,created_at,crew:{id,name,member_count},inviter:{id,nickname,team_code},invitee:{…}}`

모든 쓰기는 기존 `require_user`(쿠키+CSRF+엄격 Origin, DEMO에서만 bearer). 본문 `extra='forbid'`.

## 테이블 (추가형, init_db 멱등)

`crews(id,name,owner_id,created_at,dissolved_at)`, `crew_members(crew_id,user_id,role CHECK,joined_at, UNIQUE(crew_id,user_id))`, `crew_invites(crew_id,inviter_id,invitee_id,status CHECK,created_at,responded_at)` + `status='pending'` 부분 유니크 인덱스.

> **2026-11-26 사용자 결정:** 이번 배포에서는 크루를 제외하고 친구 기능만 사용한다. 크루 작업물(app/crew.py, app/crew_routes.py, tests/test_crew.py, 문서)은 삭제·수정하지 않고 그대로 보존한다. 단, 현재 app/main.py에 크루 라우터가 등록되어 있으므로 배포 전에는 라우터를 비활성화(예: FEATURE_CREWS 플래그 기본 off)하고 클럽하우스 '크루' 탭을 숨겨야 한다 — 사용자 승인 후 진행.
