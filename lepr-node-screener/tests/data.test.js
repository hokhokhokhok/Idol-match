import test from 'node:test';
import assert from 'node:assert/strict';

import { NODES, PATHWAY, VERDICT_BAR } from '../js/nodes.js';
import {
  AXES, AXIS_KEYS, CLASSES, DIRS, POCKETS, VERDICTS, PROS, CONTROLS,
  DEFAULT_WEIGHTS, WEIGHT_MAX, RANKS,
} from '../js/taxonomy.js';

test('노드는 8종이고 id 가 유일하다', () => {
  assert.equal(NODES.length, 8);
  assert.equal(new Set(NODES.map((n) => n.id)).size, 8);
});

test('모든 노드가 6축을 0-100 정수로 갖는다', () => {
  for (const n of NODES) {
    assert.deepEqual(Object.keys(n.s).sort(), [...AXIS_KEYS].sort(), `${n.id} 축 키`);
    for (const k of AXIS_KEYS) {
      const v = n.s[k];
      assert.ok(Number.isInteger(v) && v >= 0 && v <= 100, `${n.id}.${k} = ${v}`);
    }
  }
});

test('열거형 키가 모두 유효하다', () => {
  for (const n of NODES) {
    assert.ok(CLASSES[n.cls], `${n.id} cls=${n.cls}`);
    assert.ok(DIRS[n.dir], `${n.id} dir=${n.dir}`);
    assert.ok(POCKETS[n.pocket], `${n.id} pocket=${n.pocket}`);
    assert.ok(VERDICTS[n.verdict], `${n.id} verdict=${n.verdict}`);
    if (n.pocket2 !== undefined) {
      assert.ok(POCKETS[n.pocket2], `${n.id} pocket2=${n.pocket2}`);
      assert.notEqual(n.pocket2, n.pocket, `${n.id} pocket2 중복`);
    }
    for (const [kind] of n.pros) assert.ok(PROS[kind], `${n.id} pros kind=${kind}`);
    for (const [kind] of n.controls) assert.ok(CONTROLS[kind], `${n.id} controls kind=${kind}`);
  }
});

test('필수 문자열 필드가 비어 있지 않다', () => {
  const required = ['id', 'name', 'gene', 'uniprot', 'role', 'why', 'box', 'nextstep', 'verdictTxt'];
  for (const n of NODES) {
    for (const f of required) {
      assert.equal(typeof n[f], 'string', `${n.id}.${f} 타입`);
      assert.ok(n[f].trim().length > 0, `${n.id}.${f} 비어 있음`);
    }
    assert.ok(Array.isArray(n.pdb) && n.pdb.length > 0, `${n.id}.pdb`);
    for (const e of n.pdb) {
      assert.match(e.id, /^[0-9][A-Z0-9]{3}$/, `${n.id} PDB ID 형식: ${e.id}`);
      assert.ok(typeof e.res === 'number' && e.res > 0.5 && e.res < 10, `${n.id} ${e.id} 해상도`);
      assert.ok(e.lig === null || typeof e.lig === 'string', `${n.id} ${e.id} lig`);
    }
    assert.ok(n.pros.length > 0 && n.controls.length > 0, `${n.id} pros/controls`);
  }
});

test('UniProt 접근번호 형식', () => {
  for (const n of NODES) {
    assert.match(n.uniprot, /^[A-NR-Z][0-9][A-Z0-9]{3}[0-9]$|^[OPQ][0-9][A-Z0-9]{3}[0-9]$/, n.id);
  }
});

test('why 에 쓰인 태그는 허용 목록(b) 안에 있다', () => {
  for (const n of NODES) {
    for (const [, tag] of n.why.matchAll(/<\/?([a-z0-9]+)[^>]*>/gi)) {
      assert.equal(tag.toLowerCase(), 'b', `${n.id} 허용되지 않은 태그 <${tag}>`);
    }
    // 여닫기 짝
    const open = (n.why.match(/<b>/g) || []).length;
    const close = (n.why.match(/<\/b>/g) || []).length;
    assert.equal(open, close, `${n.id} <b> 짝이 맞지 않음`);
  }
});

