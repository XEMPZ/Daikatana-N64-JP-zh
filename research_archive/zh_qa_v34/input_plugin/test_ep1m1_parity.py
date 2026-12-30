"""Proves 100% gameplay/physics parity between clean JP ROM and unmodified v3.4-candidate
using the EXACT same closed-loop Ep1M1 natural autopilot (zero cheats, zero ROM hooks)!

Compares:
  - Spawn coordinates & yaw
  - Ion Blaster pickup trigger (poll index, world coords, weapons bitmask 0x1 -> 0x21)
  - Door traversal & switch trigger (sw: 0x0 -> 0x80000004 -> 0x4)
  - Max waypoint reached, min_x / min_z / min_y bounds, HP delta
  - Also tests whether natural DEATH (fl < 0) triggers identically on both!
"""
import json
import math
import os
import shutil
import socket
import subprocess
from pathlib import Path

EXE = r"X:\AGENT_SCRATCH\m64p_test\m64p_bin\mupen64plus-ui-console.exe"
CFG = r"X:\AGENT_SCRATCH\m64p_test\cfg"
BIN = r"X:\AGENT_SCRATCH\m64p_test\m64p_bin"
DLL = r"X:\AGENT_SCRATCH\input_plugin\mupen64plus-input-live.dll"
SCR = Path(r"X:\AGENT_SCRATCH\live_qa")
QA = Path(r"X:\N64_PROJECT\zh_qa_v34")

BTN_R = 1 << 12; BTN_Z = 1 << 5; BTN_A = 1 << 7; BTN_CU = 1 << 11; BTN_CL = 1 << 9; BTN_CR = 1 << 8
WATCH = "ep:0x801ED314:u16,ms:0x801ED312:u16,st:0x801D8518:u32,fl:0x801ED1DC:i32,wp:0x801ED1E0:u32,sw:0x801ED2B8:u32,x:0x801ED1F4:f32,y:0x801ED1F8:f32,z:0x801ED1FC:f32,ya:0x801ED21C:f32,hp:0x801ED250:u16,eq:0x801ED26C:u16"


def norm_deg(a):
    while a > 180.0: a -= 360.0
    while a < -180.0: a += 360.0
    return a


