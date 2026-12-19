// render.js — DOM 생성 전담. 공통 렌더러 4개(el / chipGroup / scoreBars / radar)와
// 그 조합으로 만든 카드·드로어 뼈대만 둔다. 같은 마크업을 두 번 쓰지 않는다.
// innerHTML 금지. 텍스트는 전부 textContent. 서술의 <b> 는 richText() 가 파싱한다.

import {
  AXES, AXIS_KEYS, CLASSES, DIRS, POCKETS, VERDICTS, PROS, CONTROLS,
  CMP_CLASSES, AXIS_FX, DELIVERY, DOCKFIT,
} from './taxonomy.js';
import {
  composite, rank, pocketsOf, topAxes, protocolYaml, rcsbUrl, radarPoints, radarFrame,
  assess,
} from './score.js';

/* ── 1. el() — 유일한 DOM 생성 헬퍼 ─────────────────────────────── */

const SVG_NS = 'http://www.w3.org/2000/svg';
const SVG_TAGS = new Set(['svg', 'g', 'polygon', 'circle', 'line', 'text', 'use', 'defs', 'path']);

/**
 * @param {string} tag
 * @param {object} [props] class/text/html/data/aria/on* 및 임의 속성
 * @param {Array} [children] Node | string | null | 중첩 배열
 */
export const el = (tag, props = {}, children = []) => {
  const node = SVG_TAGS.has(tag)
    ? document.createElementNS(SVG_NS, tag)
    : document.createElement(tag);

  for (const [k, v] of Object.entries(props)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'class') node.setAttribute('class', v);
    else if (k === 'text') node.textContent = String(v);
    else if (k === 'rich') node.append(...richText(String(v)));
    else if (k === 'dataset') Object.assign(node.dataset, v);
    else if (k.startsWith('on') && typeof v === 'function') {
      node.addEventListener(k.slice(2).toLowerCase(), v);
    } else node.setAttribute(k, v === true ? '' : String(v));
  }

  const add = (c) => {
    if (c === null || c === undefined || c === false) return;
    if (Array.isArray(c)) c.forEach(add);
    else node.append(c instanceof Node ? c : document.createTextNode(String(c)));
  };
  add(children);
  return node;
};

/** 허용 태그(<b>)만 파싱하는 작은 함수. 그 외 텍스트는 전부 텍스트 노드. */
export const richText = (src) => {
  const out = [];
  const re = /<b>(.*?)<\/b>/gis;
  let last = 0;
  for (const m of src.matchAll(re)) {
    if (m.index > last) out.push(document.createTextNode(src.slice(last, m.index)));
    out.push(el('b', { text: m[1] }));
    last = m.index + m[0].length;
  }
  if (last < src.length) out.push(document.createTextNode(src.slice(last)));
  return out;
};

/** 공통 칩. 색은 토큰명을 CSS 클래스로 넘길 뿐, hex 는 쓰지 않는다. */
export const pill = (label, token, extra = '') =>
  el('span', { class: `pill tok-${token} ${extra}`.trim(), text: label });

const labelled = (label, value) =>
  el('div', { class: 'kv' }, [
    el('span', { class: 'kv-k', text: label }),
    el('span', { class: 'kv-v', text: value }),
  ]);

/* ── 2. chipGroup() — 필터 칩 그룹 1벌 ──────────────────────────── */

/**
 * 분류·방향·포켓 세 그룹을 같은 코드로 만든다.
 * @param {object} enumObj 열거형 1벌 (CLASSES / DIRS / POCKETS)
 * @param {Set<string>} stateSet 선택 상태 (호출 측 소유)
 * @param {(key:string)=>void} onToggle
 */
export const chipGroup = (enumObj, stateSet, onToggle) =>
  el(
    'div',
    { class: 'chips', role: 'group' },
    Object.entries(enumObj).map(([key, v]) =>
      el('button', {
        type: 'button',
        class: `chip tok-${v.token}`,
        'aria-pressed': String(stateSet.has(key)),
        dataset: { key },
        text: v.short || v.label,
        onclick: () => onToggle(key),
      }),
    ),
  );