test('기본 가중치는 모든 축을 덮고 범위 안에 있다', () => {
  assert.deepEqual(Object.keys(DEFAULT_WEIGHTS).sort(), [...AXIS_KEYS].sort());
  for (const k of AXIS_KEYS) {
    const w = DEFAULT_WEIGHTS[k];
    assert.ok(Number.isInteger(w) && w >= 0 && w <= WEIGHT_MAX, `${k}=${w}`);
  }
});

test('열거형 항목은 라벨과 토큰명을 갖고, 토큰에 hex 가 없다', () => {
  const enums = { AXES, CLASSES, DIRS, POCKETS, VERDICTS, PROS, CONTROLS };
  for (const [name, obj] of Object.entries(enums)) {
    for (const [key, v] of Object.entries(obj)) {
      assert.ok(v.label, `${name}.${key}.label`);
      assert.match(v.token, /^[a-z0-9]+$/, `${name}.${key}.token`);
      assert.doesNotMatch(JSON.stringify(v), /#[0-9a-f]{3,8}/i, `${name}.${key} 에 hex`);
    }
  }
});

test('등급 경계는 내림차순이고 low 는 0 에서 시작한다', () => {
  const mins = Object.values(RANKS).map((r) => r.min);
  assert.deepEqual(mins, [...mins].sort((a, b) => b - a));
  assert.equal(RANKS.low.min, 0);
});

test('경로 다이어그램과 판정 바가 실재하는 노드·판정을 가리킨다', () => {
  const ids = new Set(NODES.map((n) => n.id));
  for (const step of PATHWAY.engine) {
    if (step.nodeId !== null) assert.ok(ids.has(step.nodeId), `engine ${step.nodeId}`);
  }
  for (const id of PATHWAY.brakes) assert.ok(ids.has(id), `brake ${id}`);
  for (const b of VERDICT_BAR) assert.ok(VERDICTS[b.verdict], `verdictbar ${b.verdict}`);
});

test('스펙이 못박은 판정 결과와 일치한다', () => {
  const by = Object.fromEntries(NODES.map((n) => [n.id, n]));
  assert.equal(by.ptp1b.verdict, 'p1');
  assert.equal(by.mmp1.verdict, 'ctrl');
  assert.equal(by.lepr.verdict, 'no');
  assert.equal(by.socs3.verdict, 'no');
});

test('도킹 불가로 판정한 노드는 공결정 저분자 리간드가 없거나 해상도가 3 Å 를 넘는다', () => {
  for (const id of ['lepr', 'socs3']) {
    const n = NODES.find((x) => x.id === id);
    const usable = n.pdb.filter((e) => e.lig && e.res <= 3.0);
    assert.equal(usable.length, 0, `${id} 에 박스 기준점이 될 구조가 있으면 '도킹 불가' 판정과 어긋난다`);
  }
});

test('PTP1B role 은 LEPR 을 직접 기질로 적지 않는다 (Cheng 2002)', () => {
  const n = NODES.find((x) => x.id === 'ptp1b');
  assert.doesNotMatch(n.role, /LEPR 세포내 도메인과 JAK2 의 인산화 티로신을 직접 탈인산화/);
  assert.match(n.role, /JAK2/);
});

test('축 ON 노드에는 MMP-1 유도 리스크가 명시돼 있다', () => {
  const n = NODES.find((x) => x.id === 'ptp1b');
  assert.ok(n.pros.some(([k, t]) => k === 'neg' && /MMP-1/.test(t)), 'PTP1B 에 ECM 순효과 리스크 없음');
});

test('net 축이 축 방향과 어긋나는 노드가 실제로 존재한다 (축 재설계의 존재 이유)', () => {
  const diverge = NODES.filter((n) => Math.abs(n.s.dir - n.s.net) >= 25);
  assert.ok(diverge.length >= 3, `어긋나는 노드가 ${diverge.length}개뿐이면 net 축을 따로 둘 이유가 없다`);
  const stat3 = NODES.find((n) => n.id === 'stat3');
  assert.ok(stat3.s.net > stat3.s.dir, 'STAT3 는 축은 꺼지지만 ECM 순효과는 양(+)이어야 한다');
});
