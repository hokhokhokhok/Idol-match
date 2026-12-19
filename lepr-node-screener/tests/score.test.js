import test from 'node:test';
import assert from 'node:assert/strict';

import { NODES } from '../js/nodes.js';
import { AXIS_KEYS, DEFAULT_WEIGHTS, RANKS } from '../js/taxonomy.js';
import {
  composite, rank, matches, sortNodes, screen, kpis,
  pocketsOf, searchText, protocolYaml, rcsbUrl, radarPoints, radarFrame, topAxes,
} from '../js/score.js';

const node = (s) => ({ id: 't', name: 'T', gene: 'G', uniprot: 'P00001', cls: 'kinase', dir: 'on', pocket: 'atp', verdict: 'p1', s, role: '', why: '', pdb: [], pros: [], controls: [], box: '', nextstep: '', verdictTxt: '' });
const flat = (v) => node(Object.fromEntries(AXIS_KEYS.map((k) => [k, v])));

test('composite: 모든 축이 같으면 가중치와 무관하게 그 값', () => {
  assert.equal(composite(flat(70), DEFAULT_WEIGHTS), 70);
  assert.equal(composite(flat(70), { dock: 1, dir: 0, derm: 0, cos: 0, val: 0, nov: 0 }), 70);
});

test('composite: 가중치 합이 0 이면 0', () => {
  assert.equal(composite(flat(70), { dock: 0, dir: 0, derm: 0, cos: 0, val: 0, nov: 0 }), 0);
});

test('composite: 합이 100 이 아니어도 정규화된다 (2배 해도 동일)', () => {
  const doubled = Object.fromEntries(AXIS_KEYS.map((k) => [k, DEFAULT_WEIGHTS[k] * 2]));
  for (const n of NODES) {
    assert.ok(Math.abs(composite(n, DEFAULT_WEIGHTS) - composite(n, doubled)) < 1e-9, n.id);
  }
});

test('composite: 단일 축 가중치는 그 축 점수를 그대로 돌려준다', () => {
  const only = (k) => Object.fromEntries(AXIS_KEYS.map((x) => [x, x === k ? 10 : 0]));
  for (const n of NODES) {
    for (const k of AXIS_KEYS) assert.equal(composite(n, only(k)), n.s[k], `${n.id}.${k}`);
  }
});

test('composite: 0-100 범위를 벗어나지 않는다', () => {
  for (const n of NODES) {
    const v = composite(n, DEFAULT_WEIGHTS);
    assert.ok(v >= 0 && v <= 100, `${n.id}=${v}`);
  }
});

test('rank: 경계값', () => {
  assert.equal(rank(100), 'top');
  assert.equal(rank(RANKS.top.min), 'top');
  assert.equal(rank(RANKS.top.min - 0.01), 'good');
  assert.equal(rank(RANKS.good.min), 'good');
  assert.equal(rank(RANKS.good.min - 0.01), 'mid');
  assert.equal(rank(RANKS.mid.min), 'mid');
  assert.equal(rank(RANKS.mid.min - 0.01), 'low');
  assert.equal(rank(0), 'low');
});

test('기본 가중치에서 MMP-1 이 1순위다 (ECM 순효과 축 도입 후 역전)', () => {
  // 원래 스펙은 PTP1B 1순위였다. net 축을 분리하고 PTP1B 의 cos 를 근거에 맞게
  // 내리자 MMP-1 이 앞선다 — 축을 켜는 전략이 MMP-1 을 유도할 수 있다는 점이
  // 점수에 들어왔기 때문이다. 이 역전 자체가 축 재설계의 결과물이다.
  const ranked = sortNodes(NODES, 'composite', DEFAULT_WEIGHTS);
  assert.equal(ranked[0].id, 'mmp1');
  assert.equal(ranked[1].id, 'ptp1b');
});

test('dir 과 net 은 서로 다른 노드를 1순위로 뽑는다 (축을 쪼갠 이유)', () => {
  const only = (k) => {
    const w = Object.fromEntries(AXIS_KEYS.map((x) => [x, x === k ? 10 : 0]));
    return sortNodes(NODES, 'composite', w)[0].id;
  };
  assert.equal(only('dir'), 'lepr');  // 축을 켜는 데는 LEPR 이 최적
  assert.equal(only('net'), 'mmp1');  // ECM 을 지키는 데는 MMP-1 이 최적
  assert.notEqual(only('dir'), only('net'));
});

test('MMP-1 역전은 net 축이 아니라 PTP1B 의 cos·nov 교정이 주원인이다', () => {
  // net 을 0 으로 꺼도 MMP-1 이 앞선다 — 음이온성·비투과 서술과 모순되던
  // cos 72 를 42 로 내린 것이 순위를 바꾼 실제 원인이라는 뜻이다.
  const noNet = { ...DEFAULT_WEIGHTS, net: 0, dir: 26 };
  assert.equal(sortNodes(NODES, 'composite', noNet)[0].id, 'mmp1');
  // net 을 되살리면 격차가 벌어진다.
  const gap = (w) => composite(NODES.find((n) => n.id === 'mmp1'), w)
    - composite(NODES.find((n) => n.id === 'ptp1b'), w);
  assert.ok(gap(DEFAULT_WEIGHTS) > gap(noNet), 'net 축이 격차를 벌려야 한다');
});

test('도킹 적합성만 보면 JAK2 가 1위다', () => {
  const only = { dock: 10, dir: 0, derm: 0, cos: 0, val: 0, nov: 0 };
  assert.equal(sortNodes(NODES, 'composite', only)[0].id, 'jak2');
  assert.equal(sortNodes(NODES, 'dock', DEFAULT_WEIGHTS)[0].id, 'jak2');
});

