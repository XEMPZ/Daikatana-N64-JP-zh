"""Headless Mupen64Plus 2.6.0 QA runner for REAL 3D gameplay across ALL 18 missions (Ep1M1..Ep4M6)
and the Ep4M6 StageName bug check.

NEVER modifies the shipped v3.1 ROM/IPS or release repo! Writes QA-only temp ROMs into scratch/stage_qa.
"""
import argparse
import os
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path
from PIL import Image
import numpy as np

sys.path.insert(0, r"X:\N64_PROJECT\zh_build")
from cic_crc import fix_n64_crc

V31_ROM = r"X:\N64_PROJECT\zh_build_v3\Daikatana_JP_zh_v3.1.z64"
M64_SRC = r"X:\AGENT_SCRATCH\m64p_test\m64p_bin"
CFG_SRC = r"X:\AGENT_SCRATCH\m64p_test\cfg"
QA_DIR = Path(r"X:\N64_PROJECT\zh_qa_v32")
OUT_DIR = QA_DIR / "shots"
TMP_DIR = Path(r"X:\AGENT_SCRATCH\m64p_tmp")
EXE = os.path.join(M64_SRC, "mupen64plus-ui-console.exe")

# All 18 real missions in Daikatana N64 (Ep1..3 have 4 missions each; Ep4 has 6 missions: M5 & M6!)
ALL_MISSIONS = [
    (0, 0, "Ep1M1_Marsh"),
    (0, 1, "Ep1M2_Solitary"),
    (0, 2, "Ep1M3_IceLab"),
    (0, 3, "Ep1M4_Vault"),
    (1, 0, "Ep2M1_Lemnos"),
    (1, 1, "Ep2M2_Catacombs"),
    (1, 2, "Ep2M3_Acropolis"),
    (1, 3, "Ep2M4_Parthenon"),
    (2, 0, "Ep3M1_PlagueVillage"),
    (2, 1, "Ep3M2_WyndraxTower"),
    (2, 2, "Ep3M3_NaharreTower"),
    (2, 3, "Ep3M4_GharrothCastle"),
    (3, 0, "Ep4M1_Alcatraz"),
    (3, 1, "Ep4M2_MishimaRes"),
    (3, 2, "Ep4M3_MishimaHide"),
    (3, 3, "Ep4M4_SealTraining"),
    (3, 4, "Ep4M5_ReactorA"),
    (3, 5, "Ep4M6_ReactorFinal"),
]

# Also check pre-stage/post-stage Demo ID table at 0x801B3464
def dump_demo_table(rom_bytes: bytes):
    off = 0x801B3464 - 0x80184000
    print("=== Demo Table 0x801B3464 (pre/post stage cutscenes) ===")
    for ep in range(4):
        row = struct.unpack_from("24b", rom_bytes, off + ep * 24)
        print(f"  Ep{ep+1}: pre={row[:6]}  (raw={list(row)})")


