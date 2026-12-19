// score.js — 순수 함수만. DOM 접근 금지.

import {
  AXIS_KEYS, AXES, CLASSES, POCKETS, DIRS, RANKS,
  DELIVERY_RULES, DOCKFIT_RULES, AXIS_FX, CMP_CLASSES,
} from './taxonomy.js';

/** 가중 평균. 가중치 합이 100 이 아니어도 되며 정규화해서 쓴다. */
export const composite = (node, weights) => {
  const ws = AXIS_KEYS.reduce((a, k) => a + (weights[k] || 0), 0);
  if (!ws) return 0;
  return AXIS_KEYS.reduce((sum, k) => sum + node.s[k] * (weights[k] || 0), 0) / ws;
};

/** 등급 키. 색은 CSS 클래스(.rank-top 등)가 전담 — JS 에 hex 를 두지 않는다. */
export const rank = (v) => {
  const key = Object.keys(RANKS).find((k) => v >= RANKS[k].min);
  return key || 'low';
};

/** 가중치 기여도 내림차순(사이드바 범례·레이더 aria-label 용). */
export const topAxes = (node, n = 3) =>
  [...AXIS_KEYS].sort((a, b) => node.s[b] - node.s[a]).slice(0, n);

/** 노드가 가진 포켓 키 목록(pocket2 포함). */
export const pocketsOf = (node) => (node.pocket2 ? [node.pocket, node.pocket2] : [node.pocket]);

/** 검색 인덱스: name + gene + uniprot + role + why + 분류·포켓 라벨. */
export const searchText = (node) =>
  [
    node.name,
    node.gene,
    node.uniprot,
    node.role,
    node.why.replace(/<[^>]+>/g, ''),
    CLASSES[node.cls].label,
    DIRS[node.dir].label,
    ...pocketsOf(node).map((p) => POCKETS[p].label),
  ]
    .join(' ')
    .toLowerCase();

/**
 * 필터. 각 Set 이 비어 있으면 전체 통과, 아니면 OR 매칭.
 * pocket2 가 있으면 둘 중 하나만 맞아도 통과.
 */
export const matches = (node, { cls, dir, pocket, q } = {}) => {
  if (cls && cls.size && !cls.has(node.cls)) return false;
  if (dir && dir.size && !dir.has(node.dir)) return false;
  if (pocket && pocket.size && !pocketsOf(node).some((p) => pocket.has(p))) return false;
  const term = (q || '').trim().toLowerCase();
  if (term && !searchText(node).includes(term)) return false;
  return true;
};

/** 정렬 키: 'composite' 또는 축 키 6종. 동점이면 composite, 그다음 name. */
export const sortNodes = (nodes, sortKey, weights) => {
  const val = (n) => (sortKey === 'composite' ? composite(n, weights) : n.s[sortKey]);
  return [...nodes].sort(
    (a, b) =>
      val(b) - val(a) ||
      composite(b, weights) - composite(a, weights) ||
      a.name.localeCompare(b.name),
  );
};

/** 화면용 파생 목록을 한 번에. */
export const screen = (nodes, { filters, sortKey, weights }) =>
  sortNodes(nodes.filter((n) => matches(n, filters)), sortKey, weights);

/** 헤더 KPI 4개. */
export const kpis = (nodes, weights) => {
  const ranked = sortNodes(nodes, 'composite', weights);
  return {
    total: nodes.length,
    dockable: nodes.filter((n) => n.s.dock >= RANKS.good.min).length,
    aligned: nodes.filter((n) => n.dir === 'on' || n.dir === 'ago').length,
    leader: ranked[0] ? ranked[0].name : '—',
  };
};

/** protocol.yaml 조각. 템플릿 1벌에서 노드 값만 끼워 생성. */
export const protocolYaml = (node) =>
  [
    'targets:',
    `  - uniprot: ${node.uniprot}`,
    `    gene: ${node.gene}`,
    '    pdb: <RCSB에서 확인 후 기입>',
    '    site: {mode: cocrystal_ligand, ligand: <공결정 리간드 코드>}',
    '    box: {padding: 8.0}',
    '    redock_rmsd_max: 2.0',
    `    direction: ${DIRS[node.dir].label}`,
  ].join('\n');

