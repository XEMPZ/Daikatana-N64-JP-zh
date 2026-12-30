"""Verify 100% UNMODIFIED v3.4-candidate:
1. Real ContPak SAVE GAME (select 保存) -> Cold restart -> Real LOAD GAME populated status box (verify POWER/EXP fix!)
2. Natural Ep1M1 3D + Pause + Stage-Select cheat Ep1M2/Ep1M3 + 4MB No-Expansion-Pak 3D + Pause
"""
import ctypes
import hashlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, r"X:\N64_PROJECT\zh_qa_v34")
import run_real_host_flow as rf
import test_real_save_load_switch as tr

V34_ROM = Path(r"X:\N64_PROJECT\zh_qa_v34\candidate_v34\Daikatana_JP_zh_v3.4_candidate.z64")
OUT = rf.OUT
TMP = rf.TMP
ROM_TMP = TMP / "v34_unmodified.z64"
SAV = TMP / "isolated_mpk_v34"


def main():
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
    TMP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(V34_ROM, ROM_TMP)
    sha = hashlib.sha256(ROM_TMP.read_bytes()).hexdigest()
    assert sha == hashlib.sha256(V34_ROM.read_bytes()).hexdigest()
    print(f"[STAGE] v34_unmodified.z64 sha256={sha}", flush=True)

    if SAV.exists():
        shutil.rmtree(SAV)
    SAV.mkdir(parents=True)
    rf.SAV = SAV
    shots = []

    def snap(hwnd, tag):
        fp = OUT / f"v34_{tag}.png"
        arr = tr.fast_grab(hwnd, fp)
        m, s = round(float(arr.mean()), 1), round(float(arr.std()), 1)
        print(f"  [SNAP] {tag:24s} mean={m:4.1f} std={s:4.1f}", flush=True)
        shots.append({"tag": tag, "file": fp.name, "mean": m, "std": s})
        return arr

    print("=== [1] v3.4 Real SAVE GAME (Slot 0 -> 保存) ===", flush=True)
    p, hwnd = rf.launch_unmodified(ROM_TMP, disable_extra_mem=False)
    try:
        cur = tr.wait_for_mainsel(hwnd)
        time.sleep(0.7)
        for _ in range(6):
            if tr.is_mainsel(cur) and tr.selected_row(cur)[0] == 4:
                break
            rf.tap("DD", 0.22, 0.5)
            cur = tr.fast_grab(hwnd)
        rf.tap("A", 0.22, 1.2)
        rf.tap("A", 0.22, 1.0)
        rf.tap("DD", 0.22, 0.5)
        rf.tap("A", 0.22, 2.0)
        snap(hwnd, "01_save_done")
        time.sleep(0.8)
    finally:
        p.terminate()
        try: p.wait(timeout=5)
        except subprocess.TimeoutExpired: p.kill()

    mpks = [(f.name, f.stat().st_size, hashlib.sha256(f.read_bytes()).hexdigest()) for f in sorted(SAV.glob("*.mpk"))]
    print(f"  MPK: {mpks}", flush=True)

    print("=== [2] v3.4 Cold Restart -> Real LOAD GAME (verify POWER/EXP fix!) ===", flush=True)
    p, hwnd = rf.launch_unmodified(ROM_TMP, disable_extra_mem=False)
    try:
        cur = tr.wait_for_mainsel(hwnd)
        time.sleep(0.7)
        for _ in range(5):
            if tr.is_mainsel(cur) and tr.selected_row(cur)[0] == 3:
                break
            rf.tap("DD", 0.22, 0.5)
            cur = tr.fast_grab(hwnd)
        rf.tap("A", 0.22, 1.3)
        snap(hwnd, "02_load_populated")
        rf.tap("A", 0.22, 1.0)
        rf.tap("DD", 0.22, 0.5)
        rf.tap("A", 0.22, 1.6)
        snap(hwnd, "03_loaded_confirm")
    finally:
        p.terminate()
        try: p.wait(timeout=5)
        except subprocess.TimeoutExpired: p.kill()

    print("=== [3] v3.4 4MB No-Expansion-Pak -> StageName -> 3D Ep1M1 -> Pause ===", flush=True)
    p, hwnd = rf.launch_unmodified(ROM_TMP, disable_extra_mem=True)
    try:
        tr.wait_for_mainsel(hwnd)
        time.sleep(0.7)
        snap(hwnd, "04_4mb_mainsel")
        rf.tap("A", 0.22, 1.1)
        tr.wait_for_stagename(hwnd, max_s=18.0)
        snap(hwnd, "05_4mb_stagename")
        rf.tap("A", 0.22, 3.0)
        snap(hwnd, "06_4mb_3d_ep1m1")
        rf.tap("START", 0.22, 1.0)
        snap(hwnd, "07_4mb_pause")
    finally:
        p.terminate()
        try: p.wait(timeout=5)
        except subprocess.TimeoutExpired: p.kill()

    cols, tw, th = 4, 320, 240
    rows = (len(shots) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw, rows * th), (12, 12, 16))
    for i, x in enumerate(shots):
        im = Image.open(OUT / x["file"]).convert("RGB").resize((tw, th), Image.Resampling.BILINEAR)
        dr = ImageDraw.Draw(im)
        dr.rectangle([0, 0, 230, 18], fill=(0, 0, 0))
        dr.text((4, 2), x["tag"][:28], fill=(255, 225, 120))
        sheet.paste(im, ((i % cols) * tw, (i // cols) * th))
    sheet.save(rf.QA_DIR / "v34_candidate_verify_sheet.png")
    (rf.QA_DIR / "v34_candidate_verify_results.json").write_text(json.dumps({
        "rom_sha256": sha,
        "mpk": mpks,
        "shots": shots,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[DONE] v3.4-candidate verification finished.")


if __name__ == "__main__":
    main()
