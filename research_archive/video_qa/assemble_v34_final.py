"""Assemble exact 300.00s (5:00.00) release showcase video for N64 Daikatana (JP) v3.4-candidate.

Combines best clips from A_main_video/clips/ and B_gameplay/ (read-only),
normalizes video to 1280x720 (4:3 960x720 centered pillarbox) CFR 30fps yuv420p H.264,
and normalizes 100% ORIGINAL local N64 audio to AAC 44100Hz 192k stereo (loudnorm I=-18 LUFS).
NO ambient_300s.wav, NO synthetic/added music, NO static slideshows, NO loops.

License: MITNC-1.0
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

A_ROOT = Path(r"X:\N64_PROJECT\DOT_AGY_发布视频_20261229_1838\A_main_video")
A_CLIPS = A_ROOT / "clips"
B_ROOT = Path(r"X:\N64_PROJECT\DOT_AGY_发布视频_20261229_1838\B_gameplay")
WORK = Path(r"X:\AGENT_SCRATCH\video_v34_A\final_build")
OUT_MP4 = A_ROOT / "Daikatana_JP_zh_v3.4_发布演示.mp4"
FONT_PATH = r"C:\Windows\Fonts\msjhbd.ttc"

# (id, src_path, is_raw_43, ss, dur, replace_top_bar, label, mode_tag, desc)
SEGMENTS = [
    ("01", A_CLIPS / "A01_boot_title_menus.mp4", False, 0.0, 20.5, False,
     "v3.4 實機冷啟動 · 菜單 · 中文手柄圖 [零改動原流程]", "natural",
     "Kemco -> 內存擴展卡提示 -> 大刀標題 -> 主菜單 -> 多人模式 -> 進入設定"),
    ("02", B_ROOT / "06_menus_chinese_ui_tour.mp4", True, 5.0, 22.0, False,
     "v3.4 漢化設定 · 本地化 N64 手柄按鍵圖 · 畫質 [零改動原流程]", "natural",
     "OPTION 音量/靈敏度 -> BUTTON CONFIG 漢化手柄圖 -> 畫質 標準/高 -> 返回主菜單"),
    ("03", A_CLIPS / "A02a_save_game.mp4", False, 5.0, 9.5, False,
     "v3.4 記憶卡存檔 · 確認保存 [隔離MPK]", "natural",
     "SAVE GAME -> 空槽位 -> 要保存在這裏嗎？ -> 保存 -> 已保存。"),
    ("04", A_CLIPS / "A02b_cold_load_fix.mp4", False, 5.5, 10.0, False,
     "v3.4 冷重啟讀檔 · 修復 POWER/EXP 力量與經驗對齊", "natural",
     "冷重啟 LOAD GAME -> 力量/經驗像素對齊修復 -> 要讀取此存檔嗎？ -> 已讀取。"),
    ("05", A_CLIPS / "A03_newgame_demo00.mp4", False, 0.0, 25.0, False,
     "v3.4 新遊戲 → 開場過場動畫 Demo 00 [原聲·繁中字幕]", "natural",
     "SINGLE PLAY -> 未來東京三島道場 3D 開場過場 -> 主角拔刀"),
    ("06", A_CLIPS / "A03b_demo00_dialogue.mp4", False, 3.8, 16.0, True,
     "v3.4 開場過場 Demo 00（續）· 道場練刀 [調試直入過場·原聲]", "debug_cutscene",
     "主角宮本宏道場揮砍竹蓆與鏡頭運鏡"),
    ("07", B_ROOT / "01_ep1m1_natural_action.mp4", True, 0.0, 15.0, False,
     "v3.4 Ep1M1 沼澤 · 自然拾取離子槍與戰鬥 [零金手指原流程]", "natural",
     "Ep1M1 沼澤實機移動、自然拾取 Ion Blaster（離子槍!）、切換武器與射擊"),
    ("08", B_ROOT / "01_ep1m1_natural_action.mp4", True, 24.5, 20.0, False,
     "v3.4 Ep1M1 沼澤 · 技能強化與實機戰鬥 [零金手指原流程]", "natural",
     "觸發技能強化、EXP 0->2、跳躍移動與持續戰鬥"),
    ("09", B_ROOT / "02_ep1m1_pause_opt_combat.mp4", True, 0.0, 21.0, False,
     "v3.4 Ep1M1 沼澤 · 暫停菜單與局內設定 [零金手指原流程]", "natural",
     "近戰揮砍火花 -> START 暫停菜單 -> 局內 OPTION（立體/單聲、反自由/反固定說明、慢/快）"),
    ("10", B_ROOT / "07_dialogue_demo05_ep1.mp4", True, 0.0, 18.0, False,
     "v3.4 Ep1 劇情過場 Demo 05 · 對話字幕 [調試直入過場·原聲繁中]", "debug_cutscene",
     "Ep1 劇情對白 4 句繁中字幕（唔…你們是誰 / 我叫宮本宏 / 我父親在哪兒 / 很遺憾…）"),
    ("11", B_ROOT / "08_dialogue_demo16_ep2.mp4", True, 3.5, 14.5, False,
     "v3.4 Ep2 劇情過場 Demo 16 · 時空對峙 [調試直入過場·原聲繁中]", "debug_cutscene",
     "時空漩渦對峙三島繁中字幕（三島…！！ / 愚蠢的傢伙… / 別忘了掌控這時間之流的…）"),
    ("12", B_ROOT / "03_ep2m3_acropolis_combat.mp4", True, 1.5, 26.0, False,
     "v3.4 Ep2M3 雅典衛城 3D 戰鬥 [調試直入·全武器秘籍]", "cheat_debug",
     "古希臘黃昏雅典衛城、探索跳躍、武士刀與重型轉管武器戰鬥骷髏戰士"),
    ("13", B_ROOT / "04_ep3m1_plague_village_combat.mp4", True, 1.5, 21.5, False,
     "v3.4 Ep3M1 瘟疫村 3D 戰鬥 [調試直入·全武器秘籍]", "cheat_debug",
     "中世紀雪夜瘟疫村、石階推進、武士刀火花與轉管機槍射擊"),
    ("14", A_CLIPS / "A09a_ep4m6_stagename.mp4", False, 0.0, 8.0, True,
     "v3.4 Ep4M6 關卡標題 · 第6關 核反應堆大廳 [調試直入]", "debug_stage",
     "EPISODE 4 章 / MISSION 6 / 第6關 核反應堆大廳 與底部震動包滾動提示"),
    ("15", B_ROOT / "05_ep4m6_reactor_final_combat.mp4", True, 1.0, 17.0, False,
     "v3.4 Ep4M6 核反應堆大廳 最終戰與續關 [調試直入·全武器秘籍]", "cheat_debug",
     "核反應堆大廳戰鬥、受擊閃紅、陣亡觸發中文 CONTINUE? 繼續 / YES 是 / NO 否"),
    ("16", A_CLIPS / "A10a_cutscene_demo25.mp4", False, 2.0, 14.0, True,
     "v3.4 Ep4 劇情過場 Demo 25 · 秘密碼頭 [調試直入過場·原聲繁中]", "debug_cutscene",
     "Ep4 劇情過場繁中字幕（這、這裏到底是…哪兒？ / 看來不像監獄的一部分，倒像個秘密碼頭…）"),
    ("17", A_CLIPS / "A10b_cutscene_demo43_end.mp4", False, 1.0, 22.0, True,
     "v3.4 劇情過場 Demo 43 · 大刀往事 [調試直入過場·原聲繁中]", "debug_cutscene",
     "浮世繪風格大刀背景敘事繁中字幕（三島大阪的陰謀 / 海老原薩史郎）"),
]


def render_badge_png(text: str, out_png: Path, replace_top_bar: bool = False) -> None:
    img = Image.new("RGBA", (1280, 720), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)
    if replace_top_bar:
        # Solid dark bar over previous badge area (y=0..56) so old text never shows through
        dr.rectangle([0, 0, 1280, 56], fill=(0, 0, 0, 255))
    font = ImageFont.truetype(FONT_PATH, 22)
    bbox = dr.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    pad_x, pad_y = 14, 7
    x0, y0 = 20, 14
    dr.rounded_rectangle([x0, y0, x0 + tw + pad_x * 2, y0 + th + pad_y * 2], radius=8, fill=(0, 0, 0, 185))
    dr.text((x0 + pad_x, y0 + pad_y - bbox[1]), text, font=font, fill=(246, 218, 138, 255))
    img.save(out_png)


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    total = sum(s[4] for s in SEGMENTS)
    print(f"Planned total duration: {total:.2f}s ({len(SEGMENTS)} segments)")
    assert 295.0 <= total <= 305.0, f"Total duration {total:.2f}s out of 295-305s!"

    if WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir(parents=True)

    seg_files: list[Path] = []
    timeline = []
    t_cur = 0.0

    for sid, src, is_raw_43, ss, dur, replace_bar, label, mode_tag, desc in SEGMENTS:
        assert src.exists(), f"Missing source: {src}"
        out_seg = WORK / f"seg_{sid}.mp4"
        badge_png = WORK / f"badge_{sid}.png"
        need_overlay = is_raw_43 or replace_bar
        if need_overlay:
            render_badge_png(label, badge_png, replace_top_bar=replace_bar)

        af_parts = [
            f"loudnorm=I=-18:TP=-1.5:LRA=11",
            f"aresample=44100",
            f"afade=t=in:st=0:d=0.12",
            f"afade=t=out:st={max(0.0, dur - 0.15):.3f}:d=0.15",
        ]
        if sid == "17":
            af_parts.append(f"afade=t=out:st={max(0.0, dur - 1.2):.3f}:d=1.2")
        af = ",".join(af_parts)

        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{ss:.3f}", "-t", f"{dur:.3f}", "-i", str(src)]
        if need_overlay:
            cmd += ["-i", str(badge_png)]
            if is_raw_43:
                vf = (
                    f"[0:v]scale=960:720:flags=lanczos,pad=1280:720:160:0:color=black[bg];"
                    f"[bg][1:v]overlay=0:0:format=auto"
                )
            else:
                vf = f"[0:v][1:v]overlay=0:0:format=auto"
            if sid == "17":
                vf += f",fade=t=out:st={max(0.0, dur - 1.0):.3f}:d=1.0"
            vf += ",fps=30,format=yuv420p[v]"
            cmd += ["-filter_complex", vf, "-map", "[v]", "-map", "0:a"]
        else:
            vf = "scale=1280:720:flags=lanczos,fps=30,format=yuv420p"
            if sid == "17":
                vf += f",fade=t=out:st={max(0.0, dur - 1.0):.3f}:d=1.0"
            cmd += ["-vf", vf]

        cmd += [
            "-af", af,
            "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-r", "30",
            "-video_track_timescale", "15360",
            "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
            "-t", f"{dur:.3f}",
            str(out_seg),
        ]
        print(f"[SEG {sid}] {src.name:36s} {ss:4.1f}+{dur:4.1f}s -> {out_seg.name}", flush=True)
        subprocess.run(cmd, check=True)
        seg_files.append(out_seg)

        timeline.append({
            "id": sid,
            "start_s": round(t_cur, 2),
            "end_s": round(t_cur + dur, 2),
            "duration_s": round(dur, 2),
            "source_stream": "B_gameplay" if src.parent == B_ROOT else "A_main_video",
            "source_file": str(src),
            "source_trim_s": [ss, round(ss + dur, 2)],
            "mode": mode_tag,
            "on_screen_label": label,
            "description": desc,
        })
        t_cur += dur

    # Concat all normalized segments cleanly (re-encode audio minimally? stream copy works cleanly with uniform params!)
    concat_txt = WORK / "concat.txt"
    concat_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in seg_files) + "\n", encoding="utf-8")
    print(f"[CONCAT] -> {OUT_MP4}", flush=True)
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "concat", "-safe", "0", "-i", str(concat_txt),
        "-c", "copy", "-movflags", "+faststart",
        str(OUT_MP4),
    ], check=True)

    # Save exact timeline JSON + SHA256
    out_sha = sha256_file(OUT_MP4)
    out_size = OUT_MP4.stat().st_size
    (A_ROOT / "timeline.json").write_text(
        json.dumps({
            "output_file": str(OUT_MP4),
            "output_sha256": out_sha,
            "output_size_bytes": out_size,
            "planned_duration_s": round(t_cur, 2),
            "segment_count": len(timeline),
            "segments": timeline,
        }, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"[DONE] {OUT_MP4.name} size={out_size/(1024*1024):.2f}MB sha256={out_sha}")


if __name__ == "__main__":
    main()