def make_direct_game_rom(base_rom: bytes, ep: int, ms: int, all_weapons: bool = True, inject_events=None) -> bytearray:
    """Jump straight from main loop entry (0x801ABFD8) into REAL 3D Game (0x8022E758)!"""
    rom = bytearray(base_rom)
    o = 0x801ABFD8 - 0x80184000
    stub = [
        0x3C01801F,                          # lui $at, 0x801F
        0x24020000 | (ep & 0xFFFF),
        0xA422D314,                          # word_801ED314 = ep
        0x24020000 | (ms & 0xFFFF),
        0xA422D312,                          # word_801ED312 = ms
        # Real default controller mappings (L=Jump, B=Weapon, A=Action, Z=Fire)
        0x24020010, 0xA422D2DE,              # JUMP = R? Wait: 0x0010 = R in N64!
        0x24024000, 0xA422D2E2,              # B = WEAPON SELECT
        0x24028000, 0xA422D2E4,              # A = ACTION
        0x24022000, 0xA422D2E0,              # Z = FIRE WEAPON
        # Set episode-appropriate starting HP/stats? Default init leaves 0x801ED1DC untouched
    ]
    if all_weapons:
        # Mirror official StageName cheat 0x8022EB94: dword_801ED1E0 |= 0x7EFFFEu, ammo=60
        stub += [
            0x8C23D1E0,                      # lw $v1, -0x2E20($at)
            0x3C02007E,
            0x3442FFFE,
            0x00621825,                      # or $v1, $v1, $v0
            0xAC23D1E0,
            0x2402003C,                      # 60 ammo
            0xA022D29C, 0xA022D29D, 0xA022D29E, 0xA022D29F,
            0xA022D2A0, 0xA022D2A1, 0xA022D2A2, 0xA022D2A3,
            0xA022D2A4, 0xA022D2A5, 0xA022D2A6, 0xA022D2A7,
            0xA022D2A8, 0xA022D2A9, 0xA022D2AA, 0xA022D2AB,
        ]
    # Load Game overlay (off_801B3418), call sub_801AC990(), call sub_8022E758()
    stub += [
        0x3C02801B,
        0x0C000000 | ((0x801A7DC0 >> 2) & 0x03FFFFFF),
        0x24443418,                          # off_801B3418 = Game
        0x0C000000 | ((0x801AC990 >> 2) & 0x03FFFFFF),
        0x00000000,
        0x0C000000 | ((0x8022E758 >> 2) & 0x03FFFFFF),
        0x00000000,
        0x08000000 | (((0x801ABFD8 + 0xA0) >> 2) & 0x03FFFFFF),  # park loop
        0x00000000,
    ]
    # Make sure we don't clobber anything past 0x801AC070! Wait check how big stub is:
    assert len(stub) * 4 <= 0x100, f"Stub too big: {len(stub)*4}B"
    # Fix loop target to end of stub
    stub[-2] = 0x08000000 | (((0x801ABFD8 + (len(stub) - 2) * 4) >> 2) & 0x03FFFFFF)
    # Wait: check 0x801AC060..0x801AC130! Place extended stub safely at 0x801ABFD8 ONLY if <= 0x88 bytes,
    # else jump from 0x801ABFD8 to free QA stub space? Actually simplify ammo loop!
    # Wait: compact loop saves 10 instructions -> fits easily in 0x801ABFD8..0x801AC05F!
    compact = [
        0x3C01801F,
        0x24020000 | (ep & 0xFFFF),
        0xA422D314,
        0x24020000 | (ms & 0xFFFF),
        0xA422D312,
        0x24020010, 0xA422D2DE,
        0x24024000, 0xA422D2E2,
        0x24028000, 0xA422D2E4,
        0x24022000, 0xA422D2E0,
    ]
    if all_weapons:
        compact += [
            0x8C23D1E0,
            0x3C02007E,
            0x3442FFFE,
            0x00621825,
            0xAC23D1E0,
            0x2402003C,          # 60 ammo
            0x2424D29C,          # $a0 = 0x801ED29C
            0x24050015,          # $a1 = 21 bytes
            # loop at idx = len(compact):
            0xA0820000,          # sb $v0, 0($a0)
            0x24A5FFFF,          # addiu $a1, $a1, -1
            0x14A0FFFD,          # bnez $a1, -3 (back to sb)
            0x24840001,          # addiu $a0, $a0, 1
        ]
    compact += [
        0x3C02801B,
        0x0C000000 | ((0x801A7DC0 >> 2) & 0x03FFFFFF),
        0x24443418,
        0x0C000000 | ((0x801AC990 >> 2) & 0x03FFFFFF),
        0x00000000,
        0x0C000000 | ((0x8022E758 >> 2) & 0x03FFFFFF),
        0x00000000,
        0x08000000,
        0x00000000,
    ]
    compact[-2] = 0x08000000 | (((0x801ABFD8 + (len(compact) - 2) * 4) >> 2) & 0x03FFFFFF)
    # 34 words = 136 bytes -> ends at 0x801AC060 (EXACTLY before 0x801AC060 MainSelect)!
    assert len(compact) * 4 <= (0x801AC060 - 0x801ABFD8), f"compact={len(compact)*4}B"
    for i, w in enumerate(compact):
        struct.pack_into(">I", rom, o + i * 4, w)

    if inject_events is not None:
        sys.path.insert(0, str(QA_DIR))
        import input_script_hook as ish
        ish.inject_input_script(rom, inject_events)

    fix_n64_crc(rom)
    return rom


def make_stagename_rom(base_rom: bytes, ep: int, ms: int) -> bytearray:
    rom = bytearray(base_rom)
    o = 0x801ABFD8 - 0x80184000
    stub = [
        0x3C01801F,
        0x24020000 | (ep & 0xFFFF),
        0xA422D314,
        0x24020000 | (ms & 0xFFFF),
        0xA422D312,
        0x3C02801B,
        0x0C000000 | ((0x801A7DC0 >> 2) & 0x03FFFFFF),
        0x244433D8,
        0x0C000000 | ((0x8022DD80 >> 2) & 0x03FFFFFF),
        0x00000000,
        0x08000000 | (((0x801ABFD8 + 40) >> 2) & 0x03FFFFFF),
        0x00000000,
    ]
    for i, w in enumerate(stub):
        struct.pack_into(">I", rom, o + i * 4, w)
    fix_n64_crc(rom)
    return rom


