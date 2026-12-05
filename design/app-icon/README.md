# 앱 아이콘 · UI 아이콘 — 가칭 이닝메이트

## 앱 아이콘 컨셉

**직관 티켓 + 야구공 + 체크** — "경기장에 간 날을 기록한다"는 핵심 기능을 그대로 그렸다.
forest 바탕(+옅은 내야 다이아), ivory 티켓(절취선·노치), 오렌지 실밥 야구공, lime 체크.
구단 로고·KBO 로고·선수 이미지·실존 유니폼 없음. 앱바 브랜드 마크(`icons.js brandMark`)도 같은 모티프.

미리보기: `preview-sheet.png` (풀블리드 / 둥근 사각 / 원형 / adaptive 전경 / 48·32·24·16px / 단색)

## 파일

| 파일 | 용도 |
|---|---|
| `icon-master-1024.png` | 1024 마스터 (풀블리드 정사각, 런처가 마스크) |
| `play-store-512.png` | Play 스토어 등록용 512 |
| `adaptive-foreground-1024.png` / `adaptive-background-1024.png` | Android adaptive icon 분리본 (108dp 캔버스, 전경은 66dp 안전원 안) |
| `adaptive-monochrome-1024.png` | Android 13+ 테마 아이콘(단색) |
| `android/res/mipmap-*/ic_launcher*.png` | mdpi~xxxhdpi 레거시/원형/전경/배경/단색 — APK 프로젝트 `app/src/main/res/`에 그대로 복사 |
| `android/res/mipmap-anydpi-v26/ic_launcher(_round).xml` | adaptive-icon 정의 (monochrome 포함) |
| `android/res/values/ic_launcher_colors.xml` | `ic_launcher_background`, `splash_background` = #153E35 |
| `web/favicon.ico` · `favicon.svg` · `favicon-16/32.png` | 웹 파비콘 (16~32px 전용 단순화 도안) |
| `web/pwa-192.png` · `pwa-512.png` · `pwa-maskable-512.png` · `apple-touch-icon-180.png` | PWA/홈 화면 |
| `src/*.svg` | 모든 PNG의 벡터 원본 (빌드 스크립트가 생성) |
| `ui-icons-sheet.png` | 앱 내 UI 아이콘 전체 시트 |

앱이 실제로 서빙하는 사본은 `web/assets/icons/`, 매니페스트는 `web/assets/manifest.webmanifest`.

## 재생성

```bash
npm i --no-save sharp   # 또는 sharp가 설치된 폴더를 SHARP_DIR로 지정
node design/app-icon/build-icons.mjs
```

## UI 아이콘 규격 (`web/assets/icons.js`)

- 24×24 그리드, 라이브 영역 2~22, `stroke-width 1.75`, round cap/join, 채움 없음
  (재생 삼각형·점 같은 작은 강조만 `currentColor` 채움).
- 크기는 맥락별 CSS: 탭바 24 · 기본 20 · 섹션 머리 18 · 칩/인라인 16. 색은 `currentColor`.
- 모든 아이콘 `aria-hidden` — 의미는 옆 텍스트나 버튼 `aria-label`이 전달.
- 기능 매핑: 홈=집+홈플레이트 문, 캘린더=달력+직관 체크, 클럽하우스=두 사람, 선수탐색=렌즈 속 선수, 마이=프로필,
  시즌 티켓/기록=ticket, 팀 순위=rank(시상대), 쇼츠=clip(세로 9:16+재생), 상대 구단=versus(방패 둘), 구장=stadium,
  결승타=bat, 경기=stitch(공), 응원팀=jersey, 좌석=seat, 메모=memo, 공개범위=eye, 사진=camera,
  팔로우=follow / 팔로잉=following, 차단=block, 친구 승률=trend, 패스포트=passport.

## 토큰 추가 (`styles.css :root`)

| 토큰 | 값 | 이유 |
|---|---|---|
| `--mute` | #5C6B62 (구 #6E7F75) | ivory 위 5.1:1 (AA) |
| `--orange-strong` | #C4522A | 흰 글자 CTA 4.6:1. 브랜드 `--orange`(#EE8054)는 흰 글자와 2.7:1이라 장식용 |
| `--ok-ink` / `--warn-ink` / `--tie-ink` | #256B41 / #A63F17 / #6B5B2E | 승·패·무 태그 글자 AA |
| `--tap` | 44px | 최소 터치 타깃 |
| 입력 테두리 | #9A9070 | 비텍스트 대비 3.1:1 (1.4.11) |

## 화면 공통 규칙 (jakubkrehel/skills 적용, `.claude/skills/`에 MIT 사본)

- **better-ui**: 카드 깊이는 `--shadow-border` 그림자 링 + `border: 1px solid transparent`(forced-colors 대비). 표·입력·구분선은 보더 유지.
  콘텐츠 이미지(쇼츠 썸네일·히어로) 1px 인셋 외곽선 `oklch(0 0 0 / 0.1)`. 호버는 `@media (hover: hover)` 안에서만.
  아이콘 획은 `vector-effect: non-scaling-stroke`로 렌더 픽셀 고정: 일반 1.5 · 굵은 라벨/버튼 2 · 탭 1.75(활성 2.25) · 주요 CTA 2.5.
  아이콘 쪽 패딩을 줄이는 광학 정렬(`.icon-chip`). 스크롤 영역·모달 `overscroll-behavior: contain`.
- **better-motion**: 버튼 누름 `scale: 0.96` / 150ms / ease-out, 카드·주요 CTA는 0.98, 비활성 제외. `transition: all` 없음.
  스켈레톤 루프는 `linear`, `prefers-reduced-motion`에서 정지.
- **better-typography**: 루트 antialiased, 본문 line-height 1.5, 제목 `text-wrap: balance`, 설명 `text-wrap: pretty`,
  한국어 `word-break: keep-all`, 입력 16px(iOS 확대 방지), 숫자 tabular-nums.
- **better-writing**: 해요체 통일, 빈 상태는 "무엇이 비었는지 + 다음 행동", 오류는 실패 내용 + 다시 시도,
  placeholder는 예시(“예: …”), 삭제 확인은 대상과 결과를 명시("이 직관 기록을 삭제할까요? 삭제하면 되돌릴 수 없어요.").
