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
