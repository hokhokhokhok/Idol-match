const pptxgen = require('pptxgenjs');
const { applyTheme } = require(process.env.APPLY_THEME || './apply_theme.js');
const THEME = { name: 'SL Navy Red', headFontFace: 'Malgun Gothic', bodyFontFace: 'Malgun Gothic',
  colors: { dk1: '22252B', lt1: 'FFFFFF', dk2: '5A606B', lt2: 'F3F4F6', accent1: '1B2A47', accent2: 'C8102E', accent3: 'A9A39A', accent4: 'D5D8DE', accent5: '2F4D7E', accent6: 'E8E9EC', hlink: 'C8102E', folHlink: '5A606B' } };
const X = THEME.colors;
const pres = new pptxgen();
pres.layout = 'LAYOUT_WIDE';
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = 'Skin Longevity 해외 석학 공동연구 파트너 선정 검토';
const C = pres.SchemeColor;
const NAVY = C.accent1, RED = C.accent2, GRAY = C.accent3, LINE = C.accent4;
const M = 0.5, CW = 13.333 - 2 * M;
const FS = 10.5, TFS = 9;

pres.defineSlideMaster({ title: 'COVER', background: { color: NAVY },
  objects: [
    { rect: { x: 0, y: 0, w: 0.16, h: 7.5, fill: { color: RED }, line: { type: 'none' } } },
    { placeholder: { options: { name: 'title', type: 'title', x: 0.9, y: 2.05, w: 7.9, h: 1.6, fontSize: 32, bold: true, color: C.background1, align: 'left', valign: 'top', margin: 0 }, text: '' } },
  ] });
pres.defineSlideMaster({ title: 'BODY', background: { color: C.background1 },
  objects: [
    { rect: { x: 0, y: 0, w: 13.333, h: 0.06, fill: { color: RED }, line: { type: 'none' } } },
    { placeholder: { options: { name: 'eyebrow', type: 'body', x: M, y: 0.2, w: 8, h: 0.25, fontSize: 9, bold: true, color: RED, charSpacing: 1, margin: 0 }, text: '' } },
    { placeholder: { options: { name: 'title', type: 'title', x: M, y: 0.45, w: CW, h: 0.5, fontSize: 18, bold: true, color: C.text1, align: 'left', valign: 'middle', margin: 0 }, text: '' } },
    { line: { x: M, y: 7.05, w: CW, h: 0, line: { color: LINE, width: 0.75 } } },
    { text: { text: 'Skin Longevity 해외 석학 공동연구 파트너 선정 검토 | Confidential', options: { x: M, y: 7.1, w: 7, h: 0.25, fontSize: 8, color: C.text2, margin: 0 } } },
  ],
  slideNumber: { x: 12.33, y: 7.1, w: 0.5, h: 0.25, fontSize: 8, color: C.text2, align: 'right' } });

const shadow = () => ({ type: 'outer', color: '000000', opacity: 0.08, blur: 4, offset: 1.5, angle: 90 });
function T(s, text, o) { s.addText(text, Object.assign({ isTextBox: true, margin: 0, fontSize: FS, color: C.text1, valign: 'top', lineSpacingMultiple: 1.1 }, o)); }
function P(s, paras, o) {
  const runs = [];
  paras.forEach((p, i) => {
    const last = i === paras.length - 1, base = { paraSpaceAfter: o.gap ?? 5 };
    if (Array.isArray(p)) {
      runs.push({ text: p[0], options: Object.assign({ bold: true, color: o.lead || NAVY }, base) });
      runs.push({ text: ' ' + p[1], options: Object.assign({ breakLine: !last }, base) });
    } else runs.push({ text: p, options: Object.assign({ breakLine: !last }, base) });
  });
  T(s, runs, o);
}
function src(s, text) { T(s, '출처·주석: ' + text, { x: M, y: 6.74, w: CW, h: 0.28, fontSize: 7.5, color: C.text2, valign: 'bottom' }); }
function card(s, x, y, w, h, o = {}) { s.addShape(pres.shapes.RECTANGLE, { x, y, w, h, fill: { color: o.fill || C.background1 }, line: { color: o.line || LINE, width: o.lw || 0.75 }, shadow: o.noShadow ? undefined : shadow() }); }
function bar(s, text, x, y, w, kind = 'navy', h = 0.32, fs = 11) {
  s.addShape(pres.shapes.RECTANGLE, { x, y, w, h, fill: { color: kind === 'red' ? RED : NAVY }, line: { type: 'none' } });
  T(s, text, { x: x + 0.12, y, w: w - 0.24, h, fontSize: fs, bold: true, color: C.background1, valign: 'middle' });
}
function keyBox(s, label, text, x, y, w, h, fs = 10.5) {
  s.addShape(pres.shapes.RECTANGLE, { x, y, w, h, fill: { color: C.background1 }, line: { color: RED, width: 1.25 } });
  T(s, [{ text: label + '  |  ', options: { bold: true, color: RED } }, { text }], { x: x + 0.18, y, w: w - 0.36, h, fontSize: fs, valign: 'middle' });
}
function table(s, rows, o) {
  const fs = o.fs || TFS;
  const hdr = rows[0].map(c => ({ text: c, options: { bold: true, color: C.background1, fill: { color: NAVY }, fontSize: fs, align: 'center' } }));
  const body = rows.slice(1).map(r => r.map((c, ci) => {
    if (c && typeof c === 'object' && c.text !== undefined) return { text: c.text, options: Object.assign({ fontSize: fs, color: C.text1 }, c.options) };
    return { text: String(c), options: { fontSize: fs, color: C.text1, bold: o.boldCol === ci, align: (o.center || []).includes(ci) ? 'center' : 'left' } };
  }));
  s.addTable([hdr, ...body], Object.assign({ border: { type: 'solid', pt: 0.5, color: X.accent4 }, margin: [2, 4, 2, 4], valign: 'middle', fontFace: THEME.bodyFontFace, autoPage: false }, o.tbl));
}
function slide(section, eyebrow, title) { const s = pres.addSlide({ masterName: 'BODY', sectionTitle: section }); s.addText(eyebrow, { placeholder: 'eyebrow' }); s.addText(title, { placeholder: 'title' }); return s; }
const chartBase = () => ({ catAxisLabelColor: X.dk2, valAxisLabelColor: X.dk2, catAxisLabelFontFace: '+mn-lt', valAxisLabelFontFace: '+mn-lt', dataLabelFontFace: '+mn-lt', titleFontFace: '+mn-lt', legendFontFace: '+mn-lt',
  catAxisLabelFontSize: 8, valAxisLabelFontSize: 8, dataLabelFontSize: 8, dataLabelColor: X.dk1, catGridLine: { style: 'none' }, valGridLine: { style: 'none' }, valAxisHidden: true, showTitle: false, showLegend: false, showValue: true, catAxisLineColor: X.accent4 });
// 강조할 막대만 빨강, 나머지 회색
const hbar = (s, labels, values, hi, pos) => s.addChart(pres.charts.BAR, [{ name: 'n', labels, values }],
  Object.assign(chartBase(), pos, { barDir: 'bar', catAxisOrientation: 'maxMin', chartColors: labels.map((l, i) => hi.includes(i) ? X.accent2 : X.accent3), dataLabelPosition: 'outEnd', barGapWidthPct: 35 }));