/** RCSB 전문 검색 링크(유전자 심볼). 네트워크 호출은 하지 않고 링크만 만든다. */
export const rcsbUrl = (node) => {
  const query = {
    query: {
      type: 'terminal',
      service: 'full_text',
      parameters: { value: node.gene },
    },
    return_type: 'entry',
    request_options: { paginate: { start: 0, rows: 25 } },
  };
  return `https://www.rcsb.org/search?request=${encodeURIComponent(JSON.stringify(query))}`;
};

/** 레이더 폴리곤 좌표. cx·cy·r 은 뷰박스 단위. */
export const radarPoints = (node, { cx = 50, cy = 50, r = 38 } = {}) =>
  AXIS_KEYS.map((k, i) => {
    const a = (Math.PI * 2 * i) / AXIS_KEYS.length - Math.PI / 2;
    const d = (r * node.s[k]) / 100;
    return [cx + Math.cos(a) * d, cy + Math.sin(a) * d];
  });

/** 레이더 격자·스포크 좌표(템플릿 1회 생성용). */
export const radarFrame = ({ cx = 50, cy = 50, r = 38, rings = 3 } = {}) => ({
  rings: Array.from({ length: rings }, (_, i) => ((i + 1) * r) / rings),
  spokes: AXIS_KEYS.map((k, i) => {
    const a = (Math.PI * 2 * i) / AXIS_KEYS.length - Math.PI / 2;
    return { key: k, short: AXES[k].short, x: cx + Math.cos(a) * r, y: cy + Math.sin(a) * r };
  }),
});

/* ══ 저분자 패널 ══════════════════════════════════════════════════
   전부 순수 함수. 큐레이션 화합물과 사용자가 직접 입력한 물성을
   같은 함수에 통과시킨다 — 판정 로직을 두 벌 두지 않기 위해서다. */

/**
 * 국소 전달 적합성. DELIVERY_RULES 를 그대로 돌린다.
 * hard 를 넘으면 bad, soft 만 넘으면 edge, 전부 통과하면 good.
 * @returns {{verdict:'good'|'edge'|'bad', fails:{label:string,val:number,limit:number,hard:boolean}[]}}
 */
export const delivery = (props) => {
  const fails = [];
  for (const r of DELIVERY_RULES) {
    const v = props[r.key];
    if (v === null || v === undefined) continue;
    const over = r.dir === 'max' ? v > r.soft : v < r.soft;
    if (!over) continue;
    const hard = r.dir === 'max' ? v > r.hard : v < r.hard;
    fails.push({ key: r.key, label: r.label, val: v, limit: hard ? r.hard : r.soft, hard, dir: r.dir });
  }
  const verdict = fails.some((f) => f.hard) ? 'bad' : fails.length ? 'edge' : 'good';
  return { verdict, fails };
};

/**
 * 도킹 양성 대조로서의 적격성.
 * 회전가능결합이 rigid-receptor 도킹 한계를 넘는지, LLE 가 음수인지를 본다.
 * @param {object} props
 * @param {{lle:number|null, pchembl:number|null}} [best] 가장 센 활성
 */
export const dockFit = (props, best = {}) => {
  const reasons = [];
  const R = DOCKFIT_RULES;
  if (props.rtb > R.rtb.hard) {
    reasons.push({ hard: true, txt: `${R.rtb.label} ${props.rtb}개 — rigid-receptor 도킹 실용 한계(${R.rtb.hard}) 초과` });
  } else if (props.rtb > R.rtb.soft) {
    reasons.push({ hard: false, txt: `${R.rtb.label} ${props.rtb}개 — 한계 근처, 포즈 수렴 확인 필요` });
  }
  if (props.mw > R.mw.hard) {
    reasons.push({ hard: true, txt: `${R.mw.label} ${props.mw} Da — 스코어 함수가 크기에 편향된다` });
  }
  if (best.lle !== null && best.lle !== undefined && best.lle < R.lle.hard) {
    reasons.push({
      hard: true,
      txt: `LLE ${best.lle} — 효력이 전부 지용성에서 나온다. 도킹 점수도 지용성과 상관하므로 틀린 이유로 상위 랭크된다`,
    });
  }
  if (best.pchembl !== null && best.pchembl !== undefined && best.pchembl < R.pchembl.soft) {
    reasons.push({ hard: false, txt: `pChEMBL ${best.pchembl} (µM 대) — 약한 대조라 회수 실패가 모호해진다` });
  }
  const verdict = reasons.some((r) => r.hard) ? 'unfit' : reasons.length ? 'weak' : 'ok';
  return { verdict, reasons };
};

