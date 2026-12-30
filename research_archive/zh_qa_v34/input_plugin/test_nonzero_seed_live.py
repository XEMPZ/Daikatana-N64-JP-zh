"""Clean non-zero EXP/stats ContPak Save -> Cold Restart -> Unmodified v3.4 Load!

ZERO ROM STUB! Uses the EXACT proven unmodified v3.4 MainSelect -> SAVE GAME flow:
  Step 1 (DEBUG_STATE_SEED=1): at poll 1700 (on MainSelect right before entering SAVE GAME),
         explicitly seeds non-zero player stats (VIT=4, ATK=3, SPD=5, ACR=2, PWR=6,
         0x801ED252=123, 0x801ED270=456, wp=0x21, eq=5, ep=0, ms=1) into live RDRAM,
         then drives normal SAVE GAME -> Slot 0 -> DD (保存) -> A to write isolated .mpk.
  Step 2 (READ-ONLY, zero writes, mupen64plus-input-script.dll): cold-restarts 100% unmodified
         v3.4-candidate, opens LOAD GAME, and captures 640x480 PNGs showing the populated
         non-zero status box + confirms 已讀取。!
"""
import hashlib
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, r"X:\N64_PROJECT\zh_qa_v34\input_plugin")
import run_headless_qa as rq
import test_headless_exact_flow as tf

SCR = rq.SCRATCH
QA = rq.ROOT / "zh_qa_v34"
DLL_LIVE = r"X:\AGENT_SCRATCH\input_plugin\mupen64plus-input-live.dll"

BTN_DD = 1 << 2
BTN_A = 1 << 7


def write_mem(conn, f, va: int, data: bytes) -> str:
    """Send WRITE and consume its exact OK/DENIED ack line (C plugin immediately loops to recv next cmd)."""
    conn.sendall(f"WRITE {va:x} {data.hex()}\n".encode("ascii"))
    return f.readline().strip()


def write_batch(conn, f, writes: list[tuple[int, bytes]]) -> list[str]:
    """Send multiple WRITE commands cleanly within a single poll exchange."""
    acks = []
    for va, data in writes:
        acks.append(write_mem(conn, f, va, data))
    return acks


