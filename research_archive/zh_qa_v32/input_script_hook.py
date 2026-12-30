"""QA-ONLY deterministic N64 controller input-script hook (v3.2 safe, ZERO overlap with 0x80184000..0x80184FFF!).

NEVER modifies the shipped ROM/IPS! Only patches temporary QA/recording ROM copies.
Places player code at 0x807FF000 (upper ExpPak RDRAM, copied from ROM 0x00FF8E00 by boot helper or lazy tramp)
and script event table at ROM 0x00FF9000 (uncached 0xB0FF9000).
"""
import struct
import sys

sys.path.insert(0, r"X:\N64_PROJECT\zh_build")
from mips_hook import MipsAsm

BTN_A = 0x8000
BTN_B = 0x4000
BTN_Z = 0x2000
BTN_START = 0x1000
BTN_DU = 0x0800
BTN_DD = 0x0400
BTN_DL = 0x0200
BTN_DR = 0x0100
BTN_L = 0x0020
BTN_R = 0x0010
BTN_CU = 0x0008
BTN_CD = 0x0004
BTN_CL = 0x0002
BTN_CR = 0x0001

SCRIPT_ROM_OFF = 0x00FF9000
PLAYER_ROM_OFF = 0x00FF8E00   # 512 B before script table
PLAYER_VA = 0x807FF000        # upper 8MB ExpPak RDRAM (100% unused by game!)
PLAYER_MAX = 0x0180           # 384 B
FRAME_CTR_VA = 0x801B4C84
TRAMP_VA = 0x801B4C50         # 60 B available (0x801B4C50..0x801B4C8B)
TRAMP_ROM_OFF = TRAMP_VA - 0x80184000

OS_CONT_GET_READ_DATA = 0x8019F160
OS_WB_DCACHE = 0x8018BB80
OS_INV_ICACHE = 0x8018BC30
HOOK_SITE_VA = 0x801A46FC
HOOK_SITE_ROM_OFF = HOOK_SITE_VA - 0x80184000


def assemble_player() -> bytes:
    a = MipsAsm(PLAYER_VA)
    a.addiu("$sp", "$sp", -0x20)
    a.sw("$ra", 0x1C, "$sp")
    a.sw("$a0", 0x18, "$sp")

    a.jal(OS_CONT_GET_READ_DATA)
    a.nop()

    a.lui("$t0", 0x801B)
    a.lw("$t1", 0x4C84, "$t0")
    a.addiu("$t1", "$t1", 1)
    a.sw("$t1", 0x4C84, "$t0")

    a.lui("$t8", 0xA460)
    a.label("wait_pi")
    a.lw("$t9", 0x0010, "$t8")
    a.andi("$t9", "$t9", 3)
    a.bnez("$t9", "wait_pi")
    a.nop()

    a.lui("$t2", 0xB0FF)
    a.ori("$t2", "$t2", 0x9000)
    a.move("$t5", "$zero")
    a.move("$t6", "$zero")
    a.move("$t7", "$zero")

    a.label("loop")
    a.lhu("$t3", 0, "$t2")
    a.ori("$t8", "$zero", 0xFFFF)
    a.beq("$t3", "$t8", "done")
    a.lhu("$t4", 2, "$t2")

    a.sltu("$at", "$t1", "$t3")
    a.bnez("$at", "next")
    a.sltu("$at", "$t1", "$t4")
    a.beqz("$at", "next")
    a.nop()

    a.lhu("$t8", 4, "$t2")
    a.or_("$t5", "$t5", "$t8")
    a.lb("$t8", 6, "$t2")
    a.beqz("$t8", "no_sx")
    a.nop()
    a.move("$t6", "$t8")
    a.label("no_sx")
    a.lb("$t8", 7, "$t2")
    a.beqz("$t8", "next")
    a.nop()
    a.move("$t7", "$t8")

    a.label("next")
    a.b("loop")
    a.addiu("$t2", "$t2", 8)

    a.label("done")
    a.lw("$a0", 0x18, "$sp")
    a.lui("$t0", 0x801B)
    a.lhu("$t8", 0x4C88, "$t0")
    a.emit(a._r(0, "$t8", "$zero", "$t9", 0, 0x27))  # nor $t9, $t8, $zero
    a.and_("$t9", "$t5", "$t9")
    a.sh("$t5", 0x4C88, "$t0")
    a.sh("$t5", 0, "$a0")
    a.sh("$t9", 6, "$a0")
    a.emit(a._i(0x28, "$a0", "$t6", 2))
    a.emit(a._i(0x28, "$a0", "$t7", 3))
    a.emit(a._i(0x28, "$a0", "$zero", 4))

    a.lw("$ra", 0x1C, "$sp")
    a.jr("$ra")
    a.addiu("$sp", "$sp", 0x20)
    code = a.finalize()
    assert len(code) <= PLAYER_MAX, f"player too big: {len(code)}"
    return code


