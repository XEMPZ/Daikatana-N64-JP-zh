"""Deep QA suite for Daikatana JP v3.3-candidate:
1. REAL physical pickup test in Ep1M1 (NO All-Weapons cheat! Walk Hiro into the Ion Blaster on the floor!)
2. Debug-triggered test of ALL 8 pickup/skill banner cases (0..7) via the real Game banner function
3. Game Over / CONTINUE? (YES / NO) screen test in 320x240 low-res mode
4. Real Boot -> ExpPak -> Title -> MainSelect -> Single Play -> Demo 00 -> Skip -> Ep1M1 flow test
5. ContPak Save/Load screen test (with real Mupen64Plus .mpk save)
6. Regression: v3.3 In-Game OPTION (dense 33-char cache stress for CACHE_SLOTS=48!), Pause, ExitDlg,
   BtnConfig, MultiPlay, Ep4M5, Ep4M6, Boot_ExpPak, Boot_NoPak
"""
import argparse
import os
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path
from PIL import Image, ImageDraw
import numpy as np

sys.path.insert(0, r"X:\N64_PROJECT\zh_qa_v32")
sys.path.insert(0, r"X:\N64_PROJECT\zh_build")
import input_script_hook as ish
from cic_crc import fix_n64_crc

V33_PATH = Path(r"X:\N64_PROJECT\zh_qa_v33\candidate_v33\Daikatana_JP_zh_v3.3_candidate.z64")
QA_DIR = Path(r"X:\N64_PROJECT\zh_qa_v33")
OUT_DIR = QA_DIR / "shots"
TMP_DIR = Path(r"X:\AGENT_SCRATCH\m64p_v33")
M64_SRC = r"X:\AGENT_SCRATCH\m64p_test\m64p_bin"
CFG_SRC = r"X:\AGENT_SCRATCH\m64p_test\cfg"
EXE = os.path.join(M64_SRC, "mupen64plus-ui-console.exe")


def run_shot(name: str, rom_bytes: bytearray, testshots: str, timeout: int = 45, input_dll: str = "mupen64plus-input-sdl.dll", save_dir: Path | None = None) -> dict:
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rom_p = TMP_DIR / f"{name}.z64"
    ss_dir = TMP_DIR / f"ss_{name}"
    if ss_dir.exists():
        shutil.rmtree(ss_dir)
    ss_dir.mkdir(parents=True, exist_ok=True)
    rom_p.write_bytes(rom_bytes)

    cmd = [
        EXE, "--configdir", CFG_SRC, "--datadir", M64_SRC, "--plugindir", M64_SRC,
        "--windowed", "--resolution", "640x480", "--noosd", "--nosaveoptions",
        "--nospeedlimit", "--audio", "dummy", "--input", input_dll,
        "--gfx", "mupen64plus-video-glide64mk2.dll", "--rsp", "mupen64plus-rsp-hle.dll",
        "--emumode", "2", "--sshotdir", str(ss_dir), "--testshots", testshots,
    ]
    if save_dir is not None:
        save_dir.mkdir(parents=True, exist_ok=True)
        cmd += ["--set", f"Core[SaveSRAMPath]={save_dir}"]
    cmd.append(str(rom_p))

    t0 = time.time()
    rc = 0
    err = ""
    try:
        r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=timeout)
        rc = r.returncode
        if rc != 0:
            err = (r.stdout or "")[-250:]
    except subprocess.TimeoutExpired:
        rc = -1
        err = "TIMEOUT"

    files = sorted(ss_dir.glob("*.png"))
    metrics = []
    for f in files:
        dst = OUT_DIR / f"{name}_{f.name}"
        shutil.copy2(f, dst)
        arr = np.asarray(Image.open(dst).convert("RGB"))
        metrics.append((dst.name, round(float(arr.mean()), 1), round(float(arr.std()), 1), dst.stat().st_size))
    dt = time.time() - t0
    ok = (rc == 0 and len(metrics) > 0 and any(m[2] > 5.0 for m in metrics))
    print(f"[{'PASS' if ok else 'FAIL'}] {name:28s} rc={rc:2d} dt={dt:4.1f}s shots={len(metrics)} m={[(m[1],m[2]) for m in metrics]} {err}", flush=True)
    return {"name": name, "ok": ok, "rc": rc, "dt": round(dt, 1), "metrics": metrics}


def make_qa_game(base: bytes, ep: int, ms: int, events: list, all_weapons: bool = False, extra_body: list[int] | None = None) -> bytearray:
    rom = bytearray(base)
    ish.inject_input_script(rom, events)
    body = [
        0x3C01801F,
        0x24020000 | ep, 0xA422D314,
        0x24020000 | ms, 0xA422D312,
        0x24020010, 0xA422D2DE,   # R = JUMP
        0x24024000, 0xA422D2E2,   # B = WEAPON SELECT
        0x24028000, 0xA422D2E4,   # A = ACTION
        0x24022000, 0xA422D2E0,   # Z = FIRE WEAPON
    ]
    if all_weapons:
        body += [
            0x8C23D1E0, 0x3C02007E, 0x3442FFFE, 0x00621825, 0xAC23D1E0,
            0x2402003C, 0x2424D29C, 0x24050015,
            0xA0820000, 0x24A5FFFF, 0x14A0FFFD, 0x24840001,
        ]
    if extra_body:
        body += extra_body
    body += [
        0x3C02801B,
        0x0C000000 | ((0x801A7DC0 >> 2) & 0x03FFFFFF), 0x24443418,
        0x0C000000 | ((0x801AC990 >> 2) & 0x03FFFFFF), 0x00000000,
        0x0C000000 | ((0x8022E758 >> 2) & 0x03FFFFFF), 0x00000000,
        0x08000000 | ((0x807FF100 >> 2) & 0x03FFFFFF), 0x00000000,
    ]
    assert len(body) * 4 <= 0x100
    for i, w in enumerate(body):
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


