# 디자인 자산 — 가칭 이닝메이트 / INNINGMATE

이 폴더는 로컬 프로토타입에서 생성한 **래스터 산출물**과 **토큰 정의**만 포함한다.
PNG는 Figma에서 참고 이미지로 사용할 수 있다. 편집 가능한 Figma 레이어 파일은 이번 묶음에 포함되지 않는다.

## 포함 파일

- `screens/01-home.png` … `12-onboarding.png` — 기준 390×844 CSS px의 2배 익스포트 (780×1688)
- `inningmate-all-screens.png` — 4열×3행 전체 보드 (export 스크립트 생성)
- `design-tokens.json` — 색/타이포/간격 토큰 (DTCG 유사 포맷)
- `brand-illustration.png` — Codex 원본 브랜드 일러스트 (1536×1024, 로컬 사용)
- `image-generation-prompt-full.txt` — Codex의 내장 `image_gen` 도구로 생성한 원본 일러스트의 전체 프롬프트. 일러스트는 **래스터 PNG**이며 편집 가능한 Figma 벡터 컴포넌트가 아니다. 화면 레이아웃 코드는 Claude가 작성했다.
- `inningmate-figma-pack.zip` — 위 산출물의 묶음 (export 스크립트가 생성)

## Figma에 가져오기

1. Figma → 새 파일 → 드래그&드롭으로 `screens/*.png`를 배치한다.
2. 각 이미지의 크기를 W390 × H844로 맞추면 원래 디자인 기준 크기가 된다. 원본 PNG는 2배 해상도이므로 선명하게 표시된다.
3. PNG의 글자·버튼·레이아웃은 하나의 이미지다. 편집 가능한 레이어가 필요하면 HTML/CSS/SVG 원본을 기준으로 별도 Figma 프레임과 컴포넌트를 제작한다.
4. 색/타이포는 `design-tokens.json`을 참고해 Figma Variables에 옮길 수 있다. 토큰 파일만으로 자동 매핑되지는 않는다.

## 래스터 vs 편집 가능 요소

- PNG 파일은 **이미지 참조용**이다. 레이아웃 치수 비교, 승인 자료, 스크린샷 공유용.
- 실제 편집은 `web/` 디렉터리의 HTML/CSS/SVG가 원본이다. 브라우저 DevTools로 즉시 수정 가능.
- 이 분리를 유지하면 디자이너가 Figma에서 옮긴 결정과 코드 수정이 충돌하지 않는다.

## 익스포트 재생성

로컬 서버가 `http://127.0.0.1:8765`에서 떠 있을 때 (`INNINGMATE_BASE`로 덮어쓰기 가능):

```bash
# 번들 chromium이 없으면 로컬 Chrome 실행으로 자동 폴백.
# C:/Program Files/Google/Chrome/Application/chrome.exe
# 다른 경로: INNINGMATE_CHROME=... node scripts/export-design.mjs
node scripts/export-design.mjs
```

스크립트는 `?capture=1` 쿼리로 단일 화면 라우트에 접속하고 `.screen[data-screen=id]` 요소만 캡처한다. capture 모드는 API 호출을 건너뛰고 샘플 데이터로 결정적 렌더하므로 서버 DB 상태와 무관하게 동일한 스냅샷을 만든다. 애니메이션/캐럿 깜박임 비활성.

보드는 별도 `/board.html` 경로에서 캡처한다. 결과물은 screens 폴더 안에 중복으로 포함되지 않는다.

## 범위에 대한 솔직한 표기

- "공식 영상 열기", "사진 선택" 등 미구현 CTA는 disabled 상태로 표기한다.
- 선수 수치, 친구/크루 목록, 랭킹 엔트리는 모두 가상 샘플. 서버 응답에도 `sample: true`가 포함된다.
- WebSocket·소셜 실시간·사진 EXIF·pHash·WPA·유사선수 추천은 **미구현**이며 "2차/3차 미리보기" 라벨로 표기한다.
- 브랜드 일러스트 (`brand-illustration.png`)는 Codex 내장 `image_gen` 도구로 1회 생성한 **래스터 PNG**다. 생성에 사용한 전체 프롬프트는 `image-generation-prompt-full.txt`에 그대로 보관한다. 화면 레이아웃/상호작용 코드(`web/`)는 Claude 가 작성했다. PNG 자체는 Figma 벡터 컴포넌트로 바로 편집할 수 없다. 벡터화가 필요하면 Figma 플러그인(Image Tracer 등)으로 재생성하거나 디자이너가 다시 그려야 한다.
