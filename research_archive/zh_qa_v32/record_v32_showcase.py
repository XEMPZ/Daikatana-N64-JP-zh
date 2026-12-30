"""Record REAL dynamic 640x480 30fps + 44.1kHz ORIGINAL N64 audio showcase video for Daikatana JP v3.2 candidate.

- ZERO synthetic/added music — 100% original local N64 game audio only!
- ZERO static collages — 100% real-time emulator capture of live menus, 3D FPS gameplay, Pause Menu,
  in-game Option, StageName Ep4M6 fix, and story cutscenes!
- Honestly labels any clip where the built-in All-Weapons cheat effect is enabled.
"""
import ctypes
import os
import subprocess
import sys
import time
from pathlib import Path

import win32con
import win32gui
import win32process
from PIL import Image, ImageDraw

sys.path.insert(0, r"X:\N64_PROJECT\zh_qa_v32")
sys.path.insert(0, r"X:\N64_PROJECT\zh_build")
import input_script_hook as ish
from cic_crc import fix_n64_crc

V32_ROM = Path(r"X:\N64_PROJECT\zh_qa_v32\candidate_v32\Daikatana_JP_zh_v3.2_candidate.z64")
QA_DIR = Path(r"X:\N64_PROJECT\zh_qa_v32")
CLIPS_OUT = QA_DIR / "clips"
WORK = Path(r"X:\AGENT_SCRATCH\video_v32")
EXE = r"X:\AGENT_SCRATCH\m64p_test\m64p_bin\mupen64plus-ui-console.exe"
CFG = r"X:\AGENT_SCRATCH\m64p_test\cfg"
BIN = r"X:\AGENT_SCRATCH\m64p_test\m64p_bin"

B = ish


def _install_boot_with_loader(rom: bytearray, stub_body: list[int]):
    """Copy player (0xFF8E00..0xFF8EFF) + stub_body (0xFF8F00..0xFF8FFF) -> 0x807FF000..0x807FF1FF and run stub!"""
    assert len(stub_body) * 4 <= 0x100, f"stub_body too big: {len(stub_body)*4}"
    for i, w in enumerate(stub_body):
        struct.pack_into(">I", rom, 0x00FF8F00 + i * 4, w)
    boot = [
        0x3C08B0FF, 0x35088E00,
        0x3C098080, 0x2529F000,
        0x240A0080,             # 128 words = 512 B
        0x8D0B0000, 0x25080004, 0xAD2B0000, 0x254AFFFF, 0x1540FFFB, 0x25290004,
        0x3C048080, 0x2484F000, 0x24050200,
        0x0C000000 | ((0x8018BB80 >> 2) & 0x03FFFFFF), 0x00000000,
        0x3C048080, 0x2484F000, 0x24050200,
        0x0C000000 | ((0x8018BC30 >> 2) & 0x03FFFFFF), 0x00000000,
        0x08000000 | ((0x807FF100 >> 2) & 0x03FFFFFF), 0x00000000,
    ]
    o = 0x801ABFD8 - 0x80184000
    assert len(boot) * 4 <= (0x801AC060 - 0x801ABFD8)
    for i, w in enumerate(boot):
        struct.pack_into(">I", rom, o + i * 4, w)


import struct


def boot_mainsel(rom: bytearray):
    _install_boot_with_loader(rom, [
        0x08000000 | ((0x801AC060 >> 2) & 0x03FFFFFF), 0x00000000,
    ])


def boot_stagename(ep: int, ms: int):
    def fn(rom: bytearray):
        _install_boot_with_loader(rom, [
            0x3C01801F,
            0x24020000 | (ep & 0xFFFF), 0xA422D314,
            0x24020000 | (ms & 0xFFFF), 0xA422D312,
            0x3C02801B,
            0x0C000000 | ((0x801A7DC0 >> 2) & 0x03FFFFFF), 0x244433D8,
            0x0C000000 | ((0x8022DD80 >> 2) & 0x03FFFFFF), 0x00000000,
            0x08000000 | ((0x807FF124 >> 2) & 0x03FFFFFF), 0x00000000,
        ])
    return fn