/* ── 3. scoreBars() — 카드·드로어 공통 점수 막대 ──────────────── */

/** @param {string[]} keys 그릴 축 (카드는 4축, 드로어는 6축) */
export const scoreBars = (node, keys = AXIS_KEYS) =>
  el(
    'div',
    { class: 'bars' },
    keys.map((k) =>
      el('div', { class: 'bar', role: 'group', 'aria-label': `${AXES[k].label} ${node.s[k]}점` }, [
        el('span', { class: 'bar-k', text: AXES[k].short, title: AXES[k].desc }),
        el('span', { class: 'bar-track' }, [
          el('span', {
            class: `bar-fill tok-${AXES[k].token} rank-${rank(node.s[k])}`,
            style: `inline-size:${node.s[k]}%`,
          }),
        ]),
        el('span', { class: 'bar-v', text: node.s[k] }),
      ]),
    ),
  );

/* ── 4. radar() — 격자·스포크는 <template> 로 1회, 폴리곤만 갱신 ── */

const RADAR_TPL_ID = 'radar-frame';

/** 문서에 격자·스포크 심볼을 1회만 정의한다. app.js 가 시작 시 1회 호출. */
export const defineRadarFrame = (host) => {
  if (document.getElementById(RADAR_TPL_ID)) return;
  const f = radarFrame();
  const defs = el('svg', { class: 'svg-defs', 'aria-hidden': 'true', focusable: 'false' }, [
    el('defs', {}, [
      el('g', { id: RADAR_TPL_ID }, [
        ...f.rings.map((r) => el('circle', { class: 'radar-ring', cx: 50, cy: 50, r })),
        ...f.spokes.map((s) =>
          el('line', { class: 'radar-spoke', x1: 50, y1: 50, x2: s.x, y2: s.y }),
        ),
      ]),
    ]),
  ]);
  host.append(defs);
};

export const radar = (node, { size = 'sm' } = {}) => {
  const pts = radarPoints(node).map(([x, y]) => `${x.toFixed(2)},${y.toFixed(2)}`).join(' ');
  const summary = topAxes(node, 3)
    .map((k) => `${AXES[k].label} ${node.s[k]}`)
    .join(', ');
  return el(
    'svg',
    {
      class: `radar radar-${size}`,
      viewBox: '0 0 100 100',
      role: 'img',
      'aria-label': `${node.name} 6축 프로필. 상위 3축: ${summary}`,
    },
    [
      el('use', { href: `#${RADAR_TPL_ID}` }),
      el('polygon', { class: 'radar-poly', points: pts }),
    ],
  );
};

/* ── 조합: 카드 ─────────────────────────────────────────────────── */

const CARD_BAR_KEYS = ['dock', 'dir', 'derm', 'val'];

export const card = (node, weights, onOpen) => {
  const v = composite(node, weights);
  const vd = VERDICTS[node.verdict];
  return el(
    'button',
    {
      type: 'button',
      class: `card rank-${rank(v)} ${node.verdict === 'no' ? 'card-warn' : ''}`.trim(),
      dataset: { id: node.id },
      'aria-label': `${node.name} · ${vd.label} · 종합 ${v.toFixed(1)}점. 상세 열기`,
      onclick: () => onOpen(node.id),
    },
    [
      el('div', { class: 'card-top' }, [
        ring(v),
        el('div', { class: 'card-id' }, [
          el('h3', { text: node.name }),
          el('p', { class: 'gene', text: `${node.gene} · ${node.uniprot}` }),
          el('div', { class: 'pills' }, [
            pill(CLASSES[node.cls].label, CLASSES[node.cls].token),
            pill(DIRS[node.dir].short, DIRS[node.dir].token),
            pill(`${vd.mark} ${vd.label}`, vd.token, 'pill-strong'),
          ]),
        ]),
      ]),
      el('div', { class: 'card-mid' }, [radar(node), scoreBars(node, CARD_BAR_KEYS)]),
      el('div', { class: 'pills pills-pocket' },
        pocketsOf(node).map((p) => pill(POCKETS[p].label, POCKETS[p].token, 'pill-ghost')),
      ),
      el('p', { class: 'card-pdb', text: pdbLabel(node.pdb[0]) }),
      el('p', { class: 'card-verdict', text: node.verdictTxt }),
    ],
  );
};