// 참고 이미지식 차트 카드: 회색 배경 + 번호 제목
function chartCard(s, num, title, subtitle, x, y, w, h) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.12, fill: { color: C.background2 }, line: { type: 'none' } });
  T(s, [{ text: num + ' ', options: { color: RED, bold: true } }, { text: title, options: { bold: true } }], { x: x + 0.2, y: y + 0.15, w: w - 0.4, h: 0.3, fontSize: 12 });
  T(s, subtitle, { x: x + 0.2, y: y + 0.45, w: w - 0.4, h: 0.22, fontSize: 8, color: C.text2 });
}
const B = (t, color) => ({ text: t, options: { bold: true, color: color || C.text1, align: 'center' } });
const pill = (t, kind) => ({ text: t, options: { bold: true, color: C.background1, fill: { color: kind === 'red' ? X.accent2 : kind === 'navy' ? X.accent1 : X.accent3 }, align: 'center' } });

/* ───────── 1. 표지 ───────── */
pres.addSection({ title: '개요' });
let s = pres.addSlide({ masterName: 'COVER', sectionTitle: '개요' });
s.addShape(pres.shapes.RECTANGLE, { x: 0.9, y: 1.35, w: 2.6, h: 0.38, fill: { color: RED }, line: { type: 'none' } });
T(s, 'PARTNER SELECTION REVIEW', { x: 0.9, y: 1.35, w: 2.6, h: 0.38, fontSize: 10, bold: true, color: C.background1, align: 'center', valign: 'middle' });
s.addText('Skin Longevity 분야\n해외 석학 공동연구 파트너 선정 검토', { placeholder: 'title' });
T(s, '후보 167명 데이터에 기반한 선정 기준 · 분석 결과 · 우선 협력 대상(안) · 실행 계획\n기존 거론 6인을 해외 교수 95명과 같은 기준으로 다시 평가하고, 당사 역량에 맞는 파트너 구성을 제안', { x: 0.9, y: 3.9, w: 7.9, h: 0.8, fontSize: 12, color: 'D6DAE3', lineSpacingMultiple: 1.3 });
s.addShape(pres.shapes.LINE, { x: 0.9, y: 5.3, w: 7.9, h: 0, line: { color: '5E6F91', width: 1 } });
T(s, 'Bio Science 연구팀  |  Global Open Innovation 검토 자료  |  2026.12', { x: 0.9, y: 5.45, w: 7.9, h: 0.3, fontSize: 10, color: 'AEB6C6' });
s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 9.4, y: 1.0, w: 3.4, h: 5.5, rectRadius: 0.12, fill: { color: '27406B' }, line: { type: 'none' } });
T(s, 'KEY FINDINGS', { x: 9.7, y: 1.3, w: 2.8, h: 0.3, fontSize: 11, bold: true, color: 'FF5A6E' });
[['01. 실현 가능성', '기존 6인 중 그대로 진행 가능한 후보는 1인'], ['02. 경쟁사 선점', 'Estée Lauder · L’Oréal이 이미 석학 확보'], ['03. 결론의 강건성', '가중치를 바꿔도 순위 상관 ρ = 0.91'], ['04. 제안', '역량 3축 우선 협력 대상 8인 + 보조 2인']].forEach((r, i) => {
  T(s, [{ text: r[0], options: { bold: true, color: C.background1, breakLine: true } }, { text: r[1], options: { color: 'C8CFDC' } }], { x: 9.7, y: 1.85 + i * 1.12, w: 2.85, h: 0.9, fontSize: 10.5, lineSpacingMultiple: 1.25 });
});

/* ───────── 2. 요약 ───────── */
s = slide('개요', 'EXECUTIVE SUMMARY', '기존 6인 중 그대로 진행 가능한 후보는 1인이며, 데이터로 재구성한 8인 안을 제안한다');
keyBox(s, 'KEY MESSAGE', '인지도로 고른 후보는 작고·경쟁사 선점·주제 불일치로 실현 가능성이 낮다. 해외 교수 95명을 같은 기준으로 다시 평가해 당사 역량(Wet·Data·임상)별로 협력 대상을 재구성한다.', M, 1.1, CW, 0.62);
const sumC = [
  ['01  기존 후보의 실현 가능성이 낮다', 'navy', '6인 중 Campisi는 2024년 1월 작고해 협력이 불가능하다. Rahman은 Estée Lauder, Maier는 L’Oréal과 Skin Longevity 공식 협력 관계여서 이해상충(COI) 등급이 ‘상’이다. Conboy는 해외 교수 94명 중 58위로 종합점수(50.6)가 중앙값(52.8)에 못 미친다.'],
  ['02  경쟁사는 이미 석학을 선점하고 있다', 'red', 'Estée Lauder는 2023년부터 Longevity Collective를 운영하며 Stanford 피부과 교수를 공식 전문가로 내세우고, L’Oréal은 2026년 NUS 의대와 스킨 롱지비티 공동연구소를 열었다. 선정이 늦어질수록 접근 가능한 후보는 줄어든다.'],
  ['03  결론은 가중치 선택에 크게 좌우되지 않는다', 'navy', 'PR 중심(현행)과 과학 중심 두 가중치로 비교한 순위의 스피어만 상관계수는 0.91이고, 상위 10명 중 7명이 같다. 다만 PR 점수에 기대던 후보는 크게 떨어졌다(Rahman 17위 → 59위).'],
  ['04  당사 역량별로 맞는 후보가 따로 있다', 'red', 'Skin longevity 영역 45명을 과학 중심으로 정렬하면 후성유전 시계(Horvath), 피부 오가노이드(Koehler·Abaci), 진피 노화(Quan), 모낭 줄기세포 노화(Nishimura), 임상(Avram·Chang)이 상위에 온다. 해외 교수 55명은 한국 공저 경로도 있다.'],
];
sumC.forEach((r, i) => {
  const x = M + (i % 2) * 6.22, y = 1.9 + Math.floor(i / 2) * 1.68, w = 6.11;
  card(s, x, y, w, 1.55); bar(s, r[0], x, y, w, r[1], 0.32, 10.5);
  T(s, r[2], { x: x + 0.15, y: y + 0.42, w: w - 0.3, h: 1.08, fontSize: 10 });
});
bar(s, '제안', M, 5.38, 1.3, 'navy', 1.2, 12); card(s, M + 1.3, 5.38, 4.8, 1.2, { noShadow: true });
T(s, 'Data(바이오마커) · Wet(기전·모델) · 임상(MD) 세 축으로 우선 협력 대상 8인과 보조 2인을 정하고, 6개월 단위 Go/No-go 기준에 따라 계약 수준을 단계적으로 높인다.', { x: M + 1.45, y: 5.38, w: 4.55, h: 1.2, fontSize: 10, valign: 'middle' });
bar(s, '요청', M + 6.22, 5.38, 1.3, 'red', 1.2, 12); card(s, M + 7.52, 5.38, 4.81, 1.2, { noShadow: true });
T(s, '① 평가 기준과 우선 협력 대상(안) 승인\n② 점수 검증(전문가 2인 교차 평가)과 COI 미조사 44명 확인\n③ P0~P1 단계(6개월) 착수', { x: M + 7.67, y: 5.38, w: 4.56, h: 1.2, fontSize: 10, valign: 'middle', lineSpacingMultiple: 1.3 });