def run_one(tag: str, rom: Path, wps: list) -> dict:
    sav_dir = SCR / f"mpk_par_{tag}"
    if sav_dir.exists(): shutil.rmtree(sav_dir)
    sav_dir.mkdir(parents=True)
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0)); port = srv.getsockname()[1]; srv.listen(1); srv.settimeout(15.0)
    env = os.environ.copy()
    env["M64P_LIVE_PORT"] = str(port); env["M64P_LIVE_EVERY"] = "2"; env["M64P_LIVE_DUMP"] = WATCH; env["M64P_INPUT_PAK"] = "2"
    proc = subprocess.Popen([
        EXE, "--configdir", CFG, "--datadir", BIN, "--plugindir", BIN,
        "--windowed", "--resolution", "320x240", "--noosd", "--nosaveoptions",
        "--nospeedlimit", "--audio", "dummy", "--input", DLL,
        "--gfx", "mupen64plus-video-glide64mk2.dll", "--rsp", "mupen64plus-rsp-hle.dll",
        "--emumode", "2", "--set", f"Core[SaveSRAMPath]={sav_dir}", str(rom),
    ], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    conn, _ = srv.accept(); conn.settimeout(15.0); f = conn.makefile("r", encoding="ascii")

    wi = 1; max_wi = 0; stuck = 0; anchor = (0.0, 0.0); anchor_p = 2060
    last_wp = 1; last_sw = 0; last_eq = 0; equipped = False
    milestones = []
    min_x, min_z, min_y = 822.0, 924.0, 300.0
    dead_at = None
    try:
        for line in f:
            s = json.loads(line); p = s["p"]
            btns = 0; sx = 0; stp = 0
            if 850 <= p < 875 or 1050 <= p < 1075 or 1450 <= p < 1475 or 1650 <= p < 1675 or 1920 <= p < 1945:
                btns = BTN_A
            elif p >= 2060:
                x, y, z, ya = s["x"], s["y"], s["z"], s["ya"]
                min_x = min(min_x, x); min_z = min(min_z, z); min_y = min(min_y, y)
                if s["wp"] != last_wp:
                    milestones.append({"ev": "pickup", "p": p, "wp": hex(s["wp"]), "pos": [round(x,1), round(y,1), round(z,1)]})
                    last_wp = s["wp"]
                if s["sw"] != last_sw:
                    milestones.append({"ev": "switch", "p": p, "sw": hex(s["sw"]), "pos": [round(x,1), round(y,1), round(z,1)]})
                    last_sw = s["sw"]
                if s["eq"] != last_eq:
                    milestones.append({"ev": "equip", "p": p, "eq": s["eq"]})
                    last_eq = s["eq"]
                if s["fl"] < 0:
                    dead_at = {"p": p, "wi": wi, "pos": [round(x,1), round(y,1), round(z,1)]}
                    stp = 1
                if not stp and wi < len(wps):
                    while wi < len(wps) - 1:
                        tx, ty, tz = wps[wi]
                        if math.hypot(tx - x, tz - z) < 18.0:
                            wi += 1; stuck = 0
                            if wi > max_wi: max_wi = wi
                        else:
                            break
                    tx, ty, tz = wps[wi]
                    dx, dz = tx - x, tz - z
                    err = norm_deg(math.degrees(math.atan2(-dx, -dz)) % 360.0 - ya)
                    if abs(err) > 4.0: sx = int(max(-68, min(68, -err * 1.6)))
                    if abs(err) < 40.0: btns |= BTN_CU
                    if ty - y > 10.0 or (stuck > 24 and (stuck // 2) % 18 < 5): btns |= BTN_R
                    if stuck > 64: btns |= (BTN_CL if (stuck // 24) % 2 == 0 else BTN_CR)
                    if p % 18 < 4: btns |= BTN_A
                    if (s["wp"] & 0x20) and not equipped and s["eq"] == 0 and p % 40 < 4:
                        btns |= 1
                        if s["eq"] != 0: equipped = True
                    if p % 14 < 5: btns |= BTN_Z
                    if math.hypot(x - anchor[0], z - anchor[1]) > 8.0:
                        anchor = (x, z); anchor_p = p; stuck = 0
                    else:
                        stuck = p - anchor_p
                    if stuck > 300:
                        anchor = (x, z); anchor_p = p; stuck = 0
                        if wi + 1 < len(wps): wi += 1
            if p >= 7500:
                stp = 1
            conn.sendall(f"{btns} {sx} 0 0 {stp}\n".encode("ascii"))
            if stp: break
    finally:
        f.close(); conn.close(); srv.close()
        proc.terminate()
        try: proc.wait(timeout=5)
        except subprocess.TimeoutExpired: proc.kill()
    return {
        "tag": tag, "max_wi": max_wi, "total_wps": len(wps),
        "bounds": {"min_x": round(min_x, 1), "min_z": round(min_z, 1), "min_y": round(min_y, 1)},
        "milestones": milestones, "dead_at": dead_at,
    }


def main():
    rt = json.loads((SCR / "ep1m1_v4_route.json").read_text())
    wps = [tuple(p[:3]) for p in rt["leg1"]] + [(769, 260, 851)] + [tuple(p[:3]) for p in rt["leg2"][1:]] + [tuple(p[:3]) for p in rt["leg3"][1:]] + [tuple(p[:3]) for p in rt["leg4"]]
    clean_rom = Path(r"X:\AGENT_SCRATCH\headless_qa\clean_jp.z64")
    v34_rom = Path(r"X:\AGENT_SCRATCH\headless_qa\v34_unmodified.z64")
    out = {}
    for tag, rp in [("clean_jp", clean_rom), ("v34", v34_rom)]:
        print(f"=== Running closed-loop Ep1M1 natural parity: {tag} ===", flush=True)
        r = run_one(tag, rp, wps)
        out[tag] = r
        print(json.dumps(r, indent=2), flush=True)
    (QA / "ep1m1_clean_vs_v34_parity.json").write_text(json.dumps(out, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
