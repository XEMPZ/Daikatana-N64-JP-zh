"""Batch 1 (100% UNMODIFIED v3.4-candidate, pure natural controller inputs):
  - A01_boot_title_menus : Cold boot Kemco -> ExpPak -> Title -> MainSelect -> MULTI PLAY -> OPTION -> BtnConfig (~48s)
  - A02_saveload_v34_fix : Cold boot -> SAVE GAME -> Slot 0 -> 保存 -> 已保存。 -> Cold LOAD GAME (力量/經驗!) (~30s)
  - A03_newgame_demo00_ep1 : Cold boot -> SINGLE PLAY -> Demo 00 opening cutscene -> StageName MARSH -> 3D Ep1M1 + Ion Blaster pickup + Pause (~64s)
"""
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, r"X:\N64_PROJECT\DOT_AGY_发布视频_20261229_1838\A_main_video")
import record_v34_headless as rv

def main():
    base = rv.V34_ROM.read_bytes()
    meta = []

    # A01: Cold boot Kemco (180) -> ExpPak (300) -> Title -> MainSelect -> MULTI PLAY -> OPTION -> BtnConfig -> back
    ev_a01 = [
        "850 875 A 0 0",       # Dismiss ExpPak warning (已檢測到內存擴展卡)
        "1050 1075 A 0 0",     # Skip Title -> MainSelect
        "1420 1445 DD 0 0",    # -> MULTI PLAY
        "1540 1565 A 0 0",     # Enter MULTI PLAY
        "1740 1765 DD 0 0",    # -> FOR 3 PLAYERS / DEATHMATCH
        "1860 1885 B 0 0",     # Back to MainSelect
        "1980 2005 DD 0 0",    # -> OPTION
        "2080 2105 A 0 0",     # Enter OPTION
        "2200 2225 DD 0 0",    # BGM
        "2280 2305 DD 0 0",    # SE
        "2360 2385 DD 0 0",    # 3D STICK TYPE
        "2490 2515 DR 0 0",    # Toggle 反自由 / 正自由 etc.
        "2620 2645 DD 0 0",    # SENSITIVITY
        "2700 2725 DD 0 0",    # BUTTON CONFIG
        "2790 2815 A 0 0",     # Enter BUTTON CONFIG (312x312 localized N64 controller diagram!)
        "3120 3145 B 0 0",     # Back to OPTION
        "3220 3245 DD 0 0",    # AUTO WEAPON MODE
        "3300 3325 DD 0 0",    # CURSOR TYPE
    ]
    # Note: start at frame 200 (Kemco logo), end at 3080 (~48s @ 30fps!)
    # Check frame/poll ratio at 1x speed:
    # Earlier boot+menus reached ~2323 polls at frame 1460!
    # So ~3325 polls takes ~2800 frames? Let's record 220..3040 (47s) and inspect sheet!
    meta.append(rv.record_clip(
        "A01_boot_title_menus", base, ev_a01, 220, 3040,
        caption="v3.4 實機冷啟動 · 菜單 · 中文手柄圖 [零改動原流程]",
    ))

    # A02: Unmodified v3.4 SAVE GAME (writes isolated MPK) -> A02b LOAD GAME (cold restart read-back!)
    mpk_a02 = rv.WORK / "mpk_a02_isolated"
    if mpk_a02.exists():
        shutil.rmtree(mpk_a02)
    mpk_a02.mkdir(parents=True)

    ev_save = [
        "850 875 A 0 0", "1050 1075 A 0 0",
        "1450 1475 DD 0 0", "1520 1545 DD 0 0", "1590 1615 DD 0 0", "1660 1685 DD 0 0",
        "1740 1765 A 0 0",     # Enter SAVE GAME
        "2050 2080 A 0 0",     # Slot 0 -> 要保存在這裏嗎？
        "2180 2210 DD 0 0",    # 取消 -> 保存
        "2290 2320 A 0 0",     # Confirm SAVE -> 已保存。!
    ]
    meta.append(rv.record_clip(
        "A02a_save_game", base, ev_save, 780, 1680,  # 15.0s
        caption="v3.4 記憶卡存檔 · 確認保存 [隔離MPK]",
        save_dir=mpk_a02,
    ))

    ev_load = [
        "850 875 A 0 0", "1050 1075 A 0 0",
        "1450 1475 DD 0 0", "1520 1545 DD 0 0", "1590 1615 DD 0 0",
        "1680 1705 A 0 0",     # Enter LOAD GAME (populated Slot 0 with 力量/經驗!)
        "2050 2080 A 0 0",     # Select Slot 0 -> 要讀取此存檔嗎？
        "2180 2210 DD 0 0",    # 取消 -> 讀取
        "2290 2320 A 0 0",     # Confirm LOAD -> 已讀取。!
    ]
    meta.append(rv.record_clip(
        "A02b_cold_load_fix", base, ev_load, 780, 1740,  # 16.0s
        caption="v3.4 冷重啟讀檔 · 修復 POWER/EXP 力量與經驗對齊",
        save_dir=mpk_a02,
    ))

    # A03: Continuous New Game! MainSelect -> SINGLE PLAY -> Demo 00 opening (let it play!) -> skip/MARSH -> 3D Ep1M1 + Ion Blaster pickup!
    # Wait: use our proven Ion Blaster pickup path (from ep1m1_clean_vs_v34_parity.json: p=2222 wp 0x1->0x21 @ 766.8,280,857.3)!
    # Let's first record A03a (Demo 00 opening cutscene + StageName MARSH) and A03b (live 3D Ep1M1 gameplay + Ion Blaster + Pause)!
    ev_a03 = [
        "850 875 A 0 0", "1050 1075 A 0 0",
        "1450 1475 A 0 0",     # SINGLE PLAY -> Demo 00 opening cutscene!
        # Let Demo 00 play naturally until ~poll 2600 (wait check duration of Demo 00!)
    ]
    # Actually let Demo 00 run from MainSelect into Ep1M1? First record 40s starting at MainSelect (700..3100)!
    meta.append(rv.record_clip(
        "A03_newgame_demo00", base, ev_a03, 700, 2980,  # 38.0s
        caption="v3.4 新遊戲 → 開場過場動畫 Demo 00 [原聲·繁中字幕]",
    ))

    (rv.OUT_ROOT / "batch1_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[BATCH 1 DONE]", len(meta), "clips")


if __name__ == "__main__":
    main()
