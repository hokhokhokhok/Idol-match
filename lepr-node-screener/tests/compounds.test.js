import test from 'node:test';
import assert from 'node:assert/strict';

import { COMPOUNDS, MANUAL_SEED } from '../js/compounds.js';
import { NODES } from '../js/nodes.js';
import { CMP_CLASSES, AXIS_FX, DELIVERY, DOCKFIT } from '../js/taxonomy.js';
import {
  delivery, dockFit, bestAct, strategyClash, assess,
  screenCompounds, manualCompound, cmpSearchText,
} from '../js/score.js';

const get = (id) => COMPOUNDS.find((c) => c.id === id);

/* ── 데이터 무결성 ─────────────────────────────────────────────── */

test('화합물 id 가 유일하고 열거형 키가 유효하다', () => {
  assert.equal(new Set(COMPOUNDS.map((c) => c.id)).size, COMPOUNDS.length);
  for (const c of COMPOUNDS) {
    assert.ok(CMP_CLASSES[c.cls], `${c.id} cls=${c.cls}`);
    assert.ok(AXIS_FX[c.axis], `${c.id} axis=${c.axis}`);
    assert.ok(c.name && c.note && c.axisWhy, `${c.id} 필수 문자열`);
  }
});

test('물성은 모두 수이고 물리적으로 가능한 범위에 있다', () => {
  for (const c of COMPOUNDS) {
    const p = c.props;
    assert.ok(p.mw > 50 && p.mw < 1500, `${c.id} mw=${p.mw}`);
    assert.ok(p.alogp > -10 && p.alogp < 20, `${c.id} alogp=${p.alogp}`);
    assert.ok(p.psa >= 0 && p.psa < 400, `${c.id} psa=${p.psa}`);
    assert.ok(p.qed >= 0 && p.qed <= 1, `${c.id} qed=${p.qed}`);
    for (const k of ['hbd', 'hba', 'rtb']) {
      assert.ok(Number.isInteger(p[k]) && p[k] >= 0, `${c.id} ${k}=${p[k]}`);
    }
  }
});

test('acts 는 실재하는 노드만 가리킨다', () => {
  const ids = new Set(NODES.map((n) => n.id));
  for (const c of COMPOUNDS) {
    for (const a of c.acts) {
      assert.ok(ids.has(a.node), `${c.id} → ${a.node}`);
      assert.ok(Number.isInteger(a.refs) && a.refs >= 0, `${c.id} refs`);
    }
  }
});

/* ── 국소 전달 판정 ────────────────────────────────────────────── */

test('전달: 나이아신아마이드는 친수성 경계로 잡힌다 (ALogP 0.18)', () => {
  // 각질층은 지질상이라 지용성이 너무 낮아도 분배가 안 된다. 규칙상 edge 가 맞다.
  // 실제로는 분자량 122 로 작아 잘 투과하므로, 규칙의 한계를 보여주는 사례이기도 하다.
  const d = delivery(get('niacinamide').props);
  assert.equal(d.verdict, 'edge');
  assert.deepEqual(d.fails.map((f) => f.key), ['alogp']);
  assert.equal(d.fails[0].hard, false);
});

test('전달: 투과 창을 완전히 통과하는 물성이면 good', () => {
  assert.equal(delivery({ mw: 300, alogp: 2.5, psa: 70, hbd: 2 }).verdict, 'good');
});

test('전달: ALogP 7.09 인 우르솔산은 창 밖, 사유에 ALogP 가 잡힌다', () => {
  const d = delivery(get('ursolic').props);
  assert.equal(d.verdict, 'bad');
  assert.ok(d.fails.some((f) => f.key === 'alogp' && f.hard));
});

test('전달: TPSA 197·HBD 8 인 EGCG 는 창 밖', () => {
  const d = delivery(get('egcg').props);
  assert.equal(d.verdict, 'bad');
  assert.ok(d.fails.some((f) => f.key === 'psa' && f.hard));
  assert.ok(d.fails.some((f) => f.key === 'hbd' && f.hard));
});

test('전달: 지용성이 너무 낮아도(ALogP -0.35) 걸린다', () => {
  const d = delivery(get('doxycycline').props);
  assert.ok(d.fails.some((f) => f.key === 'alogp' && f.dir === 'min'));
});

test('전달 판정은 세 값 중 하나만 돌려준다', () => {
  for (const c of COMPOUNDS) {
    assert.ok(DELIVERY[delivery(c.props).verdict], c.id);
  }
});

/* ── 도킹 대조 적격성 ──────────────────────────────────────────── */

test('대조: 트로두스케민은 회전결합 20개로 부적격', () => {
  const c = get('trodusquemine');
  const f = dockFit(c.props, bestAct(c) || {});
  assert.equal(f.verdict, 'unfit');
  assert.ok(f.reasons.some((r) => r.hard && /회전가능결합/.test(r.txt)));
});

test('대조: 우르솔산은 LLE 음수 때문에 부적격 (틀린 이유로 상위 랭크)', () => {
  const c = get('ursolic');
  const f = dockFit(c.props, bestAct(c));
  assert.equal(f.verdict, 'unfit');
  assert.ok(f.reasons.some((r) => r.hard && /LLE/.test(r.txt)));
});

test('대조: 룩솔리티닙은 적격 (nM·LLE 5.05·회전결합 4)', () => {
  const c = get('ruxolitinib');
  assert.equal(dockFit(c.props, bestAct(c)).verdict, 'ok');
});

