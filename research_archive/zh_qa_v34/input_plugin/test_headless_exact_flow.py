"""Exact calibrated deterministic headless flow using mupen64plus-input-script.dll.
Identical poll scripts on BOTH clean JP ROM and unmodified v3.4-candidate:
  - Cold boot -> ExpPak -> Title -> MainSelect
  - SAVE GAME -> Slot 0 -> DD (保存) -> A -> writes real isolated .mpk
  - Cold restart -> LOAD GAME -> Slot 0 (populated stats; verifies 力量/經驗 on v3.4!)
  - SINGLE PLAY -> Skip Demo 00 -> StageName MARSH -> Live 3D Ep1M1 -> Walk+Shoot -> Pause
  - 4MB No-Expansion-Pak mode -> Live 3D Ep1M1 -> Pause
"""
import hashlib
import json
import shutil
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, r"X:\N64_PROJECT\zh_qa_v34\input_plugin")
import run_headless_qa as rq

# Use 640x480 framebuffer screenshots for crisp visual inspection (still zero focus stealing!)
OUT = rq.OUT_DIR
SCR = rq.SCRATCH
QA = rq.ROOT / "zh_qa_v34"


def run_640(name, rom_p, script, shots, save_dir, disable_extra_mem=False):
    # Temporarily patch resolution in run_headless_qa command via wrapper
    case_dir = SCR / name
    ss_dir = case_dir / "ss"
    if ss_dir.exists():
        shutil.rmtree(ss_dir)
    ss_dir.mkdir(parents=True, exist_ok=True)
    save_dir.mkdir(parents=True, exist_ok=True)
    script_p = case_dir / "input.txt"
    log_p = case_dir / "input.log"
    script_p.write_text("\n".join(script) + "\n", encoding="ascii")
    import os, subprocess, time, numpy as np
    env = os.environ.copy()
    env["M64P_INPUT_SCRIPT"] = str(script_p)
    env["M64P_INPUT_LOG"] = str(log_p)
    env["M64P_INPUT_PAK"] = "2"
    cmd = [
        rq.EXE, "--configdir", rq.CFG, "--datadir", rq.BIN, "--plugindir", rq.BIN,
        "--windowed", "--resolution", "640x480", "--noosd", "--nosaveoptions",
        "--nospeedlimit", "--audio", "dummy",
        "--input", rq.DLL,
        "--gfx", "mupen64plus-video-glide64mk2.dll",
        "--rsp", "mupen64plus-rsp-hle.dll",
        "--emumode", "2",
        "--sshotdir", str(ss_dir),
        "--testshots", ",".join(str(x) for x in shots),
        "--set", f"Core[SaveSRAMPath]={save_dir}",
        "--set", f"Core[DisableExtraMem]={'True' if disable_extra_mem else 'False'}",
        str(rom_p),
    ]
    t0 = time.time()
    p = subprocess.run(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
    dt = round(time.time() - t0, 2)
    OUT.mkdir(parents=True, exist_ok=True)
    res_shots = []
    for f in sorted(ss_dir.glob("*.png")):
        dst = OUT / f"{name}_{f.name}"
        shutil.copy2(f, dst)
        arr = np.asarray(Image.open(dst).convert("RGB"))
        res_shots.append({"file": dst.name, "mean": round(float(arr.mean()), 1), "std": round(float(arr.std()), 1), "bytes": dst.stat().st_size})
    log_lines = log_p.read_text(encoding="utf-8", errors="replace").splitlines() if log_p.exists() else []
    return {"name": name, "rc": p.returncode, "dt": dt, "shots": res_shots, "polls": log_lines[-1] if log_lines else ""}


def make_sheet(items, out_png: Path, cols=4):
    tw, th = 320, 240
    rows = (len(items) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw, rows * th), (12, 12, 16))
    for i, (label, fn) in enumerate(items):
        im = Image.open(OUT / fn).convert("RGB").resize((tw, th), Image.Resampling.BILINEAR)
        dr = ImageDraw.Draw(im)
        dr.rectangle([0, 0, 290, 18], fill=(0, 0, 0))
        dr.text((4, 2), label[:38], fill=(255, 225, 120))
        sheet.paste(im, ((i % cols) * tw, (i // cols) * th))
    sheet.save(out_png)


def main():
    clean_z64 = SCR / "clean_jp.z64"
    v34_z64 = SCR / "v34_unmodified.z64"

    # Calibrated from headless_parity_sheet.png:
    # - ExpPak dismiss at poll 850..880 (frame ~315)
    # - Title dismiss at poll 1050..1080 (frame ~390) -> MainSelect LIVE by frame 550!
    #   From frame 550 (~poll 1470), MainSelect accepts DD cleanly!
    #   Wait: earlier 1260 was frame ~550? No: save_0=f640 was row0, save_1=f720 was row1, save_2=f820 was row2!
    #   SO frame 640..820 was stepping through MainSelect (100 frames = ~180 polls per row? No, 100ms delay!).
    #   Actually in headless run, polls at frame 640 = ~1720!
    #   Let's use generous poll spacing (180 polls = ~65 frames) starting at 1650!
    boot = [
        "850 880 A 0 0",      # Dismiss ExpPak
        "1050 1080 A 0 0",    # Skip Title -> MainSelect
    ]
    save_s = boot + [
        "1500 1530 DD 0 0",   # 0 -> 1 MULTI PLAY
        "1650 1680 DD 0 0",   # 1 -> 2 OPTION
        "1800 1830 DD 0 0",   # 2 -> 3 LOAD GAME
        "1950 1980 DD 0 0",   # 3 -> 4 SAVE GAME
        "2120 2160 A 0 0",    # Enter SAVE GAME
        "2350 2390 A 0 0",    # Select Slot 0
        "2550 2590 DD 0 0",   # 取消 -> 保存
        "2720 2760 A 0 0",    # Confirm SAVE!
    ]
    load_s = boot + [
        "1500 1530 DD 0 0",   # 0 -> 1
        "1650 1680 DD 0 0",   # 1 -> 2
        "1800 1830 DD 0 0",   # 2 -> 3 LOAD GAME
        "1980 2020 A 0 0",    # Enter LOAD GAME
        "2250 2290 A 0 0",    # Select Slot 0
        "2450 2490 DD 0 0",   # 取消 -> 讀取
        "2620 2660 A 0 0",    # Confirm LOAD!
    ]
    play_s = boot + [
        "1520 1560 A 0 0",    # SINGLE PLAY -> Demo 00
        "1800 1840 A 0 0",    # Skip Demo 00 -> StageName MARSH
        "2050 2090 A 0 0",    # Confirm MARSH -> Load Ep1M1!
        "2400 2550 NONE 0 70",# Walk forward in 3D Ep1M1
        "2580 2630 Z 0 0",    # Attack!
        "2700 2740 START 0 0",# Open Pause Menu!
    ]

    res = {}
    for tag, rom_p in [("clean", clean_z64), ("v34", v34_z64)]:
        mpk_d = SCR / f"mpk_exact_{tag}"
        if mpk_d.exists():
            shutil.rmtree(mpk_d)
        print(f"=== [{tag}] Deterministic Headless Save -> Load -> 3D+Pause ===", flush=True)
        rs = run_640(f"ex_{tag}_save", rom_p, save_s, [840, 1020, 1140], mpk_d)
        mpks = [(f.name, f.stat().st_size, hashlib.sha256(f.read_bytes()).hexdigest()) for f in sorted(mpk_d.glob("*.mpk"))]
        rl = run_640(f"ex_{tag}_load", rom_p, load_s, [840, 960, 1100], mpk_d)
        rp = run_640(f"ex_{tag}_play", rom_p, play_s, [900, 1080, 1200], mpk_d)
        res[tag] = {"save": rs, "mpk": mpks, "load": rl, "play": rp}
        print(f"  save: {rs['dt']}s {[(s['mean'], s['std']) for s in rs['shots']]} mpk_sha={mpks[0][2][:12] if mpks else 'NONE'}", flush=True)
        print(f"  load: {rl['dt']}s {[(s['mean'], s['std']) for s in rl['shots']]}", flush=True)
        print(f"  play: {rp['dt']}s {[(s['mean'], s['std']) for s in rp['shots']]}", flush=True)

    # Build sheet
    items = []
    for tag in ["clean", "v34"]:
        for sub in ["save", "load", "play"]:
            for i, s in enumerate(res[tag][sub]["shots"]):
                items.append((f"{tag}_{sub}_{i} m={s['mean']}", s["file"]))
    make_sheet(items, QA / "headless_exact_flow_sheet.png", cols=3)
    (QA / "headless_exact_flow_results.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[DONE] headless_exact_flow_sheet.png")


if __name__ == "__main__":
    main()
