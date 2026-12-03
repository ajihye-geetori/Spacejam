/* ─────────────────────────────────────────────────────────────
   숙박업 인허가 레이더 · app.js
   의존성 없는 순수 브라우저 JS. 데이터는 ./data/*.json (정적).
   ───────────────────────────────────────────────────────────── */
(() => {
  "use strict";

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const nf = new Intl.NumberFormat("ko-KR");
  const num = (n) => nf.format(n || 0);

  const TYPE_META = [
    { key: "호스텔업", short: "호스텔", color: "#1B4D3E", cls: "t0",
      icon: '<path d="M4 20h16M6 20V7l6-3 6 3v13"/><path d="M9 20v-4h6v4"/><path d="M9 10h.01M15 10h.01"/>' },
    { key: "한옥체험업", short: "한옥", color: "#C08A4E", cls: "t1",
      icon: '<path d="M3 11.5 12 4l9 7.5"/><path d="M5.5 10.5V20h13v-9.5"/><path d="M10 20v-5h4v5"/>' },
    { key: "외국인관광도시민박업", short: "외도민", color: "#4E7290", cls: "t2",
      icon: '<path d="M3 20h18"/><path d="M5 20V9l7-5 7 5v11"/><path d="M9 20v-5h6v5"/><circle cx="12" cy="9.5" r="1.2"/>' },
  ];
  const SIDO_SHORT = {
    "서울특별시": "서울", "부산광역시": "부산", "대구광역시": "대구", "인천광역시": "인천",
    "광주광역시": "광주", "대전광역시": "대전", "울산광역시": "울산", "세종특별자치시": "세종",
    "경기도": "경기", "강원특별자치도": "강원", "충청북도": "충북", "충청남도": "충남",
    "전북특별자치도": "전북", "전남광주통합특별시": "전남광주", "전라남도": "전남",
    "경상북도": "경북", "경상남도": "경남", "제주특별자치도": "제주",
  };
  const shortSido = (s) => SIDO_SHORT[s] || (s || "").replace(/(특별시|광역시|특별자치시|특별자치도|도)$/, "");

  const state = {
    tab: "registrations",
    scope: "seoul",
    year: null,
    month: 11,
    district: "all",
    type: "all",
    period: "month",
    search: "",
    shown: 20,
    districtShown: 8,
    weekIndex: 1,
    lib: { q: "", region: "", type: "", field: "", status: "", impact: "", kind: "", shown: 20 },
    selected: [],
  };

  let SUMMARY = null;
  let WEEKLY = null;
  let POLICY = null;
  const recordCache = new Map();

  /* ── helpers ─────────────────────────────────────────── */
  async function fetchJSON(path, bust = false) {
    const url = bust ? `${path}${path.includes("?") ? "&" : "?"}t=${Date.now()}` : path;
    const res = await fetch(url, { cache: bust ? "no-store" : "no-cache" });
    if (!res.ok) throw new Error(`${path} ${res.status}`);
    return res.json();
  }

  function toast(msg, ms = 2200) {
    const el = $("#toast");
    el.textContent = msg;
    el.hidden = false;
    clearTimeout(toast._t);
    toast._t = setTimeout(() => { el.hidden = true; }, ms);
  }

  function todayLabel() {
    const d = new Date();
    const w = ["일", "월", "화", "수", "목", "금", "토"][d.getDay()];
    return `${d.getFullYear()}년 ${d.getMonth() + 1}월 ${d.getDate()}일 ${w}요일`;
  }

  function stamp(iso) {
    if (!iso) return "—";
    const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(iso);
    if (!m) return iso;
    return `${Number(m[2])}. ${Number(m[3])}. ${m[4]}:${m[5]}`;
  }

  const seriesOf = (arr) => (Array.isArray(arr) ? arr : [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]);
  const sum = (arr) => arr.reduce((a, b) => a + b, 0);

  /* ── 탭 라우터 ───────────────────────────────────────── */
  function setTab(tab, push = true) {
    state.tab = tab;
    $$(".tab").forEach((b) => {
      const on = b.dataset.tab === tab;
      b.classList.toggle("is-active", on);
      b.setAttribute("aria-selected", String(on));
    });
    ["registrations", "weekly", "library", "rooms33"].forEach((name) => {
      const view = $(`#view-${name}`);
      const on = name === tab;
      view.hidden = !on;
      view.classList.toggle("is-active", on);
    });
    if (push) history.replaceState(null, "", `#${tab}`);
    if (tab === "weekly") renderWeekly();
    if (tab === "library") renderLibrary();
    if (tab === "rooms33" && window.Rooms33) window.Rooms33.show();
    window.scrollTo({ top: 0, behavior: "instant" in window ? "instant" : "auto" });
  }

  /* ── TAB 1 ───────────────────────────────────────────── */
  function yearOptions() {
    const sel = $("#yearSel");
    sel.innerHTML = SUMMARY.years.map((y) => `<option value="${y}">${y}</option>`).join("");
    sel.value = String(state.year);
  }

  function monthOptions() {
    const sel = $("#monthSel");
    sel.innerHTML = Array.from({ length: 12 }, (_, i) =>
      `<option value="${i + 1}">${i + 1}월</option>`).join("");
    sel.value = String(state.month);
  }

  function districtKeyList() {
    const keys = Object.keys(SUMMARY.district[state.year] || {});
    if (state.scope === "seoul") return keys.filter((k) => k.startsWith("서울특별시"));
    return keys.sort((a, b) => regionTotal(b) - regionTotal(a));
  }
  function regionTotal(key) {
    const rows = (SUMMARY.district[state.year] || {})[key] || [];
    return sum(rows.flat ? rows.flat() : [].concat(...rows));
  }
  function fillDistrictSelect() {
    const sel = $("#districtSel");
    const keys = districtKeyList();
    const label = (k) => (state.scope === "seoul" ? k.replace("서울특별시 ", "") : k);
    sel.innerHTML = `<option value="all">${state.scope === "seoul" ? "모든 자치구" : "모든 시군구"}</option>` +
      keys.map((k) => `<option value="${k}">${label(k)}</option>`).join("");
    if (!keys.includes(state.district)) state.district = "all";
    sel.value = state.district;
  }

  function fillTypeSelect() {
    const sel = $("#typeSel");
    sel.innerHTML = `<option value="all">전체 업종</option>` +
      TYPE_META.map((t, i) => `<option value="${i}">${t.key}</option>`).join("");
    sel.value = String(state.type);
  }

  function seriesFor(typeIdx) {
    if (state.district !== "all") {
      const rows = (SUMMARY.district[state.year] || {})[state.district] || [];
      return seriesOf(rows[typeIdx]);
    }
    const book = state.scope === "seoul" ? SUMMARY.monthlySeoul : SUMMARY.monthly;
    const y = (book || {})[state.year] || [];
    return seriesOf(y[typeIdx]);
  }

  function renderHero() {
    const scopeLabel = state.scope === "seoul" ? "서울" : "전국";
    $("#heroTitle").textContent = `${scopeLabel} 숙박업 등록 현황`;
    const dsel = state.district !== "all"
      ? (state.scope === "seoul" ? state.district.replace("서울특별시 ", "") : state.district)
      : "";
    $("#heroMeta").textContent =
      `${state.year}년 ${state.month}월 · 인허가일 기준${dsel ? ` · ${dsel}` : ""}`;
    $("#tableTitle").textContent = state.period === "month"
      ? `${state.year}년 ${state.month}월 등록 내역`
      : `${state.year}년 연간 등록 내역`;
    $("#chartHeading").textContent = `${state.year}년 월별 신규 등록`;
  }

  function renderCards() {
    const idxs = state.type === "all" ? [0, 1, 2] : [Number(state.type)];
    $("#summaryCards").classList.toggle("one", idxs.length === 1);
    $("#summaryCards").innerHTML = idxs.map((i) => {
      const t = TYPE_META[i];
      const s = seriesFor(i);
      const m = s[state.month - 1] || 0;
      const y = sum(s);
      return `
        <article class="s-card ${t.cls}">
          <div class="s-head">
            <span class="s-ico ${t.cls}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">${t.icon}</svg></span>
            <span class="s-title"><span class="full">${t.key}</span><span class="short">${t.short}</span></span>
          </div>
          <div class="s-row">
            <span class="s-label">${state.month}월 신규 등록</span>
            <span class="s-value${m ? "" : " zero"}">${num(m)}<span class="u">건</span></span>
          </div>
          <div class="s-row">
            <span class="s-label">${state.year}년 누계</span>
            <span class="s-value${y ? "" : " zero"}">${num(y)}<span class="u">건</span></span>
          </div>
        </article>`;
    }).join("");
  }

  function renderChart() {
    const idxs = state.type === "all" ? [0, 1, 2] : [Number(state.type)];
    const data = idxs.map((i) => ({ meta: TYPE_META[i], s: seriesFor(i) }));
    const max = Math.max(1, ...data.flatMap((d) => d.s));
    const W = 900, H = 250, padL = 10, padR = 10, padT = 30, padB = 30;
    const plotW = W - padL - padR, plotH = H - padT - padB;
    const groupW = plotW / 12;
    const barW = Math.min(16, (groupW - 10) / Math.max(data.length, 1) - 2);
    const gap = 3;
    const ticks = 3;
    const y = (v) => padT + plotH - (v / max) * plotH;

    let g = "";
    for (let i = 0; i <= ticks; i++) {
      const v = Math.round((max / ticks) * i);
      const yy = y(v);
      g += `<line class="grid-line" x1="${padL}" x2="${W - padR}" y1="${yy}" y2="${yy}"/>`;
    }
    // 선택 월 하이라이트
    const hx = padL + (state.month - 1) * groupW + 2;
    g += `<rect class="hl" x="${hx}" y="${padT - 12}" width="${groupW - 4}" height="${plotH + 18}" rx="10"/>`;

    data.forEach((d, di) => {
      const totalW = data.length * (barW + gap) - gap;
      d.s.forEach((v, mi) => {
        const cx = padL + mi * groupW + groupW / 2;
        const x = cx - totalW / 2 + di * (barW + gap);
        const h = Math.max(v > 0 ? 2 : 0, (v / max) * plotH);
        const yy = padT + plotH - h;
        g += `<rect x="${x.toFixed(1)}" y="${yy.toFixed(1)}" width="${barW}" height="${h.toFixed(1)}" rx="${Math.min(4, barW / 2)}" fill="${d.meta.color}"/>`;
        if (v > 0) {
          g += `<text class="bar-label" x="${(x + barW / 2).toFixed(1)}" y="${(yy - 6).toFixed(1)}" text-anchor="middle">${v}</text>`;
        }
      });
    });
    for (let mi = 0; mi < 12; mi++) {
      const cx = padL + mi * groupW + groupW / 2;
      g += `<text class="axis-label" x="${cx.toFixed(1)}" y="${H - 9}" text-anchor="middle">${mi + 1}월</text>`;
    }
    $("#chart").innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${state.year}년 월별·업종별 신규 등록 수">${g}</svg>`;
    $("#chartLegend").innerHTML = data.map((d) =>
      `<span><i style="background:${d.meta.color}"></i>${d.meta.key}</span>`).join("");
  }

  function renderDistrictTable() {
    let keys = districtKeyList();
    if (state.district !== "all") keys = [state.district];
    const rows = keys.map((k) => {
      const r = (SUMMARY.district[state.year] || {})[k] || [];
      const vals = [0, 1, 2].map((i) => {
        const s = seriesOf(r[i]);
        return state.period === "month" ? (s[state.month - 1] || 0) : sum(s);
      });
      return { k, vals, total: vals.reduce((a, b) => a + b, 0) };
    }).filter((r) => r.total > 0)
      .sort((a, b) => b.total - a.total);

    const shown = rows.slice(0, state.districtShown);
    const label = (k) => (state.scope === "seoul" ? k.replace("서울특별시 ", "") : k);
    const head = `<thead><tr>
        <th>지역</th><th>호스텔</th><th>한옥</th><th>외도민</th><th>합계</th>
      </tr></thead>`;
    const body = shown.length
      ? shown.map((r) => `<tr>
          <td>${label(r.k)}</td>
          <td>${num(r.vals[0])}</td>
          <td>${num(r.vals[1])}</td>
          <td>${num(r.vals[2])}</td>
          <td class="total">${num(r.total)}</td>
        </tr>`).join("")
      : `<tr><td colspan="5" style="text-align:center;color:var(--muted-2);padding:22px">해당 조건의 등록 내역이 없습니다.</td></tr>`;
    $("#districtTable").innerHTML = head + `<tbody>${body}</tbody>`;

    const more = $("#districtMore");
    more.hidden = rows.length <= state.districtShown;
    more.textContent = `지역 더 보기 (${rows.length - state.districtShown}곳)`;
  }

  function currentRecords() {
    return recordCache.get(state.year) || null;
  }

  async function ensureRecords() {
    if (recordCache.has(state.year)) return currentRecords();
    const data = await fetchJSON(`./data/records-${state.year}.json`);
    recordCache.set(state.year, data);
    return data;
  }

  function recordMatches(row) {
    const [id, name, ti, sido, sigungu, date, st, addr] = row;
    if (!date || date.slice(0, 4) !== String(state.year)) return false;
    if (Number(date.slice(5, 7)) !== state.month) return false;
    if (state.scope === "seoul" && !String(sido).startsWith("서울")) return false;
    if (state.district !== "all" && `${sido} ${sigungu}` !== state.district) return false;
    if (state.type !== "all" && ti !== Number(state.type)) return false;
    if (state.search) {
      const q = state.search.toLowerCase();
      const hay = `${name} ${addr} ${sido} ${sigungu}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  }

  async function renderRecordList() {
    const data = await ensureRecords();
    if (!data) return;
    const rows = data.rows.filter(recordMatches);
    $("#listCount").textContent = `${num(rows.length)}건`;
    const shown = rows.slice(0, state.shown);
    $("#recordList").innerHTML = shown.map((row) => {
      const [id, name, ti, sido, sigungu, date, st, addr, pno] = row;
      const t = TYPE_META[ti] || TYPE_META[0];
      const statusName = (SUMMARY.statuses || [])[st] || "미상";
      const statusCls = statusName === "영업중" ? "" : (statusName === "휴업" ? "pause" : "closed");
      return `
        <li class="record" data-id="${id}">
          <button class="record-main" type="button" aria-expanded="false">
            <span class="badge ${t.cls}">${t.short}</span>
            <span class="r-body">
              <span class="r-name">${escapeHtml(name)}</span>
              <span class="r-sub">${shortSido(sido)} · ${escapeHtml(sigungu || "-")}</span>
            </span>
            <span class="r-end">${date.replace(/-/g, ".")}
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="m6 9 6 6 6-6"/></svg>
            </span>
          </button>
          <div class="record-detail">
            <dl>
              <dt>주소</dt><dd>${escapeHtml(addr || "주소 정보 없음")}</dd>
              <dt>업종</dt><dd>${t.key}</dd>
              <dt>인허가일</dt><dd>${date}</dd>
              <dt>영업상태</dt><dd><span class="status-pill ${statusCls}">${statusName}</span></dd>
              <dt>인허가번호</dt><dd>${escapeHtml(pno || "-")}</dd>
            </dl>
          </div>
        </li>`;
    }).join("");
    $("#listEmpty").hidden = rows.length > 0;
    const more = $("#moreRecords");
    more.hidden = rows.length <= state.shown;
    more.textContent = `더 보기 (${num(rows.length - state.shown)}건)`;
  }

  function escapeHtml(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  function renderRegistrations() {
    renderHero();
    renderCards();
    renderChart();
    renderDistrictTable();
    renderRecordList();
    $("#asofLine").textContent =
      `행정안전부 · 마지막 수집 ${stamp(SUMMARY.meta.collected_at)}`;
    $("#footCollected").textContent = `${stamp(SUMMARY.meta.collected_at)} (${SUMMARY.meta.base_date})`;
  }

  /* ── TAB 2 ───────────────────────────────────────────── */
  async function renderWeekly() {
    if (!WEEKLY) {
      try { WEEKLY = await fetchJSON("./data/weekly.json"); }
      catch (e) { $("#weekLabel").textContent = "주간 데이터를 불러오지 못했습니다."; return; }
    }
    const idx = Math.min(state.weekIndex, WEEKLY.weeks.length - 1);
    const w = WEEKLY.weeks[idx];
    const p = (s) => s.replace(/-/g, ".");
    $("#weekLabel").textContent = `${p(w.start)} – ${p(w.end)}`;
    $("#prevWeek").disabled = idx >= WEEKLY.weeks.length - 1;
    $("#nextWeek").disabled = idx <= 0;

    $("#weekStats").innerHTML = [
      { label: "신규 등록", v: w.counts.new, accent: true },
      { label: "기존 자료 수정", v: w.counts.modified },
      { label: "기간 내 공식 발표", v: w.counts.published },
    ].map((s) => `
      <article class="stat ${s.accent ? "accent" : ""}">
        <p class="stat-label">${s.label}</p>
        <p class="stat-value">${num(s.v)}<span class="u">건</span></p>
      </article>`).join("");

    $("#weekNote").textContent = WEEKLY.meta.has_baseline
      ? WEEKLY.meta.note
      : "이전 주 마감 기록이 없습니다. 이번 주 등록 자료가 비교 기준이 됩니다.";

    const items = [
      ...w.new.slice(0, 30).map((r) => ({
        tag: "new", label: "신규 등록", title: r.name,
        meta: `${r.type} · ${shortSido(r.district.split(" ")[0])} ${r.district.split(" ").slice(1).join(" ")} · ${r.date.replace(/-/g, ".")}`,
      })),
      ...w.published.map((r) => ({
        tag: "pub", label: "공식 발표", title: r.title,
        meta: `${r.kind} · ${r.org} · ${(r.date || "").replace(/-/g, ".")}`, url: r.url,
      })),
      ...w.modified.map((r) => ({
        tag: "mod", label: "자료 수정", title: r.name,
        meta: `${r.type} · ${r.district} · ${r.before} → ${r.after}`,
      })),
    ];
    $("#changeList").innerHTML = items.length ? items.map((it) => `
      <li class="change">
        <span class="badge ${it.tag}">${it.label}</span>
        <span class="c-body">
          <span class="c-title">${escapeHtml(it.title)}</span>
          <span class="c-meta">${escapeHtml(it.meta)}</span>
        </span>
        ${it.url ? `<a class="c-link" href="${it.url}" target="_blank" rel="noopener">원문</a>` : ""}
      </li>`).join("")
      : `<li class="empty">이 주에는 새로 등록되거나 발표된 자료가 없습니다.</li>`;
  }

  /* ── TAB 3 ───────────────────────────────────────────── */
  function uniq(arr) { return Array.from(new Set(arr)).filter(Boolean); }

  function libOptions() {
    if (!POLICY) return;
    const items = POLICY.items;
    const fill = (sel, values, allLabel) => {
      const cur = sel.value;
      sel.innerHTML = `<option value="">${allLabel}</option>` +
        values.map((v) => `<option value="${escapeHtml(v)}">${escapeHtml(v)}</option>`).join("");
      sel.value = values.includes(cur) ? cur : "";
    };
    fill($("#fRegion"), uniq(items.map((i) => i.region)).sort(), "전체 지역");
    fill($("#fType"), ["호스텔업", "한옥체험업", "외국인관광도시민박업", "숙박업 전체"], "전체 업종");
    fill($("#fField"), uniq(items.map((i) => i.field)).sort(), "전체 분야");
    fill($("#fStatus"), uniq(items.map((i) => i.status)).sort(), "전체 상태");
    fill($("#fImpact"), uniq(items.flatMap((i) => i.impacts || [])).sort(), "전체 영향");
    fill($("#fKind"), ["입법예고", "법령해석례", "자치법규", "현행 법령"], "전체 자료");
  }

  function filteredPolicy() {
    if (!POLICY) return [];
    const L = state.lib;
    const q = L.q.toLowerCase();
    return POLICY.items.filter((it) => {
      if (L.region && it.region !== L.region) return false;
      if (L.type && !(it.types || []).includes(L.type)) return false;
      if (L.field && it.field !== L.field) return false;
      if (L.status && it.status !== L.status) return false;
      if (L.impact && !(it.impacts || []).includes(L.impact)) return false;
      if (L.kind && it.kind !== L.kind) return false;
      if (q) {
        const hay = `${it.title} ${it.org} ${(it.types || []).join(" ")} ${it.field} ${it.summary || ""} ${it.question || ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }

  const TYPE_SHORT = { "호스텔업": "호스텔", "한옥체험업": "한옥", "외국인관광도시민박업": "외도민", "숙박업 전체": "숙박" };

  async function renderLibrary() {
    if (!POLICY) {
      try { POLICY = await fetchJSON("./data/policy-items.json"); }
      catch (e) { $("#libCount").textContent = "불러오기 실패"; return; }
      libOptions();
    }
    const rows = filteredPolicy();
    $("#libCount").textContent = `${num(rows.length)}건`;
    const shown = rows.slice(0, state.lib.shown);
    $("#libList").innerHTML = shown.map((it) => {
      const sel = state.selected.includes(it.id);
      const typeChips = (it.types || []).slice(0, 2).map((t) =>
        `<span class="chip">${TYPE_SHORT[t] || t}</span>`).join("");
      const showField = it.field && it.field !== it.kind;
      const impChips = (it.impacts || []).filter((t) => t !== it.kind).slice(0, 2)
        .map((t) => `<span class="chip imp">${t}</span>`).join("");
      const statusCls = /진행|시행/.test(it.status) ? "" : "done";
      return `
        <li class="lib-item ${sel ? "is-sel" : ""}" data-id="${it.id}">
          <div class="lib-main" data-toggle>
            <span class="checkbox" role="checkbox" aria-checked="${sel}" tabindex="0" aria-label="비교 대상 선택">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="m5 13 4 4L19 7"/></svg>
            </span>
            <span class="lib-text">
              <span class="lib-title" data-open>${escapeHtml(it.title)}</span>
              <span class="lib-meta">
                <span class="chip kind">${it.kind}</span>
                <span>${escapeHtml(it.org || "-")}</span>
                ${showField ? `<span>· ${escapeHtml(it.field)}</span>` : ""}
                ${typeChips}${impChips}
              </span>
            </span>
          </div>
          <div class="lib-cells">
            <span class="lib-cell">${escapeHtml(it.region)}</span>
            <span class="lib-cell status ${statusCls}">${escapeHtml(it.status)}</span>
            <span class="lib-cell period">${escapeHtml(it.period_label)}</span>
            <span class="lib-link">${it.url ? `<a href="${it.url}" target="_blank" rel="noopener">원문</a>` : "-"}</span>
          </div>
        </li>`;
    }).join("");
    $("#libEmpty").hidden = rows.length > 0;
    const more = $("#moreLib");
    more.hidden = rows.length <= state.lib.shown;
    more.textContent = `더 보기 (${num(rows.length - state.lib.shown)}건)`;
    updateCompareUI();
  }

  function updateCompareUI() {
    const n = state.selected.length;
    $("#compareCount").textContent = `${n}/2`;
    const btn = $("#compareBtn");
    btn.disabled = n !== 2;
    btn.classList.toggle("is-on", n > 0);
  }

  function toggleSelect(id) {
    const i = state.selected.indexOf(id);
    if (i >= 0) state.selected.splice(i, 1);
    else {
      if (state.selected.length >= 2) state.selected.shift();
      state.selected.push(id);
    }
    $$(".lib-item").forEach((el) => {
      const on = state.selected.includes(el.dataset.id);
      el.classList.toggle("is-sel", on);
      const cb = $(".checkbox", el);
      if (cb) cb.setAttribute("aria-checked", String(on));
    });
    updateCompareUI();
  }

  function detailBlocks(it) {
    if (it.kind === "입법예고") {
      return { req: it.reason || "-", imp: it.summary || "-" };
    }
    if (it.kind === "법령해석례") {
      return { req: it.question || "-", imp: it.answer || "-" };
    }
    return { req: it.requirement_text || "-", imp: it.impact_text || "-" };
  }

  function openItem(it) {
    const b = detailBlocks(it);
    $("#modalTitle").textContent = it.kind;
    $("#modalBody").innerHTML = `
      <article class="cmp-col" style="background:#fff;border:0;padding:0">
        <h4>${escapeHtml(it.title)}</h4>
        <div class="meta">
          <span class="chip kind">${it.kind}</span>
          <span>${escapeHtml(it.org || "-")}</span>
          <span>· ${escapeHtml(it.region)}</span>
          <span>· ${escapeHtml(it.status)}</span>
          ${it.period_label && it.period_label !== "-" ? `<span>· ${escapeHtml(it.period_label)}</span>` : ""}
        </div>
        <div class="cmp-block"><h5>요건</h5><p>${escapeHtml(b.req)}</p></div>
        <div class="cmp-block"><h5>사업 영향</h5><p>${escapeHtml(b.imp)}</p></div>
        ${it.url ? `<div class="cmp-close-row"><a class="btn btn-ghost" href="${it.url}" target="_blank" rel="noopener">원문 보기 ↗</a></div>` : ""}
      </article>`;
    $("#modal").hidden = false;
    document.body.style.overflow = "hidden";
  }

  function openCompare() {
    if (state.selected.length !== 2 || !POLICY) return;
    const [a, b] = state.selected.map((id) => POLICY.items.find((i) => i.id === id));
    if (!a || !b) return;
    const col = (it) => {
      const blk = detailBlocks(it);
      return `
        <div class="cmp-col">
          <h4>${escapeHtml(it.title)}</h4>
          <div class="meta">
            <span class="chip kind">${it.kind}</span>
            <span>${escapeHtml(it.org || "-")}</span>
            <span>· ${escapeHtml(it.region)}</span>
            <span>· ${escapeHtml(it.status)}</span>
          </div>
          <div class="cmp-block"><h5>요건</h5><p>${escapeHtml(blk.req)}</p></div>
          <div class="cmp-block"><h5>사업 영향</h5><p>${escapeHtml(blk.imp)}</p></div>
          ${it.url ? `<div class="cmp-block"><h5>원문</h5><p><a href="${it.url}" target="_blank" rel="noopener">${escapeHtml(it.url)}</a></p></div>` : ""}
        </div>`;
    };
    $("#modalTitle").textContent = "두 자료 비교";
    $("#modalBody").innerHTML = `<div class="cmp-grid">${col(a)}${col(b)}</div>`;
    $("#modal").hidden = false;
    document.body.style.overflow = "hidden";
  }

  function closeModal() {
    $("#modal").hidden = true;
    document.body.style.overflow = "";
  }

  /* ── events ──────────────────────────────────────────── */
  function bind() {
    $("#todayLabel").textContent = todayLabel();

    $$(".tab").forEach((b) => b.addEventListener("click", () => setTab(b.dataset.tab)));

    $$(".seg-scope .seg-btn").forEach((b) => b.addEventListener("click", () => {
      state.scope = b.dataset.scope;
      $$(".seg-scope .seg-btn").forEach((x) => {
        const on = x === b;
        x.classList.toggle("is-active", on);
        x.setAttribute("aria-pressed", String(on));
      });
      state.district = "all";
      state.shown = 20;
      state.districtShown = 8;
      fillDistrictSelect();
      renderRegistrations();
    }));

    $("#yearSel").addEventListener("change", (e) => {
      state.year = Number(e.target.value);
      state.district = "all";
      state.shown = 20;
      fillDistrictSelect();
      renderRegistrations();
    });
    $("#monthSel").addEventListener("change", (e) => {
      state.month = Number(e.target.value);
      state.shown = 20;
      renderRegistrations();
    });
    $("#districtSel").addEventListener("change", (e) => {
      state.district = e.target.value;
      state.shown = 20;
      renderRegistrations();
    });
    $("#typeSel").addEventListener("change", (e) => {
      state.type = e.target.value;
      state.shown = 20;
      renderRegistrations();
    });
    $$(".seg-mini .seg-btn").forEach((b) => b.addEventListener("click", () => {
      state.period = b.dataset.period;
      $$(".seg-mini .seg-btn").forEach((x) => x.classList.toggle("is-active", x === b));
      state.districtShown = 8;
      renderHero();
      renderDistrictTable();
    }));

    let searchTimer;
    $("#searchInput").addEventListener("input", (e) => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => {
        state.search = e.target.value.trim();
        state.shown = 20;
        renderRecordList();
      }, 180);
    });
    $("#moreRecords").addEventListener("click", () => {
      state.shown += 30;
      renderRecordList();
    });
    $("#districtMore").addEventListener("click", () => {
      state.districtShown += 12;
      renderDistrictTable();
    });
    $("#recordList").addEventListener("click", (e) => {
      const btn = e.target.closest(".record-main");
      if (!btn) return;
      const li = btn.closest(".record");
      const open = li.classList.toggle("is-open");
      btn.setAttribute("aria-expanded", String(open));
    });

    $("#refreshBtn").addEventListener("click", async () => {
      const btn = $("#refreshBtn");
      btn.classList.add("is-busy");
      try {
        SUMMARY = await fetchJSON("./data/summary.json", true);
        recordCache.clear();
        WEEKLY = null;
        POLICY = null;
        await renderRegistrations();
        toast(`원본을 다시 불러왔습니다 · ${stamp(SUMMARY.meta.collected_at)}`);
      } catch (err) {
        toast("새로고침에 실패했습니다. 잠시 후 다시 시도해 주세요.");
      } finally {
        btn.classList.remove("is-busy");
      }
    });

    $("#prevWeek").addEventListener("click", () => {
      if (state.weekIndex < (WEEKLY?.weeks.length || 0) - 1) { state.weekIndex++; renderWeekly(); }
    });
    $("#nextWeek").addEventListener("click", () => {
      if (state.weekIndex > 0) { state.weekIndex--; renderWeekly(); }
    });
    const sourceInfo = () => {
      $("#modalTitle").textContent = "자료 등록 · 수집 안내";
      $("#modalBody").innerHTML = `
        <p class="note" style="margin-bottom:14px">이 대시보드는 자료를 직접 입력받지 않고, 아래 공식 원본을 정기적으로 수집해 자동으로 채웁니다.</p>
        <div class="cmp-col" style="background:#fff">
          <div class="cmp-block"><h5>인허가 데이터</h5><p>한국관광공사 세이프스테이 「민박업소 인허가 정보」(원천: 행정안전부 지방행정인허가데이터). 호스텔업·한옥체험업·외국인관광도시민박업 등록 건을 업소 단위로 수집합니다.</p></div>
          <div class="cmp-block"><h5>제도 자료</h5><p>국민참여입법센터 입법예고, 국가법령정보센터 법령해석례·자치법규·현행 법령. 게시일과 예고기간을 그대로 표시합니다.</p></div>
          <div class="cmp-block"><h5>갱신</h5><p>GitHub Actions가 주 1회(매주 월요일 08:10 KST) 자동으로 다시 수집하며, 상단의 ‘원본 새로고침’으로 즉시 최신 파일을 다시 읽을 수 있습니다.</p></div>
        </div>`;
      $("#modal").hidden = false;
      document.body.style.overflow = "hidden";
    };
    $("#weeklySourceBtn").addEventListener("click", sourceInfo);
    $("#librarySourceBtn").addEventListener("click", sourceInfo);

    $("#libSearch").addEventListener("input", (e) => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => {
        state.lib.q = e.target.value.trim();
        state.lib.shown = 20;
        renderLibrary();
      }, 180);
    });
    ["fRegion", "fType", "fField", "fStatus", "fImpact", "fKind"].forEach((id) => {
      $(`#${id}`).addEventListener("change", () => {
        state.lib.region = $("#fRegion").value;
        state.lib.type = $("#fType").value;
        state.lib.field = $("#fField").value;
        state.lib.status = $("#fStatus").value;
        state.lib.impact = $("#fImpact").value;
        state.lib.kind = $("#fKind").value;
        state.lib.shown = 20;
        renderLibrary();
      });
    });
    $("#moreLib").addEventListener("click", () => {
      state.lib.shown += 20;
      renderLibrary();
    });
    $("#libList").addEventListener("click", (e) => {
      const item = e.target.closest(".lib-item");
      if (!item) return;
      const it = POLICY?.items.find((x) => x.id === item.dataset.id);
      if (!it) return;
      if (e.target.closest("[data-toggle]") && !e.target.closest("[data-open]")) {
        toggleSelect(it.id);
      } else if (e.target.closest("[data-open]")) {
        openItem(it);
      }
    });
    $("#libList").addEventListener("keydown", (e) => {
      const item = e.target.closest(".lib-item");
      if (!item) return;
      if ((e.key === " " || e.key === "Enter") && e.target.classList.contains("checkbox")) {
        e.preventDefault();
        toggleSelect(item.dataset.id);
      }
    });
    $("#compareBtn").addEventListener("click", openCompare);

    $("#modal").addEventListener("click", (e) => {
      if (e.target.closest("[data-close]")) closeModal();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !$("#modal").hidden) closeModal();
    });
  }

  /* ── init ────────────────────────────────────────────── */
  async function init() {
    bind();
    try {
      SUMMARY = await fetchJSON("./data/summary.json");
    } catch (err) {
      $("#summaryCards").innerHTML =
        `<p class="empty" style="grid-column:1/-1">데이터를 불러오지 못했습니다. <button class="btn btn-ghost" onclick="location.reload()">다시 시도</button></p>`;
      return;
    }
    const years = SUMMARY.years || [];
    state.year = years[0] || new Date().getFullYear();
    const latest = SUMMARY.monthly?.[state.year] || SUMMARY.monthly?.[years[0]] || [];
    const totalsByMonth = Array.from({ length: 12 }, (_, i) =>
      latest.reduce((a, row) => a + (row[i] || 0), 0));
    const nowMonth = new Date().getMonth() + 1;
    let lastMonth = 0;
    totalsByMonth.forEach((v, i) => { if (v > 0) lastMonth = i + 1; });
    state.month = totalsByMonth[nowMonth - 1] > 0 ? nowMonth : Math.max(1, lastMonth);

    yearOptions();
    monthOptions();
    fillTypeSelect();
    fillDistrictSelect();
    renderRegistrations();

    const hash = (location.hash || "").replace("#", "");
    if (["registrations", "weekly", "library", "rooms33"].includes(hash)) setTab(hash, false);
  }

  document.addEventListener("DOMContentLoaded", init);
})();