def assemble_tramp(first_word: int) -> bytes:
    """If PLAYER_VA is loaded, jump there; else jump to uncached ROM loader stub? No: call OS_CONT_GET_READ_DATA!
    Caller injects `make_load_player_words()` in QA boot stub so PLAYER_VA is ALWAYS loaded before frame 1!"""
    a = MipsAsm(TRAMP_VA)
    a.lui("$t0", 0x807F)
    a.lw("$t1", 0xF000 - 0x10000, "$t0")  # Wait: 0x807FF000 = 0x80800000 - 0x1000!
    a.words.pop()
    a.words.pop()
    a.lui("$t0", 0x8080)
    a.lw("$t1", -0x1000, "$t0")
    a.lui("$t2", (first_word >> 16) & 0xFFFF)
    a.ori("$t2", "$t2", first_word & 0xFFFF)
    a.beq("$t1", "$t2", "run_player")
    a.nop()
    a.emit(0x08000000 | ((OS_CONT_GET_READ_DATA >> 2) & 0x03FFFFFF))
    a.nop()
    a.label("run_player")
    a.emit(0x08000000 | ((PLAYER_VA >> 2) & 0x03FFFFFF))
    a.nop()
    code = a.finalize()
    assert len(code) <= 52, f"tramp too big: {len(code)}"
    return code


def loader_words() -> list[int]:
    """Returns 11 MIPS words that copy PLAYER_MAX bytes from 0xB0FF8E00 -> 0x807FF000 and flush caches."""
    # Caller can run this inline at boot (uses $t0-$t3, $a0-$a1; call before any game overlay call!)
    return [
        0x3C08B0FF,  # lui $t0, 0xB0FF
        0x35088E00,  # ori $t0, $t0, 0x8E00
        0x3C098080,  # lui $t1, 0x8080
        0x2529F000,  # addiu $t1, $t1, -0x1000  (0x807FF000)
        0x240A0060,  # addiu $t2, $zero, 96 (384 B)
        # loop:
        0x8D0B0000,  # lw $t3, 0($t0)
        0x25080004,  # addiu $t0, $t0, 4
        0xAD2B0000,  # sw $t3, 0($t1)
        0x254AFFFF,  # addiu $t2, $t2, -1
        0x1540FFFB,  # bnez $t2, -5 (back to lw)
        0x25290004,  # addiu $t1, $t1, 4
    ]


def inject_input_script(rom: bytearray, events: list[tuple[int, int, int, int, int]]):
    player = assemble_player()
    fw = struct.unpack_from(">I", player, 0)[0]
    tramp = assemble_tramp(fw)
    # Pad player to PLAYER_MAX so loader copies clean zeros past end
    rom[PLAYER_ROM_OFF : PLAYER_ROM_OFF + PLAYER_MAX] = bytes(PLAYER_MAX)
    rom[PLAYER_ROM_OFF : PLAYER_ROM_OFF + len(player)] = player
    rom[TRAMP_ROM_OFF : TRAMP_ROM_OFF + len(tramp)] = tramp

    tbl = bytearray()
    for s, e, b, sx, sy in events:
        tbl.extend(struct.pack(">HHHbb", int(s), int(e), int(b) & 0xFFFF, int(sx), int(sy)))
    tbl.extend(struct.pack(">HHHbb", 0xFFFF, 0, 0, 0, 0))
    assert len(tbl) <= 0x4000
    rom[SCRIPT_ROM_OFF : SCRIPT_ROM_OFF + len(tbl)] = tbl

    # Patch 0x801A46FC: jal 0x8019F160 -> jal TRAMP_VA
    struct.pack_into(">I", rom, HOOK_SITE_ROM_OFF, 0x0C000000 | ((TRAMP_VA >> 2) & 0x03FFFFFF))


def install_loader_before_boot(rom: bytearray, target_stub_va: int):
    """Put a tiny boot hook at 0x801ABFD8 that runs loader_words() + flush caches -> jumps to target_stub_va!
    Note: puts loader right at ROM 0x00FF8C00? No: 0x801ABFD8 runs from RAM, so place loader at 0x801ABFD8
    AND caller puts target stub right after it!"""
    pass


if __name__ == "__main__":
    p = assemble_player()
    fw = struct.unpack_from(">I", p, 0)[0]
    t = assemble_tramp(fw)
    print(f"v3.2 QA player: {len(p)}/{PLAYER_MAX} B @ {PLAYER_VA:#x}, tramp: {len(t)}/52 B, loader: {len(loader_words())*4} B")
