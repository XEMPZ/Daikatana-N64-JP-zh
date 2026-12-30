import json, subprocess
from pathlib import Path
import numpy as np

A = Path(r"X:\N64_PROJECT\DOT_AGY_发布视频_20261229_1838\A_main_video")
mp4 = A / "Daikatana_JP_zh_v3.4_发布演示.mp4"
tl = json.loads((A / "timeline.json").read_text(encoding="utf-8"))
raw = subprocess.check_output(["ffmpeg", "-loglevel", "error", "-i", str(mp4), "-f", "s16le", "-ar", "44100", "-ac", "2", "-"])
pcm = np.frombuffer(raw, dtype=np.int16).reshape(-1, 2)
sr = 44100
z = np.all(pcm == 0, axis=1)
d = np.diff(z.astype(np.int8), prepend=0, append=0)
st, en = np.where(d == 1)[0], np.where(d == -1)[0]
gaps = (en - st)[(en - st) >= 200]
underruns = [g for g in gaps if 441 <= g <= 882]
print(f"FINAL MP4: dur={len(pcm)/sr:.2f}s zero={100*z.mean():.3f}% gaps>=4.5ms={len(gaps)} (10-20ms_underrun_band={len(underruns)}) max_gap={max((g*1000/sr for g in gaps), default=0):.1f}ms")
out_rows = []
for s in tl["segments"]:
    seg = pcm[int(s["start_s"] * sr): min(len(pcm), int(s["end_s"] * sr))]
    zs = np.all(seg == 0, axis=1)
    dd = np.diff(zs.astype(np.int8), prepend=0, append=0)
    ss_, ee_ = np.where(dd == 1)[0], np.where(dd == -1)[0]
    gg = (ee_ - ss_)[(ee_ - ss_) >= 200]
    pk = int(np.abs(seg).max()) if len(seg) else 0
    rms = float(np.sqrt(np.mean(seg.astype(np.float64) ** 2))) if len(seg) else 0.0
    mg = round(float(max((g * 1000 / sr for g in gg), default=0.0)), 1)
    zp = round(float(100 * zs.mean()), 2)
    print(f"  seg{s['id']} {s['start_s']:6.2f}-{s['end_s']:6.2f}s: rms={rms:6.1f} peak={pk:5d} zero={zp:4.2f}% gaps={len(gg):2d} max_gap={mg:5.1f}ms")
    out_rows.append({"id": s["id"], "rms": round(rms, 1), "peak": pk, "zero_pct": zp, "gaps": int(len(gg)), "max_gap_ms": mg})
(A / "audio_gap_audit_v2.json").write_text(json.dumps({
    "total_zero_pct": round(float(100 * z.mean()), 3),
    "total_gaps_ge_4p5ms": int(len(gaps)),
    "underrun_band_10_20ms": int(len(underruns)),
    "max_gap_ms": round(float(max((g * 1000 / sr for g in gaps), default=0.0)), 1),
    "segments": out_rows,
}, indent=2), encoding="utf-8")
