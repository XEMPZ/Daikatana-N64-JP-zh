"""Zero-focus-stealing, concurrency-safe 640x480 30fps + 44.1kHz ORIGINAL N64 audio recorder
for Daikatana (JP) v3.4-candidate!

HOW IT WORKS (100% immune to window overlapping / concurrent workers!):
  - Uses mupen64plus-input-script.dll (deterministic poll-indexed N64 controller, PLUGIN_MEMPAK=2).
  - Video: --testshots <even frames> captures lossless 640x480 PNGs directly from Glide64mk2 framebuffer
           at exact 30fps (step=2 VI frames).
  - Audio: SDL_AUDIODRIVER=disk captures pure, unmodified 44.1kHz stereo s16le PCM directly from
           mupen64plus-audio-sdl.dll (zero ambient noise, zero added/synthetic music).
  - Runs at 1x real-time speed (NO --nospeedlimit) so audio duration matches VI frames precisely!
  - Outputs strictly inside A_main_video/clips/ (ASCII scratch for Mupen64Plus).

License: MITNC-1.0
"""
from __future__ import annotations

import json
import os
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, r"X:\N64_PROJECT\zh_build")
from cic_crc import fix_n64_crc

V34_ROM = Path(r"X:\N64_PROJECT\zh_qa_v34\candidate_v34\Daikatana_JP_zh_v3.4_candidate.z64")
OUT_ROOT = Path(r"X:\N64_PROJECT\DOT_AGY_发布视频_20261229_1838\A_main_video")
CLIPS_DIR = OUT_ROOT / "clips"
SCRIPTS_DIR = OUT_ROOT / "scripts"
WORK = Path(r"X:\AGENT_SCRATCH\video_v34_A")

EXE = r"X:\AGENT_SCRATCH\m64p_test\m64p_bin\mupen64plus-ui-console.exe"
CFG = r"X:\AGENT_SCRATCH\m64p_test\cfg"
BIN = r"X:\AGENT_SCRATCH\m64p_test\m64p_bin"
DLL = r"X:\AGENT_SCRATCH\input_plugin\mupen64plus-input-script.dll"

FONT_PATH = r"C:\Windows\Fonts\msjhbd.ttc"


# --- Overlay boot helpers (ONLY for direct cutscene/late-stage jumps, NEVER for unmodified A01-A03!) ---
def _install_boot_stub(rom: bytearray, body: list[int]) -> None:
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


def make_demo_rom(base: bytes, demo_id: int) -> bytes:
    rom = bytearray(base)
    body = [
        0x3C01801F, 0x24020000 | (demo_id & 0xFFFF), 0xA422D310,
        0x3C02801B,
        0x0C000000 | ((0x801A7DC0 >> 2) & 0x03FFFFFF), 0x244433F8,
        0x0C000000 | ((0x8022EF24 >> 2) & 0x03FFFFFF), 0x00000000,
        0x08000000 | ((0x807FF120 >> 2) & 0x03FFFFFF), 0x00000000,
    ]
    _install_boot_stub(rom, body)
    fix_n64_crc(rom)
    return bytes(rom)


def make_game_rom(base: bytes, ep: int, ms: int, all_weapons: bool = True) -> bytes:
    rom = bytearray(base)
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
    _install_boot_stub(rom, body)
    fix_n64_crc(rom)
    return bytes(rom)


def make_stagename_rom(base: bytes, ep: int, ms: int) -> bytes:
    rom = bytearray(base)
    body = [
        0x3C01801F,
        0x24020000 | (ep & 0xFFFF), 0xA422D314,
        0x24020000 | (ms & 0xFFFF), 0xA422D312,
        0x3C02801B,
        0x0C000000 | ((0x801A7DC0 >> 2) & 0x03FFFFFF), 0x244433D8,
        0x0C000000 | ((0x8022DD80 >> 2) & 0x03FFFFFF), 0x00000000,
        0x08000000 | ((0x807FF124 >> 2) & 0x03FFFFFF), 0x00000000,
    ]
    _install_boot_stub(rom, body)
    fix_n64_crc(rom)
    return bytes(rom)


