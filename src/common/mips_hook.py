"""MIPS32 big-endian assembler for Daikatana JP double-byte font hook (sub_801AD040).

Replaces sub_801AD040 (0x801AD040..0x801AD4A8, 1128 bytes max, 282 insns max).

Memory layout (ZERO new RAM/BSS usage):
- 0x801B4A8C..0x801B4B8B: u16 ascii_to_slot[128] (ASCII 0x00..0x7F; 'a'-'z' remapped to 0x34..0x4D)
- 0x801B4B8C..0x801B4C4B: u16 cache_tag[96] (0 = empty, else (glyph_id + 1) | (0x8000 if 8x8 mode))
- 0x801B4C4C..0x801B4C4F: u32 cache_cursor (round-robin 0..95)
- 0x80182000..0x80185000: 96 x 128B dynamic RDRAM I4 glyph cache
  (0x2FAEE0 8x8 bank ends at 0x80180C00; 0x2FB590 16x16 bank ends at 0x80182000)
- 0xB0F85000 (ROM 0x00F85000): 16x16 4bpp I4 glyph bank (128B/glyph, up to 1920 glyphs)
- 0xB0FC0000 (ROM 0x00FC0000): 12x12 4bpp I4 glyph bank (128B/glyph, stride=16px, up to 1920 glyphs)

Double-byte encoding (sprintf / '\\0' / '\\n' / ' ' safe):
- Lead byte b0 in 0x81..0xFE, trail byte b1 in 0x40..0xFE
- glyph_id = (b0 - 0x81) * 192 + (b1 - 0x40)
- In 16x16 mode emits Bitmap {w=16, wi=16, s=0, t=0, buf=dst, ac=16, al=0}
- In 8x8 mode   emits Bitmap {w=12, wi=16, s=0, t=0, buf=dst, ac=12, al=0}
"""
import struct
from capstone import Cs, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_BIG_ENDIAN

REG = {
    "$zero": 0, "$at": 1, "$v0": 2, "$v1": 3,
    "$a0": 4, "$a1": 5, "$a2": 6, "$a3": 7,
    "$t0": 8, "$t1": 9, "$t2": 10, "$t3": 11,
    "$t4": 12, "$t5": 13, "$t6": 14, "$t7": 15,
    "$s0": 16, "$s1": 17, "$s2": 18, "$s3": 19,
    "$s4": 20, "$s5": 21, "$s6": 22, "$s7": 23,
    "$t8": 24, "$t9": 25, "$k0": 26, "$k1": 27,
    "$gp": 28, "$sp": 29, "$fp": 30, "$ra": 31,
}

# Constants
HOOK_VA = 0x801AD040
HOOK_MAX_BYTES = 0x801AD4A8 - 0x801AD040  # 1128 bytes
OS_WRITEBACK_DCACHE = 0x8018BB80

CACHE_BUF_BASE = 0x80182000
CACHE_SLOTS = 96
CACHE_TAG_BASE = 0x801B4B8C
CACHE_CURSOR_ADDR = 0x801B4C4C
ASCII_MAP_ADDR = 0x801B4A8C
ROM_BANK_16 = 0xB0F85000
ROM_BANK_12 = 0xB0FC0000
MAX_GLYPHS = 1920


