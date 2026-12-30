"""Independent builder for Daikatana (JP) N64 v3.2 candidate patch.

NEVER touches zh_build_v3/ (v3.0, v3.1) or release_repo_Daikatana_JP_zh/!
Outputs exclusively into zh_qa_v32/candidate_v32/.
"""
import hashlib
import json
import os
import struct
import sys
from pathlib import Path

sys.path.insert(0, r"X:\N64_PROJECT\zh_qa_v32")
sys.path.insert(0, r"X:\N64_PROJECT\zh_build_v3")
sys.path.insert(0, r"X:\N64_PROJECT\zh_build")

import side_label_hook_v32 as slh32
import build_zh_v3 as bz3

OUT_DIR = Path(r"X:\N64_PROJECT\zh_qa_v32\candidate_v32")


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    # Swap side_label_hook module reference inside build_zh_v3 (in-memory only!)
    bz3.slh = slh32

    # Monkey-patch output paths & suppress modifying artifact dir PNG from v3.1 build
    bz3.render_colloquial_compare_png = lambda: None
    orig_here = bz3.HERE
    bz3.HERE = str(OUT_DIR)

    # Run v3.1 builder pipeline with v3.2 side_label_hook!
    bz3.main()

    # Rename outputs cleanly to v3.2_candidate
    src_rom = OUT_DIR / "Daikatana_JP_zh_v3.1.z64"
    src_ips = OUT_DIR / "Daikatana_JP_zh_v3.1.ips"
    src_rep = OUT_DIR / "build_report_v3.1.json"

    dst_rom = OUT_DIR / "Daikatana_JP_zh_v3.2_candidate.z64"
    dst_ips = OUT_DIR / "Daikatana_JP_zh_v3.2_candidate.ips"
    dst_rep = OUT_DIR / "build_report_v3.2_candidate.json"

    for p in (dst_rom, dst_ips, dst_rep):
        if p.exists():
            p.unlink()
    src_rom.rename(dst_rom)
    src_ips.rename(dst_ips)

    rep = json.loads(src_rep.read_text(encoding="utf-8"))
    src_rep.unlink()
    rep["version"] = "v3.2-candidate"
    rep["out_rom"] = str(dst_rom)
    rep["out_ips"] = str(dst_ips)
    rep["v32_fixes"] = [
        "Fix low-res 320x240 garbled Chinese glyphs (Pause Menu, in-game Option, Pickups, SystemError, mGame) by switching to sp_16x16 (bmsiz=0, 16x16 bank16) & syncing rsp_dl_next (0x801B4A40 <-> 0x801B4A84)",
        "Align 4 Pause Menu Chinese side-labels cleanly outside 320x240 red bars (x=212)",
        "Fix Ep4M6 (EPISODE 4 MISSION 6, idx=17) StageName clamping bug (previously showed 第1關 沼澤 -> now 第6關 核反應堆大廳)",
        "Add missing Game/SystemError side-labels: YOU GET THE -> 獲得, MAX  -> 技能已滿, FOR USE ON THIS SYSTEM. -> 僅限對應主機",
    ]
    rep["stage_names_count"] = len(slh32.STAGE_NAMES_TRAD)
    dst_rep.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")

    # Verify IPS round-trip against clean original JP ROM
    clean_z64 = bz3.v64_to_z64(Path(bz3.CLEAN_ROM).read_bytes())
    applied = bz3.apply_ips(bytes(clean_z64), dst_ips.read_bytes())
    assert applied == dst_rom.read_bytes(), "v3.2 IPS round-trip FAILED!"
    print(f"\n[v3.2-candidate VERIFIED] {dst_rom}")
    print(f"  SHA256: {rep['out_sha256']}")
    print(f"  CRC   : {rep['crc1']} / {rep['crc2']}  ({rep['pj64_rdb_key']})")
    print(f"  IPS   : {rep['ips_bytes']} B (round-trip EXACT MATCH)")


if __name__ == "__main__":
    main()
