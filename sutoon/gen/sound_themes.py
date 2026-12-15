"""Kho âm thanh chủ đề hiện đại (đời thường, học đường, tình yêu, hài hước, thiên nhiên) — viết dưới dạng
CÔNG THỨC cho sound_synth (cùng định dạng AI trả về), nên vừa để dựng sẵn kho (tools/build_audio.py --themes),
vừa làm ví dụ mẫu trong prompt khi nhờ AI tạo âm thanh mới.
"""
from __future__ import annotations

THEMES = {
    "lich_su": "Lịch sử / cổ trang",
    "hien_dai": "Hiện đại / đời thường",
    "hoc_duong": "Học đường",
    "doi_song": "Sinh hoạt / trong nhà",
    "tinh_yeu": "Tình yêu / lãng mạn",
    "hai_huoc": "Hài hước / hoạt hình",
    "thien_nhien": "Thiên nhiên",
}
NATURE = {"song_nuoc", "suoi_chay", "gio_dong", "chim_lang", "mua_dem", "sam_set"}   # âm cũ thuộc thiên nhiên

# ------------------------------------------------------------------ nhạc nền: tâm trạng mới + công thức
MOODS = {
    "lang_man": "Lãng mạn / tình yêu",
    "vui_tuoi": "Vui tươi / học đường",
    "doi_thuong": "Đời thường / thư thái (lofi)",
    "hai_huoc": "Hài hước / tinh nghịch",
    "hoi_hop": "Hồi hộp / bí ẩn (hiện đại)",
    "cam_dong": "Cảm động / ấm áp",
    "nang_dong": "Năng động / sôi nổi",
    "buon": "Buồn / chia tay",
    "hoai_niem": "Hoài niệm / kỷ niệm",
}
MOOD_THEME = {"lang_man": "tinh_yeu", "vui_tuoi": "hoc_duong", "doi_thuong": "hien_dai", "hai_huoc": "hai_huoc",
              "hoi_hop": "hien_dai", "cam_dong": "hien_dai", "nang_dong": "hien_dai", "buon": "tinh_yeu",
              "hoai_niem": "hoc_duong"}