/* ───────── 3. 기존 6인 ───────── */
pres.addSection({ title: '배경' });
s = slide('배경', '01. CURRENT CANDIDATES', '현재 거론된 6인은 인지도로 선정되어, 협력 가능성과 주제 적합도가 확인되지 않은 상태다');
T(s, '6인은 노화 생물학 분야에서 인지도가 높다는 공통점이 있으나, 선정 당시 생존 여부, 경쟁사와의 이해관계, 당사 연구 주제(피부 노화)와의 직접 관련성은 체계적으로 점검하지 않았다. 아래는 같은 6인을 다른 해외 교수들과 동일한 기준으로 다시 평가한 결과다(순위는 작고자 제외 94명 중).', { x: M, y: 1.08, w: CW, h: 0.5, fontSize: 10, color: C.text2 });
table(s, [
  ['후보', '소속 · 학위', '현행', '과학 중심', 'COI', '판정', '확인된 사항'],
  ['Irina Conboy', 'UC Berkeley · PhD', '58', '63', '하', pill('보조'), '혈장 희석 등 전신 노화 인자 연구로 인지도가 높다. 피부를 직접 다룬 연구와 PR 활용도가 낮아 종합점수는 하위권이다. 반면 고려대 전옥희 교수와 3편을 공저해 접근 경로는 가장 구체적이다.'],
  ['David Sinclair', 'Harvard · PhD', '3', '9', '하', pill('유지', 'navy'), '두 가중치 모두 상위권이며, 가중치를 ±10% 흔들어도 200회 중 200회 상위 10위에 남는다. 다만 일부 주장에 대한 학계 비판이 있어 평판 리스크와 창업기업(Life Biosciences 등) 이해관계를 확인해야 한다.'],
  ['Judith Campisi', 'Buck Institute · PhD', '–', '–', '–', pill('제외', 'red'), '2024년 1월 작고. 협력 대상이 될 수 없어 평가에서 제외했다. 세포 노화(SASP) 연구의 계보는 전옥희 교수 등 공저자를 통해 이어진다.'],
  ['Thomas Rando', 'UCLA · MD·PhD', '26', '27', '하', pill('보조'), '근육 줄기세포 노화와 이종 개체 결합 연구의 권위자다. 피부를 직접 다룬 연구는 적다. 고려대 소속 공저자(Soochi Kim, 5편)가 있어 접근성은 좋다.'],
  ['Zakia Rahman', 'Stanford · MD', '17', '59', B('상', X.accent2), pill('제외', 'red'), 'Estée Lauder Longevity Collective 창립 멤버(2023~)이자 같은 브랜드 캠페인의 공식 전문가다. 순위의 상당 부분이 스피커·PR 점수에서 나와, 과학 중심 가중치에서는 59위로 떨어진다.'],
  ['Andrea Maier', 'NUS · MD·PhD', '44', '65', B('상', X.accent2), pill('제외', 'red'), 'L’Oréal–NUS 의대 스킨 롱지비티 공동연구소(2026~)에 참여한다. 연구의 중심이 노인의학과 혈액 기반 노화 지표에 있어 피부 적합도도 높지 않다.'],
], { tbl: { x: M, y: 1.65, w: CW, colW: [1.3, 1.55, 0.55, 0.75, 0.45, 0.6, 7.13] }, fs: 9, boldCol: 0, center: [2, 3, 4] });
card(s, M, 4.7, 6.11, 1.65); bar(s, '해석', M, 4.7, 6.11, 'navy');
T(s, '그대로 진행 가능한 후보는 Sinclair 1인이다. Conboy와 Rando는 종합점수는 중위권 이하이지만 국내 연구자를 통한 접근 경로가 분명해 보조 후보로 둘 근거가 있다. Campisi, Rahman, Maier 3인은 우선순위에서 제외하는 것이 타당하다.', { x: M + 0.15, y: 5.12, w: 5.81, h: 1.15, fontSize: 10 });
card(s, M + 6.22, 4.7, 6.11, 1.65); bar(s, '시사점', M + 6.22, 4.7, 6.11, 'red');
T(s, 'Rahman과 Maier의 사례는 경쟁사가 이미 Skin Longevity 석학을 브랜드 파트너로 확보하고 있음을 보여 준다. 인지도만으로 고르면 이미 선점된 인물을 고를 가능성이 높으므로, COI 확인을 선정의 첫 단계로 두어야 한다.', { x: M + 6.37, y: 5.12, w: 5.81, h: 1.15, fontSize: 10 });
src(s, '파트너 탐색 도구(2026-12f) 해외 교수 95명. COI 근거: esteelauder.com Skin Longevity 페이지, L’Oréal 싱가포르 보도자료(2026). 모든 점수는 공개 자료 기반 AI 초안.');

/* ───────── 4. 방법 ───────── */
pres.addSection({ title: '방법·결과' });
s = slide('방법·결과', '02. METHODOLOGY', '10개 기준을 가중 평균해 100점으로 환산했고, 두 가지 가중치를 병행해 결론의 민감도를 확인했다');
table(s, [
  ['기준', '축', '현행 (PR)', '과학 중심', '근거 자료', '확보'],
  ['c1 아젠다 키워드 일치', '적합도', '10', '20', '연구 키워드, 대표 논문', '95'],
  ['c2 연구 수준', '적합도', '10', '15', '주요 논문·학술지 (h-index 미반영)', '95'],
  ['c3 모델·플랫폼 보완성', '적합도', '8', '15', '보유 모델·기술', '95'],
  ['c4 산업체 협업 이력', '협업', '6', '5', '논문 COI 공시', '33'],
  ['c5 경쟁사 종속 리스크', '협업', '14', '14', 'COI 등급 (상 2 · 중 3 · 하 4점)', '51'],
  ['c6 접근성', '협업', '7', '8', '국가, 한국 소속 공저', '95'],
  ['c7 제품화 거리 (TRL)', '사업성', '5', '8', '연구 단계', '95'],
  ['c8 학계 영향력', '영향력', '12', '8', '편집장, 학회장, 좌장', '95'],
  ['c9 대중 영향력', '영향력', '8', '2', '연사, 미디어', '95'],
  ['c10 스피커·PR 활용도', '영향력', '20', '5', '미디어·뷰티 업계 활동', '95'],
  [{ text: '합계 (적합도 / 영향력)', options: { bold: true, fill: { color: X.lt2 } } }, { text: '', options: { fill: { color: X.lt2 } } }, { text: '28 / 40', options: { bold: true, align: 'center', fill: { color: X.lt2 } } }, { text: '50 / 15', options: { bold: true, align: 'center', color: X.accent2, fill: { color: X.lt2 } } }, { text: '', options: { fill: { color: X.lt2 } } }, { text: '', options: { fill: { color: X.lt2 } } }],
], { tbl: { x: M, y: 1.15, w: 6.9, colW: [1.85, 0.65, 0.8, 0.85, 2.15, 0.6], rowH: 0.3 }, center: [1, 2, 3, 5] });
const meth = [
  ['01', '점수 산식', '각 기준을 1~5점으로 매긴 뒤 가중치를 곱해 합산하고, 만점(5점 × 가중치 합) 대비 비율을 100점으로 환산했다. 자료가 없는 기준은 분모에서 빼 결측이 감점으로 작용하지 않게 했다.'],
  ['02', '두 가중치를 쓴 이유', '현행은 영향력 축(c8~c10)에 40%를 배정해 PR을 중시한다. 과학 중심은 적합도 축(c1~c3)을 28%에서 50%로 올리고 영향력을 15%로 낮췄다. 한쪽에서만 성립하는 결론은 판단 근거로 약하다고 보았다.'],
  ['03', '제외 기준', '경쟁사 종속 리스크(c5)가 1점 이하이거나 작고한 경우 순위에서 제외했다.'],
  ['04', '안정성 지표', '가중치를 각각 ±10% 무작위로 흔든 200회 계산에서 상위 10위에 남은 비율을 ‘상위 10 유지율’로 표시했다.'],
];
let yy = 1.15;
meth.forEach((r, i) => {
  const h = [1.12, 1.12, 0.72, 0.85][i];
  card(s, 7.65, yy, 5.18, h);
  T(s, r[0], { x: 7.8, y: yy + 0.12, w: 0.45, h: 0.3, fontSize: 14, bold: true, color: RED });
  T(s, [{ text: r[1], options: { bold: true, breakLine: true } }, { text: r[2], options: { fontSize: 9.5 } }], { x: 8.3, y: yy + 0.12, w: 4.4, h: h - 0.2, fontSize: 10.5 });
  yy += h + 0.12;
});
keyBox(s, '검증 상태', '현재 점수 1,452개(167명 × 해당 기준)는 모두 공개 자료 기반 AI 초안이며 사람이 검증한 점수는 0개다. 본 결과는 순위 확정이 아니라 검증 대상을 좁히는 용도로 쓴다.', M, 5.95, CW, 0.62, 10);
src(s, 'c4·c5는 COI 공시가 확인된 후보만 채점(결측은 분모 제외). 인용지수·h-index는 서지 DB(OpenAlex) 접속 제한으로 미반영, 사내 구독 DB로 보완 예정.');

