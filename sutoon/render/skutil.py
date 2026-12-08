"""Tiện ích skia dùng chung: màu, paint, đọc/ghi ảnh, font (an toàn với đường dẫn Unicode)."""
from __future__ import annotations

import logging
import unicodedata
from functools import lru_cache
from pathlib import Path

import numpy as np
import skia

from ..paths import FONTS

log = logging.getLogger("storytoon.render")

SAMPLING = skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kLinear)
SAMPLING_FAST = skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kNone)


# ---------------------------------------------------------------- màu
def hex2rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def color(h: str | tuple, a: float = 1.0) -> int:
    if isinstance(h, str):
        r, g, b = hex2rgb(h)
    else:
        r, g, b = h[:3]
    return skia.ColorSetARGB(int(max(0, min(1, a)) * 255), int(r), int(g), int(b))


def mix(c1: str, c2: str, t: float) -> str:
    a, b = hex2rgb(c1), hex2rgb(c2)
    return "#%02x%02x%02x" % tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def shade(c: str, k: float) -> str:
    """k<0: tối đi, k>0: sáng lên (0..1)."""
    return mix(c, "#000000", -k) if k < 0 else mix(c, "#ffffff", k)


def fill(c: str | tuple, a: float = 1.0, **kw) -> skia.Paint:
    return skia.Paint(AntiAlias=True, Color=color(c, a), **kw)


def stroke(c: str | tuple, w: float, a: float = 1.0, **kw) -> skia.Paint:
    return skia.Paint(AntiAlias=True, Color=color(c, a), Style=skia.Paint.kStroke_Style, StrokeWidth=w,
                      StrokeCap=skia.Paint.kRound_Cap, StrokeJoin=skia.Paint.kRound_Join, **kw)


# ---------------------------------------------------------------- path helpers
def union(*paths: skia.Path) -> skia.Path:
    out = skia.Path(paths[0])
    for p in paths[1:]:
        out = skia.Op(out, p, skia.PathOp.kUnion_PathOp)
    return out


def diff(a: skia.Path, b: skia.Path) -> skia.Path:
    return skia.Op(a, b, skia.PathOp.kDifference_PathOp)


def inter(a: skia.Path, b: skia.Path) -> skia.Path:
    return skia.Op(a, b, skia.PathOp.kIntersect_PathOp)


def offset(p: skia.Path, dx: float, dy: float) -> skia.Path:
    q = skia.Path(p)
    q.offset(dx, dy)
    return q


def scaled(p: skia.Path, s: float, cx: float, cy: float, sy: float | None = None) -> skia.Path:
    q = skia.Path(p)
    m = skia.Matrix.Concat(skia.Matrix.Translate(cx, cy),
                           skia.Matrix.Concat(skia.Matrix.Scale(s, s if sy is None else sy), skia.Matrix.Translate(-cx, -cy)))
    q.transform(m)
    return q


def poly(pts, close: bool = True) -> skia.Path:
    p = skia.Path()
    p.moveTo(*pts[0])
    for pt in pts[1:]:
        p.lineTo(*pt)
    if close:
        p.close()
    return p


def smooth(pts, close: bool = True, tension: float = 0.5) -> skia.Path:
    """Đường cong Catmull-Rom qua các điểm -> cubic Bezier."""
    n = len(pts)
    p = skia.Path()
    p.moveTo(*pts[0])
    rng = range(n) if close else range(n - 1)
    for i in rng:
        p0 = pts[(i - 1) % n] if (close or i > 0) else pts[i]
        p1 = pts[i]
        p2 = pts[(i + 1) % n]
        p3 = pts[(i + 2) % n] if (close or i + 2 < n) else p2
        t = tension / 3 * 2
        c1 = (p1[0] + (p2[0] - p0[0]) * t / 2, p1[1] + (p2[1] - p0[1]) * t / 2)
        c2 = (p2[0] - (p3[0] - p1[0]) * t / 2, p2[1] - (p3[1] - p1[1]) * t / 2)
        p.cubicTo(*c1, *c2, *p2)
    if close:
        p.close()
    return p


def circle(x: float, y: float, r: float) -> skia.Path:
    p = skia.Path()
    p.addCircle(x, y, r)
    return p


def oval(x: float, y: float, rx: float, ry: float) -> skia.Path:
    p = skia.Path()
    p.addOval(skia.Rect.MakeLTRB(x - rx, y - ry, x + rx, y + ry))
    return p


def rrect(l: float, t: float, r: float, b: float, rad: float) -> skia.Path:
    p = skia.Path()
    p.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(l, t, r, b), rad, rad))
    return p


