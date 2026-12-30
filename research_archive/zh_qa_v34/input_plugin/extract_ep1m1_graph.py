"""Extract Ep1M1 MARSH live collision/trigger voxels (0x80152400) + active entities (0x801E856C)
straight from unmodified v3.4-candidate RDRAM via mupen64plus-input-live.dll!

Zero ROM modification, zero cheats, strictly 127.0.0.1 loopback.
"""
import json
import os
import shutil
import socket
import struct
import subprocess
from collections import Counter
from pathlib import Path

EXE = r"X:\AGENT_SCRATCH\m64p_test\m64p_bin\mupen64plus-ui-console.exe"
CFG = r"X:\AGENT_SCRATCH\m64p_test\cfg"
BIN = r"X:\AGENT_SCRATCH\m64p_test\m64p_bin"
DLL = r"X:\AGENT_SCRATCH\input_plugin\mupen64plus-input-live.dll"
SCR = Path(r"X:\AGENT_SCRATCH\live_qa")
ROM = Path(r"X:\AGENT_SCRATCH\headless_qa\v34_unmodified.z64")


def read_mem(conn, f, va: int, length: int) -> bytes:
    out = bytearray()
    cur = va
    rem = length
    while rem > 0:
        chunk = min(rem, 2048)
        conn.sendall(f"READ {cur:x} {chunk}\n".encode("ascii"))
        hx = f.readline().strip()
        out.extend(bytes.fromhex(hx))
        cur += chunk
        rem -= chunk
        if rem > 0:
            # Consume next poll packet by sending neutral hold
            conn.sendall(b"0 0 0 0 0\n")
            _ = f.readline()
    return bytes(out)


def main():
    sav_dir = SCR / "mpk_dump"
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
    env["M64P_LIVE_DUMP"] = "ep:0x801ED314:u16,ms:0x801ED312:u16,x:0x801ED1F4:f32,y:0x801ED1F8:f32,z:0x801ED1FC:f32"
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
    conn.settimeout(20.0)
    f = conn.makefile("r", encoding="ascii")

    try:
        for line in f:
            s = json.loads(line)
            p = s["p"]
            btns = 0
            if 850 <= p < 875 or 1050 <= p < 1075 or 1450 <= p < 1475 or 1650 <= p < 1675 or 1920 <= p < 1945:
                btns = 0x0080
            if p == 2080:
                print(f"[IN Ep1M1] spawn=({s['x']}, {s['y']}, {s['z']})", flush=True)
                # Read 0x80152400..0x80152400 + 27000 (header) + more! Actually check how big grid is:
                # 30*10*30 = 9000 entries * 3 B = 27000 B (0x6978)!
                # Read up to 0x80168000 (90 KB) -> covers full trigger voxel pool too!
                base = 0x80152400
                grid_hdr = read_mem(conn, f, base, 27000)
                conn.sendall(b"0 0 0 0 0\n"); _ = f.readline()
                # Also dump active entity table 0x801E856C (32 * 24 = 768 B)
                ents_raw = read_mem(conn, f, 0x801E856C, 768)
                conn.sendall(b"0 0 0 0 0\n"); _ = f.readline()
                # Scan 0x80152400..0x80168000 for max referenced offset
                offsets = set()
                for idx in range(9000):
                    off = (grid_hdr[idx*3] << 16) | (grid_hdr[idx*3+1] << 8) | grid_hdr[idx*3+2]
                    if 27000 <= off < 0x40000:
                        offsets.add(off)
                max_off = max(offsets) if offsets else 27000
                print(f"  unique block offsets={len(offsets)}, max_off=0x{max_off:x}", flush=True)
                pool = read_mem(conn, f, base + 27000, min(max_off - 27000 + 512, 0x30000))
                full = grid_hdr + pool

                # Parse all trigger voxels!
                voxels = []
                types = Counter()
                exits = []
                for bz in range(30):
                    for by in range(10):
                        for bx in range(30):
                            idx = bx + 30 * by + 300 * bz
                            off = (full[idx*3] << 16) | (full[idx*3+1] << 8) | full[idx*3+2]
                            if off < 27000 or off >= len(full) - 5:
                                continue
                            q = off
                            while q < len(full) - 5:
                                vx = full[q]
                                if vx == 0xFF:
                                    break
                                vy, vz, ct, ca = full[q+1], full[q+2], full[q+3], full[q+4]
                                wx, wy, wz = bx*100 + vx, by*100 + vy, bz*100 + vz
                                voxels.append((wx, wy, wz, ct, ca))
                                types[ct] += 1
                                if ct == 5:
                                    exits.append((wx, wy, wz, ca))
                                q += 5
                print(f"  TOTAL trigger voxels={len(voxels)}, top types={types.most_common(12)}", flush=True)
                print(f"  EXIT TRIGGERS (type==5): {exits}", flush=True)

                ents = []
                for i in range(32):
                    et, ef = struct.unpack_from(">HH", ents_raw, i * 24)
                    ex, ey, ez = struct.unpack_from(">fff", ents_raw, i * 24 + 4)
                    if et != 0:
                        ents.append({"i": i, "type": et, "flag": ef, "x": round(ex, 1), "y": round(ey, 1), "z": round(ez, 1)})
                print(f"  ACTIVE ENTITIES (unk_801E856C): {len(ents)}", flush=True)
                for e in ents:
                    print(f"    {e}", flush=True)

                Path(SCR / "ep1m1_map_dump.json").write_text(json.dumps({
                    "spawn": s, "types": dict(types), "exits": exits, "voxels": voxels, "entities": ents
                }, indent=2))
                conn.sendall(b"0 0 0 0 1\n")
                break
            conn.sendall(f"{btns} 0 0 0 0\n".encode("ascii"))
    finally:
        f.close(); conn.close(); srv.close()
        proc.terminate()
        try: proc.wait(timeout=5)
        except subprocess.TimeoutExpired: proc.kill()


if __name__ == "__main__":
    main()
