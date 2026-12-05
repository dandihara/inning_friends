// 인라인 SVG 아이콘 — 기능별 픽토그램.
// 규격: 24×24 그리드 · 라이브 영역 2px 패딩(2~22) · stroke 1.75 · round cap/join · fill 없음.
//       채움은 재생 삼각형·체크 점 같은 작은 강조에만 currentColor로 사용.
// 크기는 CSS가 맥락별로 정한다: 기본 20 / 탭바 24 / 섹션 머리 18 / 인라인 16.
// width/height 속성은 flex 컨테이너에서 SVG 기본 300×150으로 커지는 것을 막는 폴백.
const A = `xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"`;
const F = `fill="currentColor" stroke="none"`;

export const icon = {
  // ---- 탭바 -------------------------------------------------------------
  // 홈 = 집 지붕 + 홈플레이트 모양의 문.
  home: `<svg ${A}><path d="M3 11 12 3.5 21 11"/><path d="M5 9.5V20a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9.5"/><path d="M9.5 13.5h5v3.5L12 19l-2.5-2z"/></svg>`,
  // 캘린더 = 달력 + 직관한 날 체크.
  cal:  `<svg ${A}><rect x="3" y="5" width="18" height="16" rx="2.5"/><path d="M8 3v4M16 3v4M3 10h18"/><path d="m9 15.5 2 2 4-4"/></svg>`,
  // 클럽하우스 = 함께 응원하는 두 사람.
  club: `<svg ${A}><circle cx="9" cy="8" r="3"/><path d="M3.5 20a5.5 5.5 0 0 1 11 0"/><path d="M16 5.2a3 3 0 0 1 0 5.6"/><path d="M17 14.3a5.5 5.5 0 0 1 3.5 5.7"/></svg>`,
  // 선수탐색 = 돋보기 렌즈 안의 선수.
  disc: `<svg ${A}><circle cx="10.5" cy="10.5" r="7"/><path d="m20.5 20.5-4.9-4.9"/><circle cx="10.5" cy="8.8" r="1.8"/><path d="M7.3 14a3.6 3.6 0 0 1 6.4 0"/></svg>`,
  // 마이 = 프로필.
  my:   `<svg ${A}><circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/></svg>`,

  // ---- 공용 조작 ----------------------------------------------------------
  plus: `<svg ${A}><path d="M12 5v14M5 12h14"/></svg>`,
  back: `<svg ${A}><path d="m15 5-7 7 7 7"/></svg>`,
  chevron: `<svg ${A}><path d="m9 5 7 7-7 7"/></svg>`,
  search: `<svg ${A}><circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/></svg>`,
  edit: `<svg ${A}><path d="M4 20h4L19 9l-4-4L4 16z"/><path d="m13.5 6.5 4 4"/></svg>`,
  trash: `<svg ${A}><path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/></svg>`,
  send: `<svg ${A}><path d="M21 3 3 10.5l7 3 3 7z"/><path d="m10 13.5 4-4"/></svg>`,
  refresh: `<svg ${A}><path d="M20 11a8 8 0 0 0-14.5-4.5L4 8"/><path d="M4 3.5V8h4.5"/><path d="M4 13a8 8 0 0 0 14.5 4.5L20 16"/><path d="M20 20.5V16h-4.5"/></svg>`,
  external: `<svg ${A}><path d="M14 4h6v6M20 4l-9 9"/><path d="M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/></svg>`,
  dot: `<svg ${A}><circle cx="12" cy="12" r="2" ${F}/></svg>`,

  // ---- 기능 픽토그램 ------------------------------------------------------
  // 직관 티켓 (시즌 티켓 / 기록 등록): 양쪽 노치 + 절취선.
  ticket: `<svg ${A}><path d="M3 7a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v2.5a2.5 2.5 0 0 0 0 5V17a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-2.5a2.5 2.5 0 0 0 0-5z"/><path d="M15 5v2M15 11v2M15 17v2"/></svg>`,
  // 쇼츠 = 세로 9:16 프레임 + 재생.
  clip: `<svg ${A}><rect x="6" y="2.5" width="12" height="19" rx="3"/><path d="m10.5 9.5 4 2.5-4 2.5z" ${F}/></svg>`,
  // 팀 순위 = 시상대.
  rank: `<svg ${A}><path d="M9 21V9h6v12M3 21v-7h6M15 21v-5h6v5M2 21h20"/><path d="m12 3 .9 1.8 2 .3-1.45 1.4.35 2-1.8-1-1.8 1 .35-2L9.1 5.1l2-.3z"/></svg>`,
  // 상대 구단 = 맞선 두 방패.
  versus: `<svg ${A}><path d="M3 5.5 7.5 4 12 5.5V10c0 4-2.5 6.5-4.5 7.5C5.5 16.5 3 14 3 10z"/><path d="M14 9.5 17.5 8 21 9.5V13c0 3.6-2 5.7-3.5 6.5-1.5-.8-3.5-2.9-3.5-6.5z"/></svg>`,
  // 구장 = 관중석 볼 + 조명탑.
  stadium: `<svg ${A}><path d="M3 12c2.5 2 15.5 2 18 0"/><path d="M3 12v5c2.5 2.5 15.5 2.5 18 0v-5"/><path d="M5 11V4M19 11V4"/><path d="M3.5 4h3M17.5 4h3"/><path d="M12 15.5v2.5"/></svg>`,
  // 결승타 = 배트 + 공.
  bat: `<svg ${A}><path d="m19.5 3.5 1 1a1.4 1.4 0 0 1 0 2L10 17l-3-3L17.5 3.5a1.4 1.4 0 0 1 2 0z"/><path d="m7 14-3.5 3.5M5.2 19.8l-2-2"/><circle cx="17.5" cy="17.5" r="2.5"/></svg>`,
  // 야구공 (경기 선택 등).
  stitch: `<svg ${A}><circle cx="12" cy="12" r="9"/><path d="M7 4.6c2 2.2 2 12.6 0 14.8M17 4.6c-2 2.2-2 12.6 0 14.8"/></svg>`,
  // 응원팀 = 유니폼.
  jersey: `<svg ${A}><path d="M8.5 3.5 4 5.5 2.5 10l3 1V20.5h13V11l3-1L20 5.5l-4.5-2a3.5 3.5 0 0 1-7 0z"/></svg>`,
  // 좌석 = 접이식 관람석 의자.
  seat: `<svg ${A}><path d="M7 4h10a1 1 0 0 1 1 1v7H6V5a1 1 0 0 1 1-1z"/><path d="M4 12h16v3H4z"/><path d="M6 15v5M18 15v5"/></svg>`,
  // 메모 = 노트 + 연필 줄.
  memo: `<svg ${A}><path d="M5 3.5h10l4 4v13H5z"/><path d="M15 3.5v4h4M8.5 12h7M8.5 16h5"/></svg>`,
  // 공개범위 = 눈.
  eye: `<svg ${A}><path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="3"/></svg>`,
  lock: `<svg ${A}><rect x="5" y="10.5" width="14" height="10" rx="2"/><path d="M8 10.5V8a4 4 0 0 1 8 0v2.5"/></svg>`,
  shield: `<svg ${A}><path d="M12 3 20 6v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/><path d="m9 12 2 2 4-4"/></svg>`,
  camera: `<svg ${A}><path d="M3 8.5a1.5 1.5 0 0 1 1.5-1.5H7l2-2.5h6L17 7h2.5A1.5 1.5 0 0 1 21 8.5v10a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 18.5z"/><circle cx="12" cy="13" r="3.5"/></svg>`,
  // 친구 / 팔로우.
  friend: `<svg ${A}><circle cx="9.5" cy="8" r="3.5"/><path d="M3 20a6.5 6.5 0 0 1 13 0"/><path d="M17 8.5a3 3 0 0 0 0-5.5M21 20a6.5 6.5 0 0 0-3.5-5.8"/></svg>`,
  follow: `<svg ${A}><circle cx="9.5" cy="8" r="3.5"/><path d="M3 20a6.5 6.5 0 0 1 13 0"/><path d="M19 8v6M16 11h6"/></svg>`,
  following: `<svg ${A}><circle cx="9.5" cy="8" r="3.5"/><path d="M3 20a6.5 6.5 0 0 1 13 0"/><path d="m16 11 2 2 4-4"/></svg>`,
  block: `<svg ${A}><circle cx="12" cy="12" r="9"/><path d="m5.6 5.6 12.8 12.8"/></svg>`,
  // 승률 = 상승 그래프.
  trend: `<svg ${A}><path d="M3 20h18"/><path d="m4 15 5-5 4 3 7-7"/><path d="M15 6h5v5"/></svg>`,
  // 구장 정복 패스포트 = 여권 + 도장.
  passport: `<svg ${A}><rect x="4.5" y="2.5" width="15" height="19" rx="2"/><circle cx="12" cy="10.5" r="3.5"/><path d="M8.5 17.5h7"/></svg>`,
  calendarDay: `<svg ${A}><rect x="3" y="5" width="18" height="16" rx="2.5"/><path d="M8 3v4M16 3v4M3 10h18"/><circle cx="12" cy="15.5" r="1.5" ${F}/></svg>`,
};