def capsule(x1: float, y1: float, x2: float, y2: float, w1: float, w2: float) -> skia.Path:
    """Đoạn chi thuôn với 2 đầu tròn (dùng cho tay/chân để khớp không hở khi xoay)."""
    import math
    dx, dy = x2 - x1, y2 - y1
    ln = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / ln, dx / ln
    body = poly([(x1 + nx * w1 / 2, y1 + ny * w1 / 2), (x2 + nx * w2 / 2, y2 + ny * w2 / 2),
                 (x2 - nx * w2 / 2, y2 - ny * w2 / 2), (x1 - nx * w1 / 2, y1 - ny * w1 / 2)])
    return union(body, circle(x1, y1, w1 / 2), circle(x2, y2, w2 / 2))


# ---------------------------------------------------------------- ảnh
def load_image(path: Path) -> skia.Image | None:
    try:
        data = Path(path).read_bytes()
        img = skia.Image.MakeFromEncoded(skia.Data.MakeWithCopy(data))
        if img is None:
            log.warning("Không đọc được ảnh: %s", path)
            return None
        return img.makeRasterImage()
    except OSError as e:
        log.warning("Không mở được ảnh %s: %s", path, e)
        return None


def save_png(img: skia.Image | np.ndarray, path: Path) -> None:
    """Ghi PNG (RGBA unpremul) — qua PIL để an toàn với đường dẫn Unicode."""
    from PIL import Image as PILImage
    arr = img if isinstance(img, np.ndarray) else to_rgba(img)
    path.parent.mkdir(parents=True, exist_ok=True)
    PILImage.fromarray(arr, "RGBA" if arr.shape[2] == 4 else "RGB").save(path, optimize=False, compress_level=4)


def to_rgba(img: skia.Image) -> np.ndarray:
    return img.toarray(colorType=skia.kRGBA_8888_ColorType, alphaType=skia.kUnpremul_AlphaType)


def from_rgba(arr: np.ndarray) -> skia.Image:
    return skia.Image.fromarray(np.ascontiguousarray(arr), colorType=skia.kRGBA_8888_ColorType,
                                alphaType=skia.kUnpremul_AlphaType)


# ---------------------------------------------------------------- font
_FONT_FILES = {
    "regular": ["BeVietnamPro-Regular.ttf"],
    "semibold": ["BeVietnamPro-SemiBold.ttf", "BeVietnamPro-Bold.ttf"],
    "bold": ["BeVietnamPro-Bold.ttf"],
    "extrabold": ["BeVietnamPro-ExtraBold.ttf", "BeVietnamPro-Bold.ttf"],
}
_WIN_FALLBACK = {
    "regular": ["segoeui.ttf", "arial.ttf"],
    "semibold": ["seguisb.ttf", "segoeuib.ttf", "arialbd.ttf"],
    "bold": ["segoeuib.ttf", "arialbd.ttf"],
    "extrabold": ["seguibl.ttf", "segoeuib.ttf", "arialbd.ttf"],
}


_TF_WEIGHT: dict[int, str] = {}          # uniqueID typeface -> độ đậm (để chọn đúng độ đậm Sarabun cho chữ Thái)


@lru_cache(maxsize=16)
def typeface(weight: str = "bold") -> skia.Typeface:
    cands = [FONTS / f for f in _FONT_FILES.get(weight, _FONT_FILES["bold"])]
    cands += [Path("C:/Windows/Fonts") / f for f in _WIN_FALLBACK.get(weight, _WIN_FALLBACK["bold"])]
    for c in cands:
        if c.exists():
            tf = skia.Typeface.MakeFromData(skia.Data.MakeWithCopy(c.read_bytes()))
            if tf is not None:
                _TF_WEIGHT[tf.uniqueID()] = weight
                return tf
    log.warning("Không tìm thấy font %s — dùng font mặc định", weight)
    return skia.Typeface.MakeDefault()


def font(size: float, weight: str = "bold") -> skia.Font:
    f = skia.Font(typeface(weight), size)
    f.setEdging(skia.Font.Edging.kAntiAlias)
    f.setSubpixel(True)
    return f


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s or "")


# ---------------------------------------------------------------- chữ Thái (Sarabun + sắp chữ)
# Be Vietnam Pro không có chữ Thái. Chuỗi có chữ Thái được vẽ bằng Sarabun cùng cỡ / độ đậm / nghiêng, qua
# TextBlob.MakeFromShapedText (sắp chữ: dấu thanh nâng lên trên nguyên âm trên, dời dấu ở chữ cao…). Chuỗi không có
# chữ Thái đi đúng đường cũ (drawString / measureText) -> hình phim tiếng Việt không đổi một pixel.
_THAI_FILES = {"regular": "Sarabun-Regular.ttf", "semibold": "Sarabun-SemiBold.ttf",
               "bold": "Sarabun-Bold.ttf", "extrabold": "Sarabun-ExtraBold.ttf"}
