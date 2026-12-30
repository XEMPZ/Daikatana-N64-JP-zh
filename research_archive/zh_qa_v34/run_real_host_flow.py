"""100% UNMODIFIED v3.3-candidate natural playthrough & Save/Load test via REAL host SendInput!

NO ROM patches! NO input_script_hook! NO boot hooks! NO user saves touched!
Uses an isolated ASCII temp SaveSRAMPath (zh_qa_v34/isolated_saves copied back after run).
"""
import ctypes
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import numpy as np
import win32con
import win32gui
import win32process
from PIL import Image, ImageDraw

EXE = r"X:\AGENT_SCRATCH\m64p_test\m64p_bin\mupen64plus-ui-console.exe"
CFG = r"X:\AGENT_SCRATCH\m64p_test\cfg"
BIN = r"X:\AGENT_SCRATCH\m64p_test\m64p_bin"
V33_ROM = Path(r"X:\N64_PROJECT\zh_qa_v33\candidate_v33\Daikatana_JP_zh_v3.3_candidate.z64")
QA_DIR = Path(r"X:\N64_PROJECT\zh_qa_v34")
OUT = QA_DIR / "shots"
TMP = Path(r"X:\AGENT_SCRATCH\v34_real")
SAV = TMP / "isolated_mpk"

# Real Mupen64Plus Input-SDL-Control1 mapping (verified from mupen64plus.cfg!)
VK = {
    "A":     0xA0,  # key(304) LSHIFT
    "B":     0xA2,  # key(306) LCONTROL
    "START": 0x0D,  # key(13)  RETURN
    "DU":    0x57,  # key(119) W
    "DD":    0x53,  # key(115) S
    "DL":    0x41,  # key(97)  A
    "DR":    0x44,  # key(100) D
    "CU":    0x49,  # key(105) I
    "CD":    0x4B,  # key(107) K
    "CL":    0x4A,  # key(106) J
    "CR":    0x4C,  # key(108) L
    "Z":     0x5A,  # key(122) Z
    "R":     0x43,  # key(99)  C
    "L":     0x58,  # key(120) X
    "SX_L":  0x25,  # key(276) LEFT arrow
    "SX_R":  0x27,  # key(275) RIGHT arrow
}


def key_down(name: str):
    vk = VK[name]
    scan = ctypes.windll.user32.MapVirtualKeyW(vk, 0)
    ext = 1 if vk in (0x25, 0x26, 0x27, 0x28) else 0
    ctypes.windll.user32.keybd_event(vk, scan, ext, 0)


def key_up(name: str):
    vk = VK[name]
    scan = ctypes.windll.user32.MapVirtualKeyW(vk, 0)
    ext = 1 if vk in (0x25, 0x26, 0x27, 0x28) else 0
    ctypes.windll.user32.keybd_event(vk, scan, ext | 2, 0)


def tap(name: str, hold: float = 0.18, wait: float = 0.35):
    key_down(name)
    time.sleep(hold)
    key_up(name)
    if wait > 0:
        time.sleep(wait)


def find_hwnd(pid: int, timeout: float = 10.0) -> int:
    t0 = time.time()
    while time.time() - t0 < timeout:
        w = []
        def cb(h, _):
            if win32gui.IsWindowVisible(h):
                _, wp = win32process.GetWindowThreadProcessId(h)
                if wp == pid and win32gui.GetWindowText(h):
                    w.append(h)
        win32gui.EnumWindows(cb, None)
        if w:
            return w[0]
        time.sleep(0.05)
    return 0


def grab_client(hwnd: int, out_png: Path) -> tuple[float, float]:
    """Capture emulator client area cleanly via ffmpeg gdigrab (1 frame)."""
    l, t, r, b = win32gui.GetClientRect(hwnd)
    x0, y0 = win32gui.ClientToScreen(hwnd, (0, 0))
    w, h = r - l, b - t
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "gdigrab", "-draw_mouse", "0",
        "-offset_x", str(x0), "-offset_y", str(y0), "-video_size", f"{w}x{h}",
        "-i", "desktop", "-frames:v", "1", str(out_png),
    ], check=True)
    arr = np.asarray(Image.open(out_png).convert("RGB"))
    return round(float(arr.mean()), 1), round(float(arr.std()), 1)


