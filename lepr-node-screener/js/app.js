// app.js — 상태 + 이벤트 바인딩. 마크업 생성은 render.js 에 위임한다.

import { NODES, PATHWAY, VERDICT_BAR } from './nodes.js';
import { COMPOUNDS, MANUAL_SEED } from './compounds.js';
import {
  AXES, AXIS_KEYS, CLASSES, DIRS, POCKETS, VERDICTS, DEFAULT_WEIGHTS, WEIGHT_MAX,
  CMP_CLASSES, AXIS_FX,
} from './taxonomy.js';
import { composite, screen, kpis, screenCompounds, manualCompound } from './score.js';
import {
  el, pill, card, drawerBody, chipGroup, defineRadarFrame,
  compoundCard, compoundBody,
} from './render.js';

const $ = (id) => document.getElementById(id);

/* ── 상태 ──────────────────────────────────────────────────────── */

const state = {
  weights: { ...DEFAULT_WEIGHTS },
  filters: { cls: new Set(), dir: new Set(), pocket: new Set(), q: '' },
  sortKey: 'composite',
  openId: null,
  tab: 'nodes',                       // 'nodes' | 'cmp'
  cmp: {
    filters: { cls: new Set(), axis: new Set(), q: '' },
    sortKey: 'name',
    openId: null,
    manual: { name: MANUAL_SEED.name, props: { ...MANUAL_SEED.props } },
  },
};

const CMP_FILTER_GROUPS = [
  { key: 'cls', label: '출처', enumObj: CMP_CLASSES },
  { key: 'axis', label: '축 방향 효과', enumObj: AXIS_FX },
];

const MANUAL_FIELDS = [
  { key: 'mw', label: '분자량 (Da)', min: 50, max: 1000, step: 1 },
  { key: 'alogp', label: 'ALogP', min: -3, max: 12, step: 0.01 },
  { key: 'psa', label: 'TPSA (Å²)', min: 0, max: 250, step: 0.1 },
  { key: 'hbd', label: '수소결합 주개 (HBD)', min: 0, max: 15, step: 1 },
  { key: 'hba', label: '수소결합 받개 (HBA)', min: 0, max: 20, step: 1 },
  { key: 'rtb', label: '회전가능결합 (RTB)', min: 0, max: 30, step: 1 },
  { key: 'qed', label: 'QED', min: 0, max: 1, step: 0.01 },
];

const FILTER_GROUPS = [
  { key: 'cls', label: '분류', enumObj: CLASSES },
  { key: 'dir', label: '방향', enumObj: DIRS },
  { key: 'pocket', label: '포켓', enumObj: POCKETS },
];

/* ── 정적 1회 렌더 ─────────────────────────────────────────────── */

const buildVerdictBar = () => {
  $('verdictbar').replaceChildren(
    ...VERDICT_BAR.map((b) => {
      const vd = VERDICTS[b.verdict];
      return el('div', { class: `vcell tok-${vd.token}` }, [
        el('span', { class: 'vmark', text: vd.mark, 'aria-hidden': 'true' }),
        el('div', {}, [
          el('strong', { text: b.title }),
          el('p', { text: b.txt }),
          el('span', { class: 'sr-only', text: `판정: ${vd.label}` }),
        ]),
      ]);
    }),
  );
};

const buildPathway = () => {
  const byId = Object.fromEntries(NODES.map((n) => [n.id, n]));
  const flow = el('div', { class: 'flow' },
    PATHWAY.engine.flatMap((step, i) => {
      const box = el('div', { class: `fnode${step.nodeId ? ' fnode-link' : ''}` }, [
        el('strong', { text: step.label }),
        el('span', { text: step.sub }),
      ]);
      if (step.nodeId) {
        box.setAttribute('role', 'button');
        box.setAttribute('tabindex', '0');
        box.dataset.id = step.nodeId;
      }
      return i === 0 ? [box] : [el('span', { class: 'farrow', text: '→', 'aria-hidden': 'true' }), box];
    }),
  );

  const brakes = el('div', { class: 'brakes' }, [
    el('span', { class: 'brake-lbl', text: '브레이크 ⟞' }),
    ...PATHWAY.brakes.map((id) => {
      const n = byId[id];
      const b = el('button', {
        type: 'button',
        class: `chip tok-${VERDICTS[n.verdict].token}`,
        dataset: { id },
        text: `${n.name} ${VERDICTS[n.verdict].mark}`,
      });
      return b;
    }),
  ]);

  $('pathway').replaceChildren(
    el('h2', { text: '축 구조' }),
    flow,
    brakes,
    el('p', { class: 'thesis', text: PATHWAY.thesis }),
  );
};

