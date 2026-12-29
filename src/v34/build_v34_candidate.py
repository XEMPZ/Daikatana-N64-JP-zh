"""Independent standalone reproducible builder for Daikatana (JP) N64 v3.3 candidate patch.

NEVER modifies v3.1, v3.2, original JP ROM, or release_repo_Daikatana_JP_zh/!
Outputs exclusively into zh_qa_v33/candidate_v33/.
"""
import hashlib
import json
import os
import struct
import sys
from pathlib import Path

import opencc

_HERE = Path(__file__).resolve().parent
_REPO = _HERE.parent.parent
sys.path.insert(0, str(_HERE))
sys.path.insert(0, str(_HERE.parent / "v3"))
sys.path.insert(0, str(_HERE.parent / "common"))

from tag1_codec import encode_tag1
from cic_crc import fix_n64_crc
from demo_hook import assemble_demo_hook, encode_demo_id, DEMO_TRAMP_VA, SUB_801AD4A8_VA, STRIDE_PATCH_OFFS
import mips_hook_v34 as mh33
import side_label_hook_v34 as slh33
import font_hybrid as fh
import texture_zh_v3 as tzh3
import controller_zh_v31 as ctrl31
import build_zh_v3 as bz3

OUT_DIR = Path(os.environ.get("DAIKATANA_OUT_DIR", str(_REPO / "out_v34")))


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cc = opencc.OpenCC("s2t")

    clean_rom_path = os.environ.get("DAIKATANA_CLEAN_ROM", bz3.CLEAN_ROM)
    bz3.FULL_ZH_DIR = os.environ.get("DAIKATANA_FULL_ZH_DIR", str(_REPO / "data"))
    raw = Path(clean_rom_path).read_bytes()
    clean_z64 = bz3.v64_to_z64(raw)
    assert hashlib.sha256(clean_z64).hexdigest() == bz3.CLEAN_SHA256
    rom = bytearray(clean_z64)

    # 1. Build hybrid Traditional UI glyph banks
    sl_chars = slh33.collect_side_label_chars()
    ui_cmap, bank16_data, bank12_data, ui_stats = fh.build_hybrid_ui_banks(sl_chars)
    assert bz3.ROM_BANK_16_OFF + len(bank16_data) <= bz3.RELOC_A_START
    assert bz3.ROM_BANK_12_OFF + len(bank12_data) <= bz3.ROM_DEMO_FONT_OFF
    rom[bz3.ROM_BANK_16_OFF:bz3.ROM_BANK_16_OFF + len(bank16_data)] = bank16_data
    rom[bz3.ROM_BANK_12_OFF:bz3.ROM_BANK_12_OFF + len(bank12_data)] = bank12_data
    print(f"[UI Hybrid Font] {len(ui_cmap)} glyphs (MSG16={ui_stats['msg16']}, ZGDH16={ui_stats['zgdh16']}: {''.join(ui_stats['zgdh16_chars'])})")

    # 2. Repack ASCII banks & charmap
    for src_off, end_off, slot_sz in [(bz3.BANK8_OFF, bz3.BANK8_END, 64), (bz3.BANK16_OFF, bz3.BANK16_END, 128)]:
        orig_dec, _ = bz3.dec_any(clean_z64, src_off)
        new_dec = bytearray(80 * slot_sz)
        new_dec[0:0x34 * slot_sz] = orig_dec[0:0x34 * slot_sz]
        for k in range(26):
            new_dec[(0x34 + k) * slot_sz:(0x35 + k) * slot_sz] = orig_dec[(0x85 + k) * slot_sz:(0x86 + k) * slot_sz]
        comp = encode_tag1(bytes(new_dec))
        assert len(comp) <= (end_off - src_off)
        rom[src_off:src_off + len(comp)] = comp
        rom[src_off + len(comp):end_off] = bytes((end_off - src_off) - len(comp))

    orig_cmap = list(struct.unpack_from(">256H", clean_z64, bz3.CHAR_MAP_ROM_OFF))
    new_cmap = [0] * 256
    for i in range(0x80):
        v = orig_cmap[i] & 0xFF
        if ord("a") <= i <= ord("z"):
            v = 0x34 + (i - ord("a"))
        new_cmap[i] = v
    struct.pack_into(">256H", rom, bz3.CHAR_MAP_ROM_OFF, *new_cmap)

    # 3. Install v3.3 sub_801AD040 hook (CACHE_SLOTS=48 -> frees 0x80183800..0x80184FFF = 6 KB!)
    ui_hook = mh33.assemble_hook()
    assert len(ui_hook) <= mh33.HOOK_MAX_BYTES
    rom[bz3.HOOK_ROM_OFF:bz3.HOOK_ROM_OFF + len(ui_hook)] = ui_hook
    rom[bz3.HOOK_ROM_OFF + len(ui_hook):bz3.HOOK_ROM_OFF + mh33.HOOK_MAX_BYTES] = bytes(mh33.HOOK_MAX_BYTES - len(ui_hook))
    print(f"[UI Hook] sub_801AD040 (CACHE_SLOTS={mh33.CACHE_SLOTS_V33}): {len(ui_hook)} / {mh33.HOOK_MAX_BYTES} B")

    # 4. Install Demo 960+ dynamic 1bpp font hook
    demo_tramp, demo_stub = assemble_demo_hook()
    assert bz3.HOOK_ROM_OFF + len(ui_hook) <= bz3.DEMO_TRAMP_OFF
    rom[bz3.DEMO_TRAMP_OFF:bz3.DEMO_TRAMP_OFF + len(demo_tramp)] = demo_tramp
    rom[bz3.DEMO_STUB_OFF:bz3.DEMO_STUB_OFF + len(demo_stub)] = demo_stub
    for soff in STRIDE_PATCH_OFFS:
        assert struct.unpack_from(">I", clean_z64, soff)[0] == 0x26100020
        struct.pack_into(">I", rom, soff, 0x26100002)

    # 5. Install v3.3 side-label hook (6 KB @ ROM 0x00FB0000 -> RDRAM 0x80183800..0x80184FFF)
    sl_tbl = slh33.build_table(ui_cmap)
    sl_code = slh33.assemble_side_hook()
    fw = struct.unpack_from(">I", sl_code, 0)[0]
    sl_init1, sl_init2, acc18_j = slh33.assemble_init_stubs(fw)
    assert bz3.DEMO_TRAMP_OFF + len(demo_tramp) <= bz3.INIT1_ROM_OFF
    rom[slh33.ROM_SL_OFF:slh33.ROM_SL_OFF + slh33.TOTAL_SZ] = bytes(slh33.TOTAL_SZ)
    rom[slh33.ROM_SL_OFF:slh33.ROM_SL_OFF + len(sl_tbl)] = sl_tbl
    rom[slh33.ROM_SL_OFF + slh33.TABLE_MAX:slh33.ROM_SL_OFF + slh33.TABLE_MAX + len(sl_code)] = sl_code
    rom[bz3.INIT1_ROM_OFF:bz3.INIT1_ROM_OFF + len(sl_init1)] = sl_init1
    rom[bz3.INIT2_ROM_OFF:bz3.INIT2_ROM_OFF + len(sl_init2)] = sl_init2
    rom[bz3.ACC18_ROM_OFF:bz3.ACC18_ROM_OFF + len(acc18_j)] = acc18_j
    print(f"[Side-Label Hook v3.3] tbl={len(sl_tbl)}/{slh33.TABLE_MAX}B, code={len(sl_code)}/{slh33.CODE_MAX}B, init1={len(sl_init1)}B, init2={len(sl_init2)}B ({len(slh33.SIDE_LABELS)} patterns)")

    # 6. Convert all 44 Demo cutscenes & build hybrid 1bpp Demo font @ 0xFD0000
    jp_meta = json.load(open(os.path.join(bz3.FULL_ZH_DIR, "demo_scripts_jp.json"), encoding="utf-8"))
    zh_p1 = json.load(open(os.path.join(bz3.FULL_ZH_DIR, "demo_zh_part1.json"), encoding="utf-8"))
    zh_p2 = json.load(open(os.path.join(bz3.FULL_ZH_DIR, "demo_zh_part2.json"), encoding="utf-8"))
    zh_raw = {**zh_p1, **zh_p2}

    zh_demos = {}
    rewrites_applied = 0
    for k in sorted(zh_raw.keys(), key=int):
        kid = int(k)
        blks = []
        for bi, b in enumerate(zh_raw[k]):
            tb = cc.convert(b)
            for did, bix, old, new, _ in bz3.COLLOQ_RULES:
                if did == kid and bix == bi:
                    assert old in tb, f"Missing rewrite rule in D{kid}[{bi}]: {old!r}"
                    tb = tb.replace(old, new)
                    rewrites_applied += 1
            blks.append(tb)
        zh_demos[k] = blks

    demo_chars = [" "]
    seen_dc = {" "}
    for k in sorted(zh_demos.keys(), key=int):
        for blk in zh_demos[k]:
            for ch in bz3.TAG_RE.sub("", blk):
                if ch not in seen_dc:
                    seen_dc.add(ch)
                    demo_chars.append(ch)

    demo_cmap: dict[str, int] = {}
    demo_font = bytearray()
    demo_src_stats = {"msg": 0, "zgdh": 0, "space": 0}
    demo_zgdh_chars = []
    for gid, ch in enumerate(demo_chars):
        demo_cmap[ch] = encode_demo_id(gid)
        gbytes, src = fh.render_glyph_1bpp_hybrid(ch)
        demo_font.extend(gbytes)
        demo_src_stats[src] += 1
        if src == "zgdh":
            demo_zgdh_chars.append(ch)

    assert bz3.ROM_DEMO_FONT_OFF + len(demo_font) <= 0x00FE0000
    rom[bz3.ROM_DEMO_FONT_OFF:bz3.ROM_DEMO_FONT_OFF + len(demo_font)] = demo_font
    demo_font_end = (bz3.ROM_DEMO_FONT_OFF + len(demo_font) + 15) & ~15

    # Explicit non-overlapping free ROM allocator (protects 0xFB0000..0xFB1800, 0xFC0000..demo_font_end!)
    alloc = bz3.Allocator([
        (0x00F90000, slh33.ROM_SL_OFF),
        (slh33.ROM_SL_OFF + slh33.TOTAL_SZ, 0x00FC0000),
        (demo_font_end, 0x00FE0000),
        (0x00FE1000, len(rom)),
    ])
    relocated_log = []

    def demo_va2off(va: int) -> int:
        return 0x0497A0 + (va - 0x8022DD40)

    demo_count = 0
    for dm in jp_meta:
        did = dm["demo_id"]
        if dm["duplicate_of"] is not None:
            continue
        zh_blocks = zh_demos[str(did)]
        u16_out = []
        new_blk_offs = []
        for bt in zh_blocks:
            new_blk_offs.append(len(u16_out) * 2)
            u16_out.extend(bz3.parse_demo_block(bt, demo_cmap))
        u16_out.append(0xFFFF)
        dec_bytes = struct.pack(f"<{len(u16_out)}H", *u16_out)
        assert len(dec_bytes) <= 0x3000
        pt_off = demo_va2off(int(dm["ptrs_va"], 16))
        struct.pack_into(f">{len(new_blk_offs)}H", rom, pt_off, *new_blk_offs)
        r0, r1 = int(dm["rom_start"], 16), int(dm["rom_end"], 16)
        bz3.write_or_reloc_bundle(rom, clean_z64, r0, r1, dec_bytes, alloc, f"demo_{did:02d}", relocated_log)
        demo_count += 1
    print(f"[Demo Scripts] Patched {demo_count} unique cutscenes")

    # 7. Patch Japanese-only textures & CI8 controller diagram (all 17 English stage logos untouched!)
    d_res, _ = bz3.dec_any(clean_z64, 0x2FC9B0)
    fh.patch_ab_prompt_hybrid_ci4(d_res, 0x80061400, 0x801B4CCC - 0x80184000, clean_z64, "確定")
    fh.patch_ab_prompt_hybrid_ci4(d_res, 0x80061400, 0x801B4CDC - 0x80184000, clean_z64, "返回")
    bz3.write_or_reloc_bundle(rom, clean_z64, 0x2FC9B0, 0x2FDDA0, bytes(d_res), alloc, "res_AB", relocated_log)

    d_sys, _ = bz3.dec_any(clean_z64, 0x2FC6B0)
    tzh3.apply_i4_list_v3(d_sys, tzh3.SYSERR_I4_V3)
    bz3.write_or_reloc_bundle(rom, clean_z64, 0x2FC6B0, 0x2FC9B0, bytes(d_sys), alloc, "syserr", relocated_log)

    d_kem, _ = bz3.dec_any(clean_z64, 0x302290)
    tzh3.apply_i4_list_v3(d_kem, tzh3.KEMCO_I4_V3)
    bz3.write_or_reloc_bundle(rom, clean_z64, 0x302290, 0x3030F0, bytes(d_kem), alloc, "kemco_exppak", relocated_log)

    d_cp, _ = bz3.dec_any(clean_z64, 0x31F7E0)
    tzh3.apply_i4_list_v3(d_cp, tzh3.CONTPAK_I4_V3)
    bz3.write_or_reloc_bundle(rom, clean_z64, 0x31F7E0, 0x32C6D0, bytes(d_cp), alloc, "contpak_I4", relocated_log)

    d_ms, _ = bz3.dec_any(clean_z64, 0x345E20)
    tzh3.apply_i4_list_v3(d_ms, tzh3.MAINSEL_I4_V3)
    bz3.write_or_reloc_bundle(rom, clean_z64, 0x345E20, 0x34C640, bytes(d_ms), alloc, "mainsel_I4", relocated_log)

    d_ctrl, _ = bz3.dec_any(clean_z64, ctrl31.BUNDLE_OFF)
    ctrl31.patch_controller_diagram(d_ctrl)
    bz3.write_or_reloc_bundle(rom, clean_z64, ctrl31.BUNDLE_OFF, ctrl31.BUNDLE_END, bytes(d_ctrl), alloc, "btn_diagram_CI8", relocated_log)

    d_rp, _ = bz3.dec_any(clean_z64, 0x3B0060)
    tzh3.apply_i4_list_v3(d_rp, [tzh3.RUMBLE_I4_V3])
    bz3.write_or_reloc_bundle(rom, clean_z64, 0x3B0060, 0x3B0850, bytes(d_rp), alloc, "stage_rumble", relocated_log)

    d_gm, _ = bz3.dec_any(clean_z64, 0x3D5280)
    tzh3.apply_i4_list_v3(d_gm, tzh3.GAME_I4_V3)
    bz3.write_or_reloc_bundle(rom, clean_z64, 0x3D5280, 0x3D75C0, bytes(d_gm), alloc, "game_help_I4", relocated_log)

    # Assert zero overlap between relocated bundles and v3.3 SL block
    for lbl, old_s, new_s, comp_len, slot_sz in relocated_log:
        ns = int(new_s, 16)
        assert not (ns < slh33.ROM_SL_OFF + slh33.TOTAL_SZ and ns + comp_len > slh33.ROM_SL_OFF), (
            f"OVERLAP: {lbl} [{ns:#x}..{ns+comp_len:#x}) vs SL [{slh33.ROM_SL_OFF:#x}..{slh33.ROM_SL_OFF+slh33.TOTAL_SZ:#x})"
        )

    # 8. Fix CRC, save ROM + IPS + report, verify IPS round-trip & record count
    dst_rom = OUT_DIR / "Daikatana_JP_zh_v3.4_candidate.z64"
    dst_ips = OUT_DIR / "Daikatana_JP_zh_v3.4_candidate.ips"
    dst_rep = OUT_DIR / "build_report_v3.4_candidate.json"

    crc1, crc2 = fix_n64_crc(rom)
    dst_rom.write_bytes(rom)
    ips = bz3.make_ips(bytes(clean_z64), bytes(rom))
    dst_ips.write_bytes(ips)
    assert bz3.apply_ips(bytes(clean_z64), ips) == bytes(rom), "IPS round-trip FAILED!"

    p, nrec = 5, 0
    while p < len(ips) and ips[p:p + 3] != b"EOF":
        sz = int.from_bytes(ips[p + 3:p + 5], "big")
        p += 5 + (3 if sz == 0 else sz)
        nrec += 1

    out_sha = hashlib.sha256(rom).hexdigest()
    changed = sum(1 for a, b in zip(clean_z64, rom) if a != b)
    report = {
        "version": "v3.4-candidate",
        "out_rom": str(dst_rom),
        "out_sha256": out_sha,
        "out_ips": str(dst_ips),
        "ips_bytes": len(ips),
        "ips_records": nrec,
        "changed_bytes": changed,
        "changed_pct": round(100.0 * changed / len(rom), 4),
        "crc1": f"{crc1:08X}",
        "crc2": f"{crc2:08X}",
        "pj64_rdb_key": f"[{crc1:08X}-{crc2:08X}-C:4A]",
        "cache_slots": mh33.CACHE_SLOTS_V33,
        "sl_rdram_range": f"{slh33.TABLE_VA:#x}..{slh33.CODE_VA + slh33.CODE_MAX:#x}",
        "sl_rom_range": f"{slh33.ROM_SL_OFF:#x}..{slh33.ROM_SL_OFF + slh33.TOTAL_SZ:#x}",
        "side_label_patterns": len(slh33.SIDE_LABELS),
        "side_label_table_bytes": len(sl_tbl),
        "side_label_code_bytes": len(sl_code),
        "stage_names_count": len(slh33.STAGE_NAMES_TRAD),
        "ui_glyphs": len(ui_cmap),
        "ui_stats": ui_stats,
        "demo_glyphs": len(demo_chars),
        "demo_msg_eblc": demo_src_stats["msg"],
        "demo_zgdh_fill": demo_src_stats["zgdh"],
        "colloquial_rewrites": rewrites_applied,
        "relocated_bundles": relocated_log,
        "free_tail_remaining": alloc.remaining(),
        "v34_changes": [
            "All v3.3 fixes preserved (6KB DMA-safe RDRAM side-label block, CACHE_SLOTS=48, suffix matcher for all 8 pickup/skill banners, low-res sp_16x16 + rsp_dl_next sync, Ep4M6 fix)",
            "Fix ContPak populated save/load status box overflow & mislabeling on combined line 'POWER   :%d  EXP:%3d' (ROM 0x0386f8): previously matched prefix 'POWER' and drew 力量 at x=564..594 (overflowing right border x=572..575 and labeling EXP as 力量); now draws '力量          經驗' cleanly beneath POWER and EXP inside the status box (MODE_BELOW, dy=-3)."
        ],
    }
    dst_rep.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n[v3.4-candidate VERIFIED]")
    print(f"  ROM    : {dst_rom}")
    print(f"  SHA256 : {out_sha}")
    print(f"  CRC    : {crc1:08X} / {crc2:08X}  ({report['pj64_rdb_key']})")
    print(f"  IPS    : {dst_ips} ({len(ips)} B, {nrec} records, round-trip EXACT MATCH)")
    print(f"  Free   : {alloc.remaining()} B")
    print(f"  Reloc  : {relocated_log}")


if __name__ == "__main__":
    main()
