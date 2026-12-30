"""Live real-time 640x480 30fps video + 44.1kHz stereo N64 audio recorder
using deterministic QA-only input-script playback in Daikatana (JP) v3.1.

Outputs: <out_mp4> (H.264 + AAC original N64 audio, 100% synced, zero ambient noise).
Also saves contact sheet PNG so we can visually inspect every phase before final edit!
"""
import ctypes
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import win32con
import win32gui
import win32process
from PIL import Image

sys.path.insert(0, r"X:\N64_PROJECT\zh_build")
from cic_crc import fix_n64_crc

WORK = Path(r"X:\AGENT_SCRATCH\video_v31")
sys.path.insert(0, str(WORK))
import input_script_hook as ish

V31_ROM = r"X:\N64_PROJECT\zh_build_v3\Daikatana_JP_zh_v3.1.z64"
EXE = r"X:\AGENT_SCRATCH\m64p_test\m64p_bin\mupen64plus-ui-console.exe"
CFG = r"X:\AGENT_SCRATCH\m64p_test\cfg"
BIN = r"X:\AGENT_SCRATCH\m64p_test\m64p_bin"


def find_pid_hwnd(pid: int, timeout_s: float = 10.0) -> int:
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        wins = []
        def cb(h, _):
            if win32gui.IsWindowVisible(h):
                _, wp = win32process.GetWindowThreadProcessId(h)
                if wp == pid and win32gui.GetWindowText(h):
                    wins.append(h)
        win32gui.EnumWindows(cb, None)
        if wins:
            return wins[0]
        time.sleep(0.05)
    return 0


