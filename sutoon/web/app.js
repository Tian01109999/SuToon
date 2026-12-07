// SửToon — giao diện trong cửa sổ app desktop (JS thuần, không cần build)
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const enc = encodeURIComponent;

const EXPR_VI = {neutral: "bình thường", happy: "vui", sad: "buồn", angry: "giận", scared: "sợ", evil: "nham hiểm",
  surprised: "ngạc nhiên", nervous: "lo lắng", shocked: "sững sờ", crying: "khóc", tired: "mệt", smirk: "nhếch mép"};
const FRAMING_VI = {wide: "toàn", medium: "trung", close: "cận", extreme_close: "đặc tả"};
const CAMERA_VI = {static: "đứng yên", zoom_in: "zoom vào", zoom_out: "zoom ra", pan_left: "lia trái", pan_right: "lia phải",
  push_in_slow: "đẩy chậm", shake: "rung"};
const STATE_VI = {ok: "đã dựng", stale: "cần dựng lại", new: "chưa dựng", busy: "đang dựng…"};
const SLOT_VI = {left: "trái", center: "giữa", right: "phải", far_left: "xa trái", far_right: "xa phải",
  throne_seat: "ngồi ngai", throne: "trước ngai", court_left: "hàng quan trái", court_right: "hàng quan phải"};
const ERA_VI = {viet: "Việt", trung: "Trung", chung: "chung"};

const HOST = window.sutoonHost && window.chrome?.webview;
const S = {lib: null, proj: null, data: null, sel: null, poll: null, pick: null, voices: [], settings: null, gpt: null};
const host = cmd => HOST && S.proj && window.chrome.webview.postMessage(`sutoon:${cmd}|${S.proj}`);
if (HOST) document.body.classList.add("desktop");

async function api(path, body, method) {
  const r = await fetch(path, {method: method || (body !== undefined ? "POST" : "GET"),
    headers: {"Content-Type": "application/json"}, body: body !== undefined ? JSON.stringify(body) : undefined});
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || j.detail || r.statusText);
  return j;
}
const P = path => `/api/projects/${enc(S.proj)}${path}`;

// ------------------------------------------------------------------ hộp thoại của app (thay confirm/alert/prompt của trình duyệt)
const ICONS = {
  question: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><path d="M9.2 9a3 3 0 0 1 5.6 1c0 2-2.8 2.4-2.8 4.2"/><circle cx="12" cy="17.6" r=".6" fill="currentColor"/></svg>',
  warn: '<svg viewBox="0 0 24 24"><path d="M12 3 2 20.5h20z"/><path d="M12 10v4.6"/><circle cx="12" cy="17.4" r=".6" fill="currentColor"/></svg>',
  error: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><path d="m8.5 8.5 7 7m0-7-7 7"/></svg>',
  info: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><path d="M12 11v6"/><circle cx="12" cy="7.6" r=".6" fill="currentColor"/></svg>',
  render: '<svg viewBox="0 0 24 24"><rect x="2.5" y="5" width="19" height="14" rx="2"/><path d="m10 9.2 5 2.8-5 2.8z" fill="currentColor"/></svg>',
  edit: '<svg viewBox="0 0 24 24"><path d="M4 20h4L19 9l-4-4L4 16z"/><path d="m13.5 6.5 4 4"/></svg>',
};
function dialog({title, message = "", icon = "question", ok = "Đồng ý", cancel = "Huỷ", tone = "primary", input = null}) {
  return new Promise(resolve => {
    const prev = document.activeElement;
    const wrap = document.createElement("div");
    wrap.className = "dlg-backdrop";
    wrap.innerHTML = `<div class="dlg tone-${tone}" role="alertdialog" aria-modal="true" aria-labelledby="dlgT">
      <div class="dlg-head"><div class="dlg-icon ${icon}">${ICONS[icon] || ICONS.info}</div><h3 id="dlgT">${esc(title)}</h3></div>
      ${message ? `<div class="dlg-msg">${esc(message).replace(/\n/g, "<br>")}</div>` : ""}
      ${input ? `<input class="dlg-input" value="${esc(input.value || "")}" placeholder="${esc(input.placeholder || "")}">
                 <div class="dlg-err"></div>` : ""}
      <div class="dlg-foot">
        ${cancel ? `<button class="ghost dlg-cancel">${esc(cancel)}</button>` : ""}
        <button class="${tone === "danger" ? "danger-solid" : "primary"} dlg-ok">${esc(ok)}</button>
      </div></div>`;
    document.body.appendChild(wrap);
    requestAnimationFrame(() => wrap.classList.add("show"));
    const field = $(".dlg-input", wrap);
    const dismissed = field ? null : false;
    const close = val => {
      wrap.classList.remove("show");
      document.removeEventListener("keydown", key, true);
      setTimeout(() => wrap.remove(), 160);
      prev?.focus?.();
      resolve(val);
    };
    const accept = () => {
      if (!field) return close(true);
      const v = field.value.trim();
      const err = v ? (input.validate?.(v) || "") : "Hãy nhập nội dung.";
      if (err) { $(".dlg-err", wrap).textContent = err; field.focus(); return; }
      close(v);
    };
    const key = e => {
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(dismissed); }
      else if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); e.stopPropagation(); accept(); }
      else if (e.key === "Tab") {   // giữ tiêu điểm trong hộp thoại
        const f = $$("button, input", wrap);
        const i = f.indexOf(document.activeElement);
        e.preventDefault();
        f[(i + (e.shiftKey ? f.length - 1 : 1)) % f.length].focus();
      }
    };
    document.addEventListener("keydown", key, true);
    $(".dlg-ok", wrap).onclick = accept;
    if (cancel) $(".dlg-cancel", wrap).onclick = () => close(dismissed);
    wrap.onmousedown = e => { if (e.target === wrap && cancel) close(dismissed); };
    (field || $(".dlg-ok", wrap)).focus();
    if (field) field.select();
  });
}
const uiConfirm = opts => dialog(opts);
const uiAlert = (title, message, icon = "info") => dialog({title, message, icon, ok: "Đã hiểu", cancel: null});
const uiError = message => dialog({title: "Chưa thực hiện được", message, icon: "error", ok: "Đóng", cancel: null});
const uiPrompt = opts => dialog({icon: "edit", ...opts, input: opts.input || {}});

