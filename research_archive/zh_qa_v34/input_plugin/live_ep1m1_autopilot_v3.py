"""v3 Closed-Loop Ep1M1 MARSH Explorer & Combat Runner using mupen64plus-input-live.dll!

Follows true-floor headroom=1 A* route (ep1m1_full_route.json: p1 -> p2 -> p3),
tracking live player position, yaw, HP, weapons bitmask, switches (0x801ED2B8),
skill EXP fields (0x801ED25E..66, 0x801ED270), and stage-clear state (0x801D8518).

100% UNMODIFIED v3.4-candidate! ZERO cheats! ZERO ROM patches! ZERO focus stealing!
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
BTN_B = 1 << 6
BTN_CU = 1 << 11
BTN_CL = 1 << 9
BTN_CR = 1 << 8

WATCH = ",".join([
    "ep:0x801ED314:u16", "ms:0x801ED312:u16", "st:0x801D8518:u32",
    "fl:0x801ED1DC:i32", "wp:0x801ED1E0:u32", "sw:0x801ED2B8:u32",
    "x:0x801ED1F4:f32", "y:0x801ED1F8:f32", "z:0x801ED1FC:f32",
    "ya:0x801ED21C:f32",
    "hp:0x801ED250:u16", "ar:0x801ED252:u16",
    "ev:0x801ED25E:u16", "ea:0x801ED260:u16", "es:0x801ED262:u16", "ec:0x801ED264:u16", "epw:0x801ED266:u16",
    "eq:0x801ED26C:u16", "ex:0x801ED270:u16",
    "am5:0x801ED2A1:u8", "am1:0x801ED29D:u8", "am2:0x801ED29E:u8", "am3:0x801ED29F:u8", "am4:0x801ED2A0:u8",
])


def norm_deg(a: float) -> float:
    while a > 180.0: a -= 360.0
    while a < -180.0: a += 360.0
    return a


def main():
    rt = json.loads((SCR / "ep1m1_v4_route.json").read_text())
    wps = [tuple(p[:3]) for p in rt["leg1"]] + [(769, 260, 851)] + [tuple(p[:3]) for p in rt["leg2"][1:]] + [tuple(p[:3]) for p in rt["leg3"][1:]] + [tuple(p[:3]) for p in rt["leg4"]]
    print(f"[ROUTE v4] {len(wps)} waypoints (l1={len(rt['leg1'])}, l2={len(rt['leg2'])}, l3={len(rt['leg3'])}, l4={len(rt['leg4'])})", flush=True)

    sav_dir = SCR / "mpk_auto3"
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

    wi = 1; max_wi = 0; stuck = 0; last_pos = (0, 0, 0); last_log = 0; equipped_ion = False
    last_wp = 1; last_sw = 0; last_hp = 100; last_ex = 0; last_am5 = 0; last_st = 0; last_eq = 0
    stuck_anchor = (0.0, 0.0)
    stuck_anchor_p = 2060
    events = []; rec = []; last_cmd = None; run_s = 0; cleared = False
    max_pos_x = 822.0; min_pos_x = 822.0; min_pos_z = 924.0; min_pos_y = 300.0
    traj = []

    def record(p, b, x, y):
        nonlocal last_cmd, run_s
        c = (b, x, y)
        if c != last_cmd:
            if last_cmd is not None and last_cmd != (0, 0, 0):
                rec.append(f"{run_s} {p} 0x{last_cmd[0]:04x} {last_cmd[1]} {last_cmd[2]}")
            last_cmd = c; run_s = p

    try:
        for line in f:
            s = json.loads(line)
            p = s["p"]
            btns = 0; sx = 0; sy = 0; stp = 0

            if 850 <= p < 875 or 1050 <= p < 1075 or 1450 <= p < 1475 or 1650 <= p < 1675 or 1920 <= p < 1945:
                btns = BTN_A
            elif p >= 2060:
                x, y, z, ya = s["x"], s["y"], s["z"], s["ya"]
                max_pos_x = max(max_pos_x, x); min_pos_x = min(min_pos_x, x)
                min_pos_z = min(min_pos_z, z); min_pos_y = min(min_pos_y, y)
                if p % 100 == 0:
                    traj.append((p, round(x,1), round(y,1), round(z,1), s["hp"], s["wp"], s["am5"]))
                if s["wp"] != last_wp:
                    ev = f"[PICKUP] p={p} wp {last_wp:#x}->{s['wp']:#x} eq={s['eq']} am={s['am1']},{s['am2']},{s['am3']},{s['am4']},{s['am5']} @ ({x:.1f},{y:.1f},{z:.1f})"
                    print(" ", ev, flush=True); events.append(ev); last_wp = s["wp"]
                if s["eq"] != last_eq:
                    print(f"  [EQUIP] p={p} eq {last_eq}->{s['eq']}", flush=True)
                    last_eq = s["eq"]
                if s["sw"] != last_sw:
                    ev = f"[SWITCH] p={p} sw {last_sw:#x}->{s['sw']:#x} @ ({x:.1f},{y:.1f},{z:.1f})"
                    print(" ", ev, flush=True); events.append(ev); last_sw = s["sw"]
                if s["am5"] != last_am5:
                    if last_am5 == 0 or s["am5"] > last_am5:
                        print(f"  [AMMO5] p={p} {last_am5}->{s['am5']}", flush=True)
                    last_am5 = s["am5"]
                ex_sum = s["ex"] + s["ev"] + s["ea"] + s["es"] + s["ec"] + s["epw"]
                if ex_sum != last_ex:
                    ev = f"[EXP!] p={p} sum={ex_sum} (ev={s['ev']},ea={s['ea']},es={s['es']},ec={s['ec']},epw={s['epw']},ex={s['ex']})"
                    print(" ", ev, flush=True); events.append(ev); last_ex = ex_sum
                if s["st"] != last_st:
                    ev = f"[STATE] p={p} st {last_st}->{s['st']} ep={s['ep']} ms={s['ms']} @ ({x:.1f},{y:.1f},{z:.1f})"
                    print(" ", ev, flush=True); events.append(ev); last_st = s["st"]
                    if s["st"] == 1:
                        cleared = True; stp = 1
                if s["fl"] < 0:
                    print(f"  [DEAD] p={p} wi={wi}/{len(wps)} @ ({x:.1f},{y:.1f},{z:.1f}) ex={ex_sum}", flush=True)
                    events.append(f"[DEAD] p={p} wi={wi} @ ({x:.1f},{y:.1f},{z:.1f})")
                    stp = 1
                if s["hp"] > last_hp:
                    print(f"  [HEAL] p={p} hp {last_hp}->{s['hp']}", flush=True)
                last_hp = s["hp"]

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
                    dist = math.hypot(dx, dz)
                    target_yaw = math.degrees(math.atan2(-dx, -dz)) % 360.0
                    err = norm_deg(target_yaw - ya)
                    if abs(err) > 4.0:
                        sx = int(max(-68, min(68, -err * 1.6)))
                    if abs(err) < 40.0:
                        btns |= BTN_CU
                    if ty - y > 10.0 or (stuck > 12 and stuck % 18 < 5):
                        btns |= BTN_R
                    if stuck > 32:
                        btns |= (BTN_CL if (stuck // 12) % 2 == 0 else BTN_CR)
                    # Press A aggressively near doors/switches
                    if p % 18 < 4:
                        btns |= BTN_A
                    # Switch to Ion Blaster naturally (D-Pad R = 1<<0) right after picking it up!
                    if (s["wp"] & 0x20) and not equipped_ion and s["eq"] == 0 and p % 40 < 4:
                        btns |= (1 << 0)  # DR quick-cycle weapon
                        if s["eq"] != 0: equipped_ion = True
                    # Fire aggressively to clear guards/frogs and earn real EXP!
                    if p % 14 < 5:
                        btns |= BTN_Z

                    # Anchor-based stuck detection (defeats ±1.0 unit oscillation!)
                    if math.hypot(x - stuck_anchor[0], z - stuck_anchor[1]) > 8.0:
                        stuck_anchor = (x, z)
                        stuck_anchor_p = p
                        stuck = 0
                    else:
                        stuck = p - stuck_anchor_p
                    last_pos = (x, y, z)
                    if p - last_log >= 250:
                        print(f"  [p={p:5d}] wi={wi:3d}/{len(wps)} pos=({x:5.1f},{y:5.1f},{z:5.1f}) tgt=({tx},{ty},{tz}) d={dist:4.1f} hp={s['hp']:3d} wp={s['wp']:#x} eq={s['eq']} ex={ex_sum} stk={stuck}", flush=True)
                        last_log = p
                    if stuck > 300:
                        print(f"  [STUCK] p={p} wi={wi} @ ({x:.1f},{y:.1f},{z:.1f}) tgt=({tx},{ty},{tz})", flush=True)
                        events.append(f"[STUCK] p={p} wi={wi} @ ({x:.1f},{y:.1f},{z:.1f})")
                        stuck_anchor = (x, z); stuck_anchor_p = p; stuck = 0
                        if wi + 1 < len(wps): wi += 1

            if p >= 20000:
                print(f"  [MAX_POLLS] p={p} wi={wi}/{len(wps)}", flush=True)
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

    (QA / "input_plugin/ep1m1_v3_replay.txt").write_text("# Auto-recorded Ep1M1 v3 natural replay (MITNC-1.0)\n" + "\n".join(rec) + "\n", encoding="ascii")
    (QA / "input_plugin/ep1m1_v3_result.json").write_text(json.dumps({
        "cleared": cleared, "max_wi": max_wi, "total_wps": len(wps),
        "bounds": {"min_x": min_pos_x, "max_x": max_pos_x, "min_z": min_pos_z, "min_y": min_pos_y},
        "final_wp_mask": hex(last_wp), "final_exp_sum": last_ex, "final_sw": hex(last_sw),
        "events": events, "trajectory_sample": traj, "replay_lines": len(rec),
    }, indent=2), encoding="utf-8")
    print(f"[DONE v3] cleared={cleared} max_wi={max_wi}/{len(wps)} wp={last_wp:#x} ex={last_ex} min_x={min_pos_x:.1f} min_z={min_pos_z:.1f} min_y={min_pos_y:.1f} replay={len(rec)}")


if __name__ == "__main__":
    main()