_THAI_WIN = {"regular": "LeelawUI.ttf", "semibold": "LeelaUIb.ttf", "bold": "LeelaUIb.ttf", "extrabold": "LeelaUIb.ttf"}
THAI_FONT_FILES = tuple(FONTS / f for f in _THAI_FILES.values())


@lru_cache(maxsize=8)
def thai_typeface(weight: str = "bold") -> skia.Typeface:
    for c in (FONTS / _THAI_FILES.get(weight, _THAI_FILES["bold"]),
              Path("C:/Windows/Fonts") / _THAI_WIN.get(weight, "LeelaUIb.ttf")):
        if c.exists():
            tf = skia.Typeface.MakeFromData(skia.Data.MakeWithCopy(c.read_bytes()))
            if tf is not None:
                return tf
    log.warning("Không tìm thấy font tiếng Thái (Sarabun) — chữ Thái có thể hiện ô vuông")
    return typeface(weight)


def _thai_font(f: skia.Font) -> skia.Font:
    weight = _TF_WEIGHT.get(f.getTypeface().uniqueID(), "bold")
    g = skia.Font(thai_typeface(weight), f.getSize(), f.getScaleX(), f.getSkewX())
    g.setEdging(f.getEdging())
    g.setSubpixel(f.isSubpixel())
    g.setEmbolden(f.isEmbolden())
    return g


def _has_thai(s: str) -> bool:
    return bool(s) and any("\u0e00" <= ch <= "\u0e7f" for ch in s)


@lru_cache(maxsize=4096)
def _shaped(s: str, weight: str, size: float, scale_x: float, skew_x: float, embolden: bool):
    g = skia.Font(thai_typeface(weight), size, scale_x, skew_x)
    g.setEdging(skia.Font.Edging.kAntiAlias)
    g.setSubpixel(True)
    g.setEmbolden(embolden)
    blob = skia.TextBlob.MakeFromShapedText(s, g)
    return blob, g.getMetrics().fAscent      # gốc toạ độ blob đã sắp chữ = đỉnh dòng -> cộng ascent (âm)


def make_blob(s: str, f: skia.Font) -> tuple[skia.TextBlob | None, float]:
    """(blob, dy): vẽ bằng drawTextBlob(blob, x, y + dy) với y là baseline."""
    if not _has_thai(s):
        return skia.TextBlob.MakeFromString(s, f), 0.0
    weight = _TF_WEIGHT.get(f.getTypeface().uniqueID(), "bold")
    return _shaped(s, weight, round(f.getSize(), 3), f.getScaleX(), f.getSkewX(), f.isEmbolden())


def measure(f: skia.Font, s: str) -> float:
    """Bề rộng chuỗi (thay f.measureText). Sắp chữ Thái không đổi bước tiến (dấu có bề rộng 0)."""
    if not _has_thai(s):
        return f.measureText(s)
    return _thai_font(f).measureText(s)


def draw_string(c: skia.Canvas, s: str, x: float, y: float, f: skia.Font, paint: skia.Paint) -> None:
    """Thay c.drawString: chuỗi có chữ Thái được sắp chữ + Sarabun."""
    if not _has_thai(s):
        c.drawString(s, x, y, f, paint)
        return
    blob, dy = make_blob(s, f)
    if blob is not None:
        c.drawTextBlob(blob, x, y + dy, paint)


def _wrap_units(text: str) -> tuple[list[str], str]:
    """(đơn vị ngắt dòng, chuỗi gốc): từ theo dấu cách (Việt) hoặc mảnh ICU (Thái)."""
    from .. import lang
    t = nfc(text)
    return (lang.wrap_units(t) if _has_thai(t) else t.split()), t


def _join(units: list[str], text: str) -> str:
    if not _has_thai(text):
        return " ".join(units)
    from .. import lang
    return lang.join_units(units, text)


# ---------------------------------------------------------------- chỗ ngắt dòng hợp lý (tiếng Việt)
_PUNCT = (",", ".", "…", "!", "?", ":", ";", "—", "–", ")", "\"", "”", "»")
# từ mở đầu vế/câu: ngắt TRƯỚC chúng là tự nhiên
_LEAD = {"và", "nhưng", "mà", "thì", "rồi", "khi", "vì", "nên", "để", "còn", "song", "hay", "hoặc", "nếu",
         "dù", "tuy", "bởi", "cho", "nhưng", "lúc", "sau", "trước", "từ", "tại", "ở", "với", "cùng", "theo"}
