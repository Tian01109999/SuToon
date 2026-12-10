"""Bộ động tác cho phim lịch sử (keyframe theo xương; định dạng đọc bởi render.actions).

Quy ước: giá trị track = góc xoay (độ) so với tư thế nghỉ; `bone.x|y|sx|sy` = dịch/co giãn. `_r` = tay/chân phía
nhân vật hướng mặt (xa), `_l` = phía gần. Góc âm ở arm_r_up = giơ tay về phía trước/lên.
"""
from __future__ import annotations

import json
from pathlib import Path

ARMS_REST = {"arm_l_up": [[0, 4]], "arm_r_up": [[0, -4]], "arm_l_low": [[0, -6]], "arm_r_low": [[0, 6]]}

ACTIONS: dict[str, dict] = {
    "idle": {"label": "Đứng yên", "loop": True, "duration": 4.0, "tracks": {
        "arm_l_up": [[0, 4], [2, 6], [4, 4]], "arm_r_up": [[0, -4], [2, -6], [4, -4]],
        "arm_l_low": [[0, -6], [2, -8], [4, -6]], "arm_r_low": [[0, 6], [2, 8], [4, 6]],
        "head": [[0, 0], [1.6, 1.2], [3, -1], [4, 0]], "torso": [[0, 0], [2, 0.6], [4, 0]]}},
    "talk": {"label": "Nói (vung tay)", "loop": True, "duration": 2.6, "tracks": {
        "head": [[0, 0], [0.7, 2.5], [1.3, -1.5], [2, 2], [2.6, 0]], "head.y": [[0, 0], [0.7, 2], [1.3, 0], [2, 2], [2.6, 0]],
        "torso": [[0, 0], [1.3, 1.5], [2.6, 0]],
        "arm_r_up": [[0, -6], [0.9, -26], [1.7, -16], [2.6, -6]], "arm_r_low": [[0, 6], [0.9, -46], [1.7, -28], [2.6, 6]],
        "hand_r": [[0, 0], [0.9, -14], [1.7, -4], [2.6, 0]],
        "arm_l_up": [[0, 4], [1.3, 7], [2.6, 4]], "arm_l_low": [[0, -6], [1.3, -14], [2.6, -6]]}},
    "walk": {"label": "Đi bộ", "loop": True, "duration": 1.1, "move": {"x_per_s": 150}, "tracks": {
        "leg_l_up": [[0, 13], [0.55, -13], [1.1, 13]], "leg_r_up": [[0, -13], [0.55, 13], [1.1, -13]],
        "leg_l_low": [[0, 4], [0.27, 24], [0.55, 2], [1.1, 4]], "leg_r_low": [[0, 2], [0.55, 4], [0.82, 24], [1.1, 2]],
        "arm_l_up": [[0, -12], [0.55, 12], [1.1, -12]], "arm_r_up": [[0, 12], [0.55, -12], [1.1, 12]],
        "arm_l_low": [[0, -10]], "arm_r_low": [[0, -10]],
        "hip.y": [[0, 0], [0.27, -6], [0.55, 0], [0.82, -6], [1.1, 0]], "torso": [[0, 2]]}},
    "run": {"label": "Chạy", "loop": True, "duration": 0.6, "move": {"x_per_s": 420}, "tracks": {
        "leg_l_up": [[0, 30], [0.3, -30], [0.6, 30]], "leg_r_up": [[0, -30], [0.3, 30], [0.6, -30]],
        "leg_l_low": [[0, 10], [0.15, 60], [0.3, 10], [0.6, 10]], "leg_r_low": [[0, 10], [0.3, 10], [0.45, 60], [0.6, 10]],
        "arm_l_up": [[0, -35], [0.3, 30], [0.6, -35]], "arm_r_up": [[0, 30], [0.3, -35], [0.6, 30]],
        "arm_l_low": [[0, -70]], "arm_r_low": [[0, -70]], "torso": [[0, 8]], "head": [[0, -4]],
        "hip.y": [[0, 0], [0.15, -12], [0.3, 0], [0.45, -12], [0.6, 0]]}},
    "point": {"label": "Chỉ tay", "loop": False, "duration": 1.0, "slots": {"hand_r": "point"}, "tracks": {
        "arm_r_up": [[0, -6], [0.45, -88], [1, -84]], "arm_r_low": [[0, 6], [0.45, -6], [1, -4]],
        "torso": [[0, 0], [0.45, 3], [1, 2.5]], "head": [[0, 0], [0.45, -3], [1, -2]],
        "arm_l_up": [[0, 4]], "arm_l_low": [[0, -8]]}},
    "nod": {"label": "Gật đầu", "loop": True, "duration": 1.3, "tracks": {
        "head": [[0, 0], [0.3, 7], [0.6, 0], [0.95, 5], [1.3, 0]], "head.y": [[0, 0], [0.3, 4], [0.6, 0], [0.95, 3], [1.3, 0]],
        **ARMS_REST}},
    "shake_head": {"label": "Lắc đầu", "loop": True, "duration": 1.2, "tracks": {
        "head.x": [[0, 0], [0.3, -6], [0.6, 6], [0.9, -6], [1.2, 0]], "head": [[0, 0], [0.3, -3], [0.6, 3], [0.9, -3], [1.2, 0]],
        **ARMS_REST}},
    "bow": {"label": "Vái chào (chắp tay cúi)", "loop": False, "duration": 1.6, "slots": {"hand_l": "fist", "hand_r": "fist"},
            "ik": {"arm_r": {"to": "chest", "dx": 0.05, "dy": -0.1, "bend": "down", "reach": 0.6, "w": [[0, 0], [0.4, 1]]},
                   "arm_l": {"to": "chest", "dx": 0.05, "dy": -0.1, "bend": "down", "reach": 0.6, "w": [[0, 0], [0.4, 1]]}},
            "tracks": {"torso": [[0, 0], [0.5, 22], [1.1, 22], [1.6, 8]], "head": [[0, 0], [0.5, 10], [1.6, 4]]}},
    "salute": {"label": "Ôm quyền / chắp tay trước ngực", "loop": False, "duration": 1.0,
               "slots": {"hand_l": "open", "hand_r": "fist"},
               "ik": {"arm_r": {"to": "chest", "dx": 0.06, "dy": -0.05, "bend": "down", "reach": 0.55, "w": [[0, 0], [0.35, 1]]},
                      "arm_l": {"to": "chest", "dx": 0.08, "dy": -0.06, "bend": "down", "reach": 0.55, "w": [[0, 0], [0.35, 1]]}},
               "tracks": {"torso": [[0, 0], [0.35, 5]], "head": [[0, 0], [0.35, 4]]}},
    "kneel": {"label": "Quỳ", "loop": True, "duration": 4.0, "ground": True, "tracks": {
        "leg_l_up": [[0, 3]], "leg_r_up": [[0, -3]], "leg_l_low.sy": [[0, 0.2]], "leg_r_low.sy": [[0, 0.2]],
        "arm_l_up": [[0, -8]], "arm_r_up": [[0, 8]], "arm_l_low": [[0, -14]], "arm_r_low": [[0, 14]],
        "torso": [[0, 0], [2, 1], [4, 0]], "head": [[0, 4]]}},
    "kneel_report": {"label": "Quỳ tâu (chắp tay)", "loop": False, "duration": 1.2, "ground": True,
                     "slots": {"hand_l": "fist", "hand_r": "fist"},
                     "ik": {"arm_r": {"to": "chin", "dx": 0.1, "dy": 0.5, "bend": "down", "reach": 0.6, "w": [[0, 0], [0.4, 1]]},
                            "arm_l": {"to": "chin", "dx": 0.1, "dy": 0.5, "bend": "down", "reach": 0.6, "w": [[0, 0], [0.4, 1]]}},
                     "tracks": {"leg_l_up": [[0, 3]], "leg_r_up": [[0, -3]], "leg_l_low.sy": [[0, 0.2]],
                                "leg_r_low.sy": [[0, 0.2]], "torso": [[0, 0], [0.4, 14], [1.2, 12]], "head": [[0, 0], [0.4, 8]]}},
    "kowtow": {"label": "Rập đầu lạy", "loop": True, "duration": 2.4, "ground": True, "slots": {"hand_l": "open", "hand_r": "open"},
               "tracks": {"leg_l_up": [[0, 3]], "leg_r_up": [[0, -3]], "leg_l_low.sy": [[0, 0.2]], "leg_r_low.sy": [[0, 0.2]],
                          "torso": [[0, 10], [0.8, 48], [1.4, 48], [2.4, 10]], "head": [[0, 4], [0.8, 16], [2.4, 4]],
                          "arm_l_up": [[0, -10], [0.8, -60], [1.4, -60], [2.4, -10]],
                          "arm_r_up": [[0, -14], [0.8, -64], [1.4, -64], [2.4, -14]],
                          "arm_l_low": [[0, -20]], "arm_r_low": [[0, -20]]}},
    "raise_arm": {"label": "Giơ tay hô (xung trận)", "loop": False, "duration": 1.0, "slots": {"hand_r": "fist"},
                  "tracks": {"arm_r_up": [[0, -6], [0.35, -165], [1, -160]], "arm_r_low": [[0, 6], [0.35, -10], [1, -6]],
                             "torso": [[0, 0], [0.35, -3]], "head": [[0, 0], [0.35, -8]],
                             "arm_l_up": [[0, 4], [0.35, 14]], "arm_l_low": [[0, -6], [0.35, -40]]}},
    "sword_strike": {"label": "Vung kiếm chém", "loop": True, "duration": 1.0, "hold": "sword", "slots": {"hand_r": "fist"},
                     "tracks": {"arm_r_up": [[0, -150], [0.35, -150], [0.55, -30], [1, -150]],
                                "arm_r_low": [[0, -20], [0.55, -10], [1, -20]],
                                "torso": [[0, -6], [0.55, 14], [1, -6]], "head": [[0, -4], [0.55, 6], [1, -4]],
                                "leg_l_up": [[0, -10]], "leg_r_up": [[0, 14]], "leg_r_low": [[0, 10]],
                                "arm_l_up": [[0, 20]], "arm_l_low": [[0, -30]]}},
    "hold_weapon": {"label": "Cầm vũ khí đứng gác", "loop": True, "duration": 4.0, "slots": {"hand_r": "fist"},
                    "tracks": {"arm_r_up": [[0, -18]], "arm_r_low": [[0, -40]], "hand_r": [[0, 0]],
                               "arm_l_up": [[0, 4]], "arm_l_low": [[0, -6]], "torso": [[0, 0], [2, 0.8], [4, 0]],
                               "head": [[0, 0], [2, 1], [4, 0]]}},
    "think": {"label": "Suy nghĩ (tay chống cằm)", "loop": False, "duration": 1.0, "slots": {"hand_r": "fist"},
              "ik": {"arm_r": {"to": "chin", "dx": 0.05, "dy": 0.3, "bend": "down", "reach": 0.5, "w": [[0, 0], [0.4, 1]]}},
              "tracks": {"head": [[0, 0], [0.4, -5]], "arm_l_up": [[0, 4]], "arm_l_low": [[0, -40]]}},
    "angry": {"label": "Giận dữ (nắm tay)", "loop": True, "duration": 1.6, "slots": {"hand_l": "fist", "hand_r": "fist"},
              "default_expression": "angry", "tracks": {
                  "arm_l_up": [[0, 10]], "arm_r_up": [[0, -10]], "arm_l_low": [[0, -24]], "arm_r_low": [[0, 24]],
                  "torso": [[0, 4], [0.8, 6], [1.6, 4]], "head": [[0, -2], [0.4, 2], [0.8, -2], [1.6, -2]]}},
    "scared": {"label": "Sợ hãi (lùi, đưa tay)", "loop": True, "duration": 1.2, "slots": {"hand_l": "open", "hand_r": "open"},
               "default_expression": "scared", "tracks": {
                   "torso": [[0, -6]], "head": [[0, -6], [0.3, -4], [0.6, -6], [1.2, -6]],
                   "arm_r_up": [[0, -70]], "arm_r_low": [[0, -60]], "arm_l_up": [[0, -40]], "arm_l_low": [[0, -70]],
                   "hip.x": [[0, 0], [0.3, -2], [0.6, 0]]}},
    "sit": {"label": "Ngồi", "loop": True, "duration": 4.0, "sit": True, "tracks": {
        "leg_l_up": [[0, -82]], "leg_r_up": [[0, -82]], "leg_l_low": [[0, 82]], "leg_r_low": [[0, 82]],
        "leg_r_up.x": [[0, -14]], "leg_l_up.x": [[0, 8]],
        "arm_l_up": [[0, -16], [2, -14], [4, -16]], "arm_l_low": [[0, -48], [2, -45], [4, -48]],
        "arm_r_up": [[0, -12], [2, -10], [4, -12]], "arm_r_low": [[0, -44], [2, -42], [4, -44]],
        "torso": [[0, 2], [2, 3], [4, 2]], "head": [[0, -1], [2, 0.5], [4, -1]]}},
    "cry": {"label": "Khóc (tay che mặt)", "loop": True, "duration": 1.6, "default_expression": "crying",
            "slots": {"hand_l": "open", "hand_r": "open"},
            # mỗi bàn tay úp lên đúng mắt bên mình (ngón hướng lên), khuỷu dạt ra ngoài, bắp tay rút ngắn (khuỷu
            # chĩa về phía người xem) -> hai tay không bắt chéo che kín mặt, vẫn thấy miệng mếu và nước mắt
            "ik": {"arm_r": {"to": "eyes", "dx": 0.17, "dy": 0.08, "bend": "out", "reach": 0.42, "w": [[0, 1]],
                             "hand_abs": -90, "up_scale": 0.72},
                   "arm_l": {"to": "eyes", "dx": 0.17, "dy": 0.08, "bend": "out", "reach": 0.42, "w": [[0, 1]],
                             "hand_abs": -90, "up_scale": 0.72}},
            "tracks": {"head": [[0, 8], [0.4, 10], [0.8, 8], [1.6, 8]], "torso": [[0, 6], [0.8, 8], [1.6, 6]],
                       "arm_r_up.sy": [[0, 0.72]], "arm_l_up.sy": [[0, 0.72]]}},
    # nằm: xoay cả người nằm ngang trên sàn (hoặc giường: "sleep", hay lời kể nói giường / ốm) — vẫn thở, chớp mắt
    "lie": {"label": "Nằm (mở mắt)", "loop": True, "duration": 4.0, "lie": True, "tracks": {
        "arm_l_up": [[0, 4]], "arm_l_low": [[0, 8]], "arm_r_up": [[0, -6]], "arm_r_low": [[0, -10]],
        "leg_l_up": [[0, 3]], "leg_r_up": [[0, -4]], "head": [[0, -6], [2, -4], [4, -6]]}},
    "sleep": {"label": "Ngủ (nằm nhắm mắt, trên giường)", "loop": True, "duration": 5.0, "lie": True, "eyes": "closed",
              "slots": {"mouth": "X"}, "tracks": {
                  "arm_l_up": [[0, 6]], "arm_l_low": [[0, 14]], "arm_r_up": [[0, -10]], "arm_r_low": [[0, -24]],
                  "leg_l_up": [[0, 2]], "leg_r_up": [[0, -8]], "leg_r_low": [[0, 10]], "head": [[0, -8]]}},
    "lie_wounded": {"label": "Bị thương nằm (rên)", "loop": True, "duration": 2.4, "lie": True,
                    "default_expression": "tired", "tracks": {
                        "arm_l_up": [[0, 6]], "arm_l_low": [[0, 20]], "arm_r_up": [[0, 25]], "arm_r_low": [[0, 55]],
                        "leg_l_up": [[0, -18]], "leg_l_low": [[0, 30]], "leg_r_up": [[0, -4]],
                        "head": [[0, -14], [1.2, -10], [2.4, -14]], "torso": [[0, 0], [1.2, 2], [2.4, 0]]}},
    "dead": {"label": "Tử trận (nằm)", "loop": False, "duration": 1.0, "lie": True, "eyes": "closed", "still": True,
             "slots": {"mouth": "A"}, "tracks": {
                 "arm_l_up": [[0, 3]], "arm_l_low": [[0, 6]], "arm_r_up": [[0, -9]], "arm_r_low": [[0, -12]],
                 "leg_l_up": [[0, 4]], "leg_r_up": [[0, -6]], "head": [[0, -11]]}},
}

# đồ cầm gợi ý (CharacterInShot.prop) cho động tác — dùng ở parser kịch bản
LABELS = {k: v["label"] for k, v in ACTIONS.items()}


def build(out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    res = []
    for name, d in ACTIONS.items():
        data = {k: v for k, v in d.items() if k != "label"}
        data["name"] = name
        f = out / f"{name}.json"
        txt = json.dumps(data, ensure_ascii=False, indent=1)
        # chỉ ghi khi nội dung đổi: mtime file động tác nằm trong hash shot (project.shot_hash) — ghi lại y nguyên
        # sẽ làm mọi shot đã dựng thành "cần dựng lại"
        if not f.exists() or f.read_text(encoding="utf-8") != txt:
            f.write_text(txt, encoding="utf-8")
        res.append(f)
    return res
