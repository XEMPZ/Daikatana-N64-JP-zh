import os, shutil, struct, subprocess, sys
from pathlib import Path
from PIL import Image, ImageDraw
import numpy as np

sys.path.insert(0, r"D:\手簿软件研究\老游戏机理研究\汉化游戏研究\N64\zh_build")
from cic_crc import fix_n64_crc

V35_ROM = Path(r"D:\手簿软件研究\老游戏机理研究\汉化游戏研究\N64\zh_qa_v35\release_v35\Daikatana_JP_zh_v3.5.z64")
OUT_DIR = Path(r"D:\手簿软件研究\老游戏机理研究\汉化游戏研究\N64\zh_qa_v35\verify_shots")
OUT_DIR.mkdir(parents=True, exist_ok=True)
WORK = Path(r"C:\Users\evilbaby\.gemini\antigravity\brain\1fdc31f7-5a7e-46c8-8772-a8d146c1a11b\scratch\verify_v35")
WORK.mkdir(parents=True, exist_ok=True)
PLUG = Path(r"C:\Users\evilbaby\.gemini\antigravity\brain\1fdc31f7-5a7e-46c8-8772-a8d146c1a11b\scratch\repro_ra\plugins")
M64_DIR = Path(r"D:\手簿软件研究\老游戏机理研究\调试工具\mupen64plus-2.6.0\Release")
M64_EXE = M64_DIR / "mupen64plus-ui-console.exe"
RMG_DIR = Path(r"D:\手簿软件研究\老游戏机理研究\调试工具\RMG-v0.9.1")

base = V35_ROM.read_bytes()
v35_ascii = WORK / "v35.z64"
shutil.copy2(V35_ROM, v35_ascii)

def run_m64(tag, rom_p, gfx, rsp, shots, script_lines=None, extra_args=None):
    sd = WORK / f"sd_{tag}"
    if sd.exists():
        for p in sd.glob("*.png"): p.unlink()
    sd.mkdir(exist_ok=True)
    env = os.environ.copy()
    env["PATH"] = str(RMG_DIR) + ";" + str(M64_DIR) + ";" + env.get("PATH", "")
    inp = str(PLUG / "mupen64plus-input-sdl.dll")
    if script_lines is not None:
        sp = WORK / f"{tag}.txt"
        sp.write_text("\n".join(script_lines) + "\n", encoding="utf-8")
        env["M64P_INPUT_SCRIPT"] = str(sp)
        env["M64P_INPUT_PAK"] = "2"
        env["M64P_INPUT_PORT"] = "0"
        inp = str(PLUG / "mupen64plus-input-script.dll")
    cmd = [
        str(M64_EXE), "--nospeedlimit", "--noosd",
        "--gfx", str(PLUG / gfx),
        "--audio", "dummy",
        "--rsp", str(PLUG / rsp),
        "--input", inp,
        "--sshotdir", str(sd),
        "--testshots", ",".join(str(x) for x in shots),
        "--resolution", "640x480",
        *(extra_args or []),
        str(rom_p),
    ]
    r = subprocess.run(cmd, cwd=str(M64_DIR), capture_output=True, timeout=60, env=env)
    pngs = sorted(sd.glob("*.png"))
    print(f"[{tag}] rc={r.returncode} pngs={[p.name for p in pngs]}")
    return pngs

