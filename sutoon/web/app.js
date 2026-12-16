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
const S = {snd: null, lib: null, proj: null, data: null, sel: null, poll: null, pick: null, voices: [], settings: null, gpt: null};
const host = cmd => HOST && S.proj && window.chrome.webview.postMessage(`sutoon:${cmd}|${S.proj}`);
if (HOST) document.body.classList.add("desktop");

async function api(path, body, method) {
  const r = await fetch(path, {method: method || (body !== undefined ? "POST" : "GET"),
    headers: {"Content-Type": "application/json"}, body: body !== undefined ? JSON.stringify(body) : undefined});
  const j = await r.json().catch(() => ({}));
  if (r.status === 401 && j.auth) loginShow("Phiên đăng nhập đã hết hoặc tài khoản bị thu hồi. Hãy đăng nhập lại.", null, true);
  if (!r.ok) throw new Error(j.error || j.detail || r.statusText);
  return j;
}

// ------------------------------------------------------------------ đăng nhập tài khoản 24Media (chặn app tới khi đăng nhập)
let loginWait = null;
function loginShow(msg, st, again) {
  const gate = $("#loginGate");
  if (!gate) return;
  const wasHidden = gate.hidden;
  gate.hidden = false;
  document.body.classList.add("locked");
  $("#loginErr").textContent = msg || "";
  const saved = st?.saved || [];
  $("#loginSaved").hidden = !saved.length;
  $("#loginSaved").innerHTML = saved.length ? "Đã dùng trên máy này: " +
    saved.map(e => `<button type="button" class="ghost" data-mail="${esc(e)}">${esc(e)}</button>`).join(" ") : "";
  $$("#loginSaved [data-mail]").forEach(b => b.onclick = () => { $("#loginEmail").value = b.dataset.mail; $("#loginPass").focus(); });
  if (again && wasHidden) loginWait = null, loginRequired().then(() => location.reload());   // bị khoá giữa chừng
  if (wasHidden) setTimeout(() => ($("#loginEmail").value ? $("#loginPass") : $("#loginEmail")).focus(), 50);
}
function loginRequired() {   // xong khi đã đăng nhập
  return loginWait || (loginWait = (async () => {
    let st;
    try { st = await api("/api/auth/status"); } catch (e) { st = {logged_in: false, message: e.message}; }
    if (st.logged_in) { S.account = st; return st; }
    if (st.saved?.length && !$("#loginEmail").value) $("#loginEmail").value = st.saved[0];
    loginShow(st.message, st);
    return new Promise(resolve => {
      $("#loginForm").onsubmit = async ev => {
        ev.preventDefault();
        $("#loginGo").disabled = true;
        $("#loginErr").textContent = "Đang kiểm tra tài khoản…";
        try {
          const r = await api("/api/auth/login", {email: $("#loginEmail").value, password: $("#loginPass").value,
                                                  remember: $("#loginRemember").checked});
          $("#loginPass").value = "";
          $("#loginGate").hidden = true;
          document.body.classList.remove("locked");
          S.account = r;
          resolve(r);
        } catch (e) { $("#loginErr").textContent = e.message; }
        finally { $("#loginGo").disabled = false; }
      };
    });
  })());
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
function dialog({title, message = "", icon = "question", ok = "Đồng ý", cancel = "Huỷ", tone = "primary", input = null, form = null}) {
  return new Promise(resolve => {
    const prev = document.activeElement;
    const wrap = document.createElement("div");
    wrap.className = "dlg-backdrop";
    wrap.innerHTML = `<div class="dlg tone-${tone}" role="alertdialog" aria-modal="true" aria-labelledby="dlgT">
      <div class="dlg-head"><div class="dlg-icon ${icon}">${ICONS[icon] || ICONS.info}</div><h3 id="dlgT">${esc(title)}</h3></div>
      ${message ? `<div class="dlg-msg">${esc(message).replace(/\n/g, "<br>")}</div>` : ""}
      ${input ? `<input class="dlg-input" value="${esc(input.value || "")}" placeholder="${esc(input.placeholder || "")}">
                 <div class="dlg-err"></div>` : ""}
      ${form ? `<div class="dlg-form">${form.html}</div><div class="dlg-err"></div>` : ""}
      <div class="dlg-foot">
        ${cancel ? `<button class="ghost dlg-cancel">${esc(cancel)}</button>` : ""}
        <button class="${tone === "danger" ? "danger-solid" : "primary"} dlg-ok">${esc(ok)}</button>
      </div></div>`;
    document.body.appendChild(wrap);
    requestAnimationFrame(() => wrap.classList.add("show"));
    const field = $(".dlg-input", wrap);
    const dismissed = field || form ? null : false;
    const close = val => {
      wrap.classList.remove("show");
      document.removeEventListener("keydown", key, true);
      setTimeout(() => wrap.remove(), 160);
      prev?.focus?.();
      resolve(val);
    };
    const accept = () => {
      if (form) {   // biểu mẫu: collect() trả về giá trị, hoặc chuỗi = lỗi cần sửa
        const v = form.collect(wrap);
        if (typeof v === "string") { $(".dlg-err", wrap).textContent = v; return; }
        return close(v);
      }
      if (!field) return close(true);
      const v = field.value.trim();
      const err = v ? (input.validate?.(v) || "") : "Hãy nhập nội dung.";
      if (err) { $(".dlg-err", wrap).textContent = err; field.focus(); return; }
      close(v);
    };
    const key = e => {
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(dismissed); }
      else if (e.key === "Enter" && !e.shiftKey && e.target.tagName !== "TEXTAREA") { e.preventDefault(); e.stopPropagation(); accept(); }
      else if (e.key === "Tab") {   // giữ tiêu điểm trong hộp thoại
        const f = $$("button, input, select, textarea", wrap);
        const i = f.indexOf(document.activeElement);
        e.preventDefault();
        f[(i + (e.shiftKey ? f.length - 1 : 1)) % f.length].focus();
      }
    };
    document.addEventListener("keydown", key, true);
    $(".dlg-ok", wrap).onclick = accept;
    if (cancel) $(".dlg-cancel", wrap).onclick = () => close(dismissed);
    wrap.onmousedown = e => { if (e.target === wrap && cancel) close(dismissed); };
    if (form?.init) form.init(wrap);
    (field || (form && $("input, select, textarea", wrap)) || $(".dlg-ok", wrap)).focus();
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
  if (t === "pace") paceOpen();
  if (t === "voice") renderCast();
  if (t === "thumb" && window.thOpen) thOpen();
  if (t === "settings") { renderSettings(); refreshGpt(); if (!UPD.info && !UPD.poll) updCheck(true); }
}

// ------------------------------------------------------------------ dự án
async function loadProjects(select) {
  const ps = abc(await api("/api/projects"));
  S.projects = ps;
  const sel = $("#projSel");
  sel.innerHTML = projOptions(ps);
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

$("#btnDelProj").onclick = async () => {
  const name = S.proj;
  if (!name) return uiAlert("Chưa mở dự án", "Chọn dự án cần xoá ở ô chọn dự án trước.");
  let plan;
  try { plan = await api(P("/delete-plan")); } catch (e) { return uiError(e.message); }
  const VI = {character: "nhân vật / trang phục", location: "bối cảnh", prop: "đạo cụ", sound: "âm thanh AI"};
  const groups = Object.entries(plan.delete).filter(([, v]) => v.length);
  const total = groups.reduce((n, [, v]) => n + v.length, 0);
  const list = groups.map(([k, v]) => `<div><b>${v.length} ${VI[k]}</b>: <span class="muted">${v.slice(0, 12).map(x => esc(x.label.split(" (")[0])).join(", ")}${v.length > 12 ? ", …" : ""}</span></div>`).join("");
  const ok = await dialog({title: `Xoá dự án “${name}”?`, icon: "warn", tone: "danger", ok: "Xoá vĩnh viễn",
    message: "Xoá kịch bản, storyboard, mọi shot và phim đã dựng, thumbnail của dự án. Không hoàn tác được."
      + (plan.series ? `\nDự án là một tập của bộ “${plan.series}”: tập này được gỡ khỏi bộ phim${plan.series_gone ? " (tập cuối cùng — bỏ luôn sổ bộ phim)" : ""}.` : ""),
    form: {html: `<label class="dlg-chk"><input type="checkbox" class="f-assets" ${total ? "checked" : "disabled"}>
        Xoá cả tài nguyên AI chỉ dự án này dùng${total ? ` (${total})` : " — không có"}</label>
      ${total ? `<div class="del-plan">${list}</div>` : ""}
      ${plan.kept ? `<div class="muted small">Giữ lại ${plan.kept} tài nguyên đang dùng chung với dự án / bộ phim khác.</div>` : ""}
      <div class="muted small">Tài nguyên dựng sẵn của app (bộ Tam Quốc, kho âm thanh) không bị xoá.</div>
      <label class="dlg-f">Gõ tên dự án để xác nhận<input class="f-name" placeholder="${esc(name)}" autocomplete="off"></label>`,
      collect: w => $(".f-name", w).value.trim() !== name ? "Tên dự án chưa đúng." : {assets: $(".f-assets", w).checked}}});
  if (!ok) return;
  try {
    const r = await api(P("/delete"), ok);
    const d = r.deleted, n = d.character + d.location + d.prop + d.sound;
    localStorage.removeItem("sutoon.proj");
    if (!r.projects.length) return location.reload();
    S.proj = null;
    await loadProjects(abc(r.projects)[0].name);
    uiAlert("Đã xoá dự án", `Đã xoá “${name}”` + (n ? ` và ${n} tài nguyên AI (${d.character} nhân vật / trang phục, ${d.location} bối cảnh, ${d.prop} đạo cụ, ${d.sound} âm thanh)` : "") + ".");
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
  if ($("#tab-thumb").classList.contains("on") && window.thOpen) thOpen();
}

function apply(d) {
  S.data = d;
  showSeriesBadge(d);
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
  renderCounts(d);
  watchStages(d);
}
// Tự vẽ trang phục theo giai đoạn cho nhân vật chính (chạy nền khi mở dự án) -> xong thì nạp lại thư viện + dự án
let stPoll = null;
function watchStages(d) {
  if (stPoll || d.stages_job?.state !== "running") return;
  const proj = S.proj, msg = () => $("#castMsg");
  msg().textContent = "⏳ " + d.stages_job.message;
  stPoll = setInterval(async () => {
    let j;
    try { j = await api("/api/costumes/job"); } catch { return; }
    if (j.state === "running") return;
    clearInterval(stPoll); stPoll = null;
    msg().textContent = j.state === "done" ? "✓ " + j.message : "";
    if (j.state === "error") uiError(j.message);
    if (S.proj !== proj) return;
    S.lib = sortLib(await api("/api/library"));
    apply(await api("/api/projects/" + enc(S.proj)));
  }, 2000);
}
function renderCounts(d) {
  $("#motionSw").hidden = !d.shots.length;
  $("#motionOn").checked = !!d.motion;
  $("#subsSw").hidden = !d.shots.length;
  $("#subsOff").checked = !!d.hide_subs;
  const ok = d.shots.filter(s => s.state === "ok").length;
  const todo = d.shots.length - ok;
  $("#btnRender").textContent = todo ? `Dựng ${todo} shot mới / đã sửa` : "Dựng các shot chưa dựng";
  $("#shotCount").textContent = (d.shots.length ? `${ok}/${d.shots.length} shot đã dựng` : "")
    + (d.analyze?.state === "running" && d.analyze.chunks?.length
       ? ` · ChatGPT đang chuyển thể: ${d.analyze.chunks.filter(c => c.state === "done").length}/${d.analyze.chunks.length} đoạn` : "")
    + (d.analyze?.state === "partial" ? " · có đoạn kịch bản lỗi — xem tab Kịch bản" : "");
}
// lưu chỉnh sửa shot mà không vẽ lại panel (đang sửa dở không bị mất, video không tua về đầu)
function applyQuiet(d) {
  S.data = d;
  renderGrid();
  renderJob();
  renderCounts(d);
  const box = $("#detail"), s = d.shots.find(x => x.id === S.sel);
  if (box._stale) { renderDetail(); return; }
  const b = $("h3 .badge", box);
  if (s && b) { b.className = `badge ${s.state}`; b.textContent = STATE_VI[s.state]; }
}
const running = () => S.data?.job?.state === "running";
const analyzing = () => S.data?.analyze?.state === "running";

// ------------------------------------------------------------------ kịch bản
function countChars() {
  const t = $("#script").value;
  // kịch bản phân cảnh (## CẢNH nn + DIỄN BIẾN / LỜI DẪN CHUYỆN / LỜI THOẠI): server tự đọc theo từng CẢNH
  const scenes = (t.match(/^\s*(?:#{1,4}\s*)?\**\s*(?:CẢNH|Cảnh|SCENE)\s*\d+/gm) || []).length;
  const marks = ["LỜI DẪN CHUYỆN", "DIỄN BIẾN", "LỜI THOẠI", "KẾT CẢNH", "ÂM THANH"].filter(m => t.toUpperCase().includes(m)).length;
  const sp = scenes >= 1 && marks >= 2;
  $("#charCount").textContent = (t.trim() ? `${t.trim().split(/\s+/).length} từ` : "")
    + (sp ? ` · 🎞 kịch bản phân cảnh: ${scenes} CẢNH — giữ nguyên văn lời dẫn, lời thoại` : "");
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
async function analyze() {
  if (!S.proj) { uiAlert("Chưa có dự án", "Bấm “+ Dự án mới” ở thanh trên cùng để tạo dự án trước khi chia shot."); return; }
  const script = $("#script").value;
  if (!script.trim()) { uiAlert("Kịch bản đang trống", "Dán kịch bản vào ô soạn thảo hoặc bấm “Mở tệp kịch bản…”."); return; }
  if (S.settings?.gpt?.engine === "gemini") {
    let g = S.gem;
    if (!g) try { g = (await api("/api/ai")).gemini; } catch { g = null; }
    if (g && !g.logged_in) {
      if (await uiConfirm({title: "Chưa đăng nhập Gemini", icon: "info", ok: "Đến trang đăng nhập", cancel: "Để sau",
        message: "Đang chọn Gemini để chuyển thể kịch bản — cần cài Antigravity CLI và đăng nhập tài khoản Google ở thẻ Gemini."})) showTab("settings");
      return;
    }
  } else if (S.gpt && !S.gpt.connected) {
    if (await uiConfirm({title: "Chưa đăng nhập ChatGPT", icon: "info", ok: "Đến trang đăng nhập", cancel: "Để sau",
      message: "Cần đăng nhập tài khoản ChatGPT để chuyển thể kịch bản thành phim."})) showTab("settings");
    return;
  }
  if (S.data?.shots.length && !(await uiConfirm({title: "Chia shot lại từ đầu?", icon: "warn", ok: "Chia shot lại",
    message: `Danh sách ${S.data.shots.length} shot hiện tại sẽ được thay bằng kết quả mới.\nNhân vật bạn đã đổi tài nguyên cho mọi shot và giọng đã chọn vẫn được giữ, theo tên nhân vật.`}))) return;
  try {
    const d = await api(P("/analyze"), {script});
    $("#warnings").innerHTML = "";
    apply(d);
    startPoll();
  } catch (e) { uiError(e.message); }
}
$("#btnGpt").onclick = () => analyze();
const CHUNK_VI = {pending: "chờ", running: "đang chuyển thể…", done: "xong", error: "lỗi"};
function renderAnalyze() {
  const a = S.data?.analyze || {};
  const box = $("#analyzeBox");
  box.hidden = !a.state;
  box.className = "analyze " + (a.state || "");
  const ch = a.chunks || [];
  $("#analyzeMsg").textContent = a.state === "running" ? (ch.length ? `${a.message} — shot hiện dần ở tab Shot` : `${a.message} (có thể mất 1–3 phút)`)
    : a.state === "error" ? "ChatGPT lỗi: " + a.message : a.message || "";
  $("#btnGpt").disabled = a.state === "running";
  const list = $("#chunkList");
  list.hidden = !ch.length;
  list.innerHTML = ch.map(c => `<div class="chunk ${c.state}" title="${esc(c.message || c.preview)}">
      <b>Đoạn ${c.i + 1}</b> <span class="st">${CHUNK_VI[c.state] || c.state}${c.state === "done" ? ` · ${c.shots} shot` : ""}</span>
      <span class="pv">${esc(c.state === "error" ? c.message : c.preview)}</span>
      ${a.state !== "running" && (c.state === "error" || c.state === "done")
        ? `<button class="${c.state === "error" ? "primary" : "ghost"}" data-rechunk="${c.i}">↻ Phân tích lại</button>` : ""}
    </div>`).join("");
  list.querySelectorAll("[data-rechunk]").forEach(b => b.onclick = async () => {
    const i = +b.dataset.rechunk;
    const c = ch[i];
    if (c.state === "done" && !(await uiConfirm({title: `Chuyển thể lại đoạn ${i + 1}?`, icon: "warn", ok: "Chuyển thể lại",
      message: `${c.shots} shot của đoạn này sẽ được thay bằng kết quả mới. Các đoạn khác giữ nguyên.`}))) return;
    try { apply(await api(P("/analyze/chunk"), {index: i})); startPoll(); } catch (e) { uiError(e.message); }
  });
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
    message: `Tất cả ${n} shot sẽ được dựng lại từ đầu, kể cả các shot đã dựng xong.\nNếu chỉ cần dựng các shot mới hoặc vừa sửa, hãy dùng nút “Dựng … shot mới / đã sửa”.`}))
    render({force: true});
};
$("#btnExport").onclick = () => render({export: true});
$("#motionOn").onchange = async (e) => {
  const on = e.target.checked;
  try { apply(await api(P("/motion"), {level: on ? 1 : 0})); }
  catch (err) { e.target.checked = !on; uiError(err.message); }
};
$("#subsOff").onchange = async (e) => {
  const hide = e.target.checked;
  try { apply(await api(P("/subs"), {hide})); }
  catch (err) { e.target.checked = !hide; uiError(err.message); }
};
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
    if (wasAnalyzing && d.analyze?.state === "partial") $("#parseMsg").textContent = d.analyze.message;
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
    const where = s.location.label || (s.location.name ? s.location.name + " (chưa có bối cảnh)" : "");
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
// thanh xoay (độ) — tự lưu khi thả chuột
function rotRange(attr, cur) {
  cur = Math.round(+cur || 0);
  return `<label>Xoay<span class="vr"><input type="range" ${attr} min="-180" max="180" step="5" value="${cur}"
    oninput="this.nextElementSibling.textContent=this.value+'°'"><span class="vv">${cur}°</span></span></label>`;
}
const SIZE_OPTS = [0.5, 0.75, 1, 1.25, 1.5, 2, 2.5];
// ô chọn cỡ (giá trị lạ, vd chỉnh bằng lăn chuột, vẫn hiện đúng)
function sizeSel(attr, cur) {
  cur = +cur || 1;
  const list = SIZE_OPTS.includes(+cur.toFixed(2)) ? SIZE_OPTS : [...SIZE_OPTS, +cur.toFixed(2)].sort((a, b) => a - b);
  return `<label>Cỡ<select ${attr}>${list.map(v => `<option value="${v}" ${Math.abs(v - cur) < 0.005 ? "selected" : ""}>${Math.round(v * 100)}%${v === 1 ? " (chuẩn)" : ""}</option>`).join("")}</select></label>`;
}
// ---- sắp xếp theo bảng chữ cái tiếng Việt (a ă â b c d đ e ê …, số theo giá trị: "Tập 2" trước "Tập 10")
const VI = new Intl.Collator("vi", {sensitivity: "base", numeric: true});
const labelOf = x => typeof x === "string" ? x : (x?.label ?? x?.name ?? x?.id ?? "");
function abc(list, key = labelOf) { return [...(list || [])].sort((a, b) => VI.compare(String(key(a)), String(key(b)))); }
// kho tài nguyên / âm thanh: mọi mảng mục có nhãn -> theo bảng chữ cái
function sortLists(obj) {
  if (!obj || typeof obj !== "object") return obj;
  for (const [k, v] of Object.entries(obj)) {
    if (Array.isArray(v) && v.length && typeof v[0] === "object" && v[0] && ("label" in v[0] || "name" in v[0]))
      obj[k] = abc(v);
  }
  return obj;
}
const sortLib = lib => sortLists(lib);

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
  if (S.autoFlush) { const f = S.autoFlush; S.autoFlush = null; f(); }   // chỉnh sửa chưa kịp lưu của shot trước
  const ae = document.activeElement;
  if (box.dataset.sid === S.sel && ae && box.contains(ae) && ["TEXTAREA", "INPUT"].includes(ae.tagName) && ae.type !== "range") {
    box._stale = true;                       // đang gõ: vẽ lại sau khi lưu xong
    const cur = S.data?.shots.find(x => x.id === S.sel), b = $("h3 .badge", box);
    if (cur && b) { b.className = `badge ${cur.state}`; b.textContent = STATE_VI[cur.state]; }
    return;
  }
  box._stale = false;
  box.dataset.sid = S.sel || "";
  const s = S.data?.shots.find(x => x.id === S.sel);
  if (!s) { box._kick = box.onchange = null; box.className = "detail empty"; box.innerHTML = "Chọn một shot ở danh sách bên trái để xem và đổi tài nguyên."; return; }
  box.className = "detail";
  const L = S.lib;
  const busy = running();
  // không tự phát; video của đúng shot/bản dựng đang xem được giữ nguyên khi giao diện vẽ lại (không tua về đầu)
  const keep = $("video", box);
  const keepVideo = keep && keep.getAttribute("src") === s.video ? keep : null;
  const player = s.video ? `<video src="${s.video}" controls preload="metadata" playsinline poster="${s.thumb || ""}"></video>`
                         : `<div class="noimg">Shot chưa dựng</div>`;
  const loc = s.location;
  // 3 mục luôn có: Bối cảnh · Nhân vật · Đạo cụ — mục trống có nút thêm (từ kho hoặc Claude vẽ)
  const sec = (n, title, body, add = "") => `<div class="rsec"><div class="rsec-h"><span class="no">${n}</span>${title}</div>
      ${body}${add ? `<div class="rsec-add">${add}</div>` : ""}</div>`;
  const none = t => `<div class="rsec-none muted">${t}</div>`;
  const locSec = sec(1, "Bối cảnh", `<div class="res">
      ${loc.thumb ? `<img class="wide" src="${loc.thumb}" alt="">` : `<div class="ph">🏯</div>`}
      <div class="info"><div class="n">${esc(loc.label || `Chưa có bối cảnh — bấm ✨ để ${AIN()} vẽ`)}</div>
        <div class="sub">${esc(loc.asset || "")}${loc.name ? " · cảnh: " + esc(loc.name) : ""}</div></div>
      <div class="btns">
        <button data-pick="location">Đổi</button>
        <button class="ai-btn" data-ai="location|" title="${AIN()} tạo bối cảnh mới cho shot này — mỗi lần một phương án khác">✨ ${loc.thumb ? "Tạo lại" : AIN() + " vẽ"}</button>
      </div></div>`);
  const props = [{id: "", label: "(tay không)"}, ...L.props];
  const base = id => S.data.characters.find(c => c.id === id.split("@")[0]);
  const cname = id => s.characters.find(x => x.id === id)?.name || id;
  // ai đang bế / cõng / ôm… người này (người này dính theo họ)
  const heldBy = c => s.characters.find(o => o.interact && o.partner === c.id && o.id !== c.id);
  const interOpts = [{id: "", label: "(không)"}, ...(L.interacts || [])];
  const charRows = s.characters.map(c => `<div class="res" data-cid="${esc(c.id)}">
      <img src="${c.thumb || ""}" alt="">
      <div class="info"><div class="k">${[c.per_shot ? "riêng shot này" : "",
          heldBy(c) ? `dính theo ${esc(cname(heldBy(c).id))} (${esc(((L.interacts || []).find(x => x.id === heldBy(c).interact)?.label || "").toLowerCase())})` : ""].filter(Boolean).join(" · ")}</div>
        <div class="n">${esc(c.name)} <span class="sub">· ${esc(c.label)}</span></div>
        <div class="ctl">
          <label>Động tác<select data-f="action">${opts(L.actions, c.action)}</select></label>
          <label>Biểu cảm<select data-f="expression">${opts(abc(L.expressions, v => EXPR_VI[v] || v), c.expression, EXPR_VI)}</select></label>
          <label>Hướng<select data-f="facing">${opts(["left", "right"], c.facing, {left: "← trái", right: "phải →"})}</select></label>
          <label>Vị trí<button class="pos-btn" data-posed="${esc(c.id)}" title="Mở khung như video, kéo nhân vật đến chỗ muốn đặt">📍 ${c.pos ? "đặt bằng chuột" : esc(SLOT_VI[c.slot] || c.slot)}</button></label>
          ${(c.stages || []).length ? `<label title="Giai đoạn trang phục (cùng mặt, tóc — chỉ thay đồ). Tự động = theo shot bắt đầu của từng giai đoạn, đặt ở tab Lồng tiếng">Trang phục<select data-f="stage">${opts([
            {id: "", label: "Tự động" + (c.stage ? "" : ` (${c.stage_now || "gốc"})`)},
            {id: "base", label: "Trang phục gốc"}, ...c.stages.map(x => ({id: x.id, label: x.name}))], c.stage || "")}</select></label>` : ""}
          <label title="Ngồi trên lưng thú. Động tác “đi” / “chạy” thì con thú bước đi, người giữ động tác thân trên">Cưỡi<select data-f="mount">${opts([{id: "", label: "(đi bộ)"}, ...abc(L.mounts)], c.mount || "")}</select></label>
          ${s.characters.length > 1 ? `<label title="Nhân vật này bế / cõng / ôm… người được chọn. Hai người dính vào nhau: đặt vị trí (kéo ai cũng được) thì cả hai cùng dời, đi thì cùng đi; cỡ từng người vẫn chỉnh riêng">Tương tác<select data-f="interact">${opts(interOpts, c.interact || "")}</select></label>
          <label class="inter-with" ${c.interact ? "" : "hidden"}>với<select data-f="partner">${opts(s.characters.filter(o => o.id !== c.id).map(o => ({id: o.id, label: o.name})), c.partner || "")}</select></label>` : ""}
        </div>
        <div class="sub">🎙 Giọng: ${esc(voiceName(base(c.id)?.voice))} — đổi ở tab Lồng tiếng</div></div>
      <div class="btns"><button data-pick="character" data-target="${esc(c.id)}">Đổi</button>
        <button class="ai-btn" data-ai="character|${esc(c.id)}" title="${AIN()} tạo nhân vật mới cho shot này — mỗi lần một phương án khác">✨ Tạo lại</button>
        <button data-dupchar="${esc(c.id)}" title="Thêm nhanh 1 người tương tự (cùng hình, cùng động tác) đứng cạnh">＋1</button>
        <button class="ghost" data-unchar="${esc(c.id)}" title="Bỏ nhân vật này khỏi shot">✕ Bỏ</button></div></div>`).join("");
  const inShot = new Set(s.characters.map(c => c.id.split("@")[0]));
  const others = S.data.characters.filter(c => !inShot.has(c.id));
  const charSec = sec(2, "Nhân vật", charRows || none("Shot chưa có nhân vật."),
    `${others.length ? `<select id="dAddChar">${abc(others).map(c => `<option value="${esc(c.id)}">${esc(c.name)}${c.role ? " — " + esc(c.role) : ""}</option>`).join("")}</select>
        <button id="dAddCharGo" title="Thêm nhân vật đã có trong phim; máy tự đặt vào chỗ trống">+ Thêm</button>` : ""}
      <button data-pick="character" title="Chọn một nhân vật trong kho để thêm vào shot">+ Từ kho…</button>
      <button class="ai-btn" data-ai="addchar|" title="Mô tả nhân vật cần thêm, ${AIN()} vẽ rồi tự đặt vào shot">✨ ${AIN()} vẽ nhân vật mới</button>`);
  const holders = s.characters.filter(c => c.prop);
  const propRows = holders.map(c => `<div class="res" data-pcid="${esc(c.id)}">
      ${c.prop_thumb ? `<img class="wide" src="${c.prop_thumb}" alt="">` : `<div class="ph">🗡</div>`}
      <div class="info"><div class="k">${esc(c.name)} cầm</div>
        <div class="n">${esc(c.prop_label || c.prop)}</div>
        <div class="ctl"><label>Đổi đạo cụ<select data-f="prop">${opts(props, c.prop)}</select></label>
          ${sizeSel('data-f="prop_size"', c.prop_size)}
          ${rotRange('data-f="prop_rot"', c.prop_rot)}</div></div>
      <div class="btns">
        <button class="ai-btn" data-ai="prop|${esc(c.id)}" title="${AIN()} vẽ lại đạo cụ này cho riêng shot này — đạo cụ khác giữ nguyên">✨ Tạo lại</button>
        <button class="ghost" data-unprop="${esc(c.id)}" title="Bỏ đạo cụ (tay không)">✕ Bỏ</button></div></div>`).join("");
  const heldAdd = !s.characters.length ? "" : `<div class="rsec-add">
      <select id="dPropWho" title="Ai cầm">${abc(s.characters).map(c => `<option value="${esc(c.id)}">${esc(c.name)}</option>`).join("")}</select>
      <select id="dPropWhat">${opts(L.props, "")}</select>
      <button id="dPropGo">+ Thêm</button>
      <button class="ai-btn" id="dPropAi" title="${AIN()} vẽ đạo cụ mới cho người đang chọn, tự gắn vào tay">✨ ${AIN()} vẽ đạo cụ</button></div>`;
  // đồ vật đặt trong bối cảnh (bàn, chum, bát hương...) — không cần nhân vật cầm
  const sps = s.scene_props || [];
  const spSlots = [["", "Tự đặt"], ...(loc.slots?.length ? loc.slots : ["left", "center", "right"]).map(x => [x, SLOT_VI[x] || x])];
  const onTable = (L.scene_props || []).filter(p => p.group === "item" || p.group === "ai");
  const spRows = sps.map(p => `<div class="res" data-sp="${p.i}">
      ${p.thumb ? `<img class="wide" src="${p.thumb}" alt="">` : `<div class="ph">🏺</div>`}
      <div class="info"><div class="k">${p.link ? `🔗 gắn với ${esc(cname(p.link))} — đi theo người này` : "trong bối cảnh"}</div>
        <div class="n">${esc(p.label)}</div>
        ${p.table ? `<div class="sp-items">${p.items.length ? p.items.map((it, j) => `<span class="chip" title="${esc(it.label)}">${esc(it.label.length > 26 ? it.label.slice(0, 24) + "…" : it.label)}
            <button class="x" data-unitem="${p.i}|${j}" title="Bỏ khỏi mặt bàn">✕</button></span>`).join("")
          : `<span class="muted small">Mặt bàn trống</span>`}</div>` : ""}
        <div class="ctl"><label>Vị trí<button class="pos-btn" data-posed="sp:${p.i}" title="Mở khung như video, kéo đồ vật đến chỗ muốn đặt">📍 ${p.pos ? "đặt bằng chuột" : esc((spSlots.find(([v]) => v === (p.slot || "")) || ["", p.slot || "Tự đặt"])[1])}</button></label>
          ${sizeSel('data-spf="size"', p.size)}
          ${rotRange('data-spf="rot"', p.rot)}
          ${s.characters.length ? `<label title="Gắn đồ vật với một nhân vật: đồ đi theo người đó và to nhỏ theo người đó. Mở 📍 rồi kéo đồ đến chỗ muốn đặt so với người">Gắn với<select data-spf="link">${opts([{id: "", label: "(không gắn)"}, ...s.characters.map(c => ({id: c.id, label: c.name}))], p.link || "")}</select></label>` : ""}
          <label>Chuyển động<select data-spf="motion">${opts([{id: "", label: "Đứng yên"}, ...(L.prop_motions || [])], p.motion || "")}</select></label>
          ${p.table && p.items.length < 6 ? `<label>Đặt lên bàn<select data-spf="put"><option value="">— chọn đồ —</option>${opts(onTable, "")}</select></label>` : ""}</div></div>
      <div class="btns">
        <button class="ai-btn" data-ai="sprop|${p.i}" title="${AIN()} vẽ lại món này cho riêng shot này — món khác giữ nguyên">✨ Tạo lại</button>
        <button data-dupsp="${p.i}" title="Thêm nhanh 1 món y hệt đặt cạnh">＋1</button>
        <button class="ghost" data-unsp="${p.i}" title="Bỏ khỏi bối cảnh">✕ Bỏ</button></div></div>`).join("");
  const spGroups = [["table", "Bàn"], ["item", "Đồ vật (đặt bàn hoặc sàn)"], ["floor", "Đồ lớn đặt sàn"], ["ai", "AI đã vẽ"]];
  const spSel = `<select id="dSpWhat">${spGroups.map(([g, t]) => {
      const it = (L.scene_props || []).filter(p => p.group === g);
      return it.length ? `<optgroup label="${t}">${opts(it, "")}</optgroup>` : "";
    }).join("")}</select>`;
  const sceneAdd = `<div class="rsec-add">${spSel}
      <button id="dSpGo" title="Thêm vào bối cảnh. Đồ nhỏ (chai, ấm, bát...) tự đặt lên bàn nếu cảnh có bàn">+ Thêm</button>
      <button class="ai-btn" data-ai="addsprop|" title="Mô tả đồ vật cần có trong bối cảnh, ${AIN()} vẽ rồi tự đặt vào cảnh">✨ ${AIN()} vẽ đồ trong cảnh</button></div>`;
  const propSec = sec(3, "Đạo cụ", `<div class="rsub">Cầm tay</div>` + (!s.characters.length ? none("Đạo cụ cầm tay cần có nhân vật — thêm nhân vật trước.")
      : propRows || none("Chưa ai cầm đạo cụ.")) + heldAdd
    + `<div class="rsub">Đặt trong bối cảnh</div>` + (spRows || none("Bối cảnh chưa có đồ vật nào (bàn, chum, bát hương…).")) + sceneAdd);
  const sndBox = soundBox(s);
  box.innerHTML = `<div class="dcol left">
      ${player}
      <h3>Shot ${s.id} <span class="badge ${s.state}">${STATE_VI[s.state]}</span></h3>
      <div class="lines-box" id="dLines">
        <div class="lh"><b>Lời đọc</b><span class="muted small">Sửa câu hoặc người đọc; phụ đề theo lời mới. Tích “Ẩn phụ đề”: vẫn đọc tiếng nhưng không hiện chữ.</span></div>
        <div id="dLineList"></div>
        <div class="row">
          <button class="ghost" id="dLineAdd">+ Thêm câu</button>
          <button id="dRevoice" ${busy ? "disabled" : ""} title="Lưu lời (nếu có sửa) rồi đọc lại giọng mọi câu của shot — kể cả câu không sửa — và dựng lại shot">🎙 Lồng lại tiếng</button>
        </div>
        ${lenBox(s)}
      </div>
      <div class="row">Khung hình <select id="dFraming">${opts(["wide", "medium", "close", "extreme_close"], s.framing, FRAMING_VI)}</select>
        Máy quay <select id="dCamera">${opts(Object.keys(CAMERA_VI), s.camera, CAMERA_VI)}</select>
        ${s.characters.length ? `<span title="Góc máy lấy nhân vật này làm trung tâm khung hình">Tâm khung <select id="dFocus">${opts([{id: "", label: "(tự động)"}, ...abc(s.characters).map(c => ({id: c.id, label: c.name}))], s.center || "")}</select></span>` : ""}</div>
      <div class="row">
        <button id="dApply" class="primary" ${busy ? "disabled" : ""} title="Dựng lại ngay riêng shot này">🎬 Dựng lại shot này</button>
        <span id="dSaved" class="muted small"></span>
        <button id="dAi" title="Chưa ưng bối cảnh, đạo cụ hay nhân vật? ${AIN()} tạo phương án mới cho riêng shot này">✨ Tạo lại bằng ${AIN()}…</button>
        <button id="dAiAll" title="${AIN()} tạo lại toàn bộ bối cảnh, nhân vật, đạo cụ, đồ vật của shot này, tự gắn vào cảnh rồi để hệ thống tự xếp lại vị trí cho hợp">✨ Tạo lại cả shot</button>
      </div>
      <p class="muted small autosave-note">Mọi chỉnh sửa trong shot tự lưu ngay. Sửa xong một loạt shot, bấm
        “Dựng … shot mới / đã sửa” ở thanh trên để dựng lại tất cả một thể.</p>
    </div>
    <div class="dcol right">
      <h3>Tài nguyên trong shot</h3>
      ${locSec}${charSec}${propSec}
      ${cardsBox(s)}
      ${sndBox}
    </div>`;
  if (keepVideo) $("video", box).replaceWith(keepVideo);
  $$("[data-pick]", box).forEach(b => b.onclick = () => openPicker(b.dataset.pick, b.dataset.target));
  $$("[data-posed]", box).forEach(b => b.onclick = e => { e.preventDefault(); posOpen(b.dataset.posed); });
  $$("[data-ai]", box).forEach(b => b.onclick = () => aiOpenShot(b.dataset.ai));
  $("#dAi").onclick = () => aiOpenShot();
  $("#dAiAll").onclick = () => aiOpenShot("all|");
  soundWire(s, box);
  cardsWire(s, box);
  linesWire(s, box);
  lenWire(s, box);
  // thêm / bỏ / đổi tài nguyên: lưu ngay, không dựng lại (shot thành "cần dựng lại")
  const shotCall = async (path, body) => {
    await (S.autoFlush ? S.autoFlush() : null);
    try { apply(await api(P(`/shots/${s.id}/${path}`), {...body, rerender: false})); } catch (e) { uiError(e.message); }
  };
  $$("select[data-f=interact]", box).forEach(x => x.addEventListener("change", () => {
    const w = x.closest(".ctl").querySelector(".inter-with");
    if (w) w.hidden = !x.value;
  }));
  $$("[data-unchar]", box).forEach(b => b.onclick = () => shotCall("remove-character", {target: b.dataset.unchar}));
  $$("[data-dupchar]", box).forEach(b => b.onclick = () => shotCall("duplicate-character", {target: b.dataset.dupchar}));
  $$("[data-unprop]", box).forEach(b => b.onclick = () => shotCall("edit", {characters: {[b.dataset.unprop]: {prop: ""}}}));
  if ($("#dAddCharGo", box)) $("#dAddCharGo", box).onclick = () => shotCall("add-character", {character: $("#dAddChar", box).value});
  // đồ vật trong bối cảnh: mọi thay đổi gửi cả danh sách, lưu + dựng lại ngay
  const spList = () => (s.scene_props || []).map(p => ({kind: p.kind, slot: p.slot || null, pos: p.pos || null, size: p.size || 1, rot: p.rot || 0, motion: p.motion || "", layer: p.layer || 0,
                                                         link: p.link || "", off: p.off || null, items: p.items.map(x => x.kind)}));
  const spSave = list => shotCall("edit", {scene_props: list});
  $$("[data-unsp]", box).forEach(b => b.onclick = () => spSave(spList().filter((_, i) => i !== +b.dataset.unsp)));
  $$("[data-dupsp]", box).forEach(b => b.onclick = () => {   // ＋1: bản sao đặt lệch sang bên cạnh
    const l = spList(), i = +b.dataset.dupsp, c = structuredClone(l[i]);
    if (c.pos) c.pos[0] = c.pos[0] <= 0.82 ? c.pos[0] + 0.1 : c.pos[0] - 0.1;
    else c.slot = null;
    l.splice(i + 1, 0, c);
    spSave(l);
  });
  $$("[data-unitem]", box).forEach(b => b.onclick = () => {
    const [i, j] = b.dataset.unitem.split("|").map(Number), l = spList();
    l[i].items.splice(j, 1);
    spSave(l);
  });
  $$(".res[data-sp] input[data-spf=rot]", box).forEach(x => x.onchange = e => {
    e.stopPropagation();
    const l = spList();
    l[+x.closest(".res").dataset.sp].rot = +x.value;
    spSave(l);
  });
  $$(".res[data-sp] select", box).forEach(x => x.onchange = () => {
    const l = spList(), p = l[+x.closest(".res").dataset.sp];
    if (x.dataset.spf === "slot") p.slot = x.value || null;
    else if (x.dataset.spf === "size") p.size = +x.value;
    else if (x.dataset.spf === "motion") p.motion = x.value;
    else if (x.dataset.spf === "link") { p.link = x.value; p.off = null; }   // gắn mới: đặt cạnh người, kéo chỉnh sau
    else if (x.value) p.items.push(x.value);
    else return;
    spSave(l);
  });
  if ($("#dSpGo", box)) $("#dSpGo", box).onclick = () => {
    const kind = $("#dSpWhat", box).value, l = spList();
    const g = (L.scene_props || []).find(p => p.id === kind)?.group;
    const t = g === "item" ? l.find((p, i) => s.scene_props[i].table && p.items.length < 6) : null;
    if (t) t.items.push(kind); else l.push({kind, items: [], slot: null});
    spSave(l);
  };
  if ($("#dPropGo", box)) {
    $("#dPropWho", box).value = (s.characters.find(c => !c.prop) || s.characters[0]).id;
    $("#dPropGo", box).onclick = () => shotCall("edit", {characters: {[$("#dPropWho", box).value]: {prop: $("#dPropWhat", box).value}}});
    $("#dPropAi", box).onclick = () => aiOpenShot(`prop|${$("#dPropWho", box).value}`);
  }
  // ---- tự lưu: khung hình, máy quay, động tác/biểu cảm/hướng/vị trí, đồ cầm, âm thanh, thẻ, lời đọc
  const soft = () => {
    const characters = {};
    $$(".res[data-cid]", box).forEach(r => {
      const ch = {};
      $$("select", r).forEach(x => ch[x.dataset.f] = x.value);
      characters[r.dataset.cid] = ch;
    });
    $$(".res[data-pcid] select[data-f=prop]", box).forEach(x => (characters[x.closest(".res").dataset.pcid] ||= {}).prop = x.value);
    $$(".res[data-pcid] select[data-f=prop_size]", box).forEach(x => (characters[x.closest(".res").dataset.pcid] ||= {}).prop_size = +x.value);
    $$(".res[data-pcid] input[data-f=prop_rot]", box).forEach(x => (characters[x.closest(".res").dataset.pcid] ||= {}).prop_rot = +x.value);
    return {framing: $("#dFraming", box).value, camera: $("#dCamera", box).value, characters,
            ...($("#dFocus", box) ? {center: $("#dFocus", box).value} : {}),
            ...soundValues(box), ...cardsValues(box), ...linesValues(box), ...lenValues(box)};
  };
  let saved = JSON.stringify(soft());
  const sid = s.id, proj = S.proj, mark = t => { const m = $("#dSaved", box); if (m && S.sel === sid) m.textContent = t; };
  const save = async () => {
    clearTimeout(S.autoT); S.autoT = null; S.autoFlush = null;
    const b = soft(), j = JSON.stringify(b);   // đọc giao diện ngay (trước khi panel có thể bị vẽ lại)
    if (j === saved) return;
    saved = j;
    mark("Đang lưu…");
    try {
      const d = await api("/api/projects/" + enc(proj) + `/shots/${sid}/edit`, {...b, rerender: false});
      if (S.proj !== proj) return;
      if (b.lines) box._linesOrig = JSON.stringify(box._lines);
      if (S.sel === sid) saved = JSON.stringify(soft());
      applyQuiet(d);
      mark("✓ Đã lưu — chờ dựng lại");
    } catch (e) { saved = null; mark(""); uiError(e.message); }
  };
  const kick = () => { clearTimeout(S.autoT); S.autoFlush = save; S.autoT = setTimeout(save, 400); };
  box.onchange = kick;
  box._kick = kick;   // bắt ở pha capture: nút xoá câu / ẩn thẻ vẽ lại danh sách ngay khi bấm
  if (!box._autoWired) {
    box._autoWired = true;
    box.addEventListener("click", e => { if (box._kick && e.target.closest("#dLines button, #dCards button, #dSfx button")) box._kick(); }, true);
  }
  $("#dApply").onclick = async () => {
    await (S.autoFlush ? S.autoFlush() : null);
    render({shots: [s.id], force: true});
  };
  $("#dRevoice").onclick = async () => {
    if (S.settings && !S.settings.tts?.enabled) { uiError("Lồng tiếng đang tắt — bật ở tab Lồng tiếng trước."); return; }
    if (!box._lines.some(l => l.text.trim())) { uiError("Shot chưa có câu nào để lồng tiếng."); return; }
    try { apply(await api(P(`/shots/${s.id}/edit`), {...linesValues(box), revoice: true})); startPoll(); }
    catch (e) { uiError(e.message); }
  };
}

// ------------------------------------------------------------------ lời đọc của shot (sửa câu / người đọc, lồng lại tiếng)
function linesWire(s, box) {
  const list = $("#dLineList", box);
  box._lines = (s.lines || []).map(l => ({...l}));
  box._linesOrig = JSON.stringify(box._lines);
  const who = [{id: "narrator", name: "Người kể"}, ...abc(s.characters).map(c => ({id: c.id, name: c.name}))];
  const nameOf = id => who.find(w => w.id === id)?.name || S.data.characters.find(c => c.id === id.split("@")[0])?.name || id;
  const draw = () => {
    list.innerHTML = box._lines.map((l, i) => {
      const opts_ = [...who, ...(who.some(w => w.id === l.speaker) ? [] : [{id: l.speaker, name: nameOf(l.speaker)}])];
      return `<div class="line-row" data-i="${i}">
        <select data-f="speaker">${opts_.map(w => `<option value="${esc(w.id)}" ${w.id === l.speaker ? "selected" : ""}>${esc(w.name)}</option>`).join("")}</select>
        <label class="hs" title="Câu này vẫn được đọc nhưng không hiện phụ đề trên hình"><input type="checkbox" data-f="hide_sub" ${l.hide_sub ? "checked" : ""}> Ẩn phụ đề</label>
        <textarea data-f="text" rows="${Math.min(5, Math.max(2, Math.ceil(l.text.length / 70)))}" placeholder="Câu đọc…">${esc(l.text)}</textarea>
        <button class="ghost x" data-del="${i}" title="Bỏ câu này">✕</button></div>`;
    }).join("") || `<div class="muted small">(không lời) — bấm “+ Thêm câu” để thêm lời đọc cho shot này.</div>`;
    list.querySelectorAll(".line-row").forEach(r => r.querySelectorAll("[data-f]").forEach(x =>
      x.oninput = x.onchange = () => { box._lines[+r.dataset.i][x.dataset.f] = x.type === "checkbox" ? x.checked : x.value; }));
    list.querySelectorAll("[data-del]").forEach(b => b.onclick = () => { box._lines.splice(+b.dataset.del, 1); draw(); });
  };
  draw();
  $("#dLineAdd", box).onclick = () => {
    const last = box._lines[box._lines.length - 1];
    box._lines.push({speaker: last?.speaker || "narrator", text: ""});
    draw();
    list.querySelector(".line-row:last-child textarea")?.focus();
  };
}
function linesValues(box) {
  if (!box._lines || JSON.stringify(box._lines) === box._linesOrig) return {};
  return {lines: box._lines.map(l => ({speaker: l.speaker, text: l.text.trim(), hide_sub: !!l.hide_sub})).filter(l => l.text)};
}
// độ dài shot: tự động (ít nhất 2.5 giây) / vừa khít lời đọc / tự đặt số giây
function lenBox(s) {
  const L = s.length || {mode: "auto"}, sec = L.sec || (L.rendered ? Math.round(L.rendered * 10) / 10 : 3);
  const info = [L.rendered ? `bản dựng dài ${L.rendered.toFixed(1)} giây` : "", L.voice_end ? `lời đọc hết ở giây ${L.voice_end.toFixed(1)}` : ""]
    .filter(Boolean).join(" · ");
  return `<div class="row len-row">Độ dài shot
      <select id="dLenMode" title="Tự động: theo lời đọc nhưng ít nhất 2.5 giây. Vừa khít lời đọc: hết câu cuối là sang shot sau (shot không lời vẫn 2.5 giây). Tự đặt: đúng số giây bạn nhập">
        ${opts([{id: "auto", label: "Tự động (ít nhất 2.5 giây)"}, {id: "voice", label: "Vừa khít lời đọc"}, {id: "manual", label: "Tự đặt"}], L.mode)}</select>
      <span id="dLenSecBox" ${L.mode === "manual" ? "" : "hidden"}><input type="number" id="dLenSec" min="0.5" max="60" step="0.1" value="${sec}"> giây</span>
      <span class="muted small" id="dLenInfo">${esc(info)}</span></div>`;
}
function lenWire(s, box) {
  const m = $("#dLenMode", box);
  if (!m) return;
  const warn = () => {
    const L = s.length || {}, sec = +$("#dLenSec", box).value;
    const cut = m.value === "manual" && L.voice_end && sec < L.voice_end + 0.1;
    $("#dLenInfo", box).classList.toggle("warn", !!cut);
    $("#dLenInfo", box).textContent = [L.rendered ? `bản dựng dài ${L.rendered.toFixed(1)} giây` : "",
      L.voice_end ? `lời đọc hết ở giây ${L.voice_end.toFixed(1)}` : "", cut ? "⚠ ngắn hơn lời đọc — tiếng sẽ bị cắt" : ""].filter(Boolean).join(" · ");
  };
  m.addEventListener("change", () => { $("#dLenSecBox", box).hidden = m.value !== "manual"; warn(); });
  $("#dLenSec", box).addEventListener("input", warn);
  warn();
}
function lenValues(box) {
  const m = $("#dLenMode", box);
  return m ? {length: {mode: m.value, sec: +$("#dLenSec", box).value}} : {};
}

// ------------------------------------------------------------------ thẻ trên shot (tiêu đề cảnh / địa điểm / tên nhân vật)
const CARD_VI = {chapter_card: "Tiêu đề cảnh", location_card: "Địa điểm", nametag: "Tên nhân vật"};
function cardsBox(s) {
  return `<div class="res cards" id="dCards"><div class="info">
      <div class="k">Thẻ trên shot</div>
      <div class="sub">Thẻ “tự động” do máy đặt; sửa chữ hoặc ẩn thì máy giữ theo ý bạn. Tự lưu khi sửa.</div>
      <div id="dCardList"></div>
      <div class="ctl">
        <button class="ghost" data-addcard="chapter_card">+ Tiêu đề cảnh</button>
        ${s.location.kind === "location" ? `<button class="ghost" data-addcard="location_card">+ Địa điểm</button>` : ""}
        ${s.characters.length ? `<button class="ghost" data-addcard="nametag">+ Tên nhân vật</button>` : ""}
        <button class="ghost" id="dCardReset" title="Bỏ mọi chỉnh tay của thẻ trong shot này, để máy tự đặt lại">↺ Để máy tự đặt</button>
      </div>
    </div></div>`;
}
function cardsWire(s, box) {
  const list = $("#dCardList", box);
  if (!list) return;
  box._cards = (s.cards || []).map(c => ({...c, _orig: JSON.stringify([c.title, c.subtitle, c.character_id, c.heading ?? null, c.style || ""])}));
  box._cardsReset = false;
  const charOpts = cur => abc(s.characters).map(c => `<option value="${esc(c.id)}" ${c.id === cur ? "selected" : ""}>${esc(c.name)}</option>`).join("");
  const draw = () => {
    const dis = c => c.off ? "disabled" : "";
    list.innerHTML = box._cards.map((c, i) => c.kind === "chapter_card" ? `<div class="card-row chap ${c.off ? "off" : ""}" data-i="${i}">
        <div class="chap-head"><span class="kind">${CARD_VI[c.kind]}</span>
          <select data-f="style" ${dis(c)}><option value="">Khung vàng giữa hình</option>
            <option value="text_on_black" ${c.style === "text_on_black" ? "selected" : ""}>Chữ trắng trên nền đen (kết tập, mốc thời gian)</option></select>
          <button class="ghost" data-toggle="${i}" title="${c.off ? "Hiện lại thẻ này" : "Ẩn thẻ này"}">${c.off ? "👁 Hiện" : "🚫 Ẩn"}</button></div>
        <label>Dòng lớn <input data-f="heading" value="${esc(c.heading ?? S.data.title ?? "")}" placeholder="(trống = không có dòng lớn)" ${dis(c)}></label>
        <label>Tiêu đề <textarea data-f="title" rows="${Math.min(4, Math.max(1, (c.title || "").split("\n").length))}" placeholder="Mỗi dòng một dải chữ" ${dis(c)}>${esc(c.title || "")}</textarea></label>
        <label>Dòng phụ <input data-f="subtitle" value="${esc(c.subtitle || "")}" placeholder="(tuỳ chọn)" ${dis(c)}></label>
      </div>` : `<div class="card-row ${c.off ? "off" : ""}" data-i="${i}">
        <span class="kind">${CARD_VI[c.kind] || c.kind}${c.auto ? ' <i class="auto">tự động</i>' : ""}</span>
        ${c.kind === "nametag" ? `<select data-f="character_id">${charOpts(c.character_id)}</select>` : ""}
        <input data-f="title" value="${esc(c.title || "")}" placeholder="${c.kind === "nametag" ? "Tên hiện trên thẻ" : "Dòng chính"}" ${c.off ? "disabled" : ""}>
        <input data-f="subtitle" value="${esc(c.subtitle || "")}" placeholder="${c.kind === "nametag" ? "Danh xưng (vd Chúa Trịnh)" : "Dòng phụ (tuỳ chọn)"}" ${c.off ? "disabled" : ""}>
        <button class="ghost" data-toggle="${i}" title="${c.off ? "Hiện lại thẻ này" : "Ẩn thẻ này (máy không tự đặt lại)"}">${c.off ? "👁 Hiện" : "🚫 Ẩn"}</button>
      </div>`).join("") || `<span class="muted">Shot này không có thẻ.</span>`;
    list.querySelectorAll(".card-row").forEach(r => {
      const c = box._cards[+r.dataset.i];
      r.querySelectorAll("[data-f]").forEach(x => x.oninput = x.onchange = () => {
        c[x.dataset.f] = x.value;
        if (x.dataset.f === "character_id") {   // đổi người: tên + danh xưng theo người mới (sửa tiếp được)
          const k = s.characters.find(k => k.id === x.value);
          c.title = k?.name || "";
          c.subtitle = k?.role || "";
          const t = r.querySelector('[data-f="title"]'), u = r.querySelector('[data-f="subtitle"]');
          if (t) t.value = c.title;
          if (u) u.value = c.subtitle;
        }
      });
    });
    list.querySelectorAll("[data-toggle]").forEach(b => b.onclick = () => {
      const c = box._cards[+b.dataset.toggle];
      if (c._new) box._cards.splice(+b.dataset.toggle, 1); else c.off = !c.off;
      draw();
    });
  };
  draw();
  box.querySelectorAll("[data-addcard]").forEach(b => b.onclick = () => {
    const kind = b.dataset.addcard;
    const c0 = s.characters[0];
    box._cards.push({kind, _new: true, auto: false, off: false,
      title: kind === "location_card" ? (s.location.name || s.location.label) : kind === "nametag" ? (c0?.name || "") : "",
      subtitle: kind === "nametag" ? (c0?.role || "") : "", character_id: kind === "nametag" ? c0?.id : null,
      ...(kind === "chapter_card" ? {heading: S.data.title || "", style: ""} : {})});
    draw();
  });
  $("#dCardReset", box).onclick = () => {
    box._cardsReset = true;
    box._cards = box._cards.filter(c => c.auto || c.kind === "chapter_card").map(c => ({...c, off: false}));
    draw();
    list.insertAdjacentHTML("beforeend", `<div class="muted small">Đã lưu: máy đặt lại thẻ tự động, shot chờ dựng lại.</div>`);
  };
}
function cardsValues(box) {
  if (!box._cards) return {};
  if (box._cardsReset) return {cards_reset: true};
  return {cards: box._cards.map(c => {
    const changed = JSON.stringify([c.title, c.subtitle, c.character_id, c.heading ?? null, c.style || ""]) !== c._orig;
    return {kind: c.kind, title: c.title, subtitle: c.subtitle, character_id: c.character_id, off: c.off,
            heading: c.heading ?? null, style: c.style || "",
            auto: c.auto && !changed && !c._new};
  })};
}

// ------------------------------------------------------------------ âm thanh của shot
const sndLabel = (list, id) => (S.snd?.[list] || []).find(x => x.id === id)?.label || id;
let sndAudio = null;
function sndPlay(path) {   // nghe thử 1 tệp trong assets/sfx hoặc assets/music; bấm lại thì dừng
  if (sndAudio) { const same = sndAudio.dataset.p === path; sndAudio.pause(); sndAudio = null; sndMark(); if (same) return; }
  sndAudio = new Audio(path); sndAudio.dataset.p = path;
  sndAudio.onended = () => { sndAudio = null; sndMark(); };
  sndAudio.play().catch(() => {});
  sndMark();
}
function sndMark() {   // nút ▶ của tệp đang phát đổi thành ⏹
  const p = sndAudio?.dataset.p;
  document.querySelectorAll("[data-play]").forEach(b => {
    const on = !!p && b.dataset.play === p;
    b.classList.toggle("playing", on);
    b.textContent = on ? "⏹" : "▶";
  });
}
function sndGrouped(list, cur) {   // <optgroup> theo chủ đề (lịch sử, hiện đại, học đường...)
  const th = S.snd?.themes || {}, g = {};
  for (const x of list) (g[x.theme || "lich_su"] ||= []).push(x);
  return Object.keys(th).filter(k => g[k]).concat(Object.keys(g).filter(k => !(k in th))).map(k =>
    `<optgroup label="${esc(th[k] || k)}">${g[k].map(x => `<option value="${esc(x.id)}" ${cur === x.id ? "selected" : ""}>${esc(x.label)}${x.ai ? " (AI)" : ""}</option>`).join("")}</optgroup>`).join("");
}
function soundBox(s) {
  if (!S.snd || !S.snd.sfx?.length) return "";
  const amb = S.snd.ambience, moods = S.snd.moods || {};
  const autoAmb = s.ambience_now && s.ambience == null ? ` (đang: ${esc(sndLabel("ambience", s.ambience_now))})` : "";
  const track = id => { const t = S.data.audio?.music?.[id]; return t ? (S.snd.tracks.find(x => x.id === t)?.label || t) : ""; };
  return `<div class="res snd" id="dSnd"><div class="info">
      <div class="k">Âm thanh</div>
      <div class="sfx-list" id="dSfx"></div>
      <div class="ctl">
        <label>Thêm hiệu ứng<select id="dSfxAdd"><option value="">— chọn —</option>${sndGrouped(S.snd.sfx, "")}</select></label>
        <label>lúc (giây)<input id="dSfxAt" type="number" min="0" step="0.1" placeholder="tự" style="width:64px"></label>
        <button id="dSfxPlay" class="ghost" title="Nghe thử hiệu ứng đang chọn">▶</button>
      </div>
      <div class="ctl">
        <label>Tiếng nền<select id="dAmb">
          <option value="" ${s.ambience == null ? "selected" : ""}>Theo bối cảnh${autoAmb}</option>
          <option value="none" ${s.ambience === "none" ? "selected" : ""}>(không có)</option>
          ${sndGrouped(amb, s.ambience)}
        </select></label>
        <button id="dAmbPlay" class="ghost" title="Nghe thử tiếng nền">▶</button>
        <label>Nhạc nền<select id="dMood">
          <option value="" ${!s.music_mood ? "selected" : ""}>Giữ như shot trước</option>
          <option value="none" ${s.music_mood === "none" ? "selected" : ""}>Tắt nhạc từ shot này</option>
          ${abc(Object.entries(moods), e => e[1]).map(([k, v]) => `<option value="${esc(k)}" ${s.music_mood === k ? "selected" : ""}>${esc(v)}${track(k) ? " — " + esc(track(k)) : ""}</option>`).join("")}
        </select></label>
      </div>
      <div class="ctl vol-row">
        <label>Âm lượng tiếng nền<span class="vr"><input type="range" id="dAmbVol" min="0" max="200" step="5" value="${Math.round((s.amb_vol ?? 1) * 100)}">
          <span class="vv" id="dAmbVolV">${Math.round((s.amb_vol ?? 1) * 100)}%</span></span></label>
        <label>Âm lượng hiệu ứng<span class="vr"><input type="range" id="dSfxVol" min="0" max="200" step="5" value="${Math.round((s.sfx_vol ?? 1) * 100)}">
          <span class="vv" id="dSfxVolV">${Math.round((s.sfx_vol ?? 1) * 100)}%</span></span></label>
      </div>
      <div class="ctl snd-ai-row"><span class="muted">Kho chưa có âm hợp?</span>
        <button class="ai-btn" data-sndai="sfx" title="Mô tả tiếng động cần có, ${AIN()} soạn rồi app tổng hợp, lưu vào kho và thêm vào shot này">✨ ${AIN()} tạo hiệu ứng</button>
        <button class="ai-btn" data-sndai="ambience" title="${AIN()} tạo tiếng nền mới, lưu vào kho và đặt cho shot này">✨ Tạo tiếng nền</button>
        <button class="ai-btn" data-sndai="music" title="${AIN()} tạo bản nhạc mới, lưu vào kho và đặt làm nhạc nền từ shot này">✨ Tạo nhạc nền</button></div>
      <div class="sub">Âm lượng riêng shot này, nhân với mức chung ở tab Cài đặt (100% = như mức chung, 0% = tắt).</div>
      <div class="sub">Nhạc nền chỉ có trong phim xuất cuối (tự nhỏ lại khi có lời). Bản nhạc cho từng tâm trạng và tiếng nền cho từng bối cảnh của dự án (tập) này chỉnh ở nút “🎵 Âm thanh dự án”.</div>
    </div></div>`;
}
function soundWire(s, box) {
  const list = $("#dSfx", box);
  if (!list) return;
  box._sfx = [...s.sfx];
  const redraw = () => {
    list.innerHTML = box._sfx.map((x, i) => `<span class="chip">🔊 ${esc(sndLabel("sfx", x.split("@")[0]))}${x.includes("@") ? " @" + esc(x.split("@")[1]) + "s" : ""}
      <button class="x" data-del="${i}" title="Bỏ">×</button></span>`).join("")
      || `<span class="muted">(chưa có — tiếng vung kiếm, bước chân… máy tự thêm theo động tác)</span>`;
    list.querySelectorAll("[data-del]").forEach(b => b.onclick = () => { box._sfx.splice(+b.dataset.del, 1); redraw(); });
  };
  redraw();
  $("#dSfxAdd", box).onchange = e => {
    const v = e.target.value; if (!v) return;
    const at = $("#dSfxAt", box).value;
    box._sfx.push(at !== "" ? `${v}@${(+at).toFixed(1)}` : v);
    e.target.value = ""; redraw();
  };
  $("#dSfxPlay", box).onclick = () => {
    const id = $("#dSfxAdd", box).value || box._sfx[box._sfx.length - 1]?.split("@")[0];
    const it = S.snd.sfx.find(x => x.id === id); if (it) sndPlay(`/assets/sfx/${it.file}`);
  };
  for (const [r, v] of [["#dAmbVol", "#dAmbVolV"], ["#dSfxVol", "#dSfxVolV"]])
    $(r, box).oninput = () => $(v, box).textContent = $(r, box).value + "%";
  $$("[data-sndai]", box).forEach(b => b.onclick = async () => {
    await (S.autoFlush ? S.autoFlush() : null);   // lưu chỉnh sửa đang dở trước khi AI gắn âm mới vào shot
    const kind = b.dataset.sndai, loc = s.location || {}, where = loc.label || loc.name || "";
    const ctx = s.text ? `: ${s.text.slice(0, 300)}` : "";
    const desc = kind === "sfx" ? `(Tả tiếng động cần có) — trong cảnh${ctx}`
      : kind === "ambience" ? `Tiếng nền cho bối cảnh ${where}${loc.desc ? ` (${loc.desc})` : ""}`
      : `Nhạc nền cho đoạn phim${ctx}`;
    sndAiOpen({kind, desc, mood: kind === "music" && s.music_mood && s.music_mood !== "none" ? s.music_mood : "", shot: s.id});
  });
  $("#dAmbPlay", box).onclick = () => {
    const id = $("#dAmb", box).value || s.ambience_now;
    const it = S.snd.ambience.find(x => x.id === id); if (it) sndPlay(`/assets/sfx/${it.file}`);
  };
}
function soundValues(box) {
  if (!$("#dSfx", box)) return {};
  return {sfx: box._sfx || [], ambience: $("#dAmb", box).value, music_mood: $("#dMood", box).value,
          amb_vol: +$("#dAmbVol", box).value / 100, sfx_vol: +$("#dSfxVol", box).value / 100};
}

// ------------------------------------------------------------------ âm thanh chung của dự án (mọi tập / phần dùng chung)
function sndProjOpen() {
  if (!S.data || !S.snd) return;
  const a = S.data.audio || {}, moods = S.snd.moods || {};
  const used = new Set(S.data.shots.map(x => x.music_mood).filter(m => m && m !== "none"));
  const musicRows = abc(Object.entries(moods), e => e[1]).map(([k, v]) => `<div>${esc(v)}${used.has(k) ? "" : ' <span class="muted">(chưa dùng)</span>'}</div>
      <select data-mood="${esc(k)}"><option value="">Tự chọn</option>
        ${S.snd.tracks.filter(t => t.mood === k).map(t => `<option value="${esc(t.id)}" ${a.music?.[k] === t.id ? "selected" : ""}>${esc(t.label)}${t.source === "synth" ? "" : t.source === "ai" ? " (AI)" : " (CC0)"}</option>`).join("")}
      </select><button class="ghost" data-play-mood="${esc(k)}">▶</button>`).join("");
  const ambRows = abc(S.data.locations).map(l => `<div>${esc(l.name)}</div>
      <select data-loc="${esc(l.id)}"><option value="">Tự chọn theo tên cảnh</option>
        <option value="none" ${a.ambience?.[l.id] === "none" ? "selected" : ""}>(không có)</option>
        ${S.snd.ambience.map(x => `<option value="${esc(x.id)}" ${a.ambience?.[l.id] === x.id ? "selected" : ""}>${esc(x.label)}</option>`).join("")}
      </select><button class="ghost" data-play-loc="${esc(l.id)}">▶</button>`).join("");
  const others = (S.projects || []).map(p => p.name || p).filter(n => n && n !== S.proj);
  $("#sndBody").innerHTML = `
    <p class="muted">Chọn bản nhạc cho từng tâm trạng và tiếng nền cho từng bối cảnh của dự án (tập) này. Âm thanh mỗi tập tự do;
      muốn dùng lại lựa chọn của tập khác thì chép sang.</p>
    <div class="row">Chép từ dự án <select id="sndFrom"><option value="">— chọn —</option>${abc(others).map(n => `<option>${esc(n)}</option>`).join("")}</select>
      <button id="sndCopy">Chép nhạc + tiếng nền</button></div>
    <h4>Nhạc nền theo tâm trạng</h4><div class="snd-grid">${musicRows}</div>
    <h4>Tiếng nền theo bối cảnh</h4><div class="snd-grid">${ambRows || '<span class="muted">Chưa có bối cảnh.</span>'}</div>`;
  const box = $("#sndBox");
  box.querySelectorAll("[data-play-mood]").forEach(b => b.onclick = () => {
    const sel = box.querySelector(`[data-mood="${b.dataset.playMood}"]`);
    const id = sel.value || a.music?.[b.dataset.playMood] || sel.options[1]?.value;
    const t = S.snd.tracks.find(x => x.id === id); if (t) sndPlay(`/assets/music/${t.file}`);
  });
  box.querySelectorAll("[data-play-loc]").forEach(b => b.onclick = () => {
    const id = box.querySelector(`[data-loc="${b.dataset.playLoc}"]`).value || a.ambience?.[b.dataset.playLoc];
    const t = S.snd.ambience.find(x => x.id === id); if (t) sndPlay(`/assets/sfx/${t.file}`);
  });
  $("#sndCopy").onclick = async () => {
    const from = $("#sndFrom").value; if (!from) return;
    try { apply(await api(P("/audio"), {from})); startPoll(); sndProjOpen(); } catch (e) { uiError(e.message); }
  };
  box.hidden = false;
}
async function sndProjSave() {
  const box = $("#sndBox"), music = {}, ambience = {};
  box.querySelectorAll("[data-mood]").forEach(x => music[x.dataset.mood] = x.value);
  box.querySelectorAll("[data-loc]").forEach(x => ambience[x.dataset.loc] = x.value);
  try { apply(await api(P("/audio"), {music, ambience})); startPoll(); box.hidden = true; if (sndAudio) sndPlay(sndAudio.dataset.p); }
  catch (e) { uiError(e.message); }
}

// ------------------------------------------------------------------ bộ phim nhiều tập (dùng chung nhân vật + tài nguyên)
function projOptions(ps) {
  if (!ps.length) return `<option value="">(chưa có dự án)</option>`;
  const groups = {}, singles = [];
  ps.forEach(p => p.series ? (groups[p.series] ||= []).push(p) : singles.push(p));
  const one = p => `<option value="${esc(p.name)}">${p.series ? `Tập ${p.episode || "?"} · ` : ""}${esc(p.name)}</option>`;
  return abc(Object.entries(groups), e => e[0]).map(([s, eps]) => `<optgroup label="📚 ${esc(s)}">${
    eps.sort((a, b) => (a.episode || 99) - (b.episode || 99)).map(one).join("")}</optgroup>`).join("") + singles.map(one).join("");
}
function showSeriesBadge(d) {
  const b = $("#btnSeries");
  if (!b) return;
  b.hidden = !S.proj;
  b.textContent = d?.series ? `📚 Tập ${d.series.episode}/${d.series.episodes.length}` : "📚 Bộ phim";
  b.title = d?.series ? `Bộ phim “${d.series.name}”: ${d.series.characters} nhân vật, ${d.series.locations} bối cảnh dùng chung cho mọi tập`
                      : "Dự án này chưa thuộc bộ phim nhiều tập";
}
$("#btnEpisode").onclick = async () => {
  if (!S.proj) return;
  const ser = S.data?.series;
  const ok = await uiConfirm({title: "Tạo tập mới?", icon: "info", ok: "Tạo tập mới",
    message: ser ? `Tạo tập ${ser.episodes.length + 1} của bộ phim “${ser.name}”. Tập mới dùng chung nhân vật (ngoại hình, giọng) và bối cảnh với các tập trước; âm thanh mỗi tập tự chọn.`
                 : `“${S.proj}” sẽ thành Tập 1 của bộ phim cùng tên, và tạo Tập 2. Các tập dùng chung nhân vật (ngoại hình, giọng) và bối cảnh; âm thanh mỗi tập tự chọn.`});
  if (!ok) return;
  try {
    const r = await api(P("/episode"), {});
    await loadProjects(r.name);
    showTab("script");
  } catch (e) { uiError(e.message); }
};
async function seriesOpen() {
  if (!S.proj) return;
  let o;
  try { o = await api(P("/series")); } catch (e) { return uiError(e.message); }
  const body = $("#serBody");
  if (!o.name) {
    body.innerHTML = `<p class="muted">“${esc(S.proj)}” chưa thuộc bộ phim nhiều tập. Bấm <b>+ Tập mới</b> ở thanh trên để biến dự án này thành Tập 1
      và tạo Tập 2, hoặc đưa nó vào một bộ phim có sẵn:</p>
      <div class="row"><select id="serJoinSel"><option value="">— chọn bộ phim —</option>${abc(o.all_series).map(s => `<option>${esc(s)}</option>`).join("")}</select>
        <button id="serJoin" ${o.all_series.length ? "" : "disabled"}>Đưa vào bộ phim</button></div>`;
    $("#serJoin").onclick = async () => {
      const s = $("#serJoinSel").value; if (!s) return;
      try { const r = await api(P("/series"), {action: "join", series: s}); await loadProjects(S.proj); seriesOpen(); uiAlert("Đã đưa vào bộ phim", `Đã áp nhân vật và bối cảnh chung cho dự án này${r.synced ? ` và cập nhật ${r.synced} tập khác` : ""}.`); }
      catch (e) { uiError(e.message); }
    };
  } else {
    const eps = o.episodes.map((e, i) => `<button class="ghost ep ${e === S.proj ? "on" : ""}" data-ep="${esc(e)}">Tập ${i + 1} · ${esc(e)}</button>`).join("");
    const chars = o.characters.map(c => `<div class="ser-it"><img src="${c.thumb || ""}" alt=""><div><b>${esc(c.name)}</b>
        <div class="sub">${esc(c.role || "")}</div><div class="sub">${esc(c.label || c.asset_id || "")} · 🎙 ${esc(voiceName(c.voice))}</div></div>
        <button class="x" data-forget="character|${esc(c.name)}" title="Thôi đồng bộ nhân vật này giữa các tập">×</button></div>`).join("");
    const locs = o.locations.map(l => `<div class="ser-it wide"><img src="${l.thumb || ""}" alt=""><div><b>${esc(l.name)}</b>
        <div class="sub">${esc(l.label || l.asset_id || "")}</div></div>
        <button class="x" data-forget="location|${esc(l.name)}" title="Thôi đồng bộ bối cảnh này giữa các tập">×</button></div>`).join("");
    body.innerHTML = `<p class="muted">Mọi tập của “${esc(o.name)}” dùng chung các nhân vật và bối cảnh dưới đây. Đổi ngoại hình hay giọng một nhân vật
        (chọn “mọi shot”) hoặc đổi bối cảnh ở tập nào thì các tập khác tự đổi theo. Khi chuyển thể kịch bản tập mới, ChatGPT được dặn dùng đúng tên
        nhân vật, tên cảnh đã có. Âm thanh không đồng bộ — mỗi tập tự chọn.</p>
      <div class="ser-eps">${eps}</div>
      <h4>Nhân vật chung (${o.characters.length})</h4><div class="ser-grid">${chars || '<span class="muted">Chưa có — chuyển thể kịch bản một tập trước.</span>'}</div>
      <h4>Bối cảnh chung (${o.locations.length})</h4><div class="ser-grid">${locs || '<span class="muted">Chưa có.</span>'}</div>`;
    body.querySelectorAll("[data-ep]").forEach(b => b.onclick = async () => { $("#serBox").hidden = true; $("#projSel").value = b.dataset.ep; await openProject(b.dataset.ep); });
    body.querySelectorAll("[data-forget]").forEach(b => b.onclick = async () => {
      const [kind, item] = b.dataset.forget.split("|");
      try { await api(P("/series"), {action: "forget", kind, item}); seriesOpen(); } catch (e) { uiError(e.message); }
    });
  }
  $("#serSync").hidden = !o.name;
  $("#serLeave").hidden = !o.name;
  $("#serBox").hidden = false;
}
$("#btnSeries").onclick = seriesOpen;
$("#serClose").onclick = () => { $("#serBox").hidden = true; };
$("#serSync").onclick = async () => {
  try {
    const r = await api(P("/series"), {action: "sync"});
    apply(r); seriesOpen();
    uiAlert("Đã đồng bộ", r.synced ? `Đã cập nhật ${r.synced} tập khác theo tập này. Shot nào đổi nhân vật/bối cảnh sẽ cần dựng lại.` : "Các tập đã khớp nhau, không có gì phải đổi.");
  } catch (e) { uiError(e.message); }
};
$("#serLeave").onclick = async () => {
  if (!(await uiConfirm({title: "Tách khỏi bộ phim?", icon: "warning", ok: "Tách ra",
    message: "Dự án giữ nguyên nhân vật và bối cảnh hiện tại nhưng thôi đồng bộ với các tập khác."}))) return;
  try { await api(P("/series"), {action: "leave"}); await loadProjects(S.proj); seriesOpen(); } catch (e) { uiError(e.message); }
};

// ------------------------------------------------------------------ hộp chọn tài nguyên trong kho
const KIND = {location: ["locations", "bối cảnh"], character: ["characters", "nhân vật"]};
function openPicker(kind, target) {
  const s = S.data.shots.find(x => x.id === S.sel);
  const add = kind === "character" && !target;   // thêm nhân vật mới vào shot (không thay ai)
  const cur = kind === "character" ? s.characters.find(c => c.id === target)?.asset : s.location.kind === kind ? s.location.asset : null;
  S.pick = {kind, target, choice: null, cur, add};
  const who = kind === "character" && !add ? " cho " + (s.characters.find(c => c.id === target)?.name || "") : "";
  $("#pickTitle").textContent = add ? `Thêm nhân vật vào shot ${s.id}` : `Chọn ${KIND[kind][1]}${who} — shot ${s.id}`;
  $("#pickSearch").value = "";
  $("#pickEra").value = "";
  $$("input[name=scope]").forEach(r => { r.checked = r.value === "shot"; r.disabled = add; });
  pickMode(false);
  $("#pickOk").disabled = true;
  $("#picker").hidden = false;
  drawPick();
  $("#pickSearch").focus();
}
// dùng hộp chọn cho nơi khác (tab Thumbnail): chọn xong gọi onPick(id), không thay gì trong shot.
// mark: id đang dùng trong phim -> hiện ⭐ và xếp lên đầu
function pickMode(other) {
  $$("#picker .modal-foot label").forEach(l => l.hidden = other);
  $("#pickAi").hidden = other;
  $("#pickOk").textContent = other ? "Chọn" : "Thay & dựng lại";
}
function openAssetPicker({kind, title, cur, mark, onPick}) {
  S.pick = {kind, target: null, choice: cur || null, cur: null, add: false, onPick, mark: mark || new Set()};
  $("#pickTitle").textContent = title;
  $("#pickSearch").value = "";
  $("#pickEra").value = "";
  pickMode(true);
  $("#pickOk").disabled = !cur;
  $("#picker").hidden = false;
  drawPick();
  $(`#pickGrid .item[data-id="${CSS.escape(cur || "")}"]`)?.scrollIntoView({block: "center"});
  $("#pickSearch").focus();
}
function filterItems(items, q, era) {
  q = q.trim().toLowerCase();
  return items.filter(it => (!era || !it.era || it.era === era || it.era === "chung") &&
    (!q || [it.id, it.label, ...(it.tags || []), ...(it.roles || [])].join(" ").toLowerCase().includes(q)));
}
function itemHtml(it, kind, sel, cur, mark) {
  const wide = kind !== "characters";
  const sub = kind === "characters" ? `${ERA_VI[it.era] || ""} · ${it.gender === "female" ? "nữ" : "nam"}`
            : kind === "locations" ? `${ERA_VI[it.era] || ""} · ${it.time_of_day}` : (it.tags || []).slice(0, 3).join(", ");
  return `<div class="item ${wide ? "wide" : ""} ${sel ? "sel" : ""}" data-id="${esc(it.id)}">
    ${it.ai ? `<span class="ai-tag" title="Tạo bằng AI">AI</span>` : ""}
    <div class="im" style="background-image:url('${it.thumb}${it.ai ? "?v=" + (it.v || "") : ""}')"></div>
    <div class="lb"><b>${mark?.has(it.id) ? "⭐ " : ""}${esc(it.label)}</b><span>${esc(sub)}${it.id === cur ? " · <i>đang dùng</i>" : ""}${mark?.has(it.id) ? " · <i>có trong phim</i>" : ""}</span></div></div>`;
}
function drawPick() {
  const [key] = KIND[S.pick.kind];
  let items = filterItems(S.lib[key], $("#pickSearch").value, $("#pickEra").value);
  const mark = S.pick.mark;
  if (mark?.size) items = [...items.filter(it => mark.has(it.id)), ...items.filter(it => !mark.has(it.id))];
  const g = $("#pickGrid");
  g.classList.toggle("wide-grid", key !== "characters");
  g.innerHTML = items.map(it => itemHtml(it, key, it.id === S.pick.choice, S.pick.cur, mark)).join("") || `<p class="muted">Không tìm thấy.</p>`;
  $$(".item", g).forEach(el => {
    el.onclick = () => {
      S.pick.choice = el.dataset.id;
      $("#pickOk").disabled = S.pick.choice === S.pick.cur;
      const sc = $("#pickGrid").scrollTop;
      drawPick();
      $("#pickGrid").scrollTop = sc;
    };
    el.ondblclick = () => { S.pick.choice = el.dataset.id; doReplace(); };
  });
}
$("#pickSearch").oninput = drawPick;
$("#pickEra").onchange = drawPick;
// ------------------------------------------------------------------ đặt vị trí bằng chuột
const PE = {sid: null, info: null, focus: null, seq: 0, wheelT: null};
async function posOpen(focus) {
  if (S.autoFlush) { const f = S.autoFlush; S.autoFlush = null; await f(); }
  PE.sid = S.sel; PE.focus = focus || null; PE.info = null;
  $("#posTitle").textContent = `Đặt vị trí — shot ${PE.sid}`;
  $("#posMsg").textContent = "";
  $("#posLayer").innerHTML = "";
  $("#posImg").removeAttribute("src");
  $("#posSel").innerHTML = "";
  $("#posBox").hidden = false;
  await posLoad();
}
async function posLoad() {
  const seq = ++PE.seq;
  $("#posBusy").hidden = false;
  try {
    const info = await api(P(`/shots/${enc(PE.sid)}/layout`));
    if (seq !== PE.seq) return;
    PE.info = info;
  } catch (e) { $("#posBusy").hidden = true; $("#posMsg").textContent = "⚠ " + e.message; return; }
  const img = $("#posImg");
  img.onload = () => { if (seq === PE.seq) $("#posBusy").hidden = true; };
  img.src = PE.info.img;
  $("#posMsg").textContent = PE.info.locked ? "Khung máy quay đang khoá theo vị trí bạn đặt." : "";
  posDraw();
}
function posName(it) {
  const s = S.data.shots.find(x => x.id === PE.sid);
  return it.type === "char" || it.type === "troop" ? it.name : (s?.scene_props?.[it.i]?.label || it.name);
}
function posBoxStyle(it, x, y, size) {
  const {W, H} = PE.info, k = size / (it.size || 1);
  const w = it.w * k, h = it.h * k;
  return `left:${(x - w / 2) / W * 100}%;top:${(y - h) / H * 100}%;width:${w / W * 100}%;height:${h / H * 100}%`;
}
function posDraw() {
  const lay = $("#posLayer"), items = PE.info?.items || [], {W, H} = PE.info || {};
  items.forEach(it => {   // món nằm ngoài khung: hiện sát mép để kéo vào được
    it.vx = Math.min(W - 12, Math.max(12, it.x));
    it.vy = Math.min(H, Math.max(Math.min(it.h, H) * 0.35, it.y));
    it.out = Math.abs(it.vx - it.x) > 1 || Math.abs(it.vy - it.y) > 1;
  });
  const keyOf = it => it.type === "char" ? it.id : it.type === "troop" ? `t:${it.id}:${it.k}` : "sp:" + it.i;
  if (!items.some(it => keyOf(it) === PE.focus)) {
    const first = items.find(x => x.type !== "troop") || items[0];
    PE.focus = first ? keyOf(first) : null;
  }
  lay.innerHTML = items.map((it, k) => {
    it.cur = it.size || 1;
    const tr = it.type === "troop";
    return `<div class="pos-it ${tr ? "troop" : ""} ${keyOf(it) === PE.focus ? "sel" : ""} ${it.out ? "out" : ""}" data-k="${k}" style="${posBoxStyle(it, it.vx, it.vy, it.size)}">
      <span class="lb">${tr ? it.k + 1 : esc(posName(it))}${it.out ? " (ngoài khung)" : ""}</span>
      <span class="ft"></span></div>`;
  }).join("");
  const elOf = it => lay.querySelector(`.pos-it[data-k="${items.indexOf(it)}"]`);
  // bế / cõng / ôm…: người dính theo (it.follow) đi cùng người làm — kéo ai cũng dời cả cặp (lưu ở người làm)
  const leadOf = it => (it.follow && items.find(x => x.type === "char" && x.id === it.follow)) || it;
  const groupOf = it => { const l = leadOf(it); return [l, ...items.filter(x => x !== l && x.follow === l.id)]; };
  const linkedTo = it => it.type === "char" ? items.filter(x => x.type === "prop" && x.link && groupOf(it).some(g => g.id === x.link)) : [];
  // thông tin + nút của món đang chọn nằm trên thanh tiêu đề (không che ảnh)
  const head = it => {
    const bar = $("#posSel");
    if (!it) { bar.innerHTML = ""; return; }
    if (it.type === "troop") {   // 1 người trong đội hình đám đông: chỉ kéo vị trí, cỡ tự theo độ sâu
      bar.innerHTML = `<span class="muted small">Đang chọn</span> <b>${esc(posName(it))}</b>
        <span class="muted small">người trong đám đông — kéo để đổi chỗ, cỡ tự theo độ xa gần</span>
        ${it.manual ? `<button class="ghost" data-reset title="Trả người này về chỗ máy tự xếp">↺ Về chỗ cũ</button>` : ""}`;
      const rs = $("[data-reset]", bar);
      if (rs) rs.onclick = () => posSave(it, null);
      return;
    }
    const crowd = it.crowd ? `<span class="sep"></span>
      <span class="muted small" title="Số người trong đội hình phía sau vai đám đông này">Đám đông</span>
      <button class="ghost" data-cn="-1" title="Bớt 1 người">−</button>
      <input class="crowd-n" type="number" min="0" max="60" value="${it.crowd_n}" title="Số người (0–60)">
      <button class="ghost" data-cn="1" title="Thêm 1 người">+</button>
      ${it.crowd_auto ? `<span class="muted small">tự động</span>` : `<button class="ghost" data-cauto title="Để máy tự chọn số người theo cỡ cảnh">Tự động</button>`}
      ${it.crowd_moved ? `<button class="ghost" data-cpr title="Trả mọi người trong đám đông về chỗ máy tự xếp">↺ Xếp lại đám đông</button>` : ""}` : "";
    const lead = leadOf(it), mates = groupOf(it).filter(x => x !== it);
    const host = it.type === "prop" && it.link ? items.find(x => x.type === "char" && x.id === it.link) : null;
    const glue = mates.length ? `<span class="sep"></span><span class="muted small" title="Kéo để dời cả nhóm; cỡ mỗi người chỉnh riêng">🔗 dính với ${mates.map(x => esc(posName(x))).join(", ")}</span>`
      : host ? `<span class="sep"></span><span class="muted small" title="Kéo để đặt đồ so với người này; người đi thì đồ đi theo, người to nhỏ thì đồ to nhỏ theo">🔗 gắn với ${esc(posName(host))}</span>` : "";
    bar.innerHTML = `<span class="muted small">Đang chọn</span> <b>${esc(posName(it))}</b>
      <button class="ghost" data-z="-1" title="Thu nhỏ (hoặc lăn chuột xuống)">−</button>
      <span class="pct">${Math.round(it.cur * 100)}%</span>
      <button class="ghost" data-z="1" title="Phóng to (hoặc lăn chuột lên)">+</button>
      ${it.follow ? "" : `<span class="sep"></span>
      <button class="ghost" data-ly="1" title="Đưa lên lớp trên: vẽ đè lên các món khác">▲ Lên lớp</button>
      <button class="ghost" data-ly="-1" title="Đưa xuống lớp dưới: bị các món khác che">▼ Xuống lớp</button>
      <span class="muted small" title="Lớp vẽ: số lớn hơn nằm trên">lớp ${it.layer || 0}</span>`}
      ${it.follow ? (it.manual ? `<button class="ghost" data-reset title="Trả cỡ người này về cỡ mặc định của kiểu tương tác">↺ Cỡ mặc định</button>` : "")
        : lead.manual ? `<button class="ghost" data-reset title="Bỏ vị trí đặt tay, để máy tự đặt${mates.length ? " (cả nhóm)" : " món này"}">↺ Máy tự đặt</button>` : ""}${glue}${crowd}`;
    $$("[data-cn]", bar).forEach(b => b.onclick = () => posCrowd(it, {crowd_n: Math.max(0, Math.min(60, it.crowd_n + +b.dataset.cn))}));
    const cin = $(".crowd-n", bar);
    if (cin) cin.onchange = () => { const n = parseInt(cin.value, 10); if (n >= 0) posCrowd(it, {crowd_n: Math.min(60, n)}); };
    const ca = $("[data-cauto]", bar);
    if (ca) ca.onclick = () => posCrowd(it, {crowd_n: null});
    const cpr = $("[data-cpr]", bar);
    if (cpr) cpr.onclick = () => posCrowd(it, {crowd_pos: null});
    $$("[data-z]", bar).forEach(b => b.onclick = () => zoom(it, +b.dataset.z));
    $$("[data-ly]", bar).forEach(b => b.onclick = () => posLayer(it, +b.dataset.ly));
    const rs = $("[data-reset]", bar);
    if (rs) rs.onclick = () => posSave(it.follow ? it : lead, null);
  };
  const select = it => {
    PE.focus = keyOf(it);
    $$(".pos-it", lay).forEach(e => e.classList.toggle("sel", e === elOf(it)));
    head(it);
  };
  // phóng to / thu nhỏ 1 món: vẽ khung ngay, lưu sau khi ngừng lăn 0.6 giây
  const zoom = (it, dir) => {
    const el = elOf(it);
    it.cur = Math.min(3, Math.max(0.3, it.cur * (dir > 0 ? 1.08 : 1 / 1.08)));
    el.style.cssText = posBoxStyle(it, it.vx, it.vy, it.cur);
    const pct = $("#posSel .pct");
    if (pct) pct.textContent = Math.round(it.cur * 100) + "%";
    clearTimeout(PE.wheelT);
    PE.wheelT = setTimeout(() => posSave(it, [it.vx, it.vy, it.cur]), 600);
  };
  head(items.find(x => keyOf(x) === PE.focus));
  // lăn chuột ở bất kỳ đâu trong khung: món dưới con trỏ, không thì món đang chọn
  $("#posStage").onwheel = e => {
    if (!items.length) return;
    e.preventDefault();
    const hit = e.target.closest?.(".pos-it");
    const it = hit ? items[+hit.dataset.k] : items.find(x => keyOf(x) === PE.focus);
    if (!it || it.type === "troop") return;
    select(it);
    zoom(it, e.deltaY < 0 ? 1 : -1);
  };
  $$(".pos-it", lay).forEach(el => {
    const it = items[+el.dataset.k];
    let st = null;
    el.onpointerdown = e => {
      if (e.button !== 0) return;
      select(it);
      const r = $("#posStage").getBoundingClientRect();
      st = {cx: e.clientX, cy: e.clientY, sx: PE.info.W / r.width, sy: PE.info.H / r.height, moved: false,
            grp: it.type === "char" ? [...groupOf(it), ...linkedTo(it)] : [it]};
      el.setPointerCapture(e.pointerId);
      el.classList.add("drag");
    };
    el.onpointermove = e => {
      if (!st) return;
      const dx = (e.clientX - st.cx) * st.sx, dy = (e.clientY - st.cy) * st.sy;
      if (Math.abs(dx) + Math.abs(dy) > 2) st.moved = true;
      st.grp.forEach(g => { const ge = elOf(g); if (ge) ge.style.cssText = posBoxStyle(g, g.vx + dx, g.vy + dy, g.cur); });
    };
    el.onpointerup = e => {
      if (!st) return;
      const dx = (e.clientX - st.cx) * st.sx, dy = (e.clientY - st.cy) * st.sy, moved = st.moved, lead = st.grp[0];
      st = null;
      el.classList.remove("drag");
      // cả nhóm dính nhau: lưu vị trí người làm (người dính theo tự đi cùng)
      if (moved) posSave(lead, [lead.vx + dx, Math.min(PE.info.H * 1.02, lead.vy + dy), lead.cur]);
    };
  });
}
// đổi lớp vẽ của 1 món (▲ +1 / ▼ -1) — không đổi vị trí, không khoá khung máy quay
async function posLayer(it, d) {
  const layer = Math.max(-9, Math.min(9, (it.layer || 0) + d));
  if (layer === (it.layer || 0)) return;
  const body = {rerender: false};
  if (it.type === "char") body.characters = {[it.id]: {layer}};
  else body.prop_layer = {[it.i]: layer};
  try { apply(await api(P(`/shots/${enc(PE.sid)}/edit`), body)); }
  catch (e) { $("#posMsg").textContent = "⚠ " + e.message; return; }
  await posLoad();
}
// vai đám đông: đổi số người / bỏ vị trí kéo tay của cả đám đông
async function posCrowd(it, ch) {
  try { apply(await api(P(`/shots/${enc(PE.sid)}/edit`), {characters: {[it.id]: ch}, rerender: false})); }
  catch (e) { $("#posMsg").textContent = "⚠ " + e.message; return; }
  await posLoad();
}
// vị trí trong ảnh (px) -> tỉ lệ ảnh nền; p = null: bỏ đặt tay của món này
async function posSave(it, p) {
  const {W, H, cam} = PE.info;
  const host = it.type === "prop" && it.link ? PE.info.items.find(x => x.type === "char" && x.id === it.link) : null;
  if (host) {   // đồ gắn với người: lưu vị trí so với chân người đó (đơn vị = chiều cao người), cỡ riêng
    const [hx, hy, hu] = host.ref;
    const v = p ? {off: [(p[0] - hx) / hu, (p[1] - hy) / hu], size: p[2]} : {off: null};
    try { apply(await api(P(`/shots/${enc(PE.sid)}/edit`), {prop_link: {[it.i]: v}, rerender: false})); }
    catch (e) { $("#posMsg").textContent = "⚠ " + e.message; return; }
    await posLoad();
    return;
  }
  const pos = p ? [cam[0] + p[0] / W * cam[2], cam[1] + p[1] / H * cam[3], p[2], it.base] : null;   // tỉ lệ gốc: cỡ không đổi khi kéo
  const body = {rerender: false};
  if (it.type === "troop") body.characters = {[it.id]: {crowd_pos: {[it.k]: pos ? pos.slice(0, 2) : null}}};
  else if (it.type === "char") body.characters = {[it.id]: {pos}};
  else body.prop_pos = {[it.i]: pos};
  const others = PE.info.items.some(x => x !== it && x.manual);
  body.frame = pos || others ? cam.slice(0, 3) : null;     // còn món đặt tay -> giữ khung máy quay như ảnh
  try { apply(await api(P(`/shots/${enc(PE.sid)}/edit`), body)); }
  catch (e) { $("#posMsg").textContent = "⚠ " + e.message; return; }
  await posLoad();
}
$("#posReset").onclick = async () => {
  const s = S.data.shots.find(x => x.id === PE.sid);
  if (!s) return;
  const characters = {}, prop_pos = {};
  s.characters.forEach(c => characters[c.id] = {pos: null, crowd_pos: null});
  (s.scene_props || []).forEach(p => prop_pos[p.i] = null);
  try { apply(await api(P(`/shots/${enc(PE.sid)}/edit`), {characters, prop_pos, frame: null, rerender: false})); }
  catch (e) { $("#posMsg").textContent = "⚠ " + e.message; return; }
  await posLoad();
};
$("#posAll100").onclick = async () => {   // mọi món về cỡ 100%, giữ nguyên chỗ đứng
  const s = S.data.shots.find(x => x.id === PE.sid);
  if (!s) return;
  const characters = {}, sps = s.scene_props || [];
  s.characters.forEach(c => { if (c.pos && Math.abs((c.pos[2] ?? 1) - 1) > 0.005) { const p = [...c.pos]; p[2] = 1; characters[c.id] = {pos: p}; } });
  const propsBig = sps.some(p => Math.abs((p.size ?? 1) - 1) > 0.005);
  if (!Object.keys(characters).length && !propsBig) { $("#posMsg").textContent = "Mọi thứ đã ở cỡ 100%."; return; }
  const body = {characters, rerender: false};
  if (propsBig) body.scene_props = sps.map(p => ({kind: p.kind, slot: p.slot || null, pos: p.pos ? [p.pos[0], p.pos[1], 1, ...p.pos.slice(3)] : null,
    size: 1, rot: p.rot || 0, motion: p.motion || "", layer: p.layer || 0, items: p.items.map(x => x.kind)}));
  try { apply(await api(P(`/shots/${enc(PE.sid)}/edit`), body)); }
  catch (e) { $("#posMsg").textContent = "⚠ " + e.message; return; }
  await posLoad();
};
const posClose = () => { $("#posBox").hidden = true; PE.seq++; };
$("#posDone").onclick = posClose;
$("#posClose").onclick = posClose;
$("#posBox").onclick = e => { if (e.target.id === "posBox") posClose(); };

$("#pickClose").onclick = () => $("#picker").hidden = true;
$("#picker").onclick = e => { if (e.target.id === "picker") $("#picker").hidden = true; };
document.addEventListener("keydown", e => {
  if (e.key !== "Escape" || $(".dlg-backdrop")) return;
  if (!$("#aiBox").hidden) $("#aiBox").hidden = true;
  else if (!$("#sndBox").hidden) $("#sndClose").click();
  else if (!$("#serBox").hidden) $("#serBox").hidden = true;
  else $("#picker").hidden = true;
});
$("#pickOk").onclick = doReplace;
async function doReplace() {
  const p = S.pick;
  if (!p?.choice) return;
  if (p.onPick) { $("#picker").hidden = true; p.onPick(p.choice); return; }
  const scope = $("input[name=scope]:checked").value;
  try {
    const d = p.add ? await api(P(`/shots/${S.sel}/add-character`), {asset: p.choice, rerender: false})
                    : await api(P(`/shots/${S.sel}/replace`), {kind: p.kind, asset: p.choice, target: p.target, scope, rerender: false});
    $("#picker").hidden = true;
    apply(d);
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
  box.innerHTML = abc(chars).map(c => {
    const a = S.lib.characters.find(x => x.id === c.asset_id) || {};
    return `<div class="cast" data-cid="${esc(c.id)}">
      <img src="${a.thumb || ""}" alt="">
      <div class="info"><div class="n">${(c.tags || []).includes("main") ? `<span class="main-star" title="Nhân vật chính: tạo hình được giữ khác biệt rõ với mọi nhân vật khác (tóc, mắt mày, nét riêng, đồ kèm)">★</span> ` : ""}${esc(c.name)}</div>
        <div class="sub">${esc(a.label || c.asset_id || "")} · ${c.gender === "female" ? "nữ" : "nam"} · ${count(c.id)} shot, ${lines(c.id)} câu thoại</div></div>
      <div class="vrow"><select class="voice-sel">${voiceOptions(c.voice, c.gender)}</select>
        <button class="play">▶ Nghe thử</button></div>
      ${c.asset_id ? stageStrip(c, a) : ""}</div>`;
  }).join("");
  $$(".st-add", box).forEach(b => b.onclick = () => stageAddDialog(b.closest(".cast").dataset.cid));
  $$(".stage[data-st]", box).forEach(el => {
    const cid = el.closest(".cast").dataset.cid, st = el.dataset.st;
    $(".st-from", el).onchange = e => stageCall(cid, st, {from_shot: e.target.value});
    $(".st-del", el).onclick = async () => {
      if (await uiConfirm({title: "Bỏ giai đoạn này?", icon: "warn", tone: "danger", ok: "Bỏ",
        message: "Nhân vật quay về trang phục của giai đoạn trước ở các shot này. Bộ ảnh trang phục vẫn ở Kho (xoá ở tab Kho nếu muốn)."}))
        stageCall(cid, st, {remove: true});
    };
  });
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
// ------------------------------------------------------------------ giai đoạn trang phục (cùng mặt / tóc, thay đồ)
const shotNo = sid => (S.data.shots || []).findIndex(s => s.id === sid) + 1;
function shotOptions(sel, none) {
  return (none ? `<option value="">${esc(none)}</option>` : "") + (S.data.shots || []).map((s, i) =>
    `<option value="${esc(s.id)}" ${s.id === sel ? "selected" : ""}>Shot ${i + 1}${s.text ? " — " + esc(s.text.slice(0, 48)) : ""}</option>`).join("");
}
function stageStrip(c, a) {
  const th = id => (S.lib.characters.find(x => x.id === id) || {}).thumb || "";
  const st = [...(c.stages || [])].sort((x, y) => (shotNo(x.from_shot) || 1e9) - (shotNo(y.from_shot) || 1e9));
  return `<div class="stages"><span class="st-lbl" title="Cùng một người qua nhiều thời kỳ: mặt, tóc giữ nguyên, chỉ thay trang phục. Mỗi giai đoạn áp dụng từ shot bắt đầu tới giai đoạn kế tiếp; từng shot vẫn chọn riêng được ở ô Trang phục">👘 Giai đoạn:</span>
    <span class="stage"><img src="${a.thumb || ""}" alt=""><b>Gốc</b></span>
    ${st.map(x => `<span class="stage" data-st="${esc(x.id)}"><img src="${th(x.asset_id)}" alt=""><b>${esc(x.name)}</b>
      <select class="st-from" title="Áp dụng từ shot này trở đi">${shotOptions(x.from_shot, "chỉ shot chọn riêng")}</select>
      <button class="ghost st-del" title="Bỏ giai đoạn">✕</button></span>`).join("")}
    <button class="ghost st-add">+ Giai đoạn</button></div>`;
}
async function stageCall(cid, st, body) {
  try { apply(await api(P(`/characters/${enc(cid)}/stages/${enc(st)}`), body)); renderCast(); }
  catch (e) { uiError(e.message); }
}
let COSTUMES = null;
async function stageAddDialog(cid, pre = {}) {
  const c = S.data.characters.find(x => x.id === cid);
  if (!c) return;
  try { COSTUMES = (await api("/api/costumes?gender=" + c.gender)).presets; } catch (e) { return uiError(e.message); }
  const v = await dialog({title: `Thêm giai đoạn cho ${c.name}`, icon: "edit", ok: "Vẽ trang phục",
    message: "Mặt, tóc, râu giữ nguyên — chỉ thay mũ, áo / giáp, đồ mang theo.",
    form: {
      html: `<label class="dlg-f">Tên giai đoạn<input class="f-name" placeholder="VD: Khởi binh, Lên ngôi" value="${esc(pre.name || "")}"></label>
        <label class="dlg-f">Bắt đầu từ<select class="f-from">${shotOptions(pre.from_shot || "", "chỉ dùng ở shot chọn riêng")}</select></label>
        <label class="dlg-f">Trang phục<select class="f-preset">${COSTUMES.map(p => `<option value="${esc(p.id)}" ${p.id === pre.preset ? "selected" : ""}>${esc(p.label)}</option>`).join("")}
          <option value="__ai">✨ ${AIN()} thiết kế theo mô tả…</option></select></label>
        <textarea class="f-desc" rows="3" hidden placeholder="Mô tả trang phục, VD: áo bào đỏ thêu rồng, mũ cánh chuồn, cầm hốt ngà"></textarea>`,
      init: w => {
        const sel = $(".f-preset", w), name = $(".f-name", w);
        const sync = () => {
          $(".f-desc", w).hidden = sel.value !== "__ai";
          if (!name.dataset.touched && sel.value !== "__ai") name.value = pre.name || sel.selectedOptions[0].text.split(" (")[0];
        };
        name.oninput = () => name.dataset.touched = "1";
        sel.onchange = sync;
        sync();
      },
      collect: w => {
        const ai = $(".f-preset", w).value === "__ai", desc = $(".f-desc", w).value.trim();
        if (ai && !desc) return "Hãy mô tả trang phục cho AI vẽ.";
        return {name: $(".f-name", w).value.trim(), from_shot: $(".f-from", w).value,
                preset: ai ? "" : $(".f-preset", w).value, desc: ai ? desc : ""};
      }}});
  if (v) await stageRun(cid, v);
}
async function stageRun(cid, body) {
  try {
    let j = await api(P(`/characters/${enc(cid)}/stages`), body);
    $("#castMsg").textContent = "⏳ " + (j.message || "Đang vẽ trang phục…");
    while (j.state === "running") {
      await new Promise(r => setTimeout(r, 1500));
      j = await api("/api/costumes/job");
    }
    $("#castMsg").textContent = j.state === "done" ? "✓ " + j.message : "";
    if (j.state === "error") uiError(j.message);
    S.lib = sortLib(await api("/api/library"));
    apply(await api("/api/projects/" + enc(S.proj)));
    renderCast();
    return j.state === "done";
  } catch (e) { $("#castMsg").textContent = ""; uiError(e.message); return false; }
}
$("#castSuggest").onclick = async () => {
  let items;
  const b = $("#castSuggest"), was = b.textContent;
  b.disabled = true; b.textContent = "⏳ AI đang đọc diễn biến…";
  try { items = (await api(P("/stages/suggest"))).items; } catch (e) { return uiError(e.message); }
  finally { b.disabled = false; b.textContent = was; }
  if (!items.length) return uiAlert("Chưa thấy chuyển giai đoạn", "Không tìm thấy shot nào kể nhân vật khởi binh, lên ngôi, cầm quân, xuất gia, bị bắt… Bạn vẫn thêm giai đoạn bằng nút “+ Giai đoạn” ở từng nhân vật.");
  const v = await dialog({title: "Gợi ý giai đoạn trang phục", icon: "info", ok: "Vẽ các giai đoạn đã chọn",
    message: "AI đọc diễn biến cả phim để chia giai đoạn (lên ngôi, khởi binh, cầm quân, bị bắt, cải trang…). Bỏ chọn mục không đúng; đổi shot bắt đầu sau được.",
    form: {html: `<div class="st-sug">${items.map((x, i) => `<label><input type="checkbox" data-i="${i}" checked>
        <b>${esc(x.name)}</b> — ${esc(x.stage)} <span class="muted">(${esc(x.preset_label)}) từ shot ${x.shot_no}</span>
        <div class="muted small">“${esc(x.quote)}”</div></label>`).join("")}</div>`,
      collect: w => $$("input[data-i]", w).filter(x => x.checked).map(x => items[+x.dataset.i])}});
  for (const x of v || []) {
    if (!(await stageRun(x.cid, {name: x.stage, from_shot: x.from_shot, preset: x.preset, costume: x.costume}))) break;
  }
};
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
    + abc(S.models).map(m => `<option value="${esc(m.id)}" ${m.id === g.model ? "selected" : ""}>${esc(m.name)}</option>`).join("")
    + (g.model && !known ? `<option value="${esc(g.model)}" selected>${esc(g.model)} (đã chọn trước đây)</option>` : "");
  const cur = S.models.find(m => m.id === ($("#gptModel").value || def?.id)) || def;
  const efforts = cur?.efforts?.length ? cur.efforts
    : [{id: "low", label: "Nhanh"}, {id: "medium", label: "Vừa"}, {id: "high", label: "Kỹ"}];
  const defEff = efforts.find(e => e.id === cur?.default_effort);
  $("#gptEffort").innerHTML = `<option value="">Mặc định của mô hình${defEff ? ` (${esc(defEff.label)})` : ""}</option>`
    + efforts.map(e => `<option value="${esc(e.id)}" ${e.id === g.effort ? "selected" : ""} title="${esc(e.description || "")}">${esc(e.label)}${e.description ? " — " + esc(e.description) : ""}</option>`).join("");
  $("#gptStyle").value = $("#gptStyle2").value = g.style || "film";
  $("#gptEngine").value = g.engine === "gemini" ? "gemini" : "chatgpt";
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
$("#gptEngine").onchange = e => saveGpt({engine: e.target.value});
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
  $("#gptState").hidden = !g.error;
  $("#gptState").textContent = g.error ? "⚠️ " + g.error : "";
  acctList("chatgpt", g.accounts || [], $("#gptAccts"));
  if (g.logging_in && !gptPoll) gptPoll = setInterval(refreshGpt, 2500);
  $("#gptBadge").innerHTML = g.connected ? `🤖 ${esc(g.email || "ChatGPT")}` : `<a href="#" id="gptBadgeLink">🤖 Chưa đăng nhập ChatGPT</a>`;
  $("#gptBadge").classList.toggle("off", !g.connected);
  const link = $("#gptBadgeLink");
  if (link) link.onclick = e => { e.preventDefault(); showTab("settings"); };
  if (!g.logging_in && gptPoll) { clearInterval(gptPoll); gptPoll = null; }
  if (g.connected && !S.models.length) loadModels();
  else if (!g.connected) { S.models = []; renderGptOptions(); }
}
$("#gptLogin").onclick = () => acctAct("add", "chatgpt");

// ------------------------------------------------------------------ nhiều tài khoản cho mỗi bộ AI (tự xoay khi lỗi)
const PROV_VI = {chatgpt: "ChatGPT", claude: "Claude", gemini: "Gemini"};
const hhmm = t => t ? new Date(t * 1000).toLocaleTimeString("vi-VN", {hour: "2-digit", minute: "2-digit"}) : "";
function acctList(prov, rows, box) {
  if (!box) return;
  box.innerHTML = rows.map(r => {
    const ok = prov === "chatgpt" ? r.connected : r.logged_in;
    const who = r.email || (ok ? `Tài khoản ${PROV_VI[prov]} #${r.n}` : "");
    const plan = (r.plan ? ` · gói ${esc(r.plan[0].toUpperCase() + r.plan.slice(1))}` : "")
      + (r.quota ? ` <span class="muted small">· hạn mức ${esc(r.quota)}</span>` : "");
    const st = r.logging_in ? `⏳ Đang chờ đăng nhập trên trình duyệt…${r.login_url ? ` <a href="${esc(r.login_url)}" target="_blank">Mở lại trang đăng nhập</a>` : ""}`
      : ok ? `✅ <b>${esc(who)}</b>${plan}` : `<span class="muted">Chưa đăng nhập</span>`;
    const err = r.error ? `<div class="acct-err">⚠️ ${esc(r.error).replace(/(https:\/\/[^\s<]+)/g, '<a href="$1" target="_blank">mở trang xác minh</a>')} <span class="muted">· lúc ${hhmm(r.error_at)}${r.cooling ? " — đang dùng tài khoản khác" : ""}</span></div>` : "";
    const shared = r.shared_login ? `<div class="acct-err">⚠️ Trùng tài khoản Google với dòng khác — đăng nhập lại dòng này bằng tài khoản Google khác.</div>` : "";
    return `<div class="acct${r.error ? " bad" : ""}"><span class="acct-n">#${r.n}</span>
      <div class="acct-main">${st}${r.active && ok ? ' <span class="acct-tag">đang dùng</span>' : ""}${err}${shared}</div>
      <div class="acct-btns"><button class="ghost" data-acct="login|${prov}|${esc(r.id)}">${ok ? "Đăng nhập lại" : "Đăng nhập"}</button>
        ${ok ? `<button class="ghost danger" data-acct="logout|${prov}|${esc(r.id)}">Đăng xuất</button>` : ""}
        ${r.id !== "main" ? `<button class="ghost danger" data-acct="remove|${prov}|${esc(r.id)}" title="Bỏ tài khoản này khỏi SửToon">Xoá</button>` : ""}</div></div>`;
  }).join("") || `<span class="muted">Chưa có tài khoản.</span>`;
}
async function acctAct(act, prov, aid) {
  const rows = (prov === "chatgpt" ? S.gpt : prov === "claude" ? S.cl : S.gem)?.accounts || [];
  const r = rows.find(x => x.id === aid);
  const who = r?.email || `tài khoản #${r?.n || ""}`;
  if (act === "logout" && !(await uiConfirm({title: `Đăng xuất ${PROV_VI[prov]}?`, icon: "warn", tone: "danger", ok: "Đăng xuất",
    message: `Đăng xuất ${who}. Các tài khoản ${PROV_VI[prov]} khác vẫn được dùng.`}))) return;
  if (act === "remove" && !(await uiConfirm({title: `Xoá tài khoản ${PROV_VI[prov]}?`, icon: "warn", tone: "danger", ok: "Xoá",
    message: `Đăng xuất và bỏ ${who} khỏi SửToon.`}))) return;
  if (act === "login" || act === "add") {   // báo ngay: trình duyệt mở sau vài giây
    const btn = document.querySelector(`[data-acct="${act}|${prov}|${aid}"]`) || (act === "add" && $(prov === "chatgpt" ? "#gptLogin" : prov === "claude" ? "#clLogin" : "#gemLogin"));
    if (btn) { btn.disabled = true; btn.textContent = "Đang mở trình duyệt…"; }
  }
  const url = act === "add" ? `/api/accounts/${prov}/add` : `/api/accounts/${prov}/${encodeURIComponent(aid)}/${act}`;
  try {
    const d = await api(url, {});
    if (prov === "chatgpt") { refreshGpt(); if (!gptPoll && act !== "remove" && act !== "logout") gptPoll = setInterval(refreshGpt, 2500); }
    else { gemModels = null; showClaude(d); }
  } catch (e) { uiError(e.message); }
  const add = $(prov === "chatgpt" ? "#gptLogin" : prov === "claude" ? "#clLogin" : "#gemLogin");
  if (act === "add" && add) { add.disabled = false; add.textContent = "+ Thêm tài khoản"; }
}
document.addEventListener("click", e => {
  const b = e.target.closest("[data-acct]");
  if (!b) return;
  const [act, prov, aid] = b.dataset.acct.split("|");
  acctAct(act, prov, aid);
});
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
  const key = $("#libKind").value, snd = key in SND_KIND;
  $("#libEra").hidden = snd; $("#libTheme").hidden = !snd; $("#libDeleteAll").hidden = snd;
  $("#libGrid").classList.toggle("snd-mode", snd);
  if (snd) return renderSoundLib(key);
  if (!S.lib) return;
  const items = filterItems((S.lib[key] || []).filter(it => it.thumb), $("#libSearch").value, $("#libEra").value);
  $("#libGrid").innerHTML = items.map(it => itemHtml(it, key, false, null)).join("") ||
    (key === "props" ? `<p class="muted">Chưa có đạo cụ nào do AI vẽ. Mở một shot có nhân vật cầm đồ → ✨ Đạo cụ, hoặc bấm “Tạo bằng ${AIN()}”.</p>` : "");
  $$("#libGrid .item").forEach(el => {
    const it = items.find(x => x.id === el.dataset.id);
    el.title = "Mã tài nguyên: " + el.dataset.id + (it?.ai ? "\nTạo bằng AI — bấm để làm lại hoặc xoá" : "");
    if (it?.ai) el.onclick = () => aiOpen({kind: AI_KIND[key], desc: it.request || it.label, era: it.era === "chung" ? "" : it.era,
                                           result: {kind: AI_KIND[key], id: it.base || it.id, label: it.label, thumb: `${it.thumb}?v=${it.v || ""}`}});
  });
}
$("#libAi").onclick = () => {
  const key = $("#libKind").value;
  if (key in SND_KIND) return sndAiOpen({kind: SND_KIND[key], theme: $("#libTheme").value});
  aiOpen({kind: AI_KIND[key], era: $("#libEra").value});
};
$("#libDeleteAll").onclick = async () => {
  const all = [...(S.lib?.characters || []), ...(S.lib?.locations || []).filter(x => !x.id.includes("__")), ...(S.lib?.props || [])]
    .filter(x => x.ai);
  if (!all.length) { uiError("Kho không có tài nguyên nào do AI tạo."); return; }
  const ok = await uiConfirm({title: "Xoá toàn bộ tài nguyên AI?", icon: "warn", ok: "Xoá toàn bộ", tone: "danger",
    message: `${all.length} tài nguyên do AI tạo (nhân vật, bối cảnh, đạo cụ) sẽ bị xoá khỏi kho, và bị gỡ khỏi mọi dự án ` +
      `đang dùng: các vai / nơi đó trở về "chưa có tài nguyên". Bấm "✨ Tài nguyên riêng cho dự án" để tạo lại, rồi dựng lại ` +
      `các shot. Không hoàn tác được.`});
  if (!ok) return;
  try {
    const r = await api("/api/ai-assets/delete-all", {unassign: true});
    S.lib = sortLib(r);
    renderLibrary();
    if (S.proj) apply(await api("/api/projects/" + enc(S.proj)));
    const d = r.deleted || {};
    await uiAlert("Đã xoá", `Đã xoá ${d.character || 0} nhân vật, ${d.location || 0} bối cảnh, ${d.prop || 0} đạo cụ; gỡ khỏi ${d.projects || 0} dự án.`);
  } catch (e) { uiError(e.message); }
};

// ------------------------------------------------------------------ tạo tài nguyên bằng Claude (Claude Code)
// Hai chế độ: "lib" (tab Kho / hộp chọn) và "shot" (tạo lại bối cảnh / đạo cụ / nhân vật cho đúng 1 shot).
// Mọi phương án đều được giữ trong kho; mỗi lần tạo ra mã mới, AI được dặn tránh các phương án đã có.
const AI = {poll: null, result: null, from: null, shot: null, tried: [], hist: {}};
const AI_KIND = {characters: "character", locations: "location", props: "prop"};
const AI_KEY = {character: "characters", location: "locations", prop: "props"};
const AGE_VI = {child: "trẻ con", young: "trẻ", adult: "trung niên", old: "già"};
const aiShotData = () => S.data?.shots.find(x => x.id === AI.shot);

function aiDescFor(s, kind, target) {
  if (kind === "prop") {
    const c = s.characters.find(x => x.id === target);
    if (!c) return "";
    return `${c.prop ? `${c.prop_label || c.prop} — đạo cụ` : "Đạo cụ hợp vai cho"} ${c.name}${c.role ? ` (${c.role})` : ""} cầm trong tay` +
           (s.text ? `, cảnh: ${s.text}` : "");
  }
  if (kind === "addchar") return s.text ? `(Tả nhân vật cần thêm: ai, trang phục, tuổi…) — xuất hiện trong cảnh: ${s.text}` : "";
  if (kind === "sprop") {
    const p = (s.scene_props || [])[+target];
    return p ? `${p.label} — đồ vật đặt trong bối cảnh ${s.location.label}${s.text ? `, cảnh: ${s.text}` : ""}` : "";
  }
  if (kind === "addsprop") return `(Tả đồ vật cần có trong bối cảnh: bàn thờ, chum vại, giá binh khí, lư hương…) — bối cảnh: ${s.location.label}` +
                                  (s.text ? `, cảnh: ${s.text}` : "");
  if (kind === "character") {
    const c = s.characters.find(x => x.id === target);
    return c ? `${[c.name, c.role, c.desc].filter(Boolean).join(" — ")} (${c.gender === "female" ? "nữ" : "nam"}, ${AGE_VI[c.age] || ""})` : "";
  }
  if (kind === "location") {
    const d = [s.location.name, s.location.desc].filter(Boolean).join(" — ");
    return d || (s.text ? `Bối cảnh cho cảnh: ${s.text}` : "");
  }
  return "";
}
function aiTargets(s) {
  const t = [{v: "all|", label: "✨ Cả shot — tạo lại toàn bộ thành phần, tự gắn vào cảnh"}];
  t.push({v: "location|", label: `Bối cảnh — ${s.location.label || s.location.name || "(chưa có)"}`});
  // đạo cụ đang cầm trong shot: tạo lại từng cái, cái khác giữ nguyên
  s.characters.forEach(c => t.push({v: `prop|${c.id}`, label: c.prop ? `Đạo cụ — ${c.prop_label || c.prop} (${c.name} cầm)`
                                                                      : `Đạo cụ — thêm cho ${c.name} (đang tay không)`}));
  (s.scene_props || []).forEach(p => t.push({v: `sprop|${p.i}`, label: `Đồ trong cảnh — ${p.label}`}));
  t.push({v: "addsprop|", label: `Đồ trong cảnh mới — ${AIN()} vẽ rồi đặt vào bối cảnh`});
  s.characters.forEach(c => t.push({v: `character|${c.id}`, label: `Nhân vật — ${c.name} (${c.label})`}));
  t.push({v: "addchar|", label: `Nhân vật mới — ${AIN()} vẽ rồi thêm vào shot`});
  return t;
}
const aiSel = () => { const [kind, target = ""] = $("#aiTarget").value.split("|"); return {kind, target}; };
const aiBase = id => (id || "").split("@")[0];

function aiOpen({kind = "character", desc = "", era = "", from = "lib", result = null} = {}) {
  AI.from = from; AI.result = result; AI.shot = null; AI.tried = result ? [result.id] : [];
  $("#aiBox").classList.remove("shot-mode");
  $("#aiTitle").textContent = `✨ Tạo tài nguyên bằng ${AIN()}`;
  $("#aiKind").value = kind; $("#aiEra").value = era || ""; $("#aiDesc").value = desc; $("#aiFeedback").value = "";
  $("#aiHist").innerHTML = "";
  $("#aiBox").hidden = false;
  aiShow(null);
  aiResume();
  $("#aiDesc").focus();
}
function aiOpenShot(value) {
  const s = S.data?.shots.find(x => x.id === S.sel);
  if (!s) return;
  AI.from = "shot"; AI.shot = s.id; AI.result = null; AI.tried = [];
  $("#aiBox").classList.add("shot-mode");
  $("#aiTitle").textContent = `✨ Tạo lại bằng ${AIN()} — shot ${s.id}`;
  aiFillTargets(s, value);
  $("#aiEra").value = ""; $("#aiFeedback").value = "";
  $("#aiBox").hidden = false;
  aiTargetChanged();
  aiResume();
}
function aiFillTargets(s, value) {
  const opts = aiTargets(s);
  $("#aiTarget").innerHTML = opts.map(o => `<option value="${esc(o.v)}">${esc(o.label)}</option>`).join("");
  if (value) {   // nhân vật có thể đã đổi mã (bản riêng shot: id@shot) -> khớp theo mã gốc
    const [k, t = ""] = value.split("|");
    const hit = opts.find(o => o.v === value) || opts.find(o => o.v.startsWith(k + "|") && aiBase(o.v.split("|")[1]) === aiBase(t));
    if (hit) $("#aiTarget").value = hit.v;
  }
}
function aiTargetChanged() {
  const s = aiShotData();
  if (!s) return;
  const {kind, target} = aiSel();
  $("#aiKind").value = kind === "all" ? "location" : kind === "addchar" ? "character"
    : kind === "sprop" || kind === "addsprop" ? "prop" : kind;
  $("#aiDesc").value = kind === "all" ? "" : aiDescFor(s, kind, target);
  $("#aiDescWrap").hidden = kind === "all";
  aiAllDraw(s);
  aiShow(null);
  aiHistory();
}
// ---- tạo lại cả shot: mọi thành phần (bối cảnh, nhân vật, đạo cụ), bỏ chọn cái muốn giữ
function aiAllParts(s) {
  const out = [{kind: "location", target: "", name: `Bối cảnh — ${s.location.label || s.location.name}`}];
  s.characters.forEach(c => out.push({kind: "character", target: c.id, name: `Nhân vật — ${c.name}`}));
  s.characters.filter(c => c.prop).forEach(c => out.push({kind: "prop", target: c.id, name: `Đạo cụ — ${c.prop_label || c.prop} (${c.name} cầm)`}));
  (s.scene_props || []).forEach((p, i) => out.push({kind: "sprop", target: String(p.i ?? i), name: `Đồ vật trong cảnh — ${p.label || p.kind}`}));
  return out.map(p => ({...p, k: `${p.kind}|${aiBase(p.target)}`, desc: aiDescFor(s, p.kind, p.target)}));
}
function aiAllDraw(s, rows) {
  const box = $("#aiAll");
  if (aiSel().kind !== "all") { box.hidden = true; return; }
  const old = new Map([...box.querySelectorAll("input[data-k]")].map(x => [x.dataset.k, x.checked]));
  const st = new Map((rows || []).map(r => [`${r.kind}|${aiBase(r.target)}`, r]));
  const VI = {wait: "chờ", running: "đang tạo…", done: "✓ đã gắn", error: "✗ lỗi"};
  box.hidden = false;
  const relay = box.querySelector("#aiRelayout")?.checked ?? true;
  box.innerHTML = `<div class="hd">${AIN()} tạo lại lần lượt từng phần đã chọn rồi tự gắn vào shot; bỏ chọn phần muốn giữ nguyên.</div>
    <label class="relay" title="Bỏ vị trí, cỡ, lớp vẽ và khung máy quay đã đặt tay cho tài nguyên cũ; hệ thống tự xếp lại người và đồ vật cho hợp bối cảnh mới">
      <input type="checkbox" id="aiRelayout" ${relay ? "checked" : ""}> Xong thì để hệ thống tự xếp lại vị trí người và đồ vật</label>` +
    aiAllParts(s).map(p => {
      const r = st.get(p.k);
      return `<label title="${esc(p.desc)}"><input type="checkbox" data-k="${esc(p.k)}" ${old.get(p.k) === false ? "" : "checked"}>
        ${esc(p.name)}${r ? `<span class="st ${r.state}" title="${esc(r.note || "")}">${VI[r.state] || ""}</span>` : ""}</label>`;
    }).join("");
}
function aiAllPicked(s) {
  const on = new Set([...document.querySelectorAll("#aiAll input[data-k]")].filter(x => x.checked).map(x => x.dataset.k));
  return aiAllParts(s).filter(p => on.has(p.k)).map(p => ({kind: p.kind, target: p.target, desc: p.desc}));
}
async function aiHistory() {
  const s = aiShotData();
  if (!s) return;
  try { AI.hist = await api(P(`/shots/${s.id}/ai`)); } catch { AI.hist = {}; }
  const {kind, target} = aiSel();
  const key = kind === "sprop" || kind === "addsprop" ? `${s.id}|sprop|${kind === "sprop" ? target : "+"}`
    : `${s.id}|${kind}|${kind === "character" || kind === "prop" ? aiBase(target) : ""}`;
  const list = AI.hist[key] || [];
  const cur = aiCurrent(s, kind, target);
  $("#aiHist").innerHTML = !list.length ? "" : `<div class="ai-hist-h">Các phương án đã tạo cho shot này (${list.length}) — bấm để dùng lại:</div>
    <div class="ai-hist-row">${list.map((it, i) => `<div class="ai-hist-it ${it.id === cur ? "on" : ""} ${kind === "character" ? "tall" : ""}"
      data-id="${esc(it.id)}" title="${esc(it.label)} · mã ${esc(it.id)}${it.id === cur ? " · đang dùng" : ""}">
      <div class="im" style="background-image:url('${it.thumb}')"></div><span>#${i + 1}</span></div>`).join("")}</div>`;
  $$("#aiHist .ai-hist-it").forEach(el => el.onclick = async () => {
    if (el.classList.contains("on") || aiRunning()) return;
    try {
      const sp = kind === "sprop" || kind === "addsprop";
      apply(await api(P(`/shots/${s.id}/replace`), {kind: sp ? "sprop" : kind, asset: el.dataset.id,
                                                     target: sp ? (kind === "sprop" ? target : "+") : target || null, scope: "shot", rerender: false}));
      aiFillTargets(aiShotData(), `${kind}|${target}`);
      aiShow({state: "done", message: `Đã dùng lại phương án #${[...el.parentNode.children].indexOf(el) + 1} cho shot ${s.id} — chờ dựng lại.`});
      aiHistory();
    } catch (e) { uiError(e.message); }
  });
}
const aiRunning = () => !!AI.poll;
function aiCurrent(s, kind, target) {   // mã tài nguyên shot đang dùng cho mục đang chọn
  const c = s.characters.find(x => x.id === target);
  if (kind === "character") return c?.asset || "";
  if (kind === "prop") return c?.prop || "";
  if (kind === "sprop") return (s.scene_props || [])[+target]?.kind || "";
  if (kind === "addsprop") return "";
  return s.location.kind === kind ? s.location.asset : "";
}
function aiResume() {   // đang có việc tạo chạy nền (mở lại hộp thoại / tải lại trang)
  api("/api/ai-assets/job").then(j => {
    if (j.state !== "running") return;
    if (j.sid && j.project === S.proj && AI.from === "shot" && j.sid !== AI.shot) return aiShow(j);
    if (!j.sid) { $("#aiKind").value = j.kind; $("#aiDesc").value = j.desc || ""; $("#aiEra").value = j.era || ""; }
    aiShow(j); aiFollow();
  }).catch(() => {});
}
function aiShow(j) {
  const running = j?.state === "running", r = AI.result, shot = AI.from === "shot";
  const st = $("#aiState");
  st.className = "ai-state" + (running ? " run" : j?.state === "error" ? " err" : "");
  st.textContent = !j ? "" : running ? `${j.message} ${Math.max(0, Math.round(Date.now() / 1000 - j.started))} giây` : j.message;
  const img = $("#aiImg");
  img.className = "ai-img" + (r ? "" : " empty") + ($("#aiKind").value === "character" ? " tall" : "");
  img.style.backgroundImage = r ? `url('${r.thumb}')` : "";
  img.textContent = r ? "" : running ? `${AIN()} đang thiết kế…` : shot ? "Phương án mới sẽ hiện ở đây và tự thay vào shot" : "Kết quả sẽ hiện ở đây";
  $("#aiLabel").textContent = r ? `${r.label} · mã ${r.id}` : "";
  $("#aiGo").textContent = shot ? (AI.tried.length || r ? "↻ Tạo phương án khác" : "✨ Tạo lại cho shot này") : "✨ Tạo";
  $("#aiGo").hidden = !shot && !!r;
  $("#aiRedo").hidden = shot || !r;
  $("#aiDelete").hidden = shot || !r;
  $("#aiUse").hidden = shot || !r;
  $("#aiFbWrap").hidden = !shot && !r;
  for (const id of ["#aiGo", "#aiRedo", "#aiDelete", "#aiUse", "#aiKind", "#aiEra", "#aiTarget"]) $(id).disabled = running;
  if (shot && j?.type === "shot_all" && j.sid === AI.shot && aiShotData()) aiAllDraw(aiShotData(), j.items);
  document.querySelectorAll("#aiAll input").forEach(x => x.disabled = running);   // gồm cả ô tự xếp lại
}
async function aiStart() {
  if (AI.from === "shot" && aiSel().kind === "all") {
    const s = aiShotData(), items = aiAllPicked(s);
    if (!items.length) { aiShow({state: "error", message: "Hãy chọn ít nhất một thành phần để tạo lại."}); return; }
    try {
      const j = await api(P(`/shots/${s.id}/ai-all`), {items, feedback: $("#aiFeedback").value, era: $("#aiEra").value, rerender: false,
                                                       relayout: $("#aiRelayout")?.checked ?? true});
      aiShow(j); aiFollow();
    } catch (e) { aiShow({state: "error", message: e.message}); }
    return;
  }
  const desc = $("#aiDesc").value.trim();
  if (!desc) { aiShow({state: "error", message: "Hãy mô tả tài nguyên cần tạo."}); $("#aiDesc").focus(); return; }
  const feedback = $("#aiFeedback").value, era = $("#aiEra").value;
  try {
    let j;
    if (AI.from === "shot") {
      const s = aiShotData(), {kind, target} = aiSel();
      const current = aiCurrent(s, kind, target);
      j = kind === "addchar" ? await api(P(`/shots/${s.id}/ai`), {kind: "character", add: true, desc, feedback, era, rerender: false})
        : kind === "sprop" || kind === "addsprop"
          ? await api(P(`/shots/${s.id}/ai`), {kind: "prop", scene: kind === "sprop" ? target : "+", desc, feedback, era, current, rerender: false})
          : await api(P(`/shots/${s.id}/ai`), {kind, target, desc, feedback, era, current, rerender: false});
    } else {
      j = await api("/api/ai-assets", {kind: $("#aiKind").value, era, desc, feedback, avoid: AI.tried,
                                        project: AI.from === "pick" ? S.proj : ""});
    }
    aiShow(j); aiFollow();
  } catch (e) { aiShow({state: "error", message: e.message}); }
}
function aiFollow() {
  clearInterval(AI.poll);
  AI.poll = setInterval(async () => {
    let j;
    try { j = await api("/api/ai-assets/job"); } catch { return; }
    if (j.state === "running") { aiShow(j); return; }
    clearInterval(AI.poll); AI.poll = null;
    if (j.state === "done" && j.result) {
      AI.result = j.result;
      AI.tried.push(j.result.id);
      S.lib = sortLib(await api("/api/library"));
      renderLibrary();
      if (!$("#picker").hidden) drawPick();
      if (j.sid && j.project === S.proj) {   // đã thay vào shot + bắt đầu dựng lại
        apply(await api("/api/projects/" + enc(S.proj)));
        startPoll();
        if (AI.from === "shot" && AI.shot === j.sid) {
          aiFillTargets(aiShotData(), $("#aiTarget").value);
          $("#aiFeedback").value = "";
          aiHistory();
        }
      }
    }
    aiShow(j);
  }, 1500);
}
$("#aiGo").onclick = aiStart;
$("#aiRedo").onclick = aiStart;
$("#aiTarget").onchange = aiTargetChanged;
$("#aiClose").onclick = () => $("#aiBox").hidden = true;
$("#aiUse").onclick = () => {
  const r = AI.result;
  $("#aiBox").hidden = true;
  if (!r) return;
  if (AI.from === "pick" && !$("#picker").hidden && S.pick?.kind === r.kind) {
    S.pick.choice = r.id;
    $("#pickSearch").value = "";
    drawPick();
    $("#pickOk").disabled = false;
    $(`#pickGrid .item[data-id="${CSS.escape(r.id)}"]`)?.scrollIntoView({block: "center"});
  } else {
    showTab("library");
    $("#libKind").value = AI_KEY[r.kind];
    $("#libSearch").value = "";
    renderLibrary();
  }
};
$("#aiDelete").onclick = async () => {
  const r = AI.result;
  if (!r) return;
  const ok = await uiConfirm({title: "Xoá tài nguyên này?", icon: "warn", ok: "Xoá", tone: "danger",
    message: `${r.label} (mã ${r.id}) sẽ bị xoá khỏi kho. Shot nào đang dùng sẽ phải chọn tài nguyên khác.`});
  if (!ok) return;
  try {
    S.lib = sortLib(await api("/api/ai-assets/delete", {kind: r.kind, id: r.id}));
    AI.result = null;
    aiShow(null);
    renderLibrary();
    if (!$("#picker").hidden) drawPick();
  } catch (e) { uiError(e.message); }
};
$("#pickAi").onclick = () => {
  const s = S.data.shots.find(x => x.id === S.sel), k = S.pick.kind;
  aiOpen({kind: k, desc: aiDescFor(s, k, S.pick.target), era: $("#pickEra").value, from: "pick"});
};
$("#libSearch").oninput = renderLibrary;
$("#libKind").onchange = renderLibrary;
$("#libEra").onchange = renderLibrary;
$("#libTheme").onchange = renderLibrary;

// ------------------------------------------------------------------ kho âm thanh: hiệu ứng, tiếng nền, nhạc nền
// Nghe thử (▶), lọc theo chủ đề; AI soạn công thức -> app tự tổng hợp -> lưu vào kho (mã ai_*), xoá / sửa theo góp ý.
const SND_KIND = {snd_sfx: "sfx", snd_ambience: "ambience", snd_music: "music"};
const SND_VI = {sfx: "hiệu ứng âm thanh", ambience: "tiếng nền", music: "nhạc nền"};
const SA = {poll: null, result: null, shot: null};
const sndUrl = (kind, file) => `/assets/${kind === "music" ? "music" : "sfx"}/${file}`;
const fmtDur = d => d == null ? "" : d >= 60 ? `${Math.floor(d / 60)}:${String(Math.round(d % 60)).padStart(2, "0")}` : `${(+d).toFixed(1)}s`;
function sndThemeOpts(sel, first) {
  const th = S.snd?.themes || {}, cur = sel.value;
  sel.innerHTML = `<option value="">${first}</option>` + Object.entries(th).map(([k, v]) => `<option value="${esc(k)}">${esc(v)}</option>`).join("");
  sel.value = cur in th ? cur : "";
}
function sndItems(kind) {
  if (!S.snd) return [];
  if (kind === "music") {
    const mt = S.snd.mood_theme || {}, moods = S.snd.moods || {};
    return (S.snd.tracks || []).map(t => ({...t, theme: mt[t.mood] || "lich_su", sub: moods[t.mood] || t.mood || "", tags: [moods[t.mood] || ""]}));
  }
  return (S.snd[kind] || []).map(x => ({...x, sub: (x.tags || []).slice(0, 5).join(", ")}));
}
function renderSoundLib(key) {
  const kind = SND_KIND[key], th = S.snd?.themes || {};
  if ($("#libTheme").options.length <= 1) sndThemeOpts($("#libTheme"), "Mọi chủ đề");
  const q = $("#libSearch").value.trim().toLowerCase(), theme = $("#libTheme").value;
  let items = sndItems(kind).filter(it => (!theme || it.theme === theme) &&
    (!q || [it.id, it.label, it.sub, ...(it.tags || []), it.request || ""].join(" ").toLowerCase().includes(q)));
  items.sort((a, b) => (b.ai - a.ai) || (Object.keys(th).indexOf(a.theme) - Object.keys(th).indexOf(b.theme)) ||
                       (kind === "music" ? String(a.sub).localeCompare(String(b.sub), "vi") : 0) || a.label.localeCompare(b.label, "vi"));
  const groups = {};
  for (const it of items) (groups[it.theme] ||= []).push(it);
  $("#libGrid").innerHTML = !S.snd ? `<p class="muted">Chưa tải được kho âm thanh.</p>`
    : !items.length ? `<p class="muted">Không có ${SND_VI[kind]} nào khớp. Bấm “✨ Tạo bằng ${AIN()}” để AI soạn một ${SND_VI[kind]} mới.</p>`
    : Object.entries(groups).map(([g, list]) => `<div class="snd-group"><h4>${esc(th[g] || g)} <span class="muted">· ${list.length}</span></h4>
        ${list.map(it => { const url = sndUrl(kind, it.file); return `<div class="snd-row" data-id="${esc(it.id)}">
          <button class="snd-play" data-play="${esc(url)}" title="Nghe thử">▶</button>
          <div class="snd-main"><div class="snd-name">${it.ai ? `<span class="acct-tag">AI</span> ` : ""}${esc(it.label)}</div>
            <div class="snd-sub muted">${esc(it.sub || "")}${it.ai && it.request ? ` · “${esc(it.request.slice(0, 90))}”` : ""}</div></div>
          <span class="snd-dur muted">${fmtDur(it.dur)}</span>
          ${(it.files || []).length > 1 ? `<span class="snd-var muted" title="Số biến thể (app chọn ngẫu nhiên mỗi lần dùng)">×${it.files.length}</span>` : ""}
          ${it.ai ? `<button class="ghost snd-edit" title="Tạo bản sửa theo góp ý">✎</button><button class="ghost snd-del" title="Xoá khỏi kho">🗑</button>` : ""}
        </div>`; }).join("")}</div>`).join("");
  $$("#libGrid .snd-play").forEach(b => b.onclick = e => { e.stopPropagation(); sndPlay(b.dataset.play); });
  $$("#libGrid .snd-row").forEach(row => {
    const it = items.find(x => x.id === row.dataset.id);
    row.title = `Mã: ${it.id}`;
    const del = row.querySelector(".snd-del"), edit = row.querySelector(".snd-edit");
    if (del) del.onclick = () => sndDelete(kind, it);
    if (edit) edit.onclick = () => sndAiOpen({kind, theme: it.theme, mood: kind === "music" ? it.mood : "", desc: it.request || it.label,
                                              result: {kind, id: it.id, label: it.label, file: it.file, dur: it.dur}});
  });
  sndMark();
}
async function sndDelete(kind, it) {
  const ok = await uiConfirm({title: `Xoá ${SND_VI[kind]} này?`, icon: "warn", ok: "Xoá", tone: "danger",
    message: `${it.label} (mã ${it.id}) sẽ bị xoá khỏi kho. Shot / dự án nào đang dùng sẽ tự chọn âm khác.`});
  if (!ok) return false;
  try {
    if (sndAudio) sndPlay(sndAudio.dataset.p);   // đang phát thì dừng
    S.snd = sortLists(await api("/api/ai-sound/delete", {kind, id: it.id}));
    renderLibrary();
    return true;
  } catch (e) { uiError(e.message); return false; }
}
function sndAiMoods(mood) {
  const moods = S.snd?.moods || {};
  $("#sndAiMood").innerHTML = `<option value="">AI tự chọn / đặt tâm trạng mới</option>` +
    Object.entries(moods).map(([k, v]) => `<option value="${esc(k)}">${esc(v)}</option>`).join("");
  $("#sndAiMood").value = mood && mood in moods ? mood : "";
}
function sndAiOpen({kind = "sfx", theme = "", mood = "", desc = "", result = null, shot = null} = {}) {
  SA.result = result; SA.shot = shot && S.proj ? shot : null;
  $("#sndAiTitle").textContent = `✨ Tạo âm thanh bằng ${AIN()}` + (SA.shot ? ` — shot ${SA.shot}` : "");
  sndThemeOpts($("#sndAiTheme"), "Tự chọn");
  $("#sndAiKind").value = kind; $("#sndAiTheme").value = theme || "";
  sndAiMoods(mood);
  $("#sndAiDesc").value = desc; $("#sndAiFeedback").value = "";
  $("#sndAiBox").hidden = false;
  sndAiShow(null);
  api("/api/ai-assets/job").then(j => { if (j.state === "running" && j.type === "sound") { sndAiShow(j); sndAiFollow(); } }).catch(() => {});
  $("#sndAiDesc").focus();
}
function sndAiShow(j) {
  const running = j?.state === "running", r = SA.result, kind = $("#sndAiKind").value;
  $("#sndAiMoodWrap").hidden = kind !== "music";
  const st = $("#sndAiState");
  st.className = "ai-state" + (running ? " run" : j?.state === "error" ? " err" : "");
  st.textContent = !j ? "" : running ? `${j.message} ${Math.max(0, Math.round(Date.now() / 1000 - j.started))} giây` : j.message;
  const box = $("#sndAiResult");
  box.hidden = !r;
  if (r) {
    const url = sndUrl(r.kind, r.file) + (r.url?.includes("?") ? r.url.slice(r.url.indexOf("?")) : "");
    box.innerHTML = `<button class="snd-play" data-play="${esc(url)}" title="Nghe thử">▶</button>
      <div class="snd-main"><div class="snd-name">${esc(r.label)}</div><div class="snd-sub muted">mã ${esc(r.id)} · ${fmtDur(r.dur)} · đã lưu vào kho</div></div>`;
    box.querySelector(".snd-play").onclick = () => sndPlay(url);
    sndMark();
  }
  $("#sndAiFbWrap").hidden = !r;
  $("#sndAiDelete").hidden = !r;
  $("#sndAiGo").textContent = r ? "↻ Tạo bản sửa theo góp ý" : SA.shot ? "✨ Tạo và gắn vào shot" : "✨ Tạo";
  for (const id of ["#sndAiGo", "#sndAiDelete", "#sndAiKind", "#sndAiTheme", "#sndAiMood"]) $(id).disabled = running;
}
async function sndAiStart() {
  const desc = $("#sndAiDesc").value.trim();
  if (!desc) { sndAiShow({state: "error", message: "Hãy mô tả âm thanh cần tạo."}); $("#sndAiDesc").focus(); return; }
  const kind = $("#sndAiKind").value, r = SA.result;
  try {
    const j = await api("/api/ai-sound", {kind, desc, theme: $("#sndAiTheme").value, mood: kind === "music" ? $("#sndAiMood").value : "",
                                         feedback: $("#sndAiFeedback").value, base: r && r.kind === kind ? r.id : "",
                                         project: SA.shot ? S.proj : "", sid: SA.shot || ""});
    sndAiShow(j); sndAiFollow();
  } catch (e) { sndAiShow({state: "error", message: e.message}); }
}
function sndAiFollow() {
  clearInterval(SA.poll);
  SA.poll = setInterval(async () => {
    let j;
    try { j = await api("/api/ai-assets/job"); } catch { return; }
    if (j.state === "running") { sndAiShow(j); return; }
    clearInterval(SA.poll); SA.poll = null;
    if (j.state === "done" && j.result && j.type === "sound") {
      SA.result = j.result;
      $("#sndAiFeedback").value = "";
      S.snd = sortLists(await api("/api/sound").catch(() => S.snd));
      sndAiMoods($("#sndAiMood").value);
      if (j.result.kind === "music") $("#sndAiMood").value = "";
      renderLibrary();
      if (j.sid && j.project === S.proj) apply(await api("/api/projects/" + enc(S.proj)));   // âm mới đã gắn vào shot
      else if (S.data && S.sel && typeof renderDetail === "function") renderDetail();   // hộp âm thanh của shot thấy âm mới
    }
    sndAiShow(j);
    if (j.state === "done" && SA.result) sndPlay($("#sndAiResult .snd-play")?.dataset.play);   // nghe ngay bản mới
  }, 1500);
}
$("#sndAiGo").onclick = sndAiStart;
$("#sndAiClose").onclick = () => { $("#sndAiBox").hidden = true; if (sndAudio) sndPlay(sndAudio.dataset.p); };
$("#sndAiKind").onchange = () => { if (SA.result && SA.result.kind !== $("#sndAiKind").value) SA.result = null; sndAiShow(null); };
$("#sndAiDelete").onclick = async () => {
  const r = SA.result;
  if (r && await sndDelete(r.kind, r)) { SA.result = null; sndAiShow(null); }
};

// ------------------------------------------------------------------ cài đặt tài khoản Claude (tạo tài nguyên)
// Tài khoản Claude: đăng nhập / đăng xuất / cài Claude Code ngay trong app (giống ChatGPT)
let clPoll = null;
// Bộ AI vẽ tài nguyên: Claude (mặc định) hoặc ChatGPT — tên hiện trên các nút ✨
const AIN = () => ({chatgpt: "ChatGPT", gemini: "Gemini"})[S.settings?.ai?.engine] || "Claude";
function aiLabels() {
  $("#libAi").textContent = `✨ Tạo bằng ${AIN()}`;
  $("#libAi").title = `Kho chưa có thứ bạn cần? ${AIN()} thiết kế, app vẽ theo đúng phong cách kho`;
  $("#btnAiPlan").title = `Rà từng shot: tạo bằng ${AIN()} các nhân vật / bối cảnh / đạo cụ còn thiếu, tách riêng những vai / nơi khác nhau đang dùng chung một hình, đồng bộ với các tập khác của bộ phim`;
}
function showClaude(s) {
  const a = s.setting || {}, c = s.claude, ins = s.install || {};
  if (S.settings) S.settings.ai = a;
  $("#aiEngine").value = ["chatgpt", "gemini"].includes(a.engine) ? a.engine : "claude";
  const gm = s.gemini || {};
  $("#aiEngineNote").innerHTML = a.engine === "chatgpt"
    ? (s.chatgpt ? "Đang vẽ bằng <b>ChatGPT</b> — dùng tài khoản, mô hình và mức suy luận ở thẻ ChatGPT phía trên. Tài khoản Claude bên dưới không cần dùng."
                 : "⚠️ Đã chọn ChatGPT nhưng chưa đăng nhập ChatGPT — đăng nhập ở thẻ ChatGPT phía trên.")
    : a.engine === "gemini"
    ? (gm.logged_in ? "Đang vẽ bằng <b>Gemini</b> — dùng tài khoản, mô hình và mức suy luận ở thẻ Gemini bên dưới. Tài khoản Claude không cần dùng."
                    : "⚠️ Đã chọn Gemini nhưng chưa đăng nhập Gemini — đăng nhập ở thẻ Gemini bên dưới.")
    : "Đang vẽ bằng <b>Claude</b> (mặc định) — dùng tài khoản Claude bên dưới.";
  showGemini(a, gm);
  aiLabels();
  $("#aiClaudeModel").value = [...$("#aiClaudeModel").options].some(o => o.value === a.claude_model) ? a.claude_model || "" : "";
  $("#aiClaudeEffort").value = a.claude_effort || "";
  $("#aiClaudePath").value = a.claude_path || "";
  const plan = c.plan ? ` · gói ${esc(c.plan[0].toUpperCase() + c.plan.slice(1))}` : "";
  S.cl = c;
  $("#aiEngState").innerHTML = ins.state === "running" ? `⏳ ${esc(ins.message)}`
    : !c.installed ? `${ins.state === "error" ? "⚠️ " + esc(ins.message) + "<br>" : ""}Máy chưa có Claude Code — bấm <b>Cài Claude Code</b>.` : "";
  $("#aiEngState").hidden = !$("#aiEngState").innerHTML;
  $("#clAccts").hidden = !c.installed;
  acctList("claude", c.accounts || [], $("#clAccts"));
  $("#clInstall").hidden = c.installed;
  $("#clInstall").disabled = ins.state === "running";
  $("#clLogin").hidden = !c.installed;
  const waiting = ins.state === "running" || c.logging_in;
  if (waiting && !clPoll) clPoll = setInterval(() => refreshAiEngine(true), 2500);
  if (!waiting && clPoll) { clearInterval(clPoll); clPoll = null; }
}
// ------------------------------------------------------------------ tài khoản Gemini (Antigravity CLI)
let gemPoll = null, gemModels = null;
function showGemini(a, g) {
  S.gem = g;
  const ins = g.install || {};
  $("#gemState").innerHTML = ins.state === "running" ? `⏳ ${esc(ins.message)}`
    : !g.installed ? `${ins.state === "error" ? "⚠️ " + esc(ins.message) + "<br>" : ""}Máy chưa có Antigravity CLI — bấm <b>Cài Antigravity CLI</b>.` : "";
  $("#gemState").hidden = !$("#gemState").innerHTML;
  $("#gemAccts").hidden = !g.installed;
  acctList("gemini", g.accounts || [], $("#gemAccts"));
  $("#gemInstall").hidden = !!g.installed;
  $("#gemInstall").disabled = ins.state === "running";
  $("#gemLogin").hidden = !g.installed;
  $("#gemEffort").value = a.gemini_effort || "";
  $("#gemPath").value = a.gemini_path || "";
  renderGemModels(a);
  if (g.logged_in && gemModels === null) loadGemModels(false);
  const waiting = ins.state === "running" || g.logging_in;
  if (waiting && !gemPoll) gemPoll = setInterval(() => refreshAiEngine(true), 2500);
  if (!waiting && gemPoll) { clearInterval(gemPoll); gemPoll = null; }
}
function renderGemModels(a) {
  const cur = a.gemini_model || "", list = gemModels || [];
  $("#gemModel").innerHTML = `<option value="">Mặc định của tài khoản</option>`
    + list.map(m => `<option value="${esc(m.id)}" ${m.id === cur ? "selected" : ""}>${esc(m.label)} — ${esc(m.id)}</option>`).join("")
    + (cur && !list.some(m => m.id === cur) ? `<option value="${esc(cur)}" selected>${esc(cur)}${list.length ? " (không có trong danh sách)" : ""}</option>` : "");
}
async function loadGemModels(refresh) {
  if (!S.gem?.logged_in) { gemModels = []; renderGemModels(S.settings?.ai || {}); return; }
  $("#gemModelsRefresh").disabled = true;
  try {
    const r = await api("/api/gemini/models" + (refresh ? "?refresh=true" : ""));
    gemModels = r.models || [];
    if (r.error) uiError(r.error);
  } catch (e) { gemModels = []; uiError(e.message); }
  $("#gemModelsRefresh").disabled = false;
  renderGemModels(S.settings?.ai || {});
}
$("#gemInstall").onclick = async () => {
  if (!(await uiConfirm({title: "Cài Antigravity CLI?", icon: "info", ok: "Cài đặt",
    message: "App sẽ chạy trình cài đặt chính thức của Google (antigravity.google/cli/install.ps1) để cài Antigravity CLI (agy) cho tài khoản Windows này. Cần mạng, mất khoảng 1–2 phút. Sau đó bấm Đăng nhập Gemini."}))) return;
  try { showClaude(await api("/api/gemini/install", {})); } catch (e) { uiError(e.message); }
};
$("#gemLogin").onclick = () => acctAct("add", "gemini");
$("#gemRefresh").onclick = () => { gemModels = null; refreshAiEngine(true); };
$("#gemModelsRefresh").onclick = () => loadGemModels(true);
$("#gemModel").onchange = e => saveAi({gemini_model: e.target.value});
$("#gemEffort").onchange = e => saveAi({gemini_effort: e.target.value});
$("#gemPath").onchange = e => { gemModels = null; saveAi({gemini_path: e.target.value}); };
async function refreshAiEngine(refresh) {
  try { showClaude(await api("/api/ai" + (refresh ? "?refresh=true" : ""))); }
  catch (e) { $("#aiEngState").textContent = "⚠️ " + e.message; }
}
// ------------------------------------------------------------------ cài đặt âm thanh
const AU = {auSfx: "sfx", auAuto: "auto_sfx", auAmb: "ambience", auMusic: "music", auSfxVol: "sfx_vol", auAmbVol: "amb_vol", auMusicVol: "music_vol"};
function showAudioSettings() {
  const a = S.settings?.audio || {};
  for (const [el, k] of Object.entries(AU)) {
    const x = $("#" + el);
    if (x.type === "checkbox") x.checked = a[k] !== false; else x.value = a[k] ?? 1;
    x.title = x.type === "range" ? `Âm lượng ${Math.round((a[k] ?? 1) * 100)}%` : "";
  }
}
for (const [el, k] of Object.entries(AU)) {
  $("#" + el).onchange = async e => {
    const v = e.target.type === "checkbox" ? e.target.checked : +e.target.value;
    try { S.settings = await api("/api/settings", {audio: {[k]: v}}); showAudioSettings(); } catch (err) { uiError(err.message); }
  };
}
async function saveAi(patch) {
  try { S.settings = await api("/api/settings", {ai: patch}); refreshAiEngine(true); } catch (e) { uiError(e.message); }
}
$("#clInstall").onclick = async () => {
  if (!(await uiConfirm({title: "Cài Claude Code?", icon: "info", ok: "Cài đặt",
    message: "App sẽ chạy trình cài đặt chính thức của Anthropic (claude.ai/install.ps1) để cài Claude Code cho tài khoản Windows này. Cần mạng, mất khoảng 1–2 phút. Sau đó bấm Đăng nhập Claude."}))) return;
  try { showClaude(await api("/api/claude/install", {})); } catch (e) { uiError(e.message); }
};
$("#clLogin").onclick = () => acctAct("add", "claude");
$("#aiEngine").onchange = e => saveAi({engine: e.target.value});
$("#aiClaudeModel").onchange = e => saveAi({claude_model: e.target.value});
$("#aiClaudeEffort").onchange = e => saveAi({claude_effort: e.target.value});
$("#aiClaudePath").onchange = e => saveAi({claude_path: e.target.value});
$("#aiEngRefresh").onclick = () => refreshAiEngine(true);
$$(".tab").forEach(b => { if (b.dataset.tab === "settings") b.addEventListener("click", () => refreshAiEngine(false)); });

// ------------------------------------------------------------------ tài nguyên riêng cho dự án (Claude đề xuất -> tạo hàng loạt)
const PLAN = {items: [], sel: [], rows: null, poll: null, proj: null};
const KIND_VI = {character: "Nhân vật", location: "Bối cảnh", prop: "Đồ cầm tay", scene: "Đồ trong cảnh"};
$("#btnSound").onclick = () => {
  if (!S.data?.shots.length) return uiAlert("Chưa có shot", "Hãy chuyển thể kịch bản thành shot trước.");
  if (!S.snd?.tracks?.length) return uiAlert("Chưa có kho âm thanh", "Thiếu assets/sfx và assets/music.");
  sndProjOpen();
};
$("#sndClose").onclick = () => { $("#sndBox").hidden = true; if (sndAudio) sndPlay(sndAudio.dataset.p); };
$("#sndSave").onclick = sndProjSave;
$("#btnAiPlan").onclick = () => {
  if (!S.data?.shots.length) return uiAlert("Chưa có shot", "Hãy chuyển thể kịch bản thành shot trước, rồi AI mới đề xuất được tài nguyên riêng cho dự án.");
  if (PLAN.proj !== S.proj) { PLAN.items = []; PLAN.rows = null; PLAN.proj = S.proj; }
  $("#planBox").hidden = false;
  planRender();
  api("/api/ai-assets/job").then(j => {
    if (j.state === "running" && j.project === S.proj && ["plan", "batch"].includes(j.type)) { planShow(j); planFollow(); }
    else if (!PLAN.items.length) planAnalyze();
  }).catch(() => {});
};
$("#planClose").onclick = () => $("#planBox").hidden = true;
$("#planAnalyze").onclick = () => planAnalyze();
async function planAnalyze() {
  PLAN.rows = null;
  try { planShow(await api(P("/ai-plan"), {})); planFollow(); }
  catch (e) { planShow({state: "error", message: e.message}); }
}
function planShow(j) {
  const running = j?.state === "running";
  const st = $("#planState");
  st.className = "ai-state" + (running ? " run" : j?.state === "error" ? " err" : "");
  st.textContent = !j ? "" : running ? `${j.message} ${Math.max(0, Math.round(Date.now() / 1000 - j.started))} giây` : j.message;
  $("#planAnalyze").disabled = running;
  const n = PLAN.items.filter(x => x.on).length;
  $("#planGo").disabled = running || !n || !!PLAN.rows;
  $("#planGo").textContent = PLAN.rows ? "Đã tạo xong" : `Tạo ${n} mục đã chọn`;
}
function planRender() {
  const rows = PLAN.rows;
  $("#planList").innerHTML = PLAN.items.map((it, i) => {
    const k = rows ? PLAN.sel.indexOf(i) : -1, r = k >= 0 ? rows[k] : null;
    const tall = it.kind === "character" ? "tall" : "";
    const after = r?.result ? `<span class="arr">→</span><div class="pim ${tall}" style="background-image:url('${r.result.thumb}')"></div>`
      : it.reuse_thumb ? `<span class="arr">→</span><div class="pim ${tall}" style="background-image:url('${it.reuse_thumb}')" title="Dùng lại ${esc(it.reuse)}"></div>` : "";
    const stt = !rows ? "" : !r ? `<span class="muted">bỏ qua</span>`
      : r.state === "wait" ? `<span class="muted">đang chờ</span>` : r.state === "running" ? `<span class="ai-state run">đang tạo…</span>`
      : r.state === "done" ? `<span class="ok">✓ ${esc(r.note || "xong")}</span>` : `<span class="err">✗ ${esc(r.note || "lỗi")}</span>`;
    return `<div class="plan-it ${it.on ? "" : "off"}" data-i="${i}">
      <label class="chk"><input type="checkbox" ${it.on ? "checked" : ""} ${rows ? "disabled" : ""}></label>
      <div class="pimgs">${it.current_thumb ? `<div class="pim ${tall}" style="background-image:url('${it.current_thumb}')" title="Đang dùng"></div>` : `<div class="pim ${tall} none">mới</div>`}${after}</div>
      <div class="pbody"><div class="ph"><span class="kind k-${it.kind}">${KIND_VI[it.kind]}</span> <b>${esc(it.name)}</b>
        ${it.reuse ? `<span class="muted">· dùng lại của bộ phim</span>` : ""} ${stt}</div>
        ${it.who ? `<div class="muted small">Gắn cho: ${esc(it.who)}</div>` : ""}
        ${it.reuse ? "" : `<textarea rows="2" ${rows ? "disabled" : ""}>${esc(it.desc)}</textarea>`}
        <div class="muted small">${esc(it.reason)}</div></div></div>`;
  }).join("") || `<p class="muted pad">Chưa có đề xuất.</p>`;
  $$("#planList .plan-it").forEach(el => {
    const it = PLAN.items[+el.dataset.i];
    $("input", el).onchange = e => { it.on = e.target.checked; el.classList.toggle("off", !it.on); planShow(null); };
    const ta = $("textarea", el);
    if (ta) ta.oninput = e => it.desc = e.target.value;
  });
}
$("#planGo").onclick = async () => {
  PLAN.sel = PLAN.items.map((x, i) => x.on ? i : -1).filter(i => i >= 0);
  const items = PLAN.sel.map(i => PLAN.items[i]);
  try {
    const j = await api(P("/ai-batch"), {items});
    PLAN.rows = j.items; planRender(); planShow(j); planFollow();
  } catch (e) { planShow({state: "error", message: e.message}); }
};
function planFollow() {
  clearInterval(PLAN.poll);
  PLAN.poll = setInterval(async () => {
    let j;
    try { j = await api("/api/ai-assets/job"); } catch { return; }
    if (j.type === "batch") { PLAN.rows = j.items; planRender(); }
    if (j.state === "running") { planShow(j); return; }
    clearInterval(PLAN.poll); PLAN.poll = null;
    if (j.type === "plan" && j.state === "done") { PLAN.items = j.plan.map(x => ({...x, on: true})); PLAN.rows = null; planRender(); }
    if (j.type === "batch") {
      S.lib = sortLib(await api("/api/library"));
      if (j.project === S.proj) { apply(await api("/api/projects/" + enc(S.proj))); startPoll(); }
    }
    planShow(j);
  }, 2000);
}

// ------------------------------------------------------------------ khởi động
(async () => {
  await loginRequired();
  $("#accEmail").textContent = "Đã đăng nhập: " + (S.account?.email || "");
  $("#accLogout").onclick = async () => {
    if (!await dialog({title: "Đăng xuất tài khoản 24Media?", message: "Lần sau mở app cần nhập lại mật khẩu.", ok: "Đăng xuất"})) return;
    await api("/api/auth/logout", {}).catch(() => {});
    location.reload();
  };
  [S.lib, S.settings, {voices: S.voices}] = await Promise.all([api("/api/library"), api("/api/settings"), api("/api/voices")]);
  sortLib(S.lib);
  S.voices = abc(S.voices);
  S.snd = sortLists(await api("/api/sound").catch(() => null));
  showAudioSettings();
  aiLabels();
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


// ------------------------------------------------------------------ video mẫu -> hồ sơ nhịp phim
const PACE = {sel: null, d: null, list: null, poll: null, up: {}};
const CAM_VI = {static: "đứng yên", push_in: "đẩy vào", pull_out: "lùi ra", pan_left: "lia trái", pan_right: "lia phải",
  tilt: "lia dọc", roll: "xoay", shake: "rung"};
const PACE_VI = {still: "đứng yên", slow: "chậm", medium: "vừa", fast: "nhanh"};
const TRANS_VI = {cut: "cắt thẳng", fade_black: "mờ qua đen", fade_white: "qua trắng"};
const pct = x => Math.round((x || 0) * 100) + "%";
const fmtT = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
const num = (x, d = 1) => (x ?? 0).toLocaleString("vi-VN", {maximumFractionDigits: d, minimumFractionDigits: d});

async function paceOpen() {
  try {
    PACE.list = await api("/api/pace");
    if (!PACE.sel || !PACE.list.profiles.some(p => p.id === PACE.sel))
      PACE.sel = PACE.list.active || PACE.list.profiles[0]?.id || null;
    paceRenderList();
    if (PACE.sel) await paceLoad(); else paceRenderMain();
  } catch (e) { uiError(e.message); }
}
function paceRenderList() {
  const L = PACE.list || {profiles: []};
  $("#paceItems").innerHTML = L.profiles.map(p => `<button class="pace-item ${p.id === PACE.sel ? "on" : ""}" data-pid="${p.id}">
      <b>${esc(p.name)}</b><span class="muted small">${p.videos} video${p.id === L.active ? " · <span class='on-tag'>đang dùng</span>" : ""}${p.busy ? " · đang phân tích…" : ""}</span>
    </button>`).join("") || `<p class="muted small">Chưa có hồ sơ nào.</p>`;
  $$("#paceItems [data-pid]").forEach(b => b.onclick = () => { PACE.sel = b.dataset.pid; paceRenderList(); paceLoad(); });
}
async function paceLoad() {
  if (!PACE.sel) return;
  try { PACE.d = await api(`/api/pace/${PACE.sel}`); } catch (e) { PACE.d = null; }
  paceRenderMain();
  paceAutoPoll();
}
function paceBusy(d) {
  return !!d && (d.videos.some(v => ["running", "uploading"].includes(v.state)) || d.claude?.state === "running"
    || Object.keys(PACE.up).length > 0);
}
function paceAutoPoll() {
  clearTimeout(PACE.poll);
  if (!paceBusy(PACE.d)) return;
  PACE.poll = setTimeout(async () => {
    if (!$("#tab-pace").classList.contains("on")) { PACE.poll = null; return; }
    const was = PACE.d?.id;
    try {
      const d = await api(`/api/pace/${was}`);
      if (PACE.sel !== was) return;
      const notesBox = $("#paceNotes");
      const editing = notesBox && document.activeElement === notesBox;
      PACE.d = d;
      if (!editing) paceRenderMain(); else paceRenderVideos();
      PACE.list = await api("/api/pace"); paceRenderList();
    } catch (e) { /* thử lại lượt sau */ }
    paceAutoPoll();
  }, 1500);
}
$("#paceNew").onclick = async () => {
  const name = await uiPrompt({title: "Hồ sơ kênh mẫu mới", message: "Đặt tên để nhận ra (vd tên kênh, kiểu phim).",
    ok: "Tạo", input: {placeholder: "Kênh lịch sử hoạt hình"}});
  if (name == null) return;
  try {
    const p = await api("/api/pace", {name});
    PACE.sel = p.id;
    await paceOpen();
  } catch (e) { uiError(e.message); }
};
$("#paceFile").onchange = e => {
  const files = [...e.target.files];
  e.target.value = "";
  if (PACE.sel) paceUpload(PACE.sel, files);
};
async function paceUpload(pid, files) {
  for (const f of files) {
    const key = Math.random().toString(36).slice(2);
    PACE.up[key] = {name: f.name, k: 0};
    paceRenderVideos();
    try {
      await new Promise((ok, bad) => {
        const x = new XMLHttpRequest();
        x.open("POST", `/api/pace/${pid}/upload?name=${encodeURIComponent(f.name)}`);
        x.setRequestHeader("Content-Type", "application/octet-stream");
        x.upload.onprogress = ev => { if (ev.lengthComputable) { PACE.up[key].k = ev.loaded / ev.total; paceRenderUploads(); } };
        x.onload = () => {
          let j = {};
          try { j = JSON.parse(x.responseText); } catch (_) { /* */ }
          x.status < 300 ? ok(j) : bad(new Error(j.error || j.detail || x.statusText));
        };
        x.onerror = () => bad(new Error("Mất kết nối khi chép video."));
        x.send(f);
      });
    } catch (e) { uiError(`${f.name}: ${e.message}`); }
    delete PACE.up[key];
    if (PACE.sel === pid) await paceLoad();
  }
}
function paceRenderUploads() {
  Object.entries(PACE.up).forEach(([k, u]) => {
    const el = $(`[data-up="${k}"] i`);
    if (el) el.style.width = pct(u.k);
  });
}

function paceBars(rows, opts = {}) {
  // một chuỗi số liệu -> một màu; nhãn chữ dùng màu chữ, rê chuột xem số
  const max = Math.max(...rows.map(r => r.v), 0.0001);
  return `<div class="pbars ${opts.vertical ? "v" : "h"}">${rows.map(r => `
    <div class="pbar" title="${esc(r.tip || `${r.label}: ${pct(r.v)}`)}">
      <span class="pl">${esc(r.label)}</span>
      <span class="pt"><i style="${opts.vertical ? "height" : "width"}:${Math.max(r.v > 0 ? 2 : 0, r.v / max * 100)}%"></i></span>
      <span class="pv">${esc(r.text ?? pct(r.v))}</span>
    </div>`).join("")}</div>`;
}
function paceTile(label, value, sub) {
  return `<div class="ptile"><span class="muted small">${esc(label)}</span><b>${esc(value)}</b>${sub ? `<span class="muted small">${esc(sub)}</span>` : ""}</div>`;
}

function paceRenderMain() {
  const box = $("#paceMain"), d = PACE.d;
  if (!d) {
    box.innerHTML = `<div class="pace-empty"><h3>Học nhịp dựng từ kênh mẫu</h3>
      <p class="muted">Bấm <b>+ Hồ sơ kênh mẫu</b>, rồi thêm 2–5 video tiêu biểu của kênh (tải về máy trước, tệp mp4 / mkv / mov…).
      App đo số cảnh, độ dài cảnh, cách máy quay chuyển động, chuyển cảnh, màu sắc và chỗ ngắt lời,
      rồi đưa “hồ sơ nhịp” này cho ChatGPT khi chuyển thể kịch bản.</p></div>`;
    return;
  }
  const s = d.summary, cl = d.claude || {};
  let h = `<div class="toolbar pace-head">
      <input id="paceName" class="pace-name" value="${esc(d.name)}" title="Đổi tên hồ sơ">
      <label class="switch" title="ChatGPT chia shot theo nhịp này ở các lần chuyển thể sau (mọi dự án)">
        <input type="checkbox" id="paceOn" ${d.active ? "checked" : ""} ${s ? "" : "disabled"}> Dùng khi chuyển thể kịch bản</label>
      <span class="spacer"></span>
      <button id="paceAdd" class="primary">＋ Thêm video mẫu…</button>
      <button id="paceClaude" class="ghost" ${s && cl.state !== "running" ? "" : "disabled"}
        title="Claude xem ảnh tổng hợp các cảnh, viết ghi chú phong cách và ước lượng tỉ lệ cảnh toàn / trung / cận">✨ Claude xem & nhận xét</button>
      <button id="paceDel" class="ghost danger">Xoá hồ sơ</button>
    </div>`;
  if (s) {
    const cams = s.camera.map(c => ({label: CAM_VI[c.kind] || c.kind, v: c.share,
      tip: `${CAM_VI[c.kind] || c.kind}: ${pct(c.share)} số cảnh, ${pct(c.time_share)} thời lượng`}));
    const tr = Object.entries(s.transitions || {}), trTot = tr.reduce((a, [, n]) => a + n, 0) || 1;
    const a = s.audio;
    h += `<div class="ptiles">
        ${paceTile("Video đã đo", s.videos, fmtT(s.seconds) + " tổng")}
        ${paceTile("Số cảnh", s.shots, num(s.shots_per_min, 0) + " cảnh / phút")}
        ${paceTile("Cảnh trung bình", num(s.avg_len) + " giây", "trung vị " + num(s.median_len) + " s · phần lớn " + num(s.p10_len) + "–" + num(s.p90_len) + " s")}
        ${paceTile("Máy quay chuyển động", pct(s.moving_share), "số cảnh có zoom / lia / rung")}
        ${paceTile("Shot có lời ≈", d.words + " từ", "shot không lời " + num(d.min_duration) + " s")}
      </div>
      <div class="pgrid">
        <div class="card-box"><h4>Độ dài cảnh</h4>${paceBars(s.buckets.map(b => ({label: b.label, v: b.share,
            tip: `${b.label}: ${pct(b.share)} số cảnh`})), {vertical: true})}</div>
        <div class="card-box"><h4>Máy quay <span class="muted small">— % số cảnh</span></h4>${paceBars(cams)}</div>
        <div class="card-box"><h4>Chuyển cảnh & âm thanh</h4>
          ${paceBars(tr.map(([k, n]) => ({label: TRANS_VI[k] || k, v: n / trTot, tip: `${TRANS_VI[k] || k}: ${n} lần`})))}
          <ul class="pfacts">
            ${s.flashes_per_min ? `<li>Lóe sáng ~${num(s.flashes_per_min)} lần / phút</li>` : ""}
            ${a?.cuts_on_pause != null && a.pauses_per_min > 0 ? `<li>${pct(a.cuts_on_pause)} điểm cắt rơi vào chỗ ngắt lời</li>` : ""}
            ${a ? `<li>${num(a.pauses_per_min, 0)} khoảng lặng / phút · im ${pct(a.quiet_ratio)} thời gian</li>` : `<li>Không có tiếng</li>`}
            ${a?.bpm?.length ? `<li>Nhạc nền ~${a.bpm.map(b => Math.round(b)).join(" / ")} BPM</li>` : ""}
          </ul></div>
        <div class="card-box"><h4>Màu & ánh sáng</h4>
          <div class="pswatch">${s.palette.map(c => `<span style="background:${c}" title="${c}"></span>`).join("")}</div>
          <ul class="pfacts">
            <li>Độ sáng ${pct(s.look.brightness)} · tương phản ${pct(s.look.contrast)}</li>
            <li>Vùng tối ${pct(s.look.dark_ratio)} khung · độ rực ${pct(s.look.colourfulness)}</li>
            ${d.framing ? `<li>Khung hình (Claude): toàn ${d.framing.wide}% · trung ${d.framing.medium}% · cận ${d.framing.close}%</li>` : ""}
          </ul></div>
      </div>
      <div class="pgrid two">
        <div class="card-box"><h4>Ghi chú phong cách <span class="muted small">— Claude viết sau khi xem; bạn sửa được, ChatGPT sẽ làm theo</span></h4>
          ${cl.state ? `<div class="analyze ${cl.state}"><span class="spin"></span><span>${esc(cl.state === "error" ? "Claude lỗi: " + cl.message : cl.message || "")}</span></div>` : ""}
          <textarea id="paceNotes" class="pace-notes" placeholder="vd: - Mở phim bằng cảnh toàn bản đồ, chữ năm to giữa khung&#10;- Lời dẫn minh hoạ bằng cảnh rộng, thoại thì cận mặt">${esc(d.notes || "")}</textarea></div>
        <div class="card-box"><h4>ChatGPT sẽ nhận <span class="muted small">— ${d.active ? "đang dùng khi chuyển thể" : "chưa bật"}</span></h4>
          <pre class="pace-prompt">${esc(d.prompt)}</pre></div>
      </div>`;
  } else {
    h += `<div class="pace-empty"><p class="muted">Thêm 2–5 video tiêu biểu của kênh mẫu (đã tải về máy). Mỗi video mất khoảng
      5–10 giây cho mỗi phút phim để đo. Chỉ giữ lại số đo và ảnh tổng hợp; video gốc không được lưu lại.</p></div>`;
  }
  h += `<h4 class="pace-vh">Video mẫu</h4><div id="paceVideos" class="pace-videos"></div>`;
  box.innerHTML = h;
  paceRenderVideos();
  $("#paceAdd").onclick = () => $("#paceFile").click();
  $("#paceName").onchange = async e => {
    try { PACE.d = await api(`/api/pace/${d.id}`, {name: e.target.value}); PACE.list = await api("/api/pace"); paceRenderList(); }
    catch (err) { uiError(err.message); }
  };
  $("#paceOn").onchange = async e => {
    try { PACE.d = await api(`/api/pace/${d.id}/activate`, {on: e.target.checked}); PACE.list = await api("/api/pace"); paceRenderList(); paceRenderMain(); }
    catch (err) { uiError(err.message); }
  };
  $("#paceDel").onclick = async () => {
    if (!(await uiConfirm({title: `Xoá hồ sơ “${d.name}”?`, icon: "warn", ok: "Xoá", tone: "danger",
      message: "Số đo và ảnh tổng hợp của mọi video trong hồ sơ sẽ bị xoá."}))) return;
    try { PACE.list = await api(`/api/pace/${d.id}/delete`, {}); PACE.sel = null; PACE.d = null; paceOpen(); }
    catch (err) { uiError(err.message); }
  };
  $("#paceClaude").onclick = async () => {
    try { PACE.d = await api(`/api/pace/${d.id}/claude`, {}); paceRenderMain(); paceAutoPoll(); }
    catch (err) { uiError(err.message); }
  };
  const notes = $("#paceNotes");
  if (notes) notes.onchange = async () => {
    try { PACE.d = await api(`/api/pace/${d.id}`, {notes: notes.value}); $(".pace-prompt").textContent = PACE.d.prompt; }
    catch (err) { uiError(err.message); }
  };
}

function paceRenderVideos() {
  const box = $("#paceVideos"), d = PACE.d;
  if (!box || !d) return;
  const ST = {uploading: "đang chép…", running: "đang đo…", done: "xong", error: "lỗi"};
  let h = Object.entries(PACE.up).map(([k, u]) => `<div class="pvid running" data-up="${k}"><div class="pvh">
      <b>${esc(u.name)}</b><span class="muted small">đang chép vào app…</span>
      <span class="pbar-run"><i style="width:${pct(u.k)}"></i></span></div></div>`).join("");
  h += d.videos.slice().reverse().map(v => {
    const det = d.details?.[v.id], vs = v.summary;
    const head = `<div class="pvh"><b>${esc(v.name)}</b>
        <span class="badge ${v.state === "done" ? "ok" : v.state === "error" ? "stale" : "busy"}">${ST[v.state] || v.state}</span>
        ${vs ? `<span class="muted small">${fmtT(det?.source?.analyzed_seconds || vs.seconds)} · ${vs.shots} cảnh · TB ${num(vs.avg_len)} s · máy động ${pct(vs.moving_share)}</span>` : ""}
        ${["running", "uploading"].includes(v.state) ? `<span class="muted small">${esc(v.message || "")}</span>
          <span class="pbar-run"><i style="width:${pct(v.progress)}"></i></span>` : ""}
        ${v.state === "error" ? `<span class="err small">${esc(v.message)}</span>` : ""}
        <span class="spacer"></span>
        ${["running", "uploading"].includes(v.state) ? "" : `<button class="ghost danger small-btn" data-delvid="${v.id}">Xoá</button>`}
      </div>`;
    if (v.state !== "done" || !det) return `<div class="pvid ${v.state}">${head}</div>`;
    const img = f => `/api/pace/${d.id}/file/${v.id}/${f}`;
    return `<details class="pvid done"><summary>${head}</summary>
        <div class="psheets">
          <figure><img loading="lazy" src="${img("sheet_shots.jpg")}" alt="Ảnh giữa từng cảnh"><figcaption class="muted small">Mỗi ô = khung giữa một cảnh (số · độ dài · máy quay)</figcaption></figure>
          <figure><img loading="lazy" src="${img("sheet_time.jpg")}" alt="Khung theo thời gian"><figcaption class="muted small">Khung rải đều theo thời gian</figcaption></figure>
        </div>
        <div class="ptable-wrap"><table class="ptable"><thead><tr><th>#</th><th>Bắt đầu</th><th>Dài</th><th>Vào bằng</th><th>Máy quay</th><th>Tốc độ</th><th>Sáng</th><th>Màu</th></tr></thead>
        <tbody>${det.shots.map(s => `<tr><td>${s.n}</td><td>${fmtT(s.start)}</td><td>${num(s.len)} s</td>
          <td>${s.in === "start" ? "—" : TRANS_VI[s.in] || s.in}</td>
          <td>${CAM_VI[s.camera.kind] || s.camera.kind}${(s.camera.also || []).length ? " + " + s.camera.also.map(k => CAM_VI[k] || k).join(", ") : ""}</td>
          <td>${PACE_VI[s.camera.pace] || ""}</td><td>${pct(s.look.brightness)}</td>
          <td><span class="pswatch mini">${s.look.dominant.map(c => `<span style="background:${c}" title="${c}"></span>`).join("")}</span></td></tr>`).join("")}</tbody></table></div>
      </details>`;
  }).join("");
  box.innerHTML = h || `<p class="muted">Chưa có video nào — bấm <b>＋ Thêm video mẫu…</b></p>`;
  $$(".psheets img", box).forEach(im => im.onclick = () => im.classList.toggle("zoom"));
  $$("[data-delvid]", box).forEach(b => b.onclick = async ev => {
    ev.preventDefault();
    if (!(await uiConfirm({title: "Xoá video này khỏi hồ sơ?", icon: "warn", ok: "Xoá", tone: "danger",
      message: "Số đo của video bị bỏ khỏi hồ sơ nhịp."}))) return;
    try { PACE.d = await api(`/api/pace/${d.id}/videos/${b.dataset.delvid}/delete`, {}); paceRenderMain(); PACE.list = await api("/api/pace"); paceRenderList(); }
    catch (err) { uiError(err.message); }
  });
}

// ------------------------------------------------------------------ thanh thả chọn có ô tìm kiếm
// Mọi <select> từ SS_MIN lựa chọn trở lên: bấm mở thì hiện danh sách riêng có ô tìm ở trên cùng (gõ không dấu vẫn
// khớp, giữ nhóm optgroup). Chọn xong gán select.value và phát sự kiện change như chọn bình thường.
const SS_MIN = 8;
const ssFold = t => String(t || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/g, "d").replace(/Đ/g, "D").toLowerCase();
const SS = {box: null, sel: null, rows: [], act: -1};
function ssEligible(sel) {
  return sel && sel.tagName === "SELECT" && !sel.multiple && !sel.disabled && sel.size <= 1 && sel.options.length >= SS_MIN &&
         !sel.hasAttribute("data-nosearch");
}
function ssClose(focus = true) {
  if (!SS.box) return;
  SS.box.remove(); SS.box = null;
  const s = SS.sel; SS.sel = null; SS.rows = []; SS.act = -1;
  if (focus && s) s.focus({preventScroll: true});
}
function ssPick(i) {
  const r = SS.rows[i], s = SS.sel;
  if (!r || r.disabled || !s) return;
  const changed = s.value !== r.value || s.selectedIndex !== r.index;
  s.selectedIndex = r.index;
  ssClose();
  if (changed) { s.dispatchEvent(new Event("input", {bubbles: true})); s.dispatchEvent(new Event("change", {bubbles: true})); }
}
function ssSetAct(i, scroll = true) {
  const vis = SS.rows.filter(r => !r.el.hidden && !r.disabled);
  if (!vis.length) { SS.act = -1; return; }
  SS.rows.forEach(r => r.el.classList.remove("act"));
  const r = SS.rows[i] && !SS.rows[i].el.hidden && !SS.rows[i].disabled ? SS.rows[i] : vis[0];
  SS.act = SS.rows.indexOf(r);
  r.el.classList.add("act");
  if (scroll) r.el.scrollIntoView({block: "nearest"});
}
function ssMove(d) {
  const vis = SS.rows.map((r, i) => i).filter(i => !SS.rows[i].el.hidden && !SS.rows[i].disabled);
  if (!vis.length) return;
  const k = vis.indexOf(SS.act);
  ssSetAct(vis[k < 0 ? 0 : Math.max(0, Math.min(vis.length - 1, k + d))]);
}
function ssFilter(q) {
  const f = ssFold(q.trim());
  const words = f.split(/\s+/).filter(Boolean);
  let shown = 0;
  for (const r of SS.rows) {
    const ok = !words.length || words.every(w => r.key.includes(w));
    r.el.hidden = !ok; shown += ok;
  }
  SS.box.querySelectorAll(".ss-grp").forEach(g => {
    let n = g.nextElementSibling, any = false;
    while (n && !n.classList.contains("ss-grp")) { if (!n.hidden && n.classList.contains("ss-opt")) any = true; n = n.nextElementSibling; }
    g.hidden = !any;
  });
  SS.box.querySelector(".ss-empty").hidden = shown > 0;
  ssSetAct(words.length ? -1 : SS.act);
}
function ssOpen(sel) {
  ssClose(false);
  SS.sel = sel;
  const box = document.createElement("div");
  box.className = "ss-pop";
  box.innerHTML = `<input class="ss-q" type="text" placeholder="🔍 Tìm…" autocomplete="off"><div class="ss-list"></div><div class="ss-empty muted" hidden>Không có lựa chọn khớp</div>`;
  const list = box.querySelector(".ss-list");
  let grp = null;
  [...sel.options].forEach((o, index) => {
    if (o.hidden) return;
    const g = o.parentElement.tagName === "OPTGROUP" ? o.parentElement : null;
    if (g !== grp) {
      grp = g;
      if (g) { const h = document.createElement("div"); h.className = "ss-grp"; h.textContent = g.label; list.appendChild(h); }
    }
    const el = document.createElement("div");
    el.className = "ss-opt" + (g ? " in-grp" : "") + (o.disabled ? " dis" : "") + (index === sel.selectedIndex ? " cur" : "");
    el.textContent = o.textContent;
    if (o.title) el.title = o.title;
    const row = {el, index, value: o.value, disabled: o.disabled, key: ssFold(`${o.textContent} ${g ? g.label : ""} ${o.value}`)};
    el.onmousedown = e => e.preventDefault();
    el.onclick = () => ssPick(SS.rows.indexOf(row));
    el.onmousemove = () => { if (SS.act !== SS.rows.indexOf(row)) ssSetAct(SS.rows.indexOf(row), false); };
    SS.rows.push(row);
    list.appendChild(el);
  });
  document.body.appendChild(box);
  SS.box = box;
  // vị trí: ngay dưới (hoặc trên nếu không đủ chỗ) thanh chọn
  const r = sel.getBoundingClientRect(), vh = window.innerHeight, vw = window.innerWidth;
  const w = Math.min(Math.max(r.width, 260), vw - 16);
  box.style.width = w + "px";
  box.style.left = Math.max(8, Math.min(r.left, vw - w - 8)) + "px";
  const below = vh - r.bottom - 8, above = r.top - 8;
  const h = Math.min(420, Math.max(below, above));
  list.style.maxHeight = (h - 46) + "px";
  if (below >= Math.min(300, h) || below >= above) box.style.top = (r.bottom + 2) + "px";
  else box.style.bottom = (vh - r.top + 2) + "px";
  const q = box.querySelector(".ss-q");
  q.oninput = () => ssFilter(q.value);
  q.onkeydown = e => {
    if (e.key === "ArrowDown") { e.preventDefault(); ssMove(1); }
    else if (e.key === "ArrowUp") { e.preventDefault(); ssMove(-1); }
    else if (e.key === "PageDown") { e.preventDefault(); ssMove(10); }
    else if (e.key === "PageUp") { e.preventDefault(); ssMove(-10); }
    else if (e.key === "Enter") { e.preventDefault(); ssPick(SS.act); }
    else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); ssClose(); }
    else if (e.key === "Tab") ssClose();
  };
  ssSetAct(SS.rows.findIndex(x => x.index === sel.selectedIndex));
  const cur = SS.rows[SS.act]?.el;
  if (cur) list.scrollTop = cur.offsetTop - list.clientHeight / 2 + cur.offsetHeight / 2;
  q.focus();
}
document.addEventListener("mousedown", e => {
  if (SS.box && !SS.box.contains(e.target)) {
    const same = e.target === SS.sel;
    ssClose(false);
    if (same) { e.preventDefault(); return; }   // bấm lại vào thanh chọn: đóng
  }
  const sel = e.target.closest?.("select");
  if (e.button === 0 && ssEligible(sel)) { e.preventDefault(); sel.focus({preventScroll: true}); ssOpen(sel); }
}, true);
document.addEventListener("keydown", e => {
  const sel = e.target;
  if (SS.box || !ssEligible(sel)) return;
  if ((e.altKey && (e.key === "ArrowDown" || e.key === "ArrowUp")) || e.key === "F4" || e.key === " " || e.key === "Enter") {
    e.preventDefault(); ssOpen(sel);
  }
}, true);
window.addEventListener("resize", () => ssClose(false));
document.addEventListener("scroll", e => { if (SS.box && !SS.box.contains(e.target)) ssClose(false); }, true);