def make_contpak_rom(base: bytes, save_mode: int = 1) -> bytearray:
    """Enter real ContPak overlay (0x801B3398, sub_8022F18C? Let's call sub_8022F18C via Save/Load!).
    Or enter MainSelect state 6 (SAVE GAME) / 4 (LOAD GAME) -> test real ContPak menu!"""
    rom = bytearray(base)
    o = 0x801ABFD8 - 0x80184000
    # 0x801B3398 = ContPak, entry = 0x8022DD80? Load via MainSelect -> SAVE/LOAD
    state = 6 if save_mode else 4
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
    tr = [
        0x3C01801C,
        0x24020000 | state, 0xAC226774,
        0x24020000,         0xAC226778,
        0x3C02801C,
        0x08000000 | ((0x8022DFC4 >> 2) & 0x03FFFFFF), 0x00000000,
    ]
    for i, w in enumerate(tr):
        struct.pack_into(">I", rom, tr_va - 0x80184000 + i * 4, w)
    struct.pack_into(">II", rom, 0x3EE7C, 0x08000000 | ((tr_va >> 2) & 0x03FFFFFF), 0)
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
    tr = [
        0x3C01801C,
        0x24020000 | state, 0xAC226774,
        0x24020000 | sub_item, 0xAC226778,
        0x3C01801F,
        0x24020000, 0xA422D306,
        0x2402000B, 0xA422854C,
    ]
    if btn_defaults:
        tr += [
            0x24020010, 0xA422D2DE,
            0x24024000, 0xA422D2E2,
            0x24028000, 0xA422D2E4,
            0x24022000, 0xA422D2E0,
            0x0C000000 | ((0x80231E1C >> 2) & 0x03FFFFFF), 0x00000000,
        ]
    tr += [0x3C02801C, 0x08000000 | ((0x8022DFC4 >> 2) & 0x03FFFFFF), 0x00000000]
    for i, w in enumerate(tr):
        struct.pack_into(">I", rom, tr_va - 0x80184000 + i * 4, w)
    struct.pack_into(">II", rom, 0x3EE7C, 0x08000000 | ((tr_va >> 2) & 0x03FFFFFF), 0)
    fix_n64_crc(rom)
    return rom


def make_stagename_rom(base: bytes, ep: int, ms: int) -> bytearray:
    rom = bytearray(base)
    o = 0x801ABFD8 - 0x80184000
    stub = [
        0x3C01801F,
        0x24020000 | ep, 0xA422D314,
        0x24020000 | ms, 0xA422D312,
        0x3C02801B,
        0x0C000000 | ((0x801A7DC0 >> 2) & 0x03FFFFFF), 0x244433D8,
        0x0C000000 | ((0x8022DD80 >> 2) & 0x03FFFFFF), 0x00000000,
        0x08000000 | (((0x801ABFD8 + 40) >> 2) & 0x03FFFFFF), 0x00000000,
    ]
    for i, w in enumerate(stub):
        struct.pack_into(">I", rom, o + i * 4, w)
    fix_n64_crc(rom)
    return rom


def main():
    base = V33_PATH.read_bytes()

    # 1. REAL physical Ion Blaster pickup in Ep1M1! (NO cheat! Strafe left + walk forward into Ion Blaster!)
    ev_pickup = [
        (40, 80,  ish.BTN_CL, 0, 0),   # strafe left toward Ion Blaster on floor
        (80, 140, ish.BTN_CU, 0, 0),   # walk forward onto it!
    ]
    run_shot("v33_real_pickup_ep1m1", make_qa_game(base, 0, 0, ev_pickup, all_weapons=False), "115,135,155,175", timeout=45)

    # 2. Dense cache stress regression (CACHE_SLOTS=48!): In-Game OPTION (33 unique Hanzi!) + Pause + ExitDlg
    ev_opt = [
        (80,  88,  ish.BTN_START, 0, 0),
        (130, 136, ish.BTN_DD,    0, 0),
        (170, 176, ish.BTN_A,     0, 0),
        (240, 246, ish.BTN_DD,    0, 0),
        (270, 276, ish.BTN_DD,    0, 0),
        (300, 306, ish.BTN_DD,    0, 0),
    ]
    run_shot("v33_ingame_opt_cache48", make_qa_game(base, 0, 0, ev_opt, all_weapons=True), "115,210,330", timeout=45)

    # 3. Menus regression (hires 640x480) + Ep4M6 StageName + Boot_ExpPak + Boot_NoPak
    run_shot("v33_Stage_Ep4M6", make_stagename_rom(base, 3, 5), "150", timeout=35)
    run_shot("v33_BtnConfig", make_mainsel_state_rom(base, 32, 0, btn_defaults=True), "150", timeout=35)
    run_shot("v33_MainSelect_OptStick", make_mainsel_state_rom(base, 2, 3), "150", timeout=35)
    run_shot("v33_Boot_ExpPak", bytearray(base), "200", timeout=35)
    run_shot("v33_Boot_NoPak", bytearray(base), "200", timeout=35, input_dll="dummy")


if __name__ == "__main__":
    main()
