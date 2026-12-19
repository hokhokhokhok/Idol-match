// taxonomy.js — 열거형 1벌. 여기가 라벨·토큰명의 유일한 진실의 원천.
// 색 hex 는 두지 않는다. token 은 css/app.css 의 CSS 변수명(--teal 등)과 1:1 대응.

/** 평가 축. 점수는 모두 0–100 정수. */
export const AXES = {
  dock: {
    label: '도킹 적합성',
    short: '도킹',
    desc: '명확한 소분자 포켓의 유무, 공결정 구조 수, redocking 통과 전망',
    token: 'teal',
  },
  dir: {
    label: '방향 일치',
    short: '방향',
    desc: '이 노드에 결합체를 찾는 것이 축 활성화로 이어지는가',
    token: 'violet',
  },
  derm: {
    label: '진피 ECM 근거',
    short: '진피',
    desc: '섬유아세포·콜라겐·MMP와의 연결을 보이는 문헌의 직접성',
    token: 'green',
  },
  cos: {
    label: '국소·화장품 적용성',
    short: '국소',
    desc: '국소 전달 가능성, 안전성, 전성분 라이브러리에 후보가 있을 확률',
    token: 'amber',
  },
  val: {
    label: '검증 용이성',
    short: '검증',
    desc: '기지 활성·비활성 화합물로 L3 스파이크인 검증이 바로 가능한가',
    token: 'blue',
  },
  nov: {
    label: '신규성 / IP',
    short: '신규',
    desc: '화장품·두피 소재 맥락에서의 신규성과 특허 공간',
    token: 'rose',
  },
};

export const AXIS_KEYS = Object.keys(AXES);

/** 기본 가중치. 합이 100 이지만 합계 고정은 요구하지 않는다(정규화해서 쓴다). */
export const DEFAULT_WEIGHTS = Object.freeze({
  dock: 24, dir: 26, derm: 18, cos: 14, val: 11, nov: 7,
});

export const WEIGHT_MAX = 50;

/** 노드 분류. */
export const CLASSES = {
  receptor: { label: '수용체', token: 'blue' },
  kinase: { label: '키나제', token: 'violet' },
  phosphatase: { label: '포스파타제', token: 'teal' },
  tf: { label: '전사인자', token: 'rose' },
  adaptor: { label: '어댑터', token: 'mut' },
  protease: { label: '프로테아제', token: 'amber' },
};

/** 결합체 탐색의 방향성. */
export const DIRS = {
  on: { label: '억제 = 축 ON', short: '축 ON', token: 'green' },
  off: { label: '억제 = 축 OFF', short: '축 OFF', token: 'rose' },
  ago: { label: '작용제 필요', short: '작용제', token: 'amber' },
  side: { label: '축 밖 · 목표 직결', short: '축 밖', token: 'blue' },
};

/** 도킹 대상 포켓 유형. */
export const POCKETS = {
  ppi: { label: 'PPI 계면', token: 'rose' },
  atp: { label: 'ATP 포켓', token: 'violet' },
  cat: { label: '촉매부위', token: 'teal' },
  allo: { label: '알로스테릭', token: 'green' },
  sh2: { label: 'SH2 도메인', token: 'blue' },
  zn: { label: '아연 촉매부위', token: 'amber' },
};

/** 판정. 색은 오직 여기(token)에서만 조회한다. */
export const VERDICTS = {
  p1: { label: '1순위 권장', mark: '◎', token: 'teal' },
  p2: { label: '2순위 · 조건부', mark: '○', token: 'green' },
  ctrl: { label: '대조 · 보조', mark: '◆', token: 'amber' },
  no: { label: '비권장', mark: '✕', token: 'rose' },
};

/** 근거/리스크 항목의 부호. */
export const PROS = {
  pos: { label: '강점', mark: '+', token: 'green' },
  neg: { label: '리스크', mark: '−', token: 'rose' },
  neu: { label: '참고', mark: '·', token: 'mut' },
};

/** L3 검증 세트 구성. */
export const CONTROLS = {
  act: { label: '활성 대조', token: 'green' },
  ina: { label: '비활성 대조', token: 'mut' },
};

/** 종합 점수 등급 경계. 색은 CSS 클래스 .rank-* 가 전담. */
export const RANKS = {
  top: { label: '최상', min: 78 },
  good: { label: '양호', min: 62 },
  mid: { label: '보통', min: 46 },
  low: { label: '낮음', min: 0 },
};
