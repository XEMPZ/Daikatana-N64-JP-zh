import os, shutil, struct, subprocess, sys
from pathlib import Path
from PIL import Image, ImageDraw
sys.path.insert(0, r"D:\手簿软件研究\老游戏机理研究\汉化游戏研究\N64\zh_build")
from cic_crc import fix_n64_crc

V35 = Path(r"D:\手簿软件研究\老游戏机理研究\汉化游戏研究\N64\zh_qa_v35\release_v35\Daikatana_JP_zh_v3.5.z64")
OUT = Path(r"D:\手簿软件研究\老游戏机理研究\汉化游戏研究\N64\zh_qa_v35\verify_shots")
WORK = Path(r"C:\Users\evilbaby\.gemini\antigravity\brain\1fdc31f7-5a7e-46c8-8772-a8d146c1a11b\scratch\verify_v35_fin")
WORK.mkdir(parents=True, exist_ok=True)
PLUG = Path(r"C:\Users\evilbaby\.gemini\antigravity\brain\1fdc31f7-5a7e-46c8-8772-a8d146c1a11b\scratch\repro_ra\plugins")
M64_DIR = Path(r"D:\手簿软件研究\老游戏机理研究\调试工具\mupen64plus-2.6.0\Release")
M64_EXE = M64_DIR / "mupen64plus-ui-console.exe"
RMG_DIR = Path(r"D:\手簿软件研究\老游戏机理研究\调试工具\RMG-v0.9.1")

rom_a = WORK / "v35_fin.z64"
shutil.copy2(V35, rom_a)

def run_m64(tag, rom_p, script_lines, shots, extra_args=None):
    sd = WORK / f"sd_{tag}"
    if sd.exists():
        for p in sd.glob("*.png"): p.unlink()
    sd.mkdir(exist_ok=True)
    sp = WORK / f"{tag}.txt"
    sp.write_text("\n".join(script_lines) + "\n", encoding="utf-8")
    env = os.environ.copy()
    env["PATH"] = str(RMG_DIR) + ";" + str(M64_DIR) + ";" + env.get("PATH", "")
    env["M64P_INPUT_SCRIPT"] = str(sp)
    env["M64P_INPUT_PAK"] = "2"
    env["M64P_INPUT_PORT"] = "0"
    cmd = [
        str(M64_EXE), "--nospeedlimit", "--noosd",
        "--gfx", str(PLUG / "mupen64plus-video-GLideN64.dll"),
        "--audio", "dummy",
        "--rsp", str(PLUG / "mupen64plus-rsp-hle.dll"),
        "--input", str(PLUG / "mupen64plus-input-script.dll"),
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

play_pause = ["850 875 A 0 0", "1050 1075 A 0 0", "1450 1475 A 0 0", "1650 1675 A 0 0", "1920 1945 A 0 0", "2400 2425 START 0 0"]
play_opt = play_pause + ["2500 2520 DU 0 0", "2550 2570 DU 0 0", "2600 2620 DU 0 0", "2660 2685 A 0 0"]

p_p = run_m64("fin_pause", rom_a, play_pause, [1780])
p_o = run_m64("fin_opt", rom_a, play_opt, [2050])
p_4 = run_m64("fin_4mb_pause", rom_a, play_pause, [1780], ["--set", "Core[DisableExtraMem]=True"])

# Also verify Pause when Ep1M1[05] turret message was active? Just check final sheet!
items = [("v35_fin_Pause", p_p[0]), ("v35_fin_InGameOpt", p_o[0]), ("v35_fin_4MB_Pause", p_4[0])]
sheet = Image.new("RGB", (640 * 3, 504), (16, 16, 16))
dr = ImageDraw.Draw(sheet)
for i, (lbl, p) in enumerate(items):
    sheet.paste(Image.open(p).convert("RGB").resize((640, 480)), (i * 640, 24))
    dr.text((i * 640 + 8, 6), lbl, fill=(255, 220, 80))
sheet.save(OUT / "v35_final_check_sheet.png")
print("Saved v35_final_check_sheet.png")
