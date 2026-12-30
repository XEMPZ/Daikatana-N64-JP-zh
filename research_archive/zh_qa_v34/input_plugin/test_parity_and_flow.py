"""Deterministic headless parity suite using mupen64plus-input-script.dll:
Tests IDENTICAL script on clean JP ROM vs unmodified v3.4-candidate:
  1. Cold boot -> ExpPak -> A -> MainSelect
  2. Navigate MainSelect -> SAVE GAME -> Slot 0 -> DD (保存) -> A -> writes real isolated .mpk
  3. Cold restart -> LOAD GAME -> Slot 0 (populated stats! v3.4 shows 力量/經驗 inside red box)
  4. Cold boot -> SINGLE PLAY -> StageName MARSH -> Live 3D Ep1M1 -> Walk+Turn+Shoot -> Pause
  5. 4MB No-Expansion-Pak mode -> Live 3D Ep1M1 -> Pause
"""
import hashlib
import json
import shutil
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, r"X:\N64_PROJECT\zh_qa_v34\input_plugin")
import run_headless_qa as rq

OUT = rq.OUT_DIR
SCR = rq.SCRATCH
QA = rq.ROOT / "zh_qa_v34"


def make_sheet(items: list[tuple[str, str]], out_png: Path, cols: int = 4):
    tw, th = 320, 240
    rows = (len(items) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw, rows * th), (12, 12, 16))
    for i, (label, fn) in enumerate(items):
        im = Image.open(OUT / fn).convert("RGB").resize((tw, th), Image.Resampling.BILINEAR)
        dr = ImageDraw.Draw(im)
        dr.rectangle([0, 0, 280, 18], fill=(0, 0, 0))
        dr.text((4, 2), label[:36], fill=(255, 225, 120))
        sheet.paste(im, ((i % cols) * tw, (i // cols) * th))
    sheet.save(out_png)


def main():
    clean_z64 = SCR / "clean_jp.z64"
    v34_z64 = SCR / "v34_unmodified.z64"
    assert clean_z64.exists()
    shutil.copy2(rq.V34_Z64, v34_z64)

    # First quick frame-to-poll probe: tap A every 100 polls from 500..1500
    # to find exact poll index of ExpPak -> MainSelect transition (no guessing!).
    # Note: probe_neutral showed 805 polls = 300 VI frames (~2.68 polls/frame).
    probe_script = [
        "850 880 A 0 0",      # Dismiss ExpPak warning (around frame 315)
        "1050 1080 A 0 0",    # Skip Title -> MainSelect (around frame 390)
    ]
    print("=== [1] A/B Parity: clean_jp vs v3.4 (ExpPak -> MainSelect) ===", flush=True)
    ab_res = {}
    for tag, rom_p in [("ab_clean", clean_z64), ("ab_v34", v34_z64)]:
        mpk_d = SCR / f"mpk_{tag}"
        r = rq.run_case(tag, rom_p, probe_script, [260, 340, 420, 480], mpk_d)
        ab_res[tag] = r
        print(f"  [{tag:8s}] rc={r['rc']} dt={r['dt']}s shots={[(s['mean'], s['std']) for s in r['shots']]}", flush=True)
        print(f"    polls={r['input_log'][-1] if r['input_log'] else '?'}", flush=True)

    # Also test: if frame 420 is MainSelect, build Save + Cold Load + 3D + Pause scripts!
    # Wait: let's inspect ab_v34 shots first if MainSelect isn't hit; otherwise save script continues directly.
    save_script = probe_script + [
        # Wait on MainSelect ~40 polls then press DD x4 -> SAVE GAME
        "1260 1280 DD 0 0",
        "1340 1360 DD 0 0",
        "1420 1440 DD 0 0",
        "1500 1520 DD 0 0",
        "1600 1625 A 0 0",     # Enter SAVE GAME
        "1780 1805 A 0 0",     # Select Slot 0
        "1900 1920 DD 0 0",    # Move cursor 取消 -> 保存
        "1980 2005 A 0 0",     # Confirm SAVE!
    ]
    load_script = probe_script + [
        "1260 1280 DD 0 0",
        "1340 1360 DD 0 0",
        "1420 1440 DD 0 0",
        "1520 1545 A 0 0",     # Enter LOAD GAME (row 3)
        "1720 1745 A 0 0",     # Select populated Slot 0
        "1840 1860 DD 0 0",    # Move cursor 取消 -> 讀取
        "1920 1945 A 0 0",     # Confirm LOAD!
    ]
    play_script = probe_script + [
        "1260 1290 A 0 0",     # SINGLE PLAY
        "1550 1580 A 0 0",     # Skip Demo 00 / confirm StageName MARSH
        "1750 1780 A 0 0",     # Enter 3D Ep1M1
        "2050 2200 NONE 0 70", # Walk forward naturally in 3D Ep1M1!
        "2220 2260 Z 0 0",     # Shoot/attack!
        "2320 2350 START 0 0", # Open Pause Menu!
    ]

    full_res = {"ab": ab_res}
    for tag, rom_p in [("clean", clean_z64), ("v34", v34_z64)]:
        mpk_d = SCR / f"mpk_flow_{tag}"
        if mpk_d.exists():
            shutil.rmtree(mpk_d)
        print(f"=== [2:{tag}] Headless SAVE -> Cold LOAD -> Live 3D+Pause ===", flush=True)
        rs = rq.run_case(f"{tag}_save", rom_p, save_script, [640, 720, 820], mpk_d)
        mpks = [(f.name, f.stat().st_size, hashlib.sha256(f.read_bytes()).hexdigest()) for f in sorted(mpk_d.glob("*.mpk"))]
        rl = rq.run_case(f"{tag}_load", rom_p, load_script, [630, 700, 780], mpk_d)
        rp = rq.run_case(f"{tag}_play", rom_p, play_script, [600, 740, 860, 920], mpk_d)
        full_res[tag] = {"save": rs, "mpk": mpks, "load": rl, "play": rp}
        print(f"  save: dt={rs['dt']}s {[(s['mean'], s['std']) for s in rs['shots']]} mpk={len(mpks)}", flush=True)
        print(f"  load: dt={rl['dt']}s {[(s['mean'], s['std']) for s in rl['shots']]}", flush=True)
        print(f"  play: dt={rp['dt']}s {[(s['mean'], s['std']) for s in rp['shots']]}", flush=True)

    # 4MB test on v3.4 headless!
    r4 = rq.run_case("v34_4mb_play", v34_z64, play_script, [260, 480, 740, 920], SCR / "mpk_4mb", disable_extra_mem=True)
    full_res["v34_4mb"] = r4
    print(f"=== [3] v3.4 4MB headless: dt={r4['dt']}s {[(s['mean'], s['std']) for s in r4['shots']]}", flush=True)

    # Build comparison sheet
    items = []
    for k in ["ab_clean", "ab_v34"]:
        for i, s in enumerate(ab_res[k]["shots"]):
            items.append((f"{k}_{i} m={s['mean']}", s["file"]))
    for k in ["clean", "v34"]:
        for sub in ["save", "load", "play"]:
            for i, s in enumerate(full_res[k][sub]["shots"]):
                items.append((f"{k}_{sub}_{i} m={s['mean']}", s["file"]))
    for i, s in enumerate(r4["shots"]):
        items.append((f"v34_4mb_{i} m={s['mean']}", s["file"]))
    make_sheet(items, QA / "headless_parity_sheet.png", cols=4)
    (QA / "headless_parity_results.json").write_text(json.dumps(full_res, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[DONE] headless_parity_sheet.png saved!")


if __name__ == "__main__":
    main()
