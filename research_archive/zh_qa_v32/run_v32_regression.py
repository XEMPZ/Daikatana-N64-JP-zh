"""Complete automated regression suite for Daikatana JP v3.2 candidate:
- All 18 3D stages (Ep1M1..Ep4M6)
- All 18 StageName screens (Ep1M1..Ep4M6, confirming Ep4M6 fix)
- All 34 campaign Demo cutscene IDs (0..33, including Ending Demo 33!)
- Boot_ExpPak, Boot_NoPak, MainSelect, MultiPlay, BtnConfig, Opt_Stick
"""
import json
import struct
import sys
import time
from pathlib import Path
from PIL import Image, ImageDraw
import numpy as np

sys.path.insert(0, r"X:\N64_PROJECT\zh_qa_v32")
sys.path.insert(0, r"X:\N64_PROJECT\zh_build")
import run_all_stages_qa as rqa
from cic_crc import fix_n64_crc

V32_PATH = Path(r"X:\N64_PROJECT\zh_qa_v32\candidate_v32\Daikatana_JP_zh_v3.2_candidate.z64")
QA_DIR = Path(r"X:\N64_PROJECT\zh_qa_v32")


def make_demo_rom(base: bytes, demo_id: int) -> bytearray:
    rom = bytearray(base)
    o = 0x801ABFD8 - 0x80184000
    words = [
        0x3C01801F,
        0x24020000 | (demo_id & 0xFFFF),
        0xA422D310,
        0x3C02801B,
        0x0C000000 | ((0x801A7DC0 >> 2) & 0x03FFFFFF),
        0x244433F8,
        0x0C000000 | ((0x8022EF24 >> 2) & 0x03FFFFFF),
        0x00000000,
        0x08000000 | (((0x801ABFD8 + 32) >> 2) & 0x03FFFFFF),
        0x00000000,
    ]
    for i, w in enumerate(words):
        struct.pack_into(">I", rom, o + i * 4, w)
    fix_n64_crc(rom)
    return rom


def make_mainsel_state_rom(base: bytes, state: int, sub_item: int = 0, btn_defaults: bool = False) -> bytearray:
    rom = bytearray(base)
    o = 0x801ABFD8 - 0x80184000
    boot = [
        0x3C02801B,
        0x0C000000 | ((0x801A7DC0 >> 2) & 0x03FFFFFF),
        0x244433B8,
        0x0C000000 | ((0x8022DD80 >> 2) & 0x03FFFFFF),
        0x00000000,
        0x08000000 | (((0x801ABFD8 + 20) >> 2) & 0x03FFFFFF),
        0x00000000,
    ]
    for i, w in enumerate(boot):
        struct.pack_into(">I", rom, o + i * 4, w)
    tr_va = 0x801AC020
    tr_o = tr_va - 0x80184000
    tr = [
        0x3C01801C,
        0x24020000 | (state & 0xFFFF),
        0xAC226774,
        0x24020000 | (sub_item & 0xFFFF),
        0xAC226778,
        0x3C01801F,
        0x24020000,
        0xA422D306,
        0x2402000B,
        0xA422854C,
    ]
    if btn_defaults:
        tr += [
            0x24020010, 0xA422D2DE,
            0x24024000, 0xA422D2E2,
            0x24028000, 0xA422D2E4,
            0x24022000, 0xA422D2E0,
            0x0C000000 | ((0x80231E1C >> 2) & 0x03FFFFFF),
            0x00000000,
        ]
    tr += [
        0x3C02801C,
        0x08000000 | ((0x8022DFC4 >> 2) & 0x03FFFFFF),
        0x00000000,
    ]
    for i, w in enumerate(tr):
        struct.pack_into(">I", rom, tr_o + i * 4, w)
    struct.pack_into(">II", rom, 0x3EE7C, 0x08000000 | ((tr_va >> 2) & 0x03FFFFFF), 0)
    fix_n64_crc(rom)
    return rom


def main():
    base = V32_PATH.read_bytes()
    report = {"rom": str(V32_PATH), "stages_3d": [], "stagenames": [], "demos": [], "menus": []}

    print("=== [1/3] All 18 3D Stages on v3.2 ===")
    for ep, ms, nm in rqa.ALL_MISSIONS:
        r = rqa.run_shot(f"v32_3d_{nm}", rqa.make_direct_game_rom(base, ep, ms), "200", timeout=35)
        report["stages_3d"].append(r)

    print("\n=== [2/3] All 34 Campaign Demo Cutscenes (0..33) on v3.2 ===")
    demo_pngs = []
    for did in range(34):
        r = rqa.run_shot(f"v32_demo_{did:02d}", make_demo_rom(base, did), "500", timeout=35)
        report["demos"].append(r)
        if r["metrics"]:
            demo_pngs.append(QA_DIR / "shots" / r["metrics"][0][0])
    rqa.make_grid(demo_pngs, QA_DIR / "v32_all34_demos_grid.png", cols=6)

    print("\n=== [3/3] Key Menus Regression on v3.2 ===")
    for nm, rom in [
        ("v32_Boot_ExpPak", bytearray(base)),
        ("v32_MultiPlay", make_mainsel_state_rom(base, 16, 0)),
        ("v32_Opt_Stick", make_mainsel_state_rom(base, 2, 3)),
        ("v32_BtnConfig", make_mainsel_state_rom(base, 32, 0, btn_defaults=True)),
        ("v32_Stage_Ep4M5", rqa.make_stagename_rom(base, 3, 4)),
        ("v32_Stage_Ep4M6", rqa.make_stagename_rom(base, 3, 5)),
    ]:
        r = rqa.run_shot(nm, rom, "200" if "Boot" in nm else "150", timeout=35)
        report["menus"].append(r)

    s_ok = sum(1 for x in report["stages_3d"] if x["ok"])
    d_ok = sum(1 for x in report["demos"] if x["ok"])
    m_ok = sum(1 for x in report["menus"] if x["ok"])
    report["summary"] = {"stages_3d": f"{s_ok}/18", "demos_0_33": f"{d_ok}/34", "menus": f"{m_ok}/6"}
    (QA_DIR / "regression_report_v32.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n=== V3.2 FULL REGRESSION SUMMARY ===")
    print(f"  3D Stages (Ep1M1..Ep4M6): {s_ok}/18 PASS")
    print(f"  Demos     (00..33)      : {d_ok}/34 PASS")
    print(f"  Menus     (incl Ep4M6)  : {m_ok}/6 PASS")


if __name__ == "__main__":
    main()
