"""v2 Dense-Waypoint Closed-Loop Ep1M1 MARSH -> Ep1M2 SOLITARY Runner!

Follows every single A* floor tile (no corner cutting!) extracted from live Ep1M1 RDRAM (0x80152400).
Uses proportional yaw PID + exact (x,y,z,yaw,hp,wp,ex,st) feedback over 127.0.0.1 loopback.
100% UNMODIFIED v3.4-candidate! ZERO cheats! ZERO ROM patches! ZERO focus stealing!
Also logs exact replay script for mupen64plus-input-script.dll.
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
ROM = Path(r"X:\AGENT_SCRATCH\headless_qa\v34_unmodified.z64")
QA = Path(r"X:\N64_PROJECT\zh_qa_v34")

BTN_R = 1 << 12
BTN_Z = 1 << 5
BTN_A = 1 << 7
BTN_CU = 1 << 11
BTN_CR = 1 << 8
BTN_CL = 1 << 9

WATCH = ",".join([
    "ep:0x801ED314:u16", "ms:0x801ED312:u16", "st:0x801D8518:u32",
    "fl:0x801ED1DC:i32", "wp:0x801ED1E0:u32",
    "x:0x801ED1F4:f32", "y:0x801ED1F8:f32", "z:0x801ED1FC:f32",
    "ya:0x801ED21C:f32",
    "hp:0x801ED250:u16", "ar:0x801ED252:u16",
    "sv:0x801ED254:u16", "sa:0x801ED256:u16", "ss:0x801ED258:u16", "sc:0x801ED25A:u16", "sp:0x801ED25C:u16",
    "ev:0x801ED25E:u16", "ea:0x801ED260:u16", "es:0x801ED262:u16", "ec:0x801ED264:u16", "epw:0x801ED266:u16",
    "eq:0x801ED26C:u16", "ex:0x801ED270:u16",
])


def norm_deg(a: float) -> float:
    while a > 180.0: a -= 360.0
    while a < -180.0: a += 360.0
    return a


def main():
    pd = json.loads((SCR / "ep1m1_dense_path.json").read_text())
    # Exact dense tile list! Put Ion Blaster center (769, 280, 851) right between p1 and p2!
    wps = [tuple(p) for p in pd["p1"]] + [(769, 280, 851)] + [tuple(p) for p in pd["p2"][1:]]
    print(f"[PATH v2] {len(wps)} dense waypoints: {wps[0]} -> ... -> {wps[-1]}", flush=True)

    sav_dir = SCR / "mpk_auto2"
    if sav_dir.exists(): shutil.rmtree(sav_dir)
    sav_dir.mkdir(parents=True)

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    port = srv.getsockname()[1]
    srv.listen(1)
    srv.settimeout(15.0)

    env = os.environ.copy()
    env["M64P_LIVE_PORT"] = str(port)
    env["M64P_LIVE_EVERY"] = "2"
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
        "--set", f"Core[SaveSRAMPath]={sav_dir}",
        str(ROM),
    ]
    proc = subprocess.Popen(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    conn, _ = srv.accept()
    conn.settimeout(15.0)
    f = conn.makefile("r", encoding="ascii")

    wi = 1  # start aiming at tile 1
    stuck_cnt = 0
    last_pos = (0.0, 0.0, 0.0)
    last_log = 0
    last_wp = 1
    last_st = 0
    last_hp = 100
    last_ex = 0
    events = []
    rec = []
    last_cmd = None
    run_s = 0
    cleared = False
    max_wi = 0

    def record(p, b, x, y):
        nonlocal last_cmd, run_s
        c = (b, x, y)
        if c != last_cmd:
            if last_cmd is not None and last_cmd != (0, 0, 0):
                rec.append(f"{run_s} {p} 0x{last_cmd[0]:04x} {last_cmd[1]} {last_cmd[2]}")
            last_cmd = c
            run_s = p

    try:
        for line in f:
            s = json.loads(line)
            p = s["p"]
            btns = 0; sx = 0; sy = 0; stp = 0

            if 850 <= p < 875 or 1050 <= p < 1075 or 1450 <= p < 1475 or 1650 <= p < 1675 or 1920 <= p < 1945:
                btns = BTN_A
            elif p >= 2060:
                x, y, z, ya = s["x"], s["y"], s["z"], s["ya"]
                if s["wp"] != last_wp:
                    ev = f"[PICKUP] p={p} wp {last_wp:#x}->{s['wp']:#x} @ ({x:.1f},{y:.1f},{z:.1f})"
                    print(" ", ev, flush=True); events.append(ev); last_wp = s["wp"]
                if s["hp"] != last_hp:
                    if abs(s["hp"] - last_hp) >= 4 or s["hp"] in (0, 20, 50, 80) or s["hp"] > last_hp:
                        print(f"  [HP] p={p} hp {last_hp}->{s['hp']} @ ({x:.1f},{y:.1f},{z:.1f})", flush=True)
                    events.append(f"[HP] p={p} {last_hp}->{s['hp']}")
                    last_hp = s["hp"]
                exp_sum = s["ex"] + s["ev"] + s["ea"] + s["es"] + s["ec"] + s["epw"]
                if exp_sum != last_ex:
                    ev = f"[EXP!] p={p} sum={exp_sum} (ev={s['ev']},ea={s['ea']},es={s['es']},ec={s['ec']},epw={s['epw']},ex={s['ex']})"
                    print(" ", ev, flush=True); events.append(ev); last_ex = exp_sum
                if s["st"] != last_st:
                    ev = f"[STATE] p={p} st {last_st}->{s['st']} ep={s['ep']} ms={s['ms']} @ ({x:.1f},{y:.1f},{z:.1f})"
                    print(" ", ev, flush=True); events.append(ev); last_st = s["st"]
                    if s["st"] == 1:
                        cleared = True
                        print("  *** EP1M1 CLEARED 100% NATURALLY!! (st==1) ***", flush=True)
                        stp = 1
                if s["fl"] < 0:
                    print(f"  [DEAD] p={p} wi={wi}/{len(wps)} @ ({x:.1f},{y:.1f},{z:.1f})", flush=True)
                    events.append(f"[DEAD] p={p} wi={wi} @ ({x:.1f},{y:.1f},{z:.1f})")
                    stp = 1

                if not stp and wi < len(wps):
                    # Always snap forward to the nearest upcoming waypoint within 22 units (no skipping corners!)
                    while wi < len(wps) - 1:
                        tx, ty, tz = wps[wi]
                        if math.hypot(tx - x, tz - z) < 16.0:
                            wi += 1
                            stuck_cnt = 0
                            if wi > max_wi: max_wi = wi
                        else:
                            break
                    tx, ty, tz = wps[wi]
                    dx, dz = tx - x, tz - z
                    dist = math.hypot(dx, dz)

                    target_yaw = math.degrees(math.atan2(-dx, -dz)) % 360.0
                    err = norm_deg(target_yaw - ya)
                    if abs(err) > 4.0:
                        sx = int(max(-65, min(65, -err * 1.6)))
                    if abs(err) < 35.0:
                        btns |= BTN_CU
                    # Jump only when next waypoint is genuinely higher or momentarily snagged on a step!
                    if ty - y > 12.0 or (stuck_cnt > 14 and stuck_cnt % 18 < 5):
                        btns |= BTN_R
                    # Strafe briefly if stuck on a doorframe/post
                    if stuck_cnt > 35:
                        btns |= (BTN_CL if (stuck_cnt // 12) % 2 == 0 else BTN_CR)
                    # Action & Fire
                    if p % 32 < 4:
                        btns |= BTN_A
                    if p % 24 < 4:
                        btns |= BTN_Z

                    if math.hypot(x - last_pos[0], z - last_pos[2]) < 0.8:
                        stuck_cnt += 1
                    else:
                        stuck_cnt = 0
                    last_pos = (x, y, z)

                    if p - last_log >= 250:
                        print(f"  [p={p:5d}] wi={wi:3d}/{len(wps)} pos=({x:5.1f},{y:5.1f},{z:5.1f}) tgt=({tx},{ty},{tz}) d={dist:4.1f} hp={s['hp']:3d} w={s['wp']:#x} ex={exp_sum} stk={stuck_cnt}", flush=True)
                        last_log = p

                    if stuck_cnt > 140:
                        print(f"  [STUCK_SKIP] p={p} wi={wi} pos=({x:.1f},{y:.1f},{z:.1f}) tgt=({tx},{ty},{tz})", flush=True)
                        events.append(f"[STUCK_SKIP] p={p} wi={wi} @ ({x:.1f},{y:.1f},{z:.1f})")
                        stuck_cnt = 0
                        if wi + 1 < len(wps): wi += 1

            if p >= 14000:
                print(f"  [TIMEOUT] p={p} wi={wi}/{len(wps)}", flush=True)
                stp = 1

            record(p, btns, sx, sy)
            conn.sendall(f"{btns} {sx} {sy} 0 {stp}\n".encode("ascii"))
            if stp:
                break
    finally:
        f.close(); conn.close(); srv.close()
        proc.terminate()
        try: proc.wait(timeout=5)
        except subprocess.TimeoutExpired: proc.kill()

    (QA / "input_plugin/ep1m1_v2_replay.txt").write_text("# Auto-recorded Ep1M1 dense A* replay (MITNC-1.0)\n" + "\n".join(rec) + "\n", encoding="ascii")
    (QA / "input_plugin/ep1m1_v2_result.json").write_text(json.dumps({
        "cleared": cleared, "max_wi": max_wi, "total_wps": len(wps), "events": events[:80], "replay_lines": len(rec)
    }, indent=2), encoding="utf-8")
    print(f"[DONE v2] cleared={cleared} max_wi={max_wi}/{len(wps)} wp_mask={last_wp:#x} exp_sum={last_ex} replay_lines={len(rec)}")


if __name__ == "__main__":
    main()
