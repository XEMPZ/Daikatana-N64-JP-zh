"""Verify REAL non-zero stats/EXP ContPak Save -> Cold Restart -> Unmodified v3.4 Load!

STRICT TRANSPARENCY:
  - Step 1 (debug_state_assisted) runs a QA-only temp ROM that seeds realistic non-zero stats
    (VIT=4, ATK=3, SPD=5, ACR=2, PWR=6, EXP=123, Stage=Ep1M2 SOLITARY) via free scratch 0x807FF100,
    calls sub_801AC9F0() to populate the staging struct, and launches the REAL MainSelect menu so
    the normal SAVE GAME -> Slot 0 -> DD (保存) -> A path writes a real N64 .mpk file.
  - Step 2 cold-restarts 100% UNMODIFIED Daikatana_JP_zh_v3.4_candidate.z64 using headless
    mupen64plus-input-script.dll, opens LOAD GAME, and screenshots the populated non-zero status box!
"""
import hashlib
import json
import shutil
import struct
import sys
from pathlib import Path

sys.path.insert(0, r"X:\N64_PROJECT\zh_qa_v34\input_plugin")
sys.path.insert(0, r"X:\N64_PROJECT\zh_build")
import run_headless_qa as rq
import test_headless_exact_flow as tf
from cic_crc import fix_n64_crc

SCR = rq.SCRATCH
QA = rq.ROOT / "zh_qa_v34"
V34_Z64 = rq.V34_Z64


def make_debug_nonzero_save_rom(base: bytes) -> Path:
    rom = bytearray(base)
    body = [
        0x3C01801F,                # lui $at, 0x801F
        0x24020000, 0xA422D314,    # ep = 0
        0x24020001, 0xA422D312,    # ms = 1 (SOLITARY)
        0x24020004, 0xA422D254,    # VIT = 4
        0x24020003, 0xA422D256,    # ATK = 3
        0x24020005, 0xA422D258,    # SPD = 5
        0x24020002, 0xA422D25A,    # ACR = 2
        0x24020006, 0xA422D25C,    # PWR = 6
        0x2402007B, 0xA422D252,    # EXP = 123
        0x24020005, 0xA422D26C,    # eq = 5 (Ion Blaster)
        0x24020021, 0xAC22D1E0,    # wp = 0x21
        # Sync ContPak staging struct (0x801ECC6C..) via sub_801AC9F0()
        0x0C000000 | ((0x801AC9F0 >> 2) & 0x03FFFFFF), 0x00000000,
        # Load & call REAL MainSelect overlay (0x801B33B8 -> 0x8022DD80)
        0x3C02801B,
        0x0C000000 | ((0x801A7DC0 >> 2) & 0x03FFFFFF), 0x244433B8,
        0x0C000000 | ((0x8022DD80 >> 2) & 0x03FFFFFF), 0x00000000,
        0x08000000, 0x00000000,
    ]
    body[-2] = 0x08000000 | (((0x807FF100 + (len(body) - 2) * 4) >> 2) & 0x03FFFFFF)
    for i, w in enumerate(body):
        struct.pack_into(">I", rom, 0x00FF8F00 + i * 4, w)
    loader = [
        0x3C08B0FF, 0x35088F00,
        0x3C09807F, 0x3529F100,
        0x240A0040,
        0x8D0B0000, 0x25080004, 0xAD2B0000, 0x254AFFFF, 0x1540FFFB, 0x25290004,
        0x3C04807F, 0x3484F100, 0x24050100,
        0x0C000000 | ((0x8018BB80 >> 2) & 0x03FFFFFF), 0x00000000,
        0x3C04807F, 0x3484F100, 0x24050100,
        0x0C000000 | ((0x8018BC30 >> 2) & 0x03FFFFFF), 0x00000000,
        0x08000000 | ((0x807FF100 >> 2) & 0x03FFFFFF), 0x00000000,
    ]
    for i, w in enumerate(loader):
        struct.pack_into(">I", rom, (0x801ABFD8 - 0x80184000) + i * 4, w)
    fix_n64_crc(rom)
    out = SCR / "v34_debug_nonzero_save.z64"
    out.write_bytes(rom)
    return out


def main():
    mpk_d = SCR / "mpk_nonzero_test"
    if mpk_d.exists():
        shutil.rmtree(mpk_d)
    mpk_d.mkdir(parents=True)

    dbg_rom = make_debug_nonzero_save_rom(V34_Z64.read_bytes())
    v34_rom = SCR / "v34_unmodified.z64"
    shutil.copy2(V34_Z64, v34_rom)

    # Normal MainSelect flow (shifted +180 polls so MainSelect fade-in finishes cleanly!)
    save_s = [
        "300 325 DD 0 0",   # 0 -> 1 MULTI PLAY
        "370 395 DD 0 0",   # 1 -> 2 OPTION
        "440 465 DD 0 0",   # 2 -> 3 LOAD GAME
        "510 535 DD 0 0",   # 3 -> 4 SAVE GAME
        "590 615 A 0 0",    # Enter SAVE GAME
        "860 890 A 0 0",    # Slot 0 -> dialog (default 取消)
        "990 1020 DD 0 0",  # 取消 -> 保存
        "1110 1140 A 0 0",  # Confirm SAVE!
    ]
    rs = tf.run_640("nz_dbg_save", dbg_rom, save_s, [760, 1280], mpk_d)
    mpks = list(sorted(mpk_d.glob("*.mpk")))
    v34_mpk_name = "DAIKATANA-295CB2EF.mpk"
    if mpks and mpks[0].name != v34_mpk_name:
        shutil.copy2(mpks[0], mpk_d / v34_mpk_name)
    mpk_info = [(f.name, f.stat().st_size, hashlib.sha256(f.read_bytes()).hexdigest()) for f in sorted(mpk_d.glob("*.mpk"))]
    print(f"[STEP 1 DEBUG SAVE] rc={rs['rc']} mpk={mpk_info} shots={[(s['mean'], s['std']) for s in rs['shots']]}", flush=True)

    # Step 2 (100% UNMODIFIED v3.4-candidate): cold restart -> LOAD GAME -> screenshot populated box!
    load_s = [
        "850 875 A 0 0", "1050 1075 A 0 0",
        "1450 1475 DD 0 0", "1520 1545 DD 0 0", "1590 1615 DD 0 0",
        "1680 1705 A 0 0",
    ]
    rl = tf.run_640("nz_unmod_load", v34_rom, load_s, [1320], mpk_d)
    print(f"[STEP 2 UNMODIFIED v3.4 COLD LOAD] rc={rl['rc']} shots={[(s['mean'], s['std']) for s in rl['shots']]}", flush=True)

    (QA / "nonzero_exp_roundtrip.json").write_text(json.dumps({
        "mode": "debug_state_assisted_seed_save + unmodified_v34_headless_cold_load",
        "seeded_stats": {"ep": 0, "ms": 1, "stage": "SOLITARY", "VIT": 4, "ATK": 3, "SPD": 5, "ACR": 2, "PWR": 6, "EXP": 123, "wp": "0x21"},
        "mpk": mpk_info,
        "step1_save": rs,
        "step2_load": rl,
    }, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