/* ───────── 5. 모집단·연구 지형 ───────── */
s = slide('방법·결과', '03. CANDIDATE LANDSCAPE', '후보군은 미국(67%)·PhD(47%) 중심이며, 노화 연구는 피부·세포 노화와 후성유전에 집중된다');
chartCard(s, '01', '국가별 분포', '해외 교수 n=95', M, 1.1, 3.95, 3.15);
hbar(s, ['미국', '중국', '일본', '영국', '독일', '프랑스', '캐나다', '싱가포르', '기타 3개국'], [64, 10, 8, 2, 2, 2, 2, 2, 3], [0], { x: M + 0.1, y: 1.75, w: 3.75, h: 2.45 });
chartCard(s, '02', '학위 구성', '해외 교수 n=95', 4.6, 1.1, 3.0, 3.15);
s.addChart(pres.charts.BAR, [{ name: 'n', labels: ['PhD', 'MD·PhD', 'MD', '추정'], values: [45, 29, 15, 6] }],
  Object.assign(chartBase(), { x: 4.7, y: 1.75, w: 2.8, h: 2.45, barDir: 'col', chartColors: [X.accent1, X.accent2, X.accent3, X.accent3], dataLabelPosition: 'outEnd', barGapWidthPct: 45 }));
chartCard(s, '03', '노화 기전 분류', '대표 연구의 hallmarks of aging 태그 n=52건', 7.75, 1.1, 5.08, 3.15);
hbar(s, ['피부 노화', '세포 노화', '후성유전 변화', '세포 간 신호 변화', '미토콘드리아·대사', '줄기세포 고갈·노화', '영양 감지 이상', '만성 염증', '기타 3개'], [12, 8, 7, 6, 5, 5, 4, 2, 3], [0, 1, 2], { x: 7.85, y: 1.75, w: 4.88, h: 2.45 });
card(s, M, 4.4, 6.11, 2.25); bar(s, '모집단: 미국 편중, MD·PhD 29명', M, 4.4, 6.11, 'navy');
P(s, [
  '후보 DB는 실존 연구자와 기관 167건(해외 교수 95, 국내 교수 32, 스타트업 28, 글로벌 OI 12)이다. 해외 교수 중 학계 최상위권 기관(tier 1) 소속 35명, 차상위권(tier 2) 30명이며, 학회 직책·편집위원 등 영향력 근거를 수집한 인원은 45명이다.',
  '미국 편중은 피부·노화 연구의 실제 분포를 반영한다. 임상을 겸하는 MD·PhD가 29명이어서 기전 연구와 임상 해석을 한 사람에게서 얻을 수 있는 후보군이 적지 않다. 시차·출장 부담을 고려하면 일본(8)·싱가포르(2) 후보는 보조적으로 검토할 만하다.',
], { x: M + 0.15, y: 4.82, w: 5.81, h: 1.8, fontSize: 9.5, gap: 5 });
card(s, M + 6.22, 4.4, 6.11, 2.25); bar(s, '연구 지형: Wet 축은 두텁고, 후성유전은 전략적', M + 6.22, 4.4, 6.11, 'red');
P(s, [
  '대표 연구에서 분자·기전 151건을 추출했고 52건이 노화 기전에 해당했다. 당사 Wet lab이 다루는 섬유아세포 노화, SASP, 진피 기질 변화와 바로 연결되는 범주(피부 노화, 세포 노화, 세포 간 신호 변화)가 26건으로 가장 두터워 Wet 축 파트너는 선택지가 충분하다.',
  '후성유전 변화는 7건뿐이지만 Data 역량과 결합해 ‘피부의 생물학적 나이’라는 정량 지표를 만들 수 있는 거의 유일한 범주다. 효능을 숫자로 제시해야 하는 당사 입장에서 가치는 건수보다 크다(건수가 작아 비율은 참고 수준).',
], { x: M + 6.37, y: 4.82, w: 5.81, h: 1.8, fontSize: 9.5, gap: 5 });
src(s, '기타 3개국: 스페인·벨기에·스위스. 학위 추정 6명은 직함으로 추정. 기전 ‘기타 3개’: 자가포식 저하·단백질 항상성 상실·노화 모낭 회복 각 1건.');

