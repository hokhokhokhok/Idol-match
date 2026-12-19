// score.js — 순수 함수만. DOM 접근 금지.

import { AXIS_KEYS, AXES, CLASSES, POCKETS, DIRS, RANKS } from './taxonomy.js';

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
