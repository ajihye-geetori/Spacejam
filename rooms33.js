/* ─────────────────────────────────────────────────────────────
   단기임대(삼삼엠투) 분석 탭 · rooms33.js
   data/rooms33/summary.json  (전국 집계, 첫 로딩)
   data/rooms33/rooms-<시도>.json (시도별 매물·건물, 선택 시 지연 로딩)
   ───────────────────────────────────────────────────────────── */
(() => {
  "use strict";

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const nf = new Intl.NumberFormat("ko-KR");
  const num = (n) => nf.format(n || 0);
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  // 금액을 '만원' 단위로 (28.5만)
  const man = (v) => {
    if (v == null || Number.isNaN(v)) return "—";
    const m = v / 10000;
    if (m >= 100) return String(Math.round(m));
    return String(Math.round(m * 10) / 10);
  };
  const won = (v) => (v == null ? "—" : `${man(v)}만원`);
  const scoreTxt = (v) => (v ? Number(v).toFixed(2) : "—");

  // build_33m2.py 의 구간과 동일하게 유지
  const WEEK_BUCKETS = [[0, 100000, "10만 미만"], [100000, 150000, "10~15만"], [150000, 200000, "15~20만"],
    [200000, 250000, "20~25만"], [250000, 300000, "25~30만"], [300000, 400000, "30~40만"],
    [400000, 500000, "40~50만"], [500000, 700000, "50~70만"], [700000, 1e12, "70만 이상"]];
  const M4_BUCKETS = [[0, 400000, "40만 미만"], [400000, 600000, "40~60만"], [600000, 800000, "60~80만"],
    [800000, 1000000, "80~100만"], [1000000, 1300000, "100~130만"], [1300000, 1600000, "130~160만"],
    [1600000, 2000000, "160~200만"], [2000000, 1e13, "200만 이상"]];

  const state = {
    sido: "seoul", sigungu: "all", type: "all", bucket: "all", minScore: 0, q: "",
    shown: 24, buildShown: 15, regionUnit: "sido", regionShown: 20,
  };
  let S = null;                // summary.json
  let TYPES = [];              // 건물유형 이름 배열
  const files = new Map();     // code -> rooms-<code>.json
  const loading = new Set();
  let bound = false;
  let queue = Promise.resolve();

  const sidoRow = (code) => (S.sido || []).find((s) => s.code === code) || null;
  const curFile = () => files.get(state.sido) || null;

  /* ── tab 진입 ───────────────────────────────────────── */
  async function show() {
    if (!bound) bind();
    if (!S) {
      $("#r33Kpi").innerHTML = `<p class="empty" style="grid-column:1/-1">불러오는 중…</p>`;
      try {
        S = await (await fetch("./data/rooms33/summary.json", { cache: "no-cache" })).json();
      } catch (e) {
        $("#r33Kpi").innerHTML = `<p class="empty" style="grid-column:1/-1">단기임대 데이터를 불러오지 못했습니다. 잠시 후 다시 열어 주세요.</p>`;
        return;
      }
      TYPES = (S.meta && S.meta.types) || [];
      fillStatic();
      await ensureSido(state.sido);
    }
    render();
  }

  function fillStatic() {
    const sel = $("#r33Sido");
    sel.innerHTML = `<option value="">전국</option>` + (S.sido || []).map((s) =>
      `<option value="${s.code}">${s.name}</option>`).join("");
    sel.value = state.sido;
    $("#r33Type").innerHTML = `<option value="all">전체 유형</option>` +
      TYPES.map((t, i) => `<option value="${i}">${esc(t)}</option>`).join("");
    $("#r33Bucket").innerHTML = `<option value="all">전체 가격</option>` +
      WEEK_BUCKETS.map((b, i) => `<option value="${i}">${b[2]}원</option>`).join("");
  }

  async function ensureSido(code) {
    if (!code) return;
    if (files.has(code) || loading.has(code)) {
      if (loading.has(code)) await new Promise((r) => setTimeout(r, 120));
      return;
    }
    loading.add(code);
    $("#r33Rooms").innerHTML = `<li class="empty">매물을 불러오는 중…</li>`;
    try {
      const res = await fetch(`./data/rooms33/rooms-${code}.json`, { cache: "no-cache" });
      if (!res.ok) throw new Error(res.status);
      files.set(code, await res.json());
    } catch (e) {
      $("#r33Rooms").innerHTML = `<li class="empty">매물 목록을 불러오지 못했습니다.</li>`;
    } finally {
      loading.delete(code);
    }
  }

  /* ── 렌더 ───────────────────────────────────────────── */
  function render() {
    if (!S) return;
    renderHero();
    renderKpi();
    fillSigungu();
    renderRegion();
    renderTypes();
    renderBars();
    renderBuildings();
    renderRooms();
    $("#r33CondNote").textContent = condText();
  }

  function condText() {
    const parts = [];
    const s = sidoRow(state.sido);
    parts.push(s ? s.name : "전국");
    if (state.sigungu !== "all") parts.push(state.sigungu);
    if (state.type !== "all") parts.push(TYPES[Number(state.type)] || "");
    if (state.bucket !== "all") parts.push(`1주 ${WEEK_BUCKETS[Number(state.bucket)][2]}원`);
    if (state.minScore) parts.push(`평점 ${state.minScore}+`);
    return parts.filter(Boolean).join(" · ");
  }

  function renderHero() {
    const k = S.kpi || {};
    $("#r33HeroRooms").textContent = num(k.rooms);
    $("#r33HeroSub").textContent =
      `전국 ${num(k.buildings)}곳 건물 · 2실 이상 ${num(k.multi2)}곳 (${k.multi_share}%) · 평점 보유 ${num(k.scored)}건`;
    const m = S.meta || {};
    const stamp = (iso) => {
      const mm = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(iso || "");
      return mm ? `${Number(mm[2])}. ${Number(mm[3])}. ${mm[4]}:${mm[5]}` : (iso || "—");
    };
    $("#r33AsOf").textContent = stamp(m.collected_at);
    $("#r33FootCollected").textContent = `${stamp(m.collected_at)} (${m.base_date || "—"}) · 상세(평점) ${num(m.detail_covered)}건` +
      (S.kpi && S.kpi.rooms ? `(전체의 ${Math.round(m.detail_covered / S.kpi.rooms * 100)}%)` : "");
  }

  function renderKpi() {
    const k = S.kpi || {};
    const diff = (k.new != null || k.gone != null)
      ? `직전 대비 신규 ${k.new == null ? "—" : num(k.new)} · 제외 ${k.gone == null ? "—" : num(k.gone)}`
      : "첫 수집 기준";
    const cards = [
      { label: "전국 등록 매물", value: num(k.rooms), unit: "건", sub: diff, cls: "t0" },
      { label: "등록 건물", value: num(k.buildings), unit: "곳", sub: `2실 이상 ${num(k.multi2)}곳 · 전체 매물의 ${k.multi_share}%`, cls: "t0" },
      { label: "1주 임대료 중앙값", value: man(k.med), unit: "만원", sub: `25% ${man(k.p25)}만 · 75% ${man(k.p75)}만`, cls: "t1" },
      { label: "4주 총액 중앙값", value: man(k.med4), unit: "만원", sub: `25% ${man(k.p25_4)}만 · 75% ${man(k.p75_4)}만`, cls: "t2" },
      { label: "평균 평점", value: k.avg_score ? Number(k.avg_score).toFixed(2) : "—", unit: "", sub: `리뷰 보유 ${num(k.scored)}건 기준`, cls: "t1" },
    ];
    $("#r33Kpi").innerHTML = cards.map((c) => `
      <article class="stat ${c.cls}">
        <p class="stat-label">${c.label}</p>
        <p class="stat-value">${c.value}${c.unit ? `<span class="u">${c.unit}</span>` : ""}</p>
        <p class="r33-kpi-sub">${c.sub}</p>
      </article>`).join("");
  }

  function fillSigungu() {
    const sel = $("#r33Sigungu");
    const f = curFile();
    const list = f ? f.sigungu : [];
    sel.innerHTML = `<option value="all">모든 시군구</option>` +
      list.map((s) => `<option value="${esc(s)}">${esc(s)}</option>`).join("");
    if (!list.includes(state.sigungu)) state.sigungu = "all";
    sel.value = state.sigungu;
    sel.disabled = !list.length;
  }

  function renderRegion() {
    const unit = state.regionUnit;
    const table = $("#r33RegionTable");
    let rows = [];
    if (unit === "sido") {
      rows = (S.sido || []).map((s) => ({
        key: s.code, label: s.name, rooms: s.rooms, buildings: s.buildings, multi2: s.multi2,
        med: s.med, med4: s.med4, score: s.avg_score, scored: s.scored, click: "sido",
      }));
      $("#r33RegionTitle").textContent = "지역별 현황 · 시도";
      $("#r33RegionNote").textContent = "행을 누르면 그 시도로 조회 조건이 좁혀지고, 시군구 표로 바뀝니다.";
    } else {
      const scope = state.sido ? [sidoRow(state.sido)?.name].filter(Boolean) : null;
      rows = Object.entries(S.sigungu || {})
        .filter(([k]) => !scope || scope.some((nm) => k.startsWith(nm + " ")))
        .map(([k, v]) => ({
          key: k, label: k, rooms: v[0], buildings: v[1], multi2: v[2], med: v[3],
          med4: v[4], score: v[5], scored: v[6], click: "sigungu",
        }))
        .sort((a, b) => b.rooms - a.rooms);
      $("#r33RegionTitle").textContent = scope ? `${scope[0]} 시군구 현황` : "지역별 현황 · 시군구";
      $("#r33RegionNote").textContent = "행을 누르면 그 시군구로 조회 조건이 좁혀집니다.";
    }
    const shown = rows.slice(0, state.regionShown);
    const head = `<thead><tr><th>지역</th><th>매물</th><th>건물</th><th>2실+</th><th>1주 중앙값</th><th>4주 중앙값</th><th>평점</th></tr></thead>`;
    const body = shown.length ? shown.map((r) => `
      <tr data-click="${r.click}" data-key="${esc(r.key)}" class="r33-row">
        <td>${esc(r.label)}${r.click === "sigungu" && !state.sido ? "" : ""}</td>
        <td>${num(r.rooms)}</td>
        <td>${num(r.buildings)}</td>
        <td>${num(r.multi2)}</td>
        <td>${won(r.med)}</td>
        <td>${won(r.med4)}</td>
        <td>${scoreTxt(r.score)}<span class="d-sub">${num(r.scored)}건</span></td>
      </tr>`).join("")
      : `<tr><td colspan="7" style="text-align:center;color:var(--muted-2);padding:22px">표시할 지역이 없습니다.</td></tr>`;
    table.innerHTML = head + `<tbody>${body}</tbody>`;
    const more = $("#r33RegionMore");
    more.hidden = rows.length <= state.regionShown;
    more.textContent = `지역 더 보기 (${Math.max(0, rows.length - state.regionShown)}곳)`;
  }

  function bucketsOf(values, buckets) {
    const out = buckets.map((b) => [b[2], 0]);
    values.forEach((v) => {
      for (let i = 0; i < buckets.length; i++) {
        if (v >= buckets[i][0] && v < buckets[i][1]) { out[i][1] += 1; break; }
      }
    });
    return out;
  }

  function barList(el, rows, total) {
    const max = Math.max(1, ...rows.map((r) => r[1]));
    el.innerHTML = rows.map(([label, n]) => `
      <div class="r33-bar">
        <span class="r33-bar-label">${esc(label)}</span>
        <span class="track"><span class="fill" style="width:${(n / max * 100).toFixed(1)}%"></span></span>
        <span class="r33-bar-val">${num(n)}<em>${total ? Math.round(n / total * 100) : 0}%</em></span>
      </div>`).join("");
  }

  function median(v) {
    if (!v.length) return null;
    const a = v.slice().sort((x, y) => x - y);
    const m = a.length >> 1;
    return a.length % 2 ? a[m] : Math.round((a[m - 1] + a[m]) / 2);
  }

  function typeRows() {
    const f = curFile();
    if (!f) return (S.types || []).map((t) => ({ name: t.name, rooms: t.rooms, med: t.med, med4: t.med4 }));
    const map = new Map();
    f.rooms.forEach((r) => {
      if (state.sigungu !== "all") {
        const b = f.buildings[r[1]] || [""];
        if (!b[0].startsWith(state.sigungu + " ")) return;
      }
      const k = r[3];
      if (!map.has(k)) map.set(k, { name: TYPES[k] || "기타", rooms: 0, fees: [], f4: [] });
      const o = map.get(k);
      o.rooms += 1; o.fees.push(r[4]); o.f4.push(r[10]);
    });
    return [...map.values()]
      .map((o) => ({ name: o.name, rooms: o.rooms, med: median(o.fees), med4: median(o.f4) }))
      .sort((a, b) => b.rooms - a.rooms);
  }

  function renderTypes() {
    const rows = typeRows();
    const total = rows.reduce((a, r) => a + r.rooms, 0) || 1;
    const max = Math.max(1, ...rows.map((r) => r.rooms));
    $("#r33TypeList").innerHTML = rows.map((r) => `
      <div class="r33-type-row">
        <span class="r33-type-name">${esc(r.name)}</span>
        <span class="r33-type-bar"><span style="width:${(r.rooms / max * 100).toFixed(1)}%"></span></span>
        <span class="r33-type-num">${num(r.rooms)}<em>${Math.round(r.rooms / total * 100)}%</em></span>
        <span class="r33-type-fee">${won(r.med)}<em>4주 ${won(r.med4)}</em></span>
      </div>`).join("");

    const f = curFile();
    let mix = [];
    if (f) {
      const rooms = f.rooms.filter((r) => {
        if (state.sigungu === "all") return true;
        const b = f.buildings[r[1]] || [""];
        return b[0].startsWith(state.sigungu + " ");
      });
      const c = { 1: 0, 2: 0, 3: 0, 4: 0 };
      rooms.forEach((r) => { const k = Math.min(4, Math.max(1, r[7] || 1)); c[k] += 1; });
      const t = rooms.length || 1;
      mix = [["방 1개", c[1]], ["방 2개", c[2]], ["방 3개", c[3]], ["방 4개 이상", c[4]]]
        .map(([l, n]) => `<span class="r33-mix-chip">${l} <strong>${Math.round(n / t * 100)}%</strong><em>${num(n)}건</em></span>`);
    }
    $("#r33RoomMix").innerHTML = mix.join("");
    $("#r33TypeNote").textContent = f
      ? `${f.name}${state.sigungu === "all" ? "" : " " + state.sigungu} 기준 · 유형별 1주/4주 중앙값`
      : "전국 기준 · 유형별 1주/4주 중앙값";
  }

  function renderBars() {
    const f = curFile();
    const s = sidoRow(state.sido);
    let week, m4, total, note;
    if (f) {
      const rooms = f.rooms;
      total = rooms.length;
      week = bucketsOf(rooms.map((r) => r[4]), WEEK_BUCKETS);
      m4 = bucketsOf(rooms.map((r) => r[10]), M4_BUCKETS);
      note = `${f.name} ${num(total)}건 · 1주 중앙값 ${won(s && s.med)} · 4주 중앙값 ${won(s && s.med4)}`;
    } else {
      week = (S.buckets && S.buckets.week) || [];
      m4 = (S.buckets && S.buckets.month4) || [];
      total = (S.kpi || {}).rooms || 0;
      note = `전국 ${num(total)}건 기준`;
    }
    barList($("#r33BarsWeek"), week, total);
    barList($("#r33BarsMonth"), m4, total);
    $("#r33PriceNote").textContent = note;
  }

  function renderBuildings() {
    const f = curFile();
    let rows = [];
    let scopeLabel;
    if ((S.topBuildings || []).length || f) {
      if (f) {
        rows = f.buildings
          .filter((b) => state.sigungu === "all" || b[0].startsWith(state.sigungu + " "))
          .map((b) => ({ name: b[0], n: b[1], med: b[2], min: b[3], max: b[4], score: b[6], scored: b[7], sido: f.name }));
        scopeLabel = f.name + (state.sigungu === "all" ? "" : " " + state.sigungu);
      } else {
        rows = (S.topBuildings || []).map((b) => ({
          name: b[0], sido: b[1], n: b[3], min: b[4], max: b[5], med: b[6], score: b[8], scored: b[9],
        }));
        scopeLabel = "전국";
      }
    }
    const multi = rows.filter((r) => r.n >= 2).sort((a, b) => b.n - a.n || b.max - a.max);
    const shown = multi.slice(0, state.buildShown);
    const head = `<thead><tr><th>건물</th><th>호실 수</th><th>1주 범위</th><th>1주 중앙값</th><th>평점</th></tr></thead>`;
    const body = shown.length ? shown.map((b) => `
      <tr>
        <td class="r33-bname">${esc(b.name)}</td>
        <td class="r33-n">${num(b.n)}</td>
        <td class="r33-range">${b.min === b.max ? `${man(b.min)}만` : `${man(b.min)}~${man(b.max)}만`}</td>
        <td>${won(b.med)}</td>
        <td>${scoreTxt(b.score)}<span class="d-sub">${num(b.scored)}건</span></td>
      </tr>`).join("")
      : `<tr><td colspan="5" style="text-align:center;color:var(--muted-2);padding:22px">같은 건물 2실 이상인 곳이 없습니다.</td></tr>`;
    $("#r33BuildTable").innerHTML = head + `<tbody>${body}</tbody>`;
    const cnt = multi.length;
    $("#r33BuildCount").textContent = `${scopeLabel} · 2실+ ${num(cnt)}곳`;
    $("#r33BuildNote").textContent = cnt
      ? `${scopeLabel}에서 호실이 가장 많이 올라온 건물입니다. 한 건물에 여러 호실이 있으면 같은 수요를 나눠 갖는 구조라, 가격·평점을 나란히 보고 내 매물 위치를 정할 수 있습니다.`
      : `${scopeLabel}에는 2실 이상 등록된 건물이 없습니다.`;
    const more = $("#r33BuildMore");
    more.hidden = multi.length <= state.buildShown;
    more.textContent = `건물 더 보기 (${Math.max(0, multi.length - state.buildShown)}곳)`;
  }

  function filteredRooms() {
    const f = curFile();
    if (!f) return [];
    const tIdx = state.type === "all" ? null : Number(state.type);
    const bIdx = state.bucket === "all" ? null : Number(state.bucket);
    const q = state.q.toLowerCase();
    return f.rooms.filter((r) => {
      if (tIdx != null && r[3] !== tIdx) return false;
      if (bIdx != null) {
        const [lo, hi] = WEEK_BUCKETS[bIdx];
        if (!(r[4] >= lo && r[4] < hi)) return false;
      }
      if (state.minScore && !(r[8] >= state.minScore && r[9] > 0)) return false;
      if (state.sigungu !== "all") {
        const b = f.buildings[r[1]] || [""];
        if (!b[0].startsWith(state.sigungu + " ")) return false;
      }
      if (q) {
        const b = f.buildings[r[1]] || [""];
        if (!(`${r[2]} ${b[0]}`.toLowerCase().includes(q))) return false;
      }
      return true;
    }).sort((a, b) => a[4] - b[4]);
  }

  function renderRooms() {
    const f = curFile();
    const list = $("#r33Rooms");
    if (!f) {
      list.innerHTML = `<li class="empty">시도를 선택하면 매물이 표시됩니다.</li>`;
      $("#r33RoomCount").textContent = "0건";
      $("#r33Empty").hidden = true;
      $("#r33RoomsMore").hidden = true;
      return;
    }
    const rows = filteredRooms();
    $("#r33RoomCount").textContent = `${num(rows.length)}건`;
    const shown = rows.slice(0, state.shown);
    list.innerHTML = shown.map((r) => {
      const [rid, bi, name, ti, fee, mgmt, pyeong, room, score, reviews, fee4, d4, flags] = r;
      const b = f.buildings[bi] || ["", 1];
      const chips = [];
      if (b[1] >= 2) chips.push(`<span class="chip r33-hot">이 건물 ${num(b[1])}실</span>`);
      if (d4) chips.push(`<span class="chip imp">4주 ${d4}% 할인</span>`);
      if (flags & 1) chips.push(`<span class="chip">신규</span>`);
      if (flags & 2) chips.push(`<span class="chip">슈퍼호스트</span>`);
      chips.push(`<span class="chip">관리비 ${mgmt ? man(mgmt) + "만" : "없음"}</span>`);
      return `
        <li class="r33-room">
          <a class="r33-room-link" href="https://web.33m2.co.kr/guest/room/${rid}" target="_blank" rel="noopener">
            <span class="r33-room-fee">${man(fee)}<em>만/주</em></span>
            <span class="r33-room-body">
              <span class="r33-room-name">${esc(name || b[0])}</span>
              <span class="r33-room-meta">${esc(TYPES[ti] || "")}${pyeong ? ` · ${pyeong}평` : ""}${room ? ` · 방 ${room}개` : ""} · ${esc(b[0])}</span>
              <span class="r33-room-chips">${chips.join("")}</span>
            </span>
            <span class="r33-room-end">
              <span class="r33-room-4w">4주 ${won(fee4)}</span>
              <span class="r33-room-score">${reviews ? `★ ${scoreTxt(score)}<em>${num(reviews)}</em>` : "리뷰 없음"}</span>
            </span>
          </a>
        </li>`;
    }).join("");
    $("#r33Empty").hidden = rows.length > 0;
    const more = $("#r33RoomsMore");
    more.hidden = rows.length <= state.shown;
    more.textContent = `매물 더 보기 (${num(rows.length - state.shown)}건)`;
    $("#r33RoomSort").textContent = `${condText()} · 1주 임대료 낮은 순`;
  }

  /* ── 이벤트 ─────────────────────────────────────────── */
  function bind() {
    bound = true;
    $("#r33Sido").addEventListener("change", async (e) => {
      state.sido = e.target.value;
      state.sigungu = "all";
      state.shown = 24;
      state.buildShown = 15;
      state.regionShown = 20;
      if (state.sido) await ensureSido(state.sido);
      render();
    });
    $("#r33Sigungu").addEventListener("change", (e) => {
      state.sigungu = e.target.value;
      state.shown = 24;
      state.buildShown = 15;
      renderBuildings();
      renderRooms();
      $("#r33CondNote").textContent = condText();
    });
    $("#r33Type").addEventListener("change", (e) => { state.type = e.target.value; state.shown = 24; renderRooms(); $("#r33CondNote").textContent = condText(); });
    $("#r33Bucket").addEventListener("change", (e) => { state.bucket = e.target.value; state.shown = 24; renderRooms(); $("#r33CondNote").textContent = condText(); });
    $("#r33Score").addEventListener("change", (e) => { state.minScore = Number(e.target.value); state.shown = 24; renderRooms(); $("#r33CondNote").textContent = condText(); });
    $("#r33Reset").addEventListener("click", () => {
      state.sigungu = "all"; state.type = "all"; state.bucket = "all";
      state.minScore = 0; state.q = ""; state.shown = 24; state.buildShown = 15;
      $("#r33Type").value = "all"; $("#r33Bucket").value = "all"; $("#r33Score").value = "0";
      $("#r33Search").value = "";
      render();
    });

    let t;
    $("#r33Search").addEventListener("input", (e) => {
      clearTimeout(t);
      t = setTimeout(() => { state.q = e.target.value.trim(); state.shown = 24; renderRooms(); }, 180);
    });
    $("#r33RoomsMore").addEventListener("click", () => { state.shown += 24; renderRooms(); });
    $("#r33BuildMore").addEventListener("click", () => { state.buildShown += 20; renderBuildings(); });
    $("#r33RegionMore").addEventListener("click", () => { state.regionShown += 20; renderRegion(); });

    $$(".seg-mini [data-r33unit]").forEach((b) => b.addEventListener("click", () => {
      state.regionUnit = b.dataset.r33unit;
      state.regionShown = 20;
      $$(".seg-mini [data-r33unit]").forEach((x) => x.classList.toggle("is-active", x === b));
      renderRegion();
    }));

    $("#r33RegionTable").addEventListener("click", async (e) => {
      const tr = e.target.closest("tr[data-click]");
      if (!tr) return;
      if (tr.dataset.click === "sido") {
        state.sido = tr.dataset.key;
        state.sigungu = "all";
        $("#r33Sido").value = state.sido;
        state.regionUnit = "sigungu";
        state.regionShown = 20;
        $$(".seg-mini [data-r33unit]").forEach((x) => x.classList.toggle("is-active", x.dataset.r33unit === "sigungu"));
        await ensureSido(state.sido);
        render();
      } else {
        const key = tr.dataset.key;               // "서울 강남구"
        const s = (S.sido || []).find((x) => key.startsWith(x.name + " "));
        if (!s) return;
        state.sido = s.code;
        $("#r33Sido").value = state.sido;
        state.sigungu = key.slice(s.name.length + 1);
        await ensureSido(state.sido);
        render();
        $("#r33BuildHead").scrollIntoView({ behavior: "smooth", block: "start" });
      }
    });
  }

  window.Rooms33 = { show, render };
})();
