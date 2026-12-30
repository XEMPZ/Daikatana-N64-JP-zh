"""Smart feedback-driven REAL host-input test on 100% UNMODIFIED Daikatana_JP_zh_v3.3_candidate.z64:
1. Confirms MainSelect navigation (tests Arrow Down vs DPad S)
2. Real SAVE GAME to isolated .mpk slot 0 -> Cold restart -> Real LOAD GAME verification!
3. Real StageName official Stage-Select cheat (Ep1M1 MARSH -> Ep1M2 SOLITARY) -> enter 3D Ep1M2 -> Pause!
"""
import ctypes
import json
import shutil
import subprocess
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageGrab
import win32gui

import sys
sys.path.insert(0, r"X:\N64_PROJECT\zh_qa_v34")
import run_real_host_flow as rf

QA_DIR = rf.QA_DIR
OUT = rf.OUT
TMP = rf.TMP
SAV = TMP / "isolated_mpk_real2"

# Add Arrow keys (analog Y Axis = UP 0x26, DOWN 0x28; X Axis = LEFT 0x25, RIGHT 0x27)
rf.VK["SY_U"] = 0x26
rf.VK["SY_D"] = 0x28


def fast_grab(hwnd: int, out_png: Path | None = None) -> np.ndarray:
    """Fast ~20ms client capture via PIL ImageGrab (no ffmpeg spawn overhead)."""
    l, t, r, b = win32gui.GetClientRect(hwnd)
    x0, y0 = win32gui.ClientToScreen(hwnd, (0, 0))
    im = ImageGrab.grab(bbox=(x0, y0, x0 + (r - l), y0 + (b - t)), all_screens=True).convert("RGB")
    if out_png is not None:
        im.save(out_png)
    return np.asarray(im)


def is_exppak(arr: np.ndarray) -> bool:
    """Detect Expansion Pak / No-Expansion-Pak amber warning screen."""
    amber = (arr[:, :, 0] > 120) & (arr[:, :, 1] > 70) & (arr[:, :, 2] < 40)
    return int(amber.sum()) > 1200 and float(arr.mean()) < 6.0


def is_mainsel(arr: np.ndarray) -> bool:
    """Detect MainSelect red button bar frame."""
    top = arr[60:105, 200:440]
    red = (top[:, :, 0] > 140) & (top[:, :, 1] < 40) & (top[:, :, 2] < 40)
    return int(red.sum()) > 1000


def is_stagename(arr: np.ndarray) -> bool:
    """Detect StageName sepia panel (MARSH etc.) with bright white stage title on left."""
    if is_mainsel(arr) or is_exppak(arr):
        return False
    # Check lower-center bright white English title text & dark sepia background
    left_mid = arr[230:275, 40:260]
    white = (left_mid[:, :, 0] > 180) & (left_mid[:, :, 1] > 180) & (left_mid[:, :, 2] > 180)
    return int(white.sum()) > 400 and 10.0 < float(arr.mean()) < 45.0


def selected_row(arr: np.ndarray) -> tuple[int, list[float]]:
    """Identify which MainSelect row (0..4) is highlighted bright white vs dim bronze."""
    ys = [149, 174, 199, 224, 249]
    vals = []
    for yc in ys:
        patch = arr[yc-6:yc+6, 235:405]
        # White text has high min(R,G,B) whereas red border/bronze has low G,B!
        vals.append(float(patch.min(axis=2).mean()))
    return int(np.argmax(vals)), [round(v, 1) for v in vals]


def wait_for_mainsel(hwnd, max_s: float = 28.0) -> np.ndarray:
    t0 = time.time()
    last_tap = 0.0
    exppak_tapped = False
    while time.time() - t0 < max_s:
        rf.focus(hwnd)
        arr = fast_grab(hwnd)
        m, s = float(arr.mean()), float(arr.std())
        if is_mainsel(arr):
            print(f"    [wait_mainsel] HIT MainSelect at {time.time()-t0:.1f}s (mean={m:.1f}, std={s:.1f})", flush=True)
            return arr
        if is_exppak(arr):
            if time.time() - last_tap >= 1.2:
                print(f"    [wait_mainsel] ExpPak at {time.time()-t0:.1f}s -> tap A", flush=True)
                rf.tap("A", 0.20, 0.45)
                last_tap = time.time()
                exppak_tapped = True
            else:
                time.sleep(0.15)
        elif exppak_tapped and time.time() - last_tap >= 1.8 and m > 5.0:
            # Passed ExpPak into Title / attract Demo -> tap A to return to MainSelect
            print(f"    [wait_mainsel] post-ExpPak screen at {time.time()-t0:.1f}s (mean={m:.1f}, std={s:.1f}) -> tap A", flush=True)
            rf.tap("A", 0.18, 0.45)
            last_tap = time.time()
        else:
            time.sleep(0.18)
    fast_grab(hwnd, OUT / "fin_timeout_mainsel.png")
    raise RuntimeError(f"Did not reach MainSelect in {max_s}s (saved fin_timeout_mainsel.png)")