def make_msg_qa_rom(ep, ms, msg_idx):
    """QA-only temp ROM: jumps into real 3D Game(ep, ms), triggers sub_80232AC4(msg_idx) once after frame 40."""
    rom = bytearray(base)
    # 1. Boot directly to Game(ep, ms) at 0x801ABFD8 (ROM 0x27FD8)
    o = 0x801ABFD8 - 0x80184000
    stub = [
        0x3C01801F,
        0x24020000 | ep, 0xA422D314,
        0x24020000 | ms, 0xA422D312,
        0x24020010, 0xA422D2DE,
        0x24024000, 0xA422D2E2,
        0x24028000, 0xA422D2E4,
        0x24022000, 0xA422D2E0,
        0x3C02801B,
        0x0C000000 | ((0x801A7DC0 >> 2) & 0x03FFFFFF),
        0x24443418,
        0x0C000000 | ((0x801AC990 >> 2) & 0x03FFFFFF),
        0x00000000,
        0x0C000000 | ((0x8022E758 >> 2) & 0x03FFFFFF),
        0x00000000,
    ]
    end_va = 0x801ABFD8 + len(stub) * 4
    stub += [0x08000000 | ((end_va >> 2) & 0x03FFFFFF), 0x00000000]
    for i, w in enumerate(stub):
        struct.pack_into(">I", rom, o + i * 4, w)

    # 2. One-shot hook at ROM 0x7022C (Game's `jal 0x8023352C`) -> free RDRAM 0x807F0000!
    # Wait: use 0x80184F20? No, safe unused Game pad? Put in RDRAM via init? Simplest: place at free Game tail?
    # Check 0x8022E758..0x8022E800? Better: put our 14-insn stub in unused ROM 0xFE8000? No, KSEG0 cached!
    # We have 0x807F0000? Check if 0x801B4C90..0x801B4CCC is free in Resident!
    # Actually 0x801B4CA0 is inside Resident RAM (zeroed/free in v3.5)! Better: write our tiny stub at 0x801B4CA0 (ROM 0x30CA0)!
    #Wait: check if 0x30CA0..0x30CE0 is all zeros in clean/v35!
    hook_va = 0x801AC060
    hook_off = hook_va - 0x80184000
    ctr_va = 0x801AC0D0
    ctr_off = ctr_va - 0x80184000
    struct.pack_into(">I", rom, ctr_off, 0)
    code = [
        0x27BDFFE8,
        0xAFBF0014,
        0x3C08801B,
        0x8D09C0D0,                          # lw $t1, -0x3F30($t0) -> 0x801AC0D0!
        0x240A000C,                          # fire at call #12
        0x152A0004,                          # bne $t1, $t2, -> 10
        0x252B0001,                          # $t3 = $t1 + 1
        0xAD0BC0D0,                          # sw $t3, -0x3F30($t0)
        0x0C000000 | ((0x80232AC4 >> 2) & 0x03FFFFFF),
        0x24040000 | (msg_idx & 0xFFFF),
        0x2D2C000C,                          # 10: sltiu $t4, $t1, 12
        0x11800002,                          # 11: beqz $t4, -> 14
        0x00000000,                          # 12: nop
        0xAD0BC0D0,                          # 13: sw $t3, -0x3F30($t0)
        0x0C000000 | ((0x8023352C >> 2) & 0x03FFFFFF), # 14: jal sub_8023352C
        0x00000000,                          # 15: nop
        0x8FBF0014,                          # 16: lw $ra, 20($sp)
        0x03E00008,                          # 17: jr $ra
        0x27BD0018,                          # 18: addiu $sp, $sp, 24
    ]
    assert 0x801ABFD8 + len(stub)*4 <= hook_va
    assert hook_off + len(code)*4 <= ctr_off
    for i, w in enumerate(code):
        struct.pack_into(">I", rom, hook_off + i * 4, w)
    # Replace `jal 0x8023352C` at ROM 0x7022C -> `jal hook_va`
    assert struct.unpack_from(">I", rom, 0x7022C)[0] == (0x0C000000 | ((0x8023352C >> 2) & 0x03FFFFFF))
    struct.pack_into(">I", rom, 0x7022C, 0x0C000000 | ((hook_va >> 2) & 0x03FFFFFF))
    fix_n64_crc(rom)
    out = WORK / f"msg_{ep}_{ms}_{msg_idx}.z64"
    out.write_bytes(rom)
    return out

# 1. Test ALL 10 in-game message stages (Ep1M1[05] turret room FIRST!)
msg_tests = [
    (0, 0, 5, "Ep1M1_05_Turret"),
    (0, 1, 0, "Ep1M2_00_Superfly"),
    (0, 2, 0, "Ep1M3_00_Password"),
    (0, 3, 0, "Ep1M4_00_Vault"),
    (1, 0, 0, "Ep2M1_00_Charon"),
    (1, 1, 0, "Ep2M2_00_Mikiko"),
    (2, 0, 3, "Ep3M1_03_Musild"),
    (2, 3, 4, "Ep3M4_04_Gharroth"),
    (3, 0, 9, "Ep4M1_09_Ratchet"),
    (3, 1, 5, "Ep4M2_05_Guard"),
]
msg_items = []
for ep, ms, mid, label in msg_tests:
    rp = make_msg_qa_rom(ep, ms, mid)
    pngs = run_m64(f"msg_{label}", rp, "mupen64plus-video-GLideN64.dll", "mupen64plus-rsp-hle.dll", [380])
    if pngs:
        dst = OUT_DIR / f"v35_{label}.png"
        shutil.copy2(pngs[0], dst)
        msg_items.append((label, dst))

# Save 10-stage in-game message verification grid!
tw, th = 480, 360
cols = 2
rows = (len(msg_items) + cols - 1) // cols
grid = Image.new("RGB", (cols * tw, rows * (th + 22)), (16, 16, 16))
dr = ImageDraw.Draw(grid)
for i, (lbl, p) in enumerate(msg_items):
    r, c = divmod(i, cols)
    grid.paste(Image.open(p).convert("RGB").resize((tw, th)), (c * tw, r * (th + 22) + 22))
    dr.text((c * tw + 6, r * (th + 22) + 4), lbl, fill=(255, 220, 80))
grid.save(OUT_DIR / "v35_all10_ingame_msgs_grid.png")
print("Saved v35_all10_ingame_msgs_grid.png")

