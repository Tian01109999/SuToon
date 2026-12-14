"""Bộ động tác cho nhân vật chibi (keyframe theo xương; định dạng đọc bởi render.actions).

Nhân vật chibi không có tay chân: xương root -> hip -> torso -> neck -> head (+ hand_l / hand_r để gắn đồ cầm).
Mọi động tác quy về chuyển động thân: nói = gật đầu, đi / chạy = trượt + nảy, quỳ / lạy = cúi thân, ngồi = hạ thấp,
giận = rung, sợ = run lùi, chết / nằm = ngã nằm. Giá trị track = góc xoay (độ, dương = cúi về phía mặt nhìn);
`bone.x|y|sx|sy` = dịch / co giãn (đơn vị puppet, cao 1000).
"""
from __future__ import annotations

import json
from pathlib import Path


ACTIONS: dict[str, dict] = {
    "idle": {"label": "Đứng yên", "loop": True, "duration": 4.0, "tracks": {
        "head": [[0, 0], [1.6, 1.5], [3, -1], [4, 0]], "torso": [[0, 0], [2, 0.6], [4, 0]]}},
    "talk": {"label": "Nói (gật gù)", "loop": True, "duration": 1.4, "tracks": {
        "head": [[0, 0], [0.35, 6], [0.7, 0], [1.05, 4], [1.4, 0]], "head.y": [[0, 0], [0.35, 4], [0.7, 0], [1.05, 3], [1.4, 0]],
        "torso": [[0, 0], [0.7, 1.2], [1.4, 0]]}},
    "walk": {"label": "Đi bộ (trượt, nảy nhẹ)", "loop": True, "duration": 0.6, "move": {"x_per_s": 150}, "tracks": {
        "hip.y": [[0, 0], [0.15, -16], [0.3, 0], [0.45, -16], [0.6, 0]],
        "torso": [[0, -2], [0.3, 2], [0.6, -2]], "head": [[0, 2], [0.3, -1], [0.6, 2]]}},
    "run": {"label": "Chạy (trượt nhanh, nảy)", "loop": True, "duration": 0.36, "move": {"x_per_s": 420}, "tracks": {
        "hip.y": [[0, 0], [0.09, -30], [0.18, 0], [0.27, -30], [0.36, 0]],
        "torso": [[0, 9], [0.18, 11], [0.36, 9]], "head": [[0, -4], [0.18, -2], [0.36, -4]]}},
    "point": {"label": "Chỉ (ngẩng, nhoài về trước)", "loop": False, "duration": 1.0, "tracks": {
        "torso": [[0, 0], [0.4, 6], [1, 5]], "head": [[0, 0], [0.4, -6], [1, -5]]}},
    "nod": {"label": "Gật đầu", "loop": True, "duration": 1.2, "tracks": {
        "head": [[0, 0], [0.3, 10], [0.6, 0], [0.9, 8], [1.2, 0]], "head.y": [[0, 0], [0.3, 6], [0.6, 0], [0.9, 5], [1.2, 0]]}},
    "shake_head": {"label": "Lắc đầu", "loop": True, "duration": 1.0, "tracks": {
        "head.x": [[0, 0], [0.25, -12], [0.5, 12], [0.75, -12], [1.0, 0]], "head": [[0, 0], [0.25, -5], [0.5, 5], [0.75, -5], [1.0, 0]]}},
    "bow": {"label": "Vái chào (cúi người)", "loop": False, "duration": 1.6, "tracks": {
        "torso": [[0, 0], [0.5, 26], [1.1, 26], [1.6, 8]], "head": [[0, 0], [0.5, 10], [1.6, 4]]}},
    "salute": {"label": "Ôm quyền / chắp tay (cúi nhẹ)", "loop": False, "duration": 1.0, "tracks": {
        "torso": [[0, 0], [0.35, 10], [1.0, 8]], "head": [[0, 0], [0.35, 6], [1.0, 5]]}},
    "kneel": {"label": "Quỳ (hạ thấp, cúi)", "loop": True, "duration": 4.0, "tracks": {
        "hip.y": [[0, 30]], "torso": [[0, 12], [2, 13], [4, 12]], "head": [[0, 6]]}},
    "kneel_report": {"label": "Quỳ tâu (hạ thấp, cúi sâu)", "loop": False, "duration": 1.2, "tracks": {
        "hip.y": [[0, 0], [0.4, 30]], "torso": [[0, 0], [0.4, 22], [1.2, 20]], "head": [[0, 0], [0.4, 10]]}},
    "kowtow": {"label": "Rập đầu lạy", "loop": True, "duration": 2.0, "tracks": {
        "hip.y": [[0, 30]], "torso": [[0, 15], [0.7, 58], [1.2, 58], [2.0, 15]], "head": [[0, 4], [0.7, 14], [2.0, 4]]}},
    "raise_arm": {"label": "Hô xung trận (ngẩng, nhún)", "loop": False, "duration": 1.0, "tracks": {
        "hip.y": [[0, 0], [0.2, -40], [0.4, 0]], "torso": [[0, 0], [0.35, -6]], "head": [[0, 0], [0.35, -12], [1, -10]]}},
    "sword_strike": {"label": "Vung kiếm chém (lao thân)", "loop": True, "duration": 0.9, "hold": "sword", "tracks": {
        "torso": [[0, -10], [0.3, -10], [0.5, 18], [0.9, -10]], "head": [[0, -4], [0.5, 6], [0.9, -4]],
        "hip.x": [[0, 0], [0.5, 30], [0.9, 0]]}},
    "hold_weapon": {"label": "Cầm vũ khí đứng gác", "loop": True, "duration": 4.0, "tracks": {
        "torso": [[0, -2], [2, -1.4], [4, -2]], "head": [[0, -3], [2, -2], [4, -3]]}},
    "think": {"label": "Suy nghĩ (nghiêng đầu)", "loop": False, "duration": 1.0, "tracks": {
        "head": [[0, 0], [0.4, -9]], "head.x": [[0, 0], [0.4, -6]], "torso": [[0, 0], [0.4, -2]]}},
    "angry": {"label": "Giận dữ (rung người)", "loop": True, "duration": 0.5, "default_expression": "angry", "tracks": {
        "hip.x": [[0, 0], [0.06, -6], [0.12, 6], [0.18, -6], [0.24, 6], [0.3, 0], [0.5, 0]],
        "torso": [[0, 4], [0.25, 6], [0.5, 4]], "head": [[0, -3], [0.12, 2], [0.25, -3], [0.5, -3]]}},
    "scared": {"label": "Sợ hãi (run, lùi)", "loop": True, "duration": 0.4, "default_expression": "scared", "tracks": {
        "torso": [[0, -8]], "head": [[0, -6], [0.1, -4], [0.2, -6], [0.3, -4], [0.4, -6]],
        "hip.x": [[0, -20], [0.05, -24], [0.1, -20], [0.15, -24], [0.2, -20], [0.25, -24], [0.3, -20], [0.4, -20]]}},
    "sit": {"label": "Ngồi (hạ thấp)", "loop": True, "duration": 4.0, "sit": True, "tracks": {
        "hip.y": [[0, 40]], "torso": [[0, 2], [2, 3], [4, 2]], "head": [[0, -1], [2, 0.5], [4, -1]]}},
    "cry": {"label": "Khóc (cúi, nấc)", "loop": True, "duration": 1.2, "default_expression": "crying", "tracks": {
        "head": [[0, 10], [0.3, 13], [0.6, 10], [0.9, 13], [1.2, 10]], "torso": [[0, 6], [0.6, 8], [1.2, 6]],
        "hip.y": [[0, 0], [0.3, -6], [0.6, 0], [0.9, -6], [1.2, 0]]}},
    "lean_in": {"label": "Nghiêng người tới (ôm, tựa vào)", "loop": True, "duration": 4.0, "tracks": {
        "torso": [[0, 11], [2, 12.5], [4, 11]], "head": [[0, 5], [2, 6], [4, 5]], "hip.x": [[0, 6]]}},
    # nằm: xoay cả người nằm ngang trên sàn (hoặc giường) — vẫn thở, chớp mắt
    "lie": {"label": "Nằm (mở mắt)", "loop": True, "duration": 4.0, "lie": True, "tracks": {
        "head": [[0, -6], [2, -4], [4, -6]]}},
    "sleep": {"label": "Ngủ (nằm nhắm mắt, trên giường)", "loop": True, "duration": 5.0, "lie": True, "eyes": "closed",
              "tracks": {"head": [[0, -8]]}},
    "lie_wounded": {"label": "Bị thương nằm (rên)", "loop": True, "duration": 2.4, "lie": True,
                    "default_expression": "pained", "tracks": {
                        "head": [[0, -14], [1.2, -10], [2.4, -14]], "torso": [[0, 0], [1.2, 2], [2.4, 0]]}},
    "dead": {"label": "Tử trận (ngã nằm)", "loop": False, "duration": 1.0, "lie": True, "eyes": "closed", "still": True,
             "tracks": {"head": [[0, -11]]}},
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
