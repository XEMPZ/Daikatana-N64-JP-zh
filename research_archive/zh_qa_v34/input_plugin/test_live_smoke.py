"""Smoke-test mupen64plus-input-live.dll on 100% UNMODIFIED v3.4-candidate:
Boot -> ExpPak -> Title -> MainSelect -> SINGLE PLAY -> StageName MARSH -> 3D Ep1M1
Logs LIVE RDRAM telemetry (pos_x/y/z, yaw, pitch, hp, wp, ep, ms, game_state) + verifies ss/stop!
"""
import json
import os
import shutil
import socket
import subprocess
import time
from pathlib import Path

EXE = r"X:\AGENT_SCRATCH\m64p_test\m64p_bin\mupen64plus-ui-console.exe"
CFG = r"X:\AGENT_SCRATCH\m64p_test\cfg"
BIN = r"X:\AGENT_SCRATCH\m64p_test\m64p_bin"
DLL = r"X:\AGENT_SCRATCH\input_plugin\mupen64plus-input-live.dll"
SCR = Path(r"X:\AGENT_SCRATCH\live_qa")

WATCH = ",".join([
    "ep:0x801ED314:u16",
    "ms:0x801ED312:u16",
    "st:0x801D8518:u32",
    "fl:0x801ED1DC:i32",
    "wp:0x801ED1E0:u32",
    "x:0x801ED1F4:f32",
    "y:0x801ED1F8:f32",
    "z:0x801ED1FC:f32",
    "pi:0x801ED218:f32",
    "ya:0x801ED21C:f32",
    "hp:0x801ED250:u16",
    "ex:0x801ED252:u16",
    "sk0:0x801ED254:u16",
    "sk1:0x801ED256:u16",
    "sk2:0x801ED258:u16",
    "sk3:0x801ED25A:u16",
    "sk4:0x801ED25C:u16",
    "eq:0x801ED26C:u16",
    "ar:0x801ED26E:u16",
])


def main():
    SCR.mkdir(parents=True, exist_ok=True)
    ss_dir = SCR / "ss_smoke"
    sav_dir = SCR / "mpk_smoke"
    for d in (ss_dir, sav_dir):
        if d.exists(): shutil.rmtree(d)
        d.mkdir(parents=True)

    rom = Path(r"X:\AGENT_SCRATCH\headless_qa\v34_unmodified.z64")
    log_p = SCR / "live_smoke.log"

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    port = srv.getsockname()[1]
    srv.listen(1)
    srv.settimeout(15.0)

    env = os.environ.copy()
    env["M64P_LIVE_PORT"] = str(port)
    env["M64P_LIVE_EVERY"] = "2"
    env["M64P_LIVE_LOG"] = str(log_p)
    env["M64P_LIVE_DUMP"] = WATCH
    env["M64P_INPUT_PAK"] = "2"

    cmd = [
        EXE, "--configdir", CFG, "--datadir", BIN, "--plugindir", BIN,
        "--windowed", "--resolution", "320x240", "--noosd", "--nosaveoptions",
        "--nospeedlimit", "--audio", "dummy",
        "--input", DLL,
        "--gfx", "mupen64plus-video-glide64mk2.dll",
        "--rsp", "mupen64plus-rsp-hle.dll",
        "--emumode", "2",
        "--sshotdir", str(ss_dir),
        "--set", f"Core[SaveSRAMPath]={sav_dir}",
        str(rom),
    ]
    proc = subprocess.Popen(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    conn, _ = srv.accept()
    conn.settimeout(10.0)
    f = conn.makefile("r", encoding="ascii")

    samples = []
    try:
        for line in f:
            s = json.loads(line)
            p = s["p"]
            btns = 0; sx = 0; sy = 0; ss = 0; stp = 0
            # Natural boot -> Ep1M1
            if 850 <= p < 875 or 1050 <= p < 1075 or 1450 <= p < 1475 or 1650 <= p < 1675 or 1920 <= p < 1945:
                btns = 0x0080  # A
            if 2200 <= p < 2280:
                btns = 0x0800  # C-Up? No, check DU vs CU (0x0800 = CU)
                # Walk forward!
            if p in (2100, 2240, 2320):
                samples.append(s)
            if p == 2320:
                ss = 1
            if p >= 2350:
                stp = 1
            conn.sendall(f"{btns} {sx} {sy} {ss} {stp}\n".encode("ascii"))
            if stp:
                break
    except Exception as e:
        print("LOOP EXC:", repr(e), flush=True)
    finally:
        f.close(); conn.close(); srv.close()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.terminate()
            proc.wait(timeout=5)

    print("=== LIVE LOG ===")
    print(log_p.read_text(encoding="utf-8", errors="replace").strip())
    print("=== LIVE RDRAM SAMPLES ===")
    for s in samples:
        print(json.dumps(s))
    print("=== SCREENSHOTS ===", [x.name for x in ss_dir.glob("*.png")])


if __name__ == "__main__":
    main()