/** 종합 점수 링. 숫자를 항상 함께 둬 색만으로 전달하지 않는다. */
export const ring = (v) => {
  const C = 2 * Math.PI * 26;
  return el('span', { class: `ring rank-${rank(v)}` }, [
    el('svg', { viewBox: '0 0 60 60', 'aria-hidden': 'true', focusable: 'false' }, [
      el('circle', { class: 'ring-bg', cx: 30, cy: 30, r: 26 }),
      el('circle', {
        class: 'ring-fg',
        cx: 30, cy: 30, r: 26,
        'stroke-dasharray': `${((v / 100) * C).toFixed(2)} ${C.toFixed(2)}`,
      }),
    ]),
    el('span', { class: 'ring-v', text: v.toFixed(0) }),
  ]);
};

/* ── 조합: 드로어 본문 ──────────────────────────────────────────── */

const section = (title, ...body) =>
  el('section', { class: 'dsec' }, [el('h4', { text: title }), ...body]);

export const drawerBody = (node, weights) => {
  const v = composite(node, weights);
  const vd = VERDICTS[node.verdict];
  return [
    el('div', { class: `banner tok-${vd.token}` }, [
      ring(v),
      el('div', {}, [
        el('strong', { text: `${vd.mark} ${vd.label}` }),
        el('p', { text: node.verdictTxt }),
      ]),
    ]),
    section('축에서의 역할', el('p', { text: node.role })),
    section('왜 이 점수인가', el('p', { rich: node.why })),
    section('6축 점수', scoreBars(node, AXIS_KEYS)),
    section(
      '근거와 리스크',
      el('ul', { class: 'pros' },
        node.pros.map(([kind, txt]) =>
          el('li', { class: `tok-${PROS[kind].token}` }, [
            el('span', { class: 'pros-m', text: PROS[kind].mark, 'aria-hidden': 'true' }),
            el('span', { class: 'sr-only', text: `${PROS[kind].label}: ` }),
            el('span', { text: txt }),
          ]),
        ),
      ),
    ),
    section(
      '도킹 프로토콜 초안',
      el('ul', { class: 'pdblist' }, node.pdb.map((e) => el('li', {}, [
        el('span', { class: `pdb-res ${e.res > 3 ? 'pdb-bad' : e.res > 2.5 ? 'pdb-mid' : 'pdb-ok'}`, text: `${e.res.toFixed(2)} Å` }),
        el('b', { text: e.id }),
        el('span', { class: 'pdb-lig', text: e.lig || '공결정 저분자 없음 — 박스 기준점 불가' }),
      ]))),
      labelled('포켓', pocketsOf(node).map((p) => POCKETS[p].label).join(' + ')),
      el('p', { class: 'box-txt', text: node.box }),
      el('pre', { class: 'yaml' }, [el('code', { text: protocolYaml(node) })]),
      el('a', {
        class: 'link',
        href: rcsbUrl(node),
        target: '_blank',
        rel: 'noopener noreferrer',
        text: `RCSB 에서 ${node.gene} 구조 검색 ↗`,
      }),
    ),
    section(
      'L3 검증 세트',
      el('ul', { class: 'ctrls' },
        node.controls.map(([kind, txt]) =>
          el('li', {}, [pill(CONTROLS[kind].label, CONTROLS[kind].token, 'pill-ghost'), el('span', { text: txt })]),
        ),
      ),
    ),
    section('다음 액션', el('p', { text: node.nextstep })),
    el('p', { class: 'warnbox', role: 'note' }, [
      el('strong', { text: '확인 필수 — ' }),
      '점수는 공개 구조 정보와 기전 논리에 기반한 우선순위화 추정치이며 실측값이 아니다. ' +
        'PDB ID 는 전부 RCSB 에서 해상도·공결정 리간드·돌연변이 여부를 확인한 뒤 쓸 것. ' +
        '이 도구는 노드 판정까지이며 도킹 실행·구조 다운로드·후보 물질 스코어링은 범위 밖이다.',
    ]),
  ];
};

