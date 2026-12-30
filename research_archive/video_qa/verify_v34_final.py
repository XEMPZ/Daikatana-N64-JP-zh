"""Verify final 300s v3.4 showcase MP4: ffprobe, 30-tile storyboard, replaced-badge check,
per-segment audio peak/RMS/dBFS check, and protected v3.4 ROM SHA-256 verification.

License: MITNC-1.0
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

A = Path(r"X:\N64_PROJECT\DOT_AGY_发布视频_20261229_1838\A_main_video")
MP4 = A / "Daikatana_JP_zh_v3.4_发布演示.mp4"
TMP = Path(r"X:\AGENT_SCRATCH\video_v34_A\final_sheet_f")
EXPECTED_V34_SHA = "eca77d158d31004628783e0aee69340f211b001b96c2973ce9c82835f273b7bf"


def main():
    # 1. ffprobe JSON
    probe = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(MP4)]
    ).decode("utf-8")
    (A / "ffprobe_v34_final.json").write_text(probe, encoding="utf-8")
    pdata = json.loads(probe)
    fmt = pdata["format"]
    dur_s = float(fmt["duration"])
    size_b = int(fmt["size"])
    print("=== FFPROBE ===")
    print(f"duration={dur_s:.3f}s size={size_b}B ({size_b/1048576:.2f}MB) bitrate={int(fmt['bit_rate'])/1000:.1f}kbps")
    for st in pdata["streams"]:
        print(
            f"  stream#{st['index']} {st['codec_type']} {st['codec_name']} "
            f"{st.get('width','')}x{st.get('height','')} {st.get('pix_fmt','')} "
            f"fps={st.get('r_frame_rate','')} sr={st.get('sample_rate','')} "
            f"ch={st.get('channels','')} dur={st.get('duration','')} nb={st.get('nb_frames','')}"
        )

    # 2. 30-frame storyboard (1 frame every 10s across 300s)
    TMP.mkdir(parents=True, exist_ok=True)
    for f in TMP.glob("*.png"):
        f.unlink()
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(MP4), "-vf", "fps=30/300,scale=320:180", str(TMP / "f_%02d.png")],
        check=True,
    )
    imgs = sorted(TMP.glob("*.png"))[:30]
    cols, rows = 5, 6
    sheet = Image.new("RGB", (320 * cols, 180 * rows), (0, 0, 0))
    dr = ImageDraw.Draw(sheet)
    for i, p in enumerate(imgs):
        x, y = (i % cols) * 320, (i // cols) * 180
        sheet.paste(Image.open(p), (x, y))
        t = i * 10
        dr.rectangle([x, y + 160, x + 56, y + 180], fill=(0, 0, 0))
        dr.text((x + 4, y + 163), f"{t//60}:{t%60:02d}", fill=(255, 255, 0))
    sheet_p = A / "Daikatana_JP_zh_v3.4_发布演示_sheet.png"
    sheet.save(sheet_p)
    print("Saved storyboard:", sheet_p, "frames:", len(imgs))

    # 3. Verify replaced top-bar badge frames at full detail (seg 06, 14, 16, 17)
    chk = TMP / "badge_chk"
    chk.mkdir(exist_ok=True)
    for tag, ts in [("seg06", 92.0), ("seg14", 236.0), ("seg16", 265.0), ("seg17", 285.0)]:
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-ss", str(ts), "-i", str(MP4), "-frames:v", "1", str(chk / f"{tag}.png")],
            check=True,
        )
    bs = Image.new("RGB", (640 * 2, 360 * 2))
    for i, tag in enumerate(["seg06", "seg14", "seg16", "seg17"]):
        bs.paste(Image.open(chk / f"{tag}.png").resize((640, 360)), ((i % 2) * 640, (i // 2) * 360))
    bs_p = Path(r"X:\AGENT_SCRATCH\video_v34_A\sheets\final_badges_check.png")
    bs.save(bs_p)
    print("Saved badge check:", bs_p)

    # 4. Per-segment audio check
    tl = json.loads((A / "timeline.json").read_text(encoding="utf-8"))
    raw = subprocess.check_output(
        ["ffmpeg", "-loglevel", "error", "-i", str(MP4), "-f", "s16le", "-ar", "44100", "-ac", "2", "-"]
    )
    pcm = np.frombuffer(raw, dtype=np.int16).reshape(-1, 2)
    print("=== FINAL AUDIO CHECK ===")
    print(f"total samples={len(pcm)} dur={len(pcm)/44100:.2f}s peak_all={int(np.abs(pcm).max())} rms_all={float(np.sqrt(np.mean(pcm.astype(np.float64)**2))):.1f}")
    astats = []
    for s in tl["segments"]:
        i0, i1 = int(s["start_s"] * 44100), min(len(pcm), int(s["end_s"] * 44100))
        seg = pcm[i0:i1]
        pk = int(np.abs(seg).max()) if len(seg) else 0
        rms = float(np.sqrt(np.mean(seg.astype(np.float64) ** 2))) if len(seg) else 0.0
        dbfs = 20 * np.log10(max(rms, 1.0) / 32768.0)
        pk_db = 20 * np.log10(max(pk, 1.0) / 32768.0)
        print(f"  seg{s['id']} {s['start_s']:6.2f}-{s['end_s']:6.2f}s: rms={rms:6.1f} ({dbfs:5.1f}dBFS) peak={pk:5d} ({pk_db:5.1f}dBFS)")
        astats.append({"id": s["id"], "rms": round(rms, 1), "rms_dbfs": round(dbfs, 1), "peak": pk, "peak_dbfs": round(pk_db, 1)})
    (A / "audio_check_final.json").write_text(json.dumps(astats, indent=2), encoding="utf-8")

    # 5. Verify source v3.4 ROM SHA-256 unchanged
    rom = Path(r"X:\N64_PROJECT\zh_qa_v34\candidate_v34\Daikatana_JP_zh_v3.4_candidate.z64")
    h = hashlib.sha256(rom.read_bytes()).hexdigest()
    print("=== ROM SHA256 ===", h, "MATCH=" + str(h == EXPECTED_V34_SHA))


if __name__ == "__main__":
    main()
