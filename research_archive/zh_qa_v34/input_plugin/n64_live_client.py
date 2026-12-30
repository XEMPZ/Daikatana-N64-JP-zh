"""Generic, game-agnostic Python client for mupen64plus-input-live.dll & mupen64plus-input-script.dll.

Contains ZERO game-specific memory addresses, coordinates, or heuristics.
Can be reused directly for ANY N64 localization QA project.

License: MITNC-1.0
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

# Standard N64 controller button bitmasks (Mupen64Plus BUTTONS.Value low 16 bits)
BTN_DR = 1 << 0
BTN_DL = 1 << 1
BTN_DD = 1 << 2
BTN_DU = 1 << 3
BTN_START = 1 << 4
BTN_Z = 1 << 5
BTN_B = 1 << 6
BTN_A = 1 << 7
BTN_CR = 1 << 8
BTN_CL = 1 << 9
BTN_CD = 1 << 10
BTN_CU = 1 << 11
BTN_R = 1 << 12
BTN_L = 1 << 13


@dataclass
class M64PEnv:
    exe: str
    config_dir: str
    data_dir: str
    plugin_dir: str
    live_dll: str
    script_dll: str


@contextmanager
def open_live_session(
    m64p: M64PEnv,
    rom_ascii_path: Path,
    save_dir: Path,
    watch_spec: str,
    *,
    every: int = 2,
    pak: int = 2,
    resolution: str = "320x240",
    disable_extra_mem: bool = False,
    allow_debug_seed: bool = False,
    log_path: Path | None = None,
    sshot_dir: Path | None = None,
    timeout: float = 15.0,
) -> Iterator[tuple["LiveSession", subprocess.Popen]]:
    """Launch Mupen64Plus headlessly in the background connected over 127.0.0.1 loopback TCP."""
    save_dir.mkdir(parents=True, exist_ok=True)
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    port = srv.getsockname()[1]
    srv.listen(1)
    srv.settimeout(timeout)

    env = os.environ.copy()
    env["M64P_LIVE_PORT"] = str(port)
    env["M64P_LIVE_EVERY"] = str(every)
    env["M64P_LIVE_DUMP"] = watch_spec
    env["M64P_INPUT_PAK"] = str(pak)
    if allow_debug_seed:
        env["M64P_LIVE_ALLOW_DEBUG_SEED"] = "1"
    if log_path is not None:
        env["M64P_LIVE_LOG"] = str(log_path)

    cmd = [
        m64p.exe,
        "--configdir", m64p.config_dir,
        "--datadir", m64p.data_dir,
        "--plugindir", m64p.plugin_dir,
        "--windowed", "--resolution", resolution,
        "--noosd", "--nosaveoptions", "--nospeedlimit",
        "--audio", "dummy",
        "--input", m64p.live_dll,
        "--gfx", "mupen64plus-video-glide64mk2.dll",
        "--rsp", "mupen64plus-rsp-hle.dll",
        "--emumode", "2",
        "--set", f"Core[SaveSRAMPath]={save_dir}",
        "--set", f"Core[DisableExtraMem]={'True' if disable_extra_mem else 'False'}",
    ]
    if sshot_dir is not None:
        sshot_dir.mkdir(parents=True, exist_ok=True)
        cmd += ["--sshotdir", str(sshot_dir)]
    cmd.append(str(rom_ascii_path))

    proc = subprocess.Popen(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    conn = None
    try:
        conn, _ = srv.accept()
        conn.settimeout(timeout)
        yield LiveSession(conn), proc
    finally:
        if conn is not None:
            try:
                conn.close()
            except OSError:
                pass
        srv.close()
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


class LiveSession:
    """Line-oriented JSON telemetry + controller/memory protocol over loopback TCP."""

    def __init__(self, conn: socket.socket):
        self._conn = conn
        self._file = conn.makefile("r", encoding="ascii")

    def next_state(self) -> dict | None:
        line = self._file.readline()
        if not line:
            return None
        return json.loads(line)

    def send_input(self, btns: int = 0, sx: int = 0, sy: int = 0, *, stop: bool = False) -> None:
        self._conn.sendall(f"{int(btns) & 0xFFFF} {int(sx)} {int(sy)} 0 {1 if stop else 0}\n".encode("ascii"))

    def read_mem(self, va: int, length: int) -> bytes:
        """Read arbitrary guest RDRAM bytes (must be called after next_state() before send_input())."""
        out = bytearray()
        cur, rem = va, length
        while rem > 0:
            chunk = min(rem, 2048)
            self._conn.sendall(f"READ {cur:x} {chunk}\n".encode("ascii"))
            hx = self._file.readline().strip()
            out.extend(bytes.fromhex(hx))
            cur += chunk
            rem -= chunk
            if rem > 0:
                self.send_input(0, 0, 0)
                _ = self.next_state()
        return bytes(out)

    def debug_write_mem(self, va: int, data: bytes) -> str:
        """Debug-seed write (returns 'DENIED' unless M64P_LIVE_ALLOW_DEBUG_SEED=1)."""
        self._conn.sendall(f"WRITE {va:x} {data.hex()}\n".encode("ascii"))
        return self._file.readline().strip()