const buildSidebar = () => {
  // 가중치 슬라이더 6개
  $('weights').replaceChildren(
    ...AXIS_KEYS.map((k) => {
      const out = el('output', { class: 'w-val', text: state.weights[k] });
      const input = el('input', {
        type: 'range',
        min: 0,
        max: WEIGHT_MAX,
        step: 1,
        value: state.weights[k],
        class: `slider tok-${AXES[k].token}`,
        id: `w-${k}`,
        'aria-label': `${AXES[k].label} 가중치`,
        'aria-valuetext': `${state.weights[k]} / ${WEIGHT_MAX}`,
        dataset: { axis: k },
        oninput: (e) => {
          const v = Number(e.target.value);
          state.weights[k] = v;
          out.textContent = String(v);
          e.target.setAttribute('aria-valuetext', `${v} / ${WEIGHT_MAX}`);
          renderDynamic();
        },
      });
      return el('div', { class: 'wrow' }, [
        el('label', { class: 'w-k', for: `w-${k}`, text: AXES[k].label, title: AXES[k].desc }),
        input,
        out,
      ]);
    }),
  );

  // 필터 3그룹 — 같은 렌더러로
  $('filters').replaceChildren(
    ...FILTER_GROUPS.map(({ key, label, enumObj }) =>
      el('div', { class: 'fgroup' }, [
        el('h3', { text: label }),
        chipGroup(enumObj, state.filters[key], (k) => {
          const set = state.filters[key];
          set.has(k) ? set.delete(k) : set.add(k);
          buildSidebar();
          renderDynamic();
        }),
      ]),
    ),
  );

  $('legend').replaceChildren(
    el('h3', { text: '축 범례' }),
    el('dl', { class: 'axdl' },
      AXIS_KEYS.flatMap((k) => [
        el('dt', { class: `tok-${AXES[k].token}`, text: AXES[k].label }),
        el('dd', { text: AXES[k].desc }),
      ]),
    ),
  );
};

const buildToolbar = () => {
  const sort = el('select', {
    id: 'sort',
    'aria-label': '정렬 기준',
    onchange: (e) => { state.sortKey = e.target.value; renderDynamic(); },
  }, [
    el('option', { value: 'composite', text: '종합 점수' }),
    ...AXIS_KEYS.map((k) => el('option', { value: k, text: AXES[k].label })),
  ]);
  sort.value = state.sortKey;

  $('toolbar').replaceChildren(
    el('input', {
      type: 'search',
      id: 'q',
      placeholder: '노드·유전자·서술 검색',
      'aria-label': '노드 검색',
      oninput: (e) => { state.filters.q = e.target.value; renderDynamic(); },
    }),
    el('div', { class: 'tb-right' }, [el('span', { class: 'tb-lbl', text: '정렬' }), sort]),
    el('button', {
      type: 'button',
      class: 'chip reset',
      text: '초기화',
      onclick: () => {
        state.weights = { ...DEFAULT_WEIGHTS };
        for (const g of FILTER_GROUPS) state.filters[g.key].clear();
        state.filters.q = '';
        state.sortKey = 'composite';
        $('q').value = '';
        buildSidebar();
        buildToolbar();
        renderDynamic();
      },
    }),
  );
};

/* ── 동적 렌더 ─────────────────────────────────────────────────── */

const renderKpis = () => {
  const k = kpis(NODES, state.weights);
  const cells = [
    ['평가 노드', `${k.total}`, '개'],
    ['도킹 가능 포켓', `${k.dockable}`, `/ ${k.total}`],
    ['방향 일치', `${k.aligned}`, `/ ${k.total}`],
    ['현 1순위', k.leader, '종합 최고'],
  ];
  $('kpis').replaceChildren(
    ...cells.map(([lbl, val, sub]) =>
      el('div', { class: 'kpi' }, [
        el('span', { class: 'kpi-k', text: lbl }),
        el('strong', { class: 'kpi-v', text: val }),
        el('span', { class: 'kpi-s', text: sub }),
      ]),
    ),
  );
};