/* ── 저분자 패널 렌더러 ─────────────────────────────────────────
   카드와 상세 모두 위의 el / pill / scoreBars 를 그대로 쓴다. */

export const pdbLabel = (e) => `PDB ${e.id} · ${e.res.toFixed(2)} Å`;

const flagRow = (mark, token, label, txt) =>
  el('div', { class: `flag tok-${token}` }, [
    el('span', { class: 'flag-m', text: mark, 'aria-hidden': 'true' }),
    el('div', {}, [el('strong', { text: label }), txt ? el('p', { text: txt }) : null]),
  ]);

/** 물성 막대. scoreBars 와 같은 모양이되 0-100 이 아니라 상한 대비 비율로 그린다. */
const PROP_SCALE = { mw: 600, alogp: 8, psa: 200, hbd: 10, rtb: 20, qed: 1 };
const PROP_LABEL = { mw: 'MW', alogp: 'ALogP', psa: 'TPSA', hbd: 'HBD', rtb: 'RTB', qed: 'QED' };

export const propBars = (props, flagged = new Set()) =>
  el('div', { class: 'bars' },
    Object.keys(PROP_SCALE).map((k) => {
      const v = props[k];
      const pct = Math.max(0, Math.min(100, (v / PROP_SCALE[k]) * 100));
      return el('div', { class: 'bar', role: 'group', 'aria-label': `${PROP_LABEL[k]} ${v}` }, [
        el('span', { class: 'bar-k', text: PROP_LABEL[k] }),
        el('span', { class: 'bar-track' }, [
          el('span', { class: `bar-fill ${flagged.has(k) ? 'tok-rose' : 'tok-blue'}`, style: `inline-size:${pct}%` }),
        ]),
        el('span', { class: 'bar-v', text: v }),
      ]);
    }),
  );

export const compoundCard = (cmp, nodes, onOpen) => {
  const a = assess(cmp, nodes);
  const fx = AXIS_FX[a.axis];
  const flagged = new Set(a.delivery.fails.map((f) => f.key));
  return el('button', {
    type: 'button',
    class: `card cmp ${a.clash.conflict ? 'card-warn' : ''}`.trim(),
    dataset: { id: cmp.id },
    'aria-label': `${cmp.name}. 축 ${fx.label}, 국소 전달 ${DELIVERY[a.delivery.verdict].label}, 도킹 대조 ${DOCKFIT[a.dockFit.verdict].label}. 상세 열기`,
    onclick: () => onOpen(cmp.id),
  }, [
    el('div', { class: 'card-id' }, [
      el('h3', { text: cmp.name }),
      el('p', { class: 'gene', text: `${cmp.chembl}${cmp.topicalApproved ? ' · 국소 의약품 승인' : ''}` }),
      el('div', { class: 'pills' }, [
        pill(CMP_CLASSES[cmp.cls].label, CMP_CLASSES[cmp.cls].token),
        pill(`${fx.mark} ${fx.short}`, fx.token, 'pill-strong'),
      ]),
    ]),
    el('div', { class: 'pills' }, [
      pill(`${DELIVERY[a.delivery.verdict].mark} 전달 ${DELIVERY[a.delivery.verdict].label}`, DELIVERY[a.delivery.verdict].token),
      pill(`${DOCKFIT[a.dockFit.verdict].mark} ${DOCKFIT[a.dockFit.verdict].label}`, DOCKFIT[a.dockFit.verdict].token),
    ]),
    propBars(cmp.props, flagged),
    a.clash.conflict
      ? el('p', { class: 'clash', text: '⚠ 축 전략과 ECM 전략이 이 성분에서 충돌한다' })
      : null,
  ]);
};