// ------------------------------------------------------------------ tab
$$(".tab").forEach(b => b.onclick = () => showTab(b.dataset.tab));
function showTab(t) {
  $$(".tab").forEach(b => b.classList.toggle("on", b.dataset.tab === t));
  $$(".pane").forEach(p => p.classList.toggle("on", p.id === "tab-" + t));
  if (t === "library") renderLibrary();
  if (t === "voice") renderCast();
  if (t === "settings") { renderSettings(); refreshGpt(); if (!UPD.info && !UPD.poll) updCheck(true); }
}

// ------------------------------------------------------------------ dự án
async function loadProjects(select) {
  const ps = await api("/api/projects");
  const sel = $("#projSel");
  sel.innerHTML = ps.length ? ps.map(p => `<option value="${esc(p.name)}">${esc(p.name)}</option>`).join("")
                            : `<option value="">(chưa có dự án)</option>`;
  const want = select || localStorage.getItem("sutoon.proj");
  if (want && ps.some(p => p.name === want)) sel.value = want;
  if (sel.value) await openProject(sel.value);
}
$("#projSel").onchange = e => openProject(e.target.value);
$("#btnNew").onclick = async () => {
  const name = await uiPrompt({title: "Tạo dự án mới", ok: "Tạo dự án",
    message: "Đặt tên cho bộ phim. Tên này cũng là tên thư mục lưu dự án.",
    input: {placeholder: "VD: Hai Bà Trưng khởi nghĩa",
      validate: v => /[<>:"/\\|?*]/.test(v) ? 'Tên không được chứa các ký tự < > : " / \\ | ? *' : ""}});
  if (!name) return;
  try {
    await api("/api/projects", {name, script: ""});
    await loadProjects(name);
    showTab("script");
  } catch (e) { uiError(e.message); }
};

async function openProject(name) {
  S.proj = name; S.sel = null;
  localStorage.setItem("sutoon.proj", name);
  const d = await api("/api/projects/" + enc(name));
  $("#script").value = d.script || "";
  $("#warnings").innerHTML = "";
  countChars();
  apply(d);
  if (d.analyze?.state === "running") startPoll();
  if (d.shots.length && d.analyze?.state !== "running") showTab("shots");
}

function apply(d) {
  S.data = d;
  renderGrid();
  renderDetail();
  renderJob();
  renderAnalyze();
  if ($("#tab-voice").classList.contains("on")) renderCast();
  const f = $("#finalLink");
  if (HOST) {   // app desktop: mở phim bằng trình phát của Windows, lưu ra thư mục tuỳ chọn
    f.hidden = true;
    $("#btnPlay").hidden = $("#btnSave").hidden = !d.final;
    $("#btnFolder").hidden = false;
  } else { f.hidden = !d.final; if (d.final) f.href = d.final; }
  const ok = d.shots.filter(s => s.state === "ok").length;
  $("#shotCount").textContent = d.shots.length ? `${ok}/${d.shots.length} shot đã dựng` : "";
}
const running = () => S.data?.job?.state === "running";
const analyzing = () => S.data?.analyze?.state === "running";

// ------------------------------------------------------------------ kịch bản
function countChars() {
  const t = $("#script").value;
  $("#charCount").textContent = t.trim() ? `${t.trim().split(/\s+/).length} từ` : "";
}
$("#script").oninput = countChars;
$("#btnSample").onclick = async () => {
  if ($("#script").value.trim() && !(await uiConfirm({title: "Nạp kịch bản mẫu?", icon: "warn", ok: "Thay bằng kịch bản mẫu",
    message: "Nội dung đang có trong ô kịch bản sẽ được thay bằng kịch bản mẫu “Trận Bạch Đằng năm 938”."}))) return;
  $("#script").value = (await api("/api/sample")).script;
  countChars();
};
$("#btnOpenFile").onclick = () => $("#fileInput").click();
$("#fileInput").onchange = async e => {
  const f = e.target.files[0];
  e.target.value = "";
  if (!f) return;
  if ($("#script").value.trim() && !(await uiConfirm({title: "Mở tệp kịch bản?", icon: "warn", ok: "Mở tệp",
    message: `Nội dung đang có trong ô kịch bản sẽ được thay bằng nội dung tệp “${f.name}”.`}))) return;
  const buf = new Uint8Array(await f.arrayBuffer());
  let bin = "";
  for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode(...buf.subarray(i, i + 0x8000));
  try {
    const r = await api("/api/import", {filename: f.name, data: btoa(bin)});
    $("#script").value = r.script;
    $("#parseMsg").textContent = `Đã nạp “${f.name}”.`;
    countChars();
  } catch (err) { uiError(err.message); }
};
async function analyze(mode) {
  if (!S.proj) { uiAlert("Chưa có dự án", "Bấm “+ Dự án mới” ở thanh trên cùng để tạo dự án trước khi chia shot."); return; }
  const script = $("#script").value;
  if (!script.trim()) { uiAlert("Kịch bản đang trống", "Dán kịch bản vào ô soạn thảo hoặc bấm “Mở tệp kịch bản…”."); return; }
  if (mode === "gpt" && S.gpt && !S.gpt.connected) {
    if (await uiConfirm({title: "Chưa đăng nhập ChatGPT", icon: "info", ok: "Đến trang đăng nhập", cancel: "Để sau",
      message: "Cần đăng nhập tài khoản ChatGPT để phân tích kịch bản.\nKhông muốn dùng ChatGPT? Bấm “Tách theo cú pháp”."})) showTab("settings");
    return;
  }
  if (S.data?.shots.length && !(await uiConfirm({title: "Chia shot lại từ đầu?", icon: "warn", ok: "Chia shot lại",
    message: `Danh sách ${S.data.shots.length} shot hiện tại sẽ được thay bằng kết quả mới.\nNhân vật bạn đã đổi tài nguyên cho mọi shot và giọng đã chọn vẫn được giữ, theo tên nhân vật.`}))) return;
  try {
    const d = await api(P("/analyze"), {script, mode});
    $("#warnings").innerHTML = (d.warnings || []).map(w => `<li>${esc(w)}</li>`).join("");
    apply(d);
    if (mode === "gpt") startPoll();
    else {
      $("#parseMsg").textContent = `${d.shots.length} shot · ${d.characters.length} nhân vật`;
      if (!(d.warnings || []).length) showTab("shots");
    }
  } catch (e) { uiError(e.message); }
}
$("#btnGpt").onclick = () => analyze("gpt");
$("#btnParse").onclick = () => analyze("offline");
function renderAnalyze() {
  const a = S.data?.analyze || {};
  const box = $("#analyzeBox");
  box.hidden = !a.state;
  box.className = "analyze " + (a.state || "");
  $("#analyzeMsg").textContent = a.state === "running" ? `${a.message} (có thể mất 1–3 phút)`
    : a.state === "error" ? "ChatGPT lỗi: " + a.message : a.message || "";
  $("#btnGpt").disabled = $("#btnParse").disabled = a.state === "running";
}

// ------------------------------------------------------------------ dựng
async function render(body) {
  try { apply(await api(P("/render"), body)); startPoll(); }
  catch (e) { uiError(e.message); }
}
$("#btnRender").onclick = () => render({});
$("#btnRenderAll").onclick = async () => {
  const n = S.data?.shots.length || 0;
  if (await uiConfirm({title: "Dựng lại toàn bộ shot?", icon: "render", ok: `Dựng lại ${n} shot`,
    message: `Tất cả ${n} shot sẽ được dựng lại từ đầu, kể cả các shot đã dựng xong.\nNếu chỉ cần dựng các shot mới hoặc vừa sửa, hãy dùng “Dựng các shot chưa dựng”.`}))
    render({force: true});
};
$("#btnExport").onclick = () => render({export: true});
$("#vRender").onclick = () => render({});
$("#btnPlay").onclick = () => host("open-video");
$("#btnSave").onclick = () => host("save-video");
$("#btnFolder").onclick = () => host("open-folder");
$("#btnCancel").onclick = async () => apply(await api(P("/cancel"), {}));

function startPoll() {
  clearInterval(S.poll);
  S.poll = setInterval(async () => {
    if (!S.proj) return;
    let d;
    try { d = await api("/api/projects/" + enc(S.proj)); } catch { return; }
    const wasAnalyzing = analyzing();
    const changed = d.shots.length !== S.data.shots.length || d.shots.some((s, i) => s.state !== S.data.shots[i]?.state)
      || d.job?.state !== S.data.job?.state || d.analyze?.state !== S.data.analyze?.state;
    if (changed) apply(d); else { S.data.job = d.job; S.data.analyze = d.analyze; renderJob(); renderAnalyze(); }
    if (wasAnalyzing && d.analyze?.state === "done") {
      $("#warnings").innerHTML = (d.analyze.warnings || []).map(w => `<li>${esc(w)}</li>`).join("");
      $("#parseMsg").textContent = d.analyze.message;
      showTab("shots");
    }
    if (d.job?.state !== "running" && d.analyze?.state !== "running") clearInterval(S.poll);
  }, 1000);
}
function renderJob() {
  const j = S.data?.job || {};
  const el = $("#job");
  el.classList.toggle("running", j.state === "running");
  el.classList.toggle("error", j.state === "error");
  $("#jobBar").style.width = j.total ? (100 * j.done / j.total) + "%" : "5%";
  $("#jobMsg").textContent = j.state === "running" ? (j.message || "Đang dựng…")
    : j.state === "error" ? "Lỗi: " + (j.message || "") : j.state === "done" ? (j.message || "Xong") : "";
  $$("#tab-shots .toolbar button:not(#btnCancel), #vRender").forEach(b => b.disabled = j.state === "running");
  $("#btnCancel").hidden = j.state !== "running";
}

// ------------------------------------------------------------------ danh sách shot (mỗi shot một dòng)
function renderGrid() {
  const g = $("#grid");
  const cur = running() ? S.data.job.current : null;
  g.innerHTML = S.data.shots.map(s => {
    const st = s.id === cur ? "busy" : s.state;
    const bg = s.thumb ? `style="background-image:url('${s.thumb}')"` : "";
    const where = s.location.kind === "insert" ? "Chèn: " + s.location.label : s.location.label;
    return `<div class="srow ${s.id === S.sel ? "sel" : ""}" data-id="${s.id}">
      <div class="img" ${bg}>${s.thumb ? "" : "chưa dựng"}</div>
      <div class="meta">
        <div class="head"><span class="id">${s.id}</span><span class="badge ${st}">${STATE_VI[st]}</span>
          <span class="muted">${FRAMING_VI[s.framing] || s.framing}</span></div>
        <div class="where" title="${esc(where)}">${esc(where)}</div>
        <div class="txt">${s.speaker ? `<b>${esc(s.speaker)}:</b> ` : ""}${esc(s.text) || "<i>(không lời)</i>"}</div>
      </div></div>`;
  }).join("") || `<p class="muted pad">Chưa có shot — viết hoặc mở kịch bản rồi bấm “Phân tích bằng ChatGPT”.</p>`;
  $$(".srow", g).forEach(c => c.onclick = () => { S.sel = c.dataset.id; renderGrid(); renderDetail(); });
}

// ------------------------------------------------------------------ chi tiết shot
function opts(list, cur, label) {
  return list.map(v => {
    const id = typeof v === "string" ? v : v.id;
    const lb = typeof v === "string" ? (label?.[v] || v) : v.label;
    return `<option value="${esc(id)}" ${id === cur ? "selected" : ""}>${esc(lb)}</option>`;
  }).join("");
}
const voiceName = id => { const v = S.voices.find(x => x.id === id); return v ? `${v.label} (${v.engine === "capcut" ? "CapCut" : "Edge"})` : "mặc định"; };
function renderDetail() {
  const box = $("#detail");
  const s = S.data?.shots.find(x => x.id === S.sel);
  if (!s) { box.className = "detail empty"; box.innerHTML = "Chọn một shot ở danh sách bên trái để xem và đổi tài nguyên."; return; }
  box.className = "detail";
  const L = S.lib;
  const busy = running();
  // không tự phát; video của đúng shot/bản dựng đang xem được giữ nguyên khi giao diện vẽ lại (không tua về đầu)
  const keep = $("video", box);
  const keepVideo = keep && keep.getAttribute("src") === s.video ? keep : null;
  const player = s.video ? `<video src="${s.video}" controls preload="metadata" playsinline poster="${s.thumb || ""}"></video>`
                         : `<div class="noimg">Shot chưa dựng</div>`;
  const loc = s.location;
  const locRow = `<div class="res">
      <img class="wide" src="${loc.thumb || ""}" alt="">
      <div class="info"><div class="k">${loc.kind === "insert" ? "Ảnh chèn" : "Bối cảnh"}</div>
        <div class="n">${esc(loc.label)}</div>
        <div class="sub">${esc(loc.asset)}${loc.name ? " · cảnh: " + esc(loc.name) : ""}</div></div>
      <div class="btns">
        <button data-pick="${loc.kind}">Đổi</button>
        ${loc.kind === "location" ? `<button data-pick="insert" class="ghost" title="Thay shot này bằng 1 ảnh chèn toàn khung">→ Ảnh chèn</button>`
                                   : `<button data-pick="location" class="ghost">→ Bối cảnh</button>`}
      </div></div>`;
  const props = [{id: "", label: "(tay không)"}, ...L.props];
  const base = id => S.data.characters.find(c => c.id === id.split("@")[0]);
  const charRows = s.characters.map(c => `<div class="res" data-cid="${esc(c.id)}">
      <img src="${c.thumb || ""}" alt="">
      <div class="info"><div class="k">Nhân vật${c.per_shot ? " · riêng shot này" : ""}</div>
        <div class="n">${esc(c.name)} <span class="sub">· ${esc(c.label)}</span></div>
        <div class="ctl">
          <label>Động tác<select data-f="action">${opts(L.actions, c.action)}</select></label>
          <label>Biểu cảm<select data-f="expression">${opts(L.expressions, c.expression, EXPR_VI)}</select></label>
          <label>Hướng<select data-f="facing">${opts(["left", "right"], c.facing, {left: "← trái", right: "phải →"})}</select></label>
          <label>Vị trí<select data-f="slot">${opts(loc.slots?.length ? loc.slots : ["left", "center", "right"], c.slot, SLOT_VI)}</select></label>
          <label>Cầm<select data-f="prop">${opts(props, c.prop || "")}</select></label>
        </div>
        <div class="sub">🎙 Giọng: ${esc(voiceName(base(c.id)?.voice))} — đổi ở tab Lồng tiếng</div></div>
      <div class="btns"><button data-pick="character" data-target="${esc(c.id)}">Đổi</button></div></div>`).join("");
  box.innerHTML = `<div class="dcol left">
      ${player}
      <h3>Shot ${s.id} <span class="badge ${s.state}">${STATE_VI[s.state]}</span></h3>
      <div class="line">${s.speaker ? `<b>${esc(s.speaker)}:</b> ` : ""}${esc(s.text) || "<i>(không lời)</i>"}</div>
      <div class="row">Khung hình <select id="dFraming">${opts(["wide", "medium", "close", "extreme_close"], s.framing, FRAMING_VI)}</select>
        Máy quay <select id="dCamera">${opts(Object.keys(CAMERA_VI), s.camera, CAMERA_VI)}</select></div>
      <div class="row">
        <button id="dApply" class="primary" ${busy ? "disabled" : ""}>Lưu chỉnh sửa & dựng lại shot</button>
        <button id="dRender" ${busy ? "disabled" : ""}>Dựng lại shot</button>
      </div>
    </div>
    <div class="dcol right">
      <h3>Tài nguyên trong shot</h3>
      ${locRow}${charRows || (loc.kind === "location" ? `<p class="muted">Shot không có nhân vật.</p>` : "")}
    </div>`;
  if (keepVideo) $("video", box).replaceWith(keepVideo);
  $$("[data-pick]", box).forEach(b => b.onclick = () => openPicker(b.dataset.pick, b.dataset.target));
  $("#dRender").onclick = () => render({shots: [s.id], force: true});
  $("#dApply").onclick = async () => {
    const characters = {};
    $$(".res[data-cid]", box).forEach(r => {
      const ch = {};
      $$("select", r).forEach(x => ch[x.dataset.f] = x.value);
      characters[r.dataset.cid] = ch;
    });
    try {
      apply(await api(P(`/shots/${s.id}/edit`), {framing: $("#dFraming").value, camera: $("#dCamera").value, characters}));
      startPoll();
    } catch (e) { uiError(e.message); }
  };
}

// ------------------------------------------------------------------ hộp chọn tài nguyên trong kho
const KIND = {location: ["locations", "bối cảnh"], insert: ["inserts", "ảnh chèn"], character: ["characters", "nhân vật"]};
function openPicker(kind, target) {
  const s = S.data.shots.find(x => x.id === S.sel);
  const cur = kind === "character" ? s.characters.find(c => c.id === target)?.asset : s.location.asset;
  S.pick = {kind, target, choice: null, cur};
  const who = kind === "character" ? " cho " + (s.characters.find(c => c.id === target)?.name || "") : "";
  $("#pickTitle").textContent = `Chọn ${KIND[kind][1]}${who} — shot ${s.id}`;
  $("#pickSearch").value = "";
  $("#pickEra").value = "";
  $$("input[name=scope]").forEach(r => { r.checked = r.value === "shot"; r.disabled = kind === "insert"; });
  $("#pickOk").disabled = true;
  $("#picker").hidden = false;
  drawPick();
  $("#pickSearch").focus();
}
function filterItems(items, q, era) {
  q = q.trim().toLowerCase();
  return items.filter(it => (!era || !it.era || it.era === era || it.era === "chung") &&
    (!q || [it.id, it.label, ...(it.tags || []), ...(it.roles || [])].join(" ").toLowerCase().includes(q)));
}
function itemHtml(it, kind, sel, cur) {
  const wide = kind !== "characters";
  const sub = kind === "characters" ? `${ERA_VI[it.era] || ""} · ${it.gender === "female" ? "nữ" : "nam"}`
            : kind === "locations" ? `${ERA_VI[it.era] || ""} · ${it.time_of_day}` : (it.tags || []).slice(0, 3).join(", ");
  return `<div class="item ${wide ? "wide" : ""} ${sel ? "sel" : ""}" data-id="${esc(it.id)}">
    <div class="im" style="background-image:url('${it.thumb}')"></div>
    <div class="lb"><b>${esc(it.label)}</b><span>${esc(sub)}${it.id === cur ? " · <i>đang dùng</i>" : ""}</span></div></div>`;
}
function drawPick() {
  const [key] = KIND[S.pick.kind];
  const items = filterItems(S.lib[key], $("#pickSearch").value, $("#pickEra").value);
  const g = $("#pickGrid");
  g.innerHTML = items.map(it => itemHtml(it, key, it.id === S.pick.choice, S.pick.cur)).join("") || `<p class="muted">Không tìm thấy.</p>`;
  $$(".item", g).forEach(el => {
    el.onclick = () => { S.pick.choice = el.dataset.id; $("#pickOk").disabled = S.pick.choice === S.pick.cur && S.pick.kind !== "insert"; drawPick(); };
    el.ondblclick = () => { S.pick.choice = el.dataset.id; doReplace(); };
  });
}
$("#pickSearch").oninput = drawPick;
$("#pickEra").onchange = drawPick;
$("#pickClose").onclick = () => $("#picker").hidden = true;
$("#picker").onclick = e => { if (e.target.id === "picker") $("#picker").hidden = true; };
document.addEventListener("keydown", e => { if (e.key === "Escape" && !$(".dlg-backdrop")) $("#picker").hidden = true; });
$("#pickOk").onclick = doReplace;
async function doReplace() {
  const p = S.pick;
  if (!p?.choice) return;
  const scope = $("input[name=scope]:checked").value;
  try {
    const d = await api(P(`/shots/${S.sel}/replace`), {kind: p.kind, asset: p.choice, target: p.target, scope, rerender: true});
    $("#picker").hidden = true;
    apply(d);
    startPoll();
  } catch (e) { uiError(e.message); }
}

// ------------------------------------------------------------------ giọng đọc
function voiceOptions(cur, gender) {
  const groups = [["CapCut · Nam", v => v.engine === "capcut" && v.gender === "nam"],
                  ["CapCut · Nữ", v => v.engine === "capcut" && v.gender === "nu"],
                  ["Microsoft Edge", v => v.engine === "edge"]];
  if (gender === "female") groups.unshift(groups.splice(1, 1)[0]);
  return groups.map(([name, f]) => `<optgroup label="${name}">${S.voices.filter(f).map(v =>
    `<option value="${esc(v.id)}" ${v.id === cur ? "selected" : ""}>${esc(v.label)}${v.region ? " · " + esc(v.region) : ""} — ${esc(v.desc)}</option>`).join("")}</optgroup>`).join("");
}
const audio = new Audio();
async function playVoice(btn, voice) {
  if (!voice) return;
  const old = btn.textContent;
  btn.textContent = "…"; btn.disabled = true;
  try {
    const rate = S.settings?.tts?.rate || "+0%";
    const r = await fetch(`/api/voices/preview?voice=${enc(voice)}&rate=${enc(rate)}`);
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || "Không tạo được giọng nghe thử");
    audio.src = URL.createObjectURL(await r.blob());
    await audio.play();
  } catch (e) { uiError(e.message); }
  finally { btn.textContent = old; btn.disabled = false; }
}
document.addEventListener("click", e => {
  const b = e.target.closest("button.play");
  if (b) playVoice(b, b.dataset.voice || $("#" + b.dataset.for)?.value);
});

function renderCast() {
  if (!S.settings) return;
  $("#vEnabled").checked = !!S.settings.tts.enabled;
  $("#vNarrator").innerHTML = voiceOptions(S.settings.tts.narrator, "male");
  const box = $("#castList");
  const chars = S.data?.characters || [];
  if (!chars.length) { box.innerHTML = `<p class="muted">Dự án chưa có nhân vật — chia shot kịch bản trước.</p>`; return; }
  const count = id => (S.data.shots || []).filter(s => s.characters.some(c => c.id.split("@")[0] === id)).length;
  const lines = id => (S.data.shots || []).filter(s => s.speaker && s.characters.some(c => c.id.split("@")[0] === id && c.name === s.speaker)).length;
  box.innerHTML = chars.map(c => {
    const a = S.lib.characters.find(x => x.id === c.asset_id) || {};
    return `<div class="cast" data-cid="${esc(c.id)}">
      <img src="${a.thumb || ""}" alt="">
      <div class="info"><div class="n">${esc(c.name)}</div>
        <div class="sub">${esc(a.label || c.asset_id || "")} · ${c.gender === "female" ? "nữ" : "nam"} · ${count(c.id)} shot, ${lines(c.id)} câu thoại</div></div>
      <div class="vrow"><select class="voice-sel">${voiceOptions(c.voice, c.gender)}</select>
        <button class="play">▶ Nghe thử</button></div></div>`;
  }).join("");
  $$(".cast", box).forEach(row => {
    const sel = $("select", row);
    $("button.play", row).dataset.voice = sel.value;
    sel.onchange = async () => {
      $("button.play", row).dataset.voice = sel.value;
      try { apply(await api(P(`/characters/${enc(row.dataset.cid)}`), {voice: sel.value})); }
      catch (e) { uiError(e.message); }
    };
  });
}
$("#vNarrator").onchange = async e => { await saveSettings({tts: {narrator: e.target.value}}); };
$("#vEnabled").onchange = async e => { await saveSettings({tts: {enabled: e.target.checked}}); };
async function saveSettings(patch) {
  try {
    S.settings = await api("/api/settings", patch);
    if (S.proj) apply(await api("/api/projects/" + enc(S.proj)));   // trạng thái shot (giọng đổi -> cần dựng lại)
  } catch (e) { uiError(e.message); }
}

// ------------------------------------------------------------------ tài khoản & cài đặt
function renderSettings() {
  const t = S.settings.tts;
  $("#sNarrator").innerHTML = voiceOptions(t.narrator, "male");
  $("#sMale").innerHTML = voiceOptions(t.male, "male");
  $("#sFemale").innerHTML = voiceOptions(t.female, "female");
  $("#sRate").value = parseInt(t.rate) || 0;
  $("#sRateVal").textContent = (parseInt(t.rate) >= 0 ? "+" : "") + (parseInt(t.rate) || 0) + "%";
  $("#sEnabled").checked = !!t.enabled;
  $("#sLipsync").checked = !!t.lipsync;
  $("#sAutoCast").checked = !!t.auto_cast;
  renderGptOptions();
}

// ---- mô hình ChatGPT (lấy từ tài khoản qua Codex), mức suy luận, cách chuyển thể
S.models = [];
async function loadModels(refresh) {
  if (!S.gpt?.connected) { S.models = []; renderGptOptions(); return; }
  $("#gptModelDesc").textContent = "Đang tải danh sách mô hình của tài khoản…";
  try {
    const r = await api("/api/gpt/models" + (refresh ? "?refresh=true" : ""));
    S.models = r.models || [];
    if (r.error) $("#gptModelDesc").textContent = "⚠️ " + r.error;
  } catch (e) { S.models = []; }
  renderGptOptions();
}
function renderGptOptions() {
  const g = S.settings.gpt;
  const def = S.models.find(m => m.default);
  const known = S.models.some(m => m.id === g.model);
  $("#gptModel").innerHTML = `<option value="">Mặc định của tài khoản${def ? ` (${esc(def.name)})` : ""}</option>`
    + S.models.map(m => `<option value="${esc(m.id)}" ${m.id === g.model ? "selected" : ""}>${esc(m.name)}</option>`).join("")
    + (g.model && !known ? `<option value="${esc(g.model)}" selected>${esc(g.model)} (đã chọn trước đây)</option>` : "");
  const cur = S.models.find(m => m.id === ($("#gptModel").value || def?.id)) || def;
  const efforts = cur?.efforts?.length ? cur.efforts
    : [{id: "low", label: "Nhanh"}, {id: "medium", label: "Vừa"}, {id: "high", label: "Kỹ"}];
  const defEff = efforts.find(e => e.id === cur?.default_effort);
  $("#gptEffort").innerHTML = `<option value="">Mặc định của mô hình${defEff ? ` (${esc(defEff.label)})` : ""}</option>`
    + efforts.map(e => `<option value="${esc(e.id)}" ${e.id === g.effort ? "selected" : ""} title="${esc(e.description || "")}">${esc(e.label)}${e.description ? " — " + esc(e.description) : ""}</option>`).join("");
  $("#gptStyle").value = $("#gptStyle2").value = g.style || "film";
  if (S.gpt?.connected && S.models.length) {
    $("#gptModelDesc").textContent = (cur ? `${cur.name}: ${cur.description} ` : "")
      + "Mức suy luận cao cho kết quả chuyển thể kỹ hơn nhưng chậm hơn và tốn lượt dùng hơn.";
  } else if (!S.gpt?.connected) $("#gptModelDesc").textContent = "Đăng nhập ChatGPT để xem các mô hình tài khoản được dùng.";
}
async function saveGpt(patch) {
  try { S.settings = await api("/api/settings", {gpt: patch}); renderGptOptions(); }
  catch (e) { uiError(e.message); }
}
$("#gptModel").onchange = e => saveGpt({model: e.target.value});
$("#gptEffort").onchange = e => saveGpt({effort: e.target.value});
$("#gptStyle").onchange = $("#gptStyle2").onchange = e => saveGpt({style: e.target.value});
$("#gptModelsRefresh").onclick = () => loadModels(true);
$("#sRate").oninput = e => $("#sRateVal").textContent = (e.target.value >= 0 ? "+" : "") + e.target.value + "%";
$("#sSave").onclick = async () => {
  const v = parseInt($("#sRate").value) || 0;
  await saveSettings({tts: {narrator: $("#sNarrator").value, male: $("#sMale").value, female: $("#sFemale").value,
    rate: (v >= 0 ? "+" : "") + v + "%", enabled: $("#sEnabled").checked, lipsync: $("#sLipsync").checked,
    auto_cast: $("#sAutoCast").checked}});
  $("#sMsg").textContent = "Đã lưu.";
  setTimeout(() => $("#sMsg").textContent = "", 2500);
};

let gptPoll = null;
async function refreshGpt() {
  try { S.gpt = await api("/api/gpt"); } catch { S.gpt = {connected: false}; }
  const g = S.gpt;
  $("#gptState").innerHTML = g.connected
    ? `✅ Đã đăng nhập <b>${esc(g.email || "ChatGPT")}</b>${g.plan ? " · gói " + esc(g.plan) : ""}`
    : g.logging_in ? `⏳ Đang chờ bạn hoàn tất đăng nhập trên trình duyệt…${g.login_url ? ` <a href="${esc(g.login_url)}" target="_blank">Mở lại trang đăng nhập</a>` : ""}`
    : g.error ? "⚠️ " + esc(g.error) : "Chưa đăng nhập ChatGPT.";
  $("#gptLogin").textContent = g.connected ? "Đăng nhập tài khoản khác" : "Đăng nhập ChatGPT";
  $("#gptLogout").hidden = !g.connected;
  $("#gptBadge").innerHTML = g.connected ? `🤖 ${esc(g.email || "ChatGPT")}` : `<a href="#" id="gptBadgeLink">🤖 Chưa đăng nhập ChatGPT</a>`;
  $("#gptBadge").classList.toggle("off", !g.connected);
  const link = $("#gptBadgeLink");
  if (link) link.onclick = e => { e.preventDefault(); showTab("settings"); };
  if ((g.connected || !g.logging_in) && gptPoll) { clearInterval(gptPoll); gptPoll = null; }
  if (g.connected && !S.models.length) loadModels();
  else if (!g.connected) { S.models = []; renderGptOptions(); }
}
$("#gptLogin").onclick = async () => {
  try {
    if (S.gpt?.connected && !(await uiConfirm({title: "Đổi tài khoản ChatGPT?", icon: "warn", ok: "Đăng nhập tài khoản khác",
      message: `Tài khoản ${S.gpt.email || "hiện tại"} sẽ được đăng xuất khỏi SửToon trước khi mở trang đăng nhập.`}))) return;
    if (S.gpt?.connected) await api("/api/gpt/logout", {});
    await api("/api/gpt/login", {});
    $("#gptState").textContent = "⏳ Đang mở trang đăng nhập ChatGPT trên trình duyệt…";
    clearInterval(gptPoll);
    gptPoll = setInterval(refreshGpt, 2500);
  } catch (e) { uiError(e.message); }
};
$("#gptLogout").onclick = async () => {
  if (!(await uiConfirm({title: "Đăng xuất ChatGPT?", icon: "warn", tone: "danger", ok: "Đăng xuất",
    message: `SửToon sẽ không dùng tài khoản ${S.gpt?.email || "này"} để phân tích kịch bản nữa. Bạn có thể đăng nhập lại bất cứ lúc nào.`}))) return;
  try { await api("/api/gpt/logout", {}); } catch (e) { uiError(e.message); }
  refreshGpt();
};
$("#gptRefresh").onclick = refreshGpt;

// ------------------------------------------------------------------ cập nhật (giống StoryToon: tải gói, kiểm tra mã, cài, tự mở lại)
const UPD = {info: null, poll: null, checking: false, restarted: false};
const mb = n => (n / 1048576).toFixed(0) + " MB";
function updShow({state, notes, canInstall, progress}) {
  if (state !== undefined) $("#updState").innerHTML = state;
  if (notes !== undefined) { $("#updNotesWrap").hidden = !notes; $("#updNotes").textContent = notes || ""; }
  if (canInstall !== undefined) $("#updInstall").hidden = !canInstall;
  if (progress !== undefined) {
    $("#updProgress").hidden = progress === null;
    if (progress) { $("#updFill").style.width = progress.pct.toFixed(1) + "%"; $("#updLabel").textContent = progress.text; }
  }
}
async function updCheck(silent) {
  if (UPD.checking || UPD.poll) return UPD.info;
  UPD.checking = true;
  $("#updCheck").disabled = true;
  if (!silent) updShow({state: "⏳ Đang kiểm tra bản mới…"});
  try {
    const r = await api("/api/update");
    $("#updCurrent").textContent = r.current;
    if (r.job && ["running", "done"].includes(r.job.state)) { updFollow(); return r; }
    UPD.info = r;
    if (r.error) updShow({state: "⚠️ " + esc(r.error), notes: "", canInstall: false});
    else if (r.available) updShow({state: `🆕 Có bản mới <b>${esc(r.version)}</b>`, notes: r.notes || "Cải thiện và sửa lỗi.", canInstall: true});
    else updShow({state: `✅ SửToon đã ở phiên bản mới nhất (${esc(r.current)}).`, notes: "", canInstall: false});
    return r;
  } catch (e) {
    updShow({state: "⚠️ " + esc(e.message)});
  } finally { UPD.checking = false; $("#updCheck").disabled = false; }
}
async function updStart(ask = true) {
  let info = UPD.info;
  if (!info?.available) info = await updCheck(false);
  if (!info?.available) return;
  if (ask && !(await uiConfirm({title: `Cập nhật SửToon ${info.version}?`, icon: "info", ok: "Cập nhật ngay",
    message: "App sẽ tự tải, kiểm tra, cài đặt rồi khởi động lại. Dự án, cài đặt và tài khoản được giữ nguyên." +
      (running() ? "\n\nĐang có shot được dựng. Việc dựng sẽ dừng khi app khởi động lại." : "")}))) return;
  try { await api("/api/update/install", {version: info.version}); updFollow(); }
  catch (e) { uiError(e.message); updCheck(true); }
}
function updFollow() {
  updShow({state: `⏳ Đang cập nhật lên ${esc(UPD.info?.version || "")}… Vui lòng không đóng ứng dụng.`, canInstall: false,
    progress: {pct: 0, text: "Đang bắt đầu tải…"}});
  $("#updCheck").disabled = true;
  if (UPD.poll) return;
  const tick = async () => {
    let s;
    try { s = await api("/api/update/status"); } catch { UPD.poll = setTimeout(tick, 1500); return; }
    if (s.state === "done") {
      UPD.poll = null;
      updShow({state: `✅ Đã cài xong bản ${esc(s.version)}. SửToon đang tự khởi động lại…`, progress: {pct: 100, text: ""}});
      if (HOST && !UPD.restarted) { UPD.restarted = true; window.chrome.webview.postMessage("sutoon:restart-after-update"); }
      setTimeout(() => updShow({state: "✅ Đã cài xong bản mới. Nếu app chưa tự mở lại, hãy đóng SửToon và mở lại."}), HOST ? 15000 : 0);
      return;
    }
    if (s.state === "error") {
      UPD.poll = null;
      $("#updCheck").disabled = false;
      updShow({state: "⚠️ Cập nhật chưa hoàn tất: " + esc(s.message) + " Ứng dụng vẫn dùng được bình thường.",
        progress: null, canInstall: !!UPD.info?.available});
      return;
    }
    let pct = 0, text = "Đang chuẩn bị…";
    if (s.stage === "download") {
      pct = s.total ? s.done / s.total * 80 : 0;
      text = "Đang tải gói cập nhật: " + mb(s.done) + (s.total ? " / " + mb(s.total) : "");
    } else if (s.stage === "verify") { pct = 82; text = "Đang kiểm tra gói tải về…"; }
    else if (s.stage === "install") { pct = 85 + (s.total ? s.done / s.total * 15 : 0); text = `Đang cài đặt: ${s.done} / ${s.total} tệp`; }
    updShow({progress: {pct, text: `${text} (${pct.toFixed(0)}%)`}});
    UPD.poll = setTimeout(tick, 1000);
  };
  UPD.poll = setTimeout(tick, 300);
}
$("#updCheck").onclick = () => updCheck(false);
$("#updInstall").onclick = () => updStart(true);
// cửa sổ desktop gọi: nút "Cập nhật" trên thanh trên cùng / hộp thoại báo có bản mới
window.sutoonUpdate = {
  open: () => { showTab("settings"); $("#updCard").scrollIntoView({behavior: "smooth"}); updCheck(false); },
  start: () => { showTab("settings"); $("#updCard").scrollIntoView({behavior: "smooth"}); updStart(false); },
};

// ------------------------------------------------------------------ tab kho
function renderLibrary() {
  if (!S.lib) return;
  const key = $("#libKind").value;
  const items = filterItems(S.lib[key], $("#libSearch").value, $("#libEra").value);
  $("#libGrid").innerHTML = items.map(it => itemHtml(it, key, false, null)).join("");
  $$("#libGrid .item").forEach(el => el.title = "Mã dùng trong kịch bản: @" + el.dataset.id);
}
$("#libSearch").oninput = renderLibrary;
$("#libKind").onchange = renderLibrary;
$("#libEra").onchange = renderLibrary;

// ------------------------------------------------------------------ khởi động
(async () => {
  [S.lib, S.settings, {voices: S.voices}] = await Promise.all([api("/api/library"), api("/api/settings"), api("/api/voices")]);
  await loadProjects();
  const m = location.hash.match(/shot=(\w+)/);   // mở thẳng 1 shot / 1 tab: #shot=s003, #tab=voice
  if (m && S.data?.shots.some(s => s.id === m[1])) { S.sel = m[1]; renderGrid(); renderDetail(); }
  const t = location.hash.match(/tab=(\w+)/);
  if (t) showTab(t[1]);
  if (running() || analyzing()) startPoll();
  refreshGpt();
  api("/api/update/status").then(s => {
    $("#updCurrent").textContent = s.current;
    if (["running", "done"].includes(s.state)) updFollow();
  }).catch(() => {});
})();
