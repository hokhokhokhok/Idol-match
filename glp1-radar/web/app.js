/* GLP-1 × 뷰티 리서치 레이더 대시보드
 * data/index.json + data/YYYY-MM-DD.json을 읽어 렌더한다. 외부 라이브러리 없음. */
(function () {
  "use strict";

  var DATA_BASES = ["../data/", "data/"];
  var AXES = ["A", "B", "C", "D", "E", "F"];
  var TYPE_LABEL = { paper: "논문", preprint: "프리프린트", trial: "임상시험", patent: "특허", product: "제품" };
  var SOURCE_LABEL = { pubmed: "PubMed", biorxiv: "bioRxiv", medrxiv: "medRxiv", clinicaltrials: "ClinicalTrials.gov", ctgov: "ClinicalTrials.gov" };
  var EVIDENCE_LABEL = { peer_reviewed: "피어리뷰", review: "리뷰", preprint: "프리프린트", clinical_trial: "임상 등록", conference_abstract: "학회 초록", commentary: "논평·서신", news: "뉴스" };
  var DESIGN_LABEL = { rct: "RCT", observational: "관찰연구", case_report: "증례", pharmacovigilance: "약물감시", in_vitro: "in vitro", ex_vivo: "ex vivo", animal: "동물", review: "리뷰", trial_registration: "임상 등록", other: "기타" };
  var MARKER_LABEL = { COL: "COL 콜라겐", MMP: "MMP·TIMP", SIRT1: "SIRT1", SENESCENCE: "노화·SASP", ELASTIC: "탄력 (ELN·FBN1)", HA: "히알루론산 (HAS2)", ADIPO: "지방생성 (PPARγ)", ENERGY: "AMPK·mTOR·NAD+" };
  var DIR = {
    glp1_worse: { label: "GLP-1 불리", color: "var(--dir-worse)", icon: "▼" },
    similar: { label: "비슷함", color: "var(--dir-similar)", icon: "＝" },
    glp1_better: { label: "GLP-1 유리", color: "var(--dir-better)", icon: "▲" },
    unclear: { label: "판단 불가", color: "var(--dir-unclear)", icon: "?" }
  };
  var NA = "명시 없음";
  var DRUG_LABEL = { semaglutide: "세마글루타이드", tirzepatide: "티르제파타이드", liraglutide: "리라글루타이드", exenatide: "엑세나타이드", dulaglutide: "둘라글루타이드",
    retatrutide: "레타트루타이드", orforglipron: "오포글리프론", survodutide: "서보두타이드", mazdutide: "마즈두타이드", "cagrilintide/CagriSema": "카그리세마", "GLP-1(일반)": "GLP-1 계열 (약물 미지정)" };
  function drugLabel(d) { return DRUG_LABEL[d] || d; }
  // glp1 표시가 없는 옛 데이터·데모는 GLP-1 관련으로 본다
  function isGlp1(i) { return i.glp1 !== false; }
  var STORE_KEY = "glp1radar.v2";

  var state = { base: null, index: [], site: {}, endDate: null, period: 30, all: [], bg: [], bgTab: "ALL", view: "brief", axisTab: "ALL", days: [], items: [], cache: {} };
  var $ = function (id) { return document.getElementById(id); };

  // ---------- 저장소 (try/catch: 사생활 보호 모드 등에서도 동작) ----------
  function loadStore() {
    var empty = { star: {}, hide: {}, memo: {}, read: {}, watch: {}, prefs: {} };
    try {
      var raw = window.localStorage.getItem(STORE_KEY) || window.localStorage.getItem("glp1radar.v1");
      var s = raw ? JSON.parse(raw) : {};
      return { star: s.star || {}, hide: s.hide || {}, memo: s.memo || {}, read: s.read || {}, watch: s.watch || {}, prefs: s.prefs || {} };
    } catch (e) { return empty; }
  }
  var store = loadStore();
  function saveStore() {
    try { window.localStorage.setItem(STORE_KEY, JSON.stringify(store)); } catch (e) { /* 세션 동안만 유지 */ }
    renderFeedbackStat();
  }

  // ---------- 테마 ----------
  function applyTheme() {
    var t = store.prefs.theme || "system";
    if (t === "system") document.documentElement.removeAttribute("data-theme");
    else document.documentElement.setAttribute("data-theme", t);
    $("themeBtn").title = { system: "테마: 시스템", light: "테마: 라이트", dark: "테마: 다크" }[t];
  }

  // ---------- 데이터 ----------
  // 단일 HTML 리포트(scripts/build_standalone.py)는 데이터를 window.RADAR_DATA에 담아 온다
  var EMBEDDED = window.RADAR_DATA || null;
  function fetchJSON(path) {
    if (EMBEDDED) {
      var key = path.split("/").pop();
      return EMBEDDED[key] ? Promise.resolve(EMBEDDED[key]) : Promise.reject(new Error("없음: " + key));
    }
    return fetch(path, { cache: "no-cache" }).then(function (r) { if (!r.ok) throw new Error(r.status + " " + path); return r.json(); });
  }
  function findBase() {
    var i = 0;
    function next() {
      if (i >= DATA_BASES.length) return Promise.reject(new Error("data/index.json을 찾지 못했습니다"));
      var b = DATA_BASES[i++];
      return fetchJSON(b + "index.json").then(function (idx) { state.base = b; return idx; }, next);
    }
    return next();
  }
  function loadDay(date) {
    if (state.cache[date]) return Promise.resolve(state.cache[date]);
    return fetchJSON(state.base + date + ".json").then(function (d) { state.cache[date] = d; return d; });
  }
  function periodDates() {
    var dates = state.index.map(function (d) { return d.date; });
    var i = dates.indexOf(state.endDate);
    if (i < 0) i = 0;
    var end = new Date(state.endDate + "T00:00:00");
    var start = new Date(end.getTime() - (state.period - 1) * 86400000);
    return dates.slice(i).filter(function (d) { return new Date(d + "T00:00:00") >= start; });
  }

  // ---------- 헬퍼 ----------
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function link(text, href) { var a = el("a", null, text); a.href = href; a.target = "_blank"; a.rel = "noopener"; return a; }
  function meta() { return state.days[0] || {}; }
  function th() { return meta().briefing_threshold || 60; }
  function axisName(a) { var ax = meta().axes || {}; return ax[a] ? ax[a].name : a; }
  function axisColor(a) { return "var(--ax-" + a + ")"; }
  function modelLabel(m) { return (meta().model_labels || {})[m] || m; }
  function scoreClass(s) { return s >= th() ? "high" : s >= th() - 15 ? "mid" : ""; }
  function val(v) { return v && v !== NA ? v : ""; }
  function itemText(it) {
    var c = it.conditions || {};
    return [it.title, it.summary_ko, it.implication, it.next_experiment, (it.key_findings || []).join(" "), it.journal,
      (it.drugs || []).join(" "), (it.actives || []).join(" "), c.cell_line, c.media, (c.markers || []).join(" ")].join(" ").toLowerCase();
  }
  function fmtTime(iso) {
    if (!iso) return "";
    try { return new Date(iso).toLocaleString("ko-KR", { timeZone: "Asia/Seoul", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" }); }
    catch (e) { return iso; }
  }
  function visible(i) { return !store.hide[i.id]; }
  function markRead(it) { if (!store.read[it.id]) { store.read[it.id] = 1; saveStore(); } }
  function dirBadge(d) {
    var x = DIR[d] || DIR.unclear;
    var s = el("span", "dir"); var i = el("i", null); i.style.background = x.color; s.appendChild(i);
    s.appendChild(document.createTextNode(x.icon + " " + x.label)); return s;
  }
  function kpi(value, label, sub, color) {
    var k = el("div", "kpi");
    var v = el("div", "v");
    if (color) { var dot = el("span", "dot"); dot.style.background = color; v.appendChild(dot); }
    v.appendChild(document.createTextNode(value));
    k.appendChild(v); k.appendChild(el("div", "l", label));
    if (sub) k.appendChild(el("div", "s", sub));
    return k;
  }
  function emptyBox(msg) { return el("div", "empty", msg); }
  function downloadText(name, text, type) {
    var blob = new Blob([text], { type: type });
    var a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = name;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
  }
  function csv(rows) {
    return "﻿" + rows.map(function (r) {
      return r.map(function (v) { v = v == null ? "" : String(v); return /[",\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v; }).join(",");
    }).join("\n");
  }

  // ---------- 카드 ----------
  function card(it) {
    var node = $("cardTpl").content.firstElementChild.cloneNode(true);
    if (store.hide[it.id]) node.classList.add("is-hidden");
    if (!store.read[it.id]) node.classList.add("unread");

    var sc = node.querySelector(".score");
    sc.textContent = it.score; sc.title = "관련도 " + it.score + "점";
    var c = scoreClass(it.score); if (c) sc.classList.add(c);

    var badges = node.querySelector(".badges");
    if (!store.read[it.id]) badges.appendChild(el("span", "badge new", "NEW"));
    if (!it.abstract_ko) badges.appendChild(el("span", "badge warn", "한글 요약 없음"));
    if (it.axis) {
      var ab = el("span", "badge axis"); var dot = el("span", "axdot"); dot.style.background = axisColor(it.axis);
      ab.appendChild(dot); ab.appendChild(document.createTextNode(it.axis + " " + axisName(it.axis))); badges.appendChild(ab);
    }
    badges.appendChild(el("span", "badge", TYPE_LABEL[it.type] || it.type));
    if (it.study_design && ["other", "in_vitro", "ex_vivo", "animal"].indexOf(it.study_design) < 0) badges.appendChild(el("span", "badge", DESIGN_LABEL[it.study_design] || it.study_design));
    if (it.trial_status) badges.appendChild(el("span", "badge", it.trial_status));
    if (it.face) badges.appendChild(el("span", "badge face", "오젬픽 페이스"));
    if (it.head_to_head) badges.appendChild(el("span", "badge flag", "직접 비교"));
    if (it.weight_independent === "yes") badges.appendChild(el("span", "badge flag", "체중 독립"));
    (it.drugs || []).forEach(function (d) { if (d !== "GLP-1(일반)") badges.appendChild(el("span", "badge drug", drugLabel(d))); });
    (it.models || []).forEach(function (m) { badges.appendChild(el("span", "badge", modelLabel(m))); });
    if (state.period > 1 && it._date) badges.appendChild(el("span", "badge", it._date.slice(5)));

    var star = node.querySelector(".star");
    function paintStar() { var on = !!store.star[it.id]; star.classList.toggle("on", on); star.textContent = on ? "★" : "☆"; star.setAttribute("aria-pressed", on); }
    paintStar();
    star.addEventListener("click", function () {
      if (store.star[it.id]) delete store.star[it.id];
      else store.star[it.id] = { date: it._date, axis: it.axis, score: it.score, title: it.title };
      saveStore(); paintStar(); if (state.axisTab === "STAR") renderList();
    });
    var hide = node.querySelector(".hide");
    hide.textContent = store.hide[it.id] ? "복원" : "숨김";
    hide.addEventListener("click", function () {
      if (store.hide[it.id]) delete store.hide[it.id];
      else store.hide[it.id] = { date: it._date, axis: it.axis, score: it.score, title: it.title };
      saveStore(); renderBrief();
    });

    var absEl = node.querySelector(".abs");
    if (it.abstract_ko) absEl.textContent = it.abstract_ko;
    else { absEl.textContent = "아직 한글 초록 요약이 없습니다. AI 요약 전이라 규칙 기반 점수만 계산됐습니다 — 원문 링크로 확인하세요."; absEl.classList.add("abs-missing"); }
    var summ = node.querySelector(".summary");
    if (store.memo[it.id]) node.querySelector(".cond summary").textContent = "실험 조건 · 점수 근거 · 메모 ✎";
    if (it.summary_ko) summ.textContent = it.summary_ko; else summ.hidden = true;
    var a = node.querySelector(".title");
    a.textContent = it.title; a.href = it.url;
    a.addEventListener("click", function () { markRead(it); node.classList.remove("unread"); });
    var who = it.last_author ? "책임 " + it.last_author : (it.authors || []).slice(0, 2).join(", ");
    var where = [(it.institutions || [])[0] || it.sponsor, it.country].filter(Boolean).join(", ");
    node.querySelector(".src").textContent = [SOURCE_LABEL[it.source] || it.source, it.journal, it.published, who, where].filter(Boolean).join(" · ");

    var ul = node.querySelector(".findings");
    (it.key_findings || []).forEach(function (f) { ul.appendChild(el("li", null, f)); });
    node.querySelector(".implication").textContent = it.implication ? "→ " + it.implication : "";

    var cmp = it.comparison || {};
    if (it.head_to_head && val(cmp.comparator)) {
      var cp = node.querySelector(".compare");
      cp.appendChild(el("b", null, "비교"));
      cp.appendChild(document.createTextNode((val(cmp.intervention) || "GLP-1") + " vs " + cmp.comparator + (val(cmp.skin_outcome) ? " · " + cmp.skin_outcome : "") + "  "));
      cp.appendChild(dirBadge(cmp.direction));
    }
    if (it.next_experiment) {
      var nx = node.querySelector(".next"); nx.appendChild(el("b", null, "다음 실험")); nx.appendChild(document.createTextNode(it.next_experiment));
    }
    var ar = node.querySelector(".actives-row");
    (it.actives || []).forEach(function (x) { ar.appendChild(el("span", "chip", x)); });

    var b = it.score_breakdown || {};
    var sb = node.querySelector(".scorebar");
    var track = el("div", "track"); var fill = el("div", "fill"); fill.style.width = Math.min(100, it.score) + "%"; track.appendChild(fill); sb.appendChild(track);
    sb.appendChild(document.createTextNode("축 " + (b.axis || 0) + " + 모델 " + (b.model || 0) + " + 마커 " + (b.marker || 0) + " + 근거 " + (b.evidence || 0) + " (" + (EVIDENCE_LABEL[it.evidence] || it.evidence) + ") + 신규성 " + (b.novelty || 0) + (b.bonus ? " + 가산 " + b.bonus : "") + (b.ozempic_face ? " + 오젬픽 페이스 " + b.ozempic_face : "") +
      (b.ai_relevance != null ? " = 규칙 " + b.rule_total + " → AI 관련도 " + b.ai_relevance + " 반영 후 " + it.score : " = " + it.score) +
      (it.ai_gated ? " (AI가 관련 낮다고 판단해 Top 5에서 제외)" : "")));

    var dl = node.querySelector(".cond dl");
    var cond = it.conditions || {};
    [["모델", cond.model], ["세포주", cond.cell_line], ["약물·농도", cond.drug_dose], ["처리 시간", cond.duration], ["배지", cond.media],
      ["감량 크기", cond.weight_loss], ["마커", (cond.markers || []).join(", ")], ["측정법", (cond.readouts || []).join(", ")], ["공여자", cond.donor],
      ["약물 태그", (it.drugs || []).join(", ")], ["요약 근거", it.basis === "abstract_only" ? "초록 기반 AI 요약" : "AI 요약 없음 (규칙 기반)"]
    ].forEach(function (r) { dl.appendChild(el("dt", null, r[0])); dl.appendChild(el("dd", null, val(r[1]) || NA)); });
    node.querySelector(".cond").addEventListener("toggle", function (e) { if (e.target.open) { markRead(it); node.classList.remove("unread"); } });

    var memo = node.querySelector(".memo");
    memo.value = store.memo[it.id] ? store.memo[it.id].text : "";
    memo.addEventListener("change", function () {
      var t = memo.value.trim();
      if (t) store.memo[it.id] = { date: it._date, title: it.title, text: t }; else delete store.memo[it.id];
      saveStore();
    });
    return node;
  }

  // ---------- 헤더·배너 ----------
  function renderChrome() {
    var br = (state.site && state.site.branding) || {};
    var name = br.product_name || "GLP-1 × 뷰티 리서치 레이더";
    $("brandName").textContent = name;
    $("brandSub").textContent = [br.client_name ? br.client_name + " 전용" : "", br.tagline].filter(Boolean).join(" · ");
    $("footBrand").textContent = name + (br.contact ? " · " + br.contact : "");
    document.title = name;

    var dates = state.days.map(function (d) { return d.date; });
    var latest = state.days[0] || {};
    var s = latest.stats || {};
    $("periodLine").textContent = (state.period === 1 ? latest.date : dates[dates.length - 1] + " ~ " + dates[0] + " (" + dates.length + "회 브리핑)") +
      " · 마지막 갱신 " + fmtTime(latest.generated_at) + " · 최근 수집 " + (s.collected || 0) + "건 → 필터 " + (s.passed_filter || 0) + " → 신규 " + (s.final || 0);

    var msgs = [];
    if (state.days.some(function (d) { return d.sample; })) msgs.push("샘플(데모) 데이터입니다. 실제 수집 결과가 아닙니다.");
    var coreItems = state.items.filter(function (i) { return !i.reference_only; });
    var noAi = coreItems.filter(function (i) { return i.basis !== "abstract_only"; }).length;
    if (coreItems.length && noAi === coreItems.length) msgs.push("이 기간 항목은 AI 요약 없이 규칙 기반 점수만 계산됐습니다.");
    else if (noAi) msgs.push("GLP-1 관련 " + coreItems.length + "건 중 " + noAi + "건은 아직 AI 요약이 없습니다 (규칙 기반 점수).");
    var per = s.per_source || {};
    Object.keys(per).forEach(function (k) { if (String(per[k]).indexOf("error") === 0) msgs.push((SOURCE_LABEL[k] || k) + " 수집 실패 (" + per[k] + ")"); });
    $("banner").hidden = !msgs.length;
    $("banner").textContent = msgs.join(" ");
  }

  // ---------- 브리핑 ----------
  function periodWord() { return state.period === 1 ? "오늘" : "최근 " + state.period + "일"; }
  function renderHero() {
    var box = $("hero"); box.textContent = "";
    var items = state.items.filter(visible);
    var left = el("div", "hero-main");
    left.appendChild(el("div", "hero-eyebrow", "목표 · GLP-1 시대 오젬픽 페이스 개선  |  " + periodWord()));
    var big = el("div", "hero-num"); big.appendChild(el("b", null, String(items.length)));
    big.appendChild(el("span", null, "건의 GLP-1 관련 연구"));
    left.appendChild(big);
    var drugs = {};
    items.forEach(function (i) { (i.drugs || []).forEach(function (d) { drugs[d] = (drugs[d] || 0) + 1; }); });
    var row = el("div", "drug-row");
    var cur = $("fDrug").value;
    var keys = Object.keys(drugs).sort(function (a, b) { return (a === "GLP-1(일반)") - (b === "GLP-1(일반)") || drugs[b] - drugs[a]; });
    [["", "전체", items.length]].concat(keys.map(function (d) { return [d, drugLabel(d), drugs[d]]; })).forEach(function (d) {
      var b = el("button", "drug-chip"); b.type = "button"; b.setAttribute("aria-pressed", cur === d[0]);
      b.appendChild(document.createTextNode(d[1])); b.appendChild(el("span", "n", String(d[2])));
      b.addEventListener("click", function () {
        $("fDrug").value = d[0]; renderHero(); renderList();
        var lst = $("axisTabs"); if (lst && d[0]) lst.scrollIntoView({ behavior: "smooth", block: "start" });
      });
      row.appendChild(b);
    });
    left.appendChild(row);
    box.appendChild(left);
    var side = el("div", "hero-side");
    var nb = state.bg.length;
    side.appendChild(el("div", "hero-side-l", "메인에서 뺀 배경 문헌"));
    var sv = el("div", "hero-side-v", nb + "건"); side.appendChild(sv);
    side.appendChild(el("div", "hero-side-s", "감량 수술 비교군·피부 노화·소재 연구"));
    var go = el("button", "linkish", "배경 문헌 보기 →"); go.type = "button";
    go.addEventListener("click", function () { state.view = "background"; renderView(); saveHash(); window.scrollTo(0, 0); });
    side.appendChild(go);
    box.appendChild(side);
  }

  function renderKPIs() {
    var box = $("kpis"); box.textContent = "";
    var items = state.items.filter(visible);
    var brief = items.filter(function (i) { return i.score >= th(); }).length;
    var unread = items.filter(function (i) { return !store.read[i.id]; }).length;
    var c = { paper: 0, preprint: 0, trial: 0 };
    items.forEach(function (i) { c[i.type] = (c[i.type] || 0) + 1; });
    box.appendChild(kpi(String(c.paper + c.preprint), "논문·프리프린트", "임상시험 " + c.trial + "건"));
    box.appendChild(kpi(String(brief), th() + "점 이상", "안 읽음 " + unread + "건"));
    box.appendChild(kpi(String(items.filter(function (i) { return i.head_to_head; }).length), "직접 비교 연구", "GLP-1 vs 다른 감량"));
    box.appendChild(kpi(String(items.filter(function (i) { return i.weight_independent === "yes"; }).length), "체중 독립 근거", "약물 직접 작용"));
    var ko = items.filter(function (i) { return i.abstract_ko; }).length;
    box.appendChild(kpi(ko + "/" + items.length, "한글 초록 요약", ko === items.length ? "전체 요약됨" : (items.length - ko) + "건 요약 없음"));
  }

  function renderTop() {
    var top = state.items.filter(visible).filter(function (i) { return i.score >= th(); })
      .sort(function (a, b) { return b.score - a.score; }).slice(0, 5);
    var box = $("top"); box.textContent = "";
    $("topHint").textContent = periodWord() + " GLP-1 관련 " + th() + "점 이상 상위 " + top.length + "건";
    if (!top.length) box.appendChild(emptyBox(periodWord() + " GLP-1 관련 " + th() + "점 이상 항목이 없습니다. 기간을 늘리거나 아래 목록을 확인하세요."));
    top.forEach(function (it) { box.appendChild(card(it)); });
  }

  function renderAxisTabs() {
    var tabs = $("axisTabs"); tabs.textContent = "";
    var vis = state.items.filter(visible);
    var defs = [["ALL", "전체", vis.length]];
    AXES.forEach(function (a) {
      var n = vis.filter(function (i) { return i.axis === a; }).length;
      if ((meta().axes || {})[a] && (n || state.axisTab === a)) defs.push([a, a + " " + axisName(a), n]);
    });
    defs.push(["STAR", "★ 별표", state.all.filter(function (i) { return store.star[i.id]; }).length]);
    defs.forEach(function (t) {
      var b = el("button", "tab"); b.type = "button"; b.setAttribute("role", "tab"); b.setAttribute("aria-selected", state.axisTab === t[0]);
      if (AXES.indexOf(t[0]) >= 0) { var d = el("span", "axdot"); d.style.background = axisColor(t[0]); b.appendChild(d); }
      b.appendChild(document.createTextNode(t[1])); b.appendChild(el("span", "n", String(t[2])));
      b.addEventListener("click", function () { state.axisTab = t[0]; renderAxisTabs(); renderList(); });
      tabs.appendChild(b);
    });
    var ax = (meta().axes || {})[state.axisTab];
    $("axisQuestion").textContent = ax ? "핵심 질문: " + ax.question : "";
  }

  function fillSelect(sel, values, label) {
    var cur = sel.value;
    while (sel.options.length > 1) sel.remove(1);
    Object.keys(values).sort().forEach(function (v) { var o = el("option", null, label(v) + " (" + values[v] + ")"); o.value = v; sel.appendChild(o); });
    sel.value = values[cur] ? cur : "";
  }
  function fillFilters() {
    var models = {}, drugs = {}, designs = {}, markers = {};
    state.items.forEach(function (i) {
      (i.models || []).forEach(function (m) { models[m] = (models[m] || 0) + 1; });
      (i.drugs || []).forEach(function (x) { drugs[x] = (drugs[x] || 0) + 1; });
      (i.marker_groups || []).forEach(function (x) { markers[x] = (markers[x] || 0) + 1; });
      if (i.study_design) designs[i.study_design] = (designs[i.study_design] || 0) + 1;
    });
    fillSelect($("fModel"), models, modelLabel);
    fillSelect($("fDrug"), drugs, drugLabel);
    fillSelect($("fDesign"), designs, function (v) { return DESIGN_LABEL[v] || v; });
    fillSelect($("fMarker"), markers, function (v) { return MARKER_LABEL[v] || v; });
    fillSelect($("cModel"), models, modelLabel);
  }

  function filteredList() {
    var f = { t: $("fType").value, m: $("fModel").value, dr: $("fDrug").value, mk: $("fMarker").value, ds: $("fDesign").value,
      q: $("fSearch").value.trim().toLowerCase(), h2h: $("fH2H").checked, face: $("fFace").checked, wi: $("fWI").checked, unread: $("fUnread").checked, hidden: $("fHidden").checked, ko: $("fKo").value };
    var out = (state.axisTab === "STAR" ? state.all : state.items).filter(function (i) {
      if (state.axisTab === "STAR") { if (!store.star[i.id]) return false; }
      else if (state.axisTab !== "ALL" && i.axis !== state.axisTab) return false;
      if (!f.hidden && store.hide[i.id]) return false;
      if (f.t && i.type !== f.t) return false;
      if (f.m && (i.models || []).indexOf(f.m) < 0) return false;
      if (f.dr && (i.drugs || []).indexOf(f.dr) < 0) return false;
      if (f.mk && (i.marker_groups || []).indexOf(f.mk) < 0) return false;
      if (f.ds && i.study_design !== f.ds) return false;
      if (f.h2h && !i.head_to_head) return false;
      if (f.face && !i.face) return false;
      if (f.wi && i.weight_independent !== "yes") return false;
      if (f.unread && store.read[i.id]) return false;
      if (f.q && itemText(i).indexOf(f.q) < 0) return false;
      if (f.ko === "yes" && !i.abstract_ko) return false;
      if (f.ko === "no" && i.abstract_ko) return false;
      return true;
    });
    if ($("fSort").value === "date") out.sort(function (a, b) { return (b._date || "").localeCompare(a._date || "") || b.score - a.score; });
    else out.sort(function (a, b) { return b.score - a.score; });
    return out;
  }

  function renderList() {
    var box = $("list"); box.textContent = "";
    var items = filteredList();
    $("listCount").textContent = items.length + "건";
    if (!items.length) box.appendChild(emptyBox(state.axisTab === "STAR" ? "이 기간에 별표한 항목이 없습니다." : "조건에 맞는 GLP-1 관련 항목이 없습니다."));
    var frag = document.createDocumentFragment();
    items.slice(0, 200).forEach(function (it) { frag.appendChild(card(it)); });
    box.appendChild(frag);
  }

  function renderBgTeaser() {
    var box = $("bgTeaser"); box.textContent = "";
    if (!state.bg.length) return;
    var parts = BG_GROUPS.filter(function (g) { return g[2]; }).map(function (g) {
      var n = state.bg.filter(function (i) { return g[2].indexOf(i.axis) >= 0; }).length; return n ? g[1] + " " + n : "";
    }).filter(Boolean);
    var p = el("p", null, "GLP-1을 직접 다루지 않는 " + state.bg.length + "건(" + parts.join(" · ") + ")은 배경 문헌으로 분리했습니다. ");
    var b = el("button", "linkish", "배경 문헌 보기 →"); b.type = "button";
    b.addEventListener("click", function () { state.view = "background"; renderView(); saveHash(); window.scrollTo(0, 0); });
    p.appendChild(b); box.appendChild(p);
  }
  // ---------- 오젬픽 페이스 포커스 (최근 180일 누적) ----------
  var FOCUS_LANES = [
    ["mech", "얼굴에 무슨 일이 생기나", "GLP-1 감량과 얼굴 볼륨·지방·처짐·피부 노화의 관계", function (i) { return isGlp1(i) && i.face && !i.face_solution; }],
    ["glp1fix", "GLP-1 사용자 대상 개선 근거", "필러·바이오스티뮬레이터·에너지 장비·소재를 GLP-1 사용자에게 적용한 연구", function (i) { return isGlp1(i) && i.face_solution; }],
    ["apply", "응용할 수 있는 솔루션", "GLP-1 밖 연구지만 얼굴 지방·볼륨 회복에 쓸 수 있는 시술·소재", function (i) { return !isGlp1(i) && i.face_solution; }]
  ];
  var focusCache = { end: null, items: null };
  function focusItems() {
    if (focusCache.end === state.endDate && focusCache.items) return Promise.resolve(focusCache.items);
    var dates = state.index.map(function (d) { return d.date; });
    var i0 = Math.max(0, dates.indexOf(state.endDate));
    var end = new Date(state.endDate + "T00:00:00"), start = new Date(end.getTime() - 179 * 86400000);
    var use = dates.slice(i0).filter(function (d) { return new Date(d + "T00:00:00") >= start; });
    return Promise.all(use.map(function (d) { return loadDay(d).catch(function () { return null; }); })).then(function (days) {
      var seen = {}, out = [];
      days.filter(Boolean).forEach(function (day) {
        (day.items || []).forEach(function (it) { if (it.face && !seen[it.id]) { seen[it.id] = 1; it._date = it._date || day.date; out.push(it); } });
      });
      focusCache = { end: state.endDate, items: out, ndays: use.length };
      return out;
    });
  }
  function focusRow(i) {
    var row = el("details", "bg-row" + (store.read[i.id] ? "" : " unread-row"));
    var sm = el("summary");
    var sc = el("span", "bg-score " + scoreClass(i.score), String(i.score)); sm.appendChild(sc);
    sm.appendChild(el("span", "bg-title", i.summary_ko || i.title));
    sm.appendChild(el("span", "bg-meta", [(i._date || "").slice(2).replace(/-/g, "."), DESIGN_LABEL[i.study_design] || ""].filter(Boolean).join(" · ")));
    row.appendChild(sm);
    var body = el("div", "bg-body");
    if (i.abstract_ko) body.appendChild(el("p", "bg-abs", i.abstract_ko));
    (i.key_findings || []).slice(0, 2).forEach(function (f) { body.appendChild(el("p", "bg-find", "• " + f)); });
    if (i.implication) body.appendChild(el("p", "bg-imp", "→ " + i.implication));
    if (i.next_experiment) body.appendChild(el("p", "bg-next", "다음 실험 · " + i.next_experiment));
    var a = link(i.title, i.url); a.className = "bg-link"; body.appendChild(a);
    body.appendChild(el("div", "src", [SOURCE_LABEL[i.source] || i.source, i.journal, i.published, i.last_author ? "책임 " + i.last_author : ""].filter(Boolean).join(" · ")));
    row.appendChild(body);
    row.addEventListener("toggle", function () { if (row.open) { markRead(i); row.classList.remove("unread-row"); } });
    return row;
  }
  function renderFocus() {
    var box = $("focusLanes");
    focusItems().then(function (items) {
      box.textContent = "";
      var vis = items.filter(visible);
      $("focusSpan").textContent = "최근 180일 · " + vis.length + "건";
      FOCUS_LANES.forEach(function (L) {
        var list = vis.filter(L[3]).sort(function (a, b) { return b.score - a.score; });
        var lane = el("div", "lane lane-" + L[0]);
        var hd = el("div", "lane-head");
        hd.appendChild(el("div", "lane-title", L[1]));
        hd.appendChild(el("span", "lane-n", list.length + "건"));
        lane.appendChild(hd);
        lane.appendChild(el("div", "lane-sub", L[2]));
        var rows = el("div", "bg-list");
        if (!list.length) rows.appendChild(emptyBox("해당 연구가 없습니다."));
        list.slice(0, 5).forEach(function (i) { rows.appendChild(focusRow(i)); });
        lane.appendChild(rows);
        if (list.length > 5) {
          var more = el("button", "linkish lane-more", "나머지 " + (list.length - 5) + "건 더 보기"); more.type = "button";
          more.addEventListener("click", function () { list.slice(5).forEach(function (i) { rows.appendChild(focusRow(i)); }); more.remove(); });
          lane.appendChild(more);
        }
        box.appendChild(lane);
      });
    });
  }

  function renderBrief() { renderHero(); renderFocus(); renderKPIs(); renderTop(); renderAxisTabs(); renderList(); renderBgTeaser(); }

  // ---------- 배경 문헌 (GLP-1 비관련) ----------
  var BG_GROUPS = [
    ["ALL", "전체", null],
    ["B", "감량·수술 비교군", ["B"]],
    ["D", "피부 노화·ECM", ["D"]],
    ["ETC", "기타", ["A", "C", "E", "F"]]
  ];
  function bgItems() {
    var g = BG_GROUPS.filter(function (x) { return x[0] === state.bgTab; })[0] || BG_GROUPS[0];
    var q = $("bgSearch").value.trim().toLowerCase();
    var out = state.bg.filter(function (i) { return (!g[2] || g[2].indexOf(i.axis) >= 0) && (!q || itemText(i).indexOf(q) >= 0); });
    if ($("bgSort").value === "date") out.sort(function (a, b) { return (b._date || "").localeCompare(a._date || "") || b.score - a.score; });
    else out.sort(function (a, b) { return b.score - a.score; });
    return out;
  }
  function renderBackground() {
    var tabs = $("bgTabs"); tabs.textContent = "";
    BG_GROUPS.forEach(function (g) {
      var n = g[2] ? state.bg.filter(function (i) { return g[2].indexOf(i.axis) >= 0; }).length : state.bg.length;
      if (g[2] && !n) return;
      var b = el("button", "tab"); b.type = "button"; b.setAttribute("role", "tab"); b.setAttribute("aria-selected", state.bgTab === g[0]);
      if (g[0] === "B" || g[0] === "D") { var d = el("span", "axdot"); d.style.background = axisColor(g[0]); b.appendChild(d); }
      b.appendChild(document.createTextNode(g[1])); b.appendChild(el("span", "n", String(n)));
      b.addEventListener("click", function () { state.bgTab = g[0]; renderBackground(); });
      tabs.appendChild(b);
    });
    var items = bgItems();
    $("bgCount").textContent = items.length + "건 · 제목을 누르면 한글 초록 요약이 펼쳐집니다";
    var box = $("bgList"); box.textContent = "";
    if (!items.length) { box.appendChild(emptyBox("이 기간·조건에 해당하는 배경 문헌이 없습니다.")); return; }
    var frag = document.createDocumentFragment();
    items.slice(0, 300).forEach(function (i) {
      var row = el("details", "bg-row");
      var sm = el("summary");
      var sc = el("span", "bg-score", String(i.score)); sm.appendChild(sc);
      var dot = el("span", "axdot"); dot.style.background = axisColor(i.axis); sm.appendChild(dot);
      var tx = el("span", "bg-title", i.summary_ko || i.title); sm.appendChild(tx);
      sm.appendChild(el("span", "bg-meta", [(i._date || "").slice(5), DESIGN_LABEL[i.study_design] || ""].filter(Boolean).join(" · ")));
      row.appendChild(sm);
      var body = el("div", "bg-body");
      if (i.abstract_ko) body.appendChild(el("p", "bg-abs", i.abstract_ko));
      if (i.implication) body.appendChild(el("p", "bg-imp", "→ " + i.implication));
      var a = link(i.title, i.url); a.className = "bg-link"; body.appendChild(a);
      body.appendChild(el("div", "src", [SOURCE_LABEL[i.source] || i.source, i.journal, i.published, i.last_author ? "책임 " + i.last_author : ""].filter(Boolean).join(" · ")));
      row.appendChild(body);
      row.addEventListener("toggle", function () { if (row.open) markRead(i); });
      frag.appendChild(row);
    });
    box.appendChild(frag);
  }

  function exportListCSV() {
    var rows = [["날짜", "점수", "축", "유형", "설계", "요약", "제목", "시사점", "다음 실험", "직접비교", "방향", "체중독립", "모델", "약물", "마커", "소재", "링크"]];
    filteredList().forEach(function (i) {
      rows.push([i._date, i.score, i.axis, TYPE_LABEL[i.type] || i.type, DESIGN_LABEL[i.study_design] || "", i.summary_ko, i.title, i.implication, i.next_experiment,
        i.head_to_head ? "Y" : "", i.head_to_head ? (DIR[(i.comparison || {}).direction] || DIR.unclear).label : "", i.weight_independent === "yes" ? "Y" : "",
        (i.models || []).map(modelLabel).join("; "), (i.drugs || []).join("; "), (i.marker_groups || []).join("; "), (i.actives || []).join("; "), i.url]);
    });
    downloadText("glp1-radar-" + state.endDate + "-" + state.period + "d.csv", csv(rows), "text/csv;charset=utf-8");
  }

  // ---------- 근거 지도 ----------
  function renderEvidence() {
    var h2h = state.items.filter(function (i) { return i.head_to_head && visible(i); });
    var tiles = $("evTiles"); tiles.textContent = "";
    ["glp1_worse", "similar", "glp1_better", "unclear"].forEach(function (d) {
      var n = h2h.filter(function (i) { return ((i.comparison || {}).direction || "unclear") === d || (d === "unclear" && !DIR[(i.comparison || {}).direction]); }).length;
      tiles.appendChild(kpi(String(n), DIR[d].icon + " " + DIR[d].label, null, DIR[d].color));
    });
    var tb = $("evTable").querySelector("tbody"); tb.textContent = "";
    if (!h2h.length) noRows(tb, 7, "이 기간에는 GLP-1과 다른 감량 방식을 직접 비교한 연구가 없습니다. 기간을 30일로 늘려 보세요.");
    h2h.sort(function (a, b) { return b.score - a.score; }).forEach(function (i) {
      var c = i.comparison || {}, cond = i.conditions || {};
      var tr = el("tr");
      tr.appendChild(el("td", "num", (i._date || "").slice(5)));
      var tdS = el("td"); tdS.appendChild(link(i.summary_ko || i.title, i.url)); tr.appendChild(tdS);
      tr.appendChild(el("td", null, DESIGN_LABEL[i.study_design] || "-"));
      tr.appendChild(el("td", null, (val(c.intervention) || "GLP-1") + " vs " + (val(c.comparator) || "?")));
      tr.appendChild(cell(c.skin_outcome));
      tr.appendChild(cell(cond.weight_loss));
      var tdD = el("td"); tdD.appendChild(dirBadge(c.direction)); tr.appendChild(tdD);
      tb.appendChild(tr);
    });
    var wi = state.items.filter(function (i) { return i.weight_independent === "yes" && visible(i); }).sort(function (a, b) { return b.score - a.score; });
    var tb2 = $("wiTable").querySelector("tbody"); tb2.textContent = "";
    if (!wi.length) noRows(tb2, 6, "이 기간에는 체중과 독립적인 효과를 보인 연구가 없습니다.");
    wi.forEach(function (i) {
      var cond = i.conditions || {};
      var tr = el("tr");
      tr.appendChild(el("td", "num", String(i.score)));
      var tdS = el("td"); tdS.appendChild(link(i.summary_ko || i.title, i.url)); tr.appendChild(tdS);
      tr.appendChild(el("td", null, DESIGN_LABEL[i.study_design] || "-"));
      tr.appendChild(cell([val(cond.model), val(cond.cell_line)].filter(Boolean).join(" / ")));
      tr.appendChild(cell(cond.drug_dose));
      tr.appendChild(cell((i.key_findings || [])[0]));
      tb2.appendChild(tr);
    });
  }
  function cell(v) { return el("td", val(v) ? null : "na", val(v) || NA); }
  function noRows(tb, cols, msg) { var tr = el("tr"); var td = el("td", "na", msg); td.colSpan = cols; tr.appendChild(td); tb.appendChild(tr); }

  // ---------- 실험 조건 ----------
  function condRows() {
    var m = $("cModel").value, q = $("cSearch").value.trim().toLowerCase();
    return state.items.filter(function (i) {
      var c = i.conditions || {};
      if (!visible(i) || i.basis !== "abstract_only") return false;
      if (m && (i.models || []).indexOf(m) < 0) return false;
      if (q && itemText(i).indexOf(q) < 0) return false;
      return [c.cell_line, c.drug_dose, c.duration, c.media, c.weight_loss].some(val);
    }).sort(function (a, b) { return b.score - a.score; });
  }
  function condValues(i) {
    var c = i.conditions || {};
    return [[val(c.model), val(c.cell_line)].filter(Boolean).join(" / "), c.drug_dose, c.duration, c.media, c.weight_loss,
      (c.markers || []).join(", "), (c.readouts || []).join(", "), c.donor];
  }
  function renderConditions() {
    var tb = $("condTable").querySelector("tbody"); tb.textContent = "";
    var rows = condRows();
    if (!rows.length) noRows(tb, 11, "추출된 실험 조건이 없습니다 (AI 요약이 있는 항목만 표시).");
    rows.forEach(function (i) {
      var tr = el("tr");
      tr.appendChild(el("td", "num", String(i.score)));
      var tdT = el("td"); tdT.appendChild(link(i.summary_ko || i.title, i.url)); tr.appendChild(tdT);
      tr.appendChild(el("td", null, DESIGN_LABEL[i.study_design] || "-"));
      condValues(i).forEach(function (v) { tr.appendChild(cell(v)); });
      tb.appendChild(tr);
    });
  }
  function exportCondCSV() {
    var rows = [["날짜", "점수", "연구", "설계", "모델·세포주", "약물·농도", "처리 시간", "배지", "감량", "마커", "측정법", "공여자", "링크"]];
    condRows().forEach(function (i) { rows.push([i._date, i.score, i.summary_ko || i.title, DESIGN_LABEL[i.study_design] || ""].concat(condValues(i)).concat([i.url])); });
    downloadText("glp1-radar-conditions-" + state.endDate + ".csv", csv(rows), "text/csv;charset=utf-8");
  }

  // ---------- 연구 그룹 ----------
  var INDUSTRY_RE = /\b(inc|ltd|llc|gmbh|corp|corporation|company|co\.|s\.a\.|s\.p\.a|ag)\b|l'or[ée]al|galderma|amorepacific|shiseido|beiersdorf|unilever|est[ée]e lauder|procter|novo nordisk|eli lilly|lilly and|merz|allergan|abbvie|sinclair|evolus|croma|teoxane|nestl[ée]|haleon|kenvue|johnson|innovation|r&d/i;
  function groupItems() {
    var ax = $("gAxis").value, inclRef = $("gRef").checked;
    // 기본: 일반 피부노화(참고용)와 AI가 관련 낮다고 판단한 항목은 빼고 집계
    return state.items.filter(function (i) { return visible(i) && (inclRef || (!i.reference_only && !i.ai_gated)) && (!ax || i.axis === ax); });
  }
  function groupBy(items, keyFn) {
    var map = {};
    items.forEach(function (i) {
      keyFn(i).forEach(function (k) {
        if (!k) return;
        var id = k.toLowerCase().replace(/\s+/g, " ").trim();
        if (!map[id]) map[id] = { key: id, name: k, items: [] };
        if (map[id].items.indexOf(i) < 0) map[id].items.push(i);
      });
    });
    return Object.keys(map).map(function (k) { return map[k]; });
  }
  function groupRows(box, groups, opts) {
    box.textContent = "";
    var q = $("gSearch").value.trim().toLowerCase();
    groups = groups.filter(function (g) { return !q || (g.name + " " + (g.sub || "")).toLowerCase().indexOf(q) >= 0; });
    groups.sort(function (a, b) {
      var wa = store.watch[opts.kind + ":" + a.key] ? 1 : 0, wb = store.watch[opts.kind + ":" + b.key] ? 1 : 0;
      return wb - wa || b.items.length - a.items.length || sumScore(b) - sumScore(a);
    });
    if (!groups.length) { box.appendChild(emptyBox(opts.empty)); return; }
    var max = Math.max.apply(null, groups.map(function (g) { return g.items.length; }));
    groups.slice(0, opts.limit || 25).forEach(function (g) {
      var wk = opts.kind + ":" + g.key, watched = !!store.watch[wk];
      var row = el("div", "rank-row" + (watched ? " watch" : ""));
      var top = el("div", "rank-top");
      if (opts.watchable) {
        var wb = el("button", "wbtn" + (watched ? " on" : ""), watched ? "★" : "☆"); wb.type = "button"; wb.title = "관심 그룹";
        wb.addEventListener("click", function () { if (store.watch[wk]) delete store.watch[wk]; else store.watch[wk] = { name: g.name, sub: g.sub || "" }; saveStore(); renderGroups(); });
        top.appendChild(wb);
      }
      top.appendChild(el("div", "rank-name", g.name));
      var bar = el("div", "rank-bar"); var sp = el("span"); sp.style.width = Math.max(4, g.items.length / max * 100) + "%"; bar.appendChild(sp);
      if (max > 1) top.appendChild(bar); else top.appendChild(el("div", "rank-bar rank-bar-off"));
      top.appendChild(el("div", "rank-n", g.items.length + "건"));
      row.appendChild(top);
      var axes = {}; g.items.forEach(function (i) { axes[i.axis] = (axes[i.axis] || 0) + 1; });
      var dates = g.items.map(function (i) { return i._date; }).sort();
      var meta = [g.sub, Object.keys(axes).sort().map(function (a) { return a + " " + axes[a]; }).join(" · "), "최근 " + (dates[dates.length - 1] || "").slice(5)].filter(Boolean).join("  |  ");
      row.appendChild(el("div", "rank-meta", meta));
      if (opts.refs !== false) {
        var refs = el("div", "rank-refs");
        g.items.slice().sort(function (a, b) { return (b._date || "").localeCompare(a._date || ""); }).slice(0, 3).forEach(function (i) {
          refs.appendChild(link((i._date || "").slice(5) + " " + (i.summary_ko || i.title).slice(0, 48), i.url));
        });
        row.appendChild(refs);
      }
      box.appendChild(row);
    });
  }
  function sumScore(g) { return g.items.reduce(function (s, i) { return s + i.score; }, 0); }
  function renderGroups() {
    var sel = $("gAxis");
    if (sel.options.length === 1) AXES.forEach(function (a) { if ((meta().axes || {})[a]) { var o = el("option", null, a + " " + axisName(a)); o.value = a; sel.appendChild(o); } });
    var items = groupItems();
    var pis = groupBy(items.filter(function (i) { return i.last_author && i.type !== "trial"; }), function (i) { return [i.last_author]; });
    pis.forEach(function (g) {
      var inst = {}; g.items.forEach(function (i) { var x = (i.institutions || [])[0]; if (x) inst[x] = (inst[x] || 0) + 1; });
      var best = Object.keys(inst).sort(function (a, b) { return inst[b] - inst[a]; })[0] || "";
      var ctry = (g.items.find(function (i) { return i.country; }) || {}).country || "";
      g.sub = [best, ctry].filter(Boolean).join(", ");
    });
    var insts = groupBy(items, function (i) { return (i.institutions || []).slice(0, 2); });
    insts.forEach(function (g) { g.sub = (g.items.find(function (i) { return i.country; }) || {}).country || ""; });
    var countries = groupBy(items, function (i) { return [i.country]; });
    var industry = groupBy(items, function (i) {
      var out = (i.institutions || []).filter(function (x) { return INDUSTRY_RE.test(x); });
      if (i.sponsor && (i.sponsor_class === "INDUSTRY" || INDUSTRY_RE.test(i.sponsor))) out.push(i.sponsor);
      return out;
    });
    industry.forEach(function (g) { g.sub = g.items.some(function (i) { return i.type === "trial"; }) ? "임상 스폰서 포함" : "논문 소속"; });

    var k = $("gKpis"); k.textContent = "";
    var repeat = pis.filter(function (g) { return g.items.length >= 2; }).length;
    k.appendChild(kpi(String(pis.length), "책임저자", "2건 이상 " + repeat + "명"));
    k.appendChild(kpi(String(insts.length), "기관", null));
    k.appendChild(kpi(String(countries.length), "국가", (countries.sort(function (a, b) { return b.items.length - a.items.length; })[0] || {}).name || ""));
    k.appendChild(kpi(String(industry.length), "기업·스폰서", Object.keys(store.watch).length ? "관심 " + Object.keys(store.watch).length : null));

    groupRows($("gPIs"), pis, { kind: "pi", watchable: true, empty: "이 기간·조건에 해당하는 논문이 없습니다.", limit: 30 });
    groupRows($("gInst"), insts, { kind: "inst", watchable: true, empty: "기관 정보가 없습니다.", limit: 15, refs: false });
    groupRows($("gCountry"), countries, { kind: "country", empty: "국가 정보가 없습니다.", limit: 12, refs: false });
    groupRows($("gIndustry"), industry, { kind: "ind", watchable: true, empty: "이 기간에는 기업 소속 논문·기업 스폰서 임상이 없습니다.", limit: 15 });
  }

  // ---------- 소재 워치 ----------
  function rankList(box, entries, emptyMsg) {
    box.textContent = "";
    if (!entries.length) { box.appendChild(emptyBox(emptyMsg)); return; }
    var max = entries[0].items.length;
    entries.slice(0, 30).forEach(function (e) {
      var row = el("div", "rank-row");
      var top = el("div", "rank-top");
      top.appendChild(el("div", "rank-name", e.name));
      var bar = el("div", "rank-bar"); var s = el("span"); s.style.width = Math.max(4, e.items.length / max * 100) + "%"; bar.appendChild(s); top.appendChild(bar);
      top.appendChild(el("div", "rank-n", e.items.length + "건"));
      row.appendChild(top);
      var refs = el("div", "rank-refs");
      e.items.slice(0, 4).forEach(function (i) { refs.appendChild(link((i._date || "").slice(5) + " " + (i.summary_ko || i.title).slice(0, 34), i.url)); });
      row.appendChild(refs);
      box.appendChild(row);
    });
  }
  function aggregate(key) {
    var map = {};
    state.items.filter(visible).forEach(function (i) {
      (i[key] || []).forEach(function (n) {
        var k = n.trim(); if (!k) return;
        var low = k.toLowerCase();
        if (!map[low]) map[low] = { name: k, items: [] };
        map[low].items.push(i);
      });
    });
    return Object.keys(map).map(function (k) { return map[k]; }).sort(function (a, b) { return b.items.length - a.items.length || a.name.localeCompare(b.name); });
  }
  function renderActives() {
    rankList($("activesList"), aggregate("actives"), "이 기간에는 추출된 성분·소재가 없습니다 (AI 요약이 있는 항목에서만 추출).");
    rankList($("drugList"), aggregate("drugs"), "약물 언급이 없습니다.");
  }

  // ---------- 트렌드 (축별 누적 막대) ----------
  var trendShowTable = false;
  function weekly(days) {
    // 긴 기간은 주(월요일 시작) 단위로 합친다
    var out = [], map = {};
    days.forEach(function (d) {
      var dt = new Date(d.date + "T00:00:00"); var wd = (dt.getDay() + 6) % 7;
      var monday = new Date(dt.getTime() - wd * 86400000);
      var key = monday.getFullYear() + "-" + String(monday.getMonth() + 1).padStart(2, "0") + "-" + String(monday.getDate()).padStart(2, "0");
      if (!map[key]) { map[key] = { date: key, axes: {}, briefing: 0, top_score: 0, week: true }; out.push(map[key]); }
      var w = map[key];
      AXES.forEach(function (a) { w.axes[a] = (w.axes[a] || 0) + ((d.axes || {})[a] || 0); });
      w.briefing += d.briefing || 0; w.top_score = Math.max(w.top_score, d.top_score || 0);
    });
    return out;
  }
  function renderTrends() {
    var span = Math.max(30, state.period);
    var start = state.index.map(function (d) { return d.date; }).indexOf(state.endDate);
    // GLP-1 관련 항목만 센다 (glp1_axes가 없는 옛 인덱스는 전체 축 집계로 대체)
    var raw = state.index.slice(Math.max(0, start), Math.max(0, start) + span).slice().reverse().map(function (d) {
      return d.glp1_axes ? { date: d.date, axes: d.glp1_axes, briefing: d.glp1_briefing || 0, top_score: d.top_score } : d;
    });
    var isWeekly = span > 45;
    var days = isWeekly ? weekly(raw) : raw;
    $("trendTitle").textContent = isWeekly ? "최근 " + span + "일 GLP-1 관련 신규 항목 (축별, 주 단위)" : "최근 30일 GLP-1 관련 신규 항목 (축별)";
    var legend = $("trendLegend"); legend.textContent = "";
    var totals = {};
    AXES.forEach(function (a) { totals[a] = days.reduce(function (s, d) { return s + ((d.axes || {})[a] || 0); }, 0); });
    AXES.forEach(function (a) {
      var s = el("span"); var i = el("i"); i.style.background = axisColor(a); s.appendChild(i);
      s.appendChild(document.createTextNode(a + " " + axisName(a) + " · " + totals[a])); legend.appendChild(s);
    });

    var chart = $("trendChart"); chart.textContent = "";
    if (!days.length) { chart.appendChild(emptyBox("데이터가 없습니다.")); return; }
    var W = 900, H = 260, L = 34, R = 8, T = 10, B = 26;
    var maxV = Math.max(1, Math.max.apply(null, days.map(function (d) { return AXES.reduce(function (s, a) { return s + ((d.axes || {})[a] || 0); }, 0); })));
    var step = maxV <= 5 ? 1 : maxV <= 12 ? 2 : maxV <= 30 ? 5 : 10;
    var top = Math.ceil(maxV / step) * step;
    var y = function (v) { return T + (H - T - B) * (1 - v / top); };
    var slot = (W - L - R) / days.length, bw = Math.max(4, Math.min(22, slot * 0.62));
    var NS = "http://www.w3.org/2000/svg";
    var svg = document.createElementNS(NS, "svg"); svg.setAttribute("viewBox", "0 0 " + W + " " + H); svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", "최근 " + days.length + "일 축별 신규 항목 누적 막대 차트");
    function node(tag, attrs) { var n = document.createElementNS(NS, tag); Object.keys(attrs).forEach(function (k) { n.setAttribute(k, attrs[k]); }); return n; }
    for (var v = 0; v <= top; v += step) {
      svg.appendChild(node("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), "class": "grid" }));
      var t = node("text", { x: L - 6, y: y(v) + 4, "text-anchor": "end", "class": "axis-t" }); t.textContent = v; svg.appendChild(t);
    }
    var labelEvery = Math.ceil(days.length / 8);
    days.forEach(function (d, idx) {
      var cx = L + slot * idx + slot / 2, x = cx - bw / 2, acc = 0;
      var segs = AXES.filter(function (a) { return (d.axes || {})[a]; });
      segs.forEach(function (a, si) {
        var n = d.axes[a], y0 = y(acc), y1 = y(acc + n); acc += n;
        var gap = si > 0 ? 2 : 0; // 세그먼트 사이 2px 표면 간격
        var h = Math.max(1, y0 - y1 - gap);
        var isTop = si === segs.length - 1;
        var r = isTop ? Math.min(4, h / 2, bw / 2) : 0;
        var yTop = y1, yBot = y1 + h;
        var path = "M" + x + "," + yBot + "V" + (yTop + r) + (r ? "Q" + x + "," + yTop + " " + (x + r) + "," + yTop : "") + "H" + (x + bw - r) +
          (r ? "Q" + (x + bw) + "," + yTop + " " + (x + bw) + "," + (yTop + r) : "") + "V" + yBot + "Z";
        var p = node("path", { d: path }); p.style.fill = axisColor(a); svg.appendChild(p);
      });
      var last = idx === days.length - 1;
      if ((idx % labelEvery === 0 && days.length - 1 - idx >= labelEvery / 2 + 1) || last) {
        var lt = node("text", { x: cx, y: H - 8, "text-anchor": "middle", "class": "axis-t" }); lt.textContent = (d.week ? "" : "") + d.date.slice(5); svg.appendChild(lt);
      }
      var hit = node("rect", { x: L + slot * idx, y: T, width: slot, height: H - T - B, "class": "hit" });
      hit.addEventListener("mousemove", function (e) { showTip(e, d); });
      hit.addEventListener("mouseleave", hideTip);
      hit.addEventListener("click", function (e) { showTip(e, d); });
      svg.appendChild(hit);
    });
    chart.appendChild(svg);

    // 표 보기 (색만으로 구분하지 않도록)
    var tw = $("trendTable"); tw.textContent = "";
    var table = el("table"); var thead = el("thead"); var hr = el("tr");
    [isWeekly ? "주 시작일" : "날짜"].concat(AXES.map(function (a) { return a + " " + axisName(a); })).concat(["합계", th() + "점+"]).forEach(function (h) { hr.appendChild(el("th", null, h)); });
    thead.appendChild(hr); table.appendChild(thead);
    var tbody = el("tbody");
    days.slice().reverse().forEach(function (d) {
      var tr = el("tr"); tr.appendChild(el("td", "num", d.date)); var sum = 0;
      AXES.forEach(function (a) { var n = (d.axes || {})[a] || 0; sum += n; tr.appendChild(el("td", "num", String(n))); });
      tr.appendChild(el("td", "num", String(sum))); tr.appendChild(el("td", "num", String(d.briefing || 0)));
      tbody.appendChild(tr);
    });
    table.appendChild(tbody); tw.appendChild(table);
    tw.hidden = !trendShowTable; chart.hidden = trendShowTable;
    $("trendTableBtn").textContent = trendShowTable ? "차트로 보기" : "표로 보기";

    var tiles = $("trendTiles"); tiles.textContent = "";
    var total = days.reduce(function (s, d) { return s + AXES.reduce(function (t, a) { return t + ((d.axes || {})[a] || 0); }, 0); }, 0);
    var brief = days.reduce(function (s, d) { return s + (d.briefing || 0); }, 0);
    var topAxis = AXES.slice().sort(function (a, b) { return totals[b] - totals[a]; })[0];
    tiles.appendChild(kpi(String(total), raw.length + "회 브리핑 GLP-1 신규", "하루 평균 " + (total / Math.max(1, raw.length)).toFixed(1) + "건"));
    tiles.appendChild(kpi(String(brief), th() + "점 이상 합계", null));
    tiles.appendChild(kpi(topAxis, "가장 활발한 축", axisName(topAxis) + " " + totals[topAxis] + "건", axisColor(topAxis)));
    var bgTotal = state.index.slice(Math.max(0, start), Math.max(0, start) + span).reduce(function (s, d) { return s + (d.glp1_axes ? AXES.reduce(function (t, a) { return t + ((d.axes || {})[a] || 0); }, 0) - (d.glp1 || 0) : 0); }, 0);
    tiles.appendChild(kpi(String(bgTotal), "같은 기간 배경 문헌", "GLP-1 비관련, 별도 탭"));
  }
  function showTip(e, d) {
    var tip = $("tooltip"); tip.textContent = "";
    tip.appendChild(el("div", "tt-h", d.week ? d.date + " 주" : d.date));
    var sum = 0;
    AXES.slice().reverse().forEach(function (a) {
      var n = (d.axes || {})[a] || 0; if (!n) return; sum += n;
      var r = el("div", "tt-r"); var l = el("span"); var i = el("i"); i.style.background = axisColor(a); l.appendChild(i);
      l.appendChild(document.createTextNode(a + " " + axisName(a))); r.appendChild(l); r.appendChild(el("b", null, String(n))); tip.appendChild(r);
    });
    var r2 = el("div", "tt-r"); r2.appendChild(el("span", null, "합계")); r2.appendChild(el("b", null, String(sum))); tip.appendChild(r2);
    tip.hidden = false;
    var x = Math.min(window.innerWidth - tip.offsetWidth - 8, e.clientX + 14), y2 = Math.max(8, e.clientY - tip.offsetHeight - 10);
    tip.style.left = x + "px"; tip.style.top = y2 + "px";
  }
  function hideTip() { $("tooltip").hidden = true; }

  // ---------- 방법론 ----------
  function renderMethod() {
    var box = $("methodBody"); box.textContent = "";
    var site = state.site || {}, w = site.weights || {};
    function h3(t) { box.appendChild(el("h3", null, t)); }
    function p(t) { box.appendChild(el("p", null, t)); }
    h3("무엇을 하나요");
    p("매일 06:30(KST) PubMed, bioRxiv·medRxiv, ClinicalTrials.gov에서 최근 " + (site.lookback_days || 2) + "일 등록분을 모아 GLP-1 × 피부·두피·지방 연구를 거르고, 초록과 메타데이터만으로 AI가 요약·실험 조건 추출·근거 판정을 한 뒤 관련도 점수 순으로 정리합니다. 07:00에 Top 5를 메일로 보냅니다.");
    h3("목표: 오젬픽 페이스 개선");
    p("GLP-1 감량 뒤 얼굴 볼륨 감소·처짐·탄력 저하(이른바 '오젬픽 페이스')를 개선하는 것이 최우선 목표입니다. 제목·초록에 얼굴·중안면·볼·처짐·지방위축 등이 나오면 '오젬픽 페이스'로 표시하고, GLP-1 관련이면서 얼굴을 다루는 연구에 +" + ((w.bonus || {}).ozempic_face || 0) + "점을 더합니다. 브리핑 맨 위 '오젬픽 페이스 포커스'는 최근 180일 연구를 기전 / GLP-1 사용자 대상 개선 근거 / 응용 가능한 솔루션(필러·바이오스티뮬레이터·지방이식·에너지 장비·소재)으로 나눠 보여 줍니다.");
    h3("메인과 배경 문헌");
    p("GLP-1 계열 약물(세마글루타이드·티르제파타이드·리라글루타이드 등)이나 GLP-1 수용체·인크레틴을 직접 다루는 연구만 메인 브리핑·근거 지도·실험 조건·연구 그룹·소재 워치·트렌드·메일에 나옵니다. 감량 수술 비교군, 일반 피부 노화·ECM, 경쟁 소재처럼 GLP-1을 다루지 않는 연구는 '배경 문헌' 탭에 따로 모읍니다.");
    h3("연구 축");
    var ul = el("ul");
    AXES.forEach(function (a) { var ax = (meta().axes || {})[a]; if (ax) ul.appendChild(el("li", null, a + ". " + ax.name + " — " + ax.question + (w.axis ? " (" + w.axis[a] + "점)" : ""))); });
    box.appendChild(ul);
    h3("관련도 점수 (100점)");
    var t = el("table"); var tb = el("tbody");
    [["연구 축 일치", "최대 30", "A·B 30, C·D 25, E·F 15"],
      ["실험 모델", "최대 20", "섬유아세포·오가노이드·피부조직 20, 사람 15, 동물 10"],
      ["마커", "최대 " + ((w.marker || {}).cap || 20), Object.keys((w.marker || {}).groups || {}).map(function (g) { return (MARKER_LABEL[g] || g) + " " + w.marker.groups[g]; }).join(", ")],
      ["근거 수준", "최대 15", "피어리뷰 > 리뷰 > 프리프린트 > 임상 등록 > 학회 초록 > 뉴스"],
      ["신규성·사업성", "최대 15", "신규 기전, 경쟁사 제품·특허 단서, 협업 후보 (AI 판단)"],
      ["오젬픽 페이스 가산", "+" + ((w.bonus || {}).ozempic_face || 0), "GLP-1 관련이면서 얼굴(볼륨·지방·처짐)을 다루는 연구"],
      ["핵심 질문 가산", "+" + (((w.bonus || {}).head_to_head || 0) + ((w.bonus || {}).weight_independent || 0)), "GLP-1 vs 다른 감량 직접 비교 +" + ((w.bonus || {}).head_to_head || 0) + ", 체중 독립 효과 +" + ((w.bonus || {}).weight_independent || 0)]
    ].forEach(function (r) { var tr = el("tr"); r.forEach(function (c2) { tr.appendChild(el("td", null, c2)); }); tb.appendChild(tr); });
    t.appendChild(tb); var wrap = el("div", "table-wrap"); wrap.appendChild(t); box.appendChild(wrap);
    p((w.briefing_threshold || 60) + "점 이상만 Top 5와 메일에 노출됩니다. 배점은 고객사 피드백(별표·숨김)을 받아 월 1회 보정합니다.");
    h3("근거 판정 기준");
    var ul2 = el("ul");
    ["직접 비교: 한 연구 안에서 GLP-1 투약과 식이 제한·비만대사수술 등 다른 감량 방식을 비교한 경우",
      "체중 독립: pair-fed·weight-matched 대조, 감량이 없는 세포·조직 직접 처리, 피부·지방세포 GLP-1R 발현 근거",
      "감량 크기: 감량량이 다르면 피부 차이가 약물 때문인지 감량 때문인지 알 수 없으므로 함께 표시",
      "약물감시(이상사례 신고) 분석은 신호일 뿐 인과가 아닙니다"].forEach(function (x) { ul2.appendChild(el("li", null, x)); });
    box.appendChild(ul2);
    h3("데이터와 한계");
    var ul3 = el("ul");
    ["초록·메타데이터만 사용합니다. 본문과 초록 원문은 저장하지 않습니다.",
      "AI 요약(" + (site.ai_model || "Claude") + ")은 초록에 없는 내용을 지어내지 않도록 지시하지만 오류가 있을 수 있습니다. 중요한 건은 원문을 확인하세요.",
      "유료 저널의 본문 결과는 반영되지 않습니다.",
      "특허·제품·검색 트렌드는 2단계에서 추가됩니다."].forEach(function (x) { ul3.appendChild(el("li", null, x)); });
    box.appendChild(ul3);
  }

  // ---------- 피드백 ----------
  function renderFeedbackStat() {
    $("fbStat").textContent = "별표 " + Object.keys(store.star).length + " · 숨김 " + Object.keys(store.hide).length + " · 메모 " + Object.keys(store.memo).length + " · 읽음 " + Object.keys(store.read).length;
  }
  function exportFeedback() {
    var payload = { exported_at: new Date().toISOString(), starred: store.star, hidden: store.hide, memos: store.memo, watched_groups: store.watch };
    downloadText("glp1-radar-feedback-" + new Date().toISOString().slice(0, 10) + ".json", JSON.stringify(payload, null, 1), "application/json");
  }

  // ---------- 화면 전환 ----------
  function renderView() {
    document.querySelectorAll("#views button").forEach(function (b) { b.setAttribute("aria-selected", b.dataset.view === state.view); });
    document.querySelectorAll(".view").forEach(function (s) { s.hidden = s.id !== "view-" + state.view; });
    if (!state.days.length) return;
    ({ brief: renderBrief, evidence: renderEvidence, conditions: renderConditions, groups: renderGroups, actives: renderActives, trends: renderTrends, background: renderBackground, method: renderMethod })[state.view]();
  }
  function saveHash() {
    try { history.replaceState(null, "", "#" + [state.view, state.endDate, state.period].join("/")); } catch (e) { /* noop */ }
  }

  function loadPeriod() {
    var dates = periodDates();
    return Promise.all(dates.map(function (d) { return loadDay(d).catch(function () { return null; }); })).then(function (days) {
      state.days = days.filter(Boolean);
      var seen = {}, items = [];
      state.days.forEach(function (day) {
        (day.items || []).forEach(function (it) {
          if (seen[it.id]) return; // 최신 날짜 우선
          seen[it.id] = 1; it._date = day.date; items.push(it);
        });
      });
      state.all = items;
      state.items = items.filter(isGlp1);
      state.bg = items.filter(function (i) { return !isGlp1(i); });
      fillFilters(); renderChrome(); renderView(); saveHash();
      document.querySelectorAll(".seg button").forEach(function (b) { b.setAttribute("aria-pressed", Number(b.dataset.period) === state.period); });
    });
  }

  function init() {
    applyTheme();
    $("themeBtn").addEventListener("click", function () {
      var order = ["system", "light", "dark"]; var cur = store.prefs.theme || "system";
      store.prefs.theme = order[(order.indexOf(cur) + 1) % 3]; saveStore(); applyTheme();
    });
    document.querySelectorAll("#views button").forEach(function (b) {
      b.addEventListener("click", function () { state.view = b.dataset.view; renderView(); saveHash(); });
    });
    document.querySelectorAll(".seg button").forEach(function (b) {
      b.addEventListener("click", function () { state.period = Number(b.dataset.period); store.prefs.period = state.period; saveStore(); loadPeriod(); });
    });
    ["fType", "fModel", "fDrug", "fMarker", "fDesign", "fSort", "fFace", "fH2H", "fWI", "fUnread", "fHidden", "fKo"].forEach(function (id) { $(id).addEventListener("change", renderList); });
    $("fSearch").addEventListener("input", renderList);
    $("cModel").addEventListener("change", renderConditions);
    ["gAxis", "gRef"].forEach(function (id) { $(id).addEventListener("change", renderGroups); });
    $("gSearch").addEventListener("input", renderGroups);
    $("cSearch").addEventListener("input", renderConditions);
    $("csvBtn").addEventListener("click", exportListCSV);
    $("condCsvBtn").addEventListener("click", exportCondCSV);
    $("printBtn").addEventListener("click", function () { window.print(); });
    $("bgSearch").addEventListener("input", renderBackground);
    $("bgSort").addEventListener("change", renderBackground);
    $("fDrug").addEventListener("change", renderHero);
    $("readAllBtn").addEventListener("click", function () { state.items.forEach(function (i) { store.read[i.id] = 1; }); saveStore(); renderBrief(); });
    $("exportBtn").addEventListener("click", exportFeedback);
    $("trendTableBtn").addEventListener("click", function () { trendShowTable = !trendShowTable; $("trendTableBtn").setAttribute("aria-pressed", trendShowTable); renderTrends(); });
    $("dateSelect").addEventListener("change", function (e) { state.endDate = e.target.value; loadPeriod(); });
    window.addEventListener("scroll", hideTip, { passive: true });
    window.addEventListener("hashchange", function () {
      var v = (location.hash || "").slice(1).split("/")[0];
      if (v && v !== state.view && $("view-" + v)) { state.view = v; renderView(); }
    });
    renderFeedbackStat();

    findBase().then(function (idx) {
      state.index = idx.days || [];
      state.site = idx.site || {};
      renderChrome();
      if (!state.index.length) {
        $("top").appendChild(emptyBox("아직 브리핑이 없습니다. python run.py --date today 로 첫 결과를 만드세요."));
        return;
      }
      var sel = $("dateSelect");
      state.index.forEach(function (d) {
        var c = d.counts || {}, n = (c.paper || 0) + (c.preprint || 0) + (c.trial || 0) + (c.patent || 0) + (c.product || 0);
        var o = el("option", null, d.date + " (" + n + ")"); o.value = d.date; sel.appendChild(o);
      });
      var h = (location.hash || "").slice(1).split("/");
      if (h[0] && $("view-" + h[0])) state.view = h[0];
      state.endDate = state.index.some(function (d) { return d.date === h[1]; }) ? h[1] : state.index[0].date;
      var p = Number(h[2]) || store.prefs.period || 30;
      state.period = [1, 7, 30, 90, 180].indexOf(p) >= 0 ? p : 30;
      sel.value = state.endDate;
      return loadPeriod();
    }).catch(function (e) {
      $("top").appendChild(emptyBox("데이터를 불러오지 못했습니다: " + e.message + " — glp1-radar 폴더에서 python -m http.server 로 열어 주세요."));
    });
  }

  init();
})();
