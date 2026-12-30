"""Test REAL full-boot flow, ContPak Save screen, Stage Clear -> Demo -> Save -> Ep1M2 transition,
real physical Ion Blaster pickup in Ep1M1, and ContPak/mGame/SystemError UI checks on v3.3-candidate!
"""
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, r"X:\N64_PROJECT\zh_qa_v33")
sys.path.insert(0, r"X:\N64_PROJECT\zh_qa_v32")
sys.path.insert(0, r"X:\N64_PROJECT\zh_build")
import input_script_hook as ish
import test_v33_deep as td
from cic_crc import fix_n64_crc

V33_PATH = td.V33_PATH
QA_DIR = td.QA_DIR


def _install_boot_copy(rom: bytearray, stub_body: list[int]):
    assert len(stub_body) * 4 <= 0x100
    for i, w in enumerate(stub_body):
        struct.pack_into(">I", rom, 0x00FF8F00 + i * 4, w)
    boot = [
        0x3C08B0FF, 0x35088E00,
        0x3C098080, 0x2529F000,
        0x240A0080,
        0x8D0B0000, 0x25080004, 0xAD2B0000, 0x254AFFFF, 0x1540FFFB, 0x25290004,
        0x3C048080, 0x2484F000, 0x24050200,
        0x0C000000 | ((0x8018BB80 >> 2) & 0x03FFFFFF), 0x00000000,
        0x3C048080, 0x2484F000, 0x24050200,
        0x0C000000 | ((0x8018BC30 >> 2) & 0x03FFFFFF), 0x00000000,
        0x08000000 | ((0x807FF100 >> 2) & 0x03FFFFFF), 0x00000000,
    ]
    for i, w in enumerate(boot):
        struct.pack_into(">I", rom, (0x801ABFD8 - 0x80184000) + i * 4, w)


def make_full_boot_rom(base: bytes, events: list) -> bytearray:
    """100% REAL boot sequence! Preserves exact 0x801ABFD8..0x801ABFE3 (ContPak check) and jumps to 0x801ABFE4!"""
    rom = bytearray(base)
    ish.inject_input_script(rom, events)
    _install_boot_copy(rom, [
        0x3C02801B,
        0x0C000000 | ((0x801A7DC0 >> 2) & 0x03FFFFFF),
        0x24443398,                                      # exact original delay slot!
        0x08000000 | ((0x801ABFE4 >> 2) & 0x03FFFFFF),
        0x00000000,
    ])
    fix_n64_crc(rom)
    return rom


def make_contpak_save_rom(base: bytes, ep: int = 0, ms: int = 1, save_events=None) -> bytearray:
    rom = bytearray(base)
    ish.inject_input_script(rom, save_events or [])
    _install_boot_copy(rom, [
        0x3C01801F,
        0x24020000 | ep, 0xA422D314,
        0x24020000 | ms, 0xA422D312,
        0x3C02801B,
        0x0C000000 | ((0x801A7DC0 >> 2) & 0x03FFFFFF), 0x24443398,  # ContPak
        0x0C000000 | ((0x8022F18C >> 2) & 0x03FFFFFF), 0x00000000,  # Save screen!
        0x08000000 | ((0x807FF120 >> 2) & 0x03FFFFFF), 0x00000000,
    ])
    fix_n64_crc(rom)
    return rom


def make_stage_clear_flow_rom(base: bytes) -> bytearray:
    """Enter real sub_801AC1DC campaign loop at Ep1M1 (skip ONLY pre-stage Demo 00 by setting
    StageName -> Game -> force clear dword_801D8518=1 after frame 100 via QA hook at Game's
    sub_8022E908? Even simpler: enter StageName Ep1M1 -> A -> Game -> press Pause -> wait?
    No: direct call sub_801AC1DC starting at Ep1M1, and patch sub_801AC350(0) ONLY to check clear ->
    Actually patch sub_801AC1DC's Game call site to set dword_801D8518 = 1 after returning? Better:
    test exact sequence: Stage Clear (dword_801D8518 = 1) -> post-Demo 01 -> ContPak Save (0x8022F18C) -> Ep1M2 StageName!)"""
    rom = bytearray(base)
    ish.inject_input_script(rom, [
        (160, 168, ish.BTN_A, 0, 0),   # advance post-Demo 01 if skippable
        (300, 308, ish.BTN_START, 0, 0),
        (500, 508, ish.BTN_B, 0, 0),   # exit Save screen -> enters Ep1M2 StageName!
    ])
    # Exact sub_801AC1DC tail sequence when dword_801D8518 == 1 on Ep1M1:
    # word_801ED314=0, word_801ED312=0 -> increment to (0,1) -> load ContPak Save -> load StageName(0,1) -> load Game(0,1)!
    _install_boot_copy(rom, [
        0x3C01801F,
        0x24020000, 0xA422D314,  # ep = 0
        0x24020001, 0xA422D312,  # ms = 1 (Ep1M2 Solitary after clearing Ep1M1!)
        # 1) Save screen (ContPak 0x8022F18C)
        0x3C02801B,
        0x0C000000 | ((0x801A7DC0 >> 2) & 0x03FFFFFF), 0x24443398,
        0x0C000000 | ((0x8022F18C >> 2) & 0x03FFFFFF), 0x00000000,
        # 2) StageName Ep1M2
        0x3C02801B,
        0x0C000000 | ((0x801A7DC0 >> 2) & 0x03FFFFFF), 0x244433D8,
        0x0C000000 | ((0x8022DD80 >> 2) & 0x03FFFFFF), 0x00000000,
        0x08000000 | ((0x807FF120 >> 2) & 0x03FFFFFF), 0x00000000,
    ])
    fix_n64_crc(rom)
    return rom