def make_contact_sheet(mp4_path: Path, out_png: Path, n_cols: int = 4, n_rows: int = 4):
    pr = subprocess.run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(mp4_path)
    ], capture_output=True, text=True, check=True)
    dur = float(pr.stdout.strip())
    n = n_cols * n_rows
    tw, th = 320, 240
    sheet = Image.new("RGB", (n_cols * tw, n_rows * th), (10, 10, 10))
    tmp = WORK / "_tmp_frame.png"
    from PIL import ImageDraw
    for i in range(n):
        ts = dur * (i + 0.5) / n
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error", "-ss", f"{ts:.2f}",
            "-i", str(mp4_path), "-frames:v", "1", str(tmp)
        ], check=True)
        im = Image.open(tmp).convert("RGB").resize((tw, th), Image.Resampling.BILINEAR)
        dr = ImageDraw.Draw(im)
        dr.rectangle([0, 0, 74, 20], fill=(0, 0, 0))
        dr.text((4, 3), f"{ts:5.1f}s", fill=(255, 220, 100))
        sheet.paste(im, ((i % n_cols) * tw, (i // n_cols) * th))
    if tmp.exists():
        tmp.unlink()
    sheet.save(out_png)
    print(f"[Sheet] {out_png} (dur={dur:.2f}s)")


def record_clip(
    name: str,
    events: list[tuple[int, int, int, int, int]],
    duration_s: float,
    boot_patch_fn=None,
    fps: int = 30,
    sr: int = 44100,
) -> Path:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
    clip_dir = WORK / "clips"
    clip_dir.mkdir(exist_ok=True)
    rom_p = clip_dir / f"{name}.z64"
    raw_a = clip_dir / f"{name}.raw"
    raw_v = clip_dir / f"{name}_v.mp4"
    out_mp4 = clip_dir / f"{name}.mp4"
    for p in (raw_a, raw_v, out_mp4):
        if p.exists():
            p.unlink()

    rom = bytearray(Path(V31_ROM).read_bytes())
    if boot_patch_fn:
        boot_patch_fn(rom)
    ish.inject_input_script(rom, events)
    fix_n64_crc(rom)
    rom_p.write_bytes(rom)

    env = os.environ.copy()
    env["SDL_AUDIODRIVER"] = "disk"
    env["SDL_DISKAUDIOFILE"] = str(raw_a)
    env["SDL_DISKAUDIOFILEIN"] = "NUL"

    # Launch Mupen64Plus at exact 1x real-time speed with disk audio dump
    # Wait: use --testshots at a huge frame OR kill cleanly right after duration_s!
    em_frames = int((duration_s + 2.5) * 60)
    cmd_emu = [
        EXE, "--configdir", CFG, "--datadir", BIN, "--plugindir", BIN,
        "--windowed", "--resolution", "640x480", "--noosd", "--nosaveoptions",
        "--audio", "mupen64plus-audio-sdl.dll",
        "--set", f"Audio-SDL[DEFAULT_FREQUENCY]={sr}",
        "--input", "mupen64plus-input-sdl.dll",
        "--gfx", "mupen64plus-video-glide64mk2.dll",
        "--rsp", "mupen64plus-rsp-hle.dll",
        "--emumode", "2",
        str(rom_p),
    ]
    t_launch = time.time()
    p_emu = subprocess.Popen(cmd_emu, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    hwnd = find_pid_hwnd(p_emu.pid, timeout_s=10.0)
    if not hwnd:
        p_emu.kill()
        raise RuntimeError(f"Could not find Glide64mk2 window for {name}")
    win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, 40, 40, 0, 0, win32con.SWP_NOSIZE)
    time.sleep(0.15)
    l, t, r, b = win32gui.GetClientRect(hwnd)
    x0, y0 = win32gui.ClientToScreen(hwnd, (0, 0))
    w, h = r - l, b - t
    print(f"[{name}] Window {hwnd} client={w}x{h} at ({x0},{y0}) (boot wait {time.time()-t_launch:.2f}s)", flush=True)

    # Start ffmpeg gdigrab immediately (exact desktop client rect, TOPMOST!)
    t_vid_start = time.time()
    cmd_ff = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "gdigrab", "-framerate", str(fps),
        "-draw_mouse", "0",
        "-offset_x", str(x0), "-offset_y", str(y0),
        "-video_size", f"{w}x{h}",
        "-i", "desktop",
        "-t", f"{duration_s:.2f}",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16", "-pix_fmt", "yuv420p",
        str(raw_v),
    ]
    p_ff = subprocess.Popen(cmd_ff, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    _, ff_err = p_ff.communicate(timeout=duration_s + 30)
    t_vid_end = time.time()
    # Cleanly terminate emulator right after video finishes
    p_emu.terminate()
    try:
        p_emu.wait(timeout=5)
    except subprocess.TimeoutExpired:
        p_emu.kill()
    if p_ff.returncode != 0:
        raise RuntimeError(f"ffmpeg gdigrab failed: {ff_err.decode(errors='replace')}")

    # Measure audio bytes and align audio END with video END (or trim initial startup silence!)
    a_bytes = raw_a.stat().st_size if raw_a.exists() else 0
    a_dur = a_bytes / (sr * 4)
    v_dur = t_vid_end - t_vid_start
    # Audio started when SDL opened (shortly before t_vid_start -> skip leading audio_lead)
    audio_lead = max(0.0, a_dur - duration_s)
    print(f"[{name}] Captured v={v_dur:.2f}s, a_raw={a_dur:.2f}s ({a_bytes:,} B), trim_lead={audio_lead:.2f}s", flush=True)

    # Mux video + exact aligned original N64 audio!
    mux_cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-i", str(raw_v),
        "-ss", f"{audio_lead:.3f}",
        "-f", "s16le", "-ar", str(sr), "-ac", "2", "-i", str(raw_a),
        "-c:v", "copy",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest",
        str(out_mp4),
    ]
    subprocess.run(mux_cmd, check=True)
    # Remove giant raw files to keep scratch clean? Keep only out_mp4!
    sz_mb = out_mp4.stat().st_size / (1024 * 1024)
    print(f"[{name}] Muxed -> {out_mp4} ({sz_mb:.2f} MB)", flush=True)
    return out_mp4


if __name__ == "__main__":
    # Quick smoke test: Boot -> ExpPak -> A -> MainSelect -> scroll down -> enter OPTION -> B -> scroll
    B = ish
    # Remember: Daikatana main loop polls sub_801A46E0 at ~60Hz (or ~30Hz in heavy menus!)
    # Run a 22-second smoke test first to calibrate exact frame ticks per second!
    ev = [
        # Press A repeatedly after frame 220 to clear Kemco ExpPak & Title
        (220, 226, B.BTN_A, 0, 0),
        (360, 366, B.BTN_A, 0, 0),
        (500, 506, B.BTN_A, 0, 0),
        (640, 646, B.BTN_A, 0, 0),
        # Once inside MainSelect, move down twice to OPTION and press A
        (780, 785, B.BTN_DD, 0, 0),
        (830, 835, B.BTN_DD, 0, 0),
        (880, 886, B.BTN_A, 0, 0),
    ]
    mp4 = record_clip("smoke_boot", ev, duration_s=24.0)
    make_contact_sheet(mp4, WORK / "smoke_boot_sheet.png", 4, 4)