class MipsAsm:
    def __init__(self, base_va: int):
        self.base_va = base_va
        self.words: list[int] = []
        self.labels: dict[str, int] = {}
        self.fixups: list[tuple[int, str, str]] = []

    def pc(self) -> int:
        return self.base_va + 4 * len(self.words)

    def label(self, name: str):
        if name in self.labels:
            raise ValueError(f"Duplicate label {name}")
        self.labels[name] = self.pc()

    def emit(self, w: int):
        self.words.append(w & 0xFFFFFFFF)

    def _r(self, op, rs, rt, rd, sh, fn):
        return (op << 26) | (REG[rs] << 21) | (REG[rt] << 16) | (REG[rd] << 11) | (sh << 6) | fn

    def _i(self, op, rs, rt, imm):
        return (op << 26) | (REG[rs] << 21) | (REG[rt] << 16) | (imm & 0xFFFF)

    def nop(self): self.emit(0)
    def move(self, rd, rs): self.emit(self._r(0, rs, "$zero", rd, 0, 0x21))
    def addu(self, rd, rs, rt): self.emit(self._r(0, rs, rt, rd, 0, 0x21))
    def subu(self, rd, rs, rt): self.emit(self._r(0, rs, rt, rd, 0, 0x23))
    def and_(self, rd, rs, rt): self.emit(self._r(0, rs, rt, rd, 0, 0x24))
    def or_(self, rd, rs, rt): self.emit(self._r(0, rs, rt, rd, 0, 0x25))
    def sll(self, rd, rt, sh): self.emit(self._r(0, "$zero", rt, rd, sh, 0x00))
    def srl(self, rd, rt, sh): self.emit(self._r(0, "$zero", rt, rd, sh, 0x02))
    def sltu(self, rd, rs, rt): self.emit(self._r(0, rs, rt, rd, 0, 0x2B))
    def jr(self, rs): self.emit(self._r(0, rs, "$zero", "$zero", 0, 0x08))

    def addiu(self, rt, rs, imm): self.emit(self._i(0x09, rs, rt, imm))
    def sltiu(self, rt, rs, imm): self.emit(self._i(0x0B, rs, rt, imm))
    def andi(self, rt, rs, imm): self.emit(self._i(0x0C, rs, rt, imm))
    def ori(self, rt, rs, imm): self.emit(self._i(0x0D, rs, rt, imm))
    def lui(self, rt, imm): self.emit(self._i(0x0F, "$zero", rt, imm))

    def lb(self, rt, imm, rs): self.emit(self._i(0x20, rs, rt, imm))
    def lbu(self, rt, imm, rs): self.emit(self._i(0x24, rs, rt, imm))
    def lh(self, rt, imm, rs): self.emit(self._i(0x21, rs, rt, imm))
    def lhu(self, rt, imm, rs): self.emit(self._i(0x25, rs, rt, imm))
    def lw(self, rt, imm, rs): self.emit(self._i(0x23, rs, rt, imm))
    def sh(self, rt, imm, rs): self.emit(self._i(0x29, rs, rt, imm))
    def sw(self, rt, imm, rs): self.emit(self._i(0x2B, rs, rt, imm))

    def _br(self, op, rs, rt, lbl):
        self.fixups.append((len(self.words), "br", lbl))
        self.emit(self._i(op, rs, rt, 0))

    def beq(self, rs, rt, lbl): self._br(0x04, rs, rt, lbl)
    def bne(self, rs, rt, lbl): self._br(0x05, rs, rt, lbl)
    def beqz(self, rs, lbl): self.beq(rs, "$zero", lbl)
    def bnez(self, rs, lbl): self.bne(rs, "$zero", lbl)
    def b(self, lbl): self.beq("$zero", "$zero", lbl)

    def jal(self, target_va: int):
        self.emit(0x0C000000 | ((target_va >> 2) & 0x03FFFFFF))

    def li32(self, rt, val: int):
        val &= 0xFFFFFFFF
        hi = (val >> 16) & 0xFFFF
        lo = val & 0xFFFF
        if hi == 0:
            self.ori(rt, "$zero", lo)
        elif lo == 0:
            self.lui(rt, hi)
        else:
            self.lui(rt, hi)
            self.ori(rt, rt, lo)

    def finalize(self) -> bytes:
        for idx, kind, lbl in self.fixups:
            if lbl not in self.labels:
                raise KeyError(f"Undefined label {lbl}")
            if kind == "br":
                pc_next = self.base_va + 4 * (idx + 1)
                disp = (self.labels[lbl] - pc_next) >> 2
                if not (-32768 <= disp <= 32767):
                    raise ValueError(f"Branch out of range for {lbl}: {disp}")
                self.words[idx] = (self.words[idx] & 0xFFFF0000) | (disp & 0xFFFF)
        return b"".join(struct.pack(">I", w) for w in self.words)


