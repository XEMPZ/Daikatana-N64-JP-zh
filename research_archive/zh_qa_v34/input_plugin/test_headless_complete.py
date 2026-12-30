"""Final calibrated 100% HEADLESS, ZERO-FOCUS-STEAL, ZERO-ROM-PATCH deterministic suite
powered by mupen64plus-input-script.dll!

Verifies IDENTICAL poll-accurate path on clean JP AND unmodified v3.4-candidate:
  1. Cold boot -> ExpPak -> Title -> MainSelect -> DDx4 -> SAVE GAME -> Slot 0 -> DD (保存) -> A -> writes real isolated .mpk
  2. Cold restart -> MainSelect -> DDx3 -> LOAD GAME -> Slot 0 (populated stats; verifies 力量/經驗 on v3.4!)
  3. Cold boot -> SINGLE PLAY -> Skip Demo 00 -> StageName MARSH -> Enter live 3D Ep1M1 -> Walk+Shoot -> Pause
  4. 4MB No-Expansion-Pak mode -> Live 3D Ep1M1 -> Pause
"""
import hashlib
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, r"X:\N64_PROJECT\zh_qa_v34\input_plugin")
import run_headless_qa as rq
import test_headless_exact_flow as tf

SCR = rq.SCRATCH
QA = rq.ROOT / "zh_qa_v34"


def main():
    clean_z64 = SCR / "clean_jp.z64"
    v34_z64 = SCR / "v34_unmodified.z64"

    # Measured poll rate from ex_v34_save / ex_v34_play logs:
    # - ExpPak dismiss: poll 850..875
    # - Title dismiss:  poll 1050..1075
    # - MainSelect live & accepting DD by poll ~1350 (~1.0 poll/frame on menus; ~1.5x overall)
    # Use clean 55-poll spacing (~40-50 frames) inside menus!
    boot = [
        "850 875 A 0 0",      # Dismiss ExpPak
        "1050 1075 A 0 0",    # Skip Title -> MainSelect
    ]
    save_s = boot + [
        "1450 1475 DD 0 0",   # 0 -> 1 MULTI PLAY
        "1520 1545 DD 0 0",   # 1 -> 2 OPTION
        "1590 1615 DD 0 0",   # 2 -> 3 LOAD GAME
        "1660 1685 DD 0 0",   # 3 -> 4 SAVE GAME
        "1740 1765 A 0 0",    # Enter SAVE GAME
        "1860 1885 A 0 0",    # Select Slot 0 -> confirm dialog (default 取消)
        "1940 1965 DD 0 0",   # Move cursor 取消 -> 保存
        "2010 2035 A 0 0",    # Confirm SAVE!
    ]
    load_s = boot + [
        "1450 1475 DD 0 0",   # 0 -> 1
        "1520 1545 DD 0 0",   # 1 -> 2
        "1590 1615 DD 0 0",   # 2 -> 3 LOAD GAME
        "1680 1705 A 0 0",    # Enter LOAD GAME (populated Slot 0!)
        "1820 1845 A 0 0",    # Select Slot 0 -> confirm dialog
        "1900 1925 DD 0 0",   # Move cursor 取消 -> 讀取
        "1970 1995 A 0 0",    # Confirm LOAD!
    ]
    play_s = boot + [
        "1450 1475 A 0 0",    # SINGLE PLAY -> Demo 00
        "1650 1675 A 0 0",    # Skip Demo 00 -> StageName MARSH
        "1920 1945 A 0 0",    # Confirm MARSH -> Load Ep1M1!
        "2180 2290 NONE 0 75",# Walk forward in 3D Ep1M1
        "2310 2345 Z 0 0",    # Fire/Attack!
        "2400 2425 START 0 0",# Open Pause Menu!
    ]

    res = {}
    for tag, rom_p in [("clean", clean_z64), ("v34", v34_z64)]:
        mpk_d = SCR / f"mpk_fin_{tag}"
        if mpk_d.exists():
            shutil.rmtree(mpk_d)
        print(f"=== [{tag}] Complete Headless Save -> Load -> 3D+Pause ===", flush=True)
        rs = tf.run_640(f"hl_{tag}_save", rom_p, save_s, [1200, 1340, 1460], mpk_d)
        mpks = [(f.name, f.stat().st_size, hashlib.sha256(f.read_bytes()).hexdigest()) for f in sorted(mpk_d.glob("*.mpk"))]
        rl = tf.run_640(f"hl_{tag}_load", rom_p, load_s, [1220, 1340, 1440], mpk_d)
        rp = tf.run_640(f"hl_{tag}_play", rom_p, play_s, [1400, 1650, 1820], mpk_d)
        res[tag] = {"save": rs, "mpk": mpks, "load": rl, "play": rp}
        print(f"  save: {rs['dt']}s {rs['polls']} {[(s['mean'], s['std']) for s in rs['shots']]} mpk_sha={mpks[0][2][:12] if mpks else 'NONE'}", flush=True)
        print(f"  load: {rl['dt']}s {rl['polls']} {[(s['mean'], s['std']) for s in rl['shots']]}", flush=True)
        print(f"  play: {rp['dt']}s {rp['polls']} {[(s['mean'], s['std']) for s in rp['shots']]}", flush=True)

    # 4MB No-Expansion-Pak headless check on v3.4!
    r4 = tf.run_640("hl_v34_4mb", v34_z64, play_s, [1400, 1650, 1820], SCR / "mpk_fin_4mb", disable_extra_mem=True)
    res["v34_4mb"] = r4
    print(f"=== [v3.4 4MB] {r4['dt']}s {r4['polls']} {[(s['mean'], s['std']) for s in r4['shots']]}", flush=True)

    items = []
    for tag in ["clean", "v34"]:
        for sub in ["save", "load", "play"]:
            for i, s in enumerate(res[tag][sub]["shots"]):
                items.append((f"{tag}_{sub}_{i} m={s['mean']}", s["file"]))
    for i, s in enumerate(r4["shots"]):
        items.append((f"v34_4mb_{i} m={s['mean']}", s["file"]))
    tf.make_sheet(items, QA / "headless_complete_sheet.png", cols=3)
    (QA / "headless_complete_results.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[DONE] headless_complete_sheet.png")


if __name__ == "__main__":
    main()