def render_caption_png(text: str, out_png: Path, width: int = 1280, height: int = 720) -> Path:
    """Crisp Pillow RGBA bottom-left / top-left badge so ffmpeg drawtext never clips CJK."""
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)
    font = ImageFont.truetype(FONT_PATH, 22)
    bbox = dr.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    pad_x, pad_y = 14, 7
    x0, y0 = 20, 16
    dr.rounded_rectangle([x0, y0, x0 + tw + pad_x * 2, y0 + th + pad_y * 2], radius=8, fill=(0, 0, 0, 175))
    dr.text((x0 + pad_x, y0 + pad_y - bbox[1]), text, font=font, fill=(246, 218, 138, 255))
    img.save(out_png)
    return out_png


def record_clip(
    name: str,
    rom_bytes: bytes,
    script_lines: list[str],
    start_f: int,
    end_f: int,
    *,
    caption: str,
    save_dir: Path | None = None,
    step: int = 2,
    sr: int = 44100,
) -> dict:
    """Capture exact VI range [start_f, end_f) at 60/step fps + synced original N64 audio."""
    WORK.mkdir(parents=True, exist_ok=True)
    CLIPS_DIR.mkdir(parents=True, exist_ok=True)
    SCRIPTS_DIR.mkdir(parents=True, exist_ok=True)

    cdir = WORK / name
    if cdir.exists():
        shutil.rmtree(cdir)
    cdir.mkdir(parents=True)
    ss_dir = cdir / "ss"
    ss_dir.mkdir()
    mpk_dir = save_dir if save_dir is not None else (cdir / "mpk")
    mpk_dir.mkdir(parents=True, exist_ok=True)

    rom_p = cdir / f"{name}.z64"
    rom_p.write_bytes(rom_bytes)
    inp_p = cdir / "input.txt"
    inp_txt = "\n".join(script_lines) + "\n"
    inp_p.write_text(inp_txt, encoding="ascii")
    (SCRIPTS_DIR / f"{name}.txt").write_text(inp_txt, encoding="ascii")
    log_p = cdir / "input.log"
    raw_a = cdir / "audio.raw"
    out_mp4 = CLIPS_DIR / f"{name}.mp4"
    cap_png = cdir / "caption.png"
    render_caption_png(caption, cap_png)

    frames = list(range(start_f, end_f, step))
    if len(frames) > 995:
        raise ValueError(f"{name}: requested {len(frames)} shots (>995 Mupen64Plus --testshots cap). Split clip or raise step.")
    fps = 60.0 / step
    shots_arg = ",".join(str(x) for x in frames)

    env = os.environ.copy()
    env["M64P_INPUT_SCRIPT"] = str(inp_p)
    env["M64P_INPUT_LOG"] = str(log_p)
    env["M64P_INPUT_PAK"] = "2"
    env["SDL_AUDIODRIVER"] = "disk"
    env["SDL_DISKAUDIOFILE"] = str(raw_a)
    env["SDL_DISKAUDIOFILEIN"] = "NUL"

    cmd = [
        EXE, "--configdir", CFG, "--datadir", BIN, "--plugindir", BIN,
        "--windowed", "--resolution", "640x480", "--noosd", "--nosaveoptions",
        "--audio", "mupen64plus-audio-sdl.dll",
        "--set", f"Audio-SDL[DEFAULT_FREQUENCY]={sr}",
        "--input", DLL,
        "--gfx", "mupen64plus-video-glide64mk2.dll",
        "--rsp", "mupen64plus-rsp-hle.dll",
        "--emumode", "2",
        "--sshotdir", str(ss_dir),
        "--testshots", shots_arg,
        "--set", f"Core[SaveSRAMPath]={mpk_dir}",
        str(rom_p),
    ]
    t0 = time.time()
    print(f"[REC] {name:30s} frames={start_f}..{end_f} ({len(frames)/fps:.1f}s @ {fps:.0f}fps) ...", flush=True)
    p = subprocess.run(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=int(end_f / 60.0 * 3.5) + 90)
    dt = time.time() - t0
    if p.returncode != 0:
        raise RuntimeError(f"{name} emulator exit rc={p.returncode}")

    pngs = sorted(ss_dir.glob("*.png"))
    if len(pngs) < 10:
        raise RuntimeError(f"{name} captured too few pngs: {len(pngs)}")

    # Rename sequentially for ffmpeg image2 (daikatana-000.png -> f_%05d.png)
    seq_dir = cdir / "seq"
    seq_dir.mkdir()
    for i, fp in enumerate(pngs):
        os.replace(fp, seq_dir / f"f_{i:05d}.png")

    # Audio alignment at 1x speed:
    # End of raw PCM corresponds to end_f / 60.0. Keep exact tail matching captured duration!
    a_bytes = raw_a.stat().st_size if raw_a.exists() else 0
    pcm = np.frombuffer(raw_a.read_bytes(), dtype=np.int16) if a_bytes else np.array([], dtype=np.int16)
    a_dur = a_bytes / (sr * 4)
    v_dur = len(pngs) / fps
    a_start = max(0.0, a_dur - v_dur)
    peak_all = int(np.abs(pcm).max()) if pcm.size else 0
    tail_n = min(pcm.size, int(v_dur * sr * 2))
    tail = pcm[-tail_n:] if tail_n else np.array([], dtype=np.int16)
    peak_clip = int(np.abs(tail).max()) if tail.size else 0
    rms_clip = round(float(np.sqrt(np.mean(tail.astype(np.float64) ** 2))), 1) if tail.size else 0.0

    # Mux 4:3 pillarboxed cleanly inside 1280x720 (960x720 centered) + Pillow RGBA caption!
    vf = (
        f"[0:v]scale=960:720:flags=lanczos,pad=1280:720:160:0:color=black[bg];"
        f"[bg][2:v]overlay=0:0:format=auto,format=yuv420p[v]"
    )
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error",
        "-framerate", f"{fps:.6f}", "-i", str(seq_dir / "f_%05d.png"),
        "-ss", f"{a_start:.3f}", "-f", "s16le", "-ar", str(sr), "-ac", "2", "-i", str(raw_a),
        "-i", str(cap_png),
        "-filter_complex", vf,
        "-map", "[v]", "-map", "1:a",
        "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-r", "30",
        "-c:a", "aac", "-b:a", "192k", "-ar", str(sr), "-ac", "2",
        "-t", f"{v_dur:.3f}",
        str(out_mp4),
    ], check=True)

    # Cleanup huge temp seq/raw/rom
    shutil.rmtree(seq_dir)
    for x in (raw_a, rom_p):
        if x.exists():
            x.unlink()

    mb = out_mp4.stat().st_size / (1024 * 1024)
    polls_line = ""
    if log_p.exists():
        ls = log_p.read_text(encoding="utf-8", errors="replace").strip().splitlines()
        polls_line = ls[-1] if ls else ""
    info = {
        "name": name,
        "file": str(out_mp4),
        "frames_vi": [start_f, end_f],
        "png_count": len(pngs),
        "duration_s": round(v_dur, 2),
        "raw_audio_dur_s": round(a_dur, 2),
        "audio_start_s": round(a_start, 2),
        "audio_peak_all": peak_all,
        "audio_peak_clip": peak_clip,
        "audio_rms_clip": rms_clip,
        "size_mb": round(mb, 2),
        "rec_wall_s": round(dt, 1),
        "polls": polls_line,
        "caption": caption,
    }
    print(f"[OK ] {name:30s} dur={v_dur:5.2f}s a_raw={a_dur:5.2f}s peak={peak_clip:5d} rms={rms_clip:6.1f} {mb:4.2f}MB ({dt:.0f}s)", flush=True)
    return info


if __name__ == "__main__":
    print("Helper module ready.")