TRACKS: list[tuple[str, str, str, int, dict]] = [   # (mã, tâm trạng, nhãn, seed, công thức)
    ("lang_man_1", "lang_man", "Lãng mạn — piano & dây", 101, {
        "bpm": 72, "key": "D", "scale": "major", "drums": "ballad", "melody": "piano", "chords": "piano",
        "chord_style": "arpeggio", "bass": "bass_finger", "pad": "strings", "reverb": 0.45, "melody_density": 0.45,
        "progression": [1, 5, 6, 4], "sections": [{"bars": 8, "energy": 0.4, "melody": True},
                                                  {"bars": 8, "energy": 0.7, "melody": True}],
        "motif": [4, 5, 4, 2, 0, 1, 2]}),
    ("lang_man_2", "lang_man", "Lãng mạn — valse guitar", 102, {
        "bpm": 84, "key": "A", "scale": "major", "meter": 3, "drums": "waltz", "melody": "flute", "chords": "guitar",
        "chord_style": "arpeggio", "bass": "bass_upright", "reverb": 0.4, "melody_density": 0.5,
        "progression": [1, 3, 4, 5, 1, 6, 2, 5]}),
    ("vui_tuoi_1", "vui_tuoi", "Vui tươi — ukulele huýt sáo", 111, {
        "bpm": 118, "key": "G", "scale": "major", "drums": "pop", "melody": "whistle", "chords": "ukulele",
        "chord_style": "strum", "bass": "bass_finger", "counter": "bell", "reverb": 0.2, "melody_density": 0.55,
        "progression": [1, 4, 5, 1, 1, 6, 4, 5], "sections": [{"bars": 8, "energy": 0.55, "melody": True},
                                                            {"bars": 8, "energy": 0.85, "melody": True}]}),
    ("vui_tuoi_2", "vui_tuoi", "Vui tươi — sân trường (chuông, marimba)", 112, {
        "bpm": 126, "key": "C", "scale": "pentatonic_major", "drums": "funny", "melody": "bell", "chords": "marimba",
        "chord_style": "offbeat", "bass": "bass_finger", "reverb": 0.2, "melody_density": 0.6,
        "progression": [1, 6, 4, 5]}),
    ("doi_thuong_1", "doi_thuong", "Đời thường — lofi piano điện", 121, {
        "bpm": 78, "key": "F", "scale": "dorian", "swing": 0.3, "drums": "lofi", "melody": "epiano",
        "chords": "epiano", "chord_style": "block", "bass": "bass_upright", "reverb": 0.35, "melody_density": 0.35,
        "progression": [2, 5, 1, 6]}),
    ("doi_thuong_2", "doi_thuong", "Đời thường — bossa quán cà phê", 122, {
        "bpm": 96, "key": "E", "scale": "major", "drums": "bossa", "melody": "flute", "chords": "guitar",
        "chord_style": "pulse", "bass": "bass_upright", "reverb": 0.3, "melody_density": 0.4,
        "progression": [2, 5, 1, 1, 4, 3, 6, 5]}),
    ("hai_huoc_1", "hai_huoc", "Hài hước — tinh nghịch (marimba)", 131, {
        "bpm": 132, "key": "F", "scale": "major", "drums": "funny", "melody": "marimba", "chords": "piano",
        "chord_style": "offbeat", "bass": "bass_upright", "reverb": 0.15, "melody_density": 0.7,
        "progression": [1, 5, 1, 5, 4, 1, 5, 1], "motif": [0, 2, 4, 2, 0, -3, 0]}),
    ("hai_huoc_2", "hai_huoc", "Hài hước — rón rén", 132, {
        "bpm": 100, "key": "D", "scale": "minor", "drums": "tick", "melody": "ukulele", "chords": "",
        "chord_style": "block", "bass": "bass_upright", "reverb": 0.15, "melody_density": 0.5,
        "progression": [1, 1, 5, 5], "motif": [0, 2, 3, 4, 3, 2, 0]}),
    ("hoi_hop_1", "hoi_hop", "Hồi hộp — nhịp tim", 141, {
        "bpm": 88, "key": "E", "scale": "harmonic_minor", "drums": "tension", "melody": "bell", "chords": "",
        "chord_style": "sustain", "bass": "bass_synth", "pad": "pad", "reverb": 0.5, "melody_density": 0.2,
        "progression": [1, 1, 6, 5]}),
    ("hoi_hop_2", "hoi_hop", "Hồi hộp — dây căng", 142, {
        "bpm": 110, "key": "C", "scale": "minor", "drums": "tension", "melody": "", "chords": "strings",
        "chord_style": "pulse", "bass": "cello", "pad": "pad", "reverb": 0.4, "progression": [1, 6, 1, 7]}),
    ("cam_dong_1", "cam_dong", "Cảm động — piano & dây", 151, {
        "bpm": 66, "key": "C", "scale": "major", "drums": "none", "melody": "piano", "chords": "strings",
        "chord_style": "sustain", "bass": "cello", "reverb": 0.5, "melody_density": 0.4,
        "progression": [6, 4, 1, 5], "sections": [{"bars": 8, "energy": 0.35, "melody": True},
                                                  {"bars": 8, "energy": 0.75, "melody": True}]}),
    ("cam_dong_2", "cam_dong", "Cảm động — ấm áp (guitar)", 152, {
        "bpm": 80, "key": "G", "scale": "major", "drums": "ballad", "melody": "piano", "chords": "guitar",
        "chord_style": "arpeggio", "bass": "bass_finger", "pad": "pad", "reverb": 0.4, "melody_density": 0.45,
        "progression": [1, 5, 6, 3, 4, 1, 4, 5]}),
    ("nang_dong_1", "nang_dong", "Năng động — pop sôi nổi", 161, {
        "bpm": 124, "key": "A", "scale": "major", "drums": "edm", "melody": "lead", "chords": "piano",
        "chord_style": "pulse", "bass": "bass_synth", "pad": "pad", "reverb": 0.25, "melody_density": 0.6,
        "progression": [6, 4, 1, 5], "sections": [{"bars": 8, "energy": 0.6, "melody": True},
                                                  {"bars": 8, "energy": 1.0, "melody": True}]}),
    ("nang_dong_2", "nang_dong", "Năng động — rock thể thao", 162, {
        "bpm": 140, "key": "E", "scale": "mixolydian", "drums": "rock", "melody": "organ", "chords": "guitar",
        "chord_style": "strum", "bass": "bass_finger", "reverb": 0.2, "melody_density": 0.55,
        "progression": [1, 7, 4, 1]}),
    ("buon_1", "buon", "Buồn — piano mưa", 171, {
        "bpm": 64, "key": "A", "scale": "minor", "drums": "none", "melody": "piano", "chords": "piano",
        "chord_style": "arpeggio", "bass": "", "pad": "pad", "reverb": 0.55, "melody_density": 0.35,
        "progression": [1, 6, 3, 7]}),
    ("buon_2", "buon", "Buồn — cello chia tay", 172, {
        "bpm": 60, "key": "D", "scale": "minor", "drums": "none", "melody": "cello", "chords": "piano",
        "chord_style": "sustain", "bass": "", "pad": "strings", "reverb": 0.5, "melody_density": 0.3,
        "progression": [1, 4, 7, 3, 6, 2, 5, 5]}),
    ("hoai_niem_1", "hoai_niem", "Hoài niệm — hộp nhạc", 181, {
        "bpm": 76, "key": "F", "scale": "pentatonic_major", "meter": 3, "drums": "none", "melody": "bell",
        "chords": "epiano", "chord_style": "arpeggio", "bass": "bass_upright", "reverb": 0.45, "melody_density": 0.5,
        "progression": [1, 6, 2, 5]}),
    ("hoai_niem_2", "hoai_niem", "Hoài niệm — lofi kỷ niệm", 182, {
        "bpm": 82, "key": "Bb", "scale": "major", "swing": 0.25, "drums": "lofi", "melody": "guitar",
        "chords": "epiano", "chord_style": "block", "bass": "bass_finger", "reverb": 0.4, "melody_density": 0.4,
        "progression": [4, 3, 6, 1]}),
]


