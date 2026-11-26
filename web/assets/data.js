// 샘플(가상) 데이터. capture=1 모드와 서버 미연결 상태의 폴백에서만 사용된다.
// 서버와 수치가 일치해야 한다 (8승 3패 1무, 72.7%, 4구장).
export const profile = {
  nickname: "문득야구",
  team: "KIA",
  team_name: "KIA 타이거즈",
  team_color: "#EA0029",
  level: 3,
  level_label: "레벨 3 · 열혈 팬",
  total: 12, wins: 8, losses: 3, draws: 1,
  winrate_str: "72.7%", winrate_den: 11,
  stadiums: ["GWJ", "ICM", "DGS", "GGC"],
  stadium_count: 4,
};

// 실제 KBO 9개 홈구장 (LG/두산 공유 잠실). 제주는 KBO 홈구장이 아니다.
export const stadiumsMap = {
  GWJ: "광주", SJM: "잠실", ICM: "인천", CWM: "창원", BSS: "사직",
  DGS: "대구", SWK: "수원", DJH: "대전", GGC: "고척",
};
// 대전은 2025 신축 '대전 한화생명 볼파크'.
export const stadiumFullName = {
  GWJ: "광주-기아 챔피언스필드", SJM: "서울 잠실야구장",
  ICM: "인천 SSG랜더스필드", CWM: "창원 NC파크",
  BSS: "부산 사직야구장", DGS: "대구 삼성라이온즈파크",
  SWK: "수원 케이티위즈파크", DJH: "대전 한화생명 볼파크",
  GGC: "고척 스카이돔",
};

export const teamColor = {
  KIA: "#EA0029", LG: "#C30452", "두산": "#131230", SSG: "#CE0E2D",
  NC: "#315288", "롯데": "#041E42", "삼성": "#074CA1", KT: "#333333",
  "한화": "#F28E2B", "키움": "#570514",
};

// 2026-09 월 캘린더 샘플 (서버 시드와 일치).
export const septRecords = {
  "2026-09-02": { result: "C", label: "취소", memo: "우천 취소" },
  "2026-09-05": { result: "W", label: "승", game: "키움 1 : 5 KIA", place: "고척" },
  "2026-09-09": { result: "P", label: "연기", memo: "우천 연기" },
  "2026-09-12": { result: "W", label: "승", game: "KIA 6 : 5 LG", place: "광주" },
  "2026-09-19": { result: "W", label: "승", game: "KIA 7 : 2 두산", place: "광주" },
  "2026-09-26": { result: "W", label: "승", game: "SSG 4 : 8 KIA", place: "인천" },
};

export const recentTicket = {
  date: "2026-09-26",
  home: "SSG", away: "KIA", home_score: 4, away_score: 8,
  stadium: "인천 SSG랜더스필드", seat: "원정 3루 301블록 (비공개)",
  result: "W", memo: "시즌 마지막 직관. 승리로 마무리.",
};

export const friendsFeed = [
  { who: "덕아웃조교", team: "LG", msg: "같은 경기 직관! 9/12 KIA-LG 끝내기",
    chip: "함께 본 경기", avatar: "덕" },
  { who: "SSG마니아", team: "SSG", msg: "인천은 언제나 야구 보기 좋아",
    chip: "친구 피드", avatar: "SS" },
];

// 크루 멤버 수는 3~20 제한 안. 광주본진메이트 8명.
export const crews = [
  { name: "광주본진메이트", members: 8, badge: "크루" },
  { name: "원정러너즈",     members: 11, badge: "원정전문" },
];