def main():
    v34_rom = SCR / "v34_unmodified.z64"
    shutil.copy2(rq.V34_Z64, v34_rom)
    mpk_d = SCR / "mpk_nonzero_live"
    if mpk_d.exists():
        shutil.rmtree(mpk_d)
    mpk_d.mkdir(parents=True)

    # Step 1: DEBUG_STATE_SEED on unmodified v3.4 -> real SAVE GAME!
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    port = srv.getsockname()[1]
    srv.listen(1)
    srv.settimeout(15.0)

    env = os.environ.copy()
    env["M64P_LIVE_PORT"] = str(port)
    env["M64P_LIVE_EVERY"] = "1"
    env["M64P_LIVE_ALLOW_DEBUG_SEED"] = "1"
    env["M64P_INPUT_PAK"] = "2"
    env["M64P_LIVE_DUMP"] = "ep:0x801ED314:u16,ms:0x801ED312:u16,sv:0x801ED254:u16,sp:0x801ED25C:u16,e1:0x801ED252:u16,e2:0x801ED270:u16"

    proc = subprocess.Popen([
        rq.EXE, "--configdir", rq.CFG, "--datadir", rq.BIN, "--plugindir", rq.BIN,
        "--windowed", "--resolution", "640x480", "--noosd", "--nosaveoptions",
        "--nospeedlimit", "--audio", "dummy", "--input", DLL_LIVE,
        "--gfx", "mupen64plus-video-glide64mk2.dll", "--rsp", "mupen64plus-rsp-hle.dll",
        "--emumode", "2", "--set", f"Core[SaveSRAMPath]={mpk_d}", str(v34_rom),
    ], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    conn, _ = srv.accept()
    conn.settimeout(15.0)
    f = conn.makefile("r", encoding="ascii")

    seeded = False
    seed_acks = []
    seed_readback = None
    try:
        for line in f:
            s = json.loads(line)
            p = s["p"]
            btns = 0; stp = 0

            # Exact proven rt_v34_save sequence!
            if 850 <= p < 875 or 1050 <= p < 1075:
                btns = BTN_A
            elif 1450 <= p < 1475 or 1520 <= p < 1545 or 1590 <= p < 1615 or 1660 <= p < 1685:
                btns = BTN_DD
            elif p == 1710 and not seeded:
                # Seed realistic non-zero stats (strictly labeled DEBUG_STATE_SEED!)
                # 1-write-per-poll avoids any pipelining issue with JSON telemetry replies.
                seeded = True
                seed_acks.append(("ms_ep", write_mem(conn, f, 0x801ED312, struct.pack(">HH", 1, 0))))
            elif p == 1712:
                seed_acks.append(("exp_252", write_mem(conn, f, 0x801ED252, struct.pack(">H", 123))))
            elif p == 1714:
                seed_acks.append(("skills", write_mem(conn, f, 0x801ED254, struct.pack(">HHHHH", 4, 3, 5, 2, 6))))
            elif p == 1716:
                seed_acks.append(("eq", write_mem(conn, f, 0x801ED26C, struct.pack(">H", 5))))
            elif p == 1718:
                seed_acks.append(("exp_270", write_mem(conn, f, 0x801ED270, struct.pack(">H", 456))))
            elif p == 1720:
                seed_acks.append(("wp", write_mem(conn, f, 0x801ED1E0, struct.pack(">I", 0x21))))
            elif 1740 <= p < 1765:
                if p == 1740:
                    seed_readback = s
                btns = BTN_A
            elif 2050 <= p < 2080:
                btns = BTN_A   # Slot 0 -> dialog (default 取消)
            elif 2180 <= p < 2210:
                btns = BTN_DD  # 取消 -> 保存
            elif 2290 <= p < 2320:
                btns = BTN_A   # Confirm SAVE!
            elif p >= 2520:
                stp = 1

            conn.sendall(f"{btns} 0 0 0 {stp}\n".encode("ascii"))
            if stp:
                break
    finally:
        f.close(); conn.close(); srv.close()
        proc.terminate()
        try: proc.wait(timeout=5)
        except subprocess.TimeoutExpired: proc.kill()

    mpks = [(x.name, x.stat().st_size, hashlib.sha256(x.read_bytes()).hexdigest()) for x in sorted(mpk_d.glob("*.mpk"))]
    print(f"[STEP 1 DEBUG_STATE_SEED SAVE] acks={seed_acks} readback={seed_readback} mpk={mpks}", flush=True)

    # Step 2: 100% READ-ONLY cold restart on unmodified v3.4 using mupen64plus-input-script.dll!
    # Capture frame 1180 (unobstructed LOAD GAME list + full status box!) and 1320 (confirm dialog) and 1780 (已讀取。).
    load_s = [
        "850 875 A 0 0", "1050 1075 A 0 0",
        "1450 1475 DD 0 0", "1520 1545 DD 0 0", "1590 1615 DD 0 0",
        "1680 1705 A 0 0",     # Enter LOAD GAME -> shows populated non-zero Slot 0!
        "2050 2080 A 0 0",     # Select Slot 0
        "2180 2210 DD 0 0",    # 取消 -> 讀取
        "2290 2320 A 0 0",     # Confirm LOAD!
    ]
    rl = tf.run_640("nz_live_load", v34_rom, load_s, [1180, 1320, 1780], mpk_d)
    print(f"[STEP 2 UNMODIFIED v3.4 COLD LOAD] rc={rl['rc']} dt={rl['dt']}s shots={rl['shots']}", flush=True)

    (QA / "nonzero_exp_live_roundtrip.json").write_text(json.dumps({
        "mode": "DEBUG_STATE_SEED_ON_UNMODIFIED_V34_SAVE + READ_ONLY_UNMODIFIED_V34_COLD_LOAD",
        "seeded_values": {"ep": 0, "ms": 1, "VIT": 4, "ATK": 3, "SPD": 5, "ACR": 2, "PWR": 6, "addr_801ED252": 123, "addr_801ED270": 456, "wp": "0x21", "eq": 5},
        "seed_acks": seed_acks,
        "seed_readback_at_1740": seed_readback,
        "mpk": mpks,
        "step2_cold_load": rl,
    }, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