# ------------------------------------------------------------------ hiệu ứng + tiếng nền
def L(type_: str, **kw) -> dict:
    return {"type": type_, **kw}


# (mã, nhãn, loại, chủ đề, tags, [công thức biến thể...])
SFX: list[tuple[str, str, str, str, list[str], list[dict]]] = [
    # --- hiện đại / đời thường
    ("dien_thoai_reo", "Điện thoại reo", "sfx", "hien_dai", ["điện thoại", "chuông", "cuộc gọi"], [
        {"dur": 3.4, "layers": [L("tone", freq=1320, dur=1.0, wave="square", tremolo=22, gain=0.35, repeat=2, every=2.0,
                                  lo=500, hi=4000)]},
        {"dur": 3.0, "layers": [L("note", instrument="marimba", freq=f, at=i * 0.14, dur=0.3, gain=0.7, repeat=2,
                                  every=1.4) for i, f in enumerate((1318, 1568, 2093, 1568, 1760, 2349))]}]),
    ("tin_nhan", "Tin nhắn đến (ting)", "sfx", "hien_dai", ["tin nhắn", "điện thoại", "thông báo", "ting"], [
        {"dur": 1.0, "layers": [L("ring", freq=1568, decay=0.35, gain=0.6), L("ring", at=0.1, freq=2093, decay=0.45, gain=0.6)]},
        {"dur": 0.8, "layers": [L("note", instrument="marimba", freq=1046, dur=0.2, gain=0.7),
                                L("note", instrument="marimba", at=0.09, freq=1568, dur=0.3, gain=0.7)]}]),
    ("go_phim", "Gõ bàn phím", "sfx", "hien_dai", ["bàn phím", "máy tính", "gõ", "văn phòng"], [
        {"dur": 2.4, "layers": [L("click", freq=2600, repeat=20, every=0.11, jitter=0.7, gain=0.7),
                                L("thump", freq=180, at=0.05, repeat=10, every=0.22, jitter=0.6, decay=0.02, gain=0.15),
                                L("click", at=2.1, freq=1500, gain=0.9)]}]),
    ("click_chuot", "Bấm chuột", "sfx", "hien_dai", ["chuột", "máy tính", "bấm"], [
        {"dur": 0.25, "layers": [L("click", freq=3500, gain=0.8), L("click", at=0.07, freq=2400, gain=0.6)]}]),
    ("chuong_cua", "Chuông cửa (kính coong)", "sfx", "hien_dai", ["chuông cửa", "khách", "nhà"], [
        {"dur": 2.2, "layers": [L("ring", freq=659, decay=0.9, gain=0.6), L("ring", at=0.6, freq=523, decay=1.1, gain=0.6)]}]),
    ("coi_o_to", "Còi ô tô", "sfx", "hien_dai", ["xe", "ô tô", "còi", "đường phố"], [
        {"dur": 1.3, "layers": [L("tone", freq=415, dur=0.45, wave="saw", gain=0.4, hi=3500),
                                L("tone", freq=520, dur=0.45, wave="saw", gain=0.35, hi=3500),
                                L("tone", at=0.6, freq=415, dur=0.6, wave="saw", gain=0.4, hi=3500),
                                L("tone", at=0.6, freq=520, dur=0.6, wave="saw", gain=0.35, hi=3500)]}]),
    ("coi_xe_may", "Còi xe máy (bíp bíp)", "sfx", "hien_dai", ["xe máy", "còi", "đường phố"], [
        {"dur": 0.8, "layers": [L("tone", freq=760, dur=0.16, wave="square", gain=0.35, hi=4000, repeat=2, every=0.25),
                                L("tone", freq=950, dur=0.16, wave="square", gain=0.25, hi=4000, repeat=2, every=0.25)]}]),
    ("xe_chay_qua", "Xe chạy vụt qua", "sfx", "hien_dai", ["xe", "đường phố", "vụt qua", "giao thông"], [
        {"dur": 3.0, "layers": [L("noise", lo=80, hi=1800, attack=1.3, decay=0.7, dur=3.0, gain=0.8),
                                L("sweep", freq=210, freq2=140, dur=2.6, attack=1.2, decay=0.6, wave="saw", gain=0.25, hi=900),
                                L("rumble", freq=90, dur=3.0, attack=1.2, decay=0.8, gain=0.5)]}]),
    ("chup_anh", "Chụp ảnh (tách)", "sfx", "hien_dai", ["máy ảnh", "chụp", "điện thoại"], [
        {"dur": 0.4, "layers": [L("click", freq=4200, gain=0.9), L("noise", at=0.01, dur=0.05, lo=2000, hi=9000, decay=0.02, gain=0.4),
                                L("click", at=0.08, freq=2500, gain=0.7)]}]),
    ("ly_cham", "Cụng ly (keng)", "sfx", "hien_dai", ["ly", "cụng ly", "chúc mừng", "tiệc"], [
        {"dur": 1.6, "layers": [L("ring", freq=3150, decay=0.6, gain=0.5), L("ring", at=0.02, freq=2870, decay=0.55, gain=0.4)]}]),
    ("bao_thuc", "Đồng hồ báo thức", "sfx", "hien_dai", ["báo thức", "buổi sáng", "đồng hồ", "thức dậy"], [
        {"dur": 2.6, "layers": [L("tone", freq=2050, dur=0.07, wave="square", gain=0.25, hi=6000, repeat=16, every=0.16)]},
        {"dur": 2.5, "layers": [L("ring", freq=2600, dur=0.06, decay=0.05, gain=0.4, repeat=40, every=0.06)]}]),
    ("dong_ho_tich_tac", "Đồng hồ tích tắc", "sfx", "hien_dai", ["đồng hồ", "chờ đợi", "thời gian"], [
        {"dur": 4.0, "layers": [L("click", freq=3000, repeat=4, every=1.0, gain=0.7),
                                L("click", at=0.5, freq=2100, repeat=4, every=1.0, gain=0.6)]}]),
    ("tim_dap", "Tim đập thình thịch", "sfx", "hien_dai", ["tim", "hồi hộp", "sợ", "rung động"], [
        {"dur": 3.4, "layers": [L("thump", freq=55, decay=0.12, gain=1.0, repeat=4, every=0.85),
                                L("thump", at=0.22, freq=50, decay=0.1, gain=0.7, repeat=4, every=0.85)]}]),
    ("mo_cua_hien_dai", "Mở cửa nhà (tay nắm, cánh cửa)", "sfx", "hien_dai", ["cửa", "về nhà", "vào phòng"], [
        {"dur": 1.4, "layers": [L("click", freq=1800, gain=0.6), L("click", at=0.12, freq=1200, gain=0.5),
                                L("noise", at=0.25, dur=0.8, lo=200, hi=1500, attack=0.2, decay=0.3, gain=0.25),
                                L("thump", at=1.05, freq=90, decay=0.08, gain=0.4)]}]),
    ("vo_tay", "Vỗ tay", "sfx", "hien_dai", ["vỗ tay", "khen", "chúc mừng", "khán giả"], [
        {"dur": 4.0, "layers": [L("drum", instrument="clap", repeat=60, every=0.06, jitter=1.0, gain=0.4),
                                L("drum", instrument="clap", at=0.03, repeat=60, every=0.06, jitter=1.0, gain=0.3),
                                L("noise", dur=4.0, lo=800, hi=6000, attack=0.2, decay=3.0, gain=0.12)], "reverb": 0.3}]),
    ("xe_dap_chuong", "Chuông xe đạp (kính coong)", "sfx", "hien_dai", ["xe đạp", "chuông", "đường làng"], [
        {"dur": 1.2, "layers": [L("ring", freq=2350, decay=0.35, gain=0.55, repeat=2, every=0.17)]}]),
    ("thong_bao", "Thông báo (pop)", "sfx", "hien_dai", ["thông báo", "ứng dụng", "điện thoại"], [
        {"dur": 0.5, "layers": [L("sweep", freq=500, freq2=1300, dur=0.06, gain=0.7),
                                L("note", instrument="bell", at=0.05, freq=1760, dur=0.2, gain=0.4)]}]),
    # --- học đường
    ("trong_truong", "Trống trường (tùng tùng tùng)", "sfx", "hoc_duong", ["trống trường", "vào lớp", "ra chơi", "khai giảng"], [
        {"dur": 4.0, "layers": [L("thump", freq=78, decay=0.35, gain=1.0, repeat=3, every=0.6),
                                L("thump", at=2.0, freq=78, decay=0.3, gain=0.8, repeat=6, every=0.18)], "reverb": 0.3}]),
    ("chuong_reo", "Chuông điện reo (hết giờ)", "sfx", "hoc_duong", ["chuông", "hết giờ", "tan học", "báo động"], [
        {"dur": 3.0, "layers": [L("ring", freq=2200, dur=0.07, decay=0.06, gain=0.35, repeat=44, every=0.065),
                                L("hum", freq=100, dur=2.9, gain=0.08)]}]),
    ("phan_bang", "Viết phấn lên bảng", "sfx", "hoc_duong", ["phấn", "bảng", "lớp học", "thầy cô"], [
        {"dur": 1.8, "layers": [L("crackle", dur=1.6, density=60, lo=1800, hi=7000, gain=0.6, tremolo=5),
                                L("noise", dur=1.6, lo=2500, hi=8000, tremolo=6, gain=0.15)]}]),
    ("lat_sach", "Lật trang sách", "sfx", "hoc_duong", ["sách", "vở", "đọc", "thư viện"], [
        {"dur": 0.6, "layers": [L("noise", dur=0.35, lo=900, hi=8000, attack=0.08, decay=0.08, gain=0.7),
                                L("click", at=0.3, freq=1500, gain=0.4)]}]),
    ("but_viet", "Bút viết sột soạt", "sfx", "hoc_duong", ["bút", "viết", "làm bài", "ghi chép"], [
        {"dur": 2.0, "layers": [L("noise", dur=1.8, lo=2500, hi=9000, tremolo=8, gain=0.35),
                                L("crackle", dur=1.8, density=25, lo=3000, hi=9000, gain=0.3)]}]),
    ("dung_roi", "Trả lời đúng (ting ting)", "sfx", "hoc_duong", ["đúng", "đáp án", "thành công", "quiz"], [
        {"dur": 1.2, "layers": [L("note", instrument="bell", freq=1046, dur=0.2, gain=0.6),
                                L("note", instrument="bell", at=0.1, freq=1318, dur=0.2, gain=0.6),
                                L("note", instrument="bell", at=0.2, freq=1568, dur=0.5, gain=0.7)]}]),
    ("sai_roi", "Trả lời sai (è è)", "sfx", "hoc_duong", ["sai", "thất bại", "lỗi", "quiz"], [
        {"dur": 0.9, "layers": [L("buzz", freq=140, dur=0.35, gain=0.5), L("buzz", at=0.4, freq=120, dur=0.45, gain=0.5)]}]),
    ("y_tuong", "Nảy ra ý tưởng (ting!)", "sfx", "hoc_duong", ["ý tưởng", "phát hiện", "nghĩ ra", "lóe sáng"], [
        {"dur": 1.4, "layers": [L("ring", freq=2637, decay=0.5, gain=0.5), L("note", instrument="bell", freq=3136, at=0.04,
                                                                                dur=0.6, gain=0.4)], "reverb": 0.3}]),
    ("coi_the_duc", "Còi thể dục (tuýt)", "sfx", "hoc_duong", ["còi", "thể dục", "trọng tài", "tập hợp"], [
        {"dur": 1.2, "layers": [L("tone", freq=2900, dur=0.9, tremolo=32, gain=0.4, attack=0.02),
                                L("noise", dur=0.9, lo=2500, hi=4000, gain=0.1)]}]),
    # --- tình yêu
    ("tim_bay", "Rung động (tim bay)", "sfx", "tinh_yeu", ["tình yêu", "rung động", "say nắng", "lãng mạn"], [
        {"dur": 2.0, "layers": [L("note", instrument="bell", freq=f, at=i * 0.1, dur=0.6, gain=0.5)
                                for i, f in enumerate((1046, 1318, 1568, 2093, 2637))] +
                               [L("chord", instrument="pad", freq=523, dur=1.6, gain=0.4, attack=0.3)], "reverb": 0.5}]),
    ("hon_chut", "Hôn má (chụt)", "sfx", "tinh_yeu", ["hôn", "chụt", "dễ thương"], [
        {"dur": 0.4, "layers": [L("sweep", freq=900, freq2=2400, dur=0.05, gain=0.5), L("click", at=0.04, freq=1800, gain=0.6)]}]),
    ("lap_lanh", "Lấp lánh", "sfx", "tinh_yeu", ["lấp lánh", "phép màu", "đẹp", "ngôi sao"], [
        {"dur": 1.8, "layers": [L("ring", freq=f, at=t, decay=0.3, gain=0.3) for f, t in
                                ((3520, 0), (4186, 0.12), (3136, 0.22), (4699, 0.33), (3951, 0.45), (5274, 0.6))],
         "reverb": 0.5}]),
    ("tim_tan_vo", "Tan vỡ (trái tim vỡ)", "sfx", "tinh_yeu", ["tan vỡ", "thất tình", "buồn", "chia tay"], [
        {"dur": 2.2, "layers": [L("chord", instrument="piano", freq=220, freq2=1, dur=1.5, gain=0.6),
                                L("ring", at=0.05, freq=2800, decay=0.2, gain=0.25),
                                L("crackle", at=0.05, dur=0.3, density=60, lo=2000, hi=9000, gain=0.4)], "reverb": 0.4}]),
    # --- hài hước / hoạt hình
    ("vut_chuyen_canh", "Vút (chuyển cảnh)", "sfx", "hai_huoc", ["vút", "chuyển cảnh", "lướt", "nhanh"], [
        {"dur": 0.8, "layers": [L("noise", dur=0.7, lo=400, hi=4000, attack=0.3, decay=0.12, gain=0.8),
                                L("sweep", freq=300, freq2=900, dur=0.6, attack=0.3, decay=0.1, gain=0.15)]}]),
    ("bop", "Bụp (xuất hiện)", "sfx", "hai_huoc", ["bụp", "xuất hiện", "pop", "bong bóng"], [
        {"dur": 0.3, "layers": [L("sweep", freq=380, freq2=1250, dur=0.07, gain=0.9), L("click", freq=900, gain=0.3)]}]),
    ("boing", "Boing (nảy)", "sfx", "hai_huoc", ["nảy", "boing", "lò xo", "hài"], [
        {"dur": 0.9, "layers": [L("sweep", freq=110, freq2=420, dur=0.7, wave="triangle", tremolo=16, decay=0.4, gain=0.8)]}]),
    ("truot_len", "Huýt trượt lên (hài)", "sfx", "hai_huoc", ["hài", "bất ngờ", "trượt", "hoạt hình"], [
        {"dur": 1.0, "layers": [L("sweep", freq=500, freq2=1800, dur=0.8, tremolo=7, gain=0.5)]}]),
    ("roi_xuong", "Rơi xuống (vèo… bịch)", "sfx", "hai_huoc", ["rơi", "ngã", "hài", "hoạt hình"], [
        {"dur": 1.6, "layers": [L("sweep", freq=1500, freq2=180, dur=1.0, wave="triangle", gain=0.4),
                                L("thump", at=1.05, freq=70, decay=0.15, gain=1.0), L("noise", at=1.05, dur=0.2, lo=100,
                                                                                         hi=1500, decay=0.06, gain=0.4)]}]),
    ("ta_da", "Ta-da! (tiết lộ)", "sfx", "hai_huoc", ["ta da", "tiết lộ", "bất ngờ", "hoàn thành"], [
        {"dur": 2.0, "layers": [L("chord", instrument="piano", freq=523, dur=0.12, gain=0.6),
                                L("chord", instrument="strings", at=0.18, freq=523, dur=1.4, gain=0.6),
                                L("chord", instrument="piano", at=0.18, freq=523, dur=1.4, gain=0.5),
                                L("drum", instrument="snare", at=0.18, gain=0.6)], "reverb": 0.4}]),
    ("len_cap", "Lên cấp / nhận thưởng (game)", "sfx", "hai_huoc", ["game", "thưởng", "chiến thắng", "đồng xu"], [
        {"dur": 1.0, "layers": [L("tone", freq=f, at=i * 0.07, dur=0.09 if i < 4 else 0.35, wave="square", gain=0.3,
                                  hi=6000) for i, f in enumerate((523, 659, 784, 1046, 1318))]}]),
    ("ngac_nhien", "Ngạc nhiên (đứng hình)", "sfx", "hai_huoc", ["ngạc nhiên", "sốc", "đứng hình", "hài"], [
        {"dur": 1.4, "layers": [L("chord", instrument="strings", freq=311, freq2=1, dur=0.9, gain=0.5, attack=0.01),
                                L("drum", instrument="tom", gain=0.6), L("ring", freq=2000, decay=0.5, gain=0.2)],
         "reverb": 0.3}]),
    # --- thiên nhiên
    ("chim_hot", "Chim hót líu lo", "sfx", "thien_nhien", ["chim", "buổi sáng", "vườn", "công viên"], [
        {"dur": 3.0, "layers": [L("chirp", freq=3200, density=5, dur=3.0, gain=0.4),
                                L("chirp", freq=4300, density=3, dur=3.0, gain=0.3)], "reverb": 0.2}]),
    ("giot_nuoc", "Giọt nước nhỏ tí tách", "sfx", "thien_nhien", ["giọt nước", "vòi nước", "mưa", "hang"], [
        {"dur": 3.0, "layers": [L("drops", freq=900, density=3, dur=3.0, gain=0.6)], "reverb": 0.5}]),
    # --- tiếng nền hiện đại
    ("pho_xa", "Phố xá xe cộ", "ambience", "hien_dai", ["đường phố", "thành phố", "xe cộ", "ngã tư", "phố"], [
        {"dur": 30, "layers": [L("rumble", freq=140, dur=34, gain=0.7),
                               L("noise", dur=34, lo=150, hi=2500, freq2=6, gain=0.35),
                               L("tone", at=4, freq=760, dur=0.15, wave="square", gain=0.06, hi=4000, repeat=3, every=9, jitter=0.6),
                               L("tone", at=11, freq=420, dur=0.4, wave="saw", gain=0.05, hi=3500, repeat=2, every=13, jitter=0.5),
                               L("noise", at=2, dur=3, lo=100, hi=1600, attack=1.3, decay=0.7, gain=0.4, repeat=5,
                                 every=6, jitter=0.7)]}]),
    ("quan_ca_phe", "Quán cà phê (lao xao, ly tách)", "ambience", "hien_dai", ["quán", "cà phê", "nhà hàng", "quán ăn"], [
        {"dur": 30, "layers": [L("babble", dur=34, gain=0.5),
                               L("ring", at=3, freq=3300, decay=0.15, gain=0.06, repeat=8, every=4, jitter=0.9),
                               L("click", at=1, freq=2200, gain=0.12, repeat=12, every=2.6, jitter=0.9),
                               L("noise", dur=34, lo=200, hi=900, gain=0.06)], "reverb": 0.25}]),
    ("van_phong", "Văn phòng (máy lạnh, gõ phím)", "ambience", "hien_dai", ["văn phòng", "công ty", "phòng làm việc"], [
        {"dur": 30, "layers": [L("hum", freq=60, dur=34, gain=0.08), L("noise", dur=34, lo=150, hi=1200, gain=0.25),
                               L("click", at=2, freq=2600, gain=0.12, repeat=60, every=0.45, jitter=0.9),
                               L("babble", dur=34, gain=0.08)]}]),
    ("quat_may", "Quạt máy (phòng ngủ, trưa hè)", "ambience", "hien_dai", ["quạt", "phòng ngủ", "trưa", "nhà"], [
        {"dur": 24, "layers": [L("hum", freq=48, dur=28, gain=0.12),
                               L("noise", dur=28, lo=200, hi=2200, freq2=180, gain=0.4)]}]),
    ("dem_de_keu", "Đêm dế kêu", "ambience", "thien_nhien", ["đêm", "dế", "làng quê", "sân vườn", "yên tĩnh"], [
        {"dur": 24, "layers": [L("tone", freq=4400, dur=0.35, tremolo=28, gain=0.08, attack=0.03, repeat=26, every=0.95,
                                 jitter=0.3),
                               L("tone", at=0.4, freq=3900, dur=0.5, tremolo=24, gain=0.05, attack=0.03, repeat=20,
                                 every=1.3, jitter=0.4),
                               L("noise", dur=28, lo=100, hi=800, gain=0.05)], "reverb": 0.3}]),
    ("ve_sau", "Ve sầu mùa hè", "ambience", "hoc_duong", ["ve sầu", "mùa hè", "sân trường", "chia tay", "trưa hè"], [
        {"dur": 24, "layers": [L("noise", dur=28, lo=4200, hi=7500, tremolo=38, gain=0.35, attack=3),
                               L("tone", dur=28, freq=5600, tremolo=37, gain=0.05, attack=3),
                               L("chirp", freq=3000, density=0.4, dur=28, gain=0.12)]}]),
    ("lop_hoc", "Lớp học (rì rầm, bút, ghế)", "ambience", "hoc_duong", ["lớp học", "trường học", "phòng học", "giờ học"], [
        {"dur": 30, "layers": [L("babble", dur=34, gain=0.22), L("noise", dur=34, lo=150, hi=1000, gain=0.06),
                               L("thump", at=4, freq=110, decay=0.06, gain=0.1, repeat=4, every=7, jitter=0.9),
                               L("noise", at=1, dur=1.2, lo=2500, hi=8000, tremolo=8, gain=0.05, repeat=6, every=5,
                                 jitter=0.8)]}]),
    ("san_truong", "Sân trường giờ ra chơi", "ambience", "hoc_duong", ["sân trường", "ra chơi", "trẻ em", "học sinh"], [
        {"dur": 30, "layers": [L("babble", dur=34, gain=0.6), L("chirp", freq=3400, density=0.6, dur=34, gain=0.15),
                               L("noise", dur=34, lo=200, hi=3000, freq2=8, gain=0.1)], "reverb": 0.35}]),
    ("cong_vien", "Công viên (chim, gió nhẹ)", "ambience", "thien_nhien", ["công viên", "vườn", "buổi sáng", "hẹn hò"], [
        {"dur": 30, "layers": [L("chirp", freq=3300, density=1.2, dur=34, gain=0.2),
                               L("chirp", freq=4500, density=0.6, dur=34, gain=0.12),
                               L("noise", dur=34, lo=150, hi=1500, freq2=10, gain=0.25),
                               L("babble", dur=34, gain=0.05)], "reverb": 0.2}]),
    ("mua_pho", "Mưa rơi trên phố", "ambience", "tinh_yeu", ["mưa", "phố", "buồn", "chia tay", "cửa sổ"], [
        {"dur": 30, "layers": [L("noise", dur=34, lo=500, hi=9000, gain=0.45),
                               L("crackle", dur=34, density=30, lo=1500, hi=8000, gain=0.25),
                               L("drops", freq=1100, density=2, dur=34, gain=0.15),
                               L("rumble", freq=100, dur=34, gain=0.25)]}]),
]