# từ cần vế sau đi liền: ngắt SAU chúng là gãy câu
_GLUE = {"của", "các", "những", "một", "mọi", "mấy", "với", "cho", "là", "và", "mà", "thì", "đã", "đang",
         "sẽ", "không", "chẳng", "chưa", "rất", "bị", "được", "phải", "vào", "ra", "lên", "xuống", "tới", "đến",
         "ở", "tại", "từ", "về", "theo", "cùng", "nhà", "người", "con", "cái", "chiếc", "ngôi", "vị", "đức",
         "vua", "chúa", "ông", "bà", "quan", "tướng", "quận", "sông", "núi", "thành", "làng", "phủ", "chùa",
         "đền", "điện", "cung", "cửa", "bến", "họ", "thái", "hoàng", "nhà", "đất", "xứ", "trấn", "đồn"}


# từ bám vào từ đứng trước (bổ ngữ hướng/kết quả, trợ từ): ngắt TRƯỚC chúng là gãy cụm động từ
_TAIL = {"lại", "ra", "đi", "lên", "xuống", "vào", "về", "đến", "tới", "xong", "hết", "nữa", "được", "mất",
         "rồi", "thôi", "chứ", "nhé", "ạ", "à", "ư", "sao", "đâu", "này", "kia", "ấy", "đó", "nọ"}


def _word(w: str) -> str:
    return w.strip("\"“”'‘’()[]«»").rstrip(",.…!?:;—–").lower()


def _cap(w: str) -> bool:
    w = w.lstrip("\"“'‘([«")
    return bool(w) and w[0].isupper()


def break_cost(words: list[str], j: int, caps: bool = True) -> float:
    """Phạt khi ngắt dòng giữa words[j-1] và words[j] (0 = chỗ ngắt đẹp). Giữ nguyên tên riêng (các tiếng viết
    hoa liền nhau, vd "Lê Trang Tôn", "sông Tất Mã"), không ngắt sau giới từ/danh xưng; ưu tiên ngắt ở dấu câu
    và trước liên từ. caps=False khi cả chuỗi viết HOA (không dùng được dấu hiệu tên riêng)."""
    if j <= 0 or j >= len(words):
        return 0.0
    a, b = words[j - 1], words[j]
    if a.endswith(_PUNCT):
        return 0.0
    cost = 6.0
    wa, wb = _word(a), _word(b)
    if caps and _cap(b):
        cost += 200.0 if _cap(a) else 60.0        # cắt ngang tên riêng / tách danh xưng khỏi tên
    if wa in _GLUE:
        cost += 25.0
    if wb in _TAIL and not _cap(b):
        cost += 20.0
    elif wb in _LEAD:
        cost -= 4.0
    return cost


def has_lower(text: str) -> bool:
    return any(ch.islower() for ch in text)


def wrap_text(text: str, f: skia.Font, max_w: float, max_lines: int | None = None) -> list[str]:
    words, src = _wrap_units(text)
    lines: list[list[str]] = []
    cur: list[str] = []
    for w in words:
        t = cur + [w]
        if measure(f, _join(t, src)) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = [w]
    if cur:
        lines.append(cur)
    if max_lines and len(lines) > max_lines:
        # gộp phần dư vào dòng cuối (người gọi nên tách đoạn trước)
        lines = lines[:max_lines - 1] + [[u for ln in lines[max_lines - 1:] for u in ln]]
    return [_join(ln, src) for ln in lines]


def balanced_wrap(text: str, f: skia.Font, max_w: float) -> list[str]:
    """Ngắt tối đa 2 dòng, cân độ dài 2 dòng (đẹp hơn cho phụ đề)."""
    words, src = _wrap_units(text)
    if not words:
        return []
    whole = _join(words, src)
    if measure(f, whole) <= max_w:
        return [whole]
    best, best_score = None, 1e18
    viet = not _has_thai(src)
    caps = has_lower(src)
    for i in range(1, len(words)):
        a, b = _join(words[:i], src), _join(words[i:], src)
        wa, wb = measure(f, a), measure(f, b)
        over = max(0.0, wa - max_w) + max(0.0, wb - max_w)
        # lệch độ dài 2 dòng tính theo px; chỗ ngắt xấu (cắt tên, sau giới từ) quy ra px theo cỡ chữ
        score = over * 1000 + abs(wa - wb) + (break_cost(words, i, caps) * f.getSize() * 0.12 if viet else 0)
        if score < best_score:
            best, best_score = [a, b], score
    return best or [whole]