test('대조: 회전결합 17개인 아스코빌 팔미테이트도 부적격', () => {
  assert.equal(dockFit(get('ascorbyl-palmitate').props, {}).verdict, 'unfit');
});

test('대조 판정은 세 값 중 하나만 돌려준다', () => {
  for (const c of COMPOUNDS) {
    assert.ok(DOCKFIT[dockFit(c.props, bestAct(c) || {}).verdict], c.id);
  }
});

/* ── 전략 충돌 ─────────────────────────────────────────────────── */

test('충돌: EGCG 는 MMP-1(ECM 보호)과 STAT3(축 OFF)를 동시에 가져 충돌로 잡힌다', () => {
  const k = strategyClash(get('egcg'), NODES);
  assert.equal(k.conflict, true);
  assert.deepEqual(k.ecmNodes, ['MMP-1']);
  assert.deepEqual(k.offNodes, ['STAT3 (SH2)']);
});

test('충돌: 바이칼레인도 같은 충돌', () => {
  assert.equal(strategyClash(get('baicalein'), NODES).conflict, true);
});

test('충돌 없음: 단일 노드 작용 화합물', () => {
  assert.equal(strategyClash(get('ruxolitinib'), NODES).conflict, false);
  assert.equal(strategyClash(get('batimastat'), NODES).conflict, false);
  assert.equal(strategyClash(get('niacinamide'), NODES).conflict, false);
});

test('충돌로 잡히는 화합물은 axis 가 mixed 로 표기돼 있다', () => {
  for (const c of COMPOUNDS) {
    if (strategyClash(c, NODES).conflict) {
      assert.equal(c.axis, 'mixed', `${c.id} 는 충돌인데 axis=${c.axis}`);
    }
  }
});

/* ── bestAct / assess ──────────────────────────────────────────── */

test('bestAct 는 pChEMBL 최대값을 고른다', () => {
  const c = { acts: [{ pchembl: 5.1 }, { pchembl: 8.5 }, { pchembl: null }] };
  assert.equal(bestAct(c).pchembl, 8.5);
  assert.equal(bestAct({ acts: [] }), null);
});

test('assess 는 네 판정을 한 번에 돌려준다', () => {
  const a = assess(get('ursolic'), NODES);
  assert.ok(a.delivery && a.dockFit && a.clash);
  assert.equal(a.axis, 'on');
});

/* ── 필터·정렬·수동 입력 ───────────────────────────────────────── */

test('필터: 출처와 축 효과는 각각 OR, 서로는 AND', () => {
  const only = (f) => screenCompounds(COMPOUNDS, NODES, f).map((c) => c.id);
  assert.ok(only({ cls: new Set(['drug']) }).includes('ruxolitinib'));
  assert.ok(!only({ cls: new Set(['drug']) }).includes('niacinamide'));
  assert.deepEqual(only({ axis: new Set(['mixed']) }).sort(), ['baicalein', 'egcg']);
  assert.deepEqual(only({ cls: new Set(['drug']), axis: new Set(['mixed']) }), []);
});

test('필터: 빈 조건이면 전체 통과', () => {
  assert.equal(screenCompounds(COMPOUNDS, NODES, {}).length, COMPOUNDS.length);
});

test('검색: 이름·ChEMBL ID·해석 본문', () => {
  const q = (s) => screenCompounds(COMPOUNDS, NODES, { q: s }).map((c) => c.id);
  assert.deepEqual(q('CHEMBL169'), ['ursolic']);
  assert.ok(q('LLE').includes('ursolic'));
  assert.deepEqual(q('존재하지않음'), []);
});

test('정렬: 분자량 오름차순, QED 내림차순', () => {
  const mw = screenCompounds(COMPOUNDS, NODES, { sortKey: 'mw' }).map((c) => c.props.mw);
  assert.deepEqual(mw, [...mw].sort((a, b) => a - b));
  const qed = screenCompounds(COMPOUNDS, NODES, { sortKey: 'qed' }).map((c) => c.props.qed);
  assert.deepEqual(qed, [...qed].sort((a, b) => b - a));
});

test('수동 입력은 큐레이션 화합물과 같은 함수를 통과한다', () => {
  const c = manualCompound('테스트', MANUAL_SEED.props);
  const a = assess(c, NODES);
  assert.ok(DELIVERY[a.delivery.verdict] && DOCKFIT[a.dockFit.verdict]);
  assert.equal(a.clash.conflict, false);
  assert.equal(a.axis, 'none');
});

test('수동 입력은 문자열 값을 수로 바꾼다', () => {
  const c = manualCompound('x', { mw: '600', alogp: '6', psa: '200', hbd: '8', hba: '2', rtb: '15', qed: '0.1' });
  assert.equal(typeof c.props.mw, 'number');
  assert.equal(delivery(c.props).verdict, 'bad');
  assert.equal(dockFit(c.props, {}).verdict, 'unfit');
});

test('수동 입력으로 우르솔산 물성을 재현하면 같은 전달 판정이 나온다', () => {
  const c = manualCompound('재현', get('ursolic').props);
  assert.equal(delivery(c.props).verdict, delivery(get('ursolic').props).verdict);
});

test('검색 인덱스에 HTML 태그가 없다', () => {
  for (const c of COMPOUNDS) assert.doesNotMatch(cmpSearchText(c), /<[a-z/]/i);
});
