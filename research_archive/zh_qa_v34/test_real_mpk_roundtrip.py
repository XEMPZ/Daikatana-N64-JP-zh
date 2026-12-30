"""Targeted real Controller Pak round-trip test on 100% UNMODIFIED v3.3-candidate:
1. Cold boot -> MainSelect -> SAVE GAME -> Slot 0 -> DD (select 保存, not 取消!) -> A (SAVE!)
2. Capture populated SAVE GAME slot 0.
3. Cold restart -> MainSelect -> LOAD GAME -> Capture populated LOAD GAME slot 0 -> A (LOAD!) -> Confirm loaded!
4. Also test Ep1M3 Stage-Select save -> Wait: keep it super clean, verify slot 0 data changes MPK SHA-256!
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

OUT = rf.OUT
TMP = rf.TMP
SAV = TMP / "isolated_mpk_roundtrip"


def mpk_hash():
    files = sorted(SAV.glob("*.mpk"))
    return [(f.name, f.stat().st_size, hashlib.sha256(f.read_bytes()).hexdigest()) for f in files]


def main():
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
    if SAV.exists():
        shutil.rmtree(SAV)
    SAV.mkdir(parents=True)
    rf.SAV = SAV
    rom_p = TMP / "v33_unmodified.z64"
    shots = []

    def snap(hwnd, tag):
        fp = OUT / f"mpk_{tag}.png"
        arr = tr.fast_grab(hwnd, fp)
        m, s = round(float(arr.mean()), 1), round(float(arr.std()), 1)
        print(f"  [SNAP] {tag:24s} mean={m:4.1f} std={s:4.1f}", flush=True)
        shots.append({"tag": tag, "file": fp.name, "mean": m, "std": s})
        return arr

    print("=== [1] Cold boot -> Real SAVE GAME into Slot 0 (select 保存!) ===", flush=True)
    p, hwnd = rf.launch_unmodified(rom_p, disable_extra_mem=False)
    try:
        cur = tr.wait_for_mainsel(hwnd)
        time.sleep(0.7)
        for _ in range(6):
            if tr.is_mainsel(cur) and tr.selected_row(cur)[0] == 4:
                break
            rf.tap("DD", 0.22, 0.5)
            cur = tr.fast_grab(hwnd)
        snap(hwnd, "01_hover_save")
        rf.tap("A", 0.22, 1.3)
        snap(hwnd, "02_save_empty")
        rf.tap("A", 0.22, 1.0)
        snap(hwnd, "03_confirm_default_cancel")
        rf.tap("DD", 0.22, 0.5)
        snap(hwnd, "04_confirm_hover_save")
        rf.tap("A", 0.22, 2.2)
        snap(hwnd, "05_after_confirm_save")
        time.sleep(1.0)
    finally:
        p.terminate()
        try: p.wait(timeout=5)
        except subprocess.TimeoutExpired: p.kill()

    h_after_save = mpk_hash()
    print(f"  MPK after save: {h_after_save}", flush=True)

    print("=== [2] Cold restart -> Real LOAD GAME from Slot 0 ===", flush=True)
    p, hwnd = rf.launch_unmodified(rom_p, disable_extra_mem=False)
    try:
        cur = tr.wait_for_mainsel(hwnd)
        time.sleep(0.7)
        for _ in range(5):
            if tr.is_mainsel(cur) and tr.selected_row(cur)[0] == 3:
                break
            rf.tap("DD", 0.22, 0.5)
            cur = tr.fast_grab(hwnd)
        snap(hwnd, "06_hover_load")
        rf.tap("A", 0.22, 1.3)
        snap(hwnd, "07_load_populated")
        rf.tap("A", 0.22, 1.2)
        snap(hwnd, "08_load_confirm_or_result")
        rf.tap("DD", 0.22, 0.5)
        snap(hwnd, "09_load_after_dd")
        rf.tap("A", 0.22, 2.0)
        snap(hwnd, "10_after_load_confirm")
    finally:
        p.terminate()
        try: p.wait(timeout=5)
        except subprocess.TimeoutExpired: p.kill()

    cols, tw, th = 5, 320, 240
    rows = (len(shots) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw, rows * th), (12, 12, 16))
    for i, x in enumerate(shots):
        im = Image.open(OUT / x["file"]).convert("RGB").resize((tw, th), Image.Resampling.BILINEAR)
        dr = ImageDraw.Draw(im)
        dr.rectangle([0, 0, 230, 18], fill=(0, 0, 0))
        dr.text((4, 2), x["tag"][:28], fill=(255, 225, 120))
        sheet.paste(im, ((i % cols) * tw, (i // cols) * th))
    sheet.save(rf.QA_DIR / "v34_mpk_roundtrip_sheet.png")
    (rf.QA_DIR / "v34_mpk_roundtrip_results.json").write_text(json.dumps({
        "mpk_after_save": h_after_save,
        "shots": shots,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[DONE] MPK roundtrip complete.")


if __name__ == "__main__":
    main()
