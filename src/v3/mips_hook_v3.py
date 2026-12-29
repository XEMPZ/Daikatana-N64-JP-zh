"""MIPS32 big-endian assembler for Daikatana JP v3.0 double-byte font hook (sub_801AD040).

Identical to v1.1/v2.0 except CACHE_SLOTS reduced from 96 -> 64 (8 KB at 0x80182000..0x80183FFF)
so 0x80184000..0x80184FFF (4 KB) is dedicated to the English-preserving small-Chinese side-label
lookup table (0x80184000..0x80184AFF) and hook code (0x80184B00..0x80184FFF).
"""
import sys
sys.path.insert(0, r"D:\手簿软件研究\老游戏机理研究\汉化游戏研究\N64\zh_build")
import mips_hook as mh

CACHE_SLOTS_V3 = 64
mh.CACHE_SLOTS = CACHE_SLOTS_V3

HOOK_VA = mh.HOOK_VA
HOOK_MAX_BYTES = mh.HOOK_MAX_BYTES
assemble_hook = mh.assemble_hook
MipsAsm = mh.MipsAsm
_split_addr = mh._split_addr
REG = mh.REG

if __name__ == "__main__":
    code = assemble_hook()
    print(f"v3 UI hook (CACHE_SLOTS={CACHE_SLOTS_V3}): {len(code)} / {HOOK_MAX_BYTES} B")