test('방향 일치만 보면 LEPR 이 1위다', () => {
  assert.equal(sortNodes(NODES, 'dir', DEFAULT_WEIGHTS)[0].id, 'lepr');
});

test('정렬은 입력 배열을 변형하지 않는다', () => {
  const before = NODES.map((n) => n.id);
  sortNodes(NODES, 'dock', DEFAULT_WEIGHTS);
  assert.deepEqual(NODES.map((n) => n.id), before);
});

test('필터: 빈 Set 은 전체 통과', () => {
  const f = { cls: new Set(), dir: new Set(), pocket: new Set(), q: '' };
  assert.equal(NODES.filter((n) => matches(n, f)).length, NODES.length);
  assert.equal(NODES.filter((n) => matches(n, {})).length, NODES.length);
});

test('필터: 같은 그룹 안에서는 OR', () => {
  const f = { cls: new Set(['kinase', 'tf']) };
  assert.deepEqual(NODES.filter((n) => matches(n, f)).map((n) => n.id), ['jak2', 'stat3']);
});

test('필터: 그룹 사이에서는 AND', () => {
  const f = { cls: new Set(['phosphatase']), dir: new Set(['off']) };
  assert.deepEqual(NODES.filter((n) => matches(n, f)), []);
});

test('필터: pocket2 는 둘 중 하나만 맞아도 통과', () => {
  const ptp1b = NODES.find((n) => n.id === 'ptp1b');
  assert.deepEqual(pocketsOf(ptp1b), ['cat', 'allo']);
  assert.ok(matches(ptp1b, { pocket: new Set(['cat']) }));
  assert.ok(matches(ptp1b, { pocket: new Set(['allo']) }));
  assert.ok(!matches(ptp1b, { pocket: new Set(['atp']) }));
});

test('검색: 이름·유전자·분류 라벨·서술 부분일치, 대소문자 무시', () => {
  const find = (q) => NODES.filter((n) => matches(n, { q })).map((n) => n.id);
  // PTP1B 는 SHP2·TC-PTP 서술에도 등장하므로 서술 본문까지 검색된다는 뜻이다.
  assert.deepEqual(find('ptp1b'), ['ptp1b', 'shp2', 'tcptp']);
  assert.deepEqual(find('p18031'), ['ptp1b']); // UniProt, 대소문자 무시
  assert.deepEqual(find('PTPN11'), ['shp2']);
  assert.deepEqual(find('아연'), ['mmp1']);
  assert.ok(find('포스파타제').includes('ptp1b'));
  assert.deepEqual(find('존재하지않는검색어'), []);
});

test('검색 인덱스에 HTML 태그가 남지 않는다', () => {
  for (const n of NODES) assert.doesNotMatch(searchText(n), /<b>|<\/b>/);
});

test('screen 은 필터·정렬을 함께 적용한다', () => {
  const out = screen(NODES, {
    filters: { cls: new Set(['phosphatase']) },
    sortKey: 'composite',
    weights: DEFAULT_WEIGHTS,
  });
  assert.deepEqual(out.map((n) => n.id), ['ptp1b', 'shp2', 'tcptp']);
});

test('KPI', () => {
  const k = kpis(NODES, DEFAULT_WEIGHTS);
  assert.equal(k.total, 8);
  assert.equal(k.leader, 'MMP-1');
  assert.equal(k.aligned, NODES.filter((n) => n.dir === 'on' || n.dir === 'ago').length);
  assert.ok(k.dockable > 0 && k.dockable <= 8);
});

test('protocol.yaml 조각에 노드 값이 들어가고 플레이스홀더가 남지 않는다', () => {
  const y = protocolYaml(NODES.find((n) => n.id === 'ptp1b'));
  assert.match(y, /uniprot: P18031/);
  assert.match(y, /gene: PTPN1/);
  assert.match(y, /redock_rmsd_max: 2\.0/);
  assert.doesNotMatch(y, /\{\{|\}\}/);
});

test('RCSB 링크는 인코딩된 JSON 질의를 담는다', () => {
  const url = new URL(rcsbUrl(NODES.find((n) => n.id === 'mmp1')));
  assert.equal(url.origin + url.pathname, 'https://www.rcsb.org/search');
  const q = JSON.parse(url.searchParams.get('request'));
  assert.equal(q.query.parameters.value, 'MMP1');
  assert.equal(q.return_type, 'entry');
});

test('레이더: 축 수만큼 점, 100점이면 반지름 위, 0점이면 중심', () => {
  const pts = radarPoints(flat(100));
  assert.equal(pts.length, AXIS_KEYS.length);
  for (const [x, y] of pts) assert.ok(Math.abs(Math.hypot(x - 50, y - 50) - 38) < 1e-9);
  for (const [x, y] of radarPoints(flat(0))) {
    assert.ok(Math.abs(x - 50) < 1e-9 && Math.abs(y - 50) < 1e-9);
  }
});

test('레이더 격자는 1회 정의용 좌표를 축 수만큼 돌려준다', () => {
  const f = radarFrame();
  assert.equal(f.spokes.length, AXIS_KEYS.length);
  assert.deepEqual(f.rings.map((r) => Math.round(r * 100) / 100), [12.67, 25.33, 38]);
});

test('topAxes 는 점수 내림차순 상위 n 축', () => {
  const n = NODES.find((x) => x.id === 'lepr');
  assert.equal(topAxes(n, 3).length, 3);
  assert.equal(topAxes(n, 1)[0], 'dir');
});
