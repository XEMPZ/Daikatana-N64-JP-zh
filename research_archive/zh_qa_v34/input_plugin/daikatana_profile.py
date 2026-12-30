"""Daikatana (JP) N64-specific QA adapter layered on top of n64_live_client.py.

Keeps ALL game-specific memory addresses, telemetry watch specs, voxel grid decoders,
and stage-navigation knowledge isolated from the reusable Mupen64Plus plugin core.

License: MITNC-1.0
"""
from __future__ import annotations

import heapq
import math
from typing import Iterable

# Verified RDRAM addresses from decompiled.c (JP ROM 0350)
VA_GAME_STATE    = 0x801D8518  # u32: 1 = stage clear
VA_ACTIVE_ENTS   = 0x801E856C  # 32 x 24 B: active pickups/items
VA_VOXEL_GRID    = 0x80152400  # 30x10x30 x 3 B offsets + 5 B voxel entries
VA_STAGING_SAVE  = 0x801ECC6C  # ContPak staging struct populated by sub_801AC9F0()
VA_PLAYER_FLAGS  = 0x801ED1DC  # i32: <0 means dead
VA_WEAPONS_MASK  = 0x801ED1E0  # u32: bit 0=Katana, bit 5=Ion Blaster
VA_POS_X         = 0x801ED1F4  # f32
VA_POS_Y         = 0x801ED1F8  # f32
VA_POS_Z         = 0x801ED1FC  # f32
VA_PITCH         = 0x801ED218  # f32 (deg, 90=level)
VA_YAW           = 0x801ED21C  # f32 (deg, fwd=(-sin(yaw), -cos(yaw)))
VA_HP            = 0x801ED250  # u16
VA_EXP_STAGING   = 0x801ED252  # u16 (copied to 0x801ECC6E by sub_801AC9F0)
VA_SKILLS_BASE   = 0x801ED254  # u16[5]: VIT, ATK, SPD, ACR, PWR
VA_SKILL_EXP     = 0x801ED25E  # u16[5]
VA_EQUIPPED_WP   = 0x801ED26C  # u16
VA_EXP_SPARE     = 0x801ED270  # u16 (copied to 0x801ECC86)
VA_AMMO_BASE     = 0x801ED29C  # u8[22]
VA_SWITCH_FLAGS  = 0x801ED2B8  # u32
VA_MISSION       = 0x801ED312  # u16 (0..5)
VA_EPISODE       = 0x801ED314  # u16 (0..3)

# Cell types in 0x80152400 voxel grid (sub_8023AEB4 / sub_80238864)
CELL_SOLID = 0
CELL_EXIT  = 5
CELL_EP1M1_TRIGGER_A = 16  # loc_802B2970
CELL_EP1M1_TRIGGER_B = 17  # sub_802B38B8

DEFAULT_WATCH_SPEC = ",".join([
    f"ep:{VA_EPISODE:#x}:u16",
    f"ms:{VA_MISSION:#x}:u16",
    f"st:{VA_GAME_STATE:#x}:u32",
    f"fl:{VA_PLAYER_FLAGS:#x}:i32",
    f"wp:{VA_WEAPONS_MASK:#x}:u32",
    f"sw:{VA_SWITCH_FLAGS:#x}:u32",
    f"x:{VA_POS_X:#x}:f32",
    f"y:{VA_POS_Y:#x}:f32",
    f"z:{VA_POS_Z:#x}:f32",
    f"ya:{VA_YAW:#x}:f32",
    f"hp:{VA_HP:#x}:u16",
    f"sv:{VA_SKILLS_BASE:#x}:u16",
    f"sa:{VA_SKILLS_BASE+2:#x}:u16",
    f"ss:{VA_SKILLS_BASE+4:#x}:u16",
    f"sc:{VA_SKILLS_BASE+6:#x}:u16",
    f"sp:{VA_SKILLS_BASE+8:#x}:u16",
    f"eq:{VA_EQUIPPED_WP:#x}:u16",
    f"e1:{VA_EXP_STAGING:#x}:u16",
    f"e2:{VA_EXP_SPARE:#x}:u16",
])


def parse_voxel_grid(raw: bytes) -> list[tuple[int, int, int, int, int]]:
    """Decode sub_8023AEB4 30x10x30 voxel pool into (wx, wy, wz, cell_type, cell_arg)."""
    out = []
    for bz in range(30):
        for by in range(10):
            for bx in range(30):
                idx = bx + 30 * by + 300 * bz
                off = (raw[idx * 3] << 16) | (raw[idx * 3 + 1] << 8) | raw[idx * 3 + 2]
                if off < 27000 or off >= len(raw) - 5:
                    continue
                q = off
                while q < len(raw) - 5:
                    vx = raw[q]
                    if vx == 0xFF:
                        break
                    out.append((bx * 100 + vx, by * 100 + raw[q + 1], bz * 100 + raw[q + 2], raw[q + 3], raw[q + 4]))
                    q += 5
    return out


def astar_standable(
    voxels: Iterable[tuple[int, int, int, int, int]],
    start_grid: tuple[int, int, int],
    goals: set[tuple[int, int, int]],
    *,
    max_climb: int = 1,
    max_drop: int = 4,
) -> list[tuple[int, int, int, int, int]] | None:
    """3D A* over proven standable floor rule: solid(x,y,z) AND headroom=1 (y+20 not solid ct==0)."""
    solid = {(wx // 20, wy // 20, wz // 20): (ct, ca) for wx, wy, wz, ct, ca in voxels}

    def ok(gx: int, gy: int, gz: int) -> bool:
        if (gx, gy, gz) not in solid:
            return False
        s1 = solid.get((gx, gy + 1, gz))
        return not (s1 is not None and s1[0] == CELL_SOLID)

    pq = [(0, start_grid)]
    prev: dict[tuple[int, int, int], tuple[int, int, int] | None] = {start_grid: None}
    cost = {start_grid: 0}
    while pq:
        c, cur = heapq.heappop(pq)
        if cur in goals:
            path = []
            node = cur
            while node is not None:
                ct, ca = solid.get(node, (0, 0))
                path.append((node[0] * 20 + 10, node[1] * 20, node[2] * 20 + 10, ct, ca))
                node = prev[node]
            return list(reversed(path))
        cx, cy, cz = cur
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            for dy in range(-max_drop, max_climb + 1):
                nxt = (cx + dx, cy + dy, cz + dz)
                if nxt not in solid:
                    continue
                if nxt not in goals and not ok(*nxt):
                    continue
                nc = c + 1 + abs(dy) * 3
                if nc < cost.get(nxt, 10**9):
                    cost[nxt] = nc
                    prev[nxt] = cur
                    heapq.heappush(pq, (nc, nxt))
    return None


def steering_sx(cur_x: float, cur_z: float, cur_yaw: float, tgt_x: float, tgt_z: float) -> tuple[int, float]:
    """Proportional yaw controller for Daikatana's calibrated forward vector (-sin(yaw), -cos(yaw))."""
    dx, dz = tgt_x - cur_x, tgt_z - cur_z
    tgt_yaw = math.degrees(math.atan2(-dx, -dz)) % 360.0
    err = (tgt_yaw - cur_yaw + 180.0) % 360.0 - 180.0
    sx = int(max(-68, min(68, -err * 1.6))) if abs(err) > 4.0 else 0
    return sx, err