const renderWeightSum = () => {
  const sum = AXIS_KEYS.reduce((a, k) => a + state.weights[k], 0);
  $('wsum').textContent = sum
    ? `원점수 합 ${sum} → 정규화`
    : '원점수 합 0 — 가중치를 하나 이상 올려야 순위가 나온다';
};

const renderGrid = () => {
  const list = screen(NODES, state);
  $('count').textContent = `${list.length} / ${NODES.length} 노드`;
  $('grid').replaceChildren(
    ...(list.length
      ? list.map((n) => card(n, state.weights, openDrawer))
      : [el('p', { class: 'empty', text: '조건에 맞는 노드가 없다. 필터를 풀거나 검색어를 지울 것.' })]),
  );
};

/* ── 저분자 패널 ───────────────────────────────────────────────── */

const buildCmpSidebar = () => {
  const host = $('cmp-side');
  const m = state.cmp.manual;
  host.replaceChildren(
    el('section', { class: 'panel' }, [
      el('h2', { text: '필터' }),
      ...CMP_FILTER_GROUPS.map(({ key, label, enumObj }) =>
        el('div', { class: 'fgroup' }, [
          el('h3', { text: label }),
          chipGroup(enumObj, state.cmp.filters[key], (k) => {
            const set = state.cmp.filters[key];
            set.has(k) ? set.delete(k) : set.add(k);
            buildCmpSidebar();
            renderCmp();
          }),
        ])),
    ]),
    el('section', { class: 'panel' }, [
      el('h2', { text: '직접 입력' }),
      el('p', { class: 'hint', text: '임의 물질의 물성을 넣으면 큐레이션 패널과 같은 함수로 판정한다. 축 작용과 기지 활성은 알 수 없으므로 전달 적합성과 도킹 대조 적격성만 나온다.' }),
      el('input', {
        type: 'text', id: 'man-name', value: m.name, 'aria-label': '물질 이름',
        oninput: (e) => { m.name = e.target.value; renderManual(); },
      }),
      ...MANUAL_FIELDS.map((f) => {
        const out = el('output', { class: 'w-val', text: m.props[f.key] });
        return el('div', { class: 'wrow' }, [
          el('label', { class: 'w-k', for: `man-${f.key}`, text: f.label }),
          out,
          el('input', {
            type: 'range', id: `man-${f.key}`, class: 'slider tok-blue',
            min: f.min, max: f.max, step: f.step, value: m.props[f.key],
            'aria-label': f.label, 'aria-valuetext': String(m.props[f.key]),
            oninput: (e) => {
              const v = Number(e.target.value);
              m.props[f.key] = v;
              out.textContent = String(v);
              e.target.setAttribute('aria-valuetext', String(v));
              renderManual();
            },
          }),
        ]);
      }),
    ]),
    el('section', { class: 'panel', id: 'man-out' }),
  );
  renderManual();
};

const renderManual = () => {
  const m = state.cmp.manual;
  const c = manualCompound(m.name, m.props);
  $('man-out').replaceChildren(
    el('h2', { text: '판정' }),
    ...compoundBody(c, NODES).filter((n) => n),
  );
};

const renderCmp = () => {
  const list = screenCompounds(COMPOUNDS, NODES, { ...state.cmp.filters, sortKey: state.cmp.sortKey });
  $('cmp-count').textContent = `${list.length} / ${COMPOUNDS.length} 물질`;
  $('cmp-grid').replaceChildren(
    ...(list.length
      ? list.map((c) => compoundCard(c, NODES, openCmpDrawer))
      : [el('p', { class: 'empty', text: '조건에 맞는 물질이 없다.' })]),
  );
};

const buildCmpToolbar = () => {
  const sort = el('select', {
    id: 'cmp-sort', 'aria-label': '저분자 정렬 기준',
    onchange: (e) => { state.cmp.sortKey = e.target.value; renderCmp(); },
  }, [
    el('option', { value: 'name', text: '이름' }),
    el('option', { value: 'qed', text: 'QED (약물 유사도)' }),
    el('option', { value: 'mw', text: '분자량' }),
    el('option', { value: 'alogp', text: 'ALogP' }),
    el('option', { value: 'psa', text: 'TPSA' }),
    el('option', { value: 'rtb', text: '회전가능결합' }),
  ]);
  sort.value = state.cmp.sortKey;
  $('cmp-toolbar').replaceChildren(
    el('input', {
      type: 'search', id: 'cmp-q', placeholder: '물질·ChEMBL ID·해석 검색', 'aria-label': '저분자 검색',
      oninput: (e) => { state.cmp.filters.q = e.target.value; renderCmp(); },
    }),
    el('div', { class: 'tb-right' }, [el('span', { class: 'tb-lbl', text: '정렬' }), sort]),
  );
};