export function wordmark() {
  return `<span class="wordmark">INNINGMATE</span>`;
}

// 앱바 브랜드 마크: 런처 아이콘과 같은 모티프(직관 티켓 + 야구공)의 축소판.
export function brandMark() {
  return `<svg class="mark" xmlns="http://www.w3.org/2000/svg" width="28" height="28" viewBox="0 0 32 32" role="img" aria-label="이닝메이트">
    <rect width="32" height="32" rx="8" fill="#153E35" stroke="none"/>
    <path d="M3 9.5a2 2 0 0 1 2-2h14.4a1.9 1.9 0 0 0 3.8 0H27a2 2 0 0 1 2 2v13a2 2 0 0 1-2 2h-3.8a1.9 1.9 0 0 0-3.8 0H5a2 2 0 0 1-2-2z" fill="#F7F4EB" stroke="none"/>
    <circle cx="11.4" cy="16" r="5.6" fill="#FFFEF8" stroke="#153E35" stroke-width="1.6"/>
    <path d="M8.6 12.3c1.5 1.9 1.5 5.5 0 7.4M14.2 12.3c-1.5 1.9-1.5 5.5 0 7.4" fill="none" stroke="#EE8054" stroke-width="1.4"/>
    <circle cx="24.6" cy="16" r="3" fill="#D9F278" stroke="none"/>
  </svg>`;
}