def run_shot(name: str, rom_bytes: bytearray, testshots: str, timeout: int = 45) -> dict:
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rom_p = TMP_DIR / f"{name}.z64"
    ss_dir = TMP_DIR / f"ss_{name}"
    if ss_dir.exists():
        shutil.rmtree(ss_dir)
    ss_dir.mkdir(parents=True, exist_ok=True)
    rom_p.write_bytes(rom_bytes)

    t0 = time.time()
    rc = 0
    err_tail = ""
    try:
        r = subprocess.run([
            EXE, "--configdir", CFG_SRC, "--datadir", M64_SRC, "--plugindir", M64_SRC,
            "--windowed", "--resolution", "640x480", "--noosd", "--nosaveoptions",
            "--nospeedlimit", "--audio", "dummy", "--input", "mupen64plus-input-sdl.dll",
            "--gfx", "mupen64plus-video-glide64mk2.dll", "--rsp", "mupen64plus-rsp-hle.dll",
            "--emumode", "2", "--sshotdir", str(ss_dir), "--testshots", testshots,
            str(rom_p),
        ], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=timeout)
        rc = r.returncode
        if rc != 0:
            err_tail = (r.stdout or "")[-300:]
    except subprocess.TimeoutExpired:
        rc = -1
        err_tail = "TIMEOUT"

    files = sorted(ss_dir.glob("*.png"))
    metrics = []
    for f in files:
        dst = OUT_DIR / f"{name}_{f.name}"
        shutil.copy2(f, dst)
        arr = np.asarray(Image.open(dst).convert("RGB"))
        metrics.append((dst.name, round(float(arr.mean()), 1), round(float(arr.std()), 1), dst.stat().st_size))
    dt = time.time() - t0
    ok = (rc == 0 and len(metrics) > 0 and any(m[2] > 12.0 for m in metrics))
    status = "PASS" if ok else "FAIL"
    print(f"[{status}] {name:24s} rc={rc:2d} dt={dt:4.1f}s shots={len(metrics)} metrics={[(m[1],m[2],m[3]) for m in metrics]} {err_tail}", flush=True)
    return {"name": name, "ok": ok, "rc": rc, "dt": round(dt, 1), "metrics": metrics}


def make_grid(png_paths: list[Path], out_png: Path, cols: int = 6):
    if not png_paths:
        return
    rows = (len(png_paths) + cols - 1) // cols
    tw, th = 320, 240
    sheet = Image.new("RGB", (cols * tw, rows * th), (15, 15, 20))
    from PIL import ImageDraw
    for i, p in enumerate(png_paths):
        im = Image.open(p).convert("RGB").resize((tw, th), Image.Resampling.BILINEAR)
        dr = ImageDraw.Draw(im)
        dr.rectangle([0, 0, 220, 20], fill=(0, 0, 0))
        dr.text((4, 3), p.stem[:32], fill=(255, 230, 120))
        sheet.paste(im, ((i % cols) * tw, (i // cols) * th))
    sheet.save(out_png)
    print(f"[Grid] Saved {out_png} ({len(png_paths)} images)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", default=V31_ROM)
    ap.add_argument("--mode", choices=["smoke", "all18", "stagename46", "pause", "all"], default="smoke")
    ap.add_argument("--shots", default="180,320")
    args = ap.parse_args()

    base = Path(args.rom).read_bytes()
    dump_demo_table(base)

    if args.mode in ("stagename46", "all"):
        run_shot("StageName_Ep4M6_check", make_stagename_rom(base, 3, 5), "150", timeout=35)

    if args.mode == "smoke":
        run_shot("Ep1M1_Marsh", make_direct_game_rom(base, 0, 0), "180,320", timeout=45)
        run_shot("Ep4M6_ReactorFinal", make_direct_game_rom(base, 3, 5), "180,320", timeout=45)

    if args.mode in ("all18", "all"):
        results = []
        last_pngs = []
        for ep, ms, nm in ALL_MISSIONS:
            res = run_shot(nm, make_direct_game_rom(base, ep, ms), args.shots, timeout=45)
            results.append(res)
            if res["metrics"]:
                last_pngs.append(OUT_DIR / res["metrics"][-1][0])
        passed = sum(1 for r in results if r["ok"])
        print(f"\n=== ALL 18 STAGES SUMMARY: {passed}/{len(results)} PASS ===")
        make_grid(last_pngs, QA_DIR / "all18_3d_grid.png", cols=6)

    if args.mode in ("pause", "all"):
        sys.path.insert(0, str(QA_DIR))
        import input_script_hook as ish
        # Open pause menu inside Ep1M1 after frame 140
        ev = [(140, 148, ish.BTN_START, 0, 0)]
        run_shot("Ep1M1_PauseCheck", make_direct_game_rom(base, 0, 0, inject_events=ev), "120,220", timeout=45)


if __name__ == "__main__":
    main()
