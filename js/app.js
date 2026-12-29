/* 권리도움센터 — 앱 로직 (100% 브라우저 로컬 · 외부 전송 없음) */
(function () {
  "use strict";

  var DATA = window.RHC;
  if (!DATA) { return; }

  var DISCLAIMER = "본 서비스는 일반적인 법률정보 제공과 사실관계 정리를 돕는 도구이며, 법률전문가의 확정적인 판단이나 법률상담·대리가 아닙니다.";
  var LS_SETTINGS = "rhc.settings.v1";
  var LS_DOC = "rhc.doc.v1";
  var TABS = ["home", "dictionary", "doc", "orgs", "resources"];
  var TAB_TITLES = {
    home: "홈 · 소개",
    dictionary: "쉬운 법률사전",
    doc: "문서 작성 도우미",
    orgs: "무료 법률지원기관",
    resources: "권리정보 자료실"
  };
  var FIELD_BADGE = {
    "형사": "badge-criminal",
    "민사": "badge-civil",
    "노동": "badge-labor",
    "행정": "badge-admin",
    "장애·생활": "badge-life"
  };
  var ORG_BADGE = {
    "법률상담·소송": "badge-civil",
    "장애·인권": "badge-life",
    "노동": "badge-labor",
    "소비자·금융": "badge-admin",
    "범죄피해": "badge-criminal",
    "주거": "badge-life",
    "행정": "badge-admin"
  };

  var $ = function (sel, root) { return (root || document).querySelector(sel); };
  var $$ = function (sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); };

  var state = {
    tab: "home",
    dict: { query: "", field: "전체" },
    org: { cat: "전체" },
    res: { active: "disability" },
    settings: { large: false, contrast: false },
    doc: null,
    editingId: null,
    autoTimer: null,
    toastTimer: null
  };

  /* ───────────────────────── 공통 도구 ───────────────────────── */
  function esc(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function escapeRegExp(s) {
    return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  }

  /* 검색어를 <mark>로 강조 (먼저 escape 후 안전하게 치환) */
  function highlight(text, query) {
    var safe = esc(text);
    var q = (query || "").trim();
    if (!q) { return safe; }
    var tokens = q.split(/\s+/).filter(function (t) { return t.length > 0; })
      .sort(function (a, b) { return b.length - a.length; })
      .map(function (t) { return esc(t); })
      .filter(function (t, i, arr) { return arr.indexOf(t) === i; });
    tokens.forEach(function (tk) {
      var re = new RegExp(escapeRegExp(tk), "gi");
      safe = safe.replace(re, function (m) { return "<mark>" + m + "</mark>"; });
    });
    return safe;
  }

  function uid() {
    return "e" + Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
  }

  function pad2(n) { return (n < 10 ? "0" : "") + n; }

  function parseDT(dt) {
    var m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(String(dt || ""));
    if (!m) { return null; }
    return { y: +m[1], mo: +m[2], d: +m[3], h: +m[4], mi: +m[5], wd: new Date(+m[1], +m[2] - 1, +m[3]).getDay() };
  }

  var WEEKDAYS = ["일", "월", "화", "수", "목", "금", "토"];

  function formatDateTime(dt) {
    var p = parseDT(dt);
    if (!p) { return String(dt || "날짜 미상"); }
    return p.y + "년 " + p.mo + "월 " + p.d + "일 (" + WEEKDAYS[p.wd] + ") " + pad2(p.h) + ":" + pad2(p.mi);
  }

  function formatDateShort(dt) {
    var p = parseDT(dt);
    if (!p) { return ""; }
    return p.y + "년 " + p.mo + "월 " + p.d + "일";
  }

  function todayKorean() {
    var now = new Date();
    return now.getFullYear() + "년 " + (now.getMonth() + 1) + "월 " + now.getDate() + "일";
  }

  function todayISO() {
    var now = new Date();
    return now.getFullYear() + "-" + pad2(now.getMonth() + 1) + "-" + pad2(now.getDate());
  }

  function toast(message, type) {
    var el = $("#toast");
    if (!el) { return; }
    el.textContent = message;
    el.className = "toast show" + (type === "error" ? " error" : "");
    if (state.toastTimer) { clearTimeout(state.toastTimer); }
    state.toastTimer = setTimeout(function () {
      el.className = "toast" + (type === "error" ? " error" : "");
    }, 3200);
  }

  function readJSON(key, fallback) {
    try {
      var raw = window.localStorage.getItem(key);
      if (!raw) { return fallback; }
      var parsed = JSON.parse(raw);
      return parsed == null ? fallback : parsed;
    } catch (err) {
      return fallback;
    }
  }

  function writeJSON(key, value) {
    try {
      window.localStorage.setItem(key, JSON.stringify(value));
      return true;
    } catch (err) {
      return false;
    }
  }

  /* ───────────────────────── 접근성 설정 ───────────────────────── */
  function loadSettings() {
    var s = readJSON(LS_SETTINGS, {});
    state.settings.large = !!(s && s.large);
    state.settings.contrast = !!(s && s.contrast);
  }

  function applySettings() {
    var html = document.documentElement;
    if (state.settings.large) { html.setAttribute("data-fontsize", "large"); }
    else { html.removeAttribute("data-fontsize"); }
    if (state.settings.contrast) { html.setAttribute("data-contrast", "high"); }
    else { html.removeAttribute("data-contrast"); }
    var b1 = $("#btn-large-text");
    var b2 = $("#btn-contrast");
    if (b1) { b1.setAttribute("aria-pressed", state.settings.large ? "true" : "false"); }
    if (b2) { b2.setAttribute("aria-pressed", state.settings.contrast ? "true" : "false"); }
  }

  function initSettings() {
    loadSettings();
    applySettings();
    var b1 = $("#btn-large-text");
    var b2 = $("#btn-contrast");
    if (b1) {
      b1.addEventListener("click", function () {
        state.settings.large = !state.settings.large;
        applySettings();
        writeJSON(LS_SETTINGS, state.settings);
        toast(state.settings.large ? "큰 글씨를 켰습니다." : "큰 글씨를 껐습니다.");
      });
    }
    if (b2) {
      b2.addEventListener("click", function () {
        state.settings.contrast = !state.settings.contrast;
        applySettings();
        writeJSON(LS_SETTINGS, state.settings);
        toast(state.settings.contrast ? "고대비 화면을 켰습니다." : "고대비 화면을 껐습니다.");
      });
    }
  }

  /* ───────────────────────── 탭 전환 ───────────────────────── */
  function activateTab(name, opts) {
    opts = opts || {};
    if (TABS.indexOf(name) === -1) { name = "home"; }
    state.tab = name;
    TABS.forEach(function (t) {
      var btn = document.getElementById("tab-" + t);
      var panel = document.getElementById("panel-" + t);
      var on = t === name;
      if (btn) {
        btn.setAttribute("aria-selected", on ? "true" : "false");
        btn.tabIndex = on ? 0 : -1;
      }
      if (panel) { panel.hidden = !on; }
    });
    document.title = (name === "home" ? "권리도움센터" : TAB_TITLES[name] + " | 권리도움센터") +
      " — 무료 법률정보·권리정보 지원";
    if (!opts.noHash) {
      try { window.history.replaceState(null, "", "#" + name); }
      catch (err) { /* file:// 등에서 실패해도 동작에는 영향 없음 */ }
    }
    if (opts.scroll !== false) {
      window.scrollTo(0, 0);
    }
  }

  function initTabs() {
    var list = $("#main-tabs");
    if (!list) { return; }
    var tabs = $$('[role="tab"]', list);
    tabs.forEach(function (btn, idx) {
      btn.addEventListener("click", function () {
        activateTab(btn.getAttribute("data-tab"));
      });
      btn.addEventListener("keydown", function (e) {
        var next = null;
        if (e.key === "ArrowRight") { next = (idx + 1) % tabs.length; }
        else if (e.key === "ArrowLeft") { next = (idx - 1 + tabs.length) % tabs.length; }
        else if (e.key === "Home") { next = 0; }
        else if (e.key === "End") { next = tabs.length - 1; }
        else if (e.key === "Enter" || e.key === " ") { e.preventDefault(); activateTab(btn.getAttribute("data-tab")); return; }
        if (next !== null) {
          e.preventDefault();
          tabs[next].focus();
          activateTab(tabs[next].getAttribute("data-tab"));
        }
      });
    });
    window.addEventListener("hashchange", function () {
      var h = (window.location.hash || "").replace(/^#/, "");
      if (TABS.indexOf(h) !== -1 && h !== state.tab) {
        activateTab(h, { noHash: true, scroll: false });
      }
    });
    var initial = (window.location.hash || "").replace(/^#/, "");
    activateTab(TABS.indexOf(initial) !== -1 ? initial : "home", { noHash: true, scroll: false });
  }

  /* ───────────────────────── 쉬운 법률사전 ───────────────────────── */
  function dictCounts() {
    var counts = { "전체": DATA.DICTIONARY.length };
    DATA.FIELDS.forEach(function (f) { counts[f] = 0; });
    DATA.DICTIONARY.forEach(function (d) { counts[d.field] = (counts[d.field] || 0) + 1; });
    return counts;
  }

  function renderDictFields() {
    var box = $("#dict-fields");
    if (!box) { return; }
    var counts = dictCounts();
    var chips = ["전체"].concat(DATA.FIELDS).map(function (f) {
      var on = state.dict.field === f;
      return '<button type="button" class="chip" data-field="' + esc(f) + '" aria-pressed="' + (on ? "true" : "false") + '">' +
        esc(f) + ' <span class="chip-count">' + (counts[f] || 0) + '</span></button>';
    });
    box.innerHTML = chips.join("");
  }

  function filterTerms() {
    var q = state.dict.query.trim().toLowerCase();
    var tokens = q.split(/\s+/).filter(function (t) { return t.length > 0; });
    return DATA.DICTIONARY.filter(function (d) {
      if (state.dict.field !== "전체" && d.field !== state.dict.field) { return false; }
      if (!tokens.length) { return true; }
      var hay = [d.term, d.summary, d.easy, d.tip, d.source, d.keywords || "", d.field].join(" ").toLowerCase();
      return tokens.every(function (t) { return hay.indexOf(t) !== -1; });
    });
  }

  function termCardHTML(d, q) {
    var badge = FIELD_BADGE[d.field] || "badge-civil";
    return '<article class="term-card" id="term-' + esc(d.id) + '" data-id="' + esc(d.id) + '" data-field="' + esc(d.field) + '">' +
      '<div class="term-top"><span class="field-badge ' + badge + '">' + esc(d.field) + '</span></div>' +
      '<h3 class="term-title">' + highlight(d.term, q) + '</h3>' +
      '<p class="term-summary">' + highlight(d.summary, q) + '</p>' +
      '<p class="term-easy">' + highlight(d.easy, q) + '</p>' +
      '<div class="tip-box"><strong>실무 팁</strong>' + highlight(d.tip, q) + '</div>' +
      '<p class="term-source"><strong>근거</strong> · ' + esc(d.source) + '</p>' +
      '</article>';
  }

  function applyDict() {
    var grid = $("#term-grid");
    var empty = $("#dict-empty");
    var status = $("#dict-status");
    var clearBtn = $("#dict-clear");
    if (!grid) { return; }
    var q = state.dict.query.trim();
    var list = filterTerms();
    grid.innerHTML = list.map(function (d) { return termCardHTML(d, q); }).join("");
    grid.hidden = list.length === 0;
    if (empty) { empty.hidden = list.length !== 0; }
    if (clearBtn) { clearBtn.hidden = q.length === 0; }
    if (status) {
      var parts = [];
      parts.push("전체 " + DATA.DICTIONARY.length + "개 용어");
      if (state.dict.field !== "전체") { parts.push("분야: " + state.dict.field); }
      if (q) { parts.push("검색어: \"" + q + "\""); }
      status.textContent = parts.join(" · ") + " → " + list.length + "개를 보여 드립니다.";
    }
    renderDictFields();
  }

  function setDictSearch(term) {
    state.dict.query = String(term || "");
    state.dict.field = "전체";
    var input = $("#dict-search");
    if (input) { input.value = state.dict.query; }
    applyDict();
    activateTab("dictionary");
    var exact = DATA.DICTIONARY.filter(function (d) { return d.term === state.dict.query; })[0];
    if (exact) {
      var card = document.getElementById("term-" + exact.id);
      if (card) {
        if (typeof card.scrollIntoView === "function") { card.scrollIntoView({ block: "start" }); }
        card.classList.add("term-hit");
        setTimeout(function () { card.classList.remove("term-hit"); }, 1600);
      }
    } else if (input) {
      input.focus();
    }
  }

  function initDictionary() {
    var input = $("#dict-search");
    var clearBtn = $("#dict-clear");
    var chips = $("#dict-fields");
    var reset = $("#dict-reset");
    if (input) {
      input.addEventListener("input", function () {
        state.dict.query = input.value;
        applyDict();
      });
    }
    if (clearBtn) {
      clearBtn.addEventListener("click", function () {
        state.dict.query = "";
        if (input) { input.value = ""; input.focus(); }
        applyDict();
      });
    }
    if (chips) {
      chips.addEventListener("click", function (e) {
        var btn = e.target.closest ? e.target.closest("button[data-field]") : null;
        if (!btn) { return; }
        state.dict.field = btn.getAttribute("data-field");
        applyDict();
      });
    }
    if (reset) {
      reset.addEventListener("click", function () {
        state.dict.query = "";
        state.dict.field = "전체";
        if (input) { input.value = ""; input.focus(); }
        applyDict();
      });
    }
    applyDict();
  }

  /* ───────────────────────── 무료 법률지원기관 ───────────────────────── */
  function renderOrgFilters() {
    var box = $("#org-filters");
    if (!box) { return; }
    var cats = ["전체"].concat(DATA.ORG_CATEGORIES);
    box.innerHTML = cats.map(function (c) {
      var n = c === "전체" ? DATA.ORGS.length : DATA.ORGS.filter(function (o) { return o.category === c; }).length;
      var on = state.org.cat === c;
      return '<button type="button" class="chip" data-cat="' + esc(c) + '" aria-pressed="' + (on ? "true" : "false") + '">' +
        esc(c) + ' <span class="chip-count">' + n + '</span></button>';
    }).join("");
  }

  function renderQuickHelp() {
    var box = $("#quick-help");
    if (!box) { return; }
    box.innerHTML = DATA.QUICK_HELP.map(function (q) {
      return '<button type="button" class="chip" data-quick-cat="' + esc(q.cat) + '">' + esc(q.label) + '</button>';
    }).join("");
  }

  function telHref(phone) { return "tel:" + String(phone || "").replace(/[^0-9+]/g, ""); }

  function orgCardHTML(o) {
    var badge = ORG_BADGE[o.category] || "badge-civil";
    var html = '<article class="org-card" id="org-' + esc(o.id) + '" data-cat="' + esc(o.category) + '">' +
      '<div class="org-top"><span class="field-badge ' + badge + '">' + esc(o.category) + '</span></div>' +
      '<h3 class="org-name">' + esc(o.name) + '</h3>' +
      '<p class="org-what">' + esc(o.what) + '</p>' +
      '<div class="org-phone-row">' +
        '<a class="org-phone" href="' + esc(telHref(o.phone)) + '" aria-label="' + esc(o.name + " 전화 " + o.phone) + '">' +
          '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2z"/></svg>' +
          '<span>' + esc(o.phone) + '</span>' +
        '</a>';
    if (o.altPhone) {
      html += '<a class="org-alt" href="' + esc(telHref(o.altPhone)) + '">' + esc(o.altLabel || "추가 전화") + '</a>';
    }
    html += '</div>' +
      '<p class="org-meta">' + esc(o.hours) + '</p>' +
      '<p class="org-note">' + esc(o.note) + '</p>';
    if (o.regions && o.regions.length) {
      html += '<details class="org-regions"><summary>지역 장애인권익옹호기관 전화번호 보기 (' + o.regions.length + '곳)</summary>' +
        '<table class="region-table"><caption class="sr-only">지역별 장애인권익옹호기관 전화번호</caption>' +
        '<thead><tr><th scope="col">지역</th><th scope="col">기관명</th><th scope="col">전화</th></tr></thead><tbody>' +
        o.regions.map(function (r) {
          return '<tr><td>' + esc(r.region) + '</td><td>' + esc(r.name) + '</td><td><a href="' + esc(telHref(r.phone)) + '">' + esc(r.phone) + '</a></td></tr>';
        }).join("") +
        '</tbody></table></details>';
    }
    html += '<a class="org-link" href="' + esc(o.url) + '" target="_blank" rel="noopener noreferrer">공식 홈페이지 열기 <span aria-hidden="true">↗</span></a>';
    html += '</article>';
    return html;
  }

  function applyOrgFilter() {
    var grid = $("#org-grid");
    var empty = $("#org-empty");
    var status = $("#org-status");
    if (!grid) { return; }
    var list = DATA.ORGS.filter(function (o) {
      return state.org.cat === "전체" || o.category === state.org.cat;
    });
    grid.innerHTML = list.map(orgCardHTML).join("");
    grid.hidden = list.length === 0;
    if (empty) { empty.hidden = list.length !== 0; }
    if (status) {
      status.textContent = "전체 " + DATA.ORGS.length + "개 기관" +
        (state.org.cat !== "전체" ? " · 분야: " + state.org.cat : "") +
        " → " + list.length + "개를 보여 드립니다.";
    }
    renderOrgFilters();
  }

  function setOrgCat(cat) {
    state.org.cat = cat || "전체";
    applyOrgFilter();
  }

  function initOrgs() {
    renderQuickHelp();
    var filters = $("#org-filters");
    var quick = $("#quick-help");
    if (filters) {
      filters.addEventListener("click", function (e) {
        var btn = e.target.closest ? e.target.closest("button[data-cat]") : null;
        if (!btn) { return; }
        setOrgCat(btn.getAttribute("data-cat"));
      });
    }
    if (quick) {
      quick.addEventListener("click", function (e) {
        var btn = e.target.closest ? e.target.closest("button[data-quick-cat]") : null;
        if (!btn) { return; }
        setOrgCat(btn.getAttribute("data-quick-cat"));
        var grid = $("#org-grid");
        if (grid && typeof grid.scrollIntoView === "function") {
          grid.scrollIntoView({ block: "start", behavior: "auto" });
        }
        toast("'" + btn.textContent + "'에 맞는 기관을 보여 드립니다.");
      });
    }
    var reset = $("#org-reset");
    if (reset) {
      reset.addEventListener("click", function () { setOrgCat("전체"); });
    }
    applyOrgFilter();
  }

  /* ───────────────────────── 권리정보 자료실 ───────────────────────── */
  function orgById(id) {
    return DATA.ORGS.filter(function (o) { return o.id === id; })[0];
  }

  function resMenuHTML() {
    return DATA.RESOURCES.map(function (r) {
      var on = r.id === state.res.active;
      return '<button type="button" role="tab" id="res-tab-' + esc(r.id) + '" aria-controls="res-panel" aria-selected="' + (on ? "true" : "false") + '" tabindex="' + (on ? "0" : "-1") + '" data-res="' + esc(r.id) + '">' +
        '<span>' + esc(r.title) + '</span><small>' + esc(r.category) + '</small></button>';
    }).join("");
  }

  function renderResource(id) {
    var r = DATA.RESOURCES.filter(function (x) { return x.id === id; })[0] || DATA.RESOURCES[0];
    state.res.active = r.id;
    var panel = $("#res-panel");
    if (!panel) { return; }
    var orgsHtml = r.orgs.map(function (oid) {
      var o = orgById(oid);
      if (!o) { return ""; }
      return '<li><strong>' + esc(o.name) + '</strong>' +
        '<span class="org-phone-row">' +
        '<a class="org-phone" href="' + esc(telHref(o.phone)) + '" aria-label="' + esc(o.name + " 전화 " + o.phone) + '">' +
        '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2z"/></svg>' +
        '<span>' + esc(o.phone) + '</span></a>' +
        '<a class="org-link" href="' + esc(o.url) + '" target="_blank" rel="noopener noreferrer">홈페이지 <span aria-hidden="true">↗</span></a>' +
        '</span></li>';
    }).join("");

    panel.setAttribute("aria-labelledby", "res-tab-" + r.id);
    panel.innerHTML =
      '<p class="kicker">권리정보 자료실 · ' + esc(r.category) + '</p>' +
      '<h2 id="res-title">' + esc(r.title) + '</h2>' +
      '<p class="res-lead">' + esc(r.summary) + '</p>' +

      '<section class="res-block" aria-labelledby="res-when-h">' +
        '<h3 id="res-when-h">이런 때 필요해요</h3>' +
        '<ul class="res-when">' + r.when.map(function (w) { return '<li>' + esc(w) + '</li>'; }).join("") + '</ul>' +
      '</section>' +

      '<section class="res-block" aria-labelledby="res-steps-h">' +
        '<h3 id="res-steps-h">단계별로 이렇게 하세요</h3>' +
        '<ol class="res-steps">' + r.steps.map(function (s, i) {
          return '<li class="res-step"><span class="res-step-num" aria-hidden="true">' + (i + 1) + '</span>' +
            '<div><h4>' + esc(s.title) + '</h4><p>' + esc(s.body) + '</p></div></li>';
        }).join("") + '</ol>' +
      '</section>' +

      '<section class="res-block" aria-labelledby="res-check-h">' +
        '<h3 id="res-check-h">꼭 챙길 체크리스트</h3>' +
        '<ul class="res-checklist">' + r.checklist.map(function (c) { return '<li>' + esc(c) + '</li>'; }).join("") + '</ul>' +
      '</section>' +

      '<section class="res-block" aria-labelledby="res-terms-h">' +
        '<h3 id="res-terms-h">관련 용어 — 눌러서 쉬운 법률사전에서 보기</h3>' +
        '<div class="res-term-row">' + r.terms.map(function (t) {
          return '<button type="button" class="res-term" data-term="' + esc(t) + '">' + esc(t) + '</button>';
        }).join("") + '</div>' +
      '</section>' +

      '<section class="res-block" aria-labelledby="res-orgs-h">' +
        '<h3 id="res-orgs-h">관련 기관</h3>' +
        '<ul class="res-org-list">' + orgsHtml + '</ul>' +
      '</section>' +

      '<div class="res-actions">' +
        '<button type="button" class="btn btn-primary" data-goto-tab="doc">이 내용으로 문서 초안 만들기</button>' +
        '<button type="button" class="btn btn-outline" data-goto-org="전체">무료 법률지원기관 전체 보기</button>' +
      '</div>' +
      '<p class="res-source">근거 · ' + esc(r.source) + '. 법령은 바뀔 수 있으니 국가법령정보센터(law.go.kr)에서 최신 내용을 확인하세요.</p>';

    var menu = $("#res-tabs");
    if (menu) { menu.innerHTML = resMenuHTML(); }
  }

  function selectResource(id, focus) {
    renderResource(id);
    var tabs = $$('#res-tabs [role="tab"]');
    var activeBtn = null;
    tabs.forEach(function (btn) {
      var on = btn.getAttribute("data-res") === state.res.active;
      btn.setAttribute("aria-selected", on ? "true" : "false");
      btn.tabIndex = on ? 0 : -1;
      if (on) { activeBtn = btn; }
    });
    if (focus && activeBtn) { activeBtn.focus(); }
    return activeBtn;
  }

  function initResources() {
    var menu = $("#res-tabs");
    var panel = $("#res-panel");
    if (!menu || !panel) { return; }
    renderResource(state.res.active);

    menu.addEventListener("click", function (e) {
      var btn = e.target.closest ? e.target.closest('button[data-res]') : null;
      if (!btn) { return; }
      selectResource(btn.getAttribute("data-res"), true);
    });
    menu.addEventListener("keydown", function (e) {
      var tabs = $$('[role="tab"]', menu);
      var cur = tabs.indexOf(document.activeElement);
      if (cur === -1) { return; }
      var next = null;
      if (e.key === "ArrowDown" || e.key === "ArrowRight") { next = (cur + 1) % tabs.length; }
      else if (e.key === "ArrowUp" || e.key === "ArrowLeft") { next = (cur - 1 + tabs.length) % tabs.length; }
      else if (e.key === "Home") { next = 0; }
      else if (e.key === "End") { next = tabs.length - 1; }
      if (next !== null) {
        e.preventDefault();
        selectResource(tabs[next].getAttribute("data-res"), true);
      }
    });
    panel.addEventListener("click", function (e) {
      var termBtn = e.target.closest ? e.target.closest("button[data-term]") : null;
      if (termBtn) { setDictSearch(termBtn.getAttribute("data-term")); }
    });
  }

  /* ───────────────────────── 문서 작성 도우미 ───────────────────────── */
  function defaultRequest(tplId) {
    return DATA.TEMPLATES[tplId].requestDefault;
  }

  function blankDoc() {
    return {
      template: "statement",
      title: DATA.TEMPLATES.statement.name,
      titleCustom: false,
      author: "",
      phone: "",
      address: "",
      recipient: "",
      party: "",
      claim: "",
      request: defaultRequest("statement"),
      timeline: []
    };
  }

  function sanitizeDoc(raw) {
    var base = blankDoc();
    if (!raw || typeof raw !== "object") { return base; }
    var tplId = DATA.TEMPLATES[raw.template] ? raw.template : "statement";
    var out = blankDoc();
    out.template = tplId;
    var str = function (v) { return typeof v === "string" ? v : (v == null ? "" : String(v)); };
    out.title = str(raw.title) || DATA.TEMPLATES[tplId].name;
    out.titleCustom = !!raw.titleCustom;
    out.author = str(raw.author);
    out.phone = str(raw.phone);
    out.address = str(raw.address);
    out.recipient = str(raw.recipient);
    out.party = str(raw.party);
    out.claim = str(raw.claim);
    out.request = str(raw.request);
    if (typeof raw.request !== "string") { out.request = defaultRequest(tplId); }
    out.timeline = Array.isArray(raw.timeline) ? raw.timeline.filter(function (it) {
      return it && typeof it === "object";
    }).map(function (it) {
      return {
        id: str(it.id) || uid(),
        datetime: str(it.datetime),
        place: str(it.place),
        persons: str(it.persons),
        content: str(it.content),
        evidence: str(it.evidence)
      };
    }) : [];
    sortTimeline(out.timeline);
    return out;
  }

  function sortTimeline(list) {
    list.sort(function (a, b) {
      var x = a.datetime || "9999-99-99T99:99";
      var y = b.datetime || "9999-99-99T99:99";
      if (x < y) { return -1; }
      if (x > y) { return 1; }
      return 0;
    });
    return list;
  }

  function currentTpl() { return DATA.TEMPLATES[state.doc.template]; }

  function renderTplUI() {
    var tpl = currentTpl();
    var partyLabel = $("#doc-party-label");
    var claimLabel = $("#doc-claim-label");
    var requestLabel = $("#doc-request-label");
    var partyInput = $("#doc-party");
    var claimInput = $("#doc-claim");
    var recipient = $("#doc-recipient");
    var desc = $("#tpl-desc");
    var tips = $("#tpl-tips");
    if (partyLabel) { partyLabel.textContent = tpl.partyLabel; }
    if (claimLabel) { claimLabel.textContent = tpl.claimLabel; }
    if (requestLabel) { requestLabel.textContent = tpl.requestLabel; }
    if (partyInput) { partyInput.placeholder = tpl.partyPlaceholder; }
    if (claimInput) { claimInput.placeholder = tpl.claimPlaceholder; }
    if (recipient) { recipient.placeholder = tpl.recipientPlaceholder; }
    if (desc) { desc.textContent = tpl.desc; }
    if (tips) { tips.innerHTML = tpl.tips.map(function (t) { return "<li>" + esc(t) + "</li>"; }).join(""); }
    $$('input[name="doc-template"]').forEach(function (radio) {
      radio.checked = radio.value === state.doc.template;
    });
  }

  function setInputsFromDoc() {
    var d = state.doc;
    var map = {
      "doc-title": d.title,
      "doc-author": d.author,
      "doc-phone": d.phone,
      "doc-address": d.address,
      "doc-recipient": d.recipient,
      "doc-party": d.party,
      "doc-claim": d.claim,
      "doc-request": d.request
    };
    Object.keys(map).forEach(function (id) {
      var el = document.getElementById(id);
      if (el) { el.value = map[id]; }
    });
    renderTplUI();
  }

  function hasDocContent() {
    var d = state.doc;
    return !!(d.author || d.phone || d.address || d.recipient || d.party || d.claim || d.timeline.length);
  }

  function docContentHTML() {
    var d = state.doc;
    var tpl = currentTpl();
    if (!hasDocContent()) {
      return '<div class="doc-placeholder"><strong>' + esc(d.title || tpl.name) + ' 초안이 이곳에 만들어집니다.</strong>' +
        '<span>왼쪽에서 양식을 고르고 기본 정보와 사실관계를 입력하면 A4 문서 초안이 바로 완성됩니다.</span></div>';
    }
    var title = d.title || tpl.name;
    var html = '<h1 class="doc-title">' + esc(title) + '</h1>' +
      '<p class="doc-doctype-line">권리도움센터 문서 작성 도우미 · 초안</p>';

    if (d.recipient) { html += '<p class="doc-recipient">수신: ' + esc(d.recipient) + '</p>'; }
    if (d.party) { html += '<p class="doc-subject">' + esc(tpl.partyRowLabel) + ': ' + esc(d.party) + '</p>'; }
    html += '<p class="doc-intro">' + esc(tpl.intro) + '</p>';

    /* 1. 인적사항 */
    html += '<section class="doc-section"><h2 class="doc-section-title">1. ' + esc(tpl.personHeading) + '</h2><dl class="doc-info">' +
      '<dt>성명</dt><dd>' + esc(d.author || "(성명 미입력)") + '</dd>';
    if (d.phone) { html += '<dt>연락처</dt><dd>' + esc(d.phone) + '</dd>'; }
    if (d.address) { html += '<dt>주소</dt><dd>' + esc(d.address) + '</dd>'; }
    if (d.party) { html += '<dt>' + esc(tpl.partyRowLabel) + '</dt><dd>' + esc(d.party) + '</dd>'; }
    html += '</dl></section>';

    /* 2. 사실관계 */
    html += '<section class="doc-section"><h2 class="doc-section-title">2. ' + esc(tpl.factsHeading) + '</h2>';
    if (!d.timeline.length) {
      html += '<p class="doc-event-meta">아직 입력된 사실관계가 없습니다. 타임라인에 사건을 추가하면 이곳에 날짜순으로 정리됩니다.</p>';
    } else {
      html += '<ol class="doc-events">' + d.timeline.map(function (it) {
        var ev = '<li class="doc-event">' +
          '<div class="doc-event-date">' + esc(formatDateTime(it.datetime)) + '</div>' +
          '<div class="doc-event-meta">' +
          (it.place ? '장소: ' + esc(it.place) : '') +
          (it.place && it.persons ? ' · ' : '') +
          (it.persons ? '관련자: ' + esc(it.persons) : '') +
          '</div>' +
          '<p class="doc-event-body">' + esc(it.content) + '</p>' +
          (it.evidence ? '<p class="doc-event-evidence">보유 증거: ' + esc(it.evidence) + '</p>' : '') +
          '</li>';
        return ev;
      }).join("") + '</ol>';
    }
    html += '</section>';

    /* 3. 증거 목록 */
    var evidenceItems = d.timeline.filter(function (it) { return it.evidence && it.evidence.trim(); });
    html += '<section class="doc-section"><h2 class="doc-section-title">3. ' + esc(tpl.evidenceHeading) + '</h2>';
    if (!evidenceItems.length) {
      html += '<p class="doc-event-meta">따로 입력한 증거가 없습니다. 타임라인의 \'보유 증거\'에 적으면 이곳에 정리됩니다.</p>';
    } else {
      html += '<ol class="doc-evidence-list">' + evidenceItems.map(function (it) {
        return '<li>' + (it.datetime ? esc(formatDateShort(it.datetime)) + ' — ' : '') + esc(it.evidence) + '</li>';
      }).join("") + '</ol>';
    }
    html += '</section>';

    /* 4. 취지 및 요청 */
    html += '<section class="doc-section"><h2 class="doc-section-title">4. ' + esc(tpl.claimHeading) + '</h2><div class="doc-req">';
    if (d.claim) { html += '<p><strong>취지</strong> · ' + esc(d.claim) + '</p>'; }
    if (d.request) { html += '<p>' + esc(d.request) + '</p>'; }
    if (!d.claim && !d.request) { html += '<p class="doc-event-meta">(취지와 요청 내용이 입력되지 않았습니다.)</p>'; }
    html += '</div></section>';

    html += '<p class="doc-closing">' + esc(tpl.closing) + '</p>' +
      '<p class="doc-date">' + esc(todayKorean()) + '</p>' +
      '<p class="doc-sign">작성자: <strong>' + esc(d.author || "(성명 미입력)") + '</strong><span>(서명 또는 날인)</span></p>';
    return html;
  }

  function renderDoc() {
    var box = $("#doc-content");
    var paper = $("#doc-paper");
    if (!box || !state.doc) { return; }
    box.innerHTML = docContentHTML();
    if (paper) {
      paper.setAttribute("aria-label", (state.doc.title || currentTpl().name) + " 초안 미리보기");
    }
  }

  function renderTimeline() {
    var list = $("#tl-list");
    var empty = $("#tl-empty");
    var count = $("#tl-count");
    var clearAll = $("#tl-clear-all");
    if (!list || !state.doc) { return; }
    var items = state.doc.timeline;
    if (count) { count.textContent = items.length + "건"; }
    if (empty) { empty.hidden = items.length > 0; }
    if (clearAll) { clearAll.hidden = items.length === 0; }
    list.innerHTML = items.map(function (it, i) {
      return '<li class="tl-item" data-id="' + esc(it.id) + '">' +
        '<span class="tl-index" aria-hidden="true">' + (i + 1) + '</span>' +
        '<div class="tl-main">' +
          '<div class="tl-meta"><strong class="tl-date">' + esc(formatDateTime(it.datetime)) + '</strong>' +
            (it.place ? '<span class="tl-sub">장소: ' + esc(it.place) + '</span>' : '') +
            (it.persons ? '<span class="tl-sub">관련자: ' + esc(it.persons) + '</span>' : '') +
          '</div>' +
          '<p class="tl-content">' + esc(it.content) + '</p>' +
          (it.evidence ? '<p class="tl-evidence">증거: ' + esc(it.evidence) + '</p>' : '') +
          '<div class="tl-actions">' +
            '<button type="button" class="btn btn-sm btn-outline" data-act="edit" aria-label="' + (i + 1) + '번째 사실관계 수정">수정</button>' +
            '<button type="button" class="btn btn-sm btn-outline" data-act="delete" aria-label="' + (i + 1) + '번째 사실관계 삭제">삭제</button>' +
          '</div>' +
        '</div>' +
      '</li>';
    }).join("");
  }

  function showTlError(msg) {
    var el = $("#tl-error");
    if (!el) { return; }
    if (msg) { el.textContent = msg; el.hidden = false; }
    else { el.textContent = ""; el.hidden = true; }
  }

  function readTlForm() {
    return {
      datetime: ($("#tl-datetime") || {}).value || "",
      place: (($("#tl-place") || {}).value || "").trim(),
      persons: (($("#tl-persons") || {}).value || "").trim(),
      content: (($("#tl-content") || {}).value || "").trim(),
      evidence: (($("#tl-evidence") || {}).value || "").trim()
    };
  }

  function resetTlForm() {
    ["tl-datetime", "tl-place", "tl-persons", "tl-content", "tl-evidence"].forEach(function (id) {
      var el = document.getElementById(id);
      if (el) { el.value = ""; }
    });
  }

  function exitEditMode() {
    state.editingId = null;
    var submit = $("#tl-submit");
    var cancel = $("#tl-cancel");
    var chip = $("#tl-editing");
    if (submit) { submit.textContent = "타임라인에 추가"; }
    if (cancel) { cancel.hidden = true; }
    if (chip) { chip.hidden = true; }
    showTlError("");
  }

  function enterEditMode(id) {
    var it = state.doc.timeline.filter(function (x) { return x.id === id; })[0];
    if (!it) { return; }
    state.editingId = id;
    var setV = function (elId, v) { var el = document.getElementById(elId); if (el) { el.value = v; } };
    setV("tl-datetime", it.datetime);
    setV("tl-place", it.place);
    setV("tl-persons", it.persons);
    setV("tl-content", it.content);
    setV("tl-evidence", it.evidence);
    var submit = $("#tl-submit");
    var cancel = $("#tl-cancel");
    var chip = $("#tl-editing");
    if (submit) { submit.textContent = "수정 저장"; }
    if (cancel) { cancel.hidden = false; }
    if (chip) { chip.hidden = false; }
    showTlError("");
    var dt = $("#tl-datetime");
    if (dt && typeof dt.focus === "function") { dt.focus(); }
    var card = $("#tl-form");
    if (card && typeof card.scrollIntoView === "function") { card.scrollIntoView({ block: "nearest", behavior: "auto" }); }
  }

  function docPayload() {
    return {
      app: "rights-help-center",
      version: 1,
      savedAt: new Date().toISOString(),
      doc: state.doc
    };
  }

  function localLabel(iso) {
    var dt = iso ? new Date(iso) : new Date();
    if (isNaN(dt.getTime())) { dt = new Date(); }
    return dt.getFullYear() + "년 " + (dt.getMonth() + 1) + "월 " + dt.getDate() + "일 " +
      pad2(dt.getHours()) + ":" + pad2(dt.getMinutes());
  }

  function setNote(text) {
    var note = $("#restore-note");
    if (!note) { return; }
    if (text) { note.textContent = text; note.hidden = false; }
    else { note.textContent = ""; note.hidden = true; }
  }

  function saveDoc(opts) {
    opts = opts || {};
    var payload = docPayload();
    var ok = writeJSON(LS_DOC, payload);
    if (!ok) {
      toast("임시저장에 실패했습니다. 브라우저 저장 공간을 확인해 주세요.", "error");
      return false;
    }
    if (opts.note !== false) {
      setNote("이 브라우저에 임시저장되었습니다. (저장 시각: " + localLabel(payload.savedAt) + ")");
    }
    if (opts.toast) {
      toast("임시저장되었습니다. 이 브라우저에만 저장됩니다.");
    }
    return true;
  }

  function autoSave() {
    if (state.autoTimer) { clearTimeout(state.autoTimer); }
    state.autoTimer = setTimeout(function () {
      saveDoc({ note: false });
    }, 350);
  }

  function loadSavedDoc() {
    var saved = readJSON(LS_DOC, null);
    if (saved && saved.app === "rights-help-center" && saved.doc && typeof saved.doc === "object") {
      state.doc = sanitizeDoc(saved.doc);
      setInputsFromDoc();
      renderTimeline();
      renderDoc();
      setNote("이전에 임시저장한 초안을 불러왔습니다. (저장 시각: " + localLabel(saved.savedAt) + ")");
      return true;
    }
    state.doc = blankDoc();
    setInputsFromDoc();
    renderTimeline();
    renderDoc();
    return false;
  }

  function exportFilename() {
    var clean = String(state.doc.title || currentTpl().name).replace(/[^가-힣A-Za-z0-9]/g, "") || "문서";
    return "권리도움센터_" + clean + "_백업_" + todayISO() + ".json";
  }

  function exportJSON() {
    var payload = docPayload();
    var text = JSON.stringify(payload, null, 2);
    var blob = new Blob([text], { type: "application/json;charset=utf-8" });
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = exportFilename();
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(function () { URL.revokeObjectURL(url); }, 1500);
    toast("JSON 백업 파일을 내려받았습니다.");
  }

  function importJSONFile(file) {
    if (!file) { return; }
    var reader = new FileReader();
    reader.onload = function () {
      try {
        var data = JSON.parse(String(reader.result || ""));
        if (!data || data.app !== "rights-help-center" || !data.doc || typeof data.doc !== "object") {
          throw new Error("invalid");
        }
        state.doc = sanitizeDoc(data.doc);
        exitEditMode();
        resetTlForm();
        setInputsFromDoc();
        renderTimeline();
        renderDoc();
        saveDoc({ note: false });
        setNote("JSON 백업 파일을 불러왔습니다. (작성 시각: " + localLabel(data.savedAt) + ")");
        toast("JSON 백업을 불러왔습니다.");
      } catch (err) {
        toast("불러오지 못했습니다. 권리도움센터에서 내려받은 JSON 백업 파일인지 확인해 주세요.", "error");
      }
    };
    reader.onerror = function () {
      toast("파일을 읽지 못했습니다. 다시 시도해 주세요.", "error");
    };
    reader.readAsText(file, "utf-8");
  }

  function onTemplateChange(value) {
    if (!DATA.TEMPLATES[value]) { return; }
    var prev = currentTpl();
    var next = DATA.TEMPLATES[value];
    var d = state.doc;
    var oldDefault = prev.requestDefault;
    var oldName = prev.name;
    d.template = value;
    if (!d.titleCustom || !d.title.trim() || d.title === oldName) {
      d.title = next.name;
      d.titleCustom = false;
      var titleEl = $("#doc-title");
      if (titleEl) { titleEl.value = next.name; }
    }
    if (!d.request.trim() || d.request === oldDefault) {
      d.request = next.requestDefault;
      var reqEl = $("#doc-request");
      if (reqEl) { reqEl.value = d.request; }
    }
    renderTplUI();
    renderDoc();
    autoSave();
  }

  function initDoc() {
    state.doc = blankDoc();

    /* 양식 선택 */
    $$('input[name="doc-template"]').forEach(function (radio) {
      radio.addEventListener("change", function () {
        if (radio.checked) { onTemplateChange(radio.value); }
      });
    });

    /* 기본 정보 입력 */
    var bindings = [
      ["doc-author", "author"], ["doc-phone", "phone"], ["doc-address", "address"],
      ["doc-recipient", "recipient"], ["doc-party", "party"], ["doc-claim", "claim"]
    ];
    bindings.forEach(function (pair) {
      var el = document.getElementById(pair[0]);
      if (!el) { return; }
      el.addEventListener("input", function () {
        state.doc[pair[1]] = el.value;
        renderDoc();
        autoSave();
      });
    });

    var titleEl = $("#doc-title");
    if (titleEl) {
      titleEl.addEventListener("input", function () {
        state.doc.title = titleEl.value;
        state.doc.titleCustom = titleEl.value.trim() !== currentTpl().name;
        renderDoc();
        autoSave();
      });
    }
    var reqEl = $("#doc-request");
    if (reqEl) {
      reqEl.addEventListener("input", function () {
        state.doc.request = reqEl.value;
        renderDoc();
        autoSave();
      });
    }

    /* 타임라인 추가/수정 */
    var form = $("#tl-form");
    if (form) {
      form.addEventListener("submit", function (e) {
        e.preventDefault();
        var v = readTlForm();
        if (!v.datetime && !v.content) { showTlError("발생 일시와 내용을 입력해 주세요."); return; }
        if (!v.datetime) { showTlError("발생 일시를 입력해 주세요."); return; }
        if (!v.content) { showTlError("내용을 입력해 주세요."); return; }
        showTlError("");
        var wasEditing = !!state.editingId;
        if (wasEditing) {
          var target = state.doc.timeline.filter(function (x) { return x.id === state.editingId; })[0];
          if (target) {
            target.datetime = v.datetime;
            target.place = v.place;
            target.persons = v.persons;
            target.content = v.content;
            target.evidence = v.evidence;
          }
          exitEditMode();
        } else {
          state.doc.timeline.push({
            id: uid(),
            datetime: v.datetime,
            place: v.place,
            persons: v.persons,
            content: v.content,
            evidence: v.evidence
          });
        }
        sortTimeline(state.doc.timeline);
        resetTlForm();
        renderTimeline();
        renderDoc();
        autoSave();
        toast(wasEditing ? "사실관계를 수정했습니다." : "타임라인에 추가했습니다.");
      });
    }

    var cancelBtn = $("#tl-cancel");
    if (cancelBtn) {
      cancelBtn.addEventListener("click", function () {
        exitEditMode();
        resetTlForm();
      });
    }

    var list = $("#tl-list");
    if (list) {
      list.addEventListener("click", function (e) {
        var btn = e.target.closest ? e.target.closest("button[data-act]") : null;
        if (!btn) { return; }
        var li = btn.closest(".tl-item");
        if (!li) { return; }
        var id = li.getAttribute("data-id");
        var act = btn.getAttribute("data-act");
        if (act === "edit") {
          enterEditMode(id);
        } else if (act === "delete") {
          state.doc.timeline = state.doc.timeline.filter(function (x) { return x.id !== id; });
          if (state.editingId === id) {
            exitEditMode();
            resetTlForm();
          }
          renderTimeline();
          renderDoc();
          autoSave();
          toast("사실관계를 삭제했습니다.");
        }
      });
    }

    var clearAll = $("#tl-clear-all");
    if (clearAll) {
      clearAll.addEventListener("click", function () {
        if (!state.doc.timeline.length) { return; }
        var ok = window.confirm("추가한 사실관계 " + state.doc.timeline.length + "건을 모두 지울까요?");
        if (!ok) { return; }
        state.doc.timeline = [];
        exitEditMode();
        resetTlForm();
        renderTimeline();
        renderDoc();
        autoSave();
        toast("타임라인을 비웠습니다.");
      });
    }

    /* 저장·출력·백업 */
    var printBtn = $("#btn-print");
    if (printBtn) {
      printBtn.addEventListener("click", function () {
        renderDoc();
        window.print();
      });
    }
    var saveBtn = $("#btn-save");
    if (saveBtn) {
      saveBtn.addEventListener("click", function () { saveDoc({ toast: true }); });
    }
    var exportBtn = $("#btn-export");
    if (exportBtn) {
      exportBtn.addEventListener("click", exportJSON);
    }
    var importInput = $("#json-import");
    var importBtn = $("#btn-import");
    if (importInput) {
      importInput.addEventListener("change", function () {
        var file = importInput.files && importInput.files[0];
        importJSONFile(file);
        importInput.value = "";
      });
    }
    if (importBtn) {
      importBtn.addEventListener("keydown", function (e) {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          if (importInput) { importInput.click(); }
        }
      });
    }
    var newBtn = $("#btn-new");
    if (newBtn) {
      newBtn.addEventListener("click", function () {
        var ok = window.confirm("지금 작성 중인 내용을 지우고 새로 시작할까요? 임시저장된 내용도 지워집니다.");
        if (!ok) { return; }
        if (state.autoTimer) { clearTimeout(state.autoTimer); }
        state.doc = blankDoc();
        exitEditMode();
        resetTlForm();
        try { window.localStorage.removeItem(LS_DOC); } catch (err) { /* ignore */ }
        setInputsFromDoc();
        renderTimeline();
        renderDoc();
        setNote("");
        toast("새 문서를 시작합니다.");
      });
    }

    loadSavedDoc();
  }

  /* ───────────────────────── 전역 이동 버튼 ───────────────────────── */
  function initGoto() {
    document.addEventListener("click", function (e) {
      var target = e.target;
      if (!target || !target.closest) { return; }

      var tabBtn = target.closest("[data-goto-tab]");
      if (tabBtn) {
        activateTab(tabBtn.getAttribute("data-goto-tab"));
        return;
      }
      var resBtn = target.closest("[data-goto-res]");
      if (resBtn) {
        selectResource(resBtn.getAttribute("data-goto-res"));
        activateTab("resources");
        return;
      }
      var dictBtn = target.closest("[data-goto-dict]");
      if (dictBtn) {
        setDictSearch(dictBtn.getAttribute("data-goto-dict"));
        return;
      }
      var orgBtn = target.closest("[data-goto-org]");
      if (orgBtn) {
        setOrgCat(orgBtn.getAttribute("data-goto-org"));
        activateTab("orgs");
        return;
      }
    });

    var brand = document.querySelector(".brand");
    if (brand) {
      brand.addEventListener("click", function (e) {
        e.preventDefault();
        activateTab("home");
      });
    }
  }

  /* ───────────────────────── 시작 ───────────────────────── */
  function init() {
    initSettings();
    initGoto();
    initTabs();
    initDictionary();
    initOrgs();
    initResources();
    initDoc();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
