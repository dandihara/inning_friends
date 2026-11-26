# 남은 1차 기능 · KBO 데이터 경로 리서치

2026-11-26 Claude. 확인 방법: 공식 문서 직접 조회. 웹 검색 도구는 조직 설정으로 막혀 있어 알려진 공식 URL만 열람했다. 조회하지 못한 항목은 "미확인"으로 표시했다. 법률 해석이 아니며 출시 전 전문가 확인이 필요하다.

## 1. 출시 차단 요건 — 계정 삭제·로그인 (F1-13 연관, 우선순위 높음)

| 출처 | 확인 내용 | 우리 상태 |
|---|---|---|
| Apple App Review Guidelines 5.1.1(v) | 앱에서 계정 생성을 지원하면 앱 안에서 계정 삭제도 제공해야 함 | `DELETE /v1/me` 미구현 → iOS 심사 차단 요인 |
| Apple 4.8 Login Services | Google 등 제3자 로그인을 주 계정에 쓰면, 이름·이메일만 수집·이메일 비공개 가능·광고 추적 없음 조건의 동등한 로그인 옵션을 추가 제공해야 함(사실상 Sign in with Apple) | Google만 구현 → iOS 출시 시 Apple 로그인 필요 |
| Google Play User Data 정책 | 앱 내 계정 삭제 경로 + 앱 재설치 없이 접근 가능한 웹 삭제 요청 링크, 연관 데이터 삭제, 보관 시 사유 고지, Data safety 양식 응답 | 웹 삭제 페이지 없음 |

권장: 크루 다음 작업으로 계정 삭제를 두는 것. 설계 포인트 — 세션 전부 폐기, 직관 기록·팔로우·차단·크루 멤버십 삭제, owner인 크루는 자동 위임 또는 해산, 신고 기록은 보관 사유 고지 후 가명화, 재가입 시 Google subject 재연결 정책.

## 2. 크루 채팅 (F1-10)

- FastAPI WebSocket은 `Depends`/`Cookie`/`Query`를 그대로 쓸 수 있고, 인증 실패는 `HTTPException` 대신 `WebSocketException(code=1008)`으로 닫는 것이 공식 권장. 공식 예제는 자격 증명 존재만 보므로 실제로는 세션 검증 후 accept 해야 함.
- 공식 문서의 메모리 `ConnectionManager`는 "단일 프로세스에서만" 동작한다고 명시. 다중 워커면 pub/sub 필요.
- 문서가 안내하는 `encode/broadcaster`는 **2025-08-19 아카이브(읽기 전용), Alpha**. 신규 의존성으로 부적합 → redis-py asyncio pub/sub 직접 사용 또는 Postgres LISTEN/NOTIFY 권장.
- 이 프로젝트 적용안: 메시지는 DB에 먼저 영속(원안 `crew_messages`), 전송은 브로드캐스트. 재연결 시 `GET /crews/{id}/messages?before=` 커서로 누락 보충, `crew_read_states`로 안 읽은 수. 탈퇴/내보내기 시 해당 사용자의 열린 소켓을 즉시 닫아야 원안 "탈퇴 시 즉시 퇴장" 충족 — 크루 API의 탈퇴 경로에서 연결 관리자에 kick 이벤트를 발행하는 훅이 필요. 쿠키 인증 WebSocket은 CSRF 대신 Origin 검사로 CSWSH 방어.
- 로컬 단일 프로세스 MVP는 메모리 관리자로 시작하고 한계를 문서화하는 것이 현실적.

## 3. 사진 인증·부정 방지 (F1-16, F1-19)

- `imagehash`(BSD-2-Clause): average/perceptual/difference/wavelet/color/crop-resistant 해시 지원, `hash1 - hash2`가 해밍 거리. 원안의 pHash 재사용 차단에 그대로 사용 가능, 임계값은 실험으로 정해야 함(README 예시에서 서로 다른 이미지 거리 33).
- 처리 순서 제안: 크기·MIME 매직바이트 검사 → Pillow로 재인코딩(EXIF·GPS 제거 효과) → 촬영 시각은 재인코딩 전에 읽어 판정만 하고 원본 메타데이터는 저장하지 않음 → pHash 저장 → 비공개 오브젝트 저장(로컬은 MinIO, 원안 D-04).
- EXIF 촬영 시각은 쉽게 조작되므로 "사진 인증"은 보조 등급으로 유지(원안 등급 체계와 일치).

## 4. 현장 위치 인증 (F1-17)