def boot_game(ep: int, ms: int, all_weapons: bool = True):
    def fn(rom: bytearray):
        body = [
            0x3C01801F,
            0x24020000 | (ep & 0xFFFF), 0xA422D314,
            0x24020000 | (ms & 0xFFFF), 0xA422D312,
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
        body += [
            0x3C02801B,
            0x0C000000 | ((0x801A7DC0 >> 2) & 0x03FFFFFF), 0x24443418,
            0x0C000000 | ((0x801AC990 >> 2) & 0x03FFFFFF), 0x00000000,
            0x0C000000 | ((0x8022E758 >> 2) & 0x03FFFFFF), 0x00000000,
            0x08000000 | ((0x807FF100 >> 2) & 0x03FFFFFF), 0x00000000,
        ]
        _install_boot_with_loader(rom, body)
    return fn


def boot_demo(demo_id: int):
    def fn(rom: bytearray):
        _install_boot_with_loader(rom, [
            0x3C01801F,
            0x24020000 | (demo_id & 0xFFFF), 0xA422D310,
            0x3C02801B,
            0x0C000000 | ((0x801A7DC0 >> 2) & 0x03FFFFFF), 0x244433F8,
            0x0C000000 | ((0x8022EF24 >> 2) & 0x03FFFFFF), 0x00000000,
            0x08000000 | ((0x807FF120 >> 2) & 0x03FFFFFF), 0x00000000,
        ])
    return fn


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


def record_clip(name: str, events: list, duration_s: float, boot_fn, fps: int = 30, sr: int = 44100) -> Path:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
    WORK.mkdir(parents=True, exist_ok=True)
    CLIPS_OUT.mkdir(parents=True, exist_ok=True)

    rom_p = WORK / f"{name}.z64"
    raw_a = WORK / f"{name}.raw"
    raw_v = WORK / f"{name}_v.mp4"
    out_mp4 = CLIPS_OUT / f"{name}.mp4"
    for p in (raw_a, raw_v, out_mp4):
        if p.exists():
            p.unlink()

    rom = bytearray(V32_ROM.read_bytes())
    ish.inject_input_script(rom, events)
    boot_fn(rom)
    fix_n64_crc(rom)
    rom_p.write_bytes(rom)

    env = os.environ.copy()
    env["SDL_AUDIODRIVER"] = "disk"
    env["SDL_DISKAUDIOFILE"] = str(raw_a)
    env["SDL_DISKAUDIOFILEIN"] = "NUL"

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
    p_emu = subprocess.Popen(cmd_emu, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    hwnd = find_pid_hwnd(p_emu.pid, timeout_s=10.0)
    if not hwnd:
        p_emu.kill()
        raise RuntimeError(f"No emulator window for {name}")
    win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, 40, 40, 0, 0, win32con.SWP_NOSIZE)
    time.sleep(0.25)
    l, t, r, b = win32gui.GetClientRect(hwnd)
    x0, y0 = win32gui.ClientToScreen(hwnd, (0, 0))
    w, h = r - l, b - t
    print(f"[REC] {name} {w}x{h} dur={duration_s:.1f}s", flush=True)

    cmd_ff = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "gdigrab", "-framerate", str(fps), "-draw_mouse", "0",
        "-offset_x", str(x0), "-offset_y", str(y0), "-video_size", f"{w}x{h}",
        "-i", "desktop", "-t", f"{duration_s:.2f}",
        "-c:v", "libx264", "-preset", "fast", "-crf", "17", "-pix_fmt", "yuv420p",
        str(raw_v),
    ]
    p_ff = subprocess.Popen(cmd_ff, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    _, ff_err = p_ff.communicate(timeout=duration_s + 30)
    p_emu.terminate()
    try:
        p_emu.wait(timeout=5)
    except subprocess.TimeoutExpired:
        p_emu.kill()
    if p_ff.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {ff_err.decode(errors='replace')}")

    a_bytes = raw_a.stat().st_size if raw_a.exists() else 0
    a_dur = a_bytes / (sr * 4)
    lead = max(0.0, a_dur - duration_s)
    # Trim first 0.6s to skip Glide64mk2 boot OSD text line
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error",
        "-ss", "0.60", "-i", str(raw_v),
        "-ss", f"{lead + 0.60:.3f}", "-f", "s16le", "-ar", str(sr), "-ac", "2", "-i", str(raw_a),
        "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest", str(out_mp4),
    ], check=True)
    # Cleanup huge raw files
    for p in (raw_a, raw_v):
        if p.exists():
            p.unlink()
    mb = out_mp4.stat().st_size / (1024 * 1024)
    print(f"[OK ] {name} -> {out_mp4.name} ({mb:.2f} MB, audio_raw={a_dur:.1f}s)", flush=True)
    return out_mp4