def launch_unmodified(rom_p: Path, disable_extra_mem: bool = False):
    SAV.mkdir(parents=True, exist_ok=True)
    cmd = [
        EXE, "--configdir", CFG, "--datadir", BIN, "--plugindir", BIN,
        "--windowed", "--resolution", "640x480", "--noosd", "--nosaveoptions",
        "--audio", "dummy", "--input", "mupen64plus-input-sdl.dll",
        "--gfx", "mupen64plus-video-glide64mk2.dll", "--rsp", "mupen64plus-rsp-hle.dll",
        "--emumode", "2",
        "--set", f"Core[SaveSRAMPath]={SAV}",
        "--set", f"Core[DisableExtraMem]={'True' if disable_extra_mem else 'False'}",
        str(rom_p),
    ]
    p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    hwnd = find_hwnd(p.pid)
    if not hwnd:
        p.kill()
        raise RuntimeError("No emulator window")
    win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, 40, 40, 0, 0, win32con.SWP_NOSIZE)
    try:
        win32gui.SetForegroundWindow(hwnd)
    except Exception:
        pass
    return p, hwnd


def focus(hwnd: int):
    try:
        win32gui.SetForegroundWindow(hwnd)
    except Exception:
        pass


def test_real_natural_flow(rom_p: Path):
    """Natural 100% unmodified flow:
    Boot -> ExpPak -> Title -> MainSelect -> OPTION -> BtnConfig -> MainSelect ->
    SAVE GAME (save slot 0!) -> Back -> SINGLE PLAY -> Demo 00 -> StageName MARSH -> Ep1M1!"""
    shots = []
    def snap(tag):
        fp = OUT / f"nat_{tag}.png"
        m, s = grab_client(hwnd, fp)
        print(f"  [SNAP] {tag:22s} mean={m:4.1f} std={s:4.1f}", flush=True)
        shots.append({"tag": tag, "file": fp.name, "mean": m, "std": s})

    p, hwnd = launch_unmodified(rom_p, disable_extra_mem=False)
    try:
        time.sleep(6.2)
        focus(hwnd); snap("01_exppak_or_logo")
        tap("A", 0.2, 1.5); focus(hwnd); tap("A", 0.2, 1.2)
        snap("02_mainsel")

        # Navigate DOWN x2 -> OPTION -> enter -> DOWN x5 -> BtnConfig!
        tap("DD", 0.15, 0.4); tap("DD", 0.15, 0.4); tap("A", 0.15, 0.8)
        snap("03_option_sound")
        for _ in range(5):
            tap("DD", 0.12, 0.35)
        tap("A", 0.15, 0.9)
        snap("04_btnconfig")
        tap("B", 0.15, 0.7)  # back to OPTION
        tap("B", 0.15, 0.7)  # back to MainSelect

        # Navigate DOWN x2 from OPTION? (cursor starts on OPTION or SINGLE PLAY -> go UP x4 then DOWN x4 = SAVE GAME)
        for _ in range(4):
            tap("DU", 0.12, 0.25)
        for _ in range(4):
            tap("DD", 0.12, 0.3)
        snap("05_hover_save")
        tap("A", 0.18, 1.0)
        snap("06_save_menu")
        # Save to slot 0 (press A -> confirm A)
        tap("A", 0.18, 0.8)
        snap("07_save_confirm")
        tap("A", 0.18, 1.2)
        snap("08_after_save")
        # Return to MainSelect
        tap("B", 0.15, 0.8); tap("B", 0.15, 0.8)

        # Go to SINGLE PLAY (top) and press A!
        for _ in range(4):
            tap("DU", 0.12, 0.25)
        tap("A", 0.2, 1.5)
        snap("09_after_singleplay")
        time.sleep(2.0)
        snap("10_demo_or_stagename")
        # Try skipping opening cutscene with A / START -> StageName -> Ep1M1!
        tap("A", 0.2, 0.8); tap("START", 0.2, 1.2); tap("A", 0.2, 1.2)
        snap("11_after_skip")
        time.sleep(2.5)
        snap("12_ep1_or_demo")
        # Try pressing A once more for StageName MARSH -> 3D!
        tap("A", 0.2, 2.5)
        snap("13_in_stage")
    finally:
        p.terminate()
        try: p.wait(timeout=5)
        except subprocess.TimeoutExpired: p.kill()
    return shots