/* ───────── 6. 순위·민감도 ───────── */
s = slide('방법·결과', '04. RANKING & SENSITIVITY', '상위권은 가중치를 바꿔도 안정적이며(ρ=0.91), 큰 변동은 특정 점수에 치우친 후보에 국한된다');
bar(s, '현행 가중치 상위 10명 (해외 교수 94명)', M, 1.1, 6.55, 'navy');
table(s, [
  ['순위', '이름', '학위', '주요 분야', '점수', '유지율', 'COI'],
  ['1', 'Mathew Avram', 'MD', '레이저·미용 시술, 체형 교정', '81.7', '100%', '하'],
  ['2', 'Steve Horvath', 'PhD', '후성유전 시계, 생물학적 나이', '81.0', '100%', '하'],
  ['3', 'David Sinclair', 'PhD', '노화 정보 이론, 후성유전 재프로그래밍', '80.2', '100%', '하'],
  ['4', 'Emma Guttman-Yassky', 'MD·PhD', '아토피 피부염, 피부 장벽', '79.2', '100%', B('상', X.accent2)],
  ['5', 'Zoe Draelos', 'MD', '화장품 효능 임상시험', '74.4', '100%', '중'],
  ['6', 'Ya-Chieh Hsu', 'PhD', '스트레스·교감신경과 모낭 줄기세포', '73.6', '100%', '하'],
  ['7', 'Brett King', 'MD·PhD', '원형탈모, JAK 억제제', '70.2', '100%', '하'],
  ['8', 'Angela Christiano', 'PhD', '원형탈모 유전학, 모유두 3D 배양', '69.4', '100%', '하'],
  ['9', 'Luis Garza', 'MD·PhD', '섬유아세포의 피부 정체성, 모낭 재생', '68.3', '95%', '하'],
  ['10', 'George Cotsarelis', 'MD', '모낭 줄기세포, 남성형 탈모', '67.8', B('5%', X.accent2), '하'],
], { tbl: { x: M, y: 1.47, w: 6.55, colW: [0.42, 1.6, 0.65, 2.48, 0.45, 0.55, 0.4], rowH: 0.24 }, center: [0, 4, 5, 6] });
P(s, [
  ['분포.', '94명의 점수는 최저 39.5, 1사분위 48.2, 중앙값 52.8, 3사분위 61.4, 상위 10% 경계 67.8, 최고 81.7이다. 1~8위는 200회 모두 상위 10위를 유지했고, Cotsarelis(5%)는 11위 이하와 점수 차가 거의 없는 경계 사례다.'],
  ['한계.', '점수가 높다고 Skin Longevity 적합도가 높은 것은 아니다. Avram(시술), Guttman-Yassky(아토피), King·Christiano(원형탈모)는 영향력·연구 수준 점수로 상위에 올랐지만 노화 연구와의 거리는 멀다. 그래서 다음 장에서 영역 필터를 적용했다.'],
], { x: M, y: 4.3, w: 6.55, h: 2.3, fontSize: 10, gap: 6 });
bar(s, '가중치 변경 시 20계단 이상 이동한 후보', 7.28, 1.1, 5.55, 'red');
const dn = t => B(t, X.accent2), up = t => B(t, X.accent1);
table(s, [
  ['후보', '분야', '현행', '과학', '이동'],
  ['Zakia Rahman', '레이저·미용 (Estée Lauder 협력)', '17', '59', dn('▼42')],
  ['Masayuki Amagai', '피부 장벽, 자가면역 수포증', '47', '74', dn('▼27')],
  ['Kenji Kabashima', '아토피 면역 (IL-31)', '61', '86', dn('▼25')],
  ['Brian S. Kim', '가려움 신경면역', '40', '61', dn('▼21')],
  ['Andrea Maier', '노인의학 (L’Oréal–NUS 협력)', '44', '65', dn('▼21')],
  ['David E. Fisher', '멜라닌세포·자외선 색소', '11', '31', dn('▼20')],
  ['Junji Fukuda', '모낭 오가노이드 대량 생산', '30', '4', up('▲26')],
  ['Youqing Shen', '피부 투과성 고분자 경피 전달', '76', '44', up('▲32')],
], { tbl: { x: 7.28, y: 1.47, w: 5.55, colW: [1.35, 2.55, 0.5, 0.5, 0.65], rowH: 0.26 }, center: [2, 3] });
P(s, [
  ['전체 경향.', '두 순위의 스피어만 상관계수는 0.91, 상위 10명 중 7명이 공통이다. 대부분 후보의 상대적 위치는 가중치를 바꿔도 크게 변하지 않으므로 가중치 논쟁에 많은 시간을 쓸 필요는 없다.'],
  ['움직인 후보.', '하락한 쪽은 스피커·PR과 대중 영향력 비중이 큰 후보(Rahman, Maier, Fisher)와 염증성 질환 중심 후보, 상승한 쪽은 플랫폼 보완성은 높지만 영향력 점수가 낮은 공학 연구자(Fukuda, Shen)다.'],
], { x: 7.28, y: 4.0, w: 5.55, h: 1.75, fontSize: 10, gap: 6 });
keyBox(s, 'KEY', '강건한 상위권은 바로 검증으로 넘기고, 가중치에 따라 갈리는 후보는 협력 목적(PR인가, 기술인가)을 먼저 정한 뒤 판단한다.', 7.28, 5.85, 5.55, 0.72, 9.5);
src(s, '과학 중심 가중치: c1 20, c2 15, c3 15, c4 5, c5 14, c6 8, c7 8, c8 8, c9 2, c10 5. 유지율: 가중치 ±10% 무작위 변동 200회 중 상위 10위 잔류 비율.');

/* ───────── 7. Skin longevity top 15 ───────── */
s = slide('방법·결과', '05. SKIN LONGEVITY SHORTLIST', 'Skin longevity 영역 45명을 과학 중심으로 정렬하면, 당사 세 역량별 후보가 고르게 나타난다');
const cap = t => pill(t, t === '임상' ? 'red' : t === 'Data' ? 'navy' : null);
table(s, [
  ['순위', '이름', '학위', '역량', '대표 근거', '현행', 'COI', '한국 공저'],
  ['1', 'Steve Horvath', 'PhD', cap('Data'), '피부·혈액 DNA 메틸화 시계 개발 (Aging 2018)', '2', '하', '–'],
  ['2', 'Mathew Avram', 'MD', cap('임상'), '레이저·에너지 기반 미용 시술 임상', '1', '하', '–'],
  ['3', 'David Sinclair', 'PhD', cap('Data'), '후성유전 정보 상실 가설, OSK 부분 재프로그래밍', '3', '하', '3편'],
  ['4', 'Karl Koehler', 'PhD', cap('Wet'), '만능줄기세포 유래 모발 피부 오가노이드 (Nature 2020)', '14', '미조사', '–'],
  ['5', 'Luis Garza', 'MD·PhD', cap('Wet'), '섬유아세포가 피부 부위 정체성을 결정하는 기전', '5', '하', '6편'],
  ['6', 'Zoe Draelos', 'MD', cap('임상'), '화장품 효능 임상시험 다수 수행', '4', '중', '2편'],
  ['7', 'Paul Khavari', 'MD·PhD', cap('Wet'), '표피 분화 조절 기전 (NEDD8·SUMO2)', '8', '하', '1편'],
  ['8', 'Taihao Quan', 'MD·PhD', cap('Wet'), '진피 노화와 CCN1·YAP/TAZ (2023)', '13', '하', '6편'],
  ['9', 'Dieter Manstein', 'MD·PhD', cap('임상'), '냉각·레이저 시술 개발 (MGH)', '9', '중', '1편'],
  ['10', 'R. Rox Anderson', 'MD', cap('임상'), '광의학, 선택적 광열분해', '10', '하', '–'],
  ['11', 'Anne Lynn Chang', 'MD', cap('임상'), 'Stanford Skin Longevity 프로그램, 피부 노화 GWAS', '6', '중', '–'],
  ['12', 'Hasan E. Abaci', 'PhD', cap('Wet'), '줄기세포 유래 피부 오가노이드, 혈관화 피부 칩 (2024)', '12', '하', '2편'],
  ['13', 'Emi Nishimura', 'MD·PhD', cap('Wet'), 'COL17A1과 모낭 줄기세포 노화 (Science 2016)', '20', '미조사', '–'],
  ['14', 'Thomas Rando', 'MD·PhD', cap('Wet'), '줄기세포 노화, 이종 개체 결합 회춘', '11', '하', '7편'],
  ['15', 'Wolf Reik', 'MD', cap('Wet'), '일시 재프로그래밍(MPTR)으로 섬유아세포 회춘 (eLife 2022)', '15', '하', '–'],
], { tbl: { x: M, y: 1.12, w: 8.4, colW: [0.42, 1.5, 0.7, 0.55, 3.63, 0.45, 0.6, 0.55], rowH: 0.3 }, center: [0, 5, 6, 7] });
[['Wet 축 · 기전과 모델', null, '8명으로 가장 많고 노화 모델(오가노이드)과 노화 기전(진피, 모낭 줄기세포)으로 나뉜다. 당사 3D 피부모델과 결합하기 쉬운 쪽은 Koehler·Abaci, 학술 권위를 더하는 쪽은 Quan·Nishimura다.'],
 ['Data 축 · 바이오마커', 'navy', 'Horvath가 사실상 유일한 1순위다. 피부 조직에서 검증된 메틸화 시계를 이미 보유해 당사 임상 시료에 곧바로 적용할 수 있다.'],
 ['임상 축 · 인체 검증', 'red', '레이저·시술 전문가가 다수이고, 노화를 직접 연구하는 임상의는 Chang뿐인데 COI가 ‘중’이다. 임상 파트너 선정에는 COI 확인이 선행되어야 한다.']].forEach((r, i) => {
  const y = 1.12 + i * 1.62;
  card(s, 9.12, y, 3.71, 1.5);
  s.addShape(pres.shapes.RECTANGLE, { x: 9.12, y, w: 3.71, h: 0.32, fill: { color: r[1] === 'navy' ? X.accent1 : r[1] === 'red' ? X.accent2 : X.accent3 }, line: { type: 'none' } });
  T(s, r[0], { x: 9.24, y, w: 3.5, h: 0.32, fontSize: 10.5, bold: true, color: C.background1, valign: 'middle' });
  T(s, r[2], { x: 9.24, y: y + 0.4, w: 3.47, h: 1.05, fontSize: 9.5 });
});
T(s, '‘현행’은 같은 45명 안에서 PR 중심 가중치로 매긴 순위. 두 순위 차이가 작을수록 가중치와 무관하게 상위인 후보다.', { x: 9.12, y: 6.0, w: 3.71, h: 0.55, fontSize: 8.5, color: C.text2 });
src(s, 'PMID: Horvath 30048243, Koehler 32494013, Quan 37245186, Abaci 38452278, Nishimura 26912707, Reik 35390271. 역량 분류는 연구 키워드 기반 추정. Skin longevity 영역 = skin 영역 태그 보유 해외 교수.');