def wait_for_stagename(hwnd, max_s: float = 18.0) -> np.ndarray:
    t0 = time.time()
    arr = fast_grab(hwnd)
    last_tap = 0.0
    while time.time() - t0 < max_s:
        rf.focus(hwnd)
        arr = fast_grab(hwnd)
        if is_stagename(arr):
            print(f"    [wait_stagename] HIT StageName at {time.time()-t0:.1f}s (mean={arr.mean():.1f})", flush=True)
            return arr
        if not is_mainsel(arr) and float(arr.mean()) > 8.0 and time.time() - last_tap >= 1.1:
            rf.tap("A", 0.18, 0.45)
            last_tap = time.time()
        else:
            time.sleep(0.18)
    return arr


def snap(hwnd, tag, bucket):
    fp = OUT / f"fin_{tag}.png"
    arr = fast_grab(hwnd, fp)
    m, s = round(float(arr.mean()), 1), round(float(arr.std()), 1)
    extra = ""
    if is_mainsel(arr):
        row, vals = selected_row(arr)
        extra = f" MainSel row={row} {vals}"
    print(f"  [SNAP] {tag:24s} mean={m:4.1f} std={s:4.1f}{extra}", flush=True)
    bucket.append({"tag": tag, "file": fp.name, "mean": m, "std": s})
    return arr