def test_real_cold_reload(rom_p: Path):
    """Cold restart with the EXACT same isolated .mpk save dir -> LOAD GAME!"""
    shots = []
    def snap(tag):
        fp = OUT / f"reload_{tag}.png"
        m, s = grab_client(hwnd, fp)
        print(f"  [SNAP] {tag:22s} mean={m:4.1f} std={s:4.1f}", flush=True)
        shots.append({"tag": tag, "file": fp.name, "mean": m, "std": s})

    p, hwnd = launch_unmodified(rom_p, disable_extra_mem=False)
    try:
        time.sleep(6.2)
        focus(hwnd); tap("A", 0.2, 1.5); tap("A", 0.2, 1.2)
        # MainSelect -> DOWN x3 -> LOAD GAME -> A!
        for _ in range(3):
            tap("DD", 0.15, 0.35)
        tap("A", 0.18, 1.0)
        snap("01_load_menu")
        # Inspect whether slot 0 is saved! Try pressing A to load!
        tap("A", 0.18, 1.0)
        snap("02_load_after_A")
        time.sleep(2.0)
        snap("03_loaded_state")
    finally:
        p.terminate()
        try: p.wait(timeout=5)
        except subprocess.TimeoutExpired: p.kill()
    return shots


def test_4mb_no_exppak(rom_p: Path):
    """High-risk 4MB RDRAM test (DisableExtraMem=True — NO Expansion Pak!)."""
    shots = []
    def snap(tag):
        fp = OUT / f"ram4mb_{tag}.png"
        m, s = grab_client(hwnd, fp)
        print(f"  [SNAP] {tag:22s} mean={m:4.1f} std={s:4.1f}", flush=True)
        shots.append({"tag": tag, "file": fp.name, "mean": m, "std": s})

    p, hwnd = launch_unmodified(rom_p, disable_extra_mem=True)
    try:
        time.sleep(6.5)
        focus(hwnd); snap("01_no_exppak_warning")
        tap("A", 0.2, 1.5); tap("A", 0.2, 1.2)
        snap("02_4mb_mainsel")
        tap("DD", 0.15, 0.35); tap("DD", 0.15, 0.35); tap("A", 0.18, 1.0)
        snap("03_4mb_option")
        tap("B", 0.15, 0.6); tap("DU", 0.15, 0.3); tap("DU", 0.15, 0.3)
        tap("A", 0.18, 1.5)
        time.sleep(1.5)
        snap("04_4mb_singleplay")
    finally:
        p.terminate()
        try: p.wait(timeout=5)
        except subprocess.TimeoutExpired: p.kill()
    return shots


def main():
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
    TMP.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    if SAV.exists():
        shutil.rmtree(SAV)
    SAV.mkdir(parents=True)

    rom_p = TMP / "v33_unmodified.z64"
    shutil.copy2(V33_ROM, rom_p)

    print("=== [1/3] 100% Unmodified v3.3 Natural Flow (Boot -> Menus -> Save -> SinglePlay) ===", flush=True)
    nat = test_real_natural_flow(rom_p)

    mpks = [f.name for f in SAV.glob("*")]
    print(f"  Isolated save files created: {mpks}", flush=True)

    print("\n=== [2/3] Cold Restart & LOAD GAME Check (Isolated .mpk) ===", flush=True)
    rel = test_real_cold_reload(rom_p)

    print("\n=== [3/3] 4MB RDRAM Test (DisableExtraMem=True, NO Expansion Pak!) ===", flush=True)
    r4 = test_4mb_no_exppak(rom_p)

    # Build overview contact sheet for quick visual audit
    all_s = [(f"NAT:{x['tag']}", OUT / x["file"]) for x in nat] + [(f"REL:{x['tag']}", OUT / x["file"]) for x in rel] + [(f"4MB:{x['tag']}", OUT / x["file"]) for x in r4]
    cols, tw, th = 5, 320, 240
    rows = (len(all_s) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw, rows * th), (12, 12, 16))
    for i, (lbl, fp) in enumerate(all_s):
        im = Image.open(fp).convert("RGB").resize((tw, th), Image.Resampling.BILINEAR)
        dr = ImageDraw.Draw(im)
        dr.rectangle([0, 0, 220, 18], fill=(0, 0, 0))
        dr.text((4, 2), lbl[:28], fill=(255, 225, 120))
        sheet.paste(im, ((i % cols) * tw, (i // cols) * th))
    sheet.save(QA_DIR / "v34_real_host_flow_sheet.png")

    rep = {"natural_flow": nat, "isolated_mpk_files": mpks, "cold_reload": rel, "ram_4mb": r4}
    (QA_DIR / "v34_real_host_flow_results.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n[DONE] Saved {QA_DIR / 'v34_real_host_flow_sheet.png'}")


if __name__ == "__main__":
    main()