/* ───────── 8. 접근성·COI ───────── */
s = slide('방법·결과', '06. ACCESS & CONFLICT OF INTEREST', '해외 교수 55명은 한국 공저 경로가 있고, 경쟁사 COI는 MD 트랙에 몰려 있다(44명 미조사)');
bar(s, '접근 경로: 한국 소속 공저 논문 수', M, 1.1, 6.11, 'navy');
hbar(s, ['Plikus', 'Fukuda', 'Guttman-Yassky', 'Kabashima', 'Fuchs', 'Paller', 'Cotsarelis', 'Harris', 'Rando', 'Garza', 'Quan', 'Conboy'], [16, 14, 11, 10, 8, 8, 7, 7, 7, 6, 6, 4], [8, 9, 10, 11], { x: M, y: 1.47, w: 6.11, h: 2.45 });
T(s, '빨간 막대 = 우선·보조 협력 대상', { x: M + 3.6, y: 3.65, w: 2.5, h: 0.22, fontSize: 8, color: RED, align: 'right' });
P(s, [
  ['산출.', '해외 교수 약 90명의 논문 저자 소속을 확인해 한국 기관 공저 논문을 집계했다. 55명(58%)이 1편 이상, 36명이 ‘공동연구 뚜렷함’(같은 공저자와 2편 이상 또는 DB 내 국내 연구자와 연결)에 해당하고, DB의 국내 교수와 직접 공저한 해외 교수는 11명이다.'],
  ['가장 구체적인 경로.', '고려대 전옥희 교수는 Campisi와 Nature Medicine(2017)을 제1저자로 공저했고, Conboy와는 이종 혈액 교환 노화 유도(Nat Metab 2022), 노화 표현형 전파(Metabolism 2025)를 공저했다. 그 밖에 Rando–고려대 Soochi Kim(5편), Garza–동서대 Dongwon Kim(5편), Quan–미시간대 한국인 연구진·순천향대 경로가 있다.'],
  ['유의점.', '공저는 논문 소속 기준이라 현재의 친분을 보장하지 않는다. 실효성은 P0 단계 회신율로 검증한다.'],
], { x: M, y: 4.02, w: 6.11, h: 2.6, fontSize: 9.5, gap: 4 });
bar(s, '이해상충: 트랙별 COI 등급 (해외 교수 95명)', 6.72, 1.1, 6.11, 'red');
s.addChart(pres.charts.BAR, [
  { name: '상', labels: ['MD 트랙 (37)', 'PhD 트랙 (58)'], values: [7, 0] },
  { name: '중', labels: ['MD 트랙 (37)', 'PhD 트랙 (58)'], values: [7, 3] },
  { name: '하', labels: ['MD 트랙 (37)', 'PhD 트랙 (58)'], values: [14, 20] },
  { name: '미조사', labels: ['MD 트랙 (37)', 'PhD 트랙 (58)'], values: [9, 35] },
], Object.assign(chartBase(), { x: 6.72, y: 1.45, w: 6.11, h: 1.5, barDir: 'bar', barGrouping: 'stacked', catAxisOrientation: 'maxMin', chartColors: [X.accent2, 'E07A8A', X.accent1, X.accent4], dataLabelPosition: 'ctr', dataLabelColor: 'FFFFFF', showLegend: true, legendPos: 'r', legendFontSize: 8, barGapWidthPct: 45 }));
table(s, [
  ['기업', 'COI 공시 논문 (연구자: 편수)'],
  ['Galderma', 'Guttman-Yassky 55, Silverberg 41, B. Kim 16, Beck 15, Chang 3, Draelos 2'],
  ['P&G · Beiersdorf', 'Kabashima 20 · Draelos 4, Kaplan 1'],
  ['Estée Lauder · L’Oréal', 'Draelos 2(공시) / Rahman, Maier(공식 협력)'],
  ['기타', 'Pierre Fabre: Fisher 4 · Allergan Aesthetics: Chiu 4 · Shiseido: Manstein 2'],
], { tbl: { x: 6.72, y: 3.02, w: 6.11, colW: [1.55, 4.56], rowH: 0.23 }, fs: 8.5, boldCol: 0 });
P(s, [
  ['산출.', '논문의 이해상충 공시문에서 기업명을 추출했다(제약 99건, 뷰티 17건, 바이오텍 13건, 의료기기 1건). 경쟁 화장품사와 공식 협력 또는 뷰티 기업 공시 10편 이상은 ‘상’, 뷰티 기업 공시가 있으면 ‘중’, 조사했으나 문제가 없으면 ‘하’다.'],
  ['해석.', 'MD 트랙 37명 중 14명(38%)이 ‘상’ 또는 ‘중’이다. 피부과 임상의는 제약·더마코스메틱 기업의 임상시험과 자문에 참여하는 경우가 많다. PhD 트랙은 ‘상’이 없지만 35명(60%)이 미조사여서 ‘하’도 확정이 아니다. 우선 후보는 계약 전 최근 3년 공시와 본인 확인서로 COI를 확정한다.'],
], { x: 6.72, y: 4.32, w: 6.11, h: 2.3, fontSize: 9.5, gap: 4 });
src(s, '한국 공저: 논문 저자 소속 기반. 전옥희 공저 PMID 28436958, 35902645, 40189139. COI: 논문 공시 스캔 및 큐레이션 등급(Rahman·Maier). 트랙: 임상 활동 중심은 MD 트랙.');