# 2. Test Pause (0.75x!) across GLideN64, Glide64mk2, Rice, AND angrylion-plus!
play_pause = [
    "850 875 A 0 0",
    "1050 1075 A 0 0",
    "1450 1475 A 0 0",
    "1650 1675 A 0 0",
    "1920 1945 A 0 0",
    "2400 2425 START 0 0",
]
p_items = []
for lbl, gfx, rsp in [
    ("GLideN64_Pause", "mupen64plus-video-GLideN64.dll", "mupen64plus-rsp-hle.dll"),
    ("Glide64mk2_Pause", "mupen64plus-video-glide64mk2.dll", "mupen64plus-rsp-hle.dll"),
    ("Rice_Pause", "mupen64plus-video-rice.dll", "mupen64plus-rsp-hle.dll"),
    ("Angrylion_Pause", "mupen64plus-video-angrylion-plus.dll", "mupen64plus-rsp-cxd4.dll"),
]:
    pngs = run_m64(f"v35_{lbl}", v35_ascii, gfx, rsp, [1780], script_lines=play_pause)
    if pngs:
        p_items.append((lbl, pngs[0]))
# Also In-Game OPTION in GLideN64!
play_opt = play_pause + ["2500 2520 DU 0 0", "2550 2570 DU 0 0", "2600 2620 DU 0 0", "2660 2685 A 0 0"]
pngs = run_m64("v35_GL_InGame_Opt", v35_ascii, "mupen64plus-video-GLideN64.dll", "mupen64plus-rsp-hle.dll", [2050], script_lines=play_opt)
if pngs:
    p_items.append(("GLideN64_InGameOpt", pngs[0]))

# Also MainSelect -> OPTION -> 3D STICK SENSITIVITY (verify SLOW/FAST MODE_BELOW!)
sens_s = [
    "850 875 A 0 0", "1050 1075 A 0 0",
    "1450 1475 DD 0 0", "1520 1545 DD 0 0", "1600 1625 A 0 0", # OPTION
    "1700 1725 DD 0 0", "1760 1785 DD 0 0", "1820 1845 DD 0 0", "1880 1905 DD 0 0", # SENSITIVITY (row 4)
]
pngs = run_m64("v35_Opt_Sens", v35_ascii, "mupen64plus-video-GLideN64.dll", "mupen64plus-rsp-hle.dll", [1650, 1750], script_lines=sens_s)
for i, p in enumerate(pngs):
    p_items.append((f"Opt_Sens_{i}", p))

# Save Pause + Option + Sensitivity sheet
cols = 3
rows = (len(p_items) + cols - 1) // cols
g2 = Image.new("RGB", (cols * 640, rows * 504), (16, 16, 16))
d2 = ImageDraw.Draw(g2)
for i, (lbl, p) in enumerate(p_items):
    r, c = divmod(i, cols)
    g2.paste(Image.open(p).convert("RGB").resize((640, 480)), (c * 640, r * 504 + 24))
    d2.text((c * 640 + 8, r * 504 + 6), lbl, fill=(255, 220, 80))
g2.save(OUT_DIR / "v35_pause_opt_matrix.png")
print("Saved v35_pause_opt_matrix.png")

# 3. Verify Demo 05 & Demo 43 (zero shift regression!)
for did in [5, 16, 43]:
    rom = bytearray(base)
    o = 0x801ABFD8 - 0x80184000
    dst = [
        0x3C02801B, 0x3C01801F, 0x244433F8,
        0x0C000000 | ((0x801A7DC0 >> 2) & 0x03FFFFFF),
        0xA4220000 | (0xD310 & 0xFFFF), # wait exact off is -0x2CF0!
    ]
    # Exact: sh $t0, -0x2CF0($at)
    dst = [
        0x3C02801B, 0x3C01801F, 0x244433F8,
        0x24080000 | did,
        0x0C000000 | ((0x801A7DC0 >> 2) & 0x03FFFFFF),
        0xA428D310,
        0x0C000000 | ((0x8022EF24 >> 2) & 0x03FFFFFF),
        0x00000000,
    ]
    end_va = 0x801ABFD8 + len(dst) * 4
    dst += [0x08000000 | ((end_va >> 2) & 0x03FFFFFF), 0x00000000]
    for i, w in enumerate(dst):
        struct.pack_into(">I", rom, o + i * 4, w)
    fix_n64_crc(rom)
    drp = WORK / f"demo_{did}.z64"
    drp.write_bytes(rom)
    pngs = run_m64(f"v35_demo_{did}", drp, "mupen64plus-video-GLideN64.dll", "mupen64plus-rsp-hle.dll", [260])
    if pngs:
        shutil.copy2(pngs[0], OUT_DIR / f"v35_demo_{did:02d}.png")
print("ALL V3.5 VERIFICATION COMPLETE!")
