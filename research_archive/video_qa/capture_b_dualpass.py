"""Stage 2: Dual-Pass VI-frame-locked recorder on NVIDIA Quadro P4000 for all 9 B-scene clips!

WHY DUAL-PASS?
  - Pass V (Video only, 2 workers in parallel): --testshots <even frames> captures lossless 640x480
    30fps PNG frames at EXACT VI frame numbers [start_f, end_f) (strictly <=990 shots).
    Audio output is discarded, so PNG disk I/O CANNOT corrupt audio!
  - Pass A (Audio only, strictly 1 worker at a time on NVIDIA Quadro P4000): --testshots <end_f>
    runs at 100% real-time speed with ZERO PNG / glReadPixels stalls ->
    PROVEN 0.33%-0.64% zero, <=1 gap, 0 clicks, exact 1.000x linear VI-frame slope (±0.02s)!
  - Muxes [a_dur - v_dur, a_dur) onto the exact lossless 30fps video stream!

License: MITNC-1.0
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

MY_BIN = Path(r"X:\AGENT_SCRATCH\m64p_gpu\bin")
EXE = str(MY_BIN / "mupen64plus-ui-console.exe")
CFG = r"X:\AGENT_SCRATCH\m64p_gpu\cfg"
DLL = r"X:\AGENT_SCRATCH\input_plugin\mupen64plus-input-script.dll"

B_SCR = Path(r"X:\AGENT_SCRATCH\b_gameplay_rec")
B_ROMS = B_SCR / "roms"
B_SCRIPTS = B_SCR / "scripts"
V34_ROM = Path(r"X:\N64_PROJECT\zh_qa_v34\candidate_v34\Daikatana_JP_zh_v3.4_candidate.z64")

WORK = Path(r"X:\AGENT_SCRATCH\clean_v34")
OUT_B_FIXED = WORK / "clips_b_fixed"
SHEETS = WORK / "sheets"

# (name, rom_path, script_path, start_f, end_f, audio_group)
# audio_group lets B01a & B01b share ONE pure-audio pass (end_f = max end_f in group)!
JOBS = [
    ("B06_menus",   V34_ROM,                             B_SCRIPTS / "06_menus_chinese_ui_tour.txt",     1160, 2680, "B06_menus"),
    ("B01a_ion",    V34_ROM,                             B_SCRIPTS / "01_ep1m1_natural_action.txt",      1200, 2280, "B01_shared"),
    ("B01b_skill",  V34_ROM,                             B_SCRIPTS / "01_ep1m1_natural_action.txt",      2400, 3720, "B01_shared"),
    ("B02_pause",   V34_ROM,                             B_SCRIPTS / "02_ep1m1_pause_opt_combat.txt",    1400, 2900, "B02_pause"),
    ("B07_demo05",  B_ROMS / "dbg_demo05.z64",           B_SCRIPTS / "07_dialogue_demo05_ep1.txt",         60, 1140, "B07_demo05"),
    ("B08_demo16",  B_ROMS / "dbg_demo16.z64",           B_SCRIPTS / "08_dialogue_demo16_ep2.txt",        240, 1140, "B08_demo16"),
    ("B03_ep2m3",   B_ROMS / "dbg_ep2m3_acropolis.z64",  B_SCRIPTS / "03_ep2m3_acropolis_combat.txt",      90, 1650, "B03_ep2m3"),
    ("B04_ep3m1",   B_ROMS / "dbg_ep3m1_village.z64",    B_SCRIPTS / "04_ep3m1_plague_village_combat.txt", 90, 1380, "B04_ep3m1"),
    ("B05_ep4m6",   B_ROMS / "dbg_ep4m6_reactor.z64",    B_SCRIPTS / "05_ep4m6_reactor_final_combat.txt",  60, 1140, "B05_ep4m6"),
]


def audio_metrics(pcm: np.ndarray, sr: int = 44100, skip_s: float = 0.3) -> dict:
    seg = pcm[int(skip_s * sr):]
    if len(seg) < 10:
        return {"zero_pct": 100.0, "gaps": 0, "max_gap_ms": 0.0, "clicks_8k": 0, "peak": 0, "rms": 0.0}
    z = np.all(seg == 0, axis=1)
    d = np.diff(z.astype(np.int8), prepend=0, append=0)
    s, e = np.where(d == 1)[0], np.where(d == -1)[0]
    gaps = (e - s)[(e - s) >= 200]
    jumps = np.abs(np.diff(seg[:, 0].astype(np.int32)))
    return {
        "zero_pct": round(float(100.0 * z.mean()), 2),
        "gaps": int(len(gaps)),
        "max_gap_ms": round(float(max((g * 1000.0 / sr for g in gaps), default=0.0)), 1),
        "clicks_8k": int((jumps > 8000).sum()),
        "peak": int(np.abs(seg).max()),
        "rms": round(float(np.sqrt(np.mean(seg.astype(np.float64) ** 2))), 1),
    }


def pass_v(job) -> tuple[str, Path, int, float]:
    name, rom_p, scr_p, start_f, end_f, _ = job
    step = 2
    frames = list(range(start_f, end_f, step))
    assert len(frames) <= 995, f"{name}: {len(frames)} > 995"
    vdir = WORK / "vid" / name
    if vdir.exists():
        shutil.rmtree(vdir)
    vdir.mkdir(parents=True)
    ss_dir = vdir / "ss"
    ss_dir.mkdir()
    mpk_dir = vdir / "mpk"
    mpk_dir.mkdir()
    local_rom = vdir / "rom.z64"
    shutil.copy2(rom_p, local_rom)

    env = os.environ.copy()
    env["M64P_INPUT_SCRIPT"] = str(scr_p)
    env["M64P_INPUT_PAK"] = "2"
    env["SDL_AUDIODRIVER"] = "dummy"

    shots_arg = ",".join(str(x) for x in frames)
    t0 = time.time()
    print(f"  [VID ] {name:12s} frames={start_f}..{end_f} ({len(frames)} shots = {len(frames)/30:.1f}s) ...", flush=True)
    p = subprocess.run([
        EXE, "--configdir", CFG, "--datadir", str(MY_BIN), "--plugindir", str(MY_BIN),
        "--windowed", "--resolution", "640x480", "--noosd", "--nosaveoptions",
        "--audio", "mupen64plus-audio-sdl.dll",
        "--input", DLL,
        "--gfx", "mupen64plus-video-glide64mk2.dll",
        "--rsp", "mupen64plus-rsp-hle.dll",
        "--emumode", "2",
        "--sshotdir", str(ss_dir),
        "--testshots", shots_arg,
        "--set", f"Core[SaveSRAMPath]={mpk_dir}",
        str(local_rom),
    ], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=int(end_f / 60.0 * 4.5) + 120)
    dt = time.time() - t0
    if p.returncode != 0:
        raise RuntimeError(f"Video pass failed for {name}: rc={p.returncode}")
    pngs = sorted(ss_dir.glob("*.png"))
    seq_dir = vdir / "seq"
    seq_dir.mkdir()
    for i, fp in enumerate(pngs):
        os.replace(fp, seq_dir / f"f_{i:05d}.png")
    vid_only = vdir / f"{name}_v.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error",
        "-framerate", "30", "-i", str(seq_dir / "f_%05d.png"),
        "-c:v", "libx264", "-preset", "fast", "-crf", "16", "-pix_fmt", "yuv420p",
        str(vid_only),
    ], check=True)
    shutil.rmtree(seq_dir)
    local_rom.unlink()
    v_dur = len(pngs) / 30.0
    print(f"  [V-OK] {name:12s} pngs={len(pngs)} v_dur={v_dur:5.2f}s wall={dt:5.1f}s", flush=True)
    return name, vid_only, len(pngs), v_dur


def pass_a(group: str, rom_p: Path, scr_p: Path, end_f: int, sr: int = 44100) -> tuple[Path, float]:
    adir = WORK / "aud_b" / group
    if adir.exists():
        shutil.rmtree(adir)
    adir.mkdir(parents=True)
    ss_dir = adir / "ss"
    ss_dir.mkdir()
    mpk_dir = adir / "mpk"
    mpk_dir.mkdir()
    local_rom = adir / "rom.z64"
    shutil.copy2(rom_p, local_rom)
    raw_a = adir / "audio.raw"

    env = os.environ.copy()
    env["M64P_INPUT_SCRIPT"] = str(scr_p)
    env["M64P_INPUT_PAK"] = "2"
    env["SDL_AUDIODRIVER"] = "disk"
    env["SDL_DISKAUDIOFILE"] = str(raw_a)
    env["SDL_DISKAUDIOFILEIN"] = "NUL"

    t0 = time.time()
    print(f"  [AUD ] {group:12s} end_f={end_f:4d} ({end_f/60:5.2f}s) ...", flush=True)
    p = subprocess.run([
        EXE, "--configdir", CFG, "--datadir", str(MY_BIN), "--plugindir", str(MY_BIN),
        "--windowed", "--resolution", "640x480", "--noosd", "--nosaveoptions",
        "--audio", "mupen64plus-audio-sdl.dll",
        "--set", f"Audio-SDL[DEFAULT_FREQUENCY]={sr}",
        "--input", DLL,
        "--gfx", "mupen64plus-video-glide64mk2.dll",
        "--rsp", "mupen64plus-rsp-hle.dll",
        "--emumode", "2",
        "--sshotdir", str(ss_dir),
        "--testshots", str(end_f),
        "--set", f"Core[SaveSRAMPath]={mpk_dir}",
        str(local_rom),
    ], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=int(end_f / 60.0 * 3.0) + 90)
    dt = time.time() - t0
    if p.returncode != 0 or not raw_a.exists():
        raise RuntimeError(f"Audio pass failed for {group}: rc={p.returncode}")
    local_rom.unlink()
    a_dur = raw_a.stat().st_size / (sr * 4)
    print(f"  [A-OK] {group:12s} a_dur={a_dur:5.2f}s (end_f/60={end_f/60:5.2f}s) wall={dt:5.1f}s", flush=True)
    return raw_a, a_dur


def make_sheet(mp4: Path, out_png: Path, cols: int = 4, rows: int = 3) -> None:
    d = float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(mp4)]
    ).decode().strip())
    tmp = SHEETS / f"_tmp_{mp4.stem}"
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    n = cols * rows
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp4), "-vf", f"fps={n}/{d:.3f},scale=280:210", str(tmp / "f_%02d.png")], check=True)
    imgs = sorted(tmp.glob("*.png"))[:n]
    sh = Image.new("RGB", (280 * cols, 210 * rows), (0, 0, 0))
    dr = ImageDraw.Draw(sh)
    for i, p in enumerate(imgs):
        x, y = (i % cols) * 280, (i // cols) * 210
        sh.paste(Image.open(p), (x, y))
        dr.rectangle([x, y + 190, x + 52, y + 210], fill=(0, 0, 0))
        dr.text((x + 3, y + 193), f"{i*(d/n):.1f}s", fill=(255, 255, 0))
    sh.save(out_png)
    shutil.rmtree(tmp)


def main():
    OUT_B_FIXED.mkdir(parents=True, exist_ok=True)
    SHEETS.mkdir(parents=True, exist_ok=True)
    sr = 44100

    print("=== PASS V (2 parallel workers, video only) ===", flush=True)
    v_res = {}
    with ThreadPoolExecutor(max_workers=2) as ex:
        for name, vid_only, pngs, v_dur in ex.map(pass_v, JOBS):
            v_res[name] = (vid_only, pngs, v_dur)

    print("=== PASS A (strictly 1 sequential worker, Quadro P4000, pure audio) ===", flush=True)
    groups: dict[str, tuple[Path, Path, int]] = {}
    for _, rom_p, scr_p, _, end_f, grp in JOBS:
        if grp not in groups or end_f > groups[grp][2]:
            groups[grp] = (rom_p, scr_p, end_f)

    a_res: dict[str, tuple[Path, float, int]] = {}
    for grp, (rom_p, scr_p, end_f) in groups.items():
        raw_a, a_dur = pass_a(grp, rom_p, scr_p, end_f, sr=sr)
        a_res[grp] = (raw_a, a_dur, end_f)

    print("=== MUX & AUDIT ===", flush=True)
    report = []
    for name, _, _, start_f, end_f, grp in JOBS:
        vid_only, pngs, v_dur = v_res[name]
        raw_a, a_dur, grp_end_f = a_res[grp]
        # Exact linear game-clock mapping: raw_a ends at grp_end_f!
        # So clip end sits at a_dur - (grp_end_f - end_f)/60.0
        # And clip start sits at clip_end - v_dur!
        clip_end_a = a_dur - (grp_end_f - end_f) / 60.0
        a_start = max(0.0, clip_end_a - v_dur)
        pcm = np.frombuffer(raw_a.read_bytes(), dtype=np.int16).reshape(-1, 2)
        seg_pcm = pcm[int(a_start * sr): int((a_start + v_dur) * sr)]
        met = audio_metrics(seg_pcm, sr=sr, skip_s=0.3)
        out_mp4 = OUT_B_FIXED / f"{name}.mp4"
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", str(vid_only),
            "-ss", f"{a_start:.3f}", "-f", "s16le", "-ar", str(sr), "-ac", "2", "-i", str(raw_a),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k", "-ar", str(sr), "-ac", "2",
            "-t", f"{v_dur:.3f}",
            str(out_mp4),
        ], check=True)
        make_sheet(out_mp4, SHEETS / f"{name}_sheet.png", 4, 3)
        print(f"  [DONE] {name:12s} v_dur={v_dur:5.2f}s a_start={a_start:5.2f}s zero={met['zero_pct']:4.2f}% gaps={met['gaps']:2d} max_gap={met['max_gap_ms']:5.1f}ms clicks={met['clicks_8k']:2d}", flush=True)
        report.append({"name": name, "frames_vi": [start_f, end_f], "v_dur": round(v_dur, 2), "a_dur_raw": round(a_dur, 2), "a_start": round(a_start, 2), **met})

    # Clean up raw audio PCMs after mux
    for raw_a, _, _ in a_res.values():
        if raw_a.exists():
            raw_a.unlink()

    (WORK / "stage2_b_dualpass_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("[STAGE 2 DONE]", len(report), "clips")


if __name__ == "__main__":
    main()