export const rankings = {
  winrate: [
    { nickname: "덕아웃조교", team: "LG",  value: 73.3, n: 15, verified: true },
    { nickname: "문득야구",  team: "KIA", value: 72.7, n: 11, verified: true, me: true },
    { nickname: "사직응원단", team: "롯데", value: 66.7, n: 15, verified: true },
    { nickname: "잠실러너",  team: "두산", value: 60.0, n: 15, verified: true },
    { nickname: "수원위즈",   team: "KT",  value: 54.5, n: 22, verified: false },
    { nickname: "SSG마니아",  team: "SSG", value: 50.0, n: 14, verified: false },
    { nickname: "라팍지기",   team: "삼성", value: 50.0, n: 16, verified: true },
    { nickname: "고척팬",    team: "키움", value: 47.4, n: 19, verified: true },
    { nickname: "대전독수리", team: "한화", value: 41.7, n: 12, verified: true },
  ],
  count: [
    { nickname: "수원위즈", team: "KT",  value: 22, verified: false },
    { nickname: "고척팬",  team: "키움", value: 20, verified: true },
    { nickname: "사직응원단", team: "롯데", value: 17, verified: true },
    { nickname: "라팍지기", team: "삼성", value: 17, verified: true },
    { nickname: "잠실러너", team: "두산", value: 16, verified: true },
    { nickname: "덕아웃조교", team: "LG", value: 15, verified: true },
    { nickname: "SSG마니아", team: "SSG", value: 14, verified: false },
    { nickname: "문득야구", team: "KIA", value: 12, verified: true, me: true },
    { nickname: "대전독수리", team: "한화", value: 12, verified: true },
  ],
  stadiums: [
    { nickname: "수원위즈", team: "KT",  value: 8, verified: false },
    { nickname: "사직응원단", team: "롯데", value: 7, verified: true },
    { nickname: "덕아웃조교", team: "LG", value: 6, verified: true },
    { nickname: "라팍지기", team: "삼성", value: 6, verified: true },
    { nickname: "잠실러너", team: "두산", value: 5, verified: true },
    { nickname: "고척팬",  team: "키움", value: 5, verified: true },
    { nickname: "SSG마니아", team: "SSG", value: 4, verified: false },
    { nickname: "대전독수리", team: "한화", value: 4, verified: true },
    { nickname: "문득야구", team: "KIA", value: 4, verified: true, me: true },
  ],
};

export const players = [
  { num: 7, name: "서하준", team: "KIA", role: "외야수", seen: 11, hits: 15, hr: 3 },
  { num: 44, name: "박도현", team: "KIA", role: "1루수", seen: 10, hits: 13, hr: 4 },
  { num: 18, name: "강태오", team: "KIA", role: "투수", seen: 8, era: 2.86, k: 52 },
  { num: 3,  name: "정윤서", team: "KIA", role: "유격수", seen: 9, hits: 11, hr: 1 },
  { num: 55, name: "오시온", team: "KIA", role: "포수", seen: 7, hits: 9,  hr: 2 },
];

export const chatMessages = [
  { who: "덕아웃조교", text: "다들 오늘 광주 가시죠?", side: "in" },
  { who: "문득야구",   text: "저는 3루 내야 블록이요!", side: "me" },
  { who: "덕아웃조교", text: "저도 3루! 중간에 인사해요", side: "in" },
  { who: "크루봇",     text: "[기록 공유] 9/12 KIA 6:5 LG · 끝내기 승리", side: "in", kind: "ticket" },
  { who: "문득야구",   text: "오늘 끝내기 미쳤다 ㅠㅠ", side: "me" },
];

export const officialClips = [
  { title: "9회말 끝내기 2루타 (가상)", source: "공식 채널", team: "KIA",
    duration: "0:38", note: "외부 공식 채널 수동 큐레이션 예시" },
  { title: "선발 투수 8이닝 무실점 (가상)", source: "공식 채널", team: "KIA",
    duration: "1:12", note: "외부 공식 채널 수동 큐레이션 예시" },
  { title: "주말 홈런 2연타 (가상)", source: "공식 채널", team: "KIA",
    duration: "0:52", note: "외부 공식 채널 수동 큐레이션 예시" },
];

export const tabs = [
  { id: "home",      label: "홈" },
  { id: "calendar",  label: "캘린더" },
  { id: "clubhouse", label: "클럽하우스" },
  { id: "discovery", label: "선수탐색" },
  { id: "my",        label: "마이" },
];
