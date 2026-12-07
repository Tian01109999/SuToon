"""Vẽ biểu tượng app (ấn triện đỏ chữ 史 trên nền giấy) -> desktop/app.ico."""
import io
import sys
from pathlib import Path

import skia
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent


def draw(n: int = 256) -> Image.Image:
    surf = skia.Surface(n, n)
    c = surf.getCanvas()
    c.clear(0)
    k = n / 256
    p = skia.Paint(AntiAlias=True)
    p.setColor(skia.Color(240, 226, 196))
    c.drawRoundRect(skia.Rect(8 * k, 8 * k, 248 * k, 248 * k), 44 * k, 44 * k, p)
    p.setColor(skia.Color(178, 38, 30))
    c.drawRoundRect(skia.Rect(34 * k, 34 * k, 222 * k, 222 * k), 22 * k, 22 * k, p)
    p.setColor(skia.Color(240, 226, 196))
    p.setStyle(skia.Paint.kStroke_Style)
    p.setStrokeWidth(6 * k)
    c.drawRoundRect(skia.Rect(48 * k, 48 * k, 208 * k, 208 * k), 14 * k, 14 * k, p)
    p.setStyle(skia.Paint.kFill_Style)
    tf = None
    for fam in ("KaiTi", "STKaiti", "SimSun", "Microsoft YaHei", "MS Gothic"):
        tf = skia.Typeface.MakeFromName(fam, skia.FontStyle.Bold())
        if tf and tf.unicharToGlyph(ord("史")):
            break
    font = skia.Font(tf, 128 * k)
    w = font.measureText("史")
    c.drawString("史", (n - w) / 2, 172 * k, font, p)
    return Image.open(io.BytesIO(bytes(surf.makeImageSnapshot().encodeToData())))


if __name__ == "__main__":
    out = ROOT / "desktop" / "app.ico"
    img = draw(256)
    img.save(out, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    img.save(ROOT / "logs" / "icon_preview.png")
    print(out)