def main():
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
    if SAV.exists():
        shutil.rmtree(SAV)
    SAV.mkdir(parents=True)
    rf.SAV = SAV
    rom_p = TMP / "v33_unmodified.z64"
    shots = []

    print("=== [1] Test MainSelect Navigation (Arrow Down vs DPad S) + SAVE GAME ===", flush=True)
    p, hwnd = rf.launch_unmodified(rom_p, disable_extra_mem=False)
    try:
        wait_for_mainsel(hwnd)
        time.sleep(0.8)
        snap(hwnd, "01_mainsel_start", shots)
        # Try DPad Down (S) first
        rf.tap("DD", 0.22, 0.6)
        a_dd = snap(hwnd, "02_after_dpad_S", shots)
        # Try Analog Arrow Down (SY_D)
        rf.tap("SY_D", 0.25, 0.6)
        a_sy = snap(hwnd, "03_after_arrow_DOWN", shots)
        # Determine which key moves cursor!
        r_start, _ = selected_row(np.asarray(Image.open(OUT / "fin_01_mainsel_start.png").convert("RGB")))
        r_dd, _ = selected_row(a_dd)
        r_sy, _ = selected_row(a_sy)
        nav_key = "DD" if r_dd != r_start else ("SY_D" if r_sy != r_dd else "DD")
        print(f"  Detected nav_key={nav_key} (r_start={r_start}, r_dd={r_dd}, r_sy={r_sy})", flush=True)

        # Walk to row 4 (SAVE GAME)
        cur_arr = a_sy
        for _ in range(6):
            if is_mainsel(cur_arr) and selected_row(cur_arr)[0] == 4:
                break
            rf.tap(nav_key, 0.22, 0.55)
            cur_arr = snap(hwnd, "04_nav_step", shots)
        # Press A to open SAVE GAME!
        rf.tap("A", 0.22, 1.5)
        snap(hwnd, "05_save_screen", shots)
        # Save into slot 0 -> confirm!
        rf.tap("A", 0.22, 1.2)
        snap(hwnd, "06_save_confirm1", shots)
        rf.tap("A", 0.22, 1.5)
        snap(hwnd, "07_save_confirm2", shots)
        # Wait 1s for .mpk flush
        time.sleep(1.0)
    finally:
        p.terminate()
        try: p.wait(timeout=5)
        except subprocess.TimeoutExpired: p.kill()

    mpks = [(f.name, f.stat().st_size) for f in SAV.glob("*")]
    print(f"  MPK files: {mpks}", flush=True)

    print("=== [2] Cold Restart -> LOAD GAME (verify real slot read-back!) ===", flush=True)
    p, hwnd = rf.launch_unmodified(rom_p, disable_extra_mem=False)
    try:
        cur_arr = wait_for_mainsel(hwnd)
        time.sleep(0.8)
        for _ in range(5):
            if is_mainsel(cur_arr) and selected_row(cur_arr)[0] == 3:
                break
            rf.tap(nav_key, 0.22, 0.55)
            cur_arr = fast_grab(hwnd)
        snap(hwnd, "08_hover_load", shots)
        rf.tap("A", 0.22, 1.5)
        snap(hwnd, "09_load_screen", shots)
        rf.tap("A", 0.22, 1.5)
        snap(hwnd, "10_after_load_A", shots)
    finally:
        p.terminate()
        try: p.wait(timeout=5)
        except subprocess.TimeoutExpired: p.kill()

    print("=== [3] Natural SINGLE PLAY -> StageName Cheat Switch (Ep1M1 -> Ep1M2) -> 3D Ep1M2 ===", flush=True)
    p, hwnd = rf.launch_unmodified(rom_p, disable_extra_mem=False)
    try:
        wait_for_mainsel(hwnd)
        time.sleep(0.8)
        # Row 0 is SINGLE PLAY
        rf.tap("A", 0.22, 1.5)
        # Wait past Demo 00 until StageName MARSH appears!
        wait_for_stagename(hwnd, max_s=18.0)
        snap(hwnd, "11_stagename_marsh", shots)
        # Apply official JP Stage-Select cheat (0x8022EB7C)
        for b in ("CU", "CR", "CD", "CL", "R", "L", "Z", "CU", "CR", "CD", "CL"):
            rf.tap(b, 0.14, 0.18)
        time.sleep(0.5)
        # Test DPad Down / Analog Down to switch stage
        rf.tap("DD", 0.22, 0.8)
        snap(hwnd, "12_after_cheat_dd", shots)
        rf.tap("SY_D", 0.25, 0.8)
        snap(hwnd, "12b_after_cheat_syd", shots)
        rf.tap("A", 0.22, 2.8)
        snap(hwnd, "13_after_enter_3d", shots)
        rf.tap("START", 0.22, 1.0)
        snap(hwnd, "14_ep1m2_pause", shots)
    finally:
        p.terminate()
        try: p.wait(timeout=5)
        except subprocess.TimeoutExpired: p.kill()

    print("=== [4] 4MB No-Expansion-Pak Mode -> Live 3D Ep1M1 -> Pause Menu ===", flush=True)
    p, hwnd = rf.launch_unmodified(rom_p, disable_extra_mem=True)
    try:
        wait_for_mainsel(hwnd)
        time.sleep(0.8)
        rf.tap("A", 0.22, 1.2)
        wait_for_stagename(hwnd, max_s=18.0)
        snap(hwnd, "15_4mb_stagename", shots)
        rf.tap("A", 0.22, 3.0)
        snap(hwnd, "16_4mb_3d_ep1m1", shots)
        rf.tap("START", 0.22, 1.0)
        snap(hwnd, "17_4mb_pause", shots)
    finally:
        p.terminate()
        try: p.wait(timeout=5)
        except subprocess.TimeoutExpired: p.kill()

    # Build overview sheet
    cols, tw, th = 5, 320, 240
    rows = (len(shots) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw, rows * th), (12, 12, 16))
    for i, x in enumerate(shots):
        im = Image.open(OUT / x["file"]).convert("RGB").resize((tw, th), Image.Resampling.BILINEAR)
        dr = ImageDraw.Draw(im)
        dr.rectangle([0, 0, 220, 18], fill=(0, 0, 0))
        dr.text((4, 2), x["tag"][:26], fill=(255, 225, 120))
        sheet.paste(im, ((i % cols) * tw, (i // cols) * th))
    sheet.save(QA_DIR / "v34_final_natural_sheet.png")
    (QA_DIR / "v34_final_natural_results.json").write_text(json.dumps({"nav_key": nav_key, "mpks": mpks, "shots": shots}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[DONE] nav_key={nav_key} mpks={mpks}")


if __name__ == "__main__":
    main()
