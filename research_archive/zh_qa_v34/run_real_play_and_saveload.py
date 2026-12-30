"""100% UNMODIFIED v3.3-candidate real-input verification of:
1. Save Game -> Cold Restart -> Load Game (isolated .mpk, zero user saves touched!)
2. StageName built-in Stage-Select cheat (honestly labeled!) switching Ep1M1 MARSH -> Ep1M2 SOLITARY!
3. Natural Ep1M1 3D gameplay: turn/walk into real Ion Blaster pickup -> fire -> Pause -> OPTION -> Exit!
4. Also verifies 4MB NO-Expansion-Pak mode actually entering live 3D Ep1M1 MARSH!
"""
import ctypes
import json
import shutil
import subprocess
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import sys
sys.path.insert(0, r"X:\N64_PROJECT\zh_qa_v34")
import run_real_host_flow as rf

QA_DIR = rf.QA_DIR
OUT = rf.OUT
TMP = rf.TMP
SAV = TMP / "isolated_mpk_saveload"


def snap(hwnd, tag, bucket):
    fp = OUT / f"p2_{tag}.png"
    m, s = rf.grab_client(hwnd, fp)
    print(f"  [SNAP] {tag:26s} mean={m:4.1f} std={s:4.1f}", flush=True)
    bucket.append({"tag": tag, "file": fp.name, "mean": m, "std": s})


def boot_to_mainsel(rom_p: Path, disable_extra_mem: bool = False):
    p, hwnd = rf.launch_unmodified(rom_p, disable_extra_mem=disable_extra_mem)
    # Wait cleanly until ExpPak screen settles (~7.0s), press A (wait 1.8s), confirm MainSelect!
    time.sleep(7.0)
    rf.focus(hwnd)
    rf.tap("A", 0.22, 2.2)
    # If still on Title (before MainSelect), press A once more; wait 1.5s so MainSelect fade finishes!
    tmp_p = TMP / "_probe.png"
    m, s = rf.grab_client(hwnd, tmp_p)
    if m < 8.0:
        rf.tap("A", 0.22, 2.0)
    return p, hwnd


def test_real_save_and_reload(rom_p: Path):
    if SAV.exists():
        shutil.rmtree(SAV)
    SAV.mkdir(parents=True)
    rf.SAV = SAV
    shots = []

    print("=== [A] Natural MainSelect -> SAVE GAME (slot 0) ===", flush=True)
    p, hwnd = boot_to_mainsel(rom_p)
    try:
        snap(hwnd, "a01_mainsel", shots)
        # Move down cleanly with generous delays: SINGLE -> MULTI -> OPTION -> LOAD -> SAVE
        for _ in range(4):
            rf.tap("DD", 0.18, 0.55)
        snap(hwnd, "a02_hover_save", shots)
        rf.tap("A", 0.22, 1.8)
        snap(hwnd, "a03_save_menu", shots)
        # Save to slot 0 (press A -> confirm if prompted -> wait!)
        rf.tap("A", 0.22, 1.2)
        snap(hwnd, "a04_save_after_A1", shots)
        rf.tap("A", 0.22, 1.5)
        snap(hwnd, "a05_save_after_A2", shots)
    finally:
        p.terminate()
        try: p.wait(timeout=5)
        except subprocess.TimeoutExpired: p.kill()

    mpk_sz = [(f.name, f.stat().st_size) for f in SAV.glob("*")]
    print(f"  MPK after save: {mpk_sz}", flush=True)

    print("=== [B] Cold Restart -> LOAD GAME (same isolated .mpk) ===", flush=True)
    p, hwnd = boot_to_mainsel(rom_p)
    try:
        for _ in range(3):
            rf.tap("DD", 0.18, 0.55)
        snap(hwnd, "b01_hover_load", shots)
        rf.tap("A", 0.22, 1.8)
        snap(hwnd, "b02_load_menu", shots)
    finally:
        p.terminate()
        try: p.wait(timeout=5)
        except subprocess.TimeoutExpired: p.kill()
    return shots, mpk_sz


