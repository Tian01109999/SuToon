// SửToon — tab Thumbnail: ghép bối cảnh + nhân vật của phim + chữ (font tiếng Việt) trên canvas 1280×720,
// lưu thành projects/<tên>/thumbnail.jpg (máy chủ: sutoon/thumbnail.py). Dùng chung tiện ích của app.js.
(() => {
const TW = 1280, TH = 720, CHAR_REF = 1100;
const T = {proj: null, info: null, st: null, sel: -1, imgs: {}, ff: {}, fx: new WeakMap(), drag: null,
  guides: null, saveT: null, busy: 0, raf: 0};
const TP = p => `/api/projects/${enc(T.proj)}/thumb${p}`;
const cv = $("#thCanvas"), ctx = cv.getContext("2d");

const BG0 = {loc: null, url: null, w: 0, h: 0, zoom: 1, ox: 0, oy: 0, flip: false, bright: 100, contrast: 105,
  sat: 110, blur: 0, vig: 40, tint: "#000000", tintA: 0};
const PIC0 = {scale: 0.6, rot: 0, flip: false, opacity: 100, outline: "#ffffff", outlineW: 0, glow: 30,
  glowColor: "#000000", sil: false, silColor: "#000000"};
const TEXT0 = {type: "text", text: "TIÊU ĐỀ", font: "BeVietnamPro-Black", weight: 900, size: 96, color: "#ffd400",
  grad: false, color2: "#ff7a00", accent: "#ff3b30", stroke: "#000000", strokeW: 10, stroke2: "#ffffff",
  stroke2W: 0, shadow: 70, shColor: "#000000", shBlur: 14, shX: 4, shY: 6, box: false, boxColor: "#c8102e",
  boxA: 100, boxPad: 16, boxR: 10, spacing: 0, lineH: 1.05, align: "center", upper: true, italic: false, rot: 0,
  opacity: 100};
const PRESETS = [
  {name: "Vàng viền đen", s: {font: "BeVietnamPro-Black", weight: 900, color: "#ffd400", grad: false, stroke: "#000000", strokeW: 10, stroke2W: 0, shadow: 70, box: false, upper: true}},
  {name: "Trắng viền đỏ", s: {font: "Anton", weight: 400, color: "#ffffff", grad: false, stroke: "#c8102e", strokeW: 9, stroke2W: 0, shadow: 60, box: false, upper: true}},
  {name: "Hai lớp viền", s: {font: "Montserrat-VF", weight: 900, color: "#ffe600", grad: false, stroke: "#000000", strokeW: 7, stroke2: "#ffffff", stroke2W: 6, shadow: 50, box: false, upper: true}},
  {name: "Nền đỏ chữ vàng", s: {font: "Oswald-VF", weight: 700, color: "#ffd400", grad: false, strokeW: 0, stroke2W: 0, box: true, boxColor: "#b3001b", boxA: 100, boxPad: 14, boxR: 8, shadow: 40, upper: true}},
  {name: "Vàng kim cổ", s: {font: "PlayfairDisplay-VF", weight: 900, grad: true, color: "#fff4b8", color2: "#c58a1c", stroke: "#3b1d00", strokeW: 6, stroke2W: 0, shadow: 70, box: false, upper: true}},
  {name: "Sử thi", s: {font: "GrenzeGotisch-VF", weight: 800, grad: true, color: "#ffe1a1", color2: "#d0452c", stroke: "#1a0d05", strokeW: 6, stroke2W: 0, shadow: 70, box: false, upper: false}},
  {name: "Thư pháp", s: {font: "Charm-Bold", weight: 700, color: "#ffffff", grad: false, strokeW: 0, stroke2W: 0, shadow: 95, shBlur: 18, box: false, upper: false}},
  {name: "Lửa", s: {font: "Bangers", weight: 400, grad: true, color: "#ffef5a", color2: "#ff3d00", stroke: "#2b0000", strokeW: 8, stroke2W: 0, shadow: 60, box: false, upper: true}},
  {name: "Băng đen chữ trắng", s: {font: "BarlowCondensed-Black", weight: 900, color: "#ffffff", grad: false, strokeW: 0, stroke2W: 0, box: true, boxColor: "#000000", boxA: 85, boxPad: 14, boxR: 4, shadow: 0, upper: true}},
  {name: "Viết tay vàng", s: {font: "Pattaya", weight: 400, color: "#ffd400", grad: false, stroke: "#000000", strokeW: 7, stroke2W: 0, shadow: 60, box: false, upper: false}},
];
const SWATCH = ["#ffffff", "#000000", "#ffd400", "#ff7a00", "#ff3b30", "#c8102e", "#8b0000", "#22c55e", "#00b4ff",
  "#1e3a8a", "#7c3aed", "#f5e6c8", "#d9a441"];

// ------------------------------------------------------------------ tiện ích
const msg = s => { $("#thMsg").textContent = s || ""; };
const busy = d => { T.busy = Math.max(0, T.busy + d); $("#thBusy").hidden = !T.busy; };
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const SX = it => it.type === "text" ? 1 : (it.sx || 1);   // chữ không bao giờ bị kéo méo
const SY = it => it.type === "text" ? 1 : (it.sy || 1);
const textMargin = it => Math.max(it.box ? it.boxPad : 0, (it.strokeW || 0) + (it.stroke2W || 0)) + 4;
const fonts = () => abc(T.info?.fonts?.fonts || []);
const fontOf = id => fonts().find(f => f.id === id) || fonts()[0];
const fam = id => "thf_" + id;
function hexA(h, a) {
  const n = parseInt((h || "#000000").slice(1), 16);
  return `rgba(${n >> 16 & 255},${n >> 8 & 255},${n & 255},${a})`;
}
function registerFonts() {
  for (const f of fonts()) {
    if (T.ff[f.id]) continue;
    const ff = new FontFace(fam(f.id), `url(${f.url})`, {weight: f.weight});
    document.fonts.add(ff);
    T.ff[f.id] = {ff, p: null};
  }
}
function ensureFont(id) {
  const f = fontOf(id), o = f && T.ff[f.id];
  if (!o) return Promise.resolve();
  if (!o.p) o.p = o.ff.load().catch(() => null);
  return o.p;
}
const fontReady = id => { const f = fontOf(id); return f && T.ff[f.id]?.ff.status === "loaded"; };
function img(url) {
  if (!url) return null;
  let o = T.imgs[url];
  if (!o) {
    o = T.imgs[url] = new Image();
    o.onload = redraw;
    o.onerror = () => { o.bad = true; onImgError(url); };
    o.src = url;
  }
  return o.complete && o.naturalWidth ? o : null;
}
const imgReady = url => new Promise(res => {
  const o = T.imgs[url] || (img(url), T.imgs[url]);
  if (o.complete) return res();
  o.addEventListener("load", res, {once: true});
  o.addEventListener("error", res, {once: true});
});
function onImgError(url) {   // ảnh lớp nhân vật bị xoá khỏi cache: vẽ lại
  for (const it of T.st?.items || []) {
    if (it.type === "char" && it.url === url) refetchChar(it);
    if (it.type === "prop" && it.url === url) refetchProp(it);
  }
  if (T.st?.bg.url === url && (T.st.bg.asset || T.st.bg.loc)) setBg(T.st.bg.asset ? {asset: T.st.bg.asset} : {location: T.st.bg.loc});
}

// ------------------------------------------------------------------ vẽ
function redraw() {
  if (T.raf) return;
  T.raf = requestAnimationFrame(() => { T.raf = 0; draw(); });
}
function draw() {
  if (!T.st) { ctx.fillStyle = "#0f0c0a"; ctx.fillRect(0, 0, TW, TH); return; }
  drawScene(ctx);
  const mini = $("#thMini");
  mini.getContext("2d").drawImage(cv, 0, 0, mini.width, mini.height);
  drawOverlay(ctx);
}
function drawScene(g) {
  g.save();
  g.setTransform(1, 0, 0, 1, 0, 0);
  g.fillStyle = "#000";
  g.fillRect(0, 0, TW, TH);
  const b = T.st.bg, im = img(b.url);
  if (im) {
    const sc = Math.max(TW / b.w, TH / b.h) * b.zoom * (1 + (b.blur ? 6 * b.blur / TW : 0));
    g.save();
    g.filter = `brightness(${b.bright}%) contrast(${b.contrast}%) saturate(${b.sat}%)` + (b.blur ? ` blur(${b.blur}px)` : "");
    g.translate(TW / 2 + b.ox, TH / 2 + b.oy);
    if (b.flip) g.scale(-1, 1);
    g.drawImage(im, -b.w * sc / 2, -b.h * sc / 2, b.w * sc, b.h * sc);
    g.restore();
  }
  if (b.tintA) { g.fillStyle = hexA(b.tint, b.tintA / 100); g.fillRect(0, 0, TW, TH); }
  if (b.vig) {
    const v = g.createRadialGradient(TW / 2, TH / 2, TH * 0.3, TW / 2, TH / 2, TW * 0.72);
    v.addColorStop(0, "rgba(0,0,0,0)");
    v.addColorStop(1, `rgba(0,0,0,${b.vig / 100})`);
    g.fillStyle = v;
    g.fillRect(0, 0, TW, TH);
  }
  for (const it of T.st.items) (it.type === "text" ? drawText : drawPic)(g, it);
  g.restore();
}
// ảnh đã thu phóng + viền + bóng đen (cache theo món)
function picCanvas(it) {
  const im = img(it.url);
  if (!im) return null;
  const dw = Math.max(1, Math.round(it.w * it.scale)), dh = Math.max(1, Math.round(it.h * it.scale));
  const ow = Math.round(it.outlineW || 0), pad = ow + 2;
  const key = [it.url, dw, dh, ow, it.outline, it.sil, it.silColor].join("|");
  let c = T.fx.get(it);
  if (c && c.key === key) return c;
  c = document.createElement("canvas");
  c.width = dw + 2 * pad; c.height = dh + 2 * pad; c.key = key;
  const g = c.getContext("2d");
  const tint = col => {
    const t = document.createElement("canvas");
    t.width = dw; t.height = dh;
    const x = t.getContext("2d");
    x.drawImage(im, 0, 0, dw, dh);
    x.globalCompositeOperation = "source-in";
    x.fillStyle = col;
    x.fillRect(0, 0, dw, dh);
    return t;
  };
  if (ow > 0) {
    const t = tint(it.outline), n = clamp(ow * 3, 16, 48);
    for (let i = 0; i < n; i++) {
      const a = i / n * 2 * Math.PI;
      g.drawImage(t, pad + Math.cos(a) * ow, pad + Math.sin(a) * ow);
    }
  }
  if (it.sil) g.drawImage(tint(it.silColor), pad, pad);
  else g.drawImage(im, pad, pad, dw, dh);
  T.fx.set(it, c);
  return c;
}
function drawPic(g, it) {
  const c = picCanvas(it);
  if (!c) return;
  it._bw = c.width; it._bh = c.height;
  g.save();
  g.translate(it.x, it.y);
  g.rotate((it.rot || 0) * Math.PI / 180);
  g.scale((it.flip ? -1 : 1) * (it.sx || 1), it.sy || 1);
  g.globalAlpha = (it.opacity ?? 100) / 100;
  if (it.glow > 0) { g.shadowColor = hexA(it.glowColor, 0.9); g.shadowBlur = it.glow; }
  g.drawImage(c, -c.width / 2, -c.height / 2);
  g.restore();
}
function textLines(it) {
  let s = String(it.text ?? "");
  if (it.upper) s = s.toLocaleUpperCase("vi");
  return s.split("\n").map(line => {   // *từ* = tô màu nhấn
    const rs = [];
    line.split("*").forEach((p, i) => { if (p) rs.push({t: p, a: i % 2 === 1}); });
    return rs;
  });
}
function setFont(g, it) {
  const f = fontOf(it.font);
  g.font = `${it.italic ? "italic " : ""}${it.weight || f?.default_weight || 700} ${it.size}px "${f ? fam(f.id) : "Segoe UI"}", "Segoe UI"`;
  g.letterSpacing = (it.spacing || 0) + "px";
}
function textBox(g, it) {   // dòng chữ (tự xuống dòng theo bề rộng khung wrapW nếu có) + kích thước
  setFont(g, it);
  const lines = [];
  for (const rs of textLines(it)) {
    const toks = [];
    for (const r of rs) r.t.split(/(\s+)/).forEach(p => { if (p) toks.push({t: p, a: r.a, sp: /^\s+$/.test(p)}); });
    let cur = [], w = 0;
    const push = () => { while (cur.length && cur[cur.length - 1].sp) cur.pop(); lines.push(cur); cur = []; w = 0; };
    for (const tk of toks) {
      tk.w = g.measureText(tk.t).width;
      if (tk.sp && !cur.length) continue;
      if (it.wrapW && !tk.sp && cur.length && w + tk.w > it.wrapW) push();
      cur.push(tk); w += tk.w;
    }
    push();
  }
  const out = lines.map(tks => {   // gộp các mẩu liền nhau cùng màu
    const rs = [];
    for (const tk of tks) {
      const last = rs[rs.length - 1];
      if (last && last.a === tk.a) last.t += tk.t; else rs.push({t: tk.t, a: tk.a});
    }
    rs.forEach(r => { r.w = g.measureText(r.t).width; });
    return {rs, w: rs.reduce((a, r) => a + r.w, 0)};
  });
  const m = g.measureText("ẬỸÂHgyp");
  const lh = it.size * (it.lineH || 1), maxW = Math.max(1, it.wrapW || 0, ...out.map(l => l.w));
  const th = lh * out.length, bh = Math.max(th, it.boxH || 0);
  return {lines: out, lh, maxW, bh, oy: (bh - th) / 2, asc: m.actualBoundingBoxAscent, desc: m.actualBoundingBoxDescent};
}
function drawText(g, it) {
  if (!fontReady(it.font)) ensureFont(it.font).then(redraw);
  g.save();
  const L = textBox(g, it);
  const pad = it.box ? it.boxPad : 0;
  it._bw = L.maxW + 2 * textMargin(it);
  it._bh = L.bh + 2 * textMargin(it);
  g.translate(it.x, it.y);
  g.rotate((it.rot || 0) * Math.PI / 180);
  g.globalAlpha = (it.opacity ?? 100) / 100;
  const shadow = on => {
    if (on && it.shadow > 0) {
      g.shadowColor = hexA(it.shColor, it.shadow / 100);
      g.shadowBlur = it.shBlur; g.shadowOffsetX = it.shX; g.shadowOffsetY = it.shY;
    } else { g.shadowColor = "transparent"; g.shadowBlur = g.shadowOffsetX = g.shadowOffsetY = 0; }
  };
  if (it.box) {
    shadow(true);
    g.fillStyle = hexA(it.boxColor, it.boxA / 100);
    g.beginPath();
    g.roundRect(-L.maxW / 2 - pad, -L.bh / 2 - pad, L.maxW + 2 * pad, L.bh + 2 * pad, it.boxR || 0);
    g.fill();
  }
  const xOf = l => it.align === "left" ? -L.maxW / 2 : it.align === "right" ? L.maxW / 2 - l.w : -l.w / 2;
  const yOf = i => -L.bh / 2 + L.oy + i * L.lh + (L.lh + L.asc - L.desc) / 2;
  const passes = [];
  if (it.stroke2W > 0) passes.push({w: 2 * ((it.strokeW || 0) + it.stroke2W), c: it.stroke2});
  if (it.strokeW > 0) passes.push({w: 2 * it.strokeW, c: it.stroke});
  passes.push(null);
  g.lineJoin = "round";
  g.miterLimit = 2;
  passes.forEach((p, pi) => {
    shadow(pi === 0 && !it.box);
    L.lines.forEach((l, i) => {
      const y = yOf(i);
      let x = xOf(l);
      for (const r of l.rs) {
        if (p) { g.lineWidth = p.w; g.strokeStyle = p.c; g.strokeText(r.t, x, y); }
        else {
          if (r.a) g.fillStyle = it.accent;
          else if (it.grad) {
            const gr = g.createLinearGradient(0, y - L.asc, 0, y + L.desc);
            gr.addColorStop(0, it.color); gr.addColorStop(1, it.color2);
            g.fillStyle = gr;
          } else g.fillStyle = it.color;
          g.fillText(r.t, x, y);
        }
        x += r.w;
      }
    });
  });
  g.restore();
}
function drawOverlay(g) {
  const it = T.st.items[T.sel];
  g.save();
  if (it && it._bw) {
    g.translate(it.x, it.y);
    g.rotate((it.rot || 0) * Math.PI / 180);
    const w = it._bw * SX(it), h = it._bh * SY(it);
    g.strokeStyle = "#ffd400";
    g.lineWidth = 3;
    g.setLineDash([12, 7]);
    g.strokeRect(-w / 2, -h / 2, w, h);
    g.setLineDash([]);
    for (const hd of handles(it)) {   // tay nắm: góc = phóng to đều, cạnh = kéo giãn ngang / dọc
      g.fillStyle = hd.k === "c" ? "#ffd400" : "#ffffff";
      g.strokeStyle = "#000";
      g.lineWidth = 2;
      g.beginPath();
      if (hd.k === "c") g.rect(hd.x - 8, hd.y - 8, 16, 16); else g.arc(hd.x, hd.y, 8, 0, 2 * Math.PI);
      g.fill(); g.stroke();
    }
    g.setTransform(1, 0, 0, 1, 0, 0);
  }
  if (T.guides) {
    g.strokeStyle = "#00e5ff";
    g.lineWidth = 2;
    g.setLineDash([]);
    for (const x of T.guides.xs || []) { g.beginPath(); g.moveTo(x, 0); g.lineTo(x, TH); g.stroke(); }
    for (const y of T.guides.ys || []) { g.beginPath(); g.moveTo(0, y); g.lineTo(TW, y); g.stroke(); }
  }
  if ($("#thBadge").checked) {   // ô thời lượng YouTube (chỉ để canh, không lưu vào ảnh)
    g.setLineDash([]);
    g.fillStyle = "rgba(0,0,0,.82)";
    g.beginPath(); g.roundRect(TW - 112, TH - 56, 96, 40, 6); g.fill();
    g.fillStyle = "#fff"; g.font = "600 26px 'Segoe UI'"; g.letterSpacing = "0px";
    g.textAlign = "center"; g.textBaseline = "middle";
    g.fillText("12:34", TW - 64, TH - 35);
  }
  g.restore();
}

// ------------------------------------------------------------------ chuột / bàn phím
function toCanvas(e) {
  const r = cv.getBoundingClientRect();
  return [(e.clientX - r.left) * TW / r.width, (e.clientY - r.top) * TH / r.height];
}
function local(it, x, y) {
  const a = -(it.rot || 0) * Math.PI / 180, dx = x - it.x, dy = y - it.y;
  return [dx * Math.cos(a) - dy * Math.sin(a), dx * Math.sin(a) + dy * Math.cos(a)];
}
function localS(it, x, y) {   // toạ độ trong lớp, đã bỏ phần kéo giãn
  const [lx, ly] = local(it, x, y);
  return [lx / SX(it), ly / SY(it)];
}
function handles(it) {   // vị trí tay nắm (toạ độ lớp đã xoay, chưa bỏ giãn)
  const w = it._bw * SX(it) / 2, h = it._bh * SY(it) / 2;
  return [{x: -w, y: -h, k: "c"}, {x: w, y: -h, k: "c"}, {x: -w, y: h, k: "c"}, {x: w, y: h, k: "c"},
    {x: -w, y: 0, k: "x"}, {x: w, y: 0, k: "x"}, {x: 0, y: -h, k: "y"}, {x: 0, y: h, k: "y"}];
}
function hitHandle(x, y) {
  const it = T.st?.items[T.sel];
  if (!it || !it._bw) return null;
  const [lx, ly] = local(it, x, y), r = 16 * TW / Math.max(1, cv.getBoundingClientRect().width);
  return handles(it).find(h => Math.abs(lx - h.x) <= r && Math.abs(ly - h.y) <= r) || null;
}
function hit(x, y) {
  const items = T.st?.items || [];
  const inBox = it => { const [lx, ly] = localS(it, x, y); return it._bw && Math.abs(lx) <= it._bw / 2 && Math.abs(ly) <= it._bh / 2; };
  for (let i = items.length - 1; i >= 0; i--) {   // ưu tiên điểm có hình thật (bỏ vùng trong suốt của nhân vật)
    const it = items[i];
    if (!inBox(it)) continue;
    if (it.type === "text") return i;
    const c = T.fx.get(it);
    if (!c) continue;
    let [lx, ly] = localS(it, x, y);
    if (it.flip) lx = -lx;
    const px = Math.floor(lx + c.width / 2), py = Math.floor(ly + c.height / 2);
    try { if (c.getContext("2d").getImageData(px, py, 1, 1).data[3] > 12) return i; } catch (e) { return i; }
  }
  for (let i = items.length - 1; i >= 0; i--) if (inBox(items[i])) return i;
  return -1;
}
cv.addEventListener("pointerdown", e => {
  if (!T.st) return;
  cv.focus();
  const [x, y] = toCanvas(e), hd = hitHandle(x, y);
  if (hd) {   // kéo tay nắm: giãn ngang / dọc hoặc phóng to đều quanh tâm
    const it = T.st.items[T.sel];
    T.drag = {x, y, hd, sx: it.sx || 1, sy: it.sy || 1, size: it.size, scale: it.scale, cx: it.x, cy: it.y,
      wrapW: it.wrapW || 0, boxH: it.boxH || 0, hw: it._bw * SX(it) / 2, hh: it._bh * SY(it) / 2,
      d0: Math.max(4, Math.hypot(hd.x, hd.y)), moved: false};
  } else {
    const i = hit(x, y), it = T.st.items[i];
    if (i !== T.sel) { T.sel = i; renderSel(); }
    T.drag = {x, y, ox: it ? it.x : T.st.bg.ox, oy: it ? it.y : T.st.bg.oy, moved: false};
  }
  cv.setPointerCapture?.(e.pointerId);
  cv.classList.add("drag");
  redraw();
});
cv.addEventListener("pointermove", e => {
  const d = T.drag;
  if (!d) return;
  const [x, y] = toCanvas(e);
  d.moved = true;
  if (d.hd) {
    const it = T.st.items[T.sel], h = d.hd, a = (it.rot || 0) * Math.PI / 180;
    const ca = Math.cos(a), sa = Math.sin(a), rx = x - d.cx, ry = y - d.cy;
    const lx = rx * ca + ry * sa, ly = -rx * sa + ry * ca;   // toạ độ trong lớp lúc bắt đầu kéo
    if (h.k === "x" || h.k === "y") {   // kéo một cạnh: cạnh đối diện đứng yên
      const vert = h.k === "y", sg = Math.sign(vert ? h.y : h.x), half = vert ? d.hh : d.hw;
      const edge = vert ? ly : lx, size = Math.max(24, sg * edge + half);
      const c = sg * (size / 2 - half);   // tâm mới: cạnh đối diện (-sg·half) giữ nguyên
      if (it.type === "text") {
        const m2 = 2 * textMargin(it);
        if (vert) it.boxH = Math.max(0, size - m2); else it.wrapW = Math.max(it.size * 0.8, size - m2);
      } else if (vert) it.sy = clamp(size / it._bh, 0.15, 6);
      else it.sx = clamp(size / it._bw, 0.15, 6);
      it.x = d.cx + (vert ? -sa * c : ca * c);
      it.y = d.cy + (vert ? ca * c : sa * c);
    } else {
      const f = Math.hypot(lx, ly) / d.d0;
      if (it.type === "text") {
        it.size = clamp(Math.round(d.size * f), 10, 400);
        if (d.wrapW) it.wrapW = d.wrapW * f;
        if (d.boxH) it.boxH = d.boxH * f;
      } else it.scale = clamp(d.scale * f, 0.03, 5);
      syncField("size"); syncField("scale");
    }
    syncField("sx"); syncField("sy"); syncField("wrapW"); syncField("boxH");
    redraw();
    return;
  }
  let nx = d.ox + x - d.x, ny = d.oy + y - d.y;
  const it = T.st.items[T.sel];
  if (it) {
    it.x = nx; it.y = ny;
    if (!e.altKey) snap(it); else T.guides = null;   // giữ Alt: kéo tự do, không hít
  } else {
    T.st.bg.ox = nx; T.st.bg.oy = ny;
    clampBg();
  }
  redraw();
});
const endDrag = () => {
  if (!T.drag) return;
  const moved = T.drag.moved;
  T.drag = null; T.guides = null;
  cv.classList.remove("drag");
  if (moved) autosave();
  redraw();
};
cv.addEventListener("pointerup", endDrag);
cv.addEventListener("pointermove", e => {   // con trỏ đổi theo tay nắm
  if (T.drag || !T.st) return;
  const h = hitHandle(...toCanvas(e)), it = T.st.items[T.sel];
  let c = "";
  if (h) {
    const a = ((it.rot || 0) % 180 + 180) % 180, diag = (h.x < 0) === (h.y < 0);
    c = h.k === "x" ? (a > 45 && a < 135 ? "ns-resize" : "ew-resize")
      : h.k === "y" ? (a > 45 && a < 135 ? "ew-resize" : "ns-resize") : (diag ? "nwse-resize" : "nesw-resize");
  }
  cv.style.cursor = c;
});
cv.addEventListener("pointercancel", endDrag);
cv.addEventListener("wheel", e => {
  if (!T.st) return;
  e.preventDefault();
  const [x, y] = toCanvas(e);
  const under = hit(x, y);
  if (under >= 0 && under !== T.sel) { T.sel = under; renderSel(); }
  const f = Math.pow(1.06, e.deltaY < 0 ? 1 : -1), it = T.st.items[T.sel];
  if (!it) { T.st.bg.zoom = clamp(T.st.bg.zoom * f, 1, 4); clampBg(); renderBgCtl(); }
  else if (it.type === "text") it.size = clamp(Math.round(it.size * f), 10, 400);
  else it.scale = clamp(it.scale * f, 0.03, 5);
  syncField("size"); syncField("scale");
  redraw();
  autosave();
}, {passive: false});
cv.addEventListener("dblclick", () => { const ta = $("#thProps textarea"); if (ta) { ta.focus(); ta.select(); } });
cv.addEventListener("keydown", e => {
  const it = T.st?.items[T.sel];
  if (!it) return;
  const step = e.shiftKey ? 10 : 2;
  if (e.key === "Delete" || e.key === "Backspace") removeSel();
  else if (e.key === "ArrowLeft") it.x -= step;
  else if (e.key === "ArrowRight") it.x += step;
  else if (e.key === "ArrowUp") it.y -= step;
  else if (e.key === "ArrowDown") it.y += step;
  else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "d") dupSel();
  else return;
  e.preventDefault();
  redraw();
  autosave();
});
function bbox(it) {   // khung bao trên ảnh (đã xoay, lật, giãn)
  const w = (it._bw || 0) * SX(it) / 2, h = (it._bh || 0) * SY(it) / 2, a = (it.rot || 0) * Math.PI / 180;
  const ex = Math.abs(w * Math.cos(a)) + Math.abs(h * Math.sin(a)), ey = Math.abs(w * Math.sin(a)) + Math.abs(h * Math.cos(a));
  return {l: it.x - ex, r: it.x + ex, t: it.y - ey, b: it.y + ey, cx: it.x, cy: it.y};
}
function snap(it) {   // hít vào tâm khung, tâm / mép các nhân vật khác; hiện đường gióng
  const b = bbox(it), R = 9, chars = T.st.items.filter(o => o !== it && o.type === "char" && o._bw);
  const xs = [TW / 2, ...chars.flatMap(o => { const q = bbox(o); return [q.cx, q.l, q.r]; })];
  const ys = [TH / 2, ...chars.flatMap(o => { const q = bbox(o); return [q.cy, q.t, q.b]; })];
  const best = (mine, cands) => {
    let m = null;
    for (const v of mine) for (const c of cands) if (Math.abs(c - v) < R && (!m || Math.abs(c - v) < Math.abs(m.d))) m = {d: c - v, at: c};
    return m;
  };
  const mx = best([b.cx, b.l, b.r], xs), my = best([b.cy, b.t, b.b], ys);
  if (mx) it.x += mx.d;
  if (my) it.y += my.d;
  T.guides = {xs: mx ? [mx.at] : [], ys: my ? [my.at] : []};
}
function alignTo(it, how, o) {   // căn theo khung (o = null) hoặc theo nhân vật o
  const b = bbox(it), hw = (b.r - b.l) / 2, hh = (b.b - b.t) / 2;
  if (!o) {
    if (how !== "v") it.x = TW / 2;
    if (how !== "h") it.y = TH / 2;
    return;
  }
  const q = bbox(o), gap = 12;
  if (how === "center") it.x = q.cx;
  else if (how === "middle") { it.x = q.cx; it.y = q.cy; }
  else if (how === "above") { it.x = q.cx; it.y = Math.max(hh, q.t - gap - hh); }
  else if (how === "left") { it.x = q.l - gap - hw; it.y = q.cy; }
  else if (how === "right") { it.x = q.r + gap + hw; it.y = q.cy; }
  else if (how === "feet") it.y = q.b - hh;
}
function clampBg() {
  const b = T.st.bg;
  if (!b.w) return;
  const sc = Math.max(TW / b.w, TH / b.h) * b.zoom;
  const mx = Math.max(0, (b.w * sc - TW) / 2), my = Math.max(0, (b.h * sc - TH) / 2);
  b.ox = clamp(b.ox, -mx, mx); b.oy = clamp(b.oy, -my, my);
}
new ResizeObserver(() => {
  const st = $(".th-stage"), s = Math.min((st.clientWidth - 8) / TW, (st.clientHeight - 8) / TH);
  if (s > 0) { cv.style.width = TW * s + "px"; cv.style.height = TH * s + "px"; }
}).observe($(".th-stage"));
$("#thBadge").onchange = redraw;

// ------------------------------------------------------------------ thêm / sửa lớp
async function setBg(sel) {   // {location: id bối cảnh của phim} hoặc {asset: id bối cảnh trong kho}
  busy(1);
  try {
    const r = await api(TP("/bg"), sel);
    Object.assign(T.st.bg, {loc: r.location, asset: r.asset, name: r.name, url: r.url, w: r.w, h: r.h});
    clampBg();
    renderLocBtn();
  } catch (e) { msg("⚠ " + e.message); }
  busy(-1);
  redraw();
}
function renderLocBtn() {
  const b = T.st?.bg, it = b && (S.lib?.locations || []).find(x => x.id === b.asset);
  const film = b && T.info?.suggest.locations.find(l => l.asset === b.asset);
  $("#thLoc .im").style.backgroundImage = it ? `url('${it.thumb}${it.ai ? "?v=" + (it.v || "") : ""}')` : "";
  $("#thLoc .nm").innerHTML = b?.asset ? `${esc(film?.name || it?.label || b.name || b.asset)}${film && it ? ` <small>· ${esc(it.label)}</small>` : ""}`
    : "Chọn bối cảnh…";
}
async function addChar(c, quiet) {
  busy(1);
  try {
    const r = await api(TP("/char"), {id: c.id, asset: c.asset, name: c.name, action: c.action, expression: c.expression,
      mount: c.mount, prop: c.prop, split: true});
    const scale = Math.min(TH * 0.85 / CHAR_REF, TH * 0.95 / r.h, TW * 0.6 / r.w);
    const it = {type: "char", id: r.id, asset: r.asset, name: r.name, action: r.action, expression: r.expression, mount: r.mount || "",
      prop: "", url: r.url, w: r.w, h: r.h, lying: r.lying, ...PIC0, scale, x: TW / 2, y: 0};
    it.y = TH - r.h * scale / 2 + r.h * scale * 0.03;
    T.st.items.push(it);
    if (r.prop_layer) T.st.items.push(propItem(it, r.prop_layer));   // đồ cầm: lớp riêng ngay trên nhân vật
    if (!quiet) { T.sel = T.st.items.indexOf(it); renderSel(); autosave(); }
    await Promise.all([it.url, r.prop_layer?.url].filter(Boolean).map(imgReady));
    return it;
  } catch (e) { msg("⚠ " + e.message); return null; }
  finally { busy(-1); redraw(); }
}
async function refetchChar(it) {
  busy(1);
  try {
    const r = await api(TP("/char"), {id: it.id, asset: it.asset, name: it.name, action: it.action,
      expression: it.expression, mount: it.mount, prop: it.prop, split: true});
    const bottom = it.y + it.h * it.scale * (it.sy || 1) / 2;
    Object.assign(it, {id: r.id, asset: r.asset, name: r.name, url: r.url, w: r.w, h: r.h, lying: r.lying, prop: ""});
    it.y = bottom - r.h * it.scale * (it.sy || 1) / 2;
    if (r.prop_layer) {
      const p = propItem(it, r.prop_layer);
      T.st.items.splice(T.st.items.indexOf(it) + 1, 0, p);
      await imgReady(p.url);
      if (T.st.items[T.sel] === it) renderProps();
    }
    await imgReady(it.url);
    autosave();
  } catch (e) { msg("⚠ " + e.message); }
  busy(-1);
  redraw();
}
const propLabel = id => (S.lib?.props || []).find(x => x.id === id)?.label || id;
function propItem(ch, pl) {   // lớp đạo cụ đặt đúng chỗ tay nhân vật (theo cỡ, lật, xoay, giãn của nhân vật)
  const s = ch.scale, a = (ch.rot || 0) * Math.PI / 180;
  const dx = pl.dx * s * (ch.flip ? -1 : 1) * (ch.sx || 1), dy = pl.dy * s * (ch.sy || 1);
  return {type: "prop", prop: pl.prop, name: "Đạo cụ: " + propLabel(pl.prop), url: pl.url, w: pl.w, h: pl.h, ...PIC0,
    outline: ch.outline, outlineW: ch.outlineW, glow: ch.glow, glowColor: ch.glowColor, opacity: ch.opacity,
    sil: ch.sil, silColor: ch.silColor, scale: s, sx: ch.sx || 1, sy: ch.sy || 1, flip: ch.flip, rot: ch.rot || 0,
    x: ch.x + dx * Math.cos(a) - dy * Math.sin(a), y: ch.y + dx * Math.sin(a) + dy * Math.cos(a), _pl: pl, _ch: ch};
}
async function addProp(id) {
  if (!T.st || !id) return;
  busy(1);
  try {
    const r = await api(TP("/prop"), {prop: id});
    const ch = T.st.items.find(i => i.type === "char");
    const scale = ch ? ch.scale : TH * 0.85 / CHAR_REF;
    const it = {type: "prop", prop: r.prop, name: "Đạo cụ: " + propLabel(r.prop), url: r.url, w: r.w, h: r.h, ...PIC0,
      glow: 0, scale, x: TW / 2, y: TH / 2};
    T.st.items.push(it);
    T.sel = T.st.items.length - 1;
    await imgReady(it.url);
    renderSel(); autosave();
  } catch (e) { msg("⚠ " + e.message); }
  busy(-1);
  redraw();
}
async function refetchProp(it) {   // ảnh lớp đạo cụ bị xoá khỏi cache: vẽ lại
  try {
    const r = await api(TP("/prop"), {prop: it.prop});
    Object.assign(it, {url: r.url, w: r.w, h: r.h});
    await imgReady(it.url);
    autosave();
  } catch (e) { msg("⚠ " + e.message); }
  redraw();
}
async function addText(style, text) {
  const it = {...TEXT0, ...(style || {}), text: text || "TIÊU ĐỀ", x: TW / 2, y: TH * 0.2};
  await ensureFont(it.font);
  T.st.items.push(it);
  T.sel = T.st.items.length - 1;
  renderSel(); redraw(); autosave();
  return it;
}
function fitText(it, maxW) {
  const g = document.createElement("canvas").getContext("2d");
  for (let k = 0; k < 40 && textBox(g, it).maxW + 2 * ((it.strokeW || 0) + (it.stroke2W || 0) + (it.box ? it.boxPad : 0)) > maxW; k++)
    it.size = Math.max(14, Math.floor(it.size * 0.94));
  return textBox(g, it);
}
function wrapN(s, per) {   // tiêu đề dài: tách nhiều dòng gần bằng nhau (~per ký tự / dòng)
  const w = s.trim().split(/\s+/);
  const n = Math.max(1, Math.min(w.length, Math.round(s.length / per)));
  const target = s.length / n, out = [];
  let cur = "";
  for (const x of w) {
    if (cur && (cur + " " + x).length > target + 3 && out.length < n - 1) { out.push(cur); cur = x; }
    else cur = cur ? cur + " " + x : x;
  }
  out.push(cur);
  return out.join("\n");
}
function removeSel() {
  if (T.sel < 0) return;
  T.st.items.splice(T.sel, 1);
  T.sel = -1;
  renderSel(); renderLeft(); redraw(); autosave();
}
function dupSel() {
  const it = T.st.items[T.sel];
  if (!it) return;
  const c = JSON.parse(JSON.stringify(it, (k, v) => k.startsWith("_") ? undefined : v));
  c.x += 30; c.y += 30;
  T.st.items.splice(T.sel + 1, 0, c);
  T.sel++;
  renderSel(); redraw(); autosave();
}
function moveSel(d) {
  const i = T.sel, j = i + d, a = T.st.items;
  if (i < 0 || j < 0 || j >= a.length) return;
  [a[i], a[j]] = [a[j], a[i]];
  T.sel = j;
  renderSel(); redraw(); autosave();
}

// ------------------------------------------------------------------ bố cục gợi ý
async function autoLayout() {
  const sg = T.info.suggest;
  T.st = {v: 1, bg: {...BG0}, items: []};
  T.sel = -1;
  if (sg.location) await setBg({location: sg.location});
  const on = sg.characters.filter(c => c.on).slice(0, 2);
  for (let i = 0; i < on.length; i++) {
    const it = await addChar(on[i], true);
    if (!it) continue;
    // chữ bên trái, nhân vật bên phải: chính ở mép phải quay vào giữa, phụ nhỏ hơn đứng sau
    const bottom = it.y + it.h * it.scale / 2;
    if (i === 0) { it.x = TW * 0.8; it.flip = true; }
    else { it.scale *= 0.85; it.x = TW * 0.6; }
    it.y = bottom - it.h * it.scale / 2;
    for (const p of T.st.items) if (p._ch === it) Object.assign(p, propItem(it, p._pl));   // đồ cầm theo tay
  }
  const groups = [];            // nhân vật chính vẽ trên cùng (đồ cầm luôn ngay trên người cầm)
  for (const x of T.st.items) if (x._ch && groups.length) groups[groups.length - 1].push(x); else groups.push([x]);
  T.st.items = groups.reverse().flat();
  const parts = String(sg.title || "").split(/\s+[–—-]\s+/).filter(Boolean);
  const main = parts.length > 1 ? parts[parts.length - 1] : (parts[0] || "TIÊU ĐỀ");
  const sub = parts.length > 1 ? parts[0] : "";
  const P0 = PRESETS[0].s, P3 = PRESETS[3].s;
  await Promise.all([ensureFont(P0.font), ensureFont(P3.font)]);
  const cx = TW * 0.29, maxW = TW * 0.54;
  const t = {...TEXT0, ...P0, text: wrapN(main, 12), size: 112, x: cx, y: 0};
  const L = fitText(t, maxW);
  let s = null, sl = null;
  if (sub) { s = {...TEXT0, ...P3, text: sub, size: 36, x: cx, y: 0}; sl = fitText(s, maxW); }
  const gap = 18, hs = s ? sl.bh + 2 * s.boxPad + gap : 0, ht = L.bh + 2 * t.strokeW;
  const top = Math.max(30, (TH - hs - ht) / 2 - 20);         // khối chữ giữa theo chiều dọc
  if (s) { s.y = top + sl.bh / 2 + s.boxPad; T.st.items.push(s); }
  t.y = top + hs + ht / 2;
  T.st.items.push(t);
  T.sel = T.st.items.length - 1;
  renderAll();
  autosave();
}

// ------------------------------------------------------------------ bảng điều khiển
const fmt = v => Math.abs(v) >= 10 || Number.isInteger(v) ? Math.round(v) : (+v).toFixed(2);
function F(obj) {   // dựng ô nhập gắn với obj[k]
  const v = k => obj[k];
  return {
    rng: (k, label, min, max, step = 1) => `<div class="th-f"><span>${label}</span><div class="two"><input type="range" data-k="${k}" min="${min}" max="${max}" step="${step}" value="${v(k)}"><span class="val" data-v="${k}">${fmt(v(k))}</span></div></div>`,
    col: (k, label, rk, min = 0, max = 40, sw = false) => `<div class="th-f"><span>${label}</span><div class="two"><input type="color" data-k="${k}" value="${v(k)}">${rk ? `<input type="range" data-k="${rk}" min="${min}" max="${max}" value="${v(rk)}"><span class="val" data-v="${rk}">${fmt(v(rk))}</span>` : ""}</div></div>` + (sw ? `<div class="th-swatch">${SWATCH.map(c => `<i style="background:${c}" data-sw="${k}" data-c="${c}" title="${c}"></i>`).join("")}</div>` : ""),
    chk: (k, label) => `<label class="th-f"><span>${label}</span><span><input type="checkbox" data-k="${k}" ${v(k) ? "checked" : ""}></span></label>`,
    sel: (k, label, html) => `<div class="th-f"><span>${label}</span><select data-k="${k}">${html}</select></div>`,
  };
}
const CHAR_KEYS = new Set(["action", "expression", "mount", "prop"]);
function bind(box, obj, after) {
  $$("[data-k]", box).forEach(el => {
    const h = () => {
      const k = el.dataset.k;
      const val = el.type === "checkbox" ? el.checked : (el.type === "range" || el.type === "number") ? +el.value : el.value;
      obj[k] = val;
      const lab = $(`[data-v="${k}"]`, box);
      if (lab) lab.textContent = fmt(val);
      if (after) after(k, el);
      redraw();
      autosave();
    };
    el.addEventListener(el.tagName === "SELECT" || el.type === "checkbox" ? "change" : "input", h);
  });
  $$("[data-sw]", box).forEach(el => el.onclick = () => {
    const k = el.dataset.sw, inp = $(`input[data-k="${k}"]`, box);
    obj[k] = el.dataset.c;
    if (inp) inp.value = el.dataset.c;
    redraw(); autosave();
  });
}
function syncField(k) {   // cập nhật ô nhập khi đổi bằng chuột (lăn chuột)
  const it = T.st?.items[T.sel], box = $("#thProps");
  if (!it || it[k] === undefined) return;
  const el = $(`[data-k="${k}"]`, box), lab = $(`[data-v="${k}"]`, box);
  if (el) el.value = it[k];
  if (lab) lab.textContent = fmt(it[k]);
}
function renderBgCtl() {
  const b = T.st?.bg, box = $("#thBgCtl");
  if (!b) { box.innerHTML = ""; return; }
  const f = F(b);
  box.innerHTML = f.rng("zoom", "Phóng to", 1, 4, 0.01) + f.rng("bright", "Độ sáng", 30, 200) + f.rng("contrast", "Tương phản", 50, 180)
    + f.rng("sat", "Độ rực màu", 0, 220) + f.rng("blur", "Làm mờ", 0, 20) + f.rng("vig", "Tối 4 góc", 0, 95)
    + f.col("tint", "Phủ màu", "tintA", 0, 90) + f.chk("flip", "Lật ngang")
    + `<div class="th-hint">Bấm vào chỗ trống trên ảnh rồi kéo để dời nền.</div>`;
  bind(box, b, k => { if (k === "zoom") clampBg(); });
}
function renderLeft() {   // gợi ý nhân vật: xếp theo số câu thoại ×2 + số shot (máy chủ: thumbnail.suggest)
  const box = $("#thSuggest"), cs = (T.info?.suggest.characters || []).filter(c => c.shots || c.lines);
  const on = new Set((T.st?.items || []).filter(i => i.type === "char").map(i => i.asset));
  box.innerHTML = cs.slice(0, 12).map((c, i) => {
    const li = (S.lib?.characters || []).find(x => x.id === c.asset);
    return `<button data-sug="${i}" class="${on.has(c.asset) ? "on" : ""}" title="${esc(c.name)}: ${c.shots} shot, ${c.lines} câu thoại — bấm để thêm vào thumbnail">
      <span class="im" style="background-image:url('${li ? li.thumb + (li.ai ? "?v=" + (li.v || "") : "") : ""}')"></span>
      <span class="nm">${esc(c.name)}</span><span class="ct">${c.shots} shot · ${c.lines} thoại</span></button>`;
  }).join("") || `<span class="muted small">Phim chưa có nhân vật nào xuất hiện trong shot.</span>`;
  $$("[data-sug]", box).forEach(b => b.onclick = async () => {
    if (!T.st) return;
    const it = await addChar(cs[+b.dataset.sug]);
    if (it) renderLeft();
  });
}
function renderSel() {
  const bar = $("#thSelBar"), it = T.st?.items[T.sel];
  if (!it) {
    bar.innerHTML = `<span class="muted">Đang chọn <b>Nền</b> — kéo để dời, lăn chuột để phóng to. Bấm vào nhân vật / chữ để sửa.</span>`;
  } else {
    const nm = it.type === "char" || it.type === "prop" ? it.name : it.type === "text" ? "Chữ: " + String(it.text).replace(/\n/g, " ").slice(0, 24) : "Ảnh";
    bar.innerHTML = `<span class="muted small">Đang chọn</span> <b>${esc(nm)}</b><span class="sep"></span>
      <button data-a="up" title="Vẽ đè lên các lớp khác">▲ Lên lớp</button>
      <button data-a="down" title="Nằm dưới các lớp khác">▼ Xuống lớp</button>
      <button data-a="flip" title="Lật ngang">⇋ Lật</button>
      <button data-a="center" title="Giữa theo chiều ngang của khung">↔ Giữa ngang</button>
      <button data-a="vcenter" title="Giữa theo chiều dọc của khung">↕ Giữa dọc</button>
      <button data-a="mid" title="Chính giữa khung">⊕ Chính giữa</button>
      ${T.st.items.some(o => o !== it && o.type === "char") ? `<select data-align title="Căn lớp này theo một nhân vật trên thumbnail">
        <option value="">Căn theo nhân vật…</option>${T.st.items.map((o, j) => o !== it && o.type === "char" ? `<optgroup label="${esc(o.name)}">
          ${[["center", "Thẳng giữa"], ["middle", "Chính giữa người"], ["above", "Trên đầu"], ["left", "Bên trái"], ["right", "Bên phải"], ["feet", "Bằng chân"]]
            .map(([k, l]) => `<option value="${j}:${k}">${l} ${esc(o.name)}</option>`).join("")}</optgroup>` : "").join("")}</select>` : ""}
      <button data-a="dup" title="Nhân bản (Ctrl+D)">⧉ Nhân bản</button>
      <button data-a="del" class="danger" title="Xoá (phím Delete)">🗑 Xoá</button>`;
    const act = {up: () => moveSel(1), down: () => moveSel(-1), dup: dupSel, del: removeSel,
      flip: () => { if (it.type === "text") it.rot = -(it.rot || 0); else it.flip = !it.flip; redraw(); autosave(); renderProps(); },
      center: () => { alignTo(it, "h"); redraw(); autosave(); },
      vcenter: () => { alignTo(it, "v"); redraw(); autosave(); },
      mid: () => { alignTo(it, "both"); redraw(); autosave(); }};
    $$("[data-a]", bar).forEach(b => b.onclick = act[b.dataset.a]);
    const al = $("[data-align]", bar);
    if (al) al.onchange = () => {
      const [j, how] = al.value.split(":");
      al.value = "";
      const o = T.st.items[+j];
      if (!o) return;
      alignTo(it, how, o);
      redraw(); autosave();
    };
  }
  renderProps();
}
function renderProps() {
  const box = $("#thProps"), it = T.st?.items[T.sel];
  if (!it) {
    box.innerHTML = `<h4>Thuộc tính</h4><p class="muted">Bấm vào một nhân vật, chữ hoặc ảnh trên khung để chỉnh.</p>
      <p class="muted small">Mẹo: lăn chuột trên một lớp để phóng to / thu nhỏ; giữ chuột kéo để di chuyển (tự hít vào giữa khung và tâm / mép nhân vật, giữ Alt để kéo tự do);
      phím mũi tên để dời từng chút, Delete để xoá, Ctrl+D để nhân bản; bấm đúp vào chữ để sửa nội dung.</p>`;
    return;
  }
  const f = F(it), L = S.lib || {};
  let h = "";
  if (it.type === "char") {
    h += `<div class="grp"><h5>Nhân vật</h5><button data-swap style="width:100%;margin-bottom:6px" title="Thay bằng nhân vật khác trong kho, giữ động tác, vị trí, cỡ">⇄ Đổi nhân vật…</button>`
      + f.sel("action", "Động tác", opts(L.actions || [], it.action))
      + f.sel("expression", "Biểu cảm", opts(abc(L.expressions || [], v => EXPR_VI[v] || v), it.expression, EXPR_VI))
      + f.sel("mount", "Cưỡi", opts([{id: "", label: "(đi bộ)"}, ...(L.mounts || [])], it.mount || ""))
      + f.sel("prop", "Cầm thêm", opts([{id: "", label: "(chọn đồ cho cầm…)"}, ...(L.props || [])], it.prop || ""))
      + `<div class="th-hint">Đồ cầm thành một lớp riêng ngay trên nhân vật: bấm vào nó để kéo, xoay, đổi cỡ hoặc xoá.</div></div>`;
  }
  if (it.type === "text") {
    const fo = fontOf(it.font), wr = String(fo?.weight || "400").split(" ").map(Number);
    const ws = wr.length > 1 ? [100, 200, 300, 400, 500, 600, 700, 800, 900].filter(w => w >= wr[0] && w <= wr[1]) : [wr[0]];
    const groups = T.info.fonts.groups || {};
    h += `<div class="grp"><h5>Nội dung</h5><textarea data-k="text" spellcheck="false">${esc(it.text)}</textarea>
      <div class="th-hint">Enter để xuống dòng. Bọc chữ trong dấu sao, vd <b>*Quang Trung*</b>, để tô màu nhấn.</div></div>
      <div class="grp"><h5>Font chữ</h5><div class="th-fonts">${Object.entries(groups).map(([g, gl]) =>
        `<div class="gl">${esc(gl)}</div>` + fonts().filter(x => x.group === g).map(x =>
          `<button data-font="${esc(x.id)}" class="${x.id === it.font ? "on" : ""}"><span class="smp" style="font-family:'${fam(x.id)}';font-weight:${x.default_weight}">Sử Việt</span><span class="fn">${esc(x.name)}</span></button>`).join("")).join("")}</div>`
      + (ws.length > 1 ? f.sel("weight", "Độ đậm", ws.map(w => `<option value="${w}" ${w === +it.weight ? "selected" : ""}>${w}</option>`).join("")) : "")
      + f.rng("size", "Cỡ chữ", 12, 320) + f.chk("upper", "VIẾT HOA") + f.chk("italic", "Nghiêng")
      + `<div class="th-f"><span>Căn lề</span><div class="th-seg">${[["left", "Trái"], ["center", "Giữa"], ["right", "Phải"]].map(([a, l]) =>
          `<button data-al="${a}" class="${it.align === a ? "on" : ""}">${l}</button>`).join("")}</div></div>`
      + f.rng("spacing", "Giãn chữ", -10, 40) + f.rng("lineH", "Giãn dòng", 0.7, 2, 0.01) + `</div>`
      + `<div class="grp"><h5>Màu chữ</h5>` + f.col("color", "Màu chữ", null, 0, 0, true)
      + f.chk("grad", "Chuyển màu") + (it.grad ? f.col("color2", "Màu dưới") : "")
      + f.col("accent", "Màu nhấn *…*") + `</div>`
      + `<div class="grp"><h5>Viền chữ</h5>` + f.col("stroke", "Viền trong", "strokeW", 0, 40, true)
      + f.col("stroke2", "Viền ngoài", "stroke2W", 0, 40) + `</div>`
      + `<div class="grp"><h5>Bóng đổ</h5>` + f.col("shColor", "Màu bóng", "shadow", 0, 100)
      + f.rng("shBlur", "Độ nhoè", 0, 60) + f.rng("shX", "Lệch ngang", -40, 40) + f.rng("shY", "Lệch dọc", -40, 40) + `</div>`
      + `<div class="grp"><h5>Nền sau chữ</h5>` + f.chk("box", "Có nền") + (it.box ? f.col("boxColor", "Màu nền", "boxA", 0, 100, true)
        + f.rng("boxPad", "Lề trong", 0, 80) + f.rng("boxR", "Bo góc", 0, 60) : "") + `</div>`;
  } else {
    h += `<div class="grp"><h5>Kích thước</h5>` + f.rng("scale", "Cỡ", 0.03, 3, 0.01) + `</div>`
      + `<div class="grp"><h5>Hiệu ứng</h5>` + f.col("outline", "Viền", "outlineW", 0, 30, true)
      + f.col("glowColor", "Bóng mờ", "glow", 0, 80) + f.chk("sil", "Bóng đen (ẩn mặt)")
      + (it.sil ? f.col("silColor", "Màu bóng") : "") + `</div>`;
  }
  if (it.type === "text") {
    if (it.wrapW === undefined) it.wrapW = 0;
    if (it.boxH === undefined) it.boxH = 0;
    h += `<div class="grp"><h5>Chung</h5>` + f.rng("rot", "Xoay", -180, 180)
      + f.rng("wrapW", "Rộng khung chữ", 0, 1280) + f.rng("boxH", "Cao khung chữ", 0, 720)
      + f.rng("opacity", "Độ đậm nhạt", 5, 100)
      + `<div class="th-hint">Kéo chấm tròn cạnh trái/phải để nới / thu vùng chữ (chữ tự xuống dòng, không méo), cạnh trên/dưới để đổi chiều cao vùng; ô vuông ở góc để phóng to chữ. Rộng = 0: không tự xuống dòng.</div></div>`;
  } else {
    if (it.sx === undefined) it.sx = 1;
    if (it.sy === undefined) it.sy = 1;
    h += `<div class="grp"><h5>Chung</h5>` + f.rng("rot", "Xoay", -180, 180) + f.rng("sx", "Giãn ngang", 0.15, 4, 0.01)
      + f.rng("sy", "Giãn dọc", 0.15, 4, 0.01) + f.rng("opacity", "Độ đậm nhạt", 5, 100)
      + `<div class="th-hint">Kéo tay nắm trên khung: cạnh trái/phải giãn ngang, cạnh trên/dưới giãn dọc, góc phóng to đều.</div></div>`;
  }
  box.innerHTML = h;
  bind(box, it, (k, el) => {
    if (CHAR_KEYS.has(k)) refetchChar(it);
    if (["grad", "box", "sil"].includes(k)) renderProps();
    if (k === "text") { const b = $("#thSelBar b"); if (b) b.textContent = "Chữ: " + el.value.replace(/\n/g, " ").slice(0, 24); }
    if (k === "weight") it.weight = +el.value;
  });
  $$("[data-font]", box).forEach(b => b.onclick = async () => {
    const fo = fontOf(b.dataset.font);
    it.font = fo.id;
    it.weight = fo.default_weight;
    await ensureFont(fo.id);
    const sc = $(".th-fonts", box).scrollTop;
    renderProps();
    $(".th-fonts", box).scrollTop = sc;
    redraw(); autosave();
  });
  const sw = $("[data-swap]", box);
  if (sw) sw.onclick = () => pickChar(it.asset, a => {
    const film = filmChar(a);
    Object.assign(it, film ? {id: film.id, asset: a, name: film.name} : {id: null, asset: a, name: libName(a)});
    refetchChar(it).then(renderSel);
  }, "Đổi nhân vật " + it.name);
  $$("[data-al]", box).forEach(b => b.onclick = () => { it.align = b.dataset.al; renderProps(); redraw(); autosave(); });
}
function renderPresets() {
  const box = $("#thPresets");
  box.innerHTML = PRESETS.map((p, i) => `<button data-p="${i}" title="${esc(p.name)}"><canvas width="240" height="84"></canvas></button>`).join("");
  PRESETS.forEach((p, i) => ensureFont(p.s.font).then(() => {
    const c = $(`[data-p="${i}"] canvas`, box), g = c.getContext("2d");
    const bgr = g.createLinearGradient(0, 0, 240, 84);
    bgr.addColorStop(0, "#3d5a73"); bgr.addColorStop(1, "#7a4a2e");
    g.fillStyle = bgr; g.fillRect(0, 0, 240, 84);
    const it = {...TEXT0, ...p.s, text: "Sử Việt", size: 40, x: 120, y: 42};
    fitText(it, 224);
    it.size = Math.min(it.size, 40);
    it.shBlur = Math.min(it.shBlur ?? 14, 8); it.shX = 2; it.shY = 3;
    it.strokeW = Math.min(it.strokeW || 0, 5); it.stroke2W = Math.min(it.stroke2W || 0, 4);
    it.boxPad = Math.min(it.boxPad || 0, 8);
    drawText(g, it);
  }));
  $$("[data-p]", box).forEach(b => b.onclick = async () => {
    const p = PRESETS[+b.dataset.p], it = T.st?.items[T.sel];
    if (!T.st) return;
    await ensureFont(p.s.font);
    if (it && it.type === "text") { Object.assign(it, p.s); renderProps(); redraw(); autosave(); }
    else addText(p.s);
  });
}
function renderSaved() {
  const s = T.info?.saved;
  $("#thSaveAs").hidden = $("#thOpen").hidden = !(HOST && s);
  $("#thDown").hidden = !!HOST || !s;
  if (s) $("#thDown").href = s;
}
function renderAll() {
  renderPropSel();
  renderLeft();
  renderBgCtl();
  renderSel();
  renderSaved();
  renderLocBtn();
  redraw();
}

// ------------------------------------------------------------------ lưu
const clean = () => JSON.parse(JSON.stringify(T.st, (k, v) => k.startsWith("_") ? undefined : v));
function autosave() {
  clearTimeout(T.saveT);
  const proj = T.proj;
  T.saveT = setTimeout(() => { if (T.st && proj === T.proj) api(TP("/save"), {state: clean()}).catch(() => {}); }, 1200);
}
$("#thSave").onclick = async () => {
  if (!T.st) return;
  const b = $("#thSave");
  b.disabled = true;
  try {
    await Promise.all([T.st.bg.url, ...T.st.items.map(i => i.url)].filter(Boolean).map(imgReady));
    await Promise.all(T.st.items.filter(i => i.type === "text").map(i => ensureFont(i.font)));
    const c = document.createElement("canvas");
    c.width = TW; c.height = TH;
    drawScene(c.getContext("2d"));
    clearTimeout(T.saveT);
    const r = await api(TP("/save"), {image: c.toDataURL("image/jpeg", 0.95), state: clean()});
    T.info.saved = r.saved;
    $("#thSaved").textContent = `✔ Đã lưu thumbnail.jpg (${Math.round(r.bytes / 1024)} KB) trong thư mục dự án.`;
    renderSaved();
  } catch (e) { uiError(e.message); }
  b.disabled = false;
};
$("#thSaveAs").onclick = () => host("save-thumb");
$("#thOpen").onclick = () => host("open-thumb");
$("#thLoc").onclick = () => {
  if (!T.st || !S.lib) return;
  const sg = T.info.suggest;
  openAssetPicker({kind: "location", title: "Chọn bối cảnh cho thumbnail", cur: T.st.bg.asset || sg.locations[0]?.asset,
    mark: new Set(sg.locations.map(l => l.asset)),
    onPick: id => { if (id !== T.st.bg.asset) setBg({asset: id}).then(autosave); }});
};
// hộp chọn nhân vật dùng chung với shot: cả kho, nhân vật của phim có ⭐ và xếp lên đầu
const filmChar = a => T.info?.suggest.characters.find(c => c.asset === a);
const libName = a => (S.lib?.characters || []).find(x => x.id === a)?.label || a;
function pickChar(cur, onPick, title) {
  if (!T.st || !S.lib) return;
  openAssetPicker({kind: "character", title, cur,
    mark: new Set(T.info.suggest.characters.map(c => c.asset)), onPick});
}
$("#thAddChar").onclick = () => pickChar(null, a => {
  const film = filmChar(a);
  addChar(film || {id: null, asset: a, name: libName(a), action: "idle", expression: "neutral"});
}, "Thêm nhân vật vào thumbnail");
$("#thAddText").onclick = () => T.st && addText(PRESETS[0].s, "CHỮ MỚI");
$("#thAddProp").onclick = () => addProp($("#thPropSel").value);
function renderPropSel() {
  const sel = $("#thPropSel"), cur = sel.value;
  sel.innerHTML = opts(S.lib?.props || [], cur || (S.lib?.props || [])[0]?.id || "");
}
$("#thAddImg").onclick = () => T.st && $("#thFile").click();
$("#thFile").onchange = async e => {
  const file = e.target.files[0];
  e.target.value = "";
  if (!file) return;
  const data = await new Promise(res => { const fr = new FileReader(); fr.onload = () => res(fr.result); fr.readAsDataURL(file); });
  busy(1);
  try {
    const r = await api(TP("/upload"), {image: data});
    const scale = Math.min(1, TW * 0.4 / r.w, TH * 0.5 / r.h);
    T.st.items.push({type: "img", name: file.name, url: r.url, w: r.w, h: r.h, ...PIC0, glow: 0, scale, x: TW / 2, y: TH / 2});
    T.sel = T.st.items.length - 1;
    await imgReady(r.url);
    renderSel(); autosave();
  } catch (err) { uiError(err.message); }
  busy(-1);
  redraw();
};
$("#thAuto").onclick = async () => {
  if (!T.info) return;
  if (T.st?.items.length && !(await uiConfirm({title: "Xếp lại thumbnail?", icon: "warn",
    message: "Bỏ bố cục hiện tại (nhân vật, chữ, ảnh đã thêm) và xếp lại từ gợi ý.", ok: "Xếp lại"}))) return;
  await autoLayout();
};

// ------------------------------------------------------------------ mở tab
window.thOpen = async function () {
  if (!S.proj) { msg("Chọn hoặc tạo một dự án trước."); return; }
  if (T.proj === S.proj && T.st) { renderAll(); return; }
  T.proj = S.proj; T.st = null; T.sel = -1; T.info = null;
  msg(""); $("#thSaved").textContent = "";
  $("#thBgCtl").innerHTML = $("#thProps").innerHTML = $("#thSelBar").innerHTML = "";
  draw();
  busy(1);
  try {
    const proj = T.proj, info = await api(TP(""));
    if (proj !== T.proj) return;
    T.info = info;
    registerFonts();
    renderLeft();
    renderPresets();
    const st = info.state;
    if (st && st.v === 1 && st.bg && Array.isArray(st.items)) {
      T.st = {...st, bg: {...BG0, ...st.bg}};
      if (T.st.bg.loc && !T.st.bg.asset) T.st.bg.asset = info.suggest.locations.find(l => l.id === T.st.bg.loc)?.asset;
      for (const it of T.st.items) if (it.type === "char" && !it.asset) it.asset = info.suggest.characters.find(c => c.id === it.id)?.asset;
      await Promise.all(T.st.items.filter(i => i.type === "text").map(i => ensureFont(i.font)));
      renderAll();
    } else await autoLayout();
  } catch (e) { msg("⚠ " + e.message); }
  finally { busy(-1); }
};
draw();
})();
