// 인라인 SVG 아이콘. width/height를 명시해 flex container에서 SVG 기본 300x150이 되는 것을 방지.
// stroke=currentColor, fill=none, stroke-width=1.8 공통. (clip 재생 삼각형과 dot만 fill 사용)
const A = `xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"`;

export const icon = {
  home: `<svg ${A}><path d="M3 11.5 12 4l9 7.5"/><path d="M5 10v9h14v-9"/></svg>`,
  cal:  `<svg ${A}><rect x="3.5" y="5" width="17" height="15" rx="2"/><path d="M8 3v4M16 3v4M3.5 10h17"/></svg>`,
  club: `<svg ${A}><circle cx="8" cy="10" r="3"/><circle cx="16" cy="10" r="3"/><path d="M3 20c0-3 3-5 5-5s5 2 5 5"/><path d="M12 20c0-3 3-5 5-5s4 2 4 5"/></svg>`,
  disc: `<svg ${A}><circle cx="12" cy="12" r="9"/><path d="m8 16 2.5-6 6-2.5-2.5 6z"/><circle cx="12" cy="12" r="1.2"/></svg>`,
  my:   `<svg ${A}><circle cx="12" cy="8" r="4"/><path d="M4 20c1.5-4 5-6 8-6s6.5 2 8 6"/></svg>`,
  plus: `<svg ${A}><path d="M12 5v14M5 12h14"/></svg>`,
  back: `<svg ${A}><path d="M15 5l-7 7 7 7"/></svg>`,
  chevron: `<svg ${A}><path d="M9 6l6 6-6 6"/></svg>`,
  clip: `<svg ${A}><rect x="3" y="6" width="18" height="12" rx="2"/><path d="m10 9 5 3-5 3z" fill="currentColor" stroke="none"/></svg>`,
  stadium: `<svg ${A}><path d="M3 15c3-4 15-4 18 0"/><path d="M3 15v4h18v-4"/><circle cx="12" cy="18" r="1"/></svg>`,
  jersey: `<svg ${A}><path d="M6 5l3-1 2 2h2l2-2 3 1 2 4-3 1v10H7V9L4 8z"/></svg>`,
  stitch: `<svg ${A}><circle cx="12" cy="12" r="9"/><path d="M5 9c3 2 11 2 14 0M5 15c3-2 11-2 14 0" stroke-dasharray="1 2"/></svg>`,
  lock: `<svg ${A}><rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/></svg>`,
  shield: `<svg ${A}><path d="M12 3l8 3v6c0 5-4 8-8 9-4-1-8-4-8-9V6z"/></svg>`,
  camera: `<svg ${A}><path d="M4 8h3l2-2h6l2 2h3v11H4z"/><circle cx="12" cy="13" r="3.2"/></svg>`,
  friend: `<svg ${A}><circle cx="9" cy="9" r="3.2"/><path d="M3 19c1-3 3-5 6-5s5 2 6 5"/><circle cx="17" cy="8" r="2.4"/></svg>`,
  send: `<svg ${A}><path d="M4 12l16-8-5 18-4-7z"/></svg>`,
  dot: `<svg ${A}><circle cx="12" cy="12" r="2" fill="currentColor" stroke="none"/></svg>`,
  search: `<svg ${A}><circle cx="11" cy="11" r="6"/><path d="M20 20l-4-4"/></svg>`,
  edit: `<svg ${A}><path d="M4 20h4L20 8l-4-4L4 16z"/></svg>`,
  trash: `<svg ${A}><path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/></svg>`,
};

export function wordmark() {
  return `<span class="wordmark">INNINGMATE</span>`;
}

export function brandMark() {
  return `<svg class="mark" xmlns="http://www.w3.org/2000/svg" width="28" height="28" viewBox="0 0 32 32" aria-label="InningMate">
    <circle cx="16" cy="16" r="14" fill="#F7F4EB" stroke="#153E35" stroke-width="1.6"/>
    <path d="M5 11c6 3 16 3 22 0M5 21c6-3 16-3 22 0"
          stroke="#EE8054" stroke-width="1.4" fill="none" stroke-dasharray="1.5 2.2"/>
  </svg>`;
}