/* ───────── 9. 숏리스트 ───────── */
pres.addSection({ title: '제안' });
s = slide('제안', '07. RECOMMENDED PARTNERS', '우선 협력 대상(안): 세 역량의 외부 보완 요소에 맞춰 축별 2~4명, 총 8명과 보조 2명');
const axCell = (name, need, fill) => ({ text: [{ text: name, options: { bold: true, color: 'FFFFFF', fontSize: 10, breakLine: true } }, { text: need, options: { color: 'E6E9EF', fontSize: 8 } }], options: { fill: { color: fill }, valign: 'middle' } });
const rows = [
  ['역량 축 · 외부 보완 요소', '후보', '선정 근거', '계약 전 확인 사항'],
  [axCell('Data · 바이오마커', '피부의 생물학적 나이를 정량하는 검증된 지표', X.accent1), 'Steve Horvath', '과학 중심 1위(현행 2위). 피부 조직에서 검증된 메틸화 시계를 보유해, 당사 임상 시료에 적용하면 효능을 ‘생물학적 나이 변화’로 제시할 수 있다.', '2026년 UCLA 복귀 이후 Altos Labs 겸직 여부, IP 귀속 조건'],
  [null, 'David Sinclair', '두 가중치 모두 상위 10위, 유지율 100%. 후성유전 재프로그래밍 관점에서 Horvath의 측정 지표에 기전 해석을 더한다.', '학계 비판에 따른 평판 리스크, 창업기업 이해관계'],
  [axCell('Wet · 기전과 모델', '노화를 재현하는 인체 유래 모델과 기전 해석의 학술 권위', X.accent5), 'Karl Koehler', '인간 만능줄기세포로 모발이 나는 피부 오가노이드를 처음 구현했다. 당사 3D 피부모델에 없는 노화 재현 모델을 제공할 수 있다.', 'COI 미조사, 모델 사용 라이선스'],
  [null, 'Taihao Quan', '2000년대 후반부터 진피 노화 기전(CCN1)을 연구했다. 노화 섬유아세포 평가 지표 설계에 직접 기여할 수 있다. 한국 공저 6편.', '연구교수 직위로 과제 수주 권한 확인'],
  [null, 'Emi Nishimura', 'COL17A1을 통한 모낭 줄기세포 노화 기전(Science 2016). 두피·모발 노화로 주제를 넓힐 때 핵심 후보다.', 'COI 미조사, 일본 기관 계약 절차'],
  [null, 'Luis Garza', 'MD·PhD로 기전 연구와 임상을 겸한다. Skin longevity 영역에서 두 가중치 모두 5위로 안정적이다. 한국 공저 6편.', '국내 경쟁사와의 기존 협력 여부'],
  [axCell('임상 · 인체 검증', '측정값을 노화 지표로 잇는 임상 해석과 학회 공신력', X.accent2), 'Mathew Avram', '현행 1위, 과학 중심 2위. MGH 레이저·미용 센터 책임자로 시술 병행 효능 시험 설계와 학회 발표에 강점이 있다.', '노화 연구 직접성은 낮음 → 역할을 임상 설계·발표로 한정'],
  [null, 'Anne Lynn Chang', 'Stanford Skin Longevity 프로그램 공동 창립 소장. 주제 일치도 최고점(5점).', 'COI 중(Galderma 공시 3편) → 협력 범위 확인'],
  [axCell('보조 · 접근 경로', '국내 연구자를 통한 소개', X.accent3), 'Conboy · Rando', '종합점수는 중위권이나 국내 연구자(전옥희, Soochi Kim)를 통한 접근 경로가 분명하다. 혈액 유래 노화 인자 연구를 피부로 확장하는 탐색 과제에 적합하다.', '피부 적용 가능성에 대한 사전 논의'],
];
[[1, 2], [3, 4], [7, 2], [9, 1]].forEach(([r, n]) => rows[r][0].options.rowspan = n);
const tRows = rows.map((r, ri) => r.filter(c => c !== null).map((c, ci) => {
  if (ri === 0) return { text: c, options: { bold: true, fill: { color: X.accent1 }, fontSize: TFS, color: 'FFFFFF', align: 'center' } };
  if (c && typeof c === 'object') return c;
  return { text: c, options: { fontSize: TFS, color: X.dk1, bold: typeof r[1] === 'string' && c === r[1] && false } };
}));
tRows.forEach((r, ri) => { if (ri) r.forEach(c => { if (/^(Steve|David|Karl|Taihao|Emi|Luis|Mathew|Anne|Conboy)/.test(typeof c.text === 'string' ? c.text : '')) c.options.bold = true; }); });
s.addTable(tRows, { x: M, y: 1.12, w: CW, colW: [2.45, 1.45, 5.3, 3.13], border: { type: 'solid', pt: 0.5, color: X.accent4 }, margin: [2, 5, 2, 5], valign: 'middle', fontFace: THEME.bodyFontFace, autoPage: false });
const fx = [['Wet · 발견', '기전 표지', X.accent5], ['Data · 정량', '생물학적 나이', X.accent1], ['임상 · 검증', '인체 측정 지표', X.accent2]];
fx.forEach((f, i) => {
  const x = M + i * 2.75;
  s.addShape(pres.shapes.RECTANGLE, { x, y: 5.0, w: 2.35, h: 0.72, fill: { color: f[2] }, line: { type: 'none' } });
  T(s, [{ text: f[0], options: { bold: true, breakLine: true } }, { text: f[1], options: { fontSize: 8.5, color: 'E6E9EF' } }], { x, y: 5.0, w: 2.35, h: 0.72, fontSize: 11, color: 'FFFFFF', align: 'center', valign: 'middle' });
  T(s, i < 2 ? '+' : '=', { x: x + 2.35, y: 5.0, w: 0.4, h: 0.72, fontSize: 20, bold: true, color: RED, align: 'center', valign: 'middle' });
});
s.addShape(pres.shapes.RECTANGLE, { x: M + 8.25, y: 5.0, w: 4.08, h: 0.72, fill: { color: 'FFFFFF' }, line: { color: X.accent1, width: 1.25 } });
T(s, [{ text: '하나의 근거 사슬', options: { bold: true, breakLine: true } }, { text: '한 명이 세 역량을 모두 채우기 어려워 축별로 후보를 둔다', options: { fontSize: 8.5, color: X.dk2 } }], { x: M + 8.25, y: 5.0, w: 4.08, h: 0.72, fontSize: 11, color: X.accent1, align: 'center', valign: 'middle' });
T(s, [{ text: '대체 후보: ', options: { bold: true, color: RED } }, { text: 'Abaci(피부 오가노이드·칩), Reik(일시 재프로그래밍), Khavari(표피 분화), Fukuda(모낭 오가노이드 대량 생산), Draelos(효능 임상, COI 중). 우선 후보의 검증 결과에 따라 교체한다.' }], { x: M, y: 5.9, w: CW, h: 0.4, fontSize: 9.5 });
src(s, '순위는 Skin longevity 영역 기준. 확인 사항 중 소속·겸직·평판 관련 내용은 공개 보도 기반이며 사실 확인 필요. 당사 보유 역량 기술은 팀 내부 확인 후 보완.');