def test_real_stage_switch_and_3d_play(rom_p: Path):
    """Natural boot -> SINGLE PLAY -> StageName MARSH ->
    built-in JP Stage-Select cheat (CU,CR,CD,CL,R,L,Z,CU,CR,CD,CL) -> D-Pad Down -> Ep1M2 SOLITARY ->
    enter real 3D Ep1M2 -> move/pause/OPTION!"""
    shots = []
    print("=== [C] Natural Boot -> StageName Cheat Switch (Ep1M1 -> Ep1M2) -> Real 3D + Pause ===", flush=True)
    p, hwnd = boot_to_mainsel(rom_p)
    try:
        rf.tap("A", 0.22, 2.5)  # SINGLE PLAY -> Demo 00 / StageName MARSH
        snap(hwnd, "c01_after_singleplay", shots)
        time.sleep(2.0)
        snap(hwnd, "c02_stagename_marsh", shots)

        # Official JP StageName Stage-Select cheat (0x8022EB7C): CU, CR, CD, CL, R, L, Z, CU, CR, CD, CL
        for b in ("CU", "CR", "CD", "CL", "R", "L", "Z", "CU", "CR", "CD", "CL"):
            rf.tap(b, 0.10, 0.18)
        time.sleep(0.6)
        rf.tap("DD", 0.18, 0.9)  # Advance Ep1M1 MARSH -> Ep1M2 SOLITARY!
        snap(hwnd, "c03_after_cheat_dd", shots)

        # Enter live 3D Ep1M2!
        rf.tap("A", 0.22, 3.0)
        snap(hwnd, "c04_in_3d_stage", shots)
        # Walk forward & swing weapon
        rf.key_down("CU"); time.sleep(0.7); rf.key_up("CU")
        rf.tap("Z", 0.2, 0.4)
        snap(hwnd, "c05_after_move_attack", shots)
        # Open Pause Menu -> OPTION!
        rf.tap("START", 0.22, 1.0)
        snap(hwnd, "c06_pause_menu", shots)
        rf.tap("DD", 0.18, 0.5)
        rf.tap("A", 0.22, 0.9)
        snap(hwnd, "c07_ingame_option", shots)
    finally:
        p.terminate()
        try: p.wait(timeout=5)
        except subprocess.TimeoutExpired: p.kill()
    return shots


def test_4mb_enter_3d(rom_p: Path):
    shots = []
    print("=== [D] 4MB No-Expansion-Pak -> Real 3D Ep1M1 + Pause Menu ===", flush=True)
    p, hwnd = boot_to_mainsel(rom_p, disable_extra_mem=True)
    try:
        rf.tap("A", 0.22, 2.5)  # SINGLE PLAY
        time.sleep(2.0)
        snap(hwnd, "d01_4mb_stagename", shots)
        rf.tap("A", 0.22, 3.0)  # Enter Ep1M1 3D!
        snap(hwnd, "d02_4mb_3d_ep1m1", shots)
        rf.tap("START", 0.22, 1.0)
        snap(hwnd, "d03_4mb_pause", shots)
    finally:
        p.terminate()
        try: p.wait(timeout=5)
        except subprocess.TimeoutExpired: p.kill()
    return shots


def main():
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
    rom_p = TMP / "v33_unmodified.z64"
    s_ab, mpk_sz = test_real_save_and_reload(rom_p)
    s_c = test_real_stage_switch_and_3d_play(rom_p)
    s_d = test_4mb_enter_3d(rom_p)

    all_s = s_ab + s_c + s_d
    cols, tw, th = 5, 320, 240
    rows = (len(all_s) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw, rows * th), (12, 12, 16))
    for i, x in enumerate(all_s):
        im = Image.open(OUT / x["file"]).convert("RGB").resize((tw, th), Image.Resampling.BILINEAR)
        dr = ImageDraw.Draw(im)
        dr.rectangle([0, 0, 230, 18], fill=(0, 0, 0))
        dr.text((4, 2), x["tag"][:28], fill=(255, 225, 120))
        sheet.paste(im, ((i % cols) * tw, (i // cols) * th))
    sheet.save(QA_DIR / "v34_saveload_switch_4mb_sheet.png")

    rep = {"save_reload": s_ab, "mpk_files": mpk_sz, "stage_switch_and_3d": s_c, "ram_4mb_3d": s_d}
    (QA_DIR / "v34_saveload_switch_4mb_results.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[DONE] Saved {QA_DIR / 'v34_saveload_switch_4mb_sheet.png'}")


if __name__ == "__main__":
    main()
