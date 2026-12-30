"""Reusable headless/background N64 QA runner powered by mupen64plus-input-script.dll.

ZERO ROM patches! ZERO SetForegroundWindow! ZERO keybd_event! ZERO desktop stealing!
Works for ANY N64 ROM (clean or localized) with frame-accurate deterministic input scripts.

License: MITNC-1.0
"""
import hashlib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

EXE = r"X:\AGENT_SCRATCH\m64p_test\m64p_bin\mupen64plus-ui-console.exe"
CFG = r"X:\AGENT_SCRATCH\m64p_test\cfg"
BIN = r"X:\AGENT_SCRATCH\m64p_test\m64p_bin"
DLL = r"X:\AGENT_SCRATCH\input_plugin\mupen64plus-input-script.dll"

ROOT = Path(r"X:\N64_PROJECT")
ORIG_N64 = ROOT / "0350 - John Romero's Daikatana (Japan)(Kemco)(128Mb).n64"
V34_Z64 = ROOT / "zh_qa_v34/candidate_v34/Daikatana_JP_zh_v3.4_candidate.z64"

SCRATCH = Path(r"X:\AGENT_SCRATCH\headless_qa")
OUT_DIR = ROOT / "zh_qa_v34/headless_shots"


def v64_to_z64(b: bytes) -> bytes:
    o = bytearray(b)
    o[0::2], o[1::2] = b[1::2], b[0::2]
    return bytes(o)


def run_case(name: str, rom_path: Path, script_lines: list[str], testshots: list[int],
             save_dir: Path, disable_extra_mem: bool = False, timeout: int = 90) -> dict:
    case_dir = SCRATCH / name
    ss_dir = case_dir / "ss"
    if ss_dir.exists():
        shutil.rmtree(ss_dir)
    ss_dir.mkdir(parents=True, exist_ok=True)
    save_dir.mkdir(parents=True, exist_ok=True)

    script_p = case_dir / "input.txt"
    log_p = case_dir / "input.log"
    script_p.write_text("\n".join(script_lines) + "\n", encoding="ascii")

    env = os.environ.copy()
    env["M64P_INPUT_SCRIPT"] = str(script_p)
    env["M64P_INPUT_LOG"] = str(log_p)
    env["M64P_INPUT_PAK"] = "2"  # PLUGIN_MEMPAK

    cmd = [
        EXE, "--configdir", CFG, "--datadir", BIN, "--plugindir", BIN,
        "--windowed", "--resolution", "320x240", "--noosd", "--nosaveoptions",
        "--nospeedlimit", "--audio", "dummy",
        "--input", DLL,
        "--gfx", "mupen64plus-video-glide64mk2.dll",
        "--rsp", "mupen64plus-rsp-hle.dll",
        "--emumode", "2",
        "--sshotdir", str(ss_dir),
        "--testshots", ",".join(str(x) for x in testshots),
        "--set", f"Core[SaveSRAMPath]={save_dir}",
        "--set", f"Core[DisableExtraMem]={'True' if disable_extra_mem else 'False'}",
        str(rom_path),
    ]
    t0 = time.time()
    p = subprocess.run(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
    dt = round(time.time() - t0, 2)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    shots = []
    for f in sorted(ss_dir.glob("*.png")):
        dst = OUT_DIR / f"{name}_{f.name}"
        shutil.copy2(f, dst)
        arr = np.asarray(Image.open(dst).convert("RGB"))
        shots.append({
            "file": dst.name,
            "mean": round(float(arr.mean()), 1),
            "std": round(float(arr.std()), 1),
            "bytes": dst.stat().st_size,
        })
    log_txt = log_p.read_text(encoding="utf-8", errors="replace") if log_p.exists() else ""
    stdout_txt = (p.stdout or b"").decode("utf-8", errors="replace")
    return {
        "name": name,
        "rc": p.returncode,
        "dt": dt,
        "shots": shots,
        "input_log": log_txt.strip().splitlines(),
        "stderr_tail": stdout_txt.strip().splitlines()[-12:],
    }


def main():
    SCRATCH.mkdir(parents=True, exist_ok=True)
    clean_tmp = SCRATCH / "clean_jp.z64"
    v34_tmp = SCRATCH / "v34_unmodified.z64"
    if not clean_tmp.exists():
        clean_tmp.write_bytes(v64_to_z64(ORIG_N64.read_bytes()))
    shutil.copy2(V34_Z64, v34_tmp)

    # Probe 1: Neutral boot -> measure exact frame/poll timing of ExpPak & Kemco
    print("=== [Probe] Neutral boot timing (v3.4) ===", flush=True)
    r0 = run_case("probe_neutral", v34_tmp, ["# neutral"], [60, 120, 180, 240, 300], SCRATCH / "mpk_probe")
    print(f"  rc={r0['rc']} dt={r0['dt']}s shots={r0['shots']}", flush=True)
    print(f"  log={r0['input_log']}", flush=True)
    if r0["rc"] != 0:
        print(f"  stderr_tail={r0['stderr_tail']}", flush=True)


if __name__ == "__main__":
    main()