/* ───────── 10. 연구 설계 + 단계 ───────── */
s = slide('제안', '08. RESEARCH DESIGN & ROADMAP', '협력 유형별로 측정 지표를 미리 합의하고, 36개월을 5단계로 나눠 단계마다 진행 기준을 둔다');
table(s, [
  ['', '① 기전 규명 (Wet × PhD)', '② 노화 바이오마커 (Data × PhD)', '③ 임상 검증 (임상 × MD)'],
  [B('연구 질문'), '노화 섬유아세포·피부 오가노이드에서 후보 소재가 노화 표지를 되돌리는가', '피부 조직 또는 비침습 시료로 생물학적 나이를 추정하고 처치 전후 변화를 검출할 수 있는가', '①·②에서 확인한 효과가 인체 측정 지표에서 재현되는가'],
  [B('역할 (당사 / 파트너)'), '소재 스크리닝, 2D·3D 효능 평가 / 오가노이드·ex vivo 모델, 기전 해석', '임상 시료 수집, 데이터 처리 / 메틸화 시계 설계·피부 특이 보정', '기기 측정, 시험 운영 / 프로토콜 설계, 임상 해석·학회 발표'],
  [B('측정 지표'), 'SA-β-gal, p16INK4a·p21, SASP(IL-6, IL-8, MMP-1), 콜라겐 I·III, COL17A1', '추정 나이와 실제 나이의 상관·평균 절대 오차, 처치 전후 추정 나이 변화', '주름 깊이(3D 이미징), 탄력(R2), 경피수분손실, 멜라닌·홍반 지수, ②의 생물학적 나이'],
  [B('산출물 · 기간'), '공동 논문, 모델 도입 · 12~18개월', '피부 노화 지표, 공동 특허 · 18~24개월', '임상 논문·학회 발표, 효능 근거 · 약 12개월'],
], { tbl: { x: M, y: 1.12, w: CW, colW: [1.5, 3.58, 3.58, 3.67] } });
const ph = [
  ['PHASE 0 | 0~3개월', '전략적 접근', '점수 교차 검증, COI 확정, 국내 공저자를 통한 소개 요청, 첫 연락', '계약 없음', '우선 후보 8명 중 4명 이상 회신·미팅 확정'],
  ['PHASE 1 | 3~6개월', '관계 형성', '세미나 초청, 연구 미팅, 공동 주제와 측정 지표 합의', 'NDA', '2명 이상과 공동 주제·지표를 문서로 합의'],
  ['PHASE 2 | 6~12개월', '협력 심화', '소규모 탐색 과제(파일럿), 자문위원 위촉', '연구 기부금 · 자문', '파일럿에서 사전에 정한 지표가 재현됨'],
  ['PHASE 3 | 12~30개월', '본격 연구', '공동 연구 본계약, 임상 시험 착수', 'SRA · CTA', '중간 평가에서 논문 1편 투고 또는 특허 1건 출원'],
  ['PHASE 4 | 30~36개월', '성과 확산', '공동 논문, 학회 공동 발표, 효능 근거의 제품 적용', '후속 계약 검토', '목표: 공동 논문 2편, 학회 발표 2회, 특허 1건'],
];
const pw = (CW - 4 * 0.12) / 5;
ph.forEach((p, i) => {
  const x = M + i * (pw + 0.12), y = 3.4, red = i % 2 === 0 && i !== 0 || i === 4;
  const fill = (i === 2 || i === 4) ? X.accent2 : X.accent1;
  card(s, x, y, pw, 2.9);
  s.addShape(pres.shapes.RECTANGLE, { x, y, w: pw, h: 0.72, fill: { color: fill }, line: { type: 'none' } });
  T(s, [{ text: p[0], options: { fontSize: 8, color: 'E6E9EF', breakLine: true } }, { text: p[1], options: { fontSize: 13, bold: true } }], { x, y, w: pw, h: 0.72, color: 'FFFFFF', align: 'center', valign: 'middle' });
  T(s, [{ text: '주요 활동', options: { bold: true, breakLine: true, color: X.accent1 } }, { text: p[2], options: { breakLine: true } }, { text: ' ', options: { breakLine: true, fontSize: 4 } }, { text: '계약 형태  ', options: { bold: true, color: X.accent1 } }, { text: p[3] }], { x: x + 0.12, y: y + 0.82, w: pw - 0.24, h: 1.2, fontSize: 9 });
  s.addShape(pres.shapes.RECTANGLE, { x: x + 0.1, y: y + 2.05, w: pw - 0.2, h: 0.75, fill: { color: X.lt2 }, line: { color: X.accent4, width: 0.5 } });
  T(s, [{ text: 'Go 기준', options: { bold: true, color: RED, breakLine: true } }, { text: p[4] }], { x: x + 0.18, y: y + 2.05, w: pw - 0.36, h: 0.75, fontSize: 8.5, valign: 'middle', align: 'center' });
});
src(s, '측정 지표는 통용 노화 지표 중 당사 측정 체계로 수행 가능한 항목의 예시. 계약은 NDA·파일럿으로 협업 역량을 확인한 뒤 본계약으로 넘어가며, Go 기준 미달 시 대체 후보로 교체. 기간·목표는 제안(안).');

/* ───────── 11. 한계·요청 ───────── */
s = slide('제안', '09. LIMITATIONS & DECISION', '본 분석은 1차 스크리닝이며, 다섯 가지 한계를 검증 단계에서 보완한 뒤 최종 선정한다');
table(s, [
  ['한계', '영향', '보완 방법'],
  ['점수 1,452개 전부 AI 초안, 사람 검증 0개', '개별 점수에 오류가 있을 수 있음', '상위 30명을 대상으로 내부 전문가 2인이 독립 채점 후 차이 조정'],
  ['인용지수·h-index 미반영', '연구 수준(c2) 평가가 정성 판단에 의존', '사내 구독 서지 DB(Scopus 등)로 지표를 보강해 c2 재산정'],
  ['COI 미조사 44명', '‘하’ 판정이 실제보다 낙관적일 수 있음', '최근 3년 공시 검토, 계약 전 본인 확인서'],
  ['한국 공저는 논문 소속 기준', '실제 친분·연락 가능성과 다를 수 있음', 'P0 단계에서 소개 요청 회신율로 검증'],
  ['역량 분류는 키워드 기반 추정 (29명 미분류)', '역량 축 배정이 부정확할 수 있음', '숏리스트 후보는 대표 논문 검토로 수동 확인'],
], { tbl: { x: M, y: 1.12, w: CW, colW: [3.9, 3.6, 4.83], rowH: 0.32 }, fs: 9.5, boldCol: 0 });
T(s, '의사결정 요청', { x: M, y: 3.35, w: 4, h: 0.32, fontSize: 13, bold: true, color: C.text1 });
[['01', '평가 체계 승인', '10개 기준, 두 가중치 병행, 제외 기준(COI·작고)을 파트너 선정의 공식 기준으로 사용한다.', 'navy'],
 ['02', '우선 협력 대상(안) 승인', 'Data 2명, Wet 4명, 임상 2명, 보조 2명. 검증 결과에 따라 대체 후보로 교체할 수 있도록 위임한다.', 'navy'],
 ['03', '검증 및 P0~P1 착수 승인', '점수 교차 검증과 COI 확정을 1개월 안에 마치고, 이어서 6개월간 접근·관계 형성 단계를 진행한다. 6개월 시점에 Go/No-go 기준과 함께 다시 보고한다.', 'red']].forEach((d, i) => {
  const x = M + i * 4.16, w = 4.01;
  card(s, x, 3.75, w, 1.65);
  bar(s, d[0] + '  ' + d[1], x, 3.75, w, d[3], 0.42, 12);
  T(s, d[2], { x: x + 0.18, y: 4.28, w: w - 0.36, h: 1.05, fontSize: 10.5, lineSpacingMultiple: 1.2 });
});
keyBox(s, 'NEXT STEP', '승인 시 1개월 내 상위 30명 교차 채점과 COI 확정 → 우선 후보 8명 확정 → 국내 공저자를 통한 첫 연락(P0) 순으로 진행한다.', M, 5.6, CW, 0.55, 10);
src(s, '서지 DB 접속 제한(OpenAlex)은 분석 환경 문제로, 사내 구독 DB로 보완 가능.');

(async () => { const fn = 'SL_Partner_Review_v4.pptx'; await pres.writeFile({ fileName: fn }); await applyTheme(fn, THEME); console.log('done'); })();
