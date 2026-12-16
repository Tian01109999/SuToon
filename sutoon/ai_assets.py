"""Tạo tài nguyên còn thiếu (nhân vật / bối cảnh / đạo cụ) bằng Claude (Claude Code), đúng phong cách kho đang có.

Claude KHÔNG viết code: nó chỉ trả về một "công thức" JSON theo schema chặt (claude_code.generate chạy không công cụ,
không đọc/ghi tệp). App tự vẽ công thức bằng chính bộ vẽ của kho (render.chibi cho nhân vật, các hàm cảnh trong hist_locs, hình khối
skia cho đạo cụ), nên tài nguyên mới cùng phong cách và không có mã lạ nào được chạy.

Tài nguyên tạo ra mang mã `ai_<tên>` và nằm ngay trong kho (assets/characters, locations, props) để dùng như tài
nguyên có sẵn; công thức được lưu kèm (khoá "recipe") để vẽ lại khi cần. Xoá được bất cứ lúc nào.
"""
from __future__ import annotations

import json
import logging
import math
import random
import re
import shutil
import threading
import time
from pathlib import Path

import skia

from . import settings
from .asset_match import slug
from .paths import CHARACTERS, LOCATIONS, PROPS
from .render.skutil import color, fill, oval, poly, rrect, save_png, shade, smooth, stroke

log = logging.getLogger("sutoon.ai_assets")
PREFIX = "ai_"
KINDS = {"character": "nhân vật", "location": "bối cảnh", "prop": "đạo cụ"}
PLAN_KINDS = ("character", "location", "prop", "scene")   # rà dự án: tài nguyên thiếu / trùng (prop = đồ cầm tay thiếu,
                                                          # scene = đồ vật trong cảnh lời kể nhắc mà shot chưa có)
PLAN_NAMES = {**KINDS, "scene": "đồ vật trong cảnh"}
SCENE_PREFIX = ("Đồ vật ĐẶT TRONG BỐI CẢNH (đứng trên sàn hoặc đặt trên bàn), KHÔNG phải đồ cầm tay: vẽ dựng thẳng, "
                "angle 0, grounded false; size = kích thước đồ vật so với người cao 1 (bàn thờ ~0.9, chum ~0.5, "
                "bát hương ~0.15). ")
SCENE_MAX = 12
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")

# ------------------------------------------------------------------ từ vựng cho phép (khớp bộ vẽ hiện có)
# nhân vật chibi (render.chibi): đầu tròn to, thân trụ, không tay chân — nét riêng nằm ở mặt, tóc, mũ, áo giáp
CH_EYES = {"dash": "gạch dọc (mặc định, hiền)", "serif": "gạch có chân (vua, người đứng đắn)", "fierce": "xếch dữ (võ tướng)",
           "closed": "nhắm cười (sư, người hiền)", "round": "chấm tròn có ánh (trẻ, dân)", "soft": "dịu có mi (nữ)",
           "phoenix": "mắt phượng dài xếch (người tài, kiêu)", "glare": "trợn tròn (mãnh tướng, hung dữ)",
           "old": "mắt có nếp nhăn (người già)"}
CH_BROWS = {"none": "không vẽ mày", "thin": "mảnh", "fierce": "xếch dữ", "sad": "chau buồn", "thick": "rậm",
            "silkworm": "mày tằm nằm (dày cong, đuôi xếch)", "wild": "rậm dựng ngược", "white": "mày bạc (người già)"}
CH_MOUTH = {"none": "không vẽ miệng", "line": "mím", "smile": "mỉm cười", "shout": "há quát"}
CH_BEARD = {"none": "không râu (nữ luôn none)", "mustache": "ria", "goatee": "chòm cằm", "mustache_goatee": "ria + chòm",
            "long": "râu dài nhọn", "full": "râu quai nón", "flowing": "râu dài óng tới bụng",
            "thin3": "râu mảnh ba chòm (nho sĩ)", "tiger": "râu hùm tua tủa",
            "stubble": "râu lún phún quanh cằm (lính, dân, giang hồ, người lam lũ)",
            "sideburns": "tóc mai rậm chạy dài xuống quai hàm (võ quan, hảo hán)",
            "fork": "râu cằm chẻ đôi hai mũi (tướng già, quân sư, lão trượng)",
            "walrus": "ria rậm rủ trùm miệng (lão tướng, phú ông, tướng phương Bắc)",
            "curled": "ria vểnh xoắn hai đầu (tướng kiêu, kẻ gian hùng, sứ giả ngoại bang)",
            "braided": "râu dài tết bím buộc đầu (tướng phương Bắc, tù trưởng, dị nhân)",
            "trimmed": "râu quai hàm tỉa gọn + ria (đàn ông hiện đại, doanh nhân, bác sĩ)"}
CH_HAIR = {"slick": "chải ngược gọn", "fringe": "mái lọn nhọn", "topknot": "búi tó trên đỉnh", "long_slick": "dài xoã sau lưng",
           "long_fringe": "dài có mái", "bun_f": "búi lệch có trâm (nữ)", "bald": "trọc",
           "wild": "bờm xờm dựng tua tủa (mãnh tướng, giặc cướp, người rừng)",
           "ponytail": "đuôi ngựa buộc cao vắt sau lưng (tướng trẻ, nữ tướng, kiếm khách)",
           "half_up": "búi nửa đầu + tóc dài xoã, dải buộc (công tử, nho sĩ trẻ, đạo sĩ)",
           "long_center": "dài rẽ ngôi giữa (nữ, thư sinh, ẩn sĩ)", "twin_buns": "hai búi tròn hai bên (bé gái, thị nữ)",
           "high_bun": "búi cao hai vòng có trâm (hoàng hậu, cung phi, mệnh phụ)",
           "braids": "hai bím tết buông trước vai (thôn nữ, người dân tộc)", "tuft": "cạo trọc để chỏm (trẻ con Việt)",
           "khitan": "cạo đỉnh, chỏm trước trán, vòng tóc tết bên tai (Khiết Đan, Mông Cổ, phương Bắc)",
           "side_swept": "mái lệch hất chéo, dài ngang vai (thư sinh, lãng tử, tướng trẻ)",
           "bob": "mái bằng, hai bên ngang cằm (bé gái, thị nữ, nữ hầu)", "curly": "xoăn bồng, dài ngang vai (Chăm, người phương Nam, ngoại bang)",
           "long_wild": "dài rối bờm xờm (ẩn sĩ, cuồng sĩ, mãnh tướng, người rừng)",
           "low_tail": "buộc thấp sau gáy, đuôi buông sau vai (nho sĩ, thầy thuốc, phụ nữ dân)",
           "side_bun": "búi thấp sau gáy lệch một bên (phụ nữ có tuổi, mẹ, bà)",
           "ribbon_bun": "búi tó buộc dải lụa dài bay (hiệp khách, tướng trẻ, nghĩa sĩ)",
           "loops": "song hoàn: hai vòng tóc cao trên đỉnh (thiếu nữ, cung nữ)",
           "coiled": "tóc vấn trần quấn vòng quanh đầu (phụ nữ Việt)",
           "balding": "hói đỉnh, còn tóc hai bên (ông già, thầy đồ, lão quan)",
           "spiky": "tóc ngắn dựng nhọn tua tủa (tướng trẻ, thiếu niên, lính xung kích)",
           "crop": "húi ngắn sát, chân tóc vuông (lính, phu, võ sĩ, tù binh)",
           "side_locks": "búi tó + hai lọn mai dài rủ trước tai (tướng trẻ, công tử, hiệp sĩ)",
           "messy_bun": "búi to lệch rối, lọn tóc rơi, trâm gỗ (ẩn sĩ, lãng tử, thầy thuốc, người lao động)",
           "high_forehead": "trán cao hói trước, tóc dài buộc sau gáy (lão tướng, quân sư già, trưởng lão)",
           "side_braid": "một bím to vắt lệch trước vai (nữ, người dân tộc, nữ hiệp)",
           "long_waves": "dài gợn sóng buông sau lưng, mái rẽ lệch (mỹ nhân, công chúa, tiên nữ)",
           "buzz": "HIỆN ĐẠI: đầu đinh cạo sát (bộ đội, công an, vận động viên, thanh niên)",
           "undercut": "HIỆN ĐẠI: cạo hai bên, mảng tóc trên vuốt hất lệch (thanh niên, sinh viên, ca sĩ)",
           "quiff": "HIỆN ĐẠI: mái vuốt dựng cao phía trước (công tử, ca sĩ, chàng trai thời thượng)",
           "side_part": "HIỆN ĐẠI: rẽ ngôi 7/3 chải gọn (nhân viên văn phòng, thầy giáo, cán bộ, doanh nhân)",
           "pixie": "HIỆN ĐẠI: tóc tém ngắn mái lệch (nữ cá tính, nữ sinh, nữ phóng viên)",
           "lob": "HIỆN ĐẠI: ngang vai rẽ ngôi giữa (nữ văn phòng, cô giáo, mẹ trẻ)",
           "hime": "HIỆN ĐẠI: dài thẳng mái bằng, hai bên cắt ngang má (nữ sinh, thiếu nữ)"}
CH_HATS = {"none": "đầu trần", "crown": "mũ vua có vương miện vàng", "official": "mũ cánh chuồn / ô sa (quan)",
           "helmet": "mũ trụ có tua (tướng, lính)", "general": "mũ tướng có sừng + chùm lông đỏ", "headband": "khăn buộc trán (hạn chế)",
           "conical": "nón lá / nón dấu", "turban": "khăn xếp / khăn vấn (HẠN CHẾ: che mất tóc)", "mongol": "mũ lông (giặc phương Bắc)",
           "pheasant": "mũ cắm hai lông trĩ dài (mãnh tướng)", "scarf": "khăn trùm buộc nút trên đỉnh (HẠN CHẾ: che mất tóc)",
           "luan": "khăn luân cao xếp nếp (quân sư)", "phoenix": "phượng quan (hậu, công chúa)",
           "guan": "tiểu kim quan chụp búi + trâm ngang (vương hầu, công tử, tướng trẻ khi không đội trụ)",
           "lotus": "liên hoa quan trên búi (đạo sĩ, ẩn sĩ, thầy địa lý)",
           "futou": "khăn phốc đầu mềm có hai dải vểnh sau (quan văn, sĩ tử, thư lại)",
           "scholar": "khăn vuông cao đỉnh phẳng (nho sĩ, thầy đồ, mưu sĩ)",
           "wide_hat": "nón rộng vành có quai (kiếm khách, ẩn sĩ, khách giang hồ)",
           "veil_hat": "nón rộng vành có mạng che hai bên (nữ hiệp, người giấu mặt)",
           "feathers": "đai trán cắm lông chim (Lạc Việt, Hùng Vương, tù trưởng, rợ phương Nam)",
           "winged_helmet": "mũ trụ bạc cánh phượng vểnh (tướng trẻ anh tuấn)",
           "kerchief": "khăn mỏ quạ (phụ nữ Việt)", "mian": "mũ miện chuỗi ngọc (hoàng đế đại lễ)",
           "hood": "mũ trùm kín đầu (chỉ thích khách / kẻ giấu mặt)"}
CH_ADORN = {"eyepatch": "bịt một mắt", "scar": "sẹo chéo qua mắt", "mole": "nốt ruồi", "earrings": "hoa tai",
            "forehead_mark": "hoa điền đỏ giữa trán (nữ quý tộc)", "flower": "hoa cài tóc (nữ)",
            "buyao": "trâm bộ diêu vàng rủ chuỗi hạt (hậu phi)", "hairpin": "trâm ngọc cắm chéo"}
CH_OUTFITS = {"robe": "áo bào cổ chéo, đai lưng (vua, quan, nho sĩ, quân sư)",
              "armor": "giáp vảy, hộ tâm kính / mặt thú, vạt giáp (tướng, lính)",
              "robe_armor": "áo bào khoác ngoài giáp, lộ giáp ở ngực (võ tướng sang)",
              "peasant": "áo cánh vá, thắt lưng (dân, phu, nghĩa quân)",
              "dress": "áo dài nữ có vạt trước, nơ đai (hậu, tiểu thư, thôn nữ)", "monk": "áo nâu sồng + cà sa, tràng hạt (sư)",
              "dragon": "long bào cổ tròn, ngực thêu rồng cuộn, gấu sóng nước, đai ngọc (vua)",
              "court": "quan phục cổ tròn, bổ tử vuông thêu hạc trước ngực, đai ngọc (quan đại thần)",
              "taoist": "đạo bào nẹp to suốt vạt trước, thái cực trên ngực (đạo sĩ, quân sư, thầy bói)",
              "fur": "áo da cổ lông xù, gấu lông (phương Bắc, thợ săn, rợ)",
              "ruqun": "áo ngắn + váy dài xếp ly đai cao, dải lụa buông (công chúa, cung nữ, tiểu thư)",
              "tu_than": "áo tứ thân + yếm, thắt lưng buông đầu (phụ nữ Việt)",
              "plate": "minh quang giáp: hai tấm hộ tâm tròn sáng, giáp lá ngang (đại tướng)"}
CH_EXTRAS = {"cape": "áo choàng sau lưng", "flag": "cờ lệnh cắm sau lưng", "spear": "giáo dựng bên trái",
             "sword": "kiếm đeo hông", "guandao": "đại đao lưỡi trăng", "snake_spear": "xà mâu lưỡi uốn",
             "halberd": "kích hai lưỡi trăng", "fan": "quạt lông vũ trước ngực", "tassels": "dải tua vương miện"}
CH_SKINS = {"sang": "trắng sáng", "hong": "hồng", "nau": "rám nắng", "dam": "ngăm", "do": "đỏ (mặt đỏ)", "den": "đen sạm"}

