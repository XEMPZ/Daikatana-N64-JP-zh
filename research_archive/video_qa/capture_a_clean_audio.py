"""Stage 1: Recapture 100% ZERO-DROPOUT pure original N64 audio on NVIDIA Quadro P4000
for all 8 existing A_main_video clips (exact VI-frame-locked Dual-Pass sync!).

Reuses each clip's already-captured lossless 640x480 30fps video stream (exact VI [start_f, end_f))
and replaces its choppy PNG-stalled audio track with a pure, stall-free 1x audio pass (--testshots <end_f>).

License: MITNC-1.0
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, r"X:\N64_PROJECT\DOT_AGY_发布视频_20261229_1838\A_main_video")
import record_v34_headless as rv

MY_BIN = Path(r"X:\AGENT_SCRATCH\m64p_gpu\bin")
EXE = str(MY_BIN / "mupen64plus-ui-console.exe")
CFG = r"X:\AGENT_SCRATCH\m64p_gpu\cfg"
DLL = r"X:\AGENT_SCRATCH\input_plugin\mupen64plus-input-script.dll"

WORK = Path(r"X:\AGENT_SCRATCH\clean_v34")
OUT_CLIPS = WORK / "clips_a_fixed"
A_CLIPS = rv.CLIPS_DIR
A_SCRIPTS = rv.SCRIPTS_DIR


def audio_metrics(pcm: np.ndarray, sr: int = 44100, skip_s: float = 0.0) -> dict:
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


def capture_pure_audio(
    name: str,
    rom_bytes: bytes,
    script_text: str,
    end_f: int,
    save_dir: Path,
    sr: int = 44100,
) -> Path:
    cdir = WORK / "aud" / name
    if cdir.exists():
        shutil.rmtree(cdir)
    cdir.mkdir(parents=True)
    rom_p = cdir / f"{name}.z64"
    rom_p.write_bytes(rom_bytes)
    inp_p = cdir / "input.txt"
    inp_p.write_text(script_text, encoding="ascii")
    raw_a = cdir / "audio.raw"
    ss_dir = cdir / "ss"
    ss_dir.mkdir()
    save_dir.mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    env["M64P_INPUT_SCRIPT"] = str(inp_p)
    env["M64P_INPUT_PAK"] = "2"
    env["SDL_AUDIODRIVER"] = "disk"
    env["SDL_DISKAUDIOFILE"] = str(raw_a)
    env["SDL_DISKAUDIOFILEIN"] = "NUL"

    cmd = [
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
        "--set", f"Core[SaveSRAMPath]={save_dir}",
        str(rom_p),
    ]
    t0 = time.time()
    p = subprocess.run(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=int(end_f / 60.0 * 3.0) + 90)
    dt = time.time() - t0
    if p.returncode != 0 or not raw_a.exists():
        raise RuntimeError(f"audio pass failed for {name}: rc={p.returncode}")
    rom_p.unlink()
    print(f"  [AUD ] {name:28s} end_f={end_f:4d} ({end_f/60:5.2f}s) wall={dt:5.1f}s a_dur={raw_a.stat().st_size/(sr*4):5.2f}s", flush=True)
    return raw_a


def main():
    OUT_CLIPS.mkdir(parents=True, exist_ok=True)
    base = rv.V34_ROM.read_bytes()
    mpk_a02 = WORK / "mpk_a02"
    if mpk_a02.exists():
        shutil.rmtree(mpk_a02)
    mpk_a02.mkdir(parents=True)

    # Exact VI ranges of the existing lossless A videos (remember A01/A03 capped at 1000 shots -> step=2!)
    # A01: start=220, 1000 shots -> last=2218 (end_f=2220 -> v_dur=33.33s)
    # A03: start=700, 1000 shots -> last=2698 (end_f=2700 -> v_dur=33.33s)
    jobs = [
        ("A01_boot_title_menus", base, 2220, None, 0.0),
        ("A02a_save_game", base, 1680, mpk_a02, 0.0),
        ("A02b_cold_load_fix", base, 1740, mpk_a02, 0.0),
        ("A03_newgame_demo00", base, 2700, None, 0.0),
        ("A03b_demo00_dialogue", rv.make_demo_rom(base, 0), 2780, None, 0.0),
        ("A09a_ep4m6_stagename", rv.make_stagename_rom(base, 3, 5), 520, None, 0.0),
        ("A10a_cutscene_demo25", rv.make_demo_rom(base, 25), 1020, None, 0.0),
        ("A10b_cutscene_demo43_end", rv.make_demo_rom(base, 43), 1500, None, 0.0),
    ]

    report = []
    sr = 44100
    for name, rom_b, end_f, save_dir, _ in jobs:
        src_mp4 = A_CLIPS / f"{name}.mp4"
        script_txt = (A_SCRIPTS / f"{name}.txt").read_text(encoding="ascii")
        v_dur = float(subprocess.check_output(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=duration", "-of", "csv=p=0", str(src_mp4)]
        ).decode().strip())
        sdir = save_dir if save_dir is not None else (WORK / "mpk_tmp" / name)
        raw_a = capture_pure_audio(name, rom_b, script_txt, end_f, sdir, sr=sr)
        pcm = np.frombuffer(raw_a.read_bytes(), dtype=np.int16).reshape(-1, 2)
        a_dur = len(pcm) / sr
        a_start = max(0.0, a_dur - v_dur)
        tail = pcm[int(a_start * sr):]
        met = audio_metrics(tail, sr=sr, skip_s=(6.0 if name == "A01_boot_title_menus" else 0.5))

        out_mp4 = OUT_CLIPS / f"{name}.mp4"
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", str(src_mp4),
            "-ss", f"{a_start:.3f}", "-f", "s16le", "-ar", str(sr), "-ac", "2", "-i", str(raw_a),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k", "-ar", str(sr), "-ac", "2",
            "-t", f"{v_dur:.3f}",
            str(out_mp4),
        ], check=True)
        raw_a.unlink()
        print(f"  [DONE] {name:28s} v_dur={v_dur:5.2f}s a_start={a_start:5.2f}s zero={met['zero_pct']:4.2f}% gaps={met['gaps']:2d} max_gap={met['max_gap_ms']:5.1f}ms clicks={met['clicks_8k']:2d}", flush=True)
        report.append({"name": name, "v_dur": round(v_dur, 2), "a_dur_raw": round(a_dur, 2), "a_start": round(a_start, 2), **met})

    (WORK / "stage1_a_audio_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("[STAGE 1 DONE]", len(report), "clips")


if __name__ == "__main__":
    main()