- 「위치정보의 보호 및 이용 등에 관한 법률」 현행본(2025-10-01 시행, 법률 제21066호) 존재 확인. 위치정보지원센터(lbsc.kr)에 위치기반서비스사업 최초/변경 신고와 별도의 **소상공인 등 신고 트랙**이 있음을 확인.
- 미확인: 조문 원문(신고 시기, 개인위치정보 동의 요건). law.go.kr 본문이 도구로 로드되지 않음.
- 함의: 기기 좌표를 받아 서버에서 구장 반경을 판정하면 개인위치정보 처리로 볼 여지가 큼 → 상용 출시 전 신고·약관·동의 절차 확인 필요. 원안의 "원본 위치 미보관, 판정 결과만 저장"은 유지하되 그것만으로 신고 의무가 면제된다고 단정하지 말 것.
- 대안 검토 거리: 판정을 기기에서 하고 결과만 전송(위·변조 취약), 또는 구장 Wi-Fi/QR 체크인(위치정보 아님, 운영 협조 필요).

## 5. 공식 클립 (F1-14, F1-15)

- YouTube Data API 할당량 문서(조회 시점): 기본 일 10,000 유닛. `videos.list`, `playlistItems.list`, `channels.list` 각 1유닛. `search.list`는 별도 버킷에서 **하루 100회** 한도.
- 함의: 구단 공식 채널의 업로드 재생목록을 `playlistItems.list`로 폴링하는 방식이 search보다 압도적으로 경제적. 상세검색(F1-15)은 우리 DB 색인으로 처리해야 함.
- 개발자 정책: 비인가 API 데이터는 최대 30일 내 삭제 또는 갱신, 영상 다운로드·캐시·오프라인 재생 금지(임베드 플레이어만), YouTube 출처 표시, API가 준 지표를 그대로 표시, 사용자 요청 시 7일 내 삭제. → 원안 OPEN-10/11 "동영상·썸네일 다운로드 없음" 방침과 일치. 메타데이터 테이블에 `fetched_at`을 두고 30일 갱신 잡이 필요.

## 6. KBO 데이터 제공 경로 (2차 선수 분석·3차 AI 전제)

- koreabaseball.com: 이 도구의 robots 검사에서 **자동 접근 불허**로 응답(robots.txt 포함). 기존 문서의 "robots/약관이 자동 수집 제한" 판단과 일치. 정기 크롤링은 계속 보류가 맞음.
- 공공데이터포털(data.go.kr) "프로야구" 검색: 파일 7건, **Open API 0건**. 경기·선수 기록 데이터는 없음(뉴스 메타데이터, 구장 항공사진, 검색량·커뮤니티 버즈 지표 등, 일부는 2025-01-01 갱신 중단).
- 스포츠투아이(sports2i.com, KBO 공식 기록 업체로 알려짐): 홈페이지가 스크립트 렌더링이라 내용 확인 실패 → 데이터 라이선스·B2B 공급 조건 **미확인**. 상용화 시 KBO(한국야구위원회)·KBOP 및 기록 업체에 직접 문의가 정공법.
- 결론: 현재 확보된 2026 일정·결과 807건과 선수 표본은 사용자 요청 1회성 스냅샷으로 유지. 전 선수 확장은 (a) 라이선스 문의 회신 또는 (b) 사용자가 명시적으로 범위를 승인한 1회성 수집 중 하나가 선행되어야 함. 공개 저장소에는 원시 데이터 미게시 원칙 유지.

## 7. 우선순위 제안

1. 계정 삭제(iOS/Play 차단 요인) — 백엔드 단독으로 진행 가능
2. 크루 채팅(F1-10) — 크루 API 완료로 전제 충족
3. 크루 프런트 연결 — 현재 프런트 리뷰 종료 후
4. 사진 업로드 파이프라인(EXIF 제거·pHash)
5. 위치 인증 — 법적 확인 후
6. 클립 — 구단 채널 목록·API 키 확보 후

## 출처

- https://developer.apple.com/app-store/review/guidelines/
- https://support.google.com/googleplay/android-developer/answer/13327111
- https://fastapi.tiangolo.com/advanced/websockets/
- https://github.com/encode/broadcaster
- https://github.com/JohannesBuchner/imagehash
- https://developers.google.com/youtube/v3/determine_quota_cost
- https://developers.google.com/youtube/terms/developer-policies
- https://www.lbsc.kr/
- https://www.law.go.kr/법령/위치정보의보호및이용등에관한법률
- https://www.data.go.kr/tcs/dss/selectDataSetList.do?keyword=프로야구