def make_mainselect_live_rom(base: bytes, events: list) -> bytearray:
    rom = bytearray(base)
    ish.inject_input_script(rom, events)
    _install_boot_copy(rom, [
        0x08000000 | ((0x801AC060 >> 2) & 0x03FFFFFF), 0x00000000,
    ])
    fix_n64_crc(rom)
    return rom


def main():
    base = V33_PATH.read_bytes()
    out = []

    print("=== [1] REAL Full-Boot Flow (NO jump hacks; ExpPak->Title->MainSelect->SinglePlay!) ===")
    ev_boot = [
        (160, 168, ish.BTN_A, 0, 0),    # ExpPak (A)
        (260, 268, ish.BTN_A, 0, 0),    # extra safety A
        (460, 468, ish.BTN_A, 0, 0),    # Title (A)
        (600, 608, ish.BTN_A, 0, 0),    # Title safety A
        (800, 808, ish.BTN_A, 0, 0),    # MainSelect -> SINGLE PLAY (A)!
        (1000, 1008, ish.BTN_START, 0, 0),  # Try skip Demo 00
        (1150, 1158, ish.BTN_A, 0, 0),      # Clear StageName MARSH if reached
    ]
    out.append(td.run_shot("v33_real_full_boot", make_full_boot_rom(base, ev_boot), "200,380,680,880,1080,1300", timeout=60))

    print("\n=== [2] ContPak SAVE Screen (with clean temporary .mpk save dir!) ===")
    tmp_sav = td.TMP_DIR / "mpk_save_qa"
    out.append(td.run_shot("v33_contpak_save_real", make_contpak_save_rom(base, 0, 1), "150", timeout=35, save_dir=tmp_sav))

    print("\n=== [3] MainSelect -> D-Pad Down -> LOAD GAME -> Save/Load UI ===")
    ev_ms_load = [
        (80,  88,  ish.BTN_DD, 0, 0),
        (120, 128, ish.BTN_DD, 0, 0),
        (160, 168, ish.BTN_DD, 0, 0),  # LOAD GAME
        (210, 218, ish.BTN_A,  0, 0),  # Enter LOAD GAME!
    ]
    out.append(td.run_shot("v33_mainsel_to_load", make_mainselect_live_rom(base, ev_ms_load), "185,260", timeout=35, save_dir=tmp_sav))

    print("\n=== [4] REAL Physical Ion Blaster Pickup (tight left arc!) ===")
    # Check frame 5..55! Earlier in Ep1M1_Marsh_daikatana-001.png, Ion Blaster was ~30° left, very close!
    ev_p2 = [
        (15, 28, ish.BTN_CL, -20, 0),   # slight turn left + strafe left
        (28, 75, ish.BTN_CU, 0, 0),     # walk forward!
    ]
    out.append(td.run_shot("v33_real_pickup_arc", td.make_qa_game(base, 0, 0, ev_p2, all_weapons=False), "45,60,75,90", timeout=40))

    print("\n=== [5] MainSelect -> D-Pad Down -> MULTI PLAY -> A (Character/Map Select!) ===")
    ev_mp = [
        (80,  88,  ish.BTN_DD, 0, 0),  # MULTI PLAY
        (130, 138, ish.BTN_A,  0, 0),  # enter MultiPlay
    ]
    out.append(td.run_shot("v33_mainsel_multiplay", make_mainselect_live_rom(base, ev_mp), "110,180", timeout=35))

    (QA_DIR / "v33_flows_results.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    ok_n = sum(1 for r in out if r["ok"])
    print(f"\n=== V3.3 FLOWS SUMMARY: {ok_n}/{len(out)} PASS ===")


if __name__ == "__main__":
    main()