LOC_ELEMENTS = {
    "mountains": "dãy núi xa: y = chân núi, h = độ cao, color, count = số đỉnh (5–9)",
    "hills": "đồi thấp: y = chân đồi, h = độ cao, color",
    "ground": "dải đất/sàn ngang từ y xuống y+h: color (trên) → color2 (dưới)",
    "water": "mặt nước ngang từ y xuống y+h, có gợn sáng: color (trên) → color2 (dưới)",
    "rect": "khối chữ nhật x,y,w,h: color",
    "poly": "đa giác theo points [x1,y1,x2,y2,...]: color",
    "smooth": "hình cong mềm qua points [x1,y1,...] (khép kín): color",
    "circle": "hình tròn tâm x,y bán kính w: color",
    "line": "nét thẳng points [x1,y1,x2,y2], độ dày h: color",
    "wall": "tường gạch x,y,w,h: color",
    "building": "nhà mái cong đầu đao: tâm đáy x, chân tường y, rộng w, cao h (cả mái); color = tường, color2 = mái",
    "roof": "riêng mái cong: tâm x, chân mái y, rộng w, cao h, color",
    "column": "cột tròn sơn: tâm x, đỉnh y, cao h, rộng w, color",
    "gate": "cổng vòm (cổng thành/cổng làng): tâm x, chân y, rộng w, cao h, color = tường, color2 = mái",
    "tree": "cây tán tròn: gốc x,y, cỡ tán w, color = lá, color2 = thân",
    "banyan": "cây đa cổ thụ: gốc x,y, h = tỉ lệ (0.5–1.2), color = lá, color2 = thân",
    "bamboo": "khóm tre: gốc x,y, cao h, color, count = số cây (3–8)",
    "pine": "cây tùng/thông: gốc x,y, cao h, color = lá, color2 = thân",
    "lantern": "đèn lồng treo: x,y, bán kính w, color (tự sáng ban đêm)",
    "banner": "cờ đuôi nheo trên cán: cán x, đỉnh y, cao h, color = cờ, color2 = hoạ tiết tròn",
    "torch": "cột đuốc: chân x,y, cao h (lửa tự sáng ban đêm)",
    "tent": "lều trại: tâm x, chân y, rộng w, cao h, color",
    "boat": "thuyền buồm gỗ: tâm x, mặt nước y, w = tỉ lệ (0.3–1.0), color = thân, color2 = buồm, count = 1 hướng phải / -1 hướng trái",
    "fence": "hàng rào cọc nhọn ngang toàn khung tại chân y, cao h, color",
    "rock": "tảng đá: tâm x, chân y, rộng w, cao h, color",
    "lotus": "lá sen + hoa nổi trên nước: tâm x,y, rộng w, count = số lá",
    "fire": "đống lửa: tâm x, chân y, cỡ w (cháy ban đêm/hoàng hôn)",
    "glow": "quầng sáng: tâm x,y, bán kính w, color",
}
SHAPES = {
    "rect": "chữ nhật x,y,w,h", "rrect": "chữ nhật bo góc x,y,w,h, r = độ bo (tỉ lệ cạnh ngắn, 0–0.5)",
    "oval": "elip tâm x,y, bán trục w,h", "circle": "tròn tâm x,y, bán kính w",
    "poly": "đa giác points [x1,y1,x2,y2,...]", "smooth": "hình cong mềm qua points (khép kín)",
    "curve": "nét cong mở qua points, độ dày width", "line": "nét thẳng points [x1,y1,x2,y2], độ dày width",
    "glow": "quầng sáng tâm x,y bán kính w", "shadow": "bóng mờ elip dưới vật: tâm x,y, bán trục w,h",
    "brush_text": "chữ cọ trừu tượng (không đọc được) trong khung x,y,w,h, count = số cột",
}

PROP_SHAPES = {k: v for k, v in SHAPES.items() if k not in ("shadow", "brush_text")}

STYLE = """PHONG CÁCH CHUNG (bắt buộc giữ đồng bộ với kho):
- Hoạt hình chibi 2D: mảng màu phẳng, VIỀN ĐEN DÀY nét bút lông, hình khối tròn đơn giản, KHÔNG chữ thật, KHÔNG logo.
- Bảng màu ấm, hơi trầm kiểu tranh lịch sử: đỏ son #b8282a, vàng kim #e0b43c, nâu gỗ #5a3a22, ngọc #4fa37a,
  chàm #2a4a8a, đất #9a8a62, giấy dó #f0e8d6. Tránh màu neon, tránh đen tuyền diện rộng.
- Chủ đề phong kiến Việt Nam / Trung Quốc; chi tiết đúng thời đại, cách điệu đơn giản, dễ đọc ở khung nhỏ.
- Màu luôn ở dạng #rrggbb."""


# ------------------------------------------------------------------ schema + prompt
def _el_schema(kinds: list[str]) -> dict:
    num = {"type": "number"}
    return {"type": "object", "properties": {
        "kind": {"type": "string", "enum": kinds}, "x": num, "y": num, "w": num, "h": num, "r": num,
        "points": {"type": "array", "items": num}, "color": {"type": "string"}, "color2": {"type": "string"},
        "alpha": num, "width": num, "rotate": num, "count": {"type": "integer"}, "shaded": {"type": "boolean"}}}


def schema(kind: str) -> dict:
    s = {"type": "string"}
    words = {"type": "array", "items": s}
    if kind == "character":
        def en(d):
            return {"type": "string", "enum": list(d)}
        return {"type": "object", "properties": {
            "id": s, "label": s, "era": {"type": "string", "enum": ["viet", "trung"]}, "roles": words,
            "gender": {"type": "string", "enum": ["male", "female"]},
            "age": {"type": "string", "enum": ["child", "young", "adult", "old"]},
            "skin": s, "eyes": en(CH_EYES), "brows": en(CH_BROWS), "mouth": en(CH_MOUTH), "beard": en(CH_BEARD),
            "beard_color": s, "blush": {"type": "boolean"},
            "hair_style": en(CH_HAIR), "hair_color": s, "hair_accent": s,
            "adorn": {"type": "array", "items": en(CH_ADORN)},
            "hat": en(CH_HATS), "hat_color": s, "hat_trim": s, "hat_accent": s,
            "outfit": en(CH_OUTFITS), "main": s, "second": s, "trim": s, "belt": s, "skirt": s, "hem": s,
            "armor_color": s, "chest": {"type": "string", "enum": ["mirror", "beast"]}, "pauldrons": {"type": "boolean"},
            "extras": {"type": "array", "items": en(CH_EXTRAS)}, "cape_color": s, "flag_color": s, "pole_color": s}}
    if kind == "location":
        return {"type": "object", "properties": {
            "id": s, "label": s, "era": {"type": "string", "enum": ["viet", "trung", "chung"]}, "tags": words,
            "outdoor": {"type": "boolean"}, "horizon": {"type": "number"},
            "variants": {"type": "array", "items": {"type": "string", "enum": ["day", "dusk", "night", "fog", "indoor"]}},
            "far": {"type": "array", "items": _el_schema(list(LOC_ELEMENTS))},
            "mid": {"type": "array", "items": _el_schema(list(LOC_ELEMENTS))}}}
    if kind == "prop":
        num = {"type": "number"}
        return {"type": "object", "properties": {
            "id": s, "label": s, "tags": words, "size": num, "grip_x": num, "grip_y": num,
            "grounded": {"type": "boolean"}, "angle": num,
            "shapes": {"type": "array", "items": _el_schema(list(PROP_SHAPES))}}}
    raise ValueError(kind)


def _bullets(d: dict) -> str:
    return "\n".join(f"- {k}: {v}" for k, v in d.items())


def _library_hint(kind: str) -> str:
    from . import asset_library as lib
    cat = lib.catalog()
    if kind == "prop":
        from .render.handheld import NAMES_VI
        return "\n".join([f"{k}: {v} (vẽ sẵn)" for k, v in NAMES_VI.items()] +
                         [f"{p['id']}: {p['label']}" for p in cat.get("props", [])][-20:])
    key = {"character": "characters", "location": "locations"}[kind]
    seen, out = set(), []
    for it in cat[key]:
        lb = it["label"].split(" — ")[0]
        if lb not in seen:
            seen.add(lb)
            out.append(f"{it['id'].split('__')[0]}: {lb}")
    return "\n".join(out)


CHAR_EXAMPLE = {"id": "quan_vu", "label": "Quan Vũ (mặt đỏ, râu dài, thanh long đao)", "era": "trung",
                "roles": ["quan vũ", "quan công", "vân trường"], "gender": "male", "age": "adult",
                "skin": "do", "eyes": "phoenix", "brows": "silkworm", "mouth": "none", "beard": "flowing",
                "beard_color": "#1f1b20", "blush": False, "hair_style": "slick", "hair_color": "#1f1b20", "hair_accent": "", "adorn": [],
                "hat": "scarf", "hat_color": "#2f7a4a", "hat_trim": "#e8b93a", "hat_accent": "#f2efe4",
                "outfit": "robe_armor", "main": "#2f7a4a", "second": "#1f5a36", "trim": "#e8b93a", "belt": "#c8323a",
                "skirt": "#2f7a4a", "hem": "#1f5a36", "armor_color": "#c9a243", "chest": "mirror", "pauldrons": True,
                "extras": ["guandao"], "cape_color": "", "flag_color": "", "pole_color": "#2f5a3a"}


def _e(kind, x=0, y=0, w=0, h=0, color="", color2="", count=0, points=None, **kw) -> dict:
    d = {"kind": kind, "x": x, "y": y, "w": w, "h": h, "r": 0, "points": points or [], "color": color, "color2": color2,
         "alpha": 1, "width": 0, "rotate": 0, "count": count, "shaded": False}
    d.update(kw)
    return d


LOC_EXAMPLE = {
    "id": "lang_que", "label": "Làng quê (cổng làng, đình, cây đa)", "era": "viet",
    "tags": ["làng", "cổng làng", "đình làng", "cây đa", "lũy tre"], "outdoor": True, "horizon": 0.58,
    "variants": ["day", "dusk", "night"],
    "far": [_e("hills", y=0.55, h=0.06, color="#8aa07a")],
    "mid": [_e("ground", y=0.53, h=0.14, color="#9ab86a", color2="#7a9a4a"),
            _e("bamboo", x=0.05, y=0.55, h=0.2, color="#5a7a3a", count=4),
            _e("bamboo", x=0.6, y=0.55, h=0.2, color="#5a7a3a", count=4),
            _e("building", x=0.2, y=0.575, w=0.26, h=0.29, color="#8a5a3a", color2="#6a4a40"),
            _e("ground", y=0.67, h=0.33, color="#b8a07a", color2="#8a7454"),
            _e("poly", points=[0.44, 0.67, 0.6, 0.67, 0.86, 1, 0.23, 1], color="#c8b088"),
            _e("gate", x=0.52, y=0.685, w=0.2, h=0.3, color="#d8cdb4", color2="#6a4a40"),
            _e("banyan", x=0.85, y=0.72, h=1.0, color="#4a6a3a", color2="#5a4636"),
            _e("bamboo", x=0.03, y=0.79, h=0.42, color="#4a6a2a", count=6)]}

PROP_EXAMPLE = {
    "id": "kiem_vua", "label": "Kiếm báu chuôi rồng (vua)", "tags": ["kiếm", "gươm", "bảo kiếm"], "size": 0.5,
    "grip_x": 0.5, "grip_y": 0.82, "grounded": False, "angle": 35,
    "shapes": [_e("poly", points=[0.47, 0.72, 0.5, 0.04, 0.53, 0.72], color="#dfe4ea", shaded=True),
               _e("line", points=[0.5, 0.1, 0.5, 0.7], color="#ffffff", width=0.006, alpha=0.7),
               _e("rrect", x=0.36, y=0.71, w=0.28, h=0.035, r=0.5, color="#d8a83a", shaded=True),
               _e("rrect", x=0.475, y=0.745, w=0.05, h=0.17, r=0.4, color="#7a2a1a", shaded=True),
               _e("curve", points=[0.475, 0.77, 0.525, 0.79, 0.475, 0.81, 0.525, 0.83, 0.475, 0.85, 0.525, 0.87],
                  color="#c9a04a", width=0.006),
               _e("circle", x=0.5, y=0.93, w=0.03, color="#e0b43c", shaded=True)]}


# hướng biến tấu: mỗi lần tạo lại chọn một hướng chưa dùng -> phương án mới thật sự khác
VARIATIONS = {
    "character": ["đổi hẳn bảng màu chủ đạo của trang phục", "đổi kiểu mũ / khăn (nếu hợp địa vị)",
                  "đổi tuổi hoặc vóc dáng trong phạm vi hợp vai", "đổi trang phục sang kiểu khác vẫn hợp vai",
                  "đổi kiểu tóc, râu và màu da", "phối màu tương phản mạnh hơn, dễ nhận ra từ xa",
                  "phối màu trầm, giản dị hơn"],
    "location": ["đổi bố cục: công trình chính lệch sang một bên, khoảng trống bên kia",
                 "đổi bố cục: nhìn từ xa, nhiều hậu cảnh, công trình nhỏ hơn", "thêm mặt nước (sông, hồ, ao sen)",
                 "đổi mùa: thu lá vàng đỏ", "đổi địa hình: đồi núi dốc, rừng cây rậm",
                 "đổi bảng màu tổng thể (mái, tường, đất)", "đổi loại công trình chính / chi tiết đặc trưng khác"],
    "prop": ["đổi chất liệu / màu chính (gỗ, đồng, ngọc, sắt, sơn son thếp vàng)", "đổi kiểu dáng sang mẫu khác cùng loại",
             "thêm hoa văn, tua, dải lụa trang trí", "làm giản dị, mộc mạc hơn (đồ của lính, dân)",
             "làm sang trọng hơn (đồ của vua, tướng)", "đổi tỉ lệ: dài / ngắn, to / mảnh hơn"],
}


