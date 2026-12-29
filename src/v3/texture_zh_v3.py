"""Traditional Chinese (Kyujitai, MS Gothic + ZhengGeDianHei-16) textures for Japanese-only
UI/hardware/ticker/pause sprites.

Original ENGLISH assets (e.g. all 17 CI4 StageName logos MARSH..NUCLEAR REACTOR CHAMBER) are
intentionally kept UNTOUCHED in v3.0.
"""
import opencc
import sys
sys.path.insert(0, r"D:\手簿软件研究\老游戏机理研究\汉化游戏研究\N64\zh_build")
import texture_zh as tzh
from font_hybrid import render_text_box_hybrid_i4

_cc = opencc.OpenCC("s2t")

# Manual polish where s2t -> authentic Kyujitai/Traditional for hardware & menu wording
def _to_trad(s: str) -> str:
    t = _cc.convert(s)
    # 记忆卡 / 扩展卡 / 震动包 / 摇杆 / 准星 / 互动 / 暂停 / 恶魔 / 帕特农 etc.
    t = t.replace("喫", "吃")  # safety; none present in texture strings anyway
    t = t.replace("躲", "藏").replace("夠", "足").replace("嗯", "唔")
    return t

SYSERR_I4_V3 = [(rel, w, h, tw, th, _to_trad(txt)) for (rel, w, h, tw, th, txt) in tzh.SYSERR_I4]
KEMCO_I4_V3 = [(rel, w, h, tw, th, _to_trad(txt)) for (rel, w, h, tw, th, txt) in tzh.KEMCO_I4]
RUMBLE_I4_V3 = (tzh.RUMBLE_I4[0], tzh.RUMBLE_I4[1], tzh.RUMBLE_I4[2], tzh.RUMBLE_I4[3], tzh.RUMBLE_I4[4], _to_trad(tzh.RUMBLE_I4[5]))
CONTPAK_I4_V3 = [(rel, w, h, tw, th, _to_trad(txt)) for (rel, w, h, tw, th, txt) in tzh.CONTPAK_I4]
MAINSEL_I4_V3 = [RUMBLE_I4_V3] + [(rel, w, h, tw, th, _to_trad(txt)) for (rel, w, h, tw, th, txt) in tzh.MAINSEL_I4[1:]]
GAME_I4_V3 = [(rel, w, h, tw, th, _to_trad(txt)) for (rel, w, h, tw, th, txt) in tzh.GAME_I4]

def apply_i4_list_v3(buf: bytearray, items: list):
    for rel, w, h, tw, th, zh in items:
        packed = render_text_box_hybrid_i4(zh, w, h, tw, th, align="left")
        assert len(packed) == (w * h) // 2, f"Size mismatch {rel:#x}: {len(packed)} != {(w*h)//2}"
        buf[rel : rel + len(packed)] = packed