def make_sheet(mp4: Path, out_png: Path, cols: int = 4, rows: int = 3):
    pr = subprocess.run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(mp4)
    ], capture_output=True, text=True, check=True)
    dur = float(pr.stdout.strip())
    tw, th = 320, 240
    sheet = Image.new("RGB", (cols * tw, rows * th), (12, 12, 14))
    tmp = WORK / "_f.png"
    for i in range(cols * rows):
        ts = dur * (i + 0.5) / (cols * rows)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{ts:.2f}", "-i", str(mp4), "-frames:v", "1", str(tmp)], check=True)
        im = Image.open(tmp).convert("RGB").resize((tw, th), Image.Resampling.BILINEAR)
        dr = ImageDraw.Draw(im)
        dr.rectangle([0, 0, 72, 20], fill=(0, 0, 0))
        dr.text((4, 3), f"{ts:5.1f}s", fill=(255, 220, 100))
        sheet.paste(im, ((i % cols) * tw, (i // cols) * th))
    if tmp.exists():
        tmp.unlink()
    sheet.save(out_png)
    print(f"[SHT] {out_png.name} (dur={dur:.1f}s)", flush=True)


def run_all():
    recorded = []

    # 1. Live Menus & Localized 312x312 Controller Diagram (~28s)
    ev_menu = [
        (60,  64,  B.BTN_DD, 0, 0),   # MULTI PLAY
        (135, 139, B.BTN_DD, 0, 0),   # OPTION
        (180, 184, B.BTN_A,  0, 0),   # enter OPTION
        (235, 239, B.BTN_DD, 0, 0),   # BGM
        (275, 279, B.BTN_DD, 0, 0),   # SE
        (315, 319, B.BTN_DD, 0, 0),   # 3D STICK TYPE
        (380, 384, B.BTN_DD, 0, 0),   # SENSITIVITY
        (420, 424, B.BTN_DD, 0, 0),   # BUTTON CONFIG
        (465, 469, B.BTN_A,  0, 0),   # enter BUTTON CONFIG!
        (630, 634, B.BTN_B,  0, 0),   # back
        (675, 679, B.BTN_DD, 0, 0),   # AUTO WPN
        (725, 729, B.BTN_DD, 0, 0),   # CURSOR
        (775, 779, B.BTN_DD, 0, 0),   # STATUS BAR
        (825, 829, B.BTN_DD, 0, 0),   # VIDEO
        (875, 879, B.BTN_DD, 0, 0),   # BRIGHTNESS (3D Hiro!)
    ]
    c1 = record_clip("01_v32_menus_btnconfig", ev_menu, 26.0, boot_mainsel)
    make_sheet(c1, QA_DIR / "sheet_01_menus.png", 4, 3)
    recorded.append(c1)

    # 2. Live Ep1M1 3D Gameplay (All-Weapons cheat enabled) + FIXED Pause Menu + FIXED In-Game Option (~26s)
    ev_ep1 = [
        (60,  110, B.BTN_CU, 0, 0),     # walk forward in rain
        (80,  86,  B.BTN_DR, 0, 0),     # switch weapon
        (115, 130, B.BTN_Z,  0, 0),     # fire!
        (140, 195, B.BTN_CU, 55, 0),    # turn right + advance
        (165, 178, B.BTN_R,  0, 0),     # jump
        (205, 250, B.BTN_CU, -65, 0),   # turn left
        (225, 238, B.BTN_Z,  0, 0),     # fire
        (270, 278, B.BTN_START, 0, 0),  # OPEN FIXED PAUSE MENU!
        (340, 346, B.BTN_DD, 0, 0),     # -> OPTION
        (385, 391, B.BTN_A,  0, 0),     # ENTER FIXED IN-GAME OPTION!
        (450, 456, B.BTN_DD, 0, 0),     # BGM
        (490, 496, B.BTN_DD, 0, 0),     # SE
        (530, 536, B.BTN_DD, 0, 0),     # 3D STICK TYPE (-> 反自由!)
        (620, 626, B.BTN_B,  0, 0),     # back to Pause
        (670, 678, B.BTN_START, 0, 0),  # resume 3D!
        (700, 760, B.BTN_CU, 30, 0),
        (720, 735, B.BTN_Z,  0, 0),
    ]
    c2 = record_clip("02_v32_ep1_3d_pause_opt", ev_ep1, 25.0, boot_game(0, 0, all_weapons=True))
    make_sheet(c2, QA_DIR / "sheet_02_ep1_pause.png", 4, 3)
    recorded.append(c2)

    # 3. Live Ep2M3 Acropolis 3D combat (All-Weapons cheat) (~12s)
    ev_fps = [
        (40,  110, B.BTN_CU, 0, 0),
        (55,  61,  B.BTN_DR, 0, 0),
        (75,  90,  B.BTN_Z,  0, 0),
        (115, 175, B.BTN_CU, 45, 0),
        (135, 148, B.BTN_Z,  0, 0),
        (185, 240, B.BTN_CR, -45, 0),
        (205, 218, B.BTN_R,  0, 0),
        (250, 310, B.BTN_CU, 0, 0),
        (270, 285, B.BTN_Z,  0, 0),
    ]
    c3 = record_clip("03_v32_ep2_acropolis_3d", ev_fps, 12.0, boot_game(1, 2, all_weapons=True))
    recorded.append(c3)

    # 4. Live Ep3M1 Plague Village 3D combat (~12s)
    c4 = record_clip("04_v32_ep3_village_3d", ev_fps, 12.0, boot_game(2, 0, all_weapons=True))
    recorded.append(c4)

    # 5. Live Ep4M6 StageName FIXED (MISSION 6 -> 第6關 核反應堆大廳) (~6s)
    c5 = record_clip("05_v32_ep4m6_stagename_fixed", [], 6.0, boot_stagename(3, 5))
    recorded.append(c5)

    # 6. Live Ep4M6 Final Boss Arena 3D combat (~12s)
    c6 = record_clip("06_v32_ep4m6_final_boss_3d", ev_fps, 12.0, boot_game(3, 5, all_weapons=True))
    recorded.append(c6)

    # 7. Live Cutscenes w/ Original N64 Voice/SFX/Music + Traditional Chinese Subtitles!
    for idx, (did, dur, nm) in enumerate([
        (5,  14.0, "07_v32_demo05_ep1"),
        (16, 14.0, "08_v32_demo16_ep2"),
        (43, 16.0, "09_v32_demo43_ending"),
    ]):
        c = record_clip(nm, [], dur, boot_demo(did))
        recorded.append(c)

    # Concat cleanly with crisp 1280x720 upscale + honest minimal corner tag on cheat clips ONLY
    concat_txt = WORK / "concat.txt"
    norm_clips = []
    labels = {
        "01_v32_menus_btnconfig":        "v3.2 實機菜單 / 手柄圖",
        "02_v32_ep1_3d_pause_opt":       "v3.2 Ep1M1 3D + 暫停/設定 [全武器金手指]",
        "03_v32_ep2_acropolis_3d":       "v3.2 Ep2M3 雅典衛城 3D [全武器金手指]",
        "04_v32_ep3_village_3d":         "v3.2 Ep3M1 瘟疫村 3D [全武器金手指]",
        "05_v32_ep4m6_stagename_fixed":  "v3.2 Ep4M6 修復: 第6關 核反應堆大廳",
        "06_v32_ep4m6_final_boss_3d":    "v3.2 Ep4M6 最終戰 3D [全武器金手指]",
        "07_v32_demo05_ep1":             "v3.2 過場 Demo 05 [原聲]",
        "08_v32_demo16_ep2":             "v3.2 過場 Demo 16 [原聲]",
        "09_v32_demo43_ending":          "v3.2 結局過場 Demo 43 [原聲]",
    }
    font_esc = "C\\:/Windows/Fonts/msjhbd.ttc"
    for c in recorded:
        nc = WORK / f"norm_{c.stem}.mp4"
        lbl = labels.get(c.stem, c.stem).replace(":", "\\:")
        vf = (
            f"scale=1280:720:flags=lanczos,"
            f"drawtext=fontfile='{font_esc}':text='{lbl}':x=18:y=14:fontsize=20:"
            f"fontcolor=0xF5D98E:box=1:boxcolor=0x00000099:boxborderw=6"
        )
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error", "-i", str(c),
            "-vf", vf,
            "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-r", "30",
            "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
            str(nc),
        ], check=True)
        norm_clips.append(nc)

    concat_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in norm_clips), encoding="utf-8")
    final_mp4 = QA_DIR / "Daikatana_JP_zh_v3.2_live_showcase.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
        "-i", str(concat_txt), "-c", "copy", str(final_mp4),
    ], check=True)
    make_sheet(final_mp4, QA_DIR / "Daikatana_JP_zh_v3.2_live_showcase_sheet.png", 4, 4)
    mb = final_mp4.stat().st_size / (1024 * 1024)
    print(f"\n[DONE] FINAL LIVE VIDEO -> {final_mp4} ({mb:.2f} MB)")


if __name__ == "__main__":
    run_all()