def summarize(kind: str, aid: str) -> str:
    """Tóm tắt 1 tài nguyên trong kho (để dặn Claude đừng lặp lại)."""
    try:
        if kind == "character":
            d = json.loads((CHARACTERS / aid / "character.json").read_text(encoding="utf-8"))
            prof, rec = d.get("profile", {}), d.get("recipe") or {}
            bits = [prof.get("label", aid)]
            if rec.get("outfit"):
                o, h = rec.get("outfit") or {}, rec.get("hat") or {}
                bits.append(f"trang phục {o.get('style')} màu {o.get('main')}/{o.get('second')}, mũ {h.get('style', 'none')} "
                            f"{h.get('color', '')}, tóc {(rec.get('hair') or {}).get('style')}, mắt {rec.get('eyes')}, "
                            f"râu {rec.get('beard', 'none')}, phụ kiện {','.join(rec.get('adorn') or []) or 'không'}, đồ kèm {','.join(rec.get('extras') or []) or 'không'}")
            return "; ".join(bits)
        if kind == "location":
            d = json.loads((LOCATIONS / aid / "location.json").read_text(encoding="utf-8"))
            rec = d.get("recipe") or {}
            bits = [d.get("name") or d.get("profile", {}).get("label", aid)]
            if rec:
                kinds = [e["kind"] for e in rec.get("mid", [])]
                bits.append("phần tử " + ", ".join(dict.fromkeys(kinds)) + "; màu " +
                            ", ".join(dict.fromkeys(e["color"] for e in rec.get("mid", [])[:8])))
            return "; ".join(bits)
        if kind == "prop":
            d = json.loads((PROPS / f"{aid}.json").read_text(encoding="utf-8"))
            rec = d.get("recipe") or {}
            return "; ".join([d.get("label", aid), "màu " + ", ".join(dict.fromkeys(e["color"] for e in rec.get("shapes", [])[:8]))])
        return aid
    except (OSError, ValueError, KeyError, TypeError):
        return aid


def project_context(project: str) -> str:
    """Bối cảnh của dự án đưa vào prompt: tên phim, đoạn đầu kịch bản, các tài nguyên đã tạo riêng cho dự án
    (để tài nguyên mới cùng khí chất / bảng màu với phần còn lại của phim)."""
    if not project:
        return ""
    from . import asset_library as lib
    from . import project as P
    try:
        sb = P.load_sb(project)
        script = (P.pdir(project) / "script.txt").read_text(encoding="utf-8")
    except (OSError, ValueError):
        sb, script = None, ""
    lines = [f"BỐI CẢNH DỰ ÁN — phim \"{sb.title if sb else project}\". Tài nguyên phải hợp với câu chuyện này."]
    if script.strip():
        s = re.sub(r"\s+", " ", script).strip()
        lines.append("Trích kịch bản: " + (s[:1600] + "…" if len(s) > 1600 else s))
    cat = lib.catalog()
    from . import series   # phim nhiều tập: tài nguyên đã tạo cho mọi tập của bộ phim
    s = series.series_of(project)
    owners = set(series.episodes(s)) | {project} if s else {project}
    mine = [(k, it["id"]) for k, key in (("character", "characters"), ("location", "locations"),
                                         ("prop", "props"))
            for it in cat[key] if it.get("project") in owners and "__" not in it["id"]]
    if mine:
        lines.append("Tài nguyên đã tạo riêng cho phim này (giữ cùng phong cách, bảng màu, độ chi tiết — nhưng không trùng):")
        lines += [f"- {KINDS[k]}: {summarize(k, a)}" for k, a in mine[-10:]]
    return "\n".join(lines)


def build_prompt(kind: str, desc: str, era: str = "", feedback: str = "", avoid: list[str] | None = None,
                 project: str = "") -> str:
    base = [f"Bạn thiết kế một {KINDS[kind]} MỚI cho kho tài nguyên của SửToon — app dựng phim hoạt hình lịch sử.",
            "Chỉ trả về JSON đúng schema. Không viết code. Mọi trường đều phải có (trường không dùng: 0, \"\" hoặc []).",
            STYLE, ""]
    ctx = project_context(project)
    if ctx:
        base += [ctx, ""]
    base.append(f"YÊU CẦU: {desc.strip()}")
    if era:
        base.append(f"Triều đại / bối cảnh văn hoá: {'Việt Nam' if era == 'viet' else 'Trung Quốc' if era == 'trung' else 'chung'}.")
    if feedback.strip():
        base.append(f"Góp ý của người dùng (ưu tiên làm theo): {feedback.strip()}")
    tried = [summarize(kind, a) for a in dict.fromkeys(avoid or []) if a]
    if tried:
        pool = VARIATIONS[kind]
        hint = pool[(len(tried) - 1 + random.randrange(len(pool))) % len(pool)]
        base += ["", f"Người dùng CHƯA ƯNG {len(tried)} phương án đã có dưới đây. Hãy tạo phương án MỚI, khác rõ rệt",
                 "(khác trang phục/bố cục/bảng màu), KHÔNG lặp lại hay chỉ chỉnh nhẹ phương án cũ:",
                 *[f"- {t}" for t in tried[-8:]],
                 f"Hướng biến tấu cho lần này: {hint}. Mã ngẫu nhiên: {random.randrange(10**6)}."]
    base += ["", "Kho đang có (đừng làm trùng — tạo cái khác, nhưng giữ cùng phong cách):", _library_hint(kind), ""]
    if kind == "character" and project:
        from . import distinct
        hint = distinct.prompt_hint(project)
        if hint:
            base += [hint, ""]
    if kind == "character":
        base += [
            "Nhân vật chibi kiểu búp bê gỗ: đầu tròn rất to, thân trụ ngắn, KHÔNG tay chân. Nét riêng của nhân vật",
            "nằm ở KHUÔN MẶT (mắt, mày, râu, màu da), TÓC + MŨ và TRANG PHỤC / GIÁP + đồ kèm. Ghép từ bộ phận có sẵn:",
            "- eyes:", _bullets(CH_EYES), "- brows:", _bullets(CH_BROWS), "- mouth:", _bullets(CH_MOUTH),
            "- beard (nữ luôn none):", _bullets(CH_BEARD), "- hair_style:", _bullets(CH_HAIR),
            "- hat:", _bullets(CH_HATS), "- outfit:", _bullets(CH_OUTFITS), "- extras (0–3 thứ):", _bullets(CH_EXTRAS),
            "- adorn (0–3 nét nhỏ trên mặt / tóc):", _bullets(CH_ADORN),
            "- hair_accent: màu dải buộc / trâm / hoa tai (#rrggbb hoặc \"\").",
            "KIỂU TÓC LÀ NÉT NHẬN DIỆN CHÍNH. MẶC ĐỊNH hat = none (đầu trần) để lộ kiểu tóc. Chỉ đội mũ khi vai THẬT SỰ cần",
            "và mũ đó là dấu hiệu riêng của nhân vật (vua: crown/mian; tướng đang ra trận: helmet/winged_helmet/pheasant;",
            "quan đang chầu: official/futou; sư: none + bald). Khi cần đội, ưu tiên mũ để lộ tóc: guan, lotus, feathers, phoenix.",
            "KHÔNG dùng turban / scarf / headband / hood / kerchief cho nhân vật chính — quấn khăn làm mất kiểu tóc đặc trưng;",
            "chỉ dùng cho dân thường, lính, đám đông.",
            "NHÂN VẬT CHÍNH / QUAN TRỌNG: mỗi người một kiểu tóc KHÁC NHAU (chọn trong danh sách hair_style ở trên, ưu tiên",
            "các kiểu có hình dáng rõ: ponytail, half_up, ribbon_bun, side_swept, side_locks, messy_bun, spiky, crop, high_forehead, long_wild, wild, low_tail, curly, braids, side_braid, long_waves, loops,",
            "high_bun, coiled, balding...), cộng trang phục + màu riêng, KHÔNG trùng tổ hợp với nhân vật nào khác của phim;",
            "thêm adorn (sẹo, bịt mắt, hoa tai, trâm) để tách những người cùng tầng lớp.",
            "- skin: một trong " + ", ".join(f"{k} ({v})" for k, v in CH_SKINS.items()) + " — hoặc #rrggbb.",
            "- Màu: main = màu chính áo, second = màu phụ (vạt, nẹp), trim = viền / kim loại, belt = đai, skirt = vạt dưới,",
            "  hem = gấu áo, armor_color = màu giáp lộ ở ngực (robe_armor), hat_color / hat_trim / hat_accent (lông, ngọc,",
            "  lông trĩ...), cape_color / flag_color / pole_color (cán vũ khí). Trường không dùng: \"\".",
            "  Phối màu tương phản rõ, khác các nhân vật đang có để nhận ra từ xa, nhưng hợp thời đại và địa vị.",
            "- chest: mirror (hộ tâm kính) / beast (mặt thú); pauldrons: có giáp vai (armor, robe_armor).",
            "- blush: má hồng (nữ, trẻ con).",
            "- id: snake_case không dấu, ngắn (vd tu_si_phat_giao). label: tên tiếng Việt + mô tả trang phục trong ngoặc.",
            "- roles: 4–10 từ khoá vai tiếng Việt (chữ thường) mà kịch bản hay dùng để gọi nhân vật này.",
            "Ví dụ (nhân vật đã có):", json.dumps(CHAR_EXAMPLE, ensure_ascii=False)]
    elif kind == "location":
        base += [
            "Bối cảnh khổ ngang 16:9. Toạ độ x, y, w, h, points đều là TỈ LỆ 0–1 theo chiều rộng / chiều cao khung",
            "(x = 0 trái → 1 phải; y = 0 trên → 1 dưới). Vẽ theo thứ tự: phần tử sau đè lên phần tử trước.",
            "- outdoor: true = ngoài trời (app tự vẽ bầu trời đến đường chân trời horizon, khoảng 0.45–0.6);",
            "  false = trong nhà (tự vẽ tường hậu + sàn bằng rect/ground, phủ kín khung).",
            "- variants: 1–3 biến thể thời gian. Ngoài trời: day, dusk, night, fog. Trong nhà: indoor, night.",
            "  App tự phủ màu đêm/hoàng hôn/sương và tự thắp đèn lồng, đuốc, lửa — chỉ vẽ bản ban ngày.",
            "- far: lớp xa (núi, đồi, rặng cây xa), mid: lớp chính (nền đất, nhà cửa, cây, đồ vật).",
            "- Nhân vật sẽ đứng trên dải y ≈ 0.88–0.92 tại x ≈ 0.12, 0.3, 0.5, 0.7, 0.88: phần dưới khung phải là",
            "  nền đất/sàn trống, vật lớn đặt ở hai bên hoặc phía sau; đừng che vùng giữa phía dưới.",
            "- Dùng 12–30 phần tử, có tiền cảnh – trung cảnh – hậu cảnh để cảnh có chiều sâu.",
            "Các phần tử vẽ sẵn (kind):", _bullets(LOC_ELEMENTS),
            "- id: snake_case không dấu (vd chua_mot_cot). label: tên ngắn + chi tiết chính trong ngoặc.",
            "- tags: 6–12 từ khoá tiếng Việt (chữ thường) kịch bản hay dùng để chỉ nơi này.",
            "Ví dụ (bối cảnh đã có, viết lại bằng phần tử):", json.dumps(LOC_EXAMPLE, ensure_ascii=False)]
    elif kind == "prop":
        base += [
            "Đạo cụ = MỘT vật nhân vật cầm ở tay phải trong phim (kiếm, giáo, cờ lệnh, quạt, thẻ hốt, chiếu chỉ, đèn lồng…).",
            "Vẽ vật DỰNG THẲNG ĐỨNG trong một hộp vuông, nền TRONG SUỐT (không vẽ nền, không bóng đổ, không bàn tay).",
            "Toạ độ x, y, w, h, points là TỈ LỆ 0–1 của hộp (x trái → phải, y trên → dưới); w,h của oval/circle/glow là",
            "bán kính; width = độ dày nét (tỉ lệ cạnh hộp). Vật canh giữa theo x, đầu trên ở trên, phần cầm/chuôi ở dưới.",
            "Vật dài (giáo, cờ, gậy) kéo gần hết chiều cao hộp; vật ngắn vẫn vẽ to, chiếm 60–90% chiều cao hộp.",
            "- size: chiều cao hộp so với chiều cao người cầm (kiếm 0.45–0.55, giáo / cờ 1.1–1.3, quạt 0.25,",
            "  thẻ hốt 0.15, chiếu chỉ 0.15, đèn lồng 0.3, đuốc 0.35).",
            "- grip_x, grip_y: điểm bàn tay nắm trong hộp (giữa chuôi kiếm; khoảng 0.55–0.65 thân cán giáo/cờ).",
            "- grounded: true nếu đầu dưới chống xuống đất khi đứng (giáo, cờ, gậy) — app tự kéo cho chạm sàn.",
            "- angle: độ nghiêng khi cầm, 0 = dựng đứng, 20–60 = ngả chéo về phía trước mặt (kiếm). grounded thì 0.",
            "- shaded = true cho thân vật chính (khối sáng tối kiểu rối giấy); vài mảng sáng nhỏ alpha 0.2–0.4.",
            "  Nét mảnh (lưỡi, dây, tua) đủ dày để nhìn rõ ở khung nhỏ (width ≥ 0.006). Không chữ thật.",
            "- Dùng 6–30 hình. Các hình (kind):", _bullets(PROP_SHAPES),
            "- id: snake_case không dấu. label: tên vật + chi tiết ngắn. tags: 4–8 từ khoá tiếng Việt chữ thường.",
            "Ví dụ (kiếm):", json.dumps(PROP_EXAMPLE, ensure_ascii=False)]
    return "\n".join(base)


# ------------------------------------------------------------------ làm sạch công thức
def _hex(v, d: str) -> str:
    return v if isinstance(v, str) and HEX.match(v) else d


def _num(v, d: float = 0.0, lo: float = -2.0, hi: float = 3.0) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return d
    return d if math.isnan(f) else max(lo, min(hi, f))