def _split_addr(addr: int) -> tuple[int, int]:
    """Split 32-bit addr for lui/addiu (signed 16-bit low offset)."""
    lo = addr & 0xFFFF
    hi = (addr >> 16) & 0xFFFF
    if lo & 0x8000:
        hi = (hi + 1) & 0xFFFF
        lo = lo - 0x10000
    return hi, lo


def assemble_hook() -> bytes:
    a = MipsAsm(HOOK_VA)

    # Register allocation (callee-saved across osWritebackDCache):
    #   $s0 = sp (a0)
    #   $s1 = str (a1)
    #   $s2 = bm_base = *(Bitmap**)a2
    #   $s3 = out (Bitmap* cursor = sp->bm + nbitmaps)
    #   $s4 = mode_is_16 (1 if 0x801D8534 & 0x40000000 != 0 else 0)
    #   $s5 = str_idx (byte offset into str)
    #   $s6 = nbitmaps (output glyph count)
    #   $s7 = row (0..rows-1)
    #   $fp = col (0..cols-1)
    # Stack frame: 44 -> 48 bytes (8-byte aligned)

    a.addiu("$sp", "$sp", -48)
    a.sw("$ra", 44, "$sp")
    a.sw("$fp", 40, "$sp")
    a.sw("$s7", 36, "$sp")
    a.sw("$s6", 32, "$sp")
    a.sw("$s5", 28, "$sp")
    a.sw("$s4", 24, "$sp")
    a.sw("$s3", 20, "$sp")
    a.sw("$s2", 16, "$sp")
    a.sw("$s1", 12, "$sp")
    a.sw("$s0", 8, "$sp")

    a.move("$s0", "$a0")
    a.move("$s1", "$a1")
    a.lw("$s2", 0, "$a2")

    # mode_is_16 = ((*(u32*)0x801D8534) & 0x40000000) != 0
    hi, lo = _split_addr(0x801D8534)
    a.lui("$t0", hi)
    a.lw("$t1", lo, "$t0")
    a.lui("$t2", 0x4000)
    a.and_("$t1", "$t1", "$t2")
    a.sltu("$s4", "$zero", "$t1")  # 1 if 16x16, 0 if 8x8

    # Set sp->width = cols << (3 + mode_is_16), sp->height = rows << (3 + mode_is_16)
    hi_c, lo_c = _split_addr(0x801C6A4C)
    a.lui("$t0", hi_c)
    a.lhu("$t1", lo_c, "$t0")       # cols
    a.lhu("$t2", lo_c + 2, "$t0")   # rows
    a.bnez("$s4", "set_dim_16")
    a.nop()
    a.sll("$t1", "$t1", 3)
    a.sll("$t2", "$t2", 3)
    a.b("set_dim_done")
    a.nop()
    a.label("set_dim_16")
    a.sll("$t1", "$t1", 4)
    a.sll("$t2", "$t2", 4)
    a.label("set_dim_done")
    a.sh("$t1", 4, "$s0")
    a.sh("$t2", 6, "$s0")

    a.lw("$s3", 52, "$s0")   # out = *(Bitmap**)(sp + 0x34)
    a.move("$s5", "$zero")   # str_idx = 0
    a.move("$s6", "$zero")   # nbitmaps = 0
    a.move("$s7", "$zero")   # row = 0

    a.label("row_loop")
    hi_c, lo_c = _split_addr(0x801C6A4E)
    a.lui("$t0", hi_c)
    a.lhu("$t1", lo_c, "$t0")        # rows
    a.sltu("$at", "$s7", "$t1")
    a.beqz("$at", "all_done")
    a.move("$fp", "$zero")           # col = 0

    a.label("col_loop")
    hi_c, lo_c = _split_addr(0x801C6A4C)
    a.lui("$t0", hi_c)
    a.lhu("$t1", lo_c, "$t0")        # cols
    a.sltu("$at", "$fp", "$t1")
    a.beqz("$at", "row_end")
    a.addu("$t0", "$s1", "$s5")      # ptr = str + str_idx

    a.lbu("$t1", 0, "$t0")           # b0 = (u8)*ptr
    a.beqz("$t1", "hit_nul")
    a.addiu("$t2", "$zero", 0x20)
    a.beq("$t1", "$t2", "hit_space")
    a.addiu("$t2", "$zero", 0x0A)
    a.beq("$t1", "$t2", "hit_nl")
    a.sltiu("$at", "$t1", 0x81)
    a.beqz("$at", "maybe_hanzi")
    a.nop()

    # --- ASCII 0x01..0x80 (via 0x801B4A8C u16 table) ---
    a.label("do_ascii")
    a.sll("$t2", "$t1", 1)
    hi_m, lo_m = _split_addr(ASCII_MAP_ADDR)
    a.lui("$t3", hi_m)
    a.addiu("$t3", "$t3", lo_m)
    a.addu("$t3", "$t3", "$t2")
    a.lhu("$t4", 0, "$t3")
    a.andi("$t4", "$t4", 0x00FF)
    a.sll("$t4", "$t4", 4)           # slot * 16
    a.addu("$t4", "$s2", "$t4")      # &bm_base[slot]
    a.lw("$t5", 0, "$t4")
    a.lw("$t6", 4, "$t4")
    a.lw("$t7", 8, "$t4")
    a.lw("$t8", 12, "$t4")
    a.sw("$t5", 0, "$s3")
    a.sw("$t6", 4, "$s3")
    a.sw("$t7", 8, "$s3")
    a.sw("$t8", 12, "$s3")
    a.b("next_col")
    a.addiu("$s5", "$s5", 1)

    # --- SPACE (0x20): blank cell, advance str by 1 ---
    a.label("hit_space")
    a.lw("$t5", 0, "$s2")
    a.lw("$t6", 4, "$s2")
    a.lw("$t8", 12, "$s2")
    a.sw("$t5", 0, "$s3")
    a.sw("$t6", 4, "$s3")
    a.sw("$zero", 8, "$s3")          # buf = NULL
    a.sw("$t8", 12, "$s3")
    a.b("next_col")
    a.addiu("$s5", "$s5", 1)

    # --- NEWLINE (0x0A): blank cell, keep str pointing at '\n' until row_end ---
    a.label("hit_nl")
    a.lw("$t5", 0, "$s2")
    a.lw("$t6", 4, "$s2")
    a.lw("$t8", 12, "$s2")
    a.sw("$t5", 0, "$s3")
    a.sw("$t6", 4, "$s3")
    a.sw("$zero", 8, "$s3")          # buf = NULL
    a.sw("$t8", 12, "$s3")
    a.b("next_col")
    a.nop()

    # --- 2-byte Hanzi: b0 in 0x81..0xFE, b1 in 0x40..0xFE ---
    a.label("maybe_hanzi")
    a.lbu("$t2", 1, "$t0")           # b1 = ptr[1]
    a.sltiu("$at", "$t2", 0x40)
    a.bnez("$at", "hit_space")       # invalid trail -> blank (if 0x00, skip safely)
    a.addiu("$t3", "$zero", 0xFF)
    a.beq("$t1", "$t3", "hit_space")
    a.nop()
    a.beq("$t2", "$t3", "hit_space")
    a.nop()

    # glyph_id = (b0 - 0x81) * 192 + (b1 - 0x40)
    a.addiu("$t1", "$t1", -0x81)
    a.sll("$t3", "$t1", 7)           # * 128
    a.sll("$t4", "$t1", 6)           # * 64
    a.addu("$t1", "$t3", "$t4")      # * 192
    a.addiu("$t2", "$t2", -0x40)
    a.addu("$t1", "$t1", "$t2")      # $t1 = glyph_id
    a.sltiu("$at", "$t1", MAX_GLYPHS)
    a.bnez("$at", "gid_ok")
    a.nop()
    a.move("$t1", "$zero")           # clamp out-of-range glyph to 0
    a.label("gid_ok")

    # tag = (glyph_id + 1) | (0x0000 if mode_is_16 else 0x8000)
    a.addiu("$t5", "$t1", 1)         # $t5 = tag
    a.bnez("$s4", "tag_ready")
    a.nop()
    a.ori("$t5", "$t5", 0x8000)
    a.label("tag_ready")

    # Linear scan cache_tag[0..95]
    hi_t, lo_t = _split_addr(CACHE_TAG_BASE)
    a.lui("$t6", hi_t)
    a.addiu("$t6", "$t6", lo_t)      # $t6 = &cache_tag[0]
    a.move("$t7", "$zero")           # idx = 0
    a.label("cache_scan")
    a.lhu("$t8", 0, "$t6")
    a.beq("$t8", "$t5", "cache_hit")
    a.addiu("$t7", "$t7", 1)
    a.sltiu("$at", "$t7", CACHE_SLOTS)
    a.bnez("$at", "cache_scan")
    a.addiu("$t6", "$t6", 2)

    # --- CACHE MISS: evict at cache_cursor ---
    hi_cur, lo_cur = _split_addr(CACHE_CURSOR_ADDR)
    a.lui("$t0", hi_cur)
    a.lw("$t7", lo_cur, "$t0")       # idx = cache_cursor
    a.sltiu("$at", "$t7", CACHE_SLOTS)
    a.bnez("$at", "cur_ok")
    a.nop()
    a.move("$t7", "$zero")
    a.label("cur_ok")

    # Store tag into cache_tag[idx]
    a.lui("$t6", hi_t)
    a.addiu("$t6", "$t6", lo_t)
    a.sll("$t8", "$t7", 1)
    a.addu("$t6", "$t6", "$t8")
    a.sh("$t5", 0, "$t6")

    # Advance cursor = (idx + 1 == 96) ? 0 : idx + 1
    a.addiu("$t8", "$t7", 1)
    a.addiu("$t9", "$zero", CACHE_SLOTS)
    a.bne("$t8", "$t9", "save_cur")
    a.nop()
    a.move("$t8", "$zero")
    a.label("save_cur")
    a.sw("$t8", lo_cur, "$t0")

    # Compute src = (mode_is_16 ? ROM_BANK_16 : ROM_BANK_12) + (glyph_id << 7)
    a.sll("$t1", "$t1", 7)
    a.bnez("$s4", "src_16")
    a.nop()
    a.li32("$t2", ROM_BANK_12)
    a.b("src_ok")
    a.nop()
    a.label("src_16")
    a.li32("$t2", ROM_BANK_16)
    a.label("src_ok")
    a.addu("$t2", "$t2", "$t1")      # $t2 = src (KSEG1 uncached)

    # Compute dst = CACHE_BUF_BASE + (idx << 7)
    a.li32("$a0", CACHE_BUF_BASE)
    a.sll("$t3", "$t7", 7)
    a.addu("$a0", "$a0", "$t3")      # $a0 = dst (kept across wait + copy for wb call)
    a.move("$t4", "$a0")             # $t4 = write ptr

    # Wait PI idle: (*(volatile u32*)0xA4600010 & 3) == 0
    a.lui("$t8", 0xA460)
    a.label("wait_pi")
    a.lw("$t9", 0x0010, "$t8")
    a.andi("$t9", "$t9", 0x0003)
    a.bnez("$t9", "wait_pi")
    a.nop()

    # Copy 32 words (128 bytes) from uncached ROM -> RDRAM cache slot
    a.addiu("$t8", "$zero", 32)
    a.label("copy_loop")
    a.lw("$t9", 0, "$t2")
    a.addiu("$t2", "$t2", 4)
    a.sw("$t9", 0, "$t4")
    a.addiu("$t8", "$t8", -1)
    a.bnez("$t8", "copy_loop")
    a.addiu("$t4", "$t4", 4)

    # osWritebackDCache(dst, 128) — save dst at 4($sp); $s0..$s7/$fp preserved
    a.sw("$a0", 4, "$sp")
    a.jal(OS_WRITEBACK_DCACHE)
    a.addiu("$a1", "$zero", 128)

    a.lw("$t3", 4, "$sp")
    a.b("emit_hanzi_bm")
    a.nop()

    a.label("cache_hit")
    a.addiu("$t7", "$t7", -1)        # undo post-increment in cache_scan
    a.li32("$t3", CACHE_BUF_BASE)
    a.sll("$t4", "$t7", 7)
    a.addu("$t3", "$t3", "$t4")      # $t3 = dst

    a.label("emit_hanzi_bm")
    # Write Bitmap struct into $s3:
    #   +0: w, wi (halfwords)
    #   +4: s=0, t=0
    #   +8: buf = $t3
    #   +12: ac, al=0
    a.bnez("$s4", "bm_16")
    a.nop()
    a.addiu("$t4", "$zero", 12)      # 8x8 mode: draw 12x12 glyph from 16px-wide row buffer
    a.addiu("$t5", "$zero", 16)
    a.b("bm_store")
    a.nop()
    a.label("bm_16")
    a.addiu("$t4", "$zero", 16)      # 16x16 mode: draw 16x16 glyph
    a.addiu("$t5", "$zero", 16)
    a.label("bm_store")
    a.sh("$t4", 0, "$s3")            # w
    a.sh("$t5", 2, "$s3")            # wi
    a.sw("$zero", 4, "$s3")          # s=0, t=0
    a.sw("$t3", 8, "$s3")            # buf = dst
    a.sh("$t4", 12, "$s3")           # ac
    a.sh("$zero", 14, "$s3")         # al = 0
    a.addiu("$s5", "$s5", 2)         # consume 2 input bytes

    a.label("next_col")
    a.addiu("$fp", "$fp", 1)         # col++
    a.addiu("$s3", "$s3", 16)        # out++
    a.b("col_loop")
    a.addiu("$s6", "$s6", 1)         # nbitmaps++

    a.label("row_end")
    a.addu("$t0", "$s1", "$s5")
    a.lbu("$t1", 0, "$t0")
    a.addiu("$t2", "$zero", 0x0A)
    a.bne("$t1", "$t2", "row_next")
    a.nop()
    a.addiu("$s5", "$s5", 1)         # skip '\n'
    a.label("row_next")
    a.b("row_loop")
    a.addiu("$s7", "$s7", 1)         # row++

    # --- NUL terminator ---
    a.label("hit_nul")
    a.lw("$t5", 0, "$s2")
    a.lw("$t6", 4, "$s2")
    a.lw("$t7", 8, "$s2")
    a.lw("$t8", 12, "$s2")
    a.sw("$t5", 0, "$s3")
    a.sw("$t6", 4, "$s3")
    a.sw("$t7", 8, "$s3")
    a.sw("$t8", 12, "$s3")
    a.addiu("$t5", "$zero", -1)
    a.sh("$t5", 0, "$s3")            # width = -1 sentinel

    a.label("all_done")
    a.sh("$s6", 40, "$s0")           # sp->nbitmaps = nbitmaps
    a.lw("$s0", 8, "$sp")
    a.lw("$s1", 12, "$sp")
    a.lw("$s2", 16, "$sp")
    a.lw("$s3", 20, "$sp")
    a.lw("$s4", 24, "$sp")
    a.lw("$s5", 28, "$sp")
    a.lw("$s6", 32, "$sp")
    a.lw("$s7", 36, "$sp")
    a.lw("$fp", 40, "$sp")
    a.lw("$ra", 44, "$sp")
    a.jr("$ra")
    a.addiu("$sp", "$sp", 48)

    return a.finalize()


if __name__ == "__main__":
    code = assemble_hook()
    print(f"Hook size: {len(code)} / {HOOK_MAX_BYTES} bytes ({len(code)//4} insns)")
    assert len(code) <= HOOK_MAX_BYTES, "Hook exceeds sub_801AD040 slot!"
    md = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_BIG_ENDIAN)
    dis = list(md.disasm(code, HOOK_VA))
    assert len(dis) == len(code) // 4, f"Disasm failed: {len(dis)} != {len(code)//4}"
    for ins in dis[:12]:
        print(f"  {ins.address:#x}: {ins.mnemonic:8s} {ins.op_str}")
    print("  ...")
    for ins in dis[-12:]:
        print(f"  {ins.address:#x}: {ins.mnemonic:8s} {ins.op_str}")
    print("MIPS HOOK DISASM VERIFICATION PASSED")
