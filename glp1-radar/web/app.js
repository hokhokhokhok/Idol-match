/* GLP-1 × 뷰티 리서치 레이더 대시보드 — data/index.json, data/YYYY-MM-DD.json을 읽어 렌더 */
(function () {
  "use strict";

  var DATA_BASES = ["../data/", "data/"];
  var TYPE_LABEL = { paper: "논문", preprint: "프리프린트", trial: "임상시험", patent: "특허", product: "제품" };
  var SOURCE_LABEL = { pubmed: "PubMed", biorxiv: "bioRxiv", medrxiv: "medRxiv", clinicaltrials: "ClinicalTrials.gov" };
  var EVIDENCE_LABEL = { peer_reviewed: "피어리뷰", review: "리뷰", preprint: "프리프린트", clinical_trial: "임상 등록", conference_abstract: "학회 초록", news: "뉴스" };
  var MARKER_LABEL = { COL: "COL", MMP: "MMP", SIRT1: "SIRT1", SENESCENCE: "노화마커", ENERGY: "AMPK·mTOR·NAD+" };
  var NA = "명시 없음";
  var STORE_KEY = "glp1radar.v1";

  var state = { base: null, index: [], day: null, tab: "ALL", cache: {} };
  var $ = function (id) { return document.getElementById(id); };

  // ---------- localStorage (try/catch) ----------
  function loadStore() {
    try {
      var raw = window.localStorage.getItem(STORE_KEY);
      var s = raw ? JSON.parse(raw) : {};
      return { star: s.star || {}, hide: s.hide || {}, memo: s.memo || {} };
    } catch (e) {
      return { star: {}, hide: {}, memo: {} };
    }
  }
  var store = loadStore();
  function saveStore() {
    try { window.localStorage.setItem(STORE_KEY, JSON.stringify(store)); } catch (e) { /* 저장 불가 환경: 세션 동안만 유지 */ }
    renderFeedbackStat();
  }

  // ---------- 데이터 로딩 ----------
  function fetchJSON(path) {
    return fetch(path, { cache: "no-cache" }).then(function (r) {
      if (!r.ok) throw new Error(r.status + " " + path);
      return r.json();
    });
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

  // ---------- 헬퍼 ----------
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function scoreClass(s, th) { return s >= th ? "high" : s >= th - 15 ? "mid" : ""; }
  function modelLabel(m) { return (state.day && state.day.model_labels && state.day.model_labels[m]) || m; }
  function axisName(a) { return (state.day && state.day.axes && state.day.axes[a] && state.day.axes[a].name) || a; }
  function itemText(it) {
    return [it.title, it.summary_ko, it.implication, (it.key_findings || []).join(" "), it.journal, (it.drugs || []).join(" ")].join(" ").toLowerCase();
  }
  function fmtTime(iso) {
    if (!iso) return "";
    try {
      return new Date(iso).toLocaleString("ko-KR", { timeZone: "Asia/Seoul", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" });
    } catch (e) { return iso; }
  }

  // ---------- 카드 ----------
  function card(it) {
    var th = state.day.briefing_threshold || 60;
    var node = $("cardTpl").content.firstElementChild.cloneNode(true);
    node.dataset.id = it.id;
    if (store.hide[it.id]) node.classList.add("is-hidden");

    var sc = node.querySelector(".score");
    sc.textContent = it.score;
    sc.title = "관련도 " + it.score + "점";
    var c = scoreClass(it.score, th);
    if (c) sc.classList.add(c);

    var badges = node.querySelector(".badges");
    if (it.axis) {
      var ab = el("span", "badge axis", it.axis + " " + axisName(it.axis));
      badges.appendChild(ab);
    }
    badges.appendChild(el("span", "badge", TYPE_LABEL[it.type] || it.type));
    if (it.trial_status) badges.appendChild(el("span", "badge", it.trial_status));
    (it.models || []).forEach(function (m) { badges.appendChild(el("span", "badge", modelLabel(m))); });
    badges.appendChild(el("span", "badge", it.basis === "abstract_only" ? "초록 기반 요약" : "AI 요약 없음"));

    var star = node.querySelector(".star");
    function paintStar() { var on = !!store.star[it.id]; star.classList.toggle("on", on); star.textContent = on ? "★" : "☆"; star.setAttribute("aria-pressed", on); }
    paintStar();
    star.addEventListener("click", function () {
      if (store.star[it.id]) delete store.star[it.id];
      else store.star[it.id] = { date: state.day.date, axis: it.axis, score: it.score, title: it.title };
      saveStore(); paintStar();
      if (state.tab === "STAR") renderList();
    });
    var hide = node.querySelector(".hide");
    hide.textContent = store.hide[it.id] ? "복원" : "숨김";
    hide.addEventListener("click", function () {
      if (store.hide[it.id]) delete store.hide[it.id];
      else store.hide[it.id] = { date: state.day.date, axis: it.axis, score: it.score, title: it.title };
      saveStore(); renderAll();
    });

    node.querySelector(".summary").textContent = it.summary_ko || it.title;
    if (!it.summary_ko) node.querySelector(".summary").hidden = true;
    var a = node.querySelector(".title");
    a.textContent = it.title;
    a.href = it.url;
    var src = [SOURCE_LABEL[it.source] || it.source, it.journal, it.published, (it.authors || []).slice(0, 3).join(", ")].filter(Boolean).join(" · ");
    node.querySelector(".src").textContent = src;

    var ul = node.querySelector(".findings");
    (it.key_findings || []).forEach(function (f) { ul.appendChild(el("li", null, f)); });
    node.querySelector(".implication").textContent = it.implication ? "→ " + it.implication : "";

    var dl = node.querySelector(".cond dl");
    var cond = it.conditions || {};
    var b = it.score_breakdown || {};
    [
      ["모델", cond.model], ["세포주", cond.cell_line], ["약물·농도", cond.drug_dose], ["처리 시간", cond.duration],
      ["배지", cond.media], ["마커", (cond.markers || []).join(", ") || NA],
      ["약물 태그", (it.drugs || []).join(", ") || "-"],
      ["점수 근거", "축 " + (b.axis || 0) + " · 모델 " + (b.model || 0) + " · 마커 " + (b.marker || 0) + " · 근거 " + (b.evidence || 0) + " (" + (EVIDENCE_LABEL[it.evidence] || it.evidence) + ") · 신규성 " + (b.novelty || 0)]
    ].forEach(function (row) {
      dl.appendChild(el("dt", null, row[0]));
      dl.appendChild(el("dd", null, row[1] || NA));
    });

    var memo = node.querySelector(".memo");
    memo.value = store.memo[it.id] ? store.memo[it.id].text : "";
    memo.addEventListener("change", function () {
      var t = memo.value.trim();
      if (t) store.memo[it.id] = { date: state.day.date, title: it.title, text: t };
      else delete store.memo[it.id];
      saveStore();
    });
    return node;
  }

  function empty(msg) { return el("div", "empty", msg); }

  // ---------- 렌더 ----------
  function renderHeader() {
    var d = state.day;
    var counts = $("counts");
    counts.textContent = "";
    var c = d.counts || {};
    [["paper", "논문"], ["preprint", "프리프린트"], ["trial", "임상"], ["patent", "특허"], ["product", "제품"]].forEach(function (k) {
      var later = (k[0] === "patent" || k[0] === "product") && !c[k[0]];
      var chip = el("span", "chip" + (later ? " off" : ""));
      chip.appendChild(document.createTextNode(k[1] + " "));
      chip.appendChild(el("b", null, later ? "–" : String(c[k[0]] || 0)));
      counts.appendChild(chip);
    });
    var s = d.stats || {};
    $("meta").textContent = d.date + " 브리핑 · 마지막 갱신 " + fmtTime(d.generated_at) + " · 수집 " + (s.collected || 0) + "건 → 필터 통과 " + (s.passed_filter || 0) + " → 신규 " + (s.final || 0) + (d.ai_model ? " · AI " + (s.ai_summarized || 0) + "건 요약" : "");

    var banner = $("banner");
    var msgs = [];
    if (d.sample) msgs.push("샘플(픽스처) 데이터입니다. 실제 수집 결과가 아닙니다.");
    if (!d.ai_enabled) msgs.push("이 날짜는 AI 요약 없이 규칙 기반 점수만 계산됐습니다.");
    var per = s.per_source || {};
    Object.keys(per).forEach(function (k) { if (String(per[k]).indexOf("error") === 0) msgs.push((SOURCE_LABEL[k] || k) + " 수집 실패 (" + per[k] + ")"); });
    banner.hidden = !msgs.length;
    banner.textContent = msgs.join(" ");
  }

  function renderTop() {
    var d = state.day, th = d.briefing_threshold || 60;
    var items = d.items.filter(function (i) { return !store.hide[i.id]; });
    var top = items.filter(function (i) { return i.score >= th; }).slice(0, 5);
    var box = $("top");
    box.textContent = "";
    $("topHint").textContent = th + "점 이상 상위 5건" + (top.length < 5 ? " — 오늘은 " + top.length + "건" : "");
    if (!top.length) box.appendChild(empty(th + "점 이상 항목이 없습니다. 아래 축별 목록을 확인하세요."));
    top.forEach(function (it) { box.appendChild(card(it)); });
  }

  function renderTabs() {
    var d = state.day, tabs = $("tabs");
    tabs.textContent = "";
    var visible = d.items.filter(function (i) { return !store.hide[i.id]; });
    var defs = [["ALL", "전체", visible.length]];
    Object.keys(d.axes || {}).forEach(function (a) {
      defs.push([a, a + " " + d.axes[a].name, visible.filter(function (i) { return i.axis === a; }).length]);
    });
    defs.push(["STAR", "★ 별표", Object.keys(store.star).length]);
    defs.forEach(function (t) {
      var b = el("button", "tab");
      b.type = "button";
      b.setAttribute("role", "tab");
      b.setAttribute("aria-selected", state.tab === t[0]);
      b.appendChild(document.createTextNode(t[1]));
      b.appendChild(el("span", "n", String(t[2])));
      b.addEventListener("click", function () { state.tab = t[0]; renderTabs(); renderList(); });
      tabs.appendChild(b);
    });
    var q = state.tab.length === 1 && d.axes[state.tab] ? "핵심 질문: " + d.axes[state.tab].question : "";
    $("axisQuestion").textContent = q;
  }

  function fillFilterOptions() {
    var d = state.day;
    var models = {}, drugs = {};
    d.items.forEach(function (i) {
      (i.models || []).forEach(function (m) { models[m] = 1; });
      (i.drugs || []).forEach(function (x) { drugs[x] = 1; });
    });
    function fill(sel, values, label) {
      var cur = sel.value;
      while (sel.options.length > 1) sel.remove(1);
      Object.keys(values).sort().forEach(function (v) { var o = el("option", null, label(v)); o.value = v; sel.appendChild(o); });
      sel.value = values[cur] ? cur : "";
    }
    fill($("fModel"), models, modelLabel);
    fill($("fDrug"), drugs, function (v) { return v; });
  }

  function filtered() {
    var d = state.day;
    var t = $("fType").value, m = $("fModel").value, dr = $("fDrug").value, mk = $("fMarker").value;
    var q = $("fSearch").value.trim().toLowerCase(), showHidden = $("fHidden").checked;
    return d.items.filter(function (i) {
      if (state.tab === "STAR") { if (!store.star[i.id]) return false; }
      else if (state.tab !== "ALL" && i.axis !== state.tab) return false;
      if (!showHidden && store.hide[i.id]) return false;
      if (t && i.type !== t) return false;
      if (m && (i.models || []).indexOf(m) < 0) return false;
      if (dr && (i.drugs || []).indexOf(dr) < 0) return false;
      if (mk && (i.marker_groups || []).indexOf(mk) < 0) return false;
      if (q && itemText(i).indexOf(q) < 0) return false;
      return true;
    });
  }

  function renderList() {
    var box = $("list");
    box.textContent = "";
    var items = filtered();
    if (!items.length) box.appendChild(empty(state.tab === "STAR" ? "이 날짜에 별표한 항목이 없습니다." : "조건에 맞는 항목이 없습니다."));
    items.forEach(function (it) { box.appendChild(card(it)); });
  }

  function renderConditions() {
    var tb = $("condTable").querySelector("tbody");
    tb.textContent = "";
    var rows = state.day.items.filter(function (i) {
      var c = i.conditions || {};
      if (store.hide[i.id] || i.basis !== "abstract_only") return false;
      return [c.cell_line, c.drug_dose, c.duration, c.media].some(function (v) { return v && v !== NA; });
    });
    if (!rows.length) {
      var tr = el("tr"); var td = el("td", "na", "추출된 실험 조건이 없습니다 (AI 요약이 있는 항목만 표시)."); td.colSpan = 7; tr.appendChild(td); tb.appendChild(tr);
      return;
    }
    rows.forEach(function (i) {
      var c = i.conditions || {};
      var tr = el("tr");
      tr.appendChild(el("td", "num", String(i.score)));
      var tdT = el("td"); var a = el("a", null, i.summary_ko || i.title); a.href = i.url; a.target = "_blank"; a.rel = "noopener"; tdT.appendChild(a); tr.appendChild(tdT);
      [[c.model, c.cell_line].filter(function (v) { return v && v !== NA; }).join(" / ") || NA, c.drug_dose, c.duration, c.media, (c.markers || []).join(", ") || NA].forEach(function (v) {
        tr.appendChild(el("td", v && v !== NA ? null : "na", v || NA));
      });
      tb.appendChild(tr);
    });
  }

  function renderFeedbackStat() {
    $("fbStat").textContent = "별표 " + Object.keys(store.star).length + " · 숨김 " + Object.keys(store.hide).length + " · 메모 " + Object.keys(store.memo).length;
  }

  function renderAll() {
    renderHeader(); renderTop(); renderTabs(); fillFilterOptions(); renderList(); renderConditions(); renderFeedbackStat();
  }

  // ---------- 아카이브 검색 ----------
  function archiveSearch() {
    var q = $("archQuery").value.trim().toLowerCase();
    var out = $("archResults");
    out.textContent = "";
    if (!q) return;
    out.appendChild(el("div", "hint", "검색 중…"));
    var dates = state.index.slice(0, 90).map(function (d) { return d.date; });
    Promise.all(dates.map(function (d) { return loadDay(d).catch(function () { return null; }); })).then(function (days) {
      out.textContent = "";
      var hits = [];
      days.forEach(function (day) {
        if (!day) return;
        day.items.forEach(function (i) { if (itemText(i).indexOf(q) >= 0) hits.push({ day: day.date, it: i }); });
      });
      if (!hits.length) { out.appendChild(empty("‘" + q + "’ 결과가 없습니다 (최근 " + dates.length + "일)")); return; }
      hits.sort(function (a, b) { return b.it.score - a.it.score; });
      hits.slice(0, 50).forEach(function (h) {
        var row = el("div", "row");
        var a = el("a", null, h.it.summary_ko || h.it.title); a.href = h.it.url; a.target = "_blank"; a.rel = "noopener";
        row.appendChild(a);
        var small = el("small", null, h.day + " · " + h.it.score + "점 · 축 " + h.it.axis + " · " + h.it.title + " ");
        var go = el("button", null, "그날 브리핑 보기"); go.type = "button";
        go.addEventListener("click", function () { $("dateSelect").value = h.day; selectDate(h.day); window.scrollTo(0, 0); });
        small.appendChild(go);
        row.appendChild(small);
        out.appendChild(row);
      });
    });
  }

  // ---------- 피드백 내보내기 ----------
  function exportFeedback() {
    var payload = { exported_at: new Date().toISOString(), starred: store.star, hidden: store.hide, memos: store.memo };
    var blob = new Blob([JSON.stringify(payload, null, 1)], { type: "application/json" });
    var a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "glp1-radar-feedback-" + new Date().toISOString().slice(0, 10) + ".json";
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
  }

  // ---------- 시작 ----------
  function selectDate(date) {
    return loadDay(date).then(function (d) {
      state.day = d;
      try { history.replaceState(null, "", "#" + date); } catch (e) { /* noop */ }
      renderAll();
    }).catch(function (e) {
      $("list").textContent = ""; $("list").appendChild(empty("불러오기 실패: " + e.message));
    });
  }

  function init() {
    ["fType", "fModel", "fDrug", "fMarker", "fHidden"].forEach(function (id) { $(id).addEventListener("change", renderList); });
    $("fSearch").addEventListener("input", renderList);
    $("archBtn").addEventListener("click", archiveSearch);
    $("archQuery").addEventListener("keydown", function (e) { if (e.key === "Enter") archiveSearch(); });
    $("exportBtn").addEventListener("click", exportFeedback);
    $("dateSelect").addEventListener("change", function (e) { selectDate(e.target.value); });
    renderFeedbackStat();

    findBase().then(function (idx) {
      state.index = idx.days || [];
      var sel = $("dateSelect");
      if (!state.index.length) {
        $("top").appendChild(empty("아직 브리핑이 없습니다. python run.py --date today 로 첫 결과를 만드세요."));
        return;
      }
      state.index.forEach(function (d) {
        var c = d.counts || {}, n = (c.paper || 0) + (c.preprint || 0) + (c.trial || 0) + (c.patent || 0) + (c.product || 0);
        var o = el("option", null, d.date + " (" + n + "건)"); o.value = d.date; sel.appendChild(o);
      });
      var want = (location.hash || "").slice(1);
      var date = state.index.some(function (d) { return d.date === want; }) ? want : state.index[0].date;
      sel.value = date;
      return selectDate(date);
    }).catch(function (e) {
      $("top").appendChild(empty("데이터를 불러오지 못했습니다: " + e.message + " — glp1-radar 폴더에서 python -m http.server 로 열어 주세요."));
    });
  }

  init();
})();
