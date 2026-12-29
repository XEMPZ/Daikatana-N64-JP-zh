"""MIPS32 hook breaking the 960-glyph ceiling for Daikatana JP Demo cutscene subtitles.

Original:
- sub_801AD4A8 (0x801AD4A8..0x801AD4EC, 68B) indexes a 16x60 1bpp sheet at 0x80172000 (ROM 0x3D75C0, max 960 glyphs).
- Callers sub_8022EDC0 (ROM 0x4A830) and sub_801AD598 (ROM 0x29598) step rows by `addiu $s0, $s0, 0x20`.

Hook (v2.0):
- Place loader routine at 0x801AD3D0 (inside free unused tail of sub_801AD040, 0x801AD3C8..0x801AD4A8).
- Patch sub_801AD4A8 to `j 0x801AD3D0; nop`.
- Patch `addiu $s0, $s0, 0x20` -> `addiu $s0, $s0, 0x02` at:
    - ROM 0x29684 (VA 0x801AD684, Resident helper)
    - ROM 0x4A90C (VA 0x8022EE9C, Demo sub_8022EDC0)
- Linear 16x16 1bpp font bank at ROM 0x00FD0000 (uncached KSEG1 0xB0FD0000), 32 B/glyph, up to 6144 glyphs.
- Script ID encoding (preserves ALL 0x3C0..0x3FF control/color codes):
    0..959       -> glyph_id 0..959
    1024..65534  -> glyph_id (id - 64) = 960..65470
"""
import struct
from capstone import Cs, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_BIG_ENDIAN
from mips_hook import MipsAsm, _split_addr

DEMO_TRAMP_VA = 0x801AD3D0
SUB_801AD4A8_VA = 0x801AD4A8
DEMO_FONT_BUF = 0x80172000
ROM_DEMO_FONT = 0xB0FD0000
MAX_DEMO_GLYPHS = 6144

STRIDE_PATCH_OFFS = [
    0x29684,  # VA 0x801AD684 (Resident)
    0x4A90C,  # VA 0x8022EE9C (Demo sub_8022EDC0)
]


def assemble_demo_hook() -> tuple[bytes, bytes]:
    """Return (trampoline_bytes_for_0x801AD3D0, jump_bytes_for_0x801AD4A8)."""
    a = MipsAsm(DEMO_TRAMP_VA)

    # $a0 = u16 char/glyph code
    a.andi("$t0", "$a0", 0xFFFF)
    # If idx >= 1024: idx -= 64
    a.sltiu("$at", "$t0", 1024)
    a.bnez("$at", "idx_ready")
    a.nop()
    a.addiu("$t0", "$t0", -64)
    a.label("idx_ready")

    # Clamp if >= MAX_DEMO_GLYPHS
    a.sltiu("$at", "$t0", MAX_DEMO_GLYPHS)
    a.bnez("$at", "idx_ok")
    a.nop()
    a.move("$t0", "$zero")
    a.label("idx_ok")

    # src = 0xB0FD0000 + (idx << 5)
    a.sll("$t0", "$t0", 5)
    a.li32("$t1", ROM_DEMO_FONT)
    a.addu("$t1", "$t1", "$t0")

    # dst = 0x80172000
    a.li32("$v0", DEMO_FONT_BUF)
    a.move("$t2", "$v0")

    # Wait PI idle: (*(volatile u32*)0xA4600010 & 3) == 0
    a.lui("$t3", 0xA460)
    a.label("wait_pi")
    a.lw("$t4", 0x0010, "$t3")
    a.andi("$t4", "$t4", 0x0003)
    a.bnez("$t4", "wait_pi")
    a.nop()

    # Copy 8 words (32 bytes) linear 16x16 1bpp
    a.addiu("$t3", "$zero", 8)
    a.label("copy8")
    a.lw("$t4", 0, "$t1")
    a.addiu("$t1", "$t1", 4)
    a.sw("$t4", 0, "$t2")
    a.addiu("$t3", "$t3", -1)
    a.bnez("$t3", "copy8")
    a.addiu("$t2", "$t2", 4)

    # Return $v0 = 0x80172000
    a.jr("$ra")
    a.nop()

    tramp = a.finalize()
    assert len(tramp) <= (SUB_801AD4A8_VA - DEMO_TRAMP_VA), f"Demo trampoline overflow: {len(tramp)}"

    # Jump stub at sub_801AD4A8: j DEMO_TRAMP_VA; nop
    j_word = 0x08000000 | ((DEMO_TRAMP_VA >> 2) & 0x03FFFFFF)
    stub = struct.pack(">II", j_word, 0)
    return tramp, stub


def encode_demo_id(gid: int) -> int:
    if not (0 <= gid < MAX_DEMO_GLYPHS):
        raise ValueError(f"Demo glyph_id out of range: {gid}")
    return gid if gid < 960 else (gid + 64)


if __name__ == "__main__":
    tramp, stub = assemble_demo_hook()
    print(f"Demo hook tramp: {len(tramp)} / {SUB_801AD4A8_VA - DEMO_TRAMP_VA} B ({len(tramp)//4} insns)")
    md = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_BIG_ENDIAN)
    for ins in md.disasm(tramp, DEMO_TRAMP_VA):
        print(f"  {ins.address:#x}: {ins.mnemonic:8s} {ins.op_str}")
    print("Stub:")
    for ins in md.disasm(stub, SUB_801AD4A8_VA):
        print(f"  {ins.address:#x}: {ins.mnemonic:8s} {ins.op_str}")
    print("DEMO 960+ HOOK DISASM PASSED")
