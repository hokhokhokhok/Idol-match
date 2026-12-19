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
    label: '축 방향 일치',
    short: '축방향',
    desc: '이 노드에 결합체를 찾는 것이 LEPR–JAK2–STAT3 축 활성화로 이어지는가',
    token: 'violet',
  },
  net: {
    label: 'ECM 순효과',
    short: 'ECM순',
    desc: '축 방향과 별개로, 이 노드를 건드렸을 때 진피 ECM 이 실제로 보존되는가. '
      + '축 ON 은 STAT3 를 통해 MMP-1 을 유도할 수 있어 축 방향과 순효과가 어긋날 수 있다.',
    token: 'amber',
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

/**
 * 기본 가중치. 합이 100 이지만 합계 고정은 요구하지 않는다(정규화해서 쓴다).
 * 원 스펙의 dir 26 을 dir 14 + net 12 로 쪼갰다. 나머지 축은 그대로.
 */
export const DEFAULT_WEIGHTS = Object.freeze({
  dock: 24, dir: 14, net: 12, derm: 18, cos: 14, val: 11, nov: 7,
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

/* ── 저분자 패널 열거형 ──────────────────────────────────────────
   노드(단백질) 판정과 별개로, 전성분·대조 화합물을 같은 기준으로 때려 보는 쪽.
   판정 로직은 score.js 의 순수 함수가 전담하고 여기엔 라벨·토큰·경계값만 둔다. */

/** 화합물의 출처 구분. */
export const CMP_CLASSES = {
  ctrl: { label: '도킹 대조', token: 'teal' },
  cosm: { label: '화장품 원료', token: 'green' },
  drug: { label: '의약품', token: 'rose' },
};

/** 이 화합물이 LEPR–JAK2–STAT3 축에 미치는 방향. */
export const AXIS_FX = {
  on: { label: '축 ON', short: '축 ON', token: 'green', mark: '▲' },
  off: { label: '축 OFF', short: '축 OFF', token: 'rose', mark: '▼' },
  mixed: { label: '상충 (노드마다 반대)', short: '상충', token: 'amber', mark: '⇅' },
  none: { label: '축 영향 보고 없음', short: '영향 없음', token: 'mut', mark: '·' },
};

/** 국소 전달 적합성 판정. */
export const DELIVERY = {
  good: { label: '투과 창 안', token: 'green', mark: '◎' },
  edge: { label: '경계 — 제형 보조 필요', token: 'amber', mark: '○' },
  bad: { label: '투과 창 밖', token: 'rose', mark: '✕' },
};

/** 도킹 양성 대조로서의 적격성. */
export const DOCKFIT = {
  ok: { label: '대조로 적격', token: 'green', mark: '◎' },
  weak: { label: '약한 대조 — 해석 주의', token: 'amber', mark: '○' },
  unfit: { label: '대조 부적격', token: 'rose', mark: '✕' },
};

/**
 * 국소 전달 판정 임계값. 500 Da 규칙 + 각질층 투과의 통상 범위.
 * 하나라도 hard 를 넘으면 bad, soft 만 넘으면 edge.
 */
export const DELIVERY_RULES = [
  { key: 'mw', label: '분자량', unit: 'Da', soft: 400, hard: 500, dir: 'max' },
  { key: 'alogp', label: 'ALogP', unit: '', soft: 4, hard: 5, dir: 'max' },
  { key: 'alogp', label: 'ALogP', unit: '', soft: 1, hard: 0, dir: 'min' },
  { key: 'psa', label: 'TPSA', unit: 'Å²', soft: 90, hard: 120, dir: 'max' },
  { key: 'hbd', label: '수소결합 주개', unit: '', soft: 3, hard: 5, dir: 'max' },
];

/**
 * 도킹 대조 적격성 임계값.
 * RTB 는 Vina 계열 rigid-receptor 도킹의 실용 한계(~10)에서 끊는다.
 * LLE 음수는 효력이 전부 지용성에서 나온다는 뜻이라, 도킹 점수가
 * 지용성·크기와 상관하는 탓에 '틀린 이유로' 상위 랭크된다.
 */
export const DOCKFIT_RULES = {
  rtb: { soft: 8, hard: 10, label: '회전가능결합' },
  mw: { soft: 500, hard: 600, label: '분자량' },
  lle: { hard: 0, label: 'LLE' },
  pchembl: { soft: 6, label: 'pChEMBL' },
};

/** 종합 점수 등급 경계. 색은 CSS 클래스 .rank-* 가 전담. */
export const RANKS = {
  top: { label: '최상', min: 78 },
  good: { label: '양호', min: 62 },
  mid: { label: '보통', min: 46 },
  low: { label: '낮음', min: 0 },
};
