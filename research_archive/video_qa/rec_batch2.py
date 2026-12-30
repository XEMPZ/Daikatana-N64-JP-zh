"""Batch 2 (strictly <=995 testshots per clip; zero duplication with B_gameplay's Ep1M1 action & Pause/Option!):
  - A01b_btnconfig             : Unmodified v3.4 natural OPTION -> BUTTON CONFIG localized N64 controller diagram (~18s)
  - A03b_demo00_dialogue       : Demo 00 opening cutscene part 2 (Hiro & dialogue subtitles) [原聲·繁中字幕] (~28s)
  - A05_cutscene_demo05        : Ep1 Story Cutscene Demo 05 [原聲·繁中字幕] (~22s)
  - A06_cutscene_demo16        : Ep2 Story Cutscene Demo 16 [原聲·繁中字幕] (~22s)
  - A07_ep2m3_acropolis_3d     : Ep2M3 Acropolis 3D [全武器秘籍] (~22s)
  - A08_ep3m1_plague_3d        : Ep3M1 Plague Village 3D [全武器秘籍] (~22s)
  - A09a_ep4m6_stagename       : Ep4M6 StageName 第6關 核反應堆大廳 (~8s)
  - A09b_ep4m6_boss_3d         : Ep4M6 Final Boss Arena 3D [全武器秘籍] (~22s)
  - A10a_cutscene_demo25       : Ep4 Story Cutscene Demo 25 [原聲·繁中字幕] (~16s)
  - A10b_cutscene_demo43_end   : Ending Cutscene Demo 43 [原聲·繁中字幕] (~24s)
"""
import json
import sys

sys.path.insert(0, r"X:\N64_PROJECT\DOT_AGY_发布视频_20261229_1838\A_main_video")
import record_v34_headless as rv


def main():
    base = rv.V34_ROM.read_bytes()
    meta = []

    # A01b: Unmodified v3.4 natural OPTION -> BUTTON CONFIG localized N64 controller diagram!
    # From A01 sheet/log: entered OPTION around poll 2080, entered BtnConfig at poll 2790 (right at 31.9s!).
    # Wait: use exact same timing with shorter gaps so BtnConfig opens around frame 1450!
    ev_btn = [
        "850 875 A 0 0",       # Dismiss ExpPak
        "1050 1075 A 0 0",     # Skip Title -> MainSelect
        "1420 1445 DD 0 0",    # MULTI PLAY
        "1520 1545 DD 0 0",    # OPTION
        "1610 1635 A 0 0",     # Enter OPTION
        "1740 1765 DD 0 0",    # BGM
        "1810 1835 DD 0 0",    # SE
        "1880 1905 DD 0 0",    # 3D STICK TYPE
        "1950 1975 DD 0 0",    # SENSITIVITY
        "2020 2045 DD 0 0",    # BUTTON CONFIG
        "2120 2145 A 0 0",     # Enter BUTTON CONFIG (localized N64 controller diagram!)
        "2450 2475 DD 0 0",    # Highlight next action dynamically
        "2600 2625 DD 0 0",
        "2750 2775 B 0 0",     # Back to OPTION
        "2850 2875 DD 0 0",
    ]
    meta.append(rv.record_clip(
        "A01b_btnconfig", base, ev_btn, 1280, 2360,  # 540 shots = 18.0s
        caption="v3.4 中文按鍵設定 · 漢化手柄圖 [零改動原流程]",
    ))

    # A03b: Demo 00 part 2 (after Hiro draws sword -> dialogue/subtitles!)
    # Note: make_demo_rom skips menus, so frame 0 = Demo 00 start. A03 showed ~20s of Demo 00 (~1200 frames).
    meta.append(rv.record_clip(
        "A03b_demo00_dialogue", rv.make_demo_rom(base, 0), [], 1100, 2780,  # 840 shots = 28.0s
        caption="v3.4 開場過場 Demo 00（續）· 劇情對話 [原聲·繁中字幕]",
    ))

    # A05 / A06: Story Cutscenes Demo 05 & Demo 16 (original N64 audio + Traditional Chinese subtitles)
    meta.append(rv.record_clip(
        "A05_cutscene_demo05", rv.make_demo_rom(base, 5), [], 60, 1380,  # 660 shots = 22.0s
        caption="v3.4 劇情過場 Demo 05 [原聲·繁中字幕]",
    ))
    meta.append(rv.record_clip(
        "A06_cutscene_demo16", rv.make_demo_rom(base, 16), [], 60, 1380,  # 660 shots = 22.0s
        caption="v3.4 劇情過場 Demo 16 [原聲·繁中字幕]",
    ))

    # A07 / A08: Mid/late-game 3D action (cheat clearly labeled!)
    ev_fps = [
        "120 260 CU 0 0",
        "150 175 DR 0 0",
        "200 245 Z 0 0",
        "270 400 CU 45 0",
        "320 355 Z 0 0",
        "420 550 CR -45 0",
        "470 500 R 0 0",
        "580 720 CU 0 0",
        "620 660 Z 0 0",
        "740 860 CU -40 0",
        "780 820 Z 0 0",
        "880 1000 CU 35 0",
        "920 960 Z 0 0",
    ]
    meta.append(rv.record_clip(
        "A07_ep2m3_acropolis_3d", rv.make_game_rom(base, 1, 2, all_weapons=True), ev_fps, 90, 1410,  # 660 shots = 22.0s
        caption="v3.4 Ep2M3 雅典衛城 3D 戰鬥 [全武器秘籍]",
    ))
    meta.append(rv.record_clip(
        "A08_ep3m1_plague_3d", rv.make_game_rom(base, 2, 0, all_weapons=True), ev_fps, 90, 1410,  # 660 shots = 22.0s
        caption="v3.4 Ep3M1 瘟疫村 3D 戰鬥 [全武器秘籍]",
    ))

    # A09a / A09b: Ep4M6 StageName fix + Final Boss Arena 3D!
    meta.append(rv.record_clip(
        "A09a_ep4m6_stagename", rv.make_stagename_rom(base, 3, 5), [], 40, 520,  # 240 shots = 8.0s
        caption="v3.4 Ep4M6 關卡標題 · 第6關 核反應堆大廳",
    ))
    meta.append(rv.record_clip(
        "A09b_ep4m6_boss_3d", rv.make_game_rom(base, 3, 5, all_weapons=True), ev_fps, 90, 1410,  # 660 shots = 22.0s
        caption="v3.4 Ep4M6 核反應堆大廳 最終戰 [全武器秘籍]",
    ))

    # A10a / A10b: Demo 25 + Ending Demo 43!
    meta.append(rv.record_clip(
        "A10a_cutscene_demo25", rv.make_demo_rom(base, 25), [], 60, 1020,  # 480 shots = 16.0s
        caption="v3.4 劇情過場 Demo 25 [原聲·繁中字幕]",
    ))
    meta.append(rv.record_clip(
        "A10b_cutscene_demo43_end", rv.make_demo_rom(base, 43), [], 60, 1500,  # 720 shots = 24.0s
        caption="v3.4 結局過場 Demo 43 [原聲·繁中字幕]",
    ))

    (rv.OUT_ROOT / "batch2_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[BATCH 2 DONE]", len(meta), "clips")


if __name__ == "__main__":
    main()