def _asset_id(raw: str, label: str) -> str:
    base = slug(raw or label or "tai_nguyen").replace("-", "_")[:40].strip("_") or "tai_nguyen"
    return base if base.startswith(PREFIX) else PREFIX + base


def _unique(aid: str, exists) -> str:
    out, k = aid, 2
    while exists(out):
        out, k = f"{aid}_{k}", k + 1
    return out


def _words(v, n: int = 14) -> list[str]:
    return [str(x).strip().lower() for x in (v or []) if str(x).strip()][:n]


def _pick(v, d: dict, default: str) -> str:
    return v if v in d else default


def clean_character(r: dict) -> dict:
    gender = r.get("gender") if r.get("gender") in ("male", "female") else "male"
    age = r.get("age") if r.get("age") in ("child", "young", "adult", "old") else "adult"
    skin = r.get("skin") if r.get("skin") in CH_SKINS else _hex(r.get("skin"), "sang")
    outfit = _pick(r.get("outfit"), CH_OUTFITS, "robe")
    main = _hex(r.get("main"), "#2f4a6a")
    second = _hex(r.get("second"), "#a8303c")
    trim = _hex(r.get("trim"), "#e8b33a")
    o = {"style": outfit, "main": main, "second": second, "trim": trim}
    for k in ("belt", "skirt", "hem"):
        if HEX.match(str(r.get(k) or "")):
            o[k] = r[k]
    if outfit in ("armor", "robe_armor"):
        o["chest"] = "beast" if r.get("chest") == "beast" else "mirror"
        o["pauldrons"] = bool(r.get("pauldrons"))
        if HEX.match(str(r.get("armor_color") or "")):
            o["armor"] = o["pauldron_color"] = r["armor_color"]
    hat = _pick(r.get("hat"), CH_HATS, "none")
    h = {"style": hat, "color": _hex(r.get("hat_color"), "#2a2a36"), "trim": _hex(r.get("hat_trim"), "#e8b33a")}
    acc = r.get("hat_accent")
    if HEX.match(str(acc or "")):
        h.update({"plume": acc, "jewel": acc, "fur": acc, "feather": acc})
    chibi = {"skin": skin, "look": .2, "eyes": _pick(r.get("eyes"), CH_EYES, "dash"),
             "brows": _pick(r.get("brows"), CH_BROWS, "none"), "mouth": _pick(r.get("mouth"), CH_MOUTH, "none"),
             "beard": _pick(r.get("beard"), CH_BEARD, "none") if gender == "male" else "none",
             "blush": bool(r.get("blush")),
             "hair": {"style": _pick(r.get("hair_style"), CH_HAIR, "slick"), "color": _hex(r.get("hair_color"), "#2f2a30")},
             "adorn": list(dict.fromkeys(x for x in (r.get("adorn") or []) if x in CH_ADORN))[:3],
             "hat": h, "outfit": o,
             "extras": list(dict.fromkeys(x for x in (r.get("extras") or []) if x in CH_EXTRAS))[:3]}
    if HEX.match(str(r.get("beard_color") or "")):
        chibi["beard_color"] = r["beard_color"]
    if HEX.match(str(r.get("hair_accent") or "")):
        chibi["hair"].update({"pin": r["hair_accent"], "band": r["hair_accent"]})
    for src, dst in (("cape_color", "cape"), ("pole_color", "pole")):
        if HEX.match(str(r.get(src) or "")):
            chibi[dst] = r[src]
    if HEX.match(str(r.get("flag_color") or "")):
        chibi["flag"] = {"color": r["flag_color"], "border": trim, "mark": True}
    return {"label": str(r.get("label") or "Nhân vật mới")[:80], "era": r.get("era") if r.get("era") in ("viet", "trung") else "viet",
            "roles": _words(r.get("roles")), "gender": gender, "age": age, "chibi": chibi}


