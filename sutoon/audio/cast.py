"""Phân giọng: người kể / từng nhân vật (giọng riêng trong CharacterDef.voice, không có thì theo giới tính)."""
from __future__ import annotations

from ..schema import Storyboard
from . import voices


def _gender_key(g: str) -> str:
    return "female" if g in ("female", "nu") else "male"


def auto_cast(sb: Storyboard, st: dict, keep: dict[str, str] | None = None) -> None:
    """Gán giọng cho nhân vật chưa có giọng: giữ giọng cũ theo tên (keep), còn lại chia giọng khác nhau theo giới/tuổi."""
    keep = keep or {}
    taken = {st.get("narrator")}
    bases = [c for c in sb.characters if "@" not in c.id]
    for c in bases:
        v = keep.get(c.name.lower())
        if voices.get(v) and voices.get(v)["gender"] == ("nu" if c.gender == "female" else "nam"):
            c.voice = v
        if c.voice:
            taken.add(c.voice)
    if not st.get("auto_cast", True):
        return
    for c in bases:
        if c.voice and voices.get(c.voice):
            continue
        g = _gender_key(c.gender)
        pool = list(voices.CAST_FEMALE if g == "female" else voices.CAST_MALE)
        default = st.get(g)
        if voices.get(default):
            pool.insert(0, default)
        if c.age == "old":
            pool.insert(0, voices.CAST_OLD[g])
        elif c.age in ("young", "child"):
            pool.insert(0, voices.CAST_YOUNG[g])
        c.voice = next((v for v in pool if v not in taken and voices.get(v)), pool[0])
        taken.add(c.voice)
    for c in sb.characters:          # bản sao theo shot dùng giọng của nhân vật gốc nếu cùng giới
        if "@" in c.id:
            base = sb.character(c.id.split("@")[0])
            if base and base.gender == c.gender and not c.voice:
                c.voice = base.voice


def voice_for(sb: Storyboard, speaker: str, st: dict) -> tuple[str, str]:
    """(id giọng, giới) cho một câu."""
    if speaker == "narrator":
        v = st.get("narrator")
        return (v if voices.get(v) else voices.fallback("male")), "male"
    cd = sb.character(speaker)
    g = _gender_key(cd.gender if cd else "male")
    if cd and voices.get(cd.voice):
        return cd.voice, g
    v = st.get(g)
    return (v if voices.get(v) else voices.fallback(g)), g
