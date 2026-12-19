// compounds.js — 저분자 패널. 노드(단백질) 판정과 짝을 이루는 반대편.
//
// props 는 전부 ChEMBL v34 의 계산 물성 실측치를 그대로 옮긴 것이다(추정 아님).
// acts 의 IC50 도 ChEMBL 수록값이며, 출처 편수(refs)를 함께 적어 단일 보고와 구분한다.
// axis(축 방향 효과)와 note 만 기전 논리에 기반한 해석이다.
//
// 판정(전달 적합성·대조 적격성·충돌)은 전부 score.js 의 순수 함수가 계산한다.
// 여기엔 사실만 둔다.

/**
 * @typedef {{
 *   id:string, name:string, chembl:string, cls:'ctrl'|'cosm'|'drug',
 *   props:{mw:number, alogp:number, psa:number, hbd:number, hba:number, rtb:number, qed:number},
 *   natural:boolean, maxPhase:number, topicalApproved:boolean,
 *   acts:{node:string, type:string, nM:number|null, pchembl:number|null, lle:number|null, refs:number}[],
 *   axis:'on'|'off'|'mixed'|'none', axisWhy:string, note:string
 * }} Compound
 */

/** @type {Compound[]} */
export const COMPOUNDS = [
  {
    id: 'ursolic', name: '우르솔산', chembl: 'CHEMBL169', cls: 'cosm',
    props: { mw: 456.71, alogp: 7.09, psa: 57.53, hbd: 2, hba: 2, rtb: 1, qed: 0.41 },
    natural: true, maxPhase: 2, topicalApproved: false,
    acts: [{ node: 'ptp1b', type: 'IC50', nM: 2500, pchembl: 5.60, lle: -1.49, refs: 12 }],
    axis: 'on',
    axisWhy: 'PTP1B 억제 → 브레이크 해제 → 축 ON.',
    note: 'LLE 가 음수(-1.5)다. 효력이 사실상 전부 지용성에서 나온다는 뜻이고, 도킹 스코어 함수도 '
      + '지용성·크기와 상관하므로 이 분자는 틀린 이유로 상위 랭크된다. 양성 대조로 쓰면 파이프라인이 '
      + '검증됐다는 거짓 신호를 준다. ALogP 7.09 로 각질층에 갇혀 국소 전달도 어렵다.',
  },
  {
    id: 'trodusquemine', name: '트로두스케민 (MSI-1436)', chembl: 'CHEMBL508583', cls: 'ctrl',
    props: { mw: 685.07, alogp: 5.53, psa: 145.94, hbd: 6, hba: 8, rtb: 20, qed: 0.07 },
    natural: true, maxPhase: 2, topicalApproved: false,
    acts: [{ node: 'ptp1b', type: 'IC50', nM: null, pchembl: null, lle: null, refs: 0 }],
    axis: 'on',
    axisWhy: 'PTP1B 알로스테릭 억제 → 축 ON. 방향은 맞다.',
    note: '도킹에 쓸 수 없는 분자다. Krishnan 2014 에 따르면 결정구조에 존재하지 않는 무질서 C-말단에 '
      + '결합하므로 박스를 정의할 포켓 자체가 없고, 1T49 의 BB 알로스테릭 부위와도 다른 자리다. '
      + '회전가능결합 20개는 rigid-receptor 도킹의 실용 한계(~10)를 두 배 넘는다. 세포 대조 전용.',
  },
  {
    id: 'tcs401', name: 'TCS401', chembl: 'ChEMBL 미수록', cls: 'ctrl',
    props: { mw: 329.31, alogp: 1.90, psa: 112.7, hbd: 3, hba: 5, rtb: 6, qed: 0.55 },
    natural: false, maxPhase: 0, topicalApproved: false,
    acts: [{ node: 'ptp1b', type: 'IC50', nM: 5000, pchembl: 5.30, lle: 3.40, refs: 1 }],
    axis: 'on',
    axisWhy: 'PTP1B 촉매부위 억제 → 축 ON.',
    note: 'LLE 가 양수라 효력이 지용성에서만 나오지 않는다. 촉매부위 결합이 확인된 합성 억제제여서 '
      + '우르솔산보다 양성 대조로 적합하다. 다만 음이온성 pTyr 모사체라 국소 전달은 기대하기 어렵다. '
      + '물성은 ChEMBL 미수록이라 공개 문헌값을 옮긴 것이므로 확인이 필요하다.',
  },
  {
    id: 'batimastat', name: '바티마스타트 (BB-94)', chembl: 'CHEMBL279786', cls: 'ctrl',
    props: { mw: 477.65, alogp: 3.10, psa: 107.53, hbd: 4, hba: 6, rtb: 12, qed: 0.21 },
    natural: false, maxPhase: 2, topicalApproved: false,
    acts: [{ node: 'mmp1', type: 'IC50', nM: 3, pchembl: 8.52, lle: 5.42, refs: 3 }],
    axis: 'none',
    axisWhy: 'MMP-1 억제는 축 밖이다. 콜라겐 분해만 직접 막는다.',
    note: '하이드록사메이트 pan-MMP 억제제. nM 급 효력에 LLE 5.4 로 대조 품질이 가장 좋다. '
      + '다만 회전가능결합 12개로 도킹 한계 근처이고, 아연 배위를 Vina 기본 스코어 함수가 '
      + '제대로 다루지 못해 금속 배위 제약 없이는 회수가 실패할 수 있다.',
  },
  {
    id: 'doxycycline', name: '독시사이클린', chembl: 'CHEMBL1433', cls: 'drug',
    props: { mw: 444.44, alogp: -0.35, psa: 181.62, hbd: 6, hba: 9, rtb: 2, qed: 0.33 },
    natural: true, maxPhase: 4, topicalApproved: false,
    acts: [{ node: 'mmp1', type: 'IC50', nM: null, pchembl: null, lle: null, refs: 2 }],
    axis: 'none',
    axisWhy: 'MMP 억제는 축 밖.',
    note: 'MMP 억제 기전이 상당 부분 아연 킬레이션과 전사 수준 효과라 포켓 결합 대조로는 약하다. '
      + '효력도 높은 µM 대다. TPSA 182 로 국소 전달 창 밖이고, 경구 항생제라 화장품 맥락에서 쓸 수 없다. '
      + '파이프라인 검증용 양성 대조로는 2순위.',
  },
  {
    id: 'egcg', name: 'EGCG (에피갈로카테킨 갈레이트)', chembl: 'CHEMBL297453', cls: 'cosm',
    props: { mw: 458.38, alogp: 2.23, psa: 197.37, hbd: 8, hba: 11, rtb: 3, qed: 0.21 },
    natural: true, maxPhase: 3, topicalApproved: false,
    acts: [
      { node: 'mmp1', type: 'IC50', nM: null, pchembl: null, lle: null, refs: 3 },
      { node: 'stat3', type: 'IC50', nM: null, pchembl: null, lle: null, refs: 3 },
    ],
    axis: 'mixed',
    axisWhy: 'MMP-1 을 억제해 ECM 에는 유리하지만, STAT3 도 억제해 축을 끈다. 두 전략이 정면으로 충돌한다.',
    note: '이 도구가 잡아내야 할 충돌의 표본. MMP-1 노드에서는 활성 대조(좋음), STAT3 노드에서는 '
      + '배제 목록(나쁨)에 동시에 들어간다. 녹차 추출물을 쓸지 말지는 두 전략 중 무엇을 택하느냐에 달렸다. '
      + 'TPSA 197·HBD 8 로 피부 투과 창 밖이기도 하다.',
  },
  {
    id: 'baicalein', name: '바이칼레인', chembl: 'CHEMBL8260', cls: 'cosm',
    props: { mw: 270.24, alogp: 2.58, psa: 90.90, hbd: 3, hba: 5, rtb: 1, qed: 0.59 },
    natural: true, maxPhase: 2, topicalApproved: false,
    acts: [
      { node: 'mmp1', type: 'IC50', nM: null, pchembl: null, lle: null, refs: 2 },
      { node: 'stat3', type: 'IC50', nM: null, pchembl: null, lle: null, refs: 2 },
    ],
    axis: 'mixed',
    axisWhy: 'EGCG 와 같은 충돌. MMP-1 억제(ECM 유리) + STAT3 억제(축 OFF).',
    note: '물성은 EGCG 보다 훨씬 낫다 — MW 270, TPSA 91, QED 0.59 로 투과 창 경계에 걸친다. '
      + '다만 폴리페놀 공통의 비특이 결합·어세이 간섭 경향이 있어 단독 히트로 삼기 전에 반대조가 필요하다.',
  },
  {
    id: 'ruxolitinib', name: '룩솔리티닙', chembl: 'CHEMBL1789941', cls: 'drug',
    props: { mw: 306.37, alogp: 3.47, psa: 83.18, hbd: 1, hba: 5, rtb: 4, qed: 0.80 },
    natural: false, maxPhase: 4, topicalApproved: true,
    acts: [{ node: 'jak2', type: 'IC50', nM: 3, pchembl: 8.52, lle: 5.05, refs: 20 }],
    axis: 'off',
    axisWhy: 'JAK2 억제 → 축 OFF. 배제 필터의 기준점.',
    note: '도킹 양성 대조로는 거의 이상적이다 — QED 0.80, LLE 5.1, 회전결합 4개, nM 급. '
      + '동시에 규제 경고이기도 하다: ATC D11AH09 로 이미 피부과 국소 의약품(Opzelura)으로 승인됐다. '
      + '즉 국소 JAK 억제는 화장품이 아니라 의약품 영역이라는 선례가 이미 있다.',
  },
  {
    id: 'fedratinib', name: '페드라티닙', chembl: 'CHEMBL1287853', cls: 'drug',
    props: { mw: 524.69, alogp: 4.82, psa: 108.48, hbd: 3, hba: 8, rtb: 10, qed: 0.35 },
    natural: false, maxPhase: 4, topicalApproved: false,
    acts: [{ node: 'jak2', type: 'IC50', nM: 3, pchembl: 8.52, lle: 3.70, refs: 8 }],
    axis: 'off',
    axisWhy: 'JAK2 억제 → 축 OFF.',
    note: 'JAK2 배제 필터의 두 번째 대조. MW 525·회전결합 10개로 도킹 한계 경계에 있다.',
  },
  {
    id: 'retinol', name: '레티놀', chembl: 'CHEMBL986', cls: 'cosm',
    props: { mw: 286.46, alogp: 5.51, psa: 20.23, hbd: 1, hba: 1, rtb: 5, qed: 0.66 },
    natural: true, maxPhase: 4, topicalApproved: false,
    acts: [],
    axis: 'none',
    axisWhy: 'LEPR–JAK2–STAT3 축에 대한 직접 작용 보고가 없다. 레티노산 수용체 경로는 별개다.',
    note: '진피 콜라겐 증가의 기준 원료이지만 작용 경로가 이 축과 무관하다. 이 도구의 타겟 목록으로는 '
      + '설명되지 않는다는 점 자체가 유용한 대조 — 축 전략이 레티놀을 이기려면 무엇이 필요한지 기준선이 된다. '
      + 'ALogP 5.5 는 투과 창 상단을 넘지만 실제로 각질층 친화성이 전달에 유리하게 작용하는 사례다.',
  },
  {
    id: 'retinyl-palmitate', name: '레티닐 팔미테이트', chembl: 'CHEMBL1675', cls: 'cosm',
    props: { mw: 524.87, alogp: 11.54, psa: 26.30, hbd: 0, hba: 2, rtb: 20, qed: 0.09 },
    natural: true, maxPhase: 4, topicalApproved: false,
    acts: [],
    axis: 'none',
    axisWhy: '축 직접 작용 보고 없음. 체내에서 레티놀로 전환되는 전구체.',
    note: 'ALogP 11.5·회전결합 20개. 물성만 보면 투과도 도킹도 불가 판정이 나오지만 실제로는 널리 쓰인다 — '
      + '전구체·제형 전략이 물성 규칙을 우회하는 사례이므로, 이 패널의 판정을 기계적으로 믿으면 안 된다는 반례로 둔다.',
  },
  {
    id: 'tretinoin', name: '트레티노인 (올트랜스 레티노산)', chembl: 'CHEMBL38', cls: 'drug',
    props: { mw: 300.44, alogp: 5.60, psa: 37.30, hbd: 1, hba: 1, rtb: 5, qed: 0.53 },
    natural: true, maxPhase: 4, topicalApproved: true,
    acts: [],
    axis: 'none',
    axisWhy: '축 직접 작용 보고 없음.',
    note: 'ATC D10AD01 로 국소 의약품. 레티놀과 같은 경로이되 화장품으로 쓸 수 없는 쪽 — '
      + '효능과 규제 범주의 경계를 보여주는 기준점.',
  },
  {
    id: 'niacinamide', name: '나이아신아마이드', chembl: 'CHEMBL1140', cls: 'cosm',
    props: { mw: 122.13, alogp: 0.18, psa: 55.98, hbd: 1, hba: 2, rtb: 1, qed: 0.58 },
    natural: true, maxPhase: 4, topicalApproved: false,
    acts: [],
    axis: 'none',
    axisWhy: '축 직접 작용 보고 없음.',
    note: '이 패널에서 국소 전달 적합성이 가장 좋다(MW 122, TPSA 56). 반대로 분자가 너무 작고 '
      + '단순해 도킹에서 특이적 포켓 결합을 기대하기 어렵다 — 전달성과 도킹 적격성이 상충하는 사례.',
  },
  {
    id: 'resveratrol', name: '레스베라트롤', chembl: 'CHEMBL165', cls: 'cosm',
    props: { mw: 228.25, alogp: 2.97, psa: 60.69, hbd: 3, hba: 3, rtb: 2, qed: 0.69 },
    natural: true, maxPhase: 3, topicalApproved: false,
    acts: [{ node: 'stat3', type: 'IC50', nM: null, pchembl: null, lle: null, refs: 2 }],
    axis: 'off',
    axisWhy: 'STAT3 억제 보고가 있어 축을 끄는 쪽이다.',
    note: '물성은 이 패널에서 최상급(QED 0.69, TPSA 61, MW 228). 축 전략을 택한다면 배제 목록, '
      + 'MMP-1 전략을 택한다면 검토 대상이 된다. 다만 폴리페놀 비특이성 문제는 동일하다.',
  },
  {
    id: 'quercetin', name: '케르세틴', chembl: 'CHEMBL50', cls: 'cosm',
    props: { mw: 302.24, alogp: 1.99, psa: 131.36, hbd: 5, hba: 7, rtb: 1, qed: 0.43 },
    natural: true, maxPhase: 3, topicalApproved: false,
    acts: [{ node: 'ptp1b', type: 'IC50', nM: null, pchembl: null, lle: null, refs: 2 }],
    axis: 'on',
    axisWhy: 'PTP1B 억제 보고가 있어 방향은 축 ON 쪽이다.',
    note: '플라보노이드 공통의 다표적성이 크다 — 키나제·포스파타제 양쪽에 폭넓게 걸려 선택성 해석이 어렵다. '
      + 'TPSA 131 로 투과 창 밖.',
  },
  {
    id: 'genistein', name: '제니스테인', chembl: 'CHEMBL44', cls: 'cosm',
    props: { mw: 270.24, alogp: 2.58, psa: 90.90, hbd: 3, hba: 5, rtb: 1, qed: 0.63 },
    natural: true, maxPhase: 2, topicalApproved: false,
    acts: [],
    axis: 'none',
    axisWhy: '이 축에 대한 직접 작용 보고 없음. 범용 타이로신 키나제 억제제로 알려져 있다.',
    note: '범용 키나제 억제 성향이 있어 JAK2 배제 필터에 걸릴 가능성을 먼저 확인해야 한다. '
      + '물성은 투과 창 경계(TPSA 91).',
  },
  {
    id: 'ascorbyl-palmitate', name: '아스코빌 팔미테이트', chembl: 'CHEMBL220190', cls: 'cosm',
    props: { mw: 414.54, alogp: 4.62, psa: 113.29, hbd: 3, hba: 7, rtb: 17, qed: 0.23 },
    natural: true, maxPhase: -1, topicalApproved: false,
    acts: [],
    axis: 'none',
    axisWhy: '축 직접 작용 보고 없음. 콜라겐 합성은 프롤릴 수산화효소 보조인자 경로.',
    note: '비타민 C 유도체. 콜라겐 쪽 기준 원료지만 역시 이 축 밖이다. 회전결합 17개로 도킹 대조 부적격.',
  },
];

/** 수동 입력 칸의 초기값. 사용자가 임의 물질을 같은 기준으로 때려 볼 때 쓴다. */
export const MANUAL_SEED = {
  name: '직접 입력 물질',
  props: { mw: 350, alogp: 2.5, psa: 80, hbd: 2, hba: 5, rtb: 5, qed: 0.5 },
};