export const compoundBody = (cmp, nodes) => {
  const a = assess(cmp, nodes);
  const fx = AXIS_FX[a.axis];
  const byId = Object.fromEntries(nodes.map((n) => [n.id, n]));
  const d = DELIVERY[a.delivery.verdict];
  const f = DOCKFIT[a.dockFit.verdict];
  return [
    el('div', { class: `banner tok-${fx.token}` }, [
      el('div', {}, [
        el('strong', { text: `${fx.mark} 축 방향 효과 — ${fx.label}` }),
        el('p', { text: cmp.axisWhy }),
      ]),
    ]),
    a.clash.conflict ? el('p', { class: 'warnbox', role: 'note' }, [
      el('strong', { text: '전략 충돌 — ' }),
      `축을 끄는 작용(${[...a.clash.offNodes].join(', ') || '없음'})과 `
        + `ECM 을 직접 지키는 작용(${[...a.clash.ecmNodes].join(', ') || '없음'})을 함께 가진다. `
        + '두 전략 중 무엇을 택하느냐에 따라 이 성분은 후보가 되기도 하고 배제 대상이 되기도 한다.',
    ]) : null,
    section('국소 전달 적합성',
      flagRow(d.mark, d.token, d.label, null),
      a.delivery.fails.length
        ? el('ul', { class: 'pros' }, a.delivery.fails.map((x) =>
            el('li', { class: `tok-${x.hard ? 'rose' : 'amber'}` }, [
              el('span', { class: 'pros-m', text: x.hard ? '✕' : '△', 'aria-hidden': 'true' }),
              el('span', { text: `${x.label} ${x.val} — 기준 ${x.dir === 'max' ? '≤' : '≥'} ${x.limit}` }),
            ])))
        : el('p', { class: 'box-txt', text: '분자량·지용성·극성표면적·수소결합 주개가 모두 통상 투과 창 안에 있다.' }),
    ),
    section('도킹 대조로서의 적격성',
      flagRow(f.mark, f.token, f.label, null),
      a.dockFit.reasons.length
        ? el('ul', { class: 'pros' }, a.dockFit.reasons.map((r) =>
            el('li', { class: `tok-${r.hard ? 'rose' : 'amber'}` }, [
              el('span', { class: 'pros-m', text: r.hard ? '✕' : '△', 'aria-hidden': 'true' }),
              el('span', { text: r.txt }),
            ])))
        : el('p', { class: 'box-txt', text: '회전가능결합·분자량·리간드 효율이 모두 양성 대조로 쓰기에 무리 없다.' }),
    ),
    section('물성 (ChEMBL 계산값)', propBars(cmp.props, new Set(a.delivery.fails.map((x) => x.key)))),
    section('노드별 기지 활성',
      (cmp.acts || []).length
        ? el('ul', { class: 'ctrls' }, cmp.acts.map((act) => {
            const n = byId[act.node];
            return el('li', {}, [
              pill(n ? n.name : act.node, n ? DIRS[n.dir].token : 'mut', 'pill-ghost'),
              el('span', {
                text: act.nM
                  ? `${act.type} ${act.nM >= 1000 ? `${(act.nM / 1000).toFixed(1)} µM` : `${act.nM} nM`}`
                    + (act.pchembl ? ` · pChEMBL ${act.pchembl}` : '')
                    + (act.lle !== null && act.lle !== undefined ? ` · LLE ${act.lle}` : '')
                    + ` · 보고 ${act.refs}편`
                  : `정량값 미수록 · 보고 ${act.refs}편`,
              }),
            ]);
          }))
        : el('p', { class: 'box-txt', text: '이 도구의 8개 노드에 대한 보고된 활성이 없다.' }),
    ),
    section('해석', el('p', { text: cmp.note })),
    el('p', { class: 'warnbox', role: 'note' }, [
      el('strong', { text: '확인 필수 — ' }),
      '물성은 ChEMBL v34 의 계산값이고 활성은 수록된 보고값이다. 전달·대조 판정은 통상 경험칙을 '
        + '기계적으로 적용한 결과이므로, 전구체 전략이나 제형으로 규칙을 우회하는 사례(레티닐 팔미테이트)가 '
        + '있다. 판정을 그대로 믿지 말고 근거 항목을 직접 볼 것.',
    ]),
  ];
};