def _clean_el(e: dict, kinds) -> dict | None:
    if not isinstance(e, dict) or e.get("kind") not in kinds:
        return None
    pts = [_num(p, 0.0) for p in (e.get("points") or [])][:80]
    return {"kind": e["kind"], "x": _num(e.get("x")), "y": _num(e.get("y")), "w": _num(e.get("w"), 0, 0, 3),
            "h": _num(e.get("h"), 0, 0, 3), "r": _num(e.get("r"), 0, 0, 1), "points": pts[: len(pts) // 2 * 2],
            "color": _hex(e.get("color"), "#8a6a4a"), "color2": _hex(e.get("color2"), ""),
            "alpha": _num(e.get("alpha"), 1, 0, 1) or 1.0, "width": _num(e.get("width"), 0, 0, 0.2),
            "rotate": _num(e.get("rotate"), 0, -360, 360), "count": int(_num(e.get("count"), 0, -1, 40)),
            "shaded": bool(e.get("shaded"))}


def clean_location(r: dict) -> dict:
    outdoor = bool(r.get("outdoor", True))
    allowed = ("day", "dusk", "night", "fog") if outdoor else ("indoor", "night")
    variants = list(dict.fromkeys(v for v in r.get("variants") or [] if v in allowed))[:3] or [allowed[0]]
    return {"label": str(r.get("label") or "Bối cảnh mới")[:80],
            "era": r.get("era") if r.get("era") in ("viet", "trung", "chung") else "chung",
            "tags": _words(r.get("tags")), "outdoor": outdoor, "horizon": _num(r.get("horizon"), 0.55, 0.2, 0.85),
            "variants": variants,
            "far": [x for x in (_clean_el(e, LOC_ELEMENTS) for e in (r.get("far") or [])[:40]) if x],
            "mid": [x for x in (_clean_el(e, LOC_ELEMENTS) for e in (r.get("mid") or [])[:80]) if x]}


def clean_prop(r: dict) -> dict:
    grounded = bool(r.get("grounded"))
    return {"label": str(r.get("label") or "Đạo cụ mới")[:80], "tags": _words(r.get("tags")),
            "size": _num(r.get("size"), 0.45, 0.06, 1.5), "grip": [_num(r.get("grip_x"), 0.5, 0, 1), _num(r.get("grip_y"), 0.7, 0, 1)],
            "grounded": grounded, "angle": 0.0 if grounded else _num(r.get("angle"), 0, -90, 90),
            "shapes": [x for x in (_clean_el(e, PROP_SHAPES) for e in (r.get("shapes") or [])[:80]) if x]}


# ------------------------------------------------------------------ vẽ công thức
def _shaded(c: skia.Canvas, path: skia.Path, col: str, a: float = 1.0) -> None:
    """Khối rối giấy: nền + bóng dưới + sáng trên (cắt theo hình)."""
    c.drawPath(path, fill(col, a))
    b = path.computeTightBounds()
    c.save()
    c.clipPath(path, doAntiAlias=True)
    c.drawRect(b, skia.Paint(AntiAlias=True, Shader=skia.GradientShader.MakeLinear(
        [skia.Point(0, b.top()), skia.Point(0, b.bottom())],
        [color(shade(col, 0.12), 0.55 * a), color(col, 0), color(col, 0), color(shade(col, -0.25), 0.6 * a)],
        [0, 0.35, 0.6, 1])))
    c.restore()


def _pts(e: dict, W: float, H: float) -> list[tuple[float, float]]:
    p = e["points"]
    return [(p[i] * W, p[i + 1] * H) for i in range(0, len(p) - 1, 2)]


def _draw_shape(c: skia.Canvas, e: dict, W: float, H: float) -> None:
    """Hình cơ bản dùng chung cho bối cảnh và đạo cụ."""
    from .gen.hist_locs import glow, soft
    k, col, a = e["kind"], e["color"], e["alpha"]
    x, y, w, h = e["x"] * W, e["y"] * H, e["w"] * W, e["h"] * H
    path = None
    if k == "rect":
        path = poly([(x, y), (x + w, y), (x + w, y + h), (x, y + h)])
    elif k == "rrect":
        path = rrect(x, y, x + w, y + h, min(w, h) * min(0.5, e["r"]))
    elif k == "oval":
        path = oval(x, y, w, h or w)
    elif k == "circle":
        path = oval(x, y, w, w)
    elif k in ("poly", "smooth") and len(e["points"]) >= 6:
        pts = _pts(e, W, H)
        path = poly(pts) if k == "poly" else smooth(pts, tension=0.4)
    elif k in ("curve", "line") and len(e["points"]) >= 4:
        pts = _pts(e, W, H)
        width = max(2.0, (e["width"] or 0.004) * W) if k == "curve" or e["width"] else max(2.0, (e["h"] or 0.003) * H)
        c.drawPath(smooth(pts, close=False, tension=0.4) if k == "curve" else poly(pts, close=False),
                   stroke(col, width, a))
        return
    elif k == "glow":
        glow(c, x, y, max(4.0, w), col, a if a < 1 else 0.5)
        return
    elif k == "shadow":
        c.drawPath(oval(x, y, max(4.0, w), max(2.0, h or w * 0.2)), soft("#000000", min(a, 0.5), max(6.0, w * 0.06)))
        return
    if path is None:
        return
    rot = e["rotate"]
    if rot:
        b = path.computeTightBounds()
        c.save()
        c.rotate(rot, b.centerX(), b.centerY())
    if e["shaded"]:
        _shaded(c, path, col, a)
    else:
        c.drawPath(path, fill(col, a))
    if rot:
        c.restore()


# ---- bối cảnh
def _draw_loc_el(c: skia.Canvas, e: dict, lights: list, tod: str) -> None:
    from .gen import hist_locs as hl
    W, H = hl.W, hl.H
    k, col, col2 = e["kind"], e["color"], e["color2"]
    x, y, w, h = e["x"] * W, e["y"] * H, e["w"] * W, e["h"] * H
    seed = int(abs(e["x"] * 997 + e["y"] * 131)) + 3
    night = tod in ("night", "dusk")
    if k == "mountains":
        hl.mountains(c, y, h, col, seed, max(3, min(12, e["count"] or 7)))
    elif k == "hills":
        hl.hills(c, y, h, col, seed)
    elif k == "ground":
        hl.vgrad(c, 0, y, W, y + max(h, 4), [col, col2 or shade(col, -0.18)])
    elif k == "water":
        hl.water(c, y, y + max(h, 4), col, col2 or shade(col, -0.25), seed)
    elif k == "wall":
        hl.wall_bricks(c, x, y, x + w, y + h, col)
    elif k == "building":
        roof_h = h * 0.42
        wall_t = y - (h - roof_h)
        c.drawRect(hl.R(x - w * 0.42, wall_t, x + w * 0.42, y), fill(col))
        n = max(3, int(w / 170))
        for i in range(n):
            cx = x - w * 0.38 + i * (w * 0.76) / (n - 1)
            c.drawRect(hl.R(cx - w * 0.015, wall_t + 20, cx + w * 0.015, y), fill(shade(col, -0.3)))
        c.drawRect(hl.R(x - w * 0.42, y - 18, x + w * 0.42, y + 10), fill(shade(col, -0.35)))
        hl.curved_roof(c, x, wall_t + roof_h * 0.1, w / 2, roof_h, col2 or "#6a4a40")
        lights.append((x, y - h * 0.3, w * 0.35, "#ffb060"))
    elif k == "roof":
        hl.curved_roof(c, x, y, w / 2, h, col)
    elif k == "column":
        hl.column(c, x, y, y + h, max(8.0, w), col)
    elif k == "gate":
        roof_h = h * 0.3
        top = y - (h - roof_h)
        c.drawRect(hl.R(x - w / 2, top, x + w / 2, y), fill(col))
        c.drawRect(hl.R(x - w / 2, top, x + w / 2, top + h * 0.05), fill(shade(col, -0.12)))
        aw = w * 0.28
        c.drawRect(hl.R(x - aw, top + (y - top) * 0.42, x + aw, y), fill("#2a2018"))
        c.drawPath(oval(x, top + (y - top) * 0.42, aw, (y - top) * 0.22), fill("#2a2018"))
        hl.curved_roof(c, x, top, w * 0.58, roof_h, col2 or "#6a4a40")
        lights.append((x, top + (y - top) * 0.6, w * 0.4, "#ffb060"))
    elif k == "tree":
        hl.round_tree(c, x, y, max(20.0, w), col, col2 or "#5a4636", seed)
    elif k == "banyan":
        hl.banyan(c, x, y, max(0.2, min(1.6, e["h"] or 1.0)), col, col2 or "#5a4636", seed)
    elif k == "bamboo":
        hl.bamboo(c, x, y, max(60.0, h), col, seed, max(2, min(10, e["count"] or 5)))
    elif k == "pine":
        hh = max(80.0, h)
        c.drawPath(poly([(x - hh * 0.03, y), (x + hh * 0.03, y), (x + hh * 0.015, y - hh * 0.5), (x - hh * 0.015, y - hh * 0.5)]),
                   fill(col2 or "#5a4636"))
        for i in range(4):
            t = i / 4
            ty, bw = y - hh * (0.25 + t * 0.6), hh * (0.32 - t * 0.06)
            c.drawPath(smooth([(x - bw, ty + hh * 0.08), (x - bw * 0.3, ty - hh * 0.05), (x + bw * 0.4, ty - hh * 0.06),
                               (x + bw, ty + hh * 0.06), (x, ty + hh * 0.12)], tension=0.4),
                       fill(shade(col, 0.06 * (i % 2))))
    elif k == "lantern":
        r = max(10.0, w)
        hl.lantern(c, x, y, r, col, lit=night)
        lights.append((x, y, r * 5, "#ff8a3a"))
    elif k == "banner":
        hl.banner(c, x, y, y + max(80.0, h), col, col2 or "#f3d36a", seed=seed)
    elif k == "torch":
        hl.torch_post(c, x, y, max(60.0, h), lit=night)
        lights.append((x, y - h, 320, "#ff8a3a"))
    elif k == "tent":
        from .gen.hist_locs import _tent
        _tent(c, x, y, max(40.0, w), max(40.0, h), col)
    elif k == "boat":
        from .gen.hist_locs import _junk
        _junk(c, x, y, max(0.15, min(1.5, e["w"] or 0.6)), col, col2 or "#c8b084", -1 if e["count"] < 0 else 1)
    elif k == "fence":
        hh = max(20.0, h)
        step = max(30.0, hh * 0.7)
        xx = 0.0
        while xx < W + step:
            c.drawPath(poly([(xx, y - hh * 0.6), (xx + step * 0.36, y - hh), (xx + step * 0.72, y - hh * 0.6),
                             (xx + step * 0.72, y), (xx, y)]), fill(col))
            xx += step
        c.drawLine(0, y - hh * 0.4, W, y - hh * 0.4, stroke(shade(col, -0.3), max(4.0, hh * 0.08)))
    elif k == "rock":
        ww, hh = max(20.0, w), max(16.0, h)
        rock = smooth([(x - ww / 2, y), (x - ww * 0.42, y - hh * 0.6), (x - ww * 0.1, y - hh), (x + ww * 0.3, y - hh * 0.85),
                       (x + ww / 2, y - hh * 0.3), (x + ww * 0.45, y)], tension=0.35)
        _shaded(c, rock, col)
    elif k == "lotus":
        rng = random.Random(seed)
        for _ in range(max(1, min(20, e["count"] or 5))):
            lx, ly = x + rng.uniform(-w / 2, w / 2), y + rng.uniform(-30, 30)
            r = rng.uniform(40, 80)
            c.drawPath(oval(lx, ly, r, r * 0.35), fill("#4a7a3a"))
            c.drawPath(oval(lx, ly, r * 0.7, r * 0.22), fill("#5a8a4a"))
            if rng.random() < 0.5:
                c.drawPath(smooth([(lx - 18, ly - 10), (lx, ly - 60), (lx + 18, ly - 10)], tension=0.4), fill("#e8a0b0"))
    elif k == "fire":
        s = max(40.0, w)
        for i in range(5):
            a = math.radians(i * 36 + 10)
            c.drawLine(x - math.cos(a) * s, y, x + math.cos(a) * s, y - s * 0.25, stroke("#4a3020", s * 0.18))
        if night:
            for (kk, fc) in ((1.0, "#ff6a1a"), (0.66, "#ffb43a"), (0.36, "#fff0a0")):
                c.drawPath(smooth([(x - s * 0.8 * kk, y - 20), (x - s * 0.35 * kk, y - s * 1.7 * kk), (x + 10, y - s * 2.5 * kk),
                                   (x + s * 0.5 * kk, y - s * 1.4 * kk), (x + s * 0.8 * kk, y - 20)], tension=0.4), fill(fc))
            lights.append((x, y - s, s * 5, "#ff8a3a"))
    else:
        _draw_shape(c, e, W, H)


def render_location(aid: str, rec: dict, out_root: Path = LOCATIONS) -> list[str]:
    """Vẽ công thức bối cảnh thành các biến thể thời gian (cùng định dạng hist_locs). Trả về các mã đã ghi."""
    from .gen import hist_locs as hl
    W, H = hl.W, hl.H
    ids = []
    for i, tod in enumerate(rec["variants"]):
        far = hl.surface()
        fc = far.getCanvas()
        lights: list = []
        # lót nền kín khung: không để lộ khe đen giữa lớp xa và lớp chính
        under = next((e["color"] for e in rec["mid"] if e["kind"] in ("ground", "water", "rect")), "#9a8a62")
        if rec["outdoor"]:
            hz = rec["horizon"] * H
            hl.sky(fc, "night" if tod == "night" else "dusk" if tod == "dusk" else "fog" if tod == "fog" else "day", hz + 40, 7)
            fc.drawRect(hl.R(0, hz + 39, W, H), fill(under))
        else:
            fc.drawRect(hl.R(0, 0, W, H), fill(under))
        for e in rec["far"]:
            _draw_loc_el(fc, e, lights, tod)
        mid = hl.surface()
        mc = mid.getCanvas()
        for e in rec["mid"]:
            _draw_loc_el(mc, e, lights, tod)
        f_img, m_img = hl._finish(far, mid, tod, lights)
        slots = {"left": hl.slot(W * 0.3, H * 0.9, 0.95), "center": hl.slot(W * 0.5, H * 0.92, 1.0),
                 "right": hl.slot(W * 0.7, H * 0.9, 0.95), "far_left": hl.slot(W * 0.12, H * 0.88, 0.9),
                 "far_right": hl.slot(W * 0.88, H * 0.88, 0.9)}
        sc = hl.Scene(f_img, m_img, slots, slots["center"]["y"])
        vid = aid if i == 0 else f"{aid}__{tod}"
        label = f"{rec['label']} — {hl.TOD_VI.get(tod, tod)}"
        meta = {"id": vid, "name": rec["label"], "size": [W, H], "time_of_day": hl.TOD_SCHEMA.get(tod, "day"), "bg": "bg.png",
                "floor_y": round(sc.floor_y), "slots": sc.slots, "signs": [],
                "profile": {"label": label, "base": aid, "variant": tod, "era": rec["era"],
                            "tags": rec["tags"] + [hl.TOD_VI.get(tod, tod)],
                            "time_variants": [aid if j == 0 else f"{aid}__{t}" for j, t in enumerate(rec["variants"])],
                            "style": "cutout"},
                "provenance": {"kind": "ai_recipe", "generator": "sutoon.ai_assets"},
                "recipe": rec if i == 0 else None}
        hl._write(out_root / vid, sc, meta)
        ids.append(vid)
    return ids


# ---- đạo cụ cầm tay
PROP_PX = 1024


def render_prop(aid: str, rec: dict, out_root: Path = PROPS) -> str:
    """Vẽ đạo cụ lên hộp vuông nền trong suốt (giữ nguyên hộp để điểm cầm đúng tỉ lệ) + ảnh thu nhỏ trên nền giấy."""
    import numpy as np
    S = PROP_PX
    s = skia.Surface(S, S)
    c = s.getCanvas()
    c.clear(skia.ColorTRANSPARENT)
    for e in rec["shapes"]:
        _draw_shape(c, e, S, S)
    img = s.makeImageSnapshot()
    a = img.toarray()[:, :, 3]
    ys, xs = np.nonzero(a > 8)
    if not len(ys):
        raise RuntimeError("Công thức đạo cụ không vẽ ra hình nào. Hãy thử lại.")
    box = [float(xs.min()) / S, float(ys.min()) / S, float(xs.max() + 1) / S, float(ys.max() + 1) / S]
    out_root.mkdir(parents=True, exist_ok=True)
    save_png(img, out_root / f"{aid}.png")
    tw, th_ = 480, 270
    t = skia.Surface(tw, th_)
    tc = t.getCanvas()
    tc.clear(color("#e8dcc0"))
    bw, bh = (box[2] - box[0]) * S, (box[3] - box[1]) * S
    k = min(tw * 0.8 / max(bw, 1), th_ * 0.86 / max(bh, 1))
    src = skia.Rect.MakeLTRB(box[0] * S, box[1] * S, box[2] * S, box[3] * S)
    dst = skia.Rect.MakeXYWH((tw - bw * k) / 2, (th_ - bh * k) / 2, bw * k, bh * k)
    tc.drawImageRect(img, src, dst, skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kLinear))
    (out_root / "thumbs").mkdir(exist_ok=True)
    save_png(t.makeImageSnapshot(), out_root / "thumbs" / f"{aid}.png")
    meta = {"id": aid, "label": rec["label"], "tags": rec["tags"], "image": f"{aid}.png", "style": "cutout",
            "size": rec["size"], "grip": rec["grip"], "grounded": rec["grounded"], "angle": rec["angle"], "box": box,
            "provenance": {"kind": "ai_recipe", "generator": "sutoon.ai_assets"}, "recipe": rec}
    (out_root / f"{aid}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return aid


# ---- nhân vật
def render_character(aid: str, rec: dict, out_root: Path = CHARACTERS) -> str:
    from .gen.chibi_cast import profile
    from .render import chibi
    rc = dict(rec["chibi"], id=aid, name=rec["label"].split(" (")[0],
              request=rec.get("request", ""), project=rec.get("project", ""), engine=rec.get("engine", ""))
    chibi.make_character(aid, rc, out_root, profile(rec),
                         {"kind": "ai_recipe", "generator": "sutoon.ai_assets", "note": f"Nhân vật tạo bằng {ENGINE_NAMES.get(rec.get('engine'), 'Claude')}."})
    return aid


# ------------------------------------------------------------------ kho: tồn tại / xoá
def _exists(kind: str, aid: str) -> bool:
    if kind == "character":
        return (CHARACTERS / aid).exists()
    if kind == "location":
        return (LOCATIONS / aid).exists() or any(LOCATIONS.glob(f"{aid}__*"))
    return (PROPS / f"{aid}.json").exists()


def delete(kind: str, aid: str) -> None:
    """Xoá tài nguyên do AI tạo (chỉ mã ai_*)."""
    if kind not in KINDS or not re.fullmatch(r"ai_[a-z0-9_]+", aid or ""):
        raise ValueError("Chỉ xoá được tài nguyên do AI tạo (mã bắt đầu bằng ai_).")
    if kind == "character":
        shutil.rmtree(CHARACTERS / aid, ignore_errors=True)
    elif kind == "location":
        for d in [LOCATIONS / aid, *LOCATIONS.glob(f"{aid}__*")]:
            shutil.rmtree(d, ignore_errors=True)
    else:
        for f in (PROPS / f"{aid}.json", PROPS / f"{aid}.png", PROPS / "thumbs" / f"{aid}.png"):
            f.unlink(missing_ok=True)


def delete_all(unassign: bool = True) -> dict:
    """Xoá MỌI tài nguyên do AI tạo trong kho (nhân vật, bối cảnh, đạo cụ mã ai_*) và — unassign — gỡ chúng khỏi mọi
    dự án (vai / nơi trở về "chưa có tài nguyên", đồ cầm tay ai_* bị bỏ) để tạo lại từ đầu."""
    n = {"character": 0, "location": 0, "prop": 0, "projects": 0}
    for d in list(CHARACTERS.glob("ai_*")):
        if d.is_dir():
            shutil.rmtree(d, ignore_errors=True)
            n["character"] += 1
    for d in list(LOCATIONS.glob("ai_*")):
        if d.is_dir():
            shutil.rmtree(d, ignore_errors=True)
            n["location"] += "__" not in d.name
    if PROPS.exists():
        for f in list(PROPS.glob("ai_*.json")):
            n["prop"] += 1
            for g in (f, PROPS / f"{f.stem}.png", PROPS / "thumbs" / f"{f.stem}.png"):
                g.unlink(missing_ok=True)
    if unassign:
        from . import project as P
        for pr in P.list_projects():
            try:
                sb = P.load_sb(pr["name"])
            except (OSError, ValueError):
                sb = None
            hit = False
            for c in sb.characters if sb else []:
                if (c.asset_id or "").startswith(PREFIX):
                    c.asset_id, c.asset_manual, hit = None, False, True
                if c.stages:   # giai đoạn trang phục (bộ ảnh ai_*__*) mất theo
                    c.stages, hit = [], True
            for l in sb.locations if sb else []:
                if (l.asset_id or "").startswith(PREFIX):
                    l.asset_id, hit = None, True
            for sh in sb.shots if sb else []:
                for ci in sh.characters:
                    if (ci.prop or "").startswith(PREFIX):
                        ci.prop, hit = None, True
            af = P.pdir(pr["name"]) / "analysis.json"     # kết quả chuyển thể: "asset" gợi ý cho lần chia shot sau
            if af.exists():
                def scrub(x):
                    nonlocal hit
                    if isinstance(x, dict):
                        for k, v in list(x.items()):
                            if isinstance(v, str) and v.startswith(PREFIX):    # "asset": gợi ý; "keep": tên -> mã đã chọn
                                hit = True
                                if k == "asset":
                                    x[k] = ""
                                else:
                                    del x[k]
                            else:
                                scrub(v)
                    elif isinstance(x, list):
                        for v in x:
                            scrub(v)
                a = P._read(af)
                if a:
                    before = hit
                    hit = False
                    scrub(a)
                    if hit:
                        af.write_text(json.dumps(a, ensure_ascii=False, indent=1), encoding="utf-8")
                    hit = hit or before
            if hit:
                if sb is not None:
                    P.save_sb(pr["name"], sb)
                n["projects"] += 1
    return n


def thumb(kind: str, aid: str) -> str:
    return {"character": f"/assets/characters/{aid}/preview.png", "location": f"/assets/locations/{aid}/thumb.png",
            "prop": f"/assets/props/thumbs/{aid}.png"}[kind] + f"?v={int(time.time())}"

# ------------------------------------------------------------------ bộ AI: Claude (mặc định), ChatGPT hoặc Gemini
ENGINE_NAMES = {"claude": "Claude", "chatgpt": "ChatGPT", "gemini": "Gemini"}


def engine() -> str:
    """Bộ AI đang chọn trong Cài đặt; mặc định Claude (giá trị cũ "codex" = ChatGPT)."""
    e = str(settings.ai().get("engine") or "claude")
    e = {"codex": "chatgpt"}.get(e, e)
    return e if e in ENGINE_NAMES else "claude"


def check_engine(eng: str = "claude") -> None:
    if eng == "chatgpt":
        from . import chatgpt
        if not chatgpt.connected():
            raise RuntimeError("Chưa đăng nhập ChatGPT — vào Tài khoản & Cài đặt → Đăng nhập ChatGPT, "
                               "hoặc chọn lại Claude ở mục Bộ AI tạo tài nguyên.")
        return
    if eng == "gemini":
        from . import gemini_cli
        st = gemini_cli.state()
        if not st["installed"]:
            raise RuntimeError("Chưa có Antigravity CLI (Gemini) trên máy — vào Tài khoản & Cài đặt → Cài Antigravity CLI.")
        if not gemini_cli.any_ready():
            raise RuntimeError("Chưa đăng nhập Gemini — vào Tài khoản & Cài đặt → Đăng nhập Gemini.")
        return
    from . import claude_code
    st = claude_code.state()
    if not st["installed"]:
        raise RuntimeError("Chưa có Claude Code trên máy — vào Tài khoản & Cài đặt → Cài Claude Code.")
    if not claude_code.any_ready():
        raise RuntimeError("Chưa đăng nhập Claude — vào Tài khoản & Cài đặt → Đăng nhập Claude.")


def _generate(prompt: str, sch: dict, eng: str | None = None) -> dict:
    if (eng or engine()) == "chatgpt":
        from . import chatgpt
        g = settings.gpt()   # dùng chung mô hình / mức suy luận đã chọn ở thẻ ChatGPT
        raw = chatgpt.generate(prompt, sch, g.get("model", ""), timeout=600, effort=g.get("effort", ""))
    elif (eng or engine()) == "gemini":
        from . import gemini_cli
        a = settings.ai()
        raw = gemini_cli.generate(prompt, sch, a.get("gemini_model", ""), timeout=600, effort=a.get("gemini_effort", ""),
                                  system=gemini_cli.SYSTEM.replace("trợ lý cho app làm phim", "hoạ sĩ thiết kế tài nguyên cho phim"))
    else:
        from . import claude_code
        a = settings.ai()
        raw = claude_code.generate(prompt, sch, a.get("claude_model", ""), timeout=600, effort=a.get("claude_effort", ""))
    return json.loads(raw)


def _ensure_tod(rec: dict, tod: str) -> None:
    """Bối cảnh tạo cho dự án phải có biến thể đúng thời điểm cảnh cần (đêm, hoàng hôn...)."""
    for one in (tod or "").split(","):   # nhiều nơi cùng dùng 1 bối cảnh mới: "night,day"
        one = one.strip()
        if not one:
            continue
        want = {"indoor": "indoor" if not rec["outdoor"] else "day"}.get(one, one)
        if want == "indoor" and rec["outdoor"]:
            want = "day"
        if want not in rec["variants"] and want in (("indoor", "night") if not rec["outdoor"] else ("day", "dusk", "night", "fog")):
            rec["variants"] = (rec["variants"] + [want])[:4]


def create(kind: str, desc: str, era: str = "", feedback: str = "", avoid: list[str] | None = None,
           project: str = "", need_tod: str = "", eng: str | None = None) -> dict:
    """Hỏi AI công thức rồi vẽ vào kho với MÃ MỚI (không ghi đè: mọi phương án đều được giữ trong kho).

    `avoid` = các mã đã tạo / đang dùng mà người dùng chưa ưng -> AI phải ra phương án khác.
    `project` = dự án đang làm: prompt kèm kịch bản + tài nguyên đã tạo cho dự án để đồng bộ phong cách.
    Trả về {kind, id, label, thumb}."""
    if kind not in KINDS:
        raise ValueError("Loại tài nguyên không hợp lệ.")
    if not desc.strip():
        raise ValueError("Hãy mô tả tài nguyên cần tạo.")
    eng = eng or engine()
    r = _generate(build_prompt(kind, desc, era, feedback, avoid, project), schema(kind), eng)
    rec = {"character": clean_character, "location": clean_location, "prop": clean_prop}[kind](r)
    rec["request"] = desc.strip()[:600]
    rec["project"] = project
    rec["engine"] = eng
    if kind == "location":
        _ensure_tod(rec, need_tod)
    if kind != "character" and not (rec.get("mid") or rec.get("shapes")):
        raise RuntimeError(f"{ENGINE_NAMES[eng]} trả về công thức trống. Hãy thử lại hoặc mô tả rõ hơn.")
    aid = _unique(_asset_id(str(r.get("id") or ""), rec["label"]), lambda a: _exists(kind, a))
    if kind == "character":
        render_character(aid, rec)
    elif kind == "location":
        render_location(aid, rec)
    else:
        render_prop(aid, rec)
    log.info("%s tạo %s: %s", ENGINE_NAMES[eng], kind, aid)
    return {"kind": kind, "id": aid, "label": rec["label"], "thumb": thumb(kind, aid)}


# ------------------------------------------------------------------ đề xuất tài nguyên riêng cho dự án
PLAN_MAX = 40


def plan_schema() -> dict:
    s = {"type": "string"}
    arr = {"type": "array", "items": s}
    return {"type": "object", "properties": {
        "items": {"type": "array", "items": {"type": "object", "properties": {
            "kind": {"type": "string", "enum": ["character", "location", "prop"]}, "targets": arr,
            "action": {"type": "string", "enum": ["create", "reuse"]}, "reuse_id": s, "name": s,
            "era": {"type": "string", "enum": ["viet", "trung", "chung"]}, "desc": s, "reason": s}}},
        "keep": {"type": "array", "items": {"type": "object", "properties": {
            "kind": {"type": "string", "enum": ["character", "location"]}, "targets": arr, "reason": s}}}}}


def audit(project: str) -> dict:
    """Rà TỪNG SHOT của dự án (máy làm, không cần AI): mọi vai / bối cảnh / đồ cầm tay đang dùng, cái nào
    thiếu tài nguyên, những vai / nơi đang dùng CHUNG một tài nguyên (có thể là trùng), và tài nguyên của cả bộ phim
    (các tập khác) để đồng bộ. Vai đám đông, bản riêng theo shot (id@shot) tính theo vai gốc."""
    from . import asset_library as lib
    from . import project as P
    from . import series as S
    from .nametags import is_crowd
    from .render import handheld
    sb = P.load_sb(project)
    if sb is None or not sb.shots:
        raise RuntimeError("Dự án chưa có shot — chuyển thể kịch bản trước rồi mới rà tài nguyên.")
    cat = lib.catalog()
    cm = {c["id"]: c for c in cat["characters"]}
    lm = {l["id"]: l for l in cat["locations"]}
    ser = S.series_of(project)
    owners = (set(S.episodes(ser)) | {project}) if ser else {project}
    shots_c: dict[str, list[str]] = {}
    shots_l: dict[str, list[str]] = {}
    props = {}
    for sh in sb.shots:
        shots_l.setdefault(sh.location, []).append(sh.id)
        for ci in sh.characters:
            shots_c.setdefault(ci.id.split("@")[0], []).append(sh.id)
            if ci.prop and not handheld.resolve(ci.prop):   # đồ cầm tay không có trong kho
                cd = sb.character(ci.id)
                props.setdefault(ci.prop, []).append({"id": f"{sh.id}|{ci.id}", "who": cd.name if cd else ci.id})
    chars = []
    for c in sb.characters:
        if "@" in c.id or c.id not in shots_c:
            continue
        a = c.asset_id or ""
        chars.append({"id": c.id, "name": c.name, "role": c.role or "", "desc": c.description or "",
                      "gender": c.gender, "age": c.age, "crowd": is_crowd(c.name), "n": len(shots_c[c.id]),
                      "asset": a, "missing": a not in cm, "label": cm.get(a, {}).get("label", ""),
                      "era": cm.get(a, {}).get("era", ""), "own": cm.get(a, {}).get("project") in owners})
    locs = []
    for l in sb.locations:
        if l.id not in shots_l:
            continue
        a = l.asset_id or ""
        meta = lm.get(a, {})
        locs.append({"id": l.id, "name": l.name, "desc": l.description or "", "tod": l.time_of_day,
                     "n": len(shots_l[l.id]), "asset": a, "base": meta.get("base", a), "missing": a not in lm,
                     "label": meta.get("label", ""), "era": meta.get("era", ""), "own": meta.get("project") in owners})
    # bộ phim: vai / nơi của các tập khác (đang giữ tài nguyên nào) -> đồng bộ + tránh trùng giữa các tập
    others_c, others_l = [], []
    if ser:
        reg = S.load(ser)
        mine_c = {S.key(c["name"]) for c in chars}
        mine_l = {S.key(l["name"]) for l in locs}
        for k, v in (reg.get("characters") or {}).items():
            if v.get("asset_id") in cm:
                others_c.append({"key": k, "name": v.get("name") or k, "asset": v["asset_id"], "same": k in mine_c})
        for k, v in (reg.get("locations") or {}).items():
            a = v.get("asset_id")
            if a in lm:
                others_l.append({"key": k, "name": v.get("name") or k, "asset": a, "base": lm[a]["base"], "same": k in mine_l})
    # đang dùng chung một tài nguyên (nhân vật: cùng mã; bối cảnh: cùng bộ biến thể)
    def clusters(items, field, others):
        g: dict[str, list[str]] = {}
        for it in items:
            if not it["missing"]:
                g.setdefault(it[field], []).append(it["id"])
        outside = {}
        for o in others:
            if not o["same"]:
                outside.setdefault(o[field], []).append("~" + o["name"])
        return {a: ids + outside.get(a, []) for a, ids in g.items() if len(ids) + len(outside.get(a, [])) > 1}
    lib_c = [c for c in cat["characters"] if c.get("project") in owners and c["id"].startswith(PREFIX)]
    lib_l = [l for l in cat["locations"] if l.get("project") in owners and l["id"] == l["base"]]
    return {"title": sb.title, "chars": chars, "locs": locs,
            "props": [{"id": k, "name": k, "targets": v} for k, v in props.items()],
            "others_c": others_c, "others_l": others_l,
            "dup_c": clusters(chars, "asset", others_c), "dup_l": clusters(locs, "base", others_l),
            "lib_c": [{"id": c["id"], "label": c["label"], "request": (c.get("request") or "")[:160]} for c in lib_c],
            "lib_l": [{"id": l["id"], "label": l["label"], "request": (l.get("request") or "")[:160]} for l in lib_l],
            "series": ser or ""}


def plan_prompt(project: str, a: dict | None = None) -> str:
    a = a or audit(project)
    def cl(c):
        return (f"- id={c['id']}: {c['name']}{' [đám đông]' if c['crowd'] else ''} | vai: {c['role'] or '-'} | "
                f"{c['desc'] or '-'} | {c['gender']}, {c['age']} | {c['n']} shot | "
                + ("THIẾU tài nguyên" if c["missing"] else f"đang dùng: {c['asset']} ({c['label']})"))
    def ll(l):
        return (f"- id={l['id']}: {l['name']} | {l['desc'] or '-'} | {l['tod']} | {l['n']} shot | "
                + ("THIẾU tài nguyên" if l["missing"] else f"đang dùng: {l['base']} ({l['label']})"))
    names = {c["id"]: c["name"] for c in a["chars"]} | {l["id"]: l["name"] for l in a["locs"]}
    def dl(d):
        return [f"- {k}: " + "; ".join(f"{i} ({names.get(i, i[1:])})" if not i.startswith("~") else f"{i} (tập khác)"
                                       for i in v) for k, v in d.items()] or ["- (không có)"]
    return "\n".join([
        f"Bạn là đạo diễn hình ảnh của phim hoạt hình lịch sử \"{a['title']}\" làm bằng app SửToon.",
        "Máy đã rà từng shot của tập này. Nhiệm vụ: lên danh sách tài nguyên cần TẠO MỚI hoặc DÙNG LẠI để (1) không shot",
        "nào thiếu tài nguyên và (2) hai nhân vật KHÁC NHAU không dùng chung một hình, hai nơi KHÁC NHAU không dùng chung",
        "một bối cảnh — đồng bộ với các tập khác của bộ phim. Chỉ trả về JSON đúng schema.",
        "", project_context(project), "",
        "NHÂN VẬT CỦA TẬP:", *map(cl, a["chars"]), "",
        "BỐI CẢNH CỦA TẬP:", *map(ll, a["locs"]), "",
        "ĐỒ CẦM TAY THIẾU:", *([f"- {p['name']}: " + ", ".join(t["id"] + f" ({t['who']})" for t in p["targets"])
                               for p in a["props"]] or ["- (không có)"]), "",
        "NHÂN VẬT ĐANG DÙNG CHUNG MỘT HÌNH (mã hình: các vai):", *dl(a["dup_c"]), "",
        "BỐI CẢNH ĐANG DÙNG CHUNG MỘT NỀN (mã nền: các nơi):", *dl(a["dup_l"]), "",
        "TÀI NGUYÊN ĐÃ TẠO RIÊNG CHO BỘ PHIM (dùng lại được bằng action=reuse):",
        *([f"- nhân vật {c['id']}: {c['label']} — {c['request']}" for c in a["lib_c"]]
          + [f"- bối cảnh {l['id']}: {l['label']} — {l['request']}" for l in a["lib_l"]] or ["- (chưa có)"]), "",
        "QUY TẮC:",
        "- Mọi mục THIẾU phải có trong items (create, hoặc reuse nếu tài nguyên của bộ phim đúng là người / nơi đó).",
        "- Với mỗi nhóm dùng chung: xét ai / nơi nào thật sự là CÙNG một người / một nơi. Cùng một nơi khác giờ (ban đêm /",
        "  ban ngày, một năm sau…) hay cùng một người gọi tên khác là CÙNG -> ghi vào keep (targets = các id đó, dùng",
        "  \"~tên\" cho vai / nơi của tập khác). Khác nhau -> mỗi người / nơi khác cần 1 item riêng. Trong một nhóm,",
        "  tối đa MỘT nhóm cùng nhau được giữ tài nguyên đang dùng (ưu tiên nhóm xuất hiện nhiều shot nhất).",
        "- Vai đám đông: hai đội quân / đám dân KHÁC phe, khác tầng lớp phải khác hình; cùng một đội ngũ thì giữ chung.",
        "- targets: các id cùng dùng tài nguyên mới (cùng một người / một nơi). kind=prop: \"shot|vai\".",
        "- action=reuse chỉ khi reuse_id ở danh sách tài nguyên của bộ phim và đúng là người / nơi đó, không đang là",
        "  người / nơi khác.",
        "- name: tên ngắn tiếng Việt. desc: mô tả hình ảnh cụ thể đủ để hoạ sĩ vẽ (nhân vật: trang phục, màu, tuổi, nét",
        "  riêng để PHÂN BIỆT với các vai từng dùng chung hình; nhân vật chính: nêu rõ kiểu tóc / mũ / trang phục đặc trưng",
        "  riêng (ưu tiên đầu trần lộ tóc, không quấn khăn), không lặp kiểu tóc của người khác; bối cảnh: công trình, cảnh vật). reason: 1 câu.",
    ])


_TOD_WORDS = re.compile(r"\b(ban|buổi|lúc|về|trong|giữa)\s+(đêm|ngày|sáng|trưa|chiều|tối|hoàng hôn)\b|"
                       r"\b(một|hai|ba|mấy|vài)\s+(năm|tháng|ngày)\s+sau\b")


def same_key(name: str) -> str:
    """Khoá "cùng một người / một nơi": tên chuẩn hoá, bỏ cụm chỉ thời điểm ("ban đêm", "một năm sau"…)."""
    from .series import key
    return " ".join(_TOD_WORDS.sub(" ", key(name)).split()) or key(name)


def _auto_desc(kind: str, e: dict) -> str:
    if kind == "character":
        return ". ".join(x for x in (f"{e['name']} — {e['role']}" if e["role"] else e["name"], e["desc"],
                                     f"{'nữ' if e['gender'] == 'female' else 'nam'}, {e['age']}") if x)
    if kind == "location":
        tod = {"night": "ban đêm", "dusk": "lúc hoàng hôn", "fog": "trời sương", "indoor": "trong nhà"}.get(e.get("tod"), "ban ngày")
        extra = e["desc"] if e["desc"] and same_key(e["desc"]) != same_key(e["name"]) else ""
        return ". ".join(x for x in (e["name"], extra, f"Cảnh {tod}, đúng thời đại của phim") if x)
    return f"Đồ cầm tay: {e['name']}"


def plan(project: str, eng: str | None = None) -> list[dict]:
    """Rà dự án -> AI phân định trùng / tạo / dùng lại -> máy kiểm tra lại: không sót mục thiếu, không còn hai vai /
    hai nơi khác nhau dùng chung tài nguyên. Trả về danh sách mục để người dùng duyệt (start_batch)."""
    from . import asset_library as lib
    from . import series as S
    a = audit(project)
    cat = lib.catalog()
    thumbs = {(k, it["id"]): it["thumb"] for k, key in (("character", "characters"), ("location", "locations"),
                                                         ("prop", "props")) for it in cat[key]}
    ents = {"character": {c["id"]: c for c in a["chars"]}, "location": {l["id"]: l for l in a["locs"]},
            "prop": {t["id"]: {**t, "name": p["name"], "missing": True} for p in a["props"] for t in p["targets"]}}
    out: list[dict] = []
    taken: set[tuple[str, str]] = set()
    sk = {(k, t): same_key(e["name"]) for k, es in ents.items() if k in ("character", "location") for t, e in es.items()}

    def used_by(kind: str, aid: str) -> set[str]:   # vai / nơi (của tập này + tập khác) đang giữ tài nguyên `aid`
        if kind == "character":
            return {c["id"] for c in a["chars"] if c["asset"] == aid} | \
                   {"~" + o["name"] for o in a["others_c"] if o["asset"] == aid and not o["same"]}
        if kind == "location":
            base = next((l["base"] for l in cat["locations"] if l["id"] == aid), aid)
            return {l["id"] for l in a["locs"] if l["base"] == base} | \
                   {"~" + o["name"] for o in a["others_l"] if o["base"] == base and not o["same"]}
        return set()

    def add(kind, targets, name, desc, reason, era="", reuse="", auto=False):
        targets = [t for t in dict.fromkeys(targets) if t in ents[kind] and (kind, t) not in taken]
        keys = {sk[(kind, t)] for t in targets if (kind, t) in sk}
        targets += [t for t in ents[kind] if t not in targets and (kind, t) not in taken and sk.get((kind, t)) in keys]
        if not targets or not desc.strip():
            return
        if reuse and (reuse not in {i["id"] for i in cat[{"character": "characters", "location": "locations",
                                                        "prop": "props"}[kind]]}
                      or used_by(kind, reuse) - set(targets)):
            if auto:
                return   # đồng bộ tự động mà tài nguyên đang là người / nơi khác: bỏ qua
            reuse = ""   # tài nguyên đang là người / nơi khác -> tạo mới, không gộp nhầm
        taken.update((kind, t) for t in targets)
        e0 = ents[kind][targets[0]]
        cur = e0.get("asset", "") if kind in ("character", "location") else ""
        out.append({"kind": kind, "target": targets[0], "targets": targets,
                    "who": ", ".join(ents[kind][t]["name"] if kind != "prop" else f"{t.split('|')[0]} ({ents[kind][t]['who']})"
                                     for t in targets)[:300],
                    "name": (name or e0["name"])[:80], "era": era if era in ("viet", "trung") else (e0.get("era") or ""),
                    "desc": desc.strip()[:800], "reason": reason[:300], "current": "" if e0.get("missing") else cur,
                    "current_thumb": "" if e0.get("missing") else thumbs.get((kind, cur), ""),
                    "reuse": reuse, "reuse_thumb": thumbs.get((kind, reuse), "") if reuse else "", "auto": auto})

    # 1) đồng bộ bộ phim (máy tự làm): vai / nơi cùng tên ở tập khác đã có tài nguyên khác -> dùng lại
    if a["series"]:
        reg = S.load(a["series"])
        for kind, items, sect in (("character", a["chars"], "characters"), ("location", a["locs"], "locations")):
            for e in items:
                v = (reg.get(sect) or {}).get(S.key(e["name"])) or {}
                rid = v.get("asset_id")
                if rid and rid != e["asset"] and (kind, rid) in thumbs:
                    if kind == "location":   # đúng biến thể thời điểm của nơi này
                        base = next(l["base"] for l in cat["locations"] if l["id"] == rid)
                        rid = next((l["id"] for l in cat["locations"] if l["base"] == base and l["time_of_day"] == e["tod"]), rid)
                    add(kind, [e["id"]], e["name"], f"Dùng lại tài nguyên của bộ phim cho {e['name']}",
                        "Đồng bộ với các tập khác của bộ phim (cùng tên).", reuse=rid, auto=True)
    # 2) AI phân định
    r = _generate(plan_prompt(project, a), plan_schema(), eng) if any(
        (a["dup_c"], a["dup_l"], a["props"], [c for c in a["chars"] if c["missing"]],
         [l for l in a["locs"] if l["missing"]])) else {}
    for it in (r.get("items") or [])[:PLAN_MAX]:
        kind = it.get("kind")
        if kind not in ("character", "location", "prop"):
            continue
        reuse = str(it.get("reuse_id") or "").strip() if it.get("action") == "reuse" else ""
        add(kind, [str(t).strip() for t in it.get("targets") or []], str(it.get("name") or ""),
            str(it.get("desc") or "") or (f"Dùng lại {reuse}" if reuse else ""), str(it.get("reason") or ""),
            str(it.get("era") or ""), reuse)
    keep_groups = [{str(t).strip() for t in k.get("targets") or []} for k in (r.get("keep") or [])]
    # 3) máy kiểm tra lại: không sót mục thiếu
    for kind, es in ents.items():
        for t, e in es.items():
            if e.get("missing") and (kind, t) not in taken:
                if kind == "prop":
                    same = [x for x, y in es.items() if y["name"] == e["name"] and (kind, x) not in taken]
                    add(kind, same, e["name"], _auto_desc(kind, e), "Đồ cầm tay chưa có trong kho.", auto=True)
                else:
                    add(kind, [t], e["name"], _auto_desc(kind, e), "Chưa có tài nguyên.", auto=True)
    # 4) ... và không còn hai vai / hai nơi khác nhau giữ chung một tài nguyên
    for kind, dups in (("character", a["dup_c"]), ("location", a["dup_l"])):
        for members in dups.values():
            left = [m for m in members if (kind, m) not in taken]
            groups: list[set[str]] = []
            def mkey(m):
                return same_key(m[1:]) if m.startswith("~") else sk.get((kind, m), m)
            for m in left:   # cùng tên (bỏ thời điểm) hoặc AI ghi cùng nhóm keep -> cùng một người / nơi
                g = next((g for g in groups if any(mkey(m) == mkey(x) for x in g)
                          or any(m in kg and (kg & g) for kg in keep_groups)), None)
                if g is None:
                    groups.append({m})
                else:
                    g.add(m)
            if len(groups) <= 1:
                continue
            def weight(g):   # nhóm giữ tài nguyên cũ: có vai / nơi tập khác, rồi nhiều shot nhất
                return (any(m.startswith("~") for m in g), sum(ents[kind].get(m, {}).get("n", 0) for m in g))
            groups.sort(key=weight, reverse=True)
            for g in groups[1:]:
                ids = [m for m in g if not m.startswith("~")]
                if not ids:
                    continue
                e = ents[kind][ids[0]]
                add(kind, ids, e["name"], _auto_desc(kind, e),
                    f"Đang dùng chung {KINDS[kind]} với {', '.join(ents[kind].get(m, {}).get('name', m.lstrip('~')) for m in groups[0])} — cần riêng.",
                    auto=True)
    # đồng bộ trước, rồi mục THIẾU (shot không dựng được), rồi vai / nơi xuất hiện nhiều
    def n_of(x):
        return sum(ents[x["kind"]].get(t, {}).get("n", 1) for t in x["targets"])
    out.sort(key=lambda x: (x["reuse"] == "", not any(ents[x["kind"]][t].get("missing") for t in x["targets"]),
                            {"character": 0, "location": 1, "prop": 3}[x["kind"]], -n_of(x)))
    # 5) đồ vật trong cảnh: AI đọc lời kể từng shot, tìm đồ vật cần có mà shot chưa có (lỗi thì bỏ qua phần này)
    try:
        out += scene_scan(project, eng)
    except Exception:  # noqa: BLE001
        log.exception("Rà đồ vật trong cảnh lỗi")
    return out


def _scene_schema() -> dict:
    s = {"type": "string"}
    return {"type": "object", "properties": {"items": {"type": "array", "items": {"type": "object", "properties": {
        "name": s, "desc": s, "shots": {"type": "array", "items": {"type": "integer"}}, "reuse_id": s, "reason": s},
        "required": ["name", "shots"]}}}, "required": ["items"]}


def scene_scan(project: str, eng: str | None = None) -> list[dict]:
    """Rà từng shot: đồ vật lời kể / hành động cần có trong cảnh (bàn thờ khi tế lễ, cọc gỗ khi đóng cọc, trống trận,
    chum rượu...) mà shot chưa có -> mục kind="scene" (tạo mới bằng AI hoặc dùng lại đồ có sẵn), gắn vào các shot đó."""
    from . import asset_library as lib
    from . import project as P
    from . import series as S
    from .render import furniture as F
    sb = P.load_sb(project)
    if sb is None or not sb.shots:
        return []
    cat = lib.catalog()
    plab = {x["id"]: x for x in cat["props"]}
    ser = S.series_of(project)
    owners = (set(S.episodes(ser)) | {project}) if ser else {project}
    names = {c.id: c.name for c in sb.characters}
    locs = {l.id: l.name for l in sb.locations}

    def lab(k: str) -> str:
        r = F.resolve(k) or k
        return plab.get(r, {}).get("label", r) if F.is_ai(r) else F.NAMES_VI.get(r, r)

    rows = []
    for k, sh in enumerate(sb.shots):
        txt = re.sub(r"\s+", " ", " ".join(x.text for x in sh.lines if x.text) or (sh.subtitle or "")).strip()[:160]
        have = [lab(p.kind) for p in sh.props] + [lab(i) for p in sh.props for i in p.items]
        held = [c.prop for c in sh.characters if c.prop]
        who = sorted({names.get(c.id.split("@")[0], c.id) for c in sh.characters})
        rows.append(f"{k + 1} | {locs.get(sh.location, sh.location)} | người: {', '.join(who) or '-'}"
                    + (f" | trong cảnh: {', '.join(have)}" if have else "") + (f" | cầm: {', '.join(held)}" if held else "")
                    + f" | {txt}")
    mine = [x for x in cat["props"] if x.get("project") in owners]
    reuse = [f"- {x['id']}: {x['label']}" for x in mine] + [f"- {k}: {v}" for k, v in F.NAMES_VI.items()]
    prompt = "\n".join([
        f"Bạn là hoạ sĩ dựng cảnh của phim hoạt hình lịch sử \"{sb.title}\" làm bằng app SửToon. Đọc từng shot (lời kể,",
        "nơi, người có mặt, đồ vật đang có) và tìm ĐỒ VẬT ĐẶT TRONG CẢNH mà câu chuyện cần nhưng shot CHƯA có. Chỉ trả về",
        "JSON đúng schema.", "", project_context(project), "",
        "SHOT (số | nơi | người | đồ trong cảnh đang có | đồ cầm tay | lời kể):", *rows, "",
        "ĐỒ CÓ SẴN (dùng lại bằng reuse_id nếu đúng món, đúng thời đại):", *reuse, "",
        "QUY TẮC:",
        "- Chỉ đồ vật lời kể nhắc rõ hoặc hành động trong shot không thể thiếu: bàn thờ / bát hương khi tế lễ, cọc gỗ khi",
        "  đóng cọc, trống trận khi thúc quân, chum rượu / mâm cỗ khi khao quân, án thư khi viết chiếu, ngai vàng khi thiết",
        "  triều, kiệu, lều trại, cũi giam, con vật (ngựa, trâu)... Đồ đặt trên mặt đất / mặt bàn, cỡ từ bát hương tới",
        "  con ngựa. KHÔNG: đồ cầm tay (gươm, giáo, cờ cầm tay), công trình / cảnh vật lớn thuộc bối cảnh (thành, sông,",
        "  thuyền lớn, núi), người, đồ vật thời hiện đại.",
        "- Một món dùng cho nhiều shot: gom vào một item, shots = các số shot cần đặt món đó (bỏ shot đã có món đó).",
        "- reuse_id: mã đồ có sẵn đúng món đó, không có thì rỗng (sẽ vẽ mới). desc: mô tả hình dáng, chất liệu, màu đúng",
        "  thời đại để hoạ sĩ vẽ. name: tên ngắn tiếng Việt. reason: 1 câu, trích ý lời kể.",
        f"- Tối đa {SCENE_MAX} món quan trọng nhất; không có gì thiếu thì items = [].",
    ])
    r = _generate(prompt, _scene_schema(), eng)
    out = []
    for it in (r.get("items") or [])[:SCENE_MAX]:
        rid = str(it.get("reuse_id") or "").strip()
        rid = (F.resolve(rid) or "") if rid else ""
        sids = []
        for n in it.get("shots") or []:
            try:
                sh = sb.shots[int(n) - 1]
            except (TypeError, ValueError, IndexError):
                continue
            if len(sh.props) >= 8 or (rid and any(p.kind == rid or rid in p.items for p in sh.props)):
                continue
            if sh.id not in sids:
                sids.append(sh.id)
        name = str(it.get("name") or "").strip()[:80]
        desc = str(it.get("desc") or "").strip()[:800]
        if not sids or not name or not (rid or desc):
            continue
        rthumb = (plab.get(rid, {}).get("thumb", "") if F.is_ai(rid) else f"/api/scene-prop-thumb/{rid}.png") if rid else ""
        no = {s.id: k + 1 for k, s in enumerate(sb.shots)}
        out.append({"kind": "scene", "target": sids[0], "targets": sids[:40],
                    "who": "shot " + ", ".join(str(no[x]) for x in sids[:40]),
                    "name": name, "era": "", "desc": desc or f"Dùng lại {lab(rid)}",
                    "reason": str(it.get("reason") or "")[:300], "current": "", "current_thumb": "",
                    "reuse": rid, "reuse_thumb": rthumb, "auto": False})
    return out


def apply_to_project(project: str, item: dict, aid: str) -> str:
    """Gắn tài nguyên vào mọi vai / nơi / shot trong item["targets"] (cả dự án; bộ phim tự đồng bộ). Trả về mô tả ngắn."""
    from . import asset_library as lib
    from . import project as P
    kind = item["kind"]
    targets = list(item.get("targets") or ([item["target"]] if item.get("target") else []))
    done = 0
    for t in targets:
        sb = P.load_sb(project)
        if kind == "character":
            sh = next((s for s in sb.shots for c in s.characters if c.id.split("@")[0] == t), None)
            if sh is None:
                continue
            ci = next(c for c in sh.characters if c.id.split("@")[0] == t)
            P.replace(project, sh.id, "character", aid, ci.id, "all")
        elif kind == "location":
            sh = next((s for s in sb.shots if s.location == t), None)
            if sh is None:
                continue
            ld = sb.location(t)
            base = next((l["base"] for l in lib.catalog()["locations"] if l["id"] == aid), aid)
            variants = [l for l in lib.catalog()["locations"] if l["base"] == base]
            want = ld.time_of_day if ld else "day"
            best = next((l["id"] for l in variants if l["time_of_day"] == want), None) or \
                next((l["id"] for l in variants if l["time_of_day"] == {"indoor": "day", "day": "indoor"}.get(want)), aid)
            P.replace(project, sh.id, "location", best, None, "all")
        elif kind == "scene":   # đặt thêm đồ vật vào cảnh (shot đã có món đó / đủ 8 món: bỏ qua)
            sh = next((s for s in sb.shots if s.id == t), None)
            if sh is None or len(sh.props) >= 8 or any(p.kind == aid or aid in p.items for p in sh.props):
                continue
            P.replace(project, t, "sprop", aid, "+", "shot")
        elif kind == "prop":
            sid, _, cid = t.partition("|")
            if not any(s.id == sid for s in sb.shots):
                continue
            P.replace(project, sid, "prop", aid, cid, "shot")
        done += 1
    if not done:
        return "đã thêm vào kho"
    return f"đã gắn cho {done} {'shot' if kind in ('prop', 'scene') else KINDS[kind]}"


# ------------------------------------------------------------------ chạy nền (một việc một lúc)
_job: dict = {}
_lock = threading.Lock()


def job() -> dict:
    with _lock:
        return dict(_job)


def _begin(state: dict) -> None:
    global _job
    with _lock:
        if _job.get("state") == "running":
            raise RuntimeError("AI đang làm một việc khác (tạo tài nguyên / phân tích dự án), hãy đợi xong.")
        _job = {"state": "running", "started": time.time(), **state}


def _set(**kw) -> None:
    global _job
    with _lock:
        _job = {**_job, **kw}


def start(kind: str, desc: str, era: str = "", feedback: str = "", avoid: list[str] | None = None,
          after=None, meta: dict | None = None, project: str = "") -> dict:
    """Tạo 1 tài nguyên (chạy nền). `after(result) -> str | None` chạy khi tạo xong (vd áp vào shot).
    `meta` (vd {project, sid, key}) đi kèm trạng thái để UI biết việc đang chạy thuộc shot nào."""
    if kind not in KINDS:
        raise ValueError("Loại tài nguyên không hợp lệ.")
    if not desc.strip():
        raise ValueError("Hãy mô tả tài nguyên cần tạo.")
    eng = engine()
    check_engine(eng)
    _begin({"type": "create", "kind": kind, "desc": desc, "era": era, "engine": eng, **(meta or {}),
            "message": f"{ENGINE_NAMES[eng]} đang thiết kế {KINDS[kind]}…"})

    def run() -> None:
        try:
            res = create(kind, desc, era, feedback, avoid, project or (meta or {}).get("project", ""), eng=eng)
            msg = f"Đã tạo {KINDS[kind]}: {res['label']}"
            if after is not None:
                _set(message="Đang áp dụng vào shot…")
                extra = after(res)
                if extra:
                    msg += " — " + extra
            _set(state="done", result=res, ended=time.time(), message=msg)
        except Exception as e:  # noqa: BLE001
            log.exception("Tạo tài nguyên bằng AI lỗi")
            _set(state="error", message=str(e), ended=time.time())

    threading.Thread(target=run, daemon=True).start()
    return job()


def start_plan(project: str) -> dict:
    """Rà từng shot, đề xuất tài nguyên thiếu / cần tách riêng (chạy nền; kết quả ở job()['plan'])."""
    eng = engine()
    check_engine(eng)
    _begin({"type": "plan", "project": project, "engine": eng,
            "message": f"Đang rà từng shot; {ENGINE_NAMES[eng]} phân định nhân vật / bối cảnh trùng và lên danh sách cần tạo…"})

    def run() -> None:
        try:
            items = plan(project, eng)
            if not items:
                _set(state="done", plan=[], ended=time.time(), message="Đã rà mọi shot: không thiếu tài nguyên nào, "
                     "không có nhân vật / bối cảnh khác nhau dùng chung tài nguyên.")
                return
            more = len(items) - PLAN_MAX
            _set(state="done", plan=items[:PLAN_MAX], ended=time.time(),
                 message=f"Đã rà mọi shot: cần {len(items)} tài nguyên." + (
                     f" Hiện {PLAN_MAX} mục quan trọng nhất; tạo xong bấm ↻ Rà lại để làm tiếp {more} mục còn lại."
                     if more > 0 else ""))
        except Exception as e:  # noqa: BLE001
            log.exception("Đề xuất tài nguyên lỗi")
            _set(state="error", message=str(e), ended=time.time())

    threading.Thread(target=run, daemon=True).start()
    return job()


def start_shot_all(project: str, sid: str, items: list[dict], era: str = "", feedback: str = "",
                   apply_one=None, on_done=None) -> dict:
    """Tạo lại CẢ SHOT: lần lượt mọi thành phần đã chọn [{kind, target, name, desc, avoid, tod}] (bối cảnh, nhân vật,
    đạo cụ). Xong mỗi mục gọi `apply_one(item, result)` để gắn ngay vào shot; hết lượt gọi `on_done()` (dựng lại
    shot một lần). Lỗi một mục không dừng cả lượt."""
    items = [i for i in items if i.get("kind") in KINDS and str(i.get("desc") or "").strip()][:16]
    if not items:
        raise ValueError("Chưa chọn thành phần nào để tạo lại.")
    eng = engine()
    check_engine(eng)
    rows = [{"kind": i.get("ui_kind") or i["kind"], "target": i.get("ui_target") or i.get("target") or "",
             "name": i.get("name") or KINDS[i["kind"]], "state": "wait"} for i in items]
    _begin({"type": "shot_all", "project": project, "sid": sid, "key": f"{sid}|all|", "engine": eng, "items": rows,
            "done": 0, "total": len(items), "kind": "all",
            "message": f"{ENGINE_NAMES[eng]} đang tạo lại cả shot {sid}: 1/{len(items)} {rows[0]['name']}…"})

    def run() -> None:
        ok, first = 0, None
        for k, it in enumerate(items):
            rows[k]["state"] = "running"
            _set(items=[dict(r) for r in rows],
                 message=f"{ENGINE_NAMES[eng]} đang tạo lại cả shot {sid}: {k + 1}/{len(items)} {rows[k]['name']}…")
            try:
                res = create(it["kind"], it["desc"], era, feedback, list(it.get("avoid") or []), project,
                             it.get("tod") or "", eng)
                note = apply_one(it, res) if apply_one is not None else ""
                rows[k].update(state="done", result=res, note=note or "")
                first = first or res
                ok += 1
            except Exception as e:  # noqa: BLE001
                log.exception("Tạo lại thành phần của shot lỗi")
                rows[k].update(state="error", note=str(e))
            _set(items=[dict(r) for r in rows], done=k + 1)
        msg = f"Đã tạo lại {ok}/{len(items)} thành phần của shot {sid}."
        if ok and on_done is not None:
            extra = on_done()
            if extra:
                msg += " " + extra
        _set(state="done" if ok else "error", result=first, ended=time.time(), message=msg)

    threading.Thread(target=run, daemon=True).start()
    return job()


def start_batch(project: str, items: list[dict], on_done=None) -> dict:
    """Tạo lần lượt các mục đã chọn cho dự án và gắn vào dự án. Lỗi một mục không dừng cả lô."""
    items = [i for i in items if i.get("kind") in PLAN_KINDS and (str(i.get("desc") or "").strip() or i.get("reuse"))][:PLAN_MAX]
    if not items:
        raise ValueError("Chưa chọn tài nguyên nào để tạo.")
    eng = engine()
    check_engine(eng)
    rows = [{"kind": i["kind"], "name": i.get("name") or PLAN_NAMES[i["kind"]], "state": "wait"} for i in items]
    _begin({"type": "batch", "project": project, "engine": eng, "items": rows, "done": 0, "total": len(items),
            "message": f"{ENGINE_NAMES[eng]} đang tạo 1/{len(items)}…"})

    def run() -> None:
        ok = 0
        for k, it in enumerate(items):
            rows[k]["state"] = "running"
            _set(items=[dict(r) for r in rows], message=f"{ENGINE_NAMES[eng]} đang tạo {k + 1}/{len(items)}: {rows[k]['name']}…")
            try:
                if it["kind"] == "scene" and it.get("reuse") and not it["reuse"].startswith(PREFIX):   # đồ vẽ sẵn
                    from .render import furniture as F
                    if not F.resolve(it["reuse"]):
                        raise ValueError(f"Không có đồ vật {it['reuse']}")
                    res = {"kind": "prop", "id": F.resolve(it["reuse"]), "label": it.get("name") or it["reuse"],
                           "thumb": f"/api/scene-prop-thumb/{F.resolve(it['reuse'])}.png"}
                elif it.get("reuse") and _exists("prop" if it["kind"] == "scene" else it["kind"], it["reuse"]):   # tài nguyên có sẵn của bộ phim
                    k = "prop" if it["kind"] == "scene" else it["kind"]
                    res = {"kind": k, "id": it["reuse"], "label": it.get("name") or it["reuse"], "thumb": thumb(k, it["reuse"])}
                else:
                    avoid = [it["current"]] if it.get("current") else []   # khác hình đang dùng chung với vai / nơi khác
                    desc = it["desc"] if not it.get("name") else f"{it['name']} — {it['desc']}"
                    if it["kind"] == "character":
                        from . import distinct
                        if any(distinct.is_main(project, t) for t in it.get("targets") or [it.get("target")] if t):
                            desc = distinct.MAIN_NOTE + desc
                    tod = ""
                    if it["kind"] == "location":   # đủ biến thể thời điểm cho mọi nơi dùng bối cảnh mới
                        from . import project as P
                        sb = P.load_sb(project)
                        tods = [ld.time_of_day for t in (it.get("targets") or [it.get("target")]) if t
                                for ld in [sb.location(t)] if ld]
                        tod = ",".join(dict.fromkeys(tods))
                    if it["kind"] == "scene":
                        res = create("prop", SCENE_PREFIX + desc, it.get("era", ""), "", avoid, project, "", eng)
                    else:
                        res = create(it["kind"], desc, it.get("era", ""), "", avoid, project, tod, eng)
                note = apply_to_project(project, it, res["id"])
                rows[k].update(state="done", result=res, note=note)
                ok += 1
            except Exception as e:  # noqa: BLE001
                log.exception("Tạo tài nguyên cho dự án lỗi")
                rows[k].update(state="error", note=str(e))
            _set(items=[dict(r) for r in rows], done=k + 1)
        msg = f"Đã tạo / gắn {ok}/{len(items)} tài nguyên cho dự án."
        if ok and on_done is not None:
            extra = on_done()
            if extra:
                msg += " " + extra
        _set(state="done" if ok else "error", ended=time.time(), message=msg)

    threading.Thread(target=run, daemon=True).start()
    return job()
