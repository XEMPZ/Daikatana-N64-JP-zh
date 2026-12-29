"""v3.3 UI glyph cache hook (sub_801AD040).

Reduces CACHE_SLOTS from 64 -> 48 (6 KB at 0x80182000..0x801837FF; densest screen in the
entire game, In-Game OPTION, uses at most 33 unique Hanzi simultaneously -> 1.45x headroom).
This frees 0x80183800..0x80184FFF (6,144 B = 0x1800 B) for the expanded side-label lookup
table (4,352 B) and hook code (1,792 B) with 100% real-hardware-safe RDRAM access.
"""
import sys
sys.path.insert(0, r"D:\手簿软件研究\老游戏机理研究\汉化游戏研究\N64\zh_build")
import mips_hook as mh

CACHE_SLOTS_V35 = 48
mh.CACHE_SLOTS = CACHE_SLOTS_V35
CACHE_SLOTS_V33 = CACHE_SLOTS_V35

HOOK_VA = mh.HOOK_VA
HOOK_MAX_BYTES = mh.HOOK_MAX_BYTES
MipsAsm = mh.MipsAsm
_split_addr = mh._split_addr
REG = mh.REG


def assemble_hook() -> bytes:
    """Always enforce CACHE_SLOTS=48 right before assembling (prevents import-order overwrite!)."""
    mh.CACHE_SLOTS = CACHE_SLOTS_V35
    return mh.assemble_hook()


if __name__ == "__main__":
    code = assemble_hook()
    print(f"v3.5 UI hook (CACHE_SLOTS={CACHE_SLOTS_V35}): {len(code)} / {HOOK_MAX_BYTES} B")