const setTab = (tab) => {
  state.tab = tab;
  for (const b of document.querySelectorAll('.tab')) {
    b.setAttribute('aria-selected', String(b.dataset.tab === tab));
  }
  $('view-nodes').hidden = tab !== 'nodes';
  $('view-cmp').hidden = tab !== 'cmp';
  document.querySelector('.verdictbar').hidden = tab !== 'nodes';
  document.querySelector('.pathway').hidden = tab !== 'nodes';
};

const buildTabs = () => {
  $('tabs').replaceChildren(
    ...[['nodes', '타겟 노드 8종'], ['cmp', '저분자 테스트']].map(([k, label]) =>
      el('button', {
        type: 'button', class: 'tab', role: 'tab', dataset: { tab: k },
        'aria-selected': String(state.tab === k), text: label,
        onclick: () => setTab(k),
      })),
  );
};

const renderDynamic = () => {
  renderKpis();
  renderWeightSum();
  renderGrid();
  if (state.openId) fillDrawer(state.openId);
};

/* ── 드로어 ────────────────────────────────────────────────────── */

const drawer = () => $('drawer');
let lastFocus = null;

const fillDrawer = (id) => {
  const node = NODES.find((n) => n.id === id);
  if (!node) return;
  $('drawer-title').textContent = `${node.name} · ${node.gene} · ${node.uniprot}`;
  $('drawer-body').replaceChildren(...drawerBody(node, state.weights));
};

const showDrawer = () => {
  drawer().hidden = false;
  drawer().setAttribute('aria-hidden', 'false');
  $('scrim').hidden = false;
  document.body.classList.add('drawer-open');
  $('drawer-close').focus();
};

function openCmpDrawer(id) {
  const cmp = COMPOUNDS.find((c) => c.id === id);
  if (!cmp) return;
  lastFocus = document.activeElement;
  state.cmp.openId = id;
  $('drawer-title').textContent = `${cmp.name} · ${cmp.chembl}`;
  $('drawer-body').replaceChildren(...compoundBody(cmp, NODES).filter((n) => n));
  showDrawer();
}

function openDrawer(id) {
  lastFocus = document.activeElement;
  state.openId = id;
  fillDrawer(id);
  drawer().hidden = false;
  drawer().setAttribute('aria-hidden', 'false');
  $('scrim').hidden = false;
  document.body.classList.add('drawer-open');
  $('drawer-close').focus();
}

const closeDrawer = () => {
  state.openId = null;
  state.cmp.openId = null;
  drawer().hidden = true;
  drawer().setAttribute('aria-hidden', 'true');
  $('scrim').hidden = true;
  document.body.classList.remove('drawer-open');
  if (lastFocus && lastFocus.isConnected) lastFocus.focus();
};

/* ── 전역 이벤트 ───────────────────────────────────────────────── */

const bindGlobals = () => {
  $('drawer-close').addEventListener('click', closeDrawer);
  $('scrim').addEventListener('click', closeDrawer);

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && !drawer().hidden) closeDrawer();
  });

  // 경로 다이어그램의 노드 박스·브레이크 칩 → 드로어 (위임 1곳)
  $('pathway').addEventListener('click', (e) => {
    const t = e.target.closest('[data-id]');
    if (t) openDrawer(t.dataset.id);
  });
  $('pathway').addEventListener('keydown', (e) => {
    const t = e.target.closest('[role="button"][data-id]');
    if (t && (e.key === 'Enter' || e.key === ' ')) {
      e.preventDefault();
      openDrawer(t.dataset.id);
    }
  });
};

/* ── 시작 ──────────────────────────────────────────────────────── */

defineRadarFrame(document.body);
buildVerdictBar();
buildPathway();
buildSidebar();
buildToolbar();
buildTabs();
buildCmpSidebar();
buildCmpToolbar();
bindGlobals();
renderDynamic();
renderCmp();
setTab('nodes');

// 디버그용 노출 (콘솔에서 가중치 실험). 렌더 경로는 여기에 의존하지 않는다.
window.__screener = { state, NODES, COMPOUNDS, composite, el, pill };
