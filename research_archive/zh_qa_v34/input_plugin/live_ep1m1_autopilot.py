"""Autonomous CLOSED-LOOP Ep1M1 MARSH -> Ep1M2 SOLITARY player using mupen64plus-input-live.dll!

100% UNMODIFIED Daikatana_JP_zh_v3.4_candidate.z64!
ZERO ROM patches! ZERO cheats! ZERO focus stealing!
Uses REAL 3D BFS waypoints extracted from live Ep1M1 collision voxels (0x80152400) + proportional
yaw PID controller reading live (x, y, z, yaw, hp, wp, ex, st, ep, ms) over 127.0.0.1 loopback!
Also saves the complete recorded deterministic replay script so it can be replayed offline with
mupen64plus-input-script.dll!
"""
import json
import math
import os
import shutil
import socket
import subprocess
from collections import deque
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


def build_waypoints():
    d = json.loads((SCR / "ep1m1_map_dump.json").read_text())
    grid = {(wx // 20, wy // 20, wz // 20): (ct, ca) for wx, wy, wz, ct, ca in d["voxels"]}

    def bfs(start_w, goal_set, allow_types, max_drop=3, max_climb=2):
        sx, sy, sz = int(start_w[0]) // 20, int(start_w[1]) // 20, int(start_w[2]) // 20
        s_node = None
        for dy in (0, -1, -2, 1, -3):
            if (sx, sy + dy, sz) in grid:
                s_node = (sx, sy + dy, sz)
                break
        if not s_node:
            return None
        q = deque([s_node])
        prev = {s_node: None}
        while q:
            cx, cy, cz = q.popleft()
            if (cx, cy, cz) in goal_set:
                path = []
                cur = (cx, cy, cz)
                while cur is not None:
                    path.append((cur[0] * 20 + 10, cur[1] * 20, cur[2] * 20 + 10))
                    cur = prev[cur]
                return list(reversed(path))
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                for dy in range(-max_drop, max_climb + 1):
                    nxt = (cx + dx, cy + dy, cz + dz)
                    if nxt in prev or nxt not in grid:
                        continue
                    ct = grid[nxt][0]
                    if ct in allow_types or nxt in goal_set:
                        prev[nxt] = (cx, cy, cz)
                        q.append(nxt)
        return None

    # First go to Ion Blaster (769, 280, 851) -> floor (770, 260, 850)
    ion_g = {(760 // 20, y // 20, 840 // 20) for y in (240, 260, 280)}
    exit_g = {(x // 20, y // 20, z // 20) for x, y, z, _ in d["exits"]}
    all_t = tuple(range(256))
    p1 = bfs((822, 300, 924), ion_g, allow_types=all_t) or []
    p2 = bfs((770, 260, 850), exit_g, allow_types=(0, 5, 6, 16, 17)) or bfs((770, 260, 850), exit_g, allow_types=all_t)
    raw = (p1 + p2[1:]) if (p1 and p2) else (p2 or [])
    # Keep corner waypoints + start/end + height steps
    wps = []
    for i, pt in enumerate(raw):
        if i == 0 or i == len(raw) - 1:
            wps.append(pt)
            continue
        prev = wps[-1]
        if math.hypot(pt[0] - prev[0], pt[2] - prev[2]) >= 35 or abs(pt[1] - prev[1]) >= 20:
            # Also check direction change from previous
            wps.append(pt)
    print(f"[PATH] p1={len(p1)} p2={len(p2)} -> simplified {len(wps)} waypoints (first={wps[0]}, last={wps[-1]})", flush=True)
    # Check max climb step along raw path!
    climbs = [(raw[i], raw[i+1], raw[i+1][1]-raw[i][1]) for i in range(len(raw)-1) if raw[i+1][1]-raw[i][1] > 0]
    drops = [(raw[i], raw[i+1], raw[i+1][1]-raw[i][1]) for i in range(len(raw)-1) if raw[i+1][1]-raw[i][1] < -20]
    print(f"  climbs={len(climbs)} max_climb={max((c[2] for c in climbs), default=0)}  big_drops={len(drops)}", flush=True)
    return wps


def norm_deg(a: float) -> float:
    while a > 180.0: a -= 360.0
    while a < -180.0: a += 360.0
    return a


def main():
    wps = build_waypoints()
    sav_dir = SCR / "mpk_auto"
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

    wi = 0
    stuck_cnt = 0
    last_pos = (0.0, 0.0, 0.0)
    last_log = 0
    last_wp_mask = 1
    last_st = 0
    last_hp = 100
    last_ex = 0
    events = []
    rec_lines = []
    last_cmd = None
    run_start = 0

    def record(p, btns, sx, sy):
        nonlocal last_cmd, run_start
        cur = (btns, sx, sy)
        if cur != last_cmd:
            if last_cmd is not None and last_cmd != (0, 0, 0):
                rec_lines.append(f"{run_start} {p} 0x{last_cmd[0]:04x} {last_cmd[1]} {last_cmd[2]}")
            last_cmd = cur
            run_start = p

    cleared = False
    try:
        for line in f:
            s = json.loads(line)
            p = s["p"]
            btns = 0; sx = 0; sy = 0; stp = 0

            # Natural boot -> Ep1M1
            if 850 <= p < 875 or 1050 <= p < 1075 or 1450 <= p < 1475 or 1650 <= p < 1675 or 1920 <= p < 1945:
                btns = BTN_A
            elif p >= 2060:
                x, y, z, ya = s["x"], s["y"], s["z"], s["ya"]
                if s["wp"] != last_wp_mask:
                    ev = f"[PICKUP] poll={p} wp {last_wp_mask:#x}->{s['wp']:#x} @ ({x:.1f},{y:.1f},{z:.1f})"
                    print(" ", ev, flush=True); events.append(ev)
                    last_wp_mask = s["wp"]
                if s["hp"] != last_hp:
                    ev = f"[HP] poll={p} hp {last_hp}->{s['hp']} @ ({x:.1f},{y:.1f},{z:.1f})"
                    print(" ", ev, flush=True); events.append(ev)
                    last_hp = s["hp"]
                if s["ex"] != last_ex:
                    ev = f"[EXP] poll={p} ex {last_ex}->{s['ex']} @ ({x:.1f},{y:.1f},{z:.1f})"
                    print(" ", ev, flush=True); events.append(ev)
                    last_ex = s["ex"]
                if s["st"] != last_st:
                    ev = f"[STATE] poll={p} st {last_st}->{s['st']} ep={s['ep']} ms={s['ms']} @ ({x:.1f},{y:.1f},{z:.1f})"
                    print(" ", ev, flush=True); events.append(ev)
                    last_st = s["st"]
                    if s["st"] == 1:
                        cleared = True
                        print("  *** STAGE CLEARED NATURALLY! (st==1) ***", flush=True)
                        stp = 1
                if s["fl"] < 0:
                    ev = f"[DEAD] poll={p} @ ({x:.1f},{y:.1f},{z:.1f})"
                    print(" ", ev, flush=True); events.append(ev)
                    stp = 1

                if not stp and wi < len(wps):
                    tx, ty, tz = wps[wi]
                    dx, dz = tx - x, tz - z
                    dist = math.hypot(dx, dz)
                    if dist < 24.0:
                        wi += 1
                        stuck_cnt = 0
                        if wi >= len(wps):
                            print(f"  [REACHED FINAL WAYPOINT] poll={p} @ ({x:.1f},{y:.1f},{z:.1f}) st={s['st']}", flush=True)
                            stp = 1
                        else:
                            tx, ty, tz = wps[wi]
                            dx, dz = tx - x, tz - z
                            dist = math.hypot(dx, dz)

                    # Exact calibrated kinematics: forward = (-sin(yaw), -cos(yaw))
                    target_yaw = math.degrees(math.atan2(-dx, -dz)) % 360.0
                    err = norm_deg(target_yaw - ya)
                    # Turn LEFT (sx < 0) when err > 0; RIGHT (sx > 0) when err < 0
                    if abs(err) > 6.0:
                        sx = int(max(-65, min(65, -err * 1.4)))
                    else:
                        sx = int(max(-20, min(20, -err * 1.2)))
                    if abs(err) < 42.0:
                        btns |= BTN_CU
                    # Jump when target is higher or stuck!
                    if ty - y > 10.0 or (stuck_cnt > 12 and stuck_cnt % 16 < 5):
                        btns |= BTN_R
                    # Periodically press ACTION (open doors) and fire Z when walking
                    if p % 28 < 4:
                        btns |= BTN_A
                    if p % 20 < 4:
                        btns |= BTN_Z

                    # Track stuck detection
                    if math.hypot(x - last_pos[0], z - last_pos[2]) < 0.8:
                        stuck_cnt += 1
                    else:
                        stuck_cnt = 0
                    last_pos = (x, y, z)

                    if p - last_log >= 250:
                        print(f"  [p={p:5d}] wp={wi:2d}/{len(wps)} pos=({x:5.1f},{y:5.1f},{z:5.1f}) tgt=({tx},{ty},{tz}) d={dist:4.1f} yaw={ya:5.1f}->{target_yaw:5.1f} hp={s['hp']} w={s['wp']:#x} ex={s['ex']} stk={stuck_cnt}", flush=True)
                        last_log = p

                    if stuck_cnt > 110:
                        # Skip stuck recovery: strafe/back briefly
                        print(f"  [STUCK @ wp={wi}] pos=({x:.1f},{y:.1f},{z:.1f}) tgt=({tx},{ty},{tz}) -> advancing fallback", flush=True)
                        events.append(f"[STUCK] poll={p} wp={wi} pos=({x:.1f},{y:.1f},{z:.1f}) tgt=({tx},{ty},{tz})")
                        stuck_cnt = 0
                        if wi + 1 < len(wps):
                            wi += 1

            if p >= 12000:
                print(f"  [MAX POLLS] reached 12000 @ wp={wi}/{len(wps)}", flush=True)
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

    replay_p = QA / "input_plugin/ep1m1_recorded_replay.txt"
    replay_p.write_text("# Auto-recorded closed-loop Ep1M1 replay (MITNC-1.0)\n" + "\n".join(rec_lines) + "\n", encoding="ascii")
    res_p = QA / "input_plugin/ep1m1_autopilot_result.json"
    res_p.write_text(json.dumps({"cleared": cleared, "waypoints": wps, "final_wi": wi, "events": events, "replay_lines": len(rec_lines)}, indent=2), encoding="utf-8")
    print(f"[DONE] cleared={cleared} wi={wi}/{len(wps)} events={len(events)} replay_lines={len(rec_lines)}")


if __name__ == "__main__":
    main()
