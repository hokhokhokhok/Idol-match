/** 과목. 감관법 = 감정평가관계법규 */
export type Subject = '민법' | '경제학원론' | '부동산학원론' | '감관법';
/** 시험 순서: 1교시 민법·경제학원론·부동산학원론, 2교시 감관법 */
export const SUBJECTS: readonly Subject[] = ['민법', '경제학원론', '부동산학원론', '감관법'];
export const SUBJECT_LABEL: Record<Subject, string> = {
  민법: '민법',
  경제학원론: '경제학원론',
  부동산학원론: '부동산학원론',
  감관법: '감정평가관계법규',
};
/** 수식·그래프·계산 검증을 쓰는 과목 */
export type QuantSubject = '경제학원론' | '부동산학원론';

/** 민법 단원 */
export type Unit = '총칙' | '물권' | '계약' | '채권총론' | '기타';

/** 감관법 출제 법률(앱 표기 약칭) */
export type Law =
  | '국토계획법'
  | '부동산공시법'
  | '감정평가법'
  | '국유재산법'
  | '건축법'
  | '공간정보법'
  | '등기법'
  | '도시정비법'
  | '동산채권담보법';

/** 경제학원론 단원 */
export type EconUnit =
  | '수요공급·탄력성·조세'
  | '소비자이론'
  | '생산자·비용'
  | '시장이론'
  | '요소시장·분배'
  | '일반균형·후생·시장실패'
  | '국민소득·승수·IS-LM·AD-AS'
  | '화폐·금융'
  | '물가·실업·소비투자'
  | '성장·경기변동'
  | '국제경제';
export type EconField = '미시' | '거시';

/** 부동산학원론 단원 */
export type ReUnit =
  | '부동산학 총론'
  | '부동산경제론'
  | '부동산시장·입지론'
  | '부동산정책론'
  | '부동산투자론'
  | '부동산금융론'
  | '개발·관리·마케팅'
  | '감정평가론';
export type ReField = '총론·경제·시장' | '정책' | '투자·금융' | '개발·관리' | '감정평가';

/** 통계·오답노트의 분류 단위: 민법·경제학원론·부동산학원론은 단원, 감관법은 법률 */
export type Category = Unit | Law | EconUnit | ReUnit;

export type CivilType = 'single' | 'count' | 'combo' | 'case' | 'precedent';
export type LawType = 'single' | 'count' | 'combo' | 'case' | 'numeric';
export type EconType = 'calc' | 'concept' | 'combo' | 'graph' | 'table';
export type QuestionType = CivilType | LawType | EconType;
export type ChoiceNo = 1 | 2 | 3 | 4 | 5;

/** 감관법 문항 유형 필터(기획안 5절) */
export type Pattern = '정의' | '숫자·기간' | '절차·순서' | '예외·단서' | '사례';

export type CaseRef = { gist: string; citation?: string; verified: boolean };

export type Instrument = '법' | '시행령' | '시행규칙' | '고시';
export type LegalBasis = { instrument: Instrument; cite: string };

/**
 * 한국산업인력공단(Q-Net) 감정평가사 1차 시험 기출과의 관계.
 * kind: 기출(그 기출 문항 그대로) · 변형(기출을 고쳐 만든 문항) · 유사(같은 쟁점을 다룬 창작 문항)
 * verified: 사용자가 기출 원문과 대조해 확인했는지 (npm run mark -- <id> --past 연도:회차:번호)
 */
export type PastExamRef = { year: number; round?: number; number?: number; kind: '기출' | '변형' | '유사'; verified: boolean; note?: string };

/** "2024년 제35회 1차 12번 기출" */
export function pastExamLabel(r: PastExamRef): string {
  return [`${r.year}년`, r.round ? `제${r.round}회` : '', '1차', r.number ? `${r.number}번` : '', r.kind].filter(Boolean).join(' ');
}

/** 상세 해설 보강: 핵심 정리(암기 포인트), 함정 포인트, 더 알아두기(관련 조문·연계 쟁점) */
export type ExplanationExtra = {
  points?: string[];
  trap?: string;
  more?: string;
};