# Tiếng nền tự chọn theo bối cảnh (bổ sung cho sound.AMB_RULES, xét TRƯỚC các luật cổ trang)
AMB_RULES = [
    (r"căng tin|nhà ăn|canteen|cafeteria", "can_tin"),
    (r"siêu thị|supermarket", "sieu_thi"),
    (r"trung tâm thương mại|\bmall\b", "trung_tam_thuong_mai"),
    (r"xe buýt|xe bus|\bbus\b", "xe_buyt"),
    (r"tàu hỏa|tàu hoả|ga tàu|đường ray|train", "tau_hoa"),
    (r"máy bay|sân bay|airport|plane", "may_bay"),
    (r"bể bơi|hồ bơi|pool", "be_boi"),
    (r"concert|ca nhạc|liveshow|sân vận động", "dam_dong"),
    (r"quán|cà phê|cafe|coffee|nhà hàng|quán ăn", "quan_ca_phe"),
    (r"sân trường", "san_truong"),
    (r"lớp học|phòng học|trường học|giảng đường|classroom", "lop_hoc"),
    (r"văn phòng|công ty|office", "van_phong"),
    (r"đường phố|thành phố|phố xá|ngã tư|vỉa hè|city|street", "pho_xa"),
    (r"công viên|park", "cong_vien"),
    (r"phòng ngủ|chung cư|căn hộ|bedroom", "quat_may"),
]