/** 보고된 활성 중 가장 센 것(pchembl 기준). 없으면 null. */
export const bestAct = (cmp) => {
  const scored = (cmp.acts || []).filter((a) => a.pchembl !== null && a.pchembl !== undefined);
  if (!scored.length) return (cmp.acts || [])[0] || null;
  return scored.reduce((a, b) => (b.pchembl > a.pchembl ? b : a));
};

/**
 * 축 전략과 MMP-1 전략이 이 화합물에서 충돌하는지.
 * 도구가 노드별로만 보면 놓치는 부분이라 화합물 쪽에서 교차 검사한다.
 * @returns {{conflict:boolean, onNodes:string[], offNodes:string[], ecmNodes:string[]}}
 */
export const strategyClash = (cmp, nodes) => {
  const byId = Object.fromEntries(nodes.map((n) => [n.id, n]));
  const onNodes = [];
  const offNodes = [];
  const ecmNodes = [];
  for (const a of cmp.acts || []) {
    const n = byId[a.node];
    if (!n) continue;
    if (n.dir === 'on') onNodes.push(n.name);
    else if (n.dir === 'off') offNodes.push(n.name);
    else if (n.dir === 'side') ecmNodes.push(n.name);
  }
  // 축을 끄는 작용과 ECM 을 지키는 작용을 동시에 가지면 전략이 갈린다.
  const conflict = (offNodes.length > 0 && ecmNodes.length > 0)
    || (onNodes.length > 0 && offNodes.length > 0);
  return { conflict, onNodes, offNodes, ecmNodes };
};

/** 화합물 1건의 전체 판정을 한 번에. 카드·드로어·수동 입력이 모두 이걸 쓴다. */
export const assess = (cmp, nodes) => {
  const best = bestAct(cmp) || {};
  return {
    delivery: delivery(cmp.props),
    dockFit: dockFit(cmp.props, best),
    clash: strategyClash(cmp, nodes),
    best,
    axis: AXIS_FX[cmp.axis] ? cmp.axis : 'none',
  };
};

/** 저분자 검색 인덱스. */
export const cmpSearchText = (cmp) =>
  [cmp.name, cmp.id, cmp.chembl, cmp.note, cmp.axisWhy, CMP_CLASSES[cmp.cls]?.label]
    .filter(Boolean).join(' ').toLowerCase();

/** 저분자 필터 + 정렬. 정렬 키: name | mw | alogp | psa | qed | rtb. */
export const screenCompounds = (cmps, nodes, { cls, axis, q, sortKey = 'name' } = {}) => {
  const term = (q || '').trim().toLowerCase();
  const out = cmps.filter((c) => {
    if (cls && cls.size && !cls.has(c.cls)) return false;
    if (axis && axis.size && !axis.has(c.axis)) return false;
    if (term && !cmpSearchText(c).includes(term)) return false;
    return true;
  });
  if (sortKey === 'name') return out.sort((a, b) => a.name.localeCompare(b.name, 'ko'));
  if (sortKey === 'qed') return out.sort((a, b) => b.props.qed - a.props.qed);
  return out.sort((a, b) => a.props[sortKey] - b.props[sortKey]);
};

/** 수동 입력값을 큐레이션 화합물과 같은 모양으로 만든다. */
export const manualCompound = (name, props) => ({
  id: '__manual', name: name || '직접 입력 물질', chembl: '직접 입력', cls: 'cosm',
  props: Object.fromEntries(Object.entries(props).map(([k, v]) => [k, Number(v)])),
  natural: false, maxPhase: 0, topicalApproved: false,
  acts: [], axis: 'none',
  axisWhy: '직접 입력 — 축 작용은 알 수 없다.',
  note: '물성만으로 전달 적합성과 도킹 대조 적격성을 판정한 결과다. 축 방향과 기지 활성은 '
    + '입력값에 없으므로 판단에서 빠져 있다.',
});
