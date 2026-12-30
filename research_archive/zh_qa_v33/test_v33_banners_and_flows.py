"""Verify ALL 8 Game pickup/skill banners (+ longest weapon DISCUS OF DAEDALUS),
REAL physical Ion Blaster pickup walk in Ep1M1, Game Over / CONTINUE?, ContPak Save/Load,
and real Boot -> ExpPak -> Title -> MainSelect -> Single Play -> Demo -> StageName -> Ep1M1 flow!
"""
import json
import struct
import sys
from pathlib import Path
from PIL import Image, ImageDraw
import numpy as np

sys.path.insert(0, r"X:\N64_PROJECT\zh_qa_v33")
sys.path.insert(0, r"X:\N64_PROJECT\zh_qa_v32")
sys.path.insert(0, r"X:\N64_PROJECT\zh_build")
import input_script_hook as ish
import test_v33_deep as td
from cic_crc import fix_n64_crc

V33_PATH = td.V33_PATH
QA_DIR = td.QA_DIR


def make_banner_test_rom(base: bytes, item_id: int) -> bytearray:
    """Debug-triggered (QA-only!) test of sub_80243534 inside REAL 3D Ep1M1:
    hooks frame update inside Game to keep word_801ED298=item_id, word_801ED29A=16,
    dword_801ED1DC |= 0x40000000 right before sub_80243534 executes!"""
    # Place tiny 8-word stub right at start of stub_body AND patch sub_80243534 entry?
    # Even simpler: patch 0x80243534 inside Game overlay (ROM 0x06F5F0 + (0x80243534 - 0x8022DD40) = 0x84DE4)!
    # Wait: make sure we preserve original first 2 insns of sub_80243534!
    rom = td.make_qa_game(base, 0, 0, [], all_weapons=False)
    off = 0x06F5F0 + (0x80243534 - 0x8022DD40)
    w0, w1 = struct.unpack_from(">II", rom, off)
    # Jump to 0x807FF1A0 (unused space right after stub_body inside our 0x200 B boot copy!)
    # Check: stub_body is ~22 words = 88 B (0x807FF100..0x807FF157), so 0x807FF160..0x807FF1FF = 160 B free!
    tr_rom = 0x00FF8F60
    tr_va = 0x807FF160
    tr = [
        0x3C08801F,
        0x24090000 | (item_id & 0xFFFF),
        0xA509D298,                 # word_801ED298 = item_id
        0x24090010,
        0xA509D29A,                 # word_801ED29A = 16 (full alpha!)
        0x8D09D1DC,                 # lw $t1, dword_801ED1DC
        0x3C0A4000,
        0x012A4825,                 # or $t1, $t1, 0x40000000
        0xAD09D1DC,
        w0, w1,                     # execute original first 2 insns of sub_80243534
        0x08000000 | (((0x80243534 + 8) >> 2) & 0x03FFFFFF),
        0x00000000,
    ]
    for i, w in enumerate(tr):
        struct.pack_into(">I", rom, tr_rom + i * 4, w)
    struct.pack_into(">II", rom, off, 0x08000000 | ((tr_va >> 2) & 0x03FFFFFF), 0)
    fix_n64_crc(rom)
    return rom


def make_gameover_rom(base: bytes) -> bytearray:
    """Debug-triggered (QA-only!) test of Game Over / CONTINUE? (sub_802327B8) inside 3D Ep1M1!"""
    # At sub_802327B8 entry (ROM 0x06F5F0 + (0x802327B8 - 0x8022DD40)), set dword_801ED1DC = -1, word_801ED278 = 1
    rom = td.make_qa_game(base, 0, 0, [], all_weapons=False)
    off = 0x06F5F0 + (0x802327B8 - 0x8022DD40)
    w0, w1 = struct.unpack_from(">II", rom, off)
    tr_rom = 0x00FF8F60
    tr_va = 0x807FF160
    tr = [
        0x3C08801F,
        0x2409FFFF,
        0xAD09D1DC,                 # dword_801ED1DC = -1 (dead!)
        0x24090001,
        0xA509D278,                 # word_801ED278 = 1 (show CONTINUE?)
        w0, w1,
        0x08000000 | (((0x802327B8 + 8) >> 2) & 0x03FFFFFF),
        0x00000000,
    ]
    for i, w in enumerate(tr):
        struct.pack_into(">I", rom, tr_rom + i * 4, w)
    struct.pack_into(">II", rom, off, 0x08000000 | ((tr_va >> 2) & 0x03FFFFFF), 0)
    fix_n64_crc(rom)
    return rom


def make_real_pickup_rom(base: bytes) -> bytearray:
    """NO debug hook on game state! Only controller script: strafe slightly left, walk straight forward onto Ion Blaster."""
    ev = [
        (30, 50,  ish.BTN_CL, 0, 0),
        (50, 120, ish.BTN_CU, 0, 0),
    ]
    return td.make_qa_game(base, 0, 0, ev, all_weapons=False)