type QuestionBase = {
  id: string;
  setId: string;
  number: number;
  topic: string;
  /** 발문/사실관계. 인라인 마크업 **굵게**, <u>밑줄</u> 지원. 감관법은 <table> 지문도 허용 */
  stem: string;
  box?: { title?: string; items: { label: string; text: string }[] };
  /** 길이 5, 번호 기호(①~⑤)는 렌더러가 붙인다 */
  choices: string[];
  answer: ChoiceNo;
  difficulty: 1 | 2 | 3;
  /** original: 창작 문항, past: 기출 문항(pastExam에 kind '기출' 기록 필수) */
  source: 'original' | 'past';
  /** 출제 중요도: 3 자주 출제되는 핵심, 2 보통, 1 지엽 */
  importance?: 1 | 2 | 3;
  /** 핵심 키워드(2~4개): 해설·검색에 표시 */
  keywords?: string[];
  /** 기출 정보(있을 때만) */
  pastExam?: PastExamRef[];
  reviewed: boolean;
};

export type CivilQuestion = QuestionBase & {
  subject: '민법';
  unit: Unit;
  type: CivilType;
  explanation: ExplanationExtra & {
    summary: string;
    perChoice: string[];
    statutes: string[];
    cases?: CaseRef[];
  };
};

export type LawQuestion = QuestionBase & {
  subject: '감관법';
  law: Law;
  type: LawType;
  /** 문항 유형 필터. 없으면 type·topic에서 추정 */
  pattern?: Pattern;
  explanation: ExplanationExtra & {
    summary: string;
    perChoice: string[];
    legalBasis: LegalBasis[];
  };
  /** 이 날짜에 시행 중인 법령 기준 (YYYY-MM-DD) */
  lawAsOf: string;
  /** 수치·기간·비율 등 개정되기 쉬운 내용 포함 */
  volatile: boolean;
};

/** 경제학 그래프(SVG로 그린다). 좌표는 (x, y), 원점 (0, 0) */
export type Figure = {
  kind: 'line-plot';
  xLabel: string;
  yLabel: string;
  xMax?: number;
  yMax?: number;
  series: { name: string; points: [number, number][]; dashed?: boolean }[];
  marks?: { label: string; at: [number, number] }[];
  shades?: { label?: string; polygon: [number, number][] }[];
};

/** 계산형 문항의 보기 주장: 보기 i가 "풀이값 key가 value와 같다/크다/작다"고 말한다 */
export type CalcClaim = { key: string; op?: '=' | '>' | '<'; value: number };

export type EconQuestion = QuestionBase & {
  subject: '경제학원론';
  field: EconField;
  unit: EconUnit;
  type: EconType;
  figure?: Figure;
  /**
   * 계산형 검증(npm run validate). solverId 풀이 함수를 params로 실행해 expected와 비교한다.
   * claims가 없으면 보기를 값(예: "60, 800")으로 읽어 정답 보기만 풀이 결과와 같은지,
   * claims가 있으면 보기별 주장(길이 5, 판단 대상이 아닌 보기는 null)의 참·거짓으로 정답이 하나뿐인지 검사한다.
   */
  calc?: { solverId: string; params: Record<string, number>; expected: number | string; claims?: (CalcClaim | null)[] };
  explanation: ExplanationExtra & {
    summary: string;
    /** 계산 풀이 단계 */
    steps?: string[];
    perChoice: string[];
  };
};

/** 부동산학원론: 경제학원론과 같은 형식(수식·그래프·표·계산 검증·풀이 단계) */
export type RealEstateQuestion = Omit<EconQuestion, 'subject' | 'field' | 'unit'> & {
  subject: '부동산학원론';
  field: ReField;
  unit: ReUnit;
};

/** 계산·그래프를 쓰는 과목의 문항 */
export type QuantQuestion = EconQuestion | RealEstateQuestion;

export type Question = CivilQuestion | LawQuestion | EconQuestion | RealEstateQuestion;

export type QuestionSet = { id: string; title: string; subject: Subject; questions: Question[] };

/** 보기 옆 표시(애플펜슬 대용 탭 토글): 없음 → 밑줄(맞다고 본 보기) → X(지운 보기) */
export type ChoiceMark = 'none' | 'underline' | 'cross';

/** 문항의 분류(민법 단원 / 감관법 법률) */
export const categoryOf = (q: Question): Category => (q.subject === '감관법' ? q.law : q.unit);
/** 계산형 문항(정답을 풀이 코드로 검증하는 문항) */
export const isQuantSubject = (s: Subject): s is QuantSubject => s === '경제학원론' || s === '부동산학원론';
export const isQuant = (q: Question): q is QuantQuestion => isQuantSubject(q.subject);
export const isCalc = (q: Question) => isQuant(q) && (q.type === 'calc' || !!q.calc);