def make_real_boot_flow_rom(base: bytes) -> bytearray:
    """100% REAL boot sequence (ZERO jump hacks! Only QA input script!):
    ExpPak -> (A) -> Title -> (A) -> MainSelect -> Single Play (A) -> Demo 00 -> (START/A skip) -> StageName -> (A) -> Ep1M1!"""
    rom = bytearray(base)
    ev = [
        # Clear Kemco / ExpPak
        (200, 208, ish.BTN_A, 0, 0),
        (320, 328, ish.BTN_A, 0, 0),
        # Clear Title
        (520, 528, ish.BTN_A, 0, 0),
        (640, 648, ish.BTN_A, 0, 0),
        # Press A on SINGLE PLAY in MainSelect
        (820, 828, ish.BTN_A, 0, 0),
        # Skip Demo 00 opening cutscene with START/A
        (1000, 1008, ish.BTN_START, 0, 0),
        (1100, 1108, ish.BTN_A, 0, 0),
        # Clear StageName MARSH
        (1300, 1308, ish.BTN_A, 0, 0),
        (1450, 1458, ish.BTN_A, 0, 0),
    ]
    ish.inject_input_script(rom, ev)
    # Note: to load PLAYER_VA (0x807FF000) cleanly WITHOUT touching main game flow,
    # put the 11-word copy right inside 0x801ABFD8 -> then jump right back to original 0x801ABFE0!
    orig_w0, orig_w1 = struct.unpack_from(">II", base, 0x801ABFD8 - 0x80184000)
    stub = [
        orig_w0, orig_w1,
        0x08000000 | (((0x801ABFD8 + 8) >> 2) & 0x03FFFFFF), 0x00000000,
    ]
    for i, w in enumerate(stub):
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
    fix_n64_crc(rom)
    return rom


def main():
    base = V33_PATH.read_bytes()
    results = []

    print("=== [1] ALL 9 Pickup / Skill Banner Cases (sub_80243534, debug-triggered) ===")
    cases = [
        (0,   "00_SkillUp"),
        (5,   "05_MaxSkill"),
        (10,  "10_HPRecovery"),
        (11,  "11_Armor"),
        (35,  "35_SkillPowerup"),
        (44,  "44_Weapon_IonBlaster"),
        (104, "104_Cartridge_Ion"),
        (108, "108_Magic_Venomous"),
        (48,  "48_Weapon_DiscusLong"),
    ]
    banner_pngs = []
    for iid, lbl in cases:
        r = td.run_shot(f"v33_bnr_{lbl}", make_banner_test_rom(base, iid), "120", timeout=35)
        results.append(r)
        if r["metrics"]:
            banner_pngs.append(td.OUT_DIR / r["metrics"][0][0])

    # Build 3x3 contact sheet
    sheet = Image.new("RGB", (3 * 640, 3 * 480), (10, 10, 14))
    for i, p in enumerate(banner_pngs):
        im = Image.open(p).convert("RGB")
        dr = ImageDraw.Draw(im)
        dr.rectangle([0, 0, 260, 24], fill=(0, 0, 0))
        dr.text((6, 5), cases[i][1], fill=(255, 225, 120))
        sheet.paste(im, ((i % 3) * 640, (i // 3) * 480))
    sheet.resize((1280, 960), Image.Resampling.BILINEAR).save(QA_DIR / "v33_all_pickup_banners_grid.png")
    print("[Grid] Saved v33_all_pickup_banners_grid.png")

    print("\n=== [2] REAL Physical Ion Blaster Pickup Walk (NO cheat/debug!) ===")
    results.append(td.run_shot("v33_real_walk_pickup", make_real_pickup_rom(base), "75,90,110,130", timeout=45))

    print("\n=== [3] Game Over / CONTINUE? (sub_802327B8, debug-triggered) ===")
    results.append(td.run_shot("v33_gameover_continue", make_gameover_rom(base), "120", timeout=35))

    print("\n=== [4] ContPak SAVE & LOAD Screens ===")
    results.append(td.run_shot("v33_contpak_save", td.make_contpak_rom(base, save_mode=1), "150", timeout=35))
    results.append(td.run_shot("v33_contpak_load", td.make_contpak_rom(base, save_mode=0), "150", timeout=35))

    print("\n=== [5] REAL Full-Boot Flow (ExpPak->Title->MainSelect->SinglePlay->Demo->StageName->Ep1M1) ===")
    results.append(td.run_shot("v33_real_boot_flow", make_real_boot_flow_rom(base), "240,420,700,900,1150,1380,1600", timeout=75))

    (QA_DIR / "v33_deep_qa_results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    ok_n = sum(1 for r in results if r["ok"])
    print(f"\n=== V3.3 DEEP QA SUMMARY: {ok_n}/{len(results)} PASS ===")


if __name__ == "__main__":
    main()
