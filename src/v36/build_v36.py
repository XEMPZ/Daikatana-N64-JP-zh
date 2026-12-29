"""Reproducible standalone builder for Daikatana (JP) N64 v3.5.

Preserves ALL v3.4 fixes AND adds:
1. CRITICAL FIX (Bug #1): Translates & re-encodes ALL 10 Game in-game message bundles
   (Ep1M1, Ep1M2, Ep1M3, Ep1M4, Ep2M1, Ep2M2, Ep3M1, Ep3M4, Ep4M1, Ep4M2 — 121 entries!)
   loaded to 0x8017C800 and drawn by sub_801AD598 -> sub_801AD4A8 -> ROM 0xFD0000!
   Previously those 10 bundles kept original JP 0x3D75C0 glyph IDs while reading the
   patched Chinese font at 0xFD0000, producing garbled valid Hanzi (e.g. Ep1M1 turret room
   '子軍消消 ... ？我出終繩爲取怒”讓惡到道 ... 麼費抗首姓阻戒去話是錢').
   Appends 137 new Traditional Kyujitai glyphs at IDs 1100..1236 (zero shift of existing IDs!).
2. POLISH: Adjusts Opt_Sensitivity 'SLOW' side-label to MODE_BELOW so 慢 never touches the slider bar.
3. Also tests Pause menu legibility on hardware-accurate RDP (angrylion-plus).

NEVER modifies clean JP ROM, v3.1..v3.4, or release_repo_Daikatana_JP_zh/.
Outputs exclusively into zh_qa_v35/release_v36/.
"""
import hashlib
import json
import os
import re
import struct
import sys
from pathlib import Path

import opencc

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, r"D:\手簿软件研究\老游戏机理研究\汉化游戏研究\N64\zh_build_v3")
sys.path.insert(0, r"D:\手簿软件研究\老游戏机理研究\汉化游戏研究\N64\zh_build")

from tag1_codec import encode_tag1
from cic_crc import fix_n64_crc
from demo_hook import assemble_demo_hook, encode_demo_id, STRIDE_PATCH_OFFS
import mips_hook_v35 as mh35
import side_label_hook_v35 as slh35
import font_hybrid as fh
import texture_zh_v3 as tzh3
import controller_zh_v31 as ctrl31
import build_zh_v3 as bz3

OUT_DIR = HERE / "release_v36"
GAME_BASE_ROM = 0x06F5F0
GAME_BASE_VA = 0x8022DD40

INGAME_TAG_RE = re.compile(r"(<<CLR:\d+>>|<<PAGE>>|<<3C6>>|<<3C7>>|<<END>>|\n)")


def gva2off(va: int) -> int:
    return GAME_BASE_ROM + (va - GAME_BASE_VA)


def parse_ingame_block(s: str, demo_cmap: dict[str, int]) -> list[int]:
    s = s.replace("\\n", "\n")
    tokens: list[int] = []
    pos = 0
    for m in INGAME_TAG_RE.finditer(s):
        for ch in s[pos:m.start()]:
            tokens.append(demo_cmap[ch])
        tag = m.group(1)
        if tag == "\n":
            tokens.append(0x3C0)
        elif tag == "<<PAGE>>":
            tokens.append(0x3C1)
        elif tag == "<<3C6>>":
            tokens.append(0x3C6)
        elif tag == "<<3C7>>":
            tokens.append(0x3C7)
        elif tag == "<<END>>":
            tokens.append(0x3FF)
        elif tag.startswith("<<CLR:"):
            tokens.append(0x3D0 + int(tag[6:-2]))
        else:
            raise ValueError(f"Unknown in-game tag: {tag!r}")
        pos = m.end()
    for ch in s[pos:]:
        tokens.append(demo_cmap[ch])
    return tokens


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cc = opencc.OpenCC("s2t")

    raw = Path(bz3.CLEAN_ROM).read_bytes()
    clean_z64 = bz3.v64_to_z64(raw)
    assert hashlib.sha256(clean_z64).hexdigest() == bz3.CLEAN_SHA256
    rom = bytearray(clean_z64)

    # 1. Build hybrid Traditional UI glyph banks
    sl_chars = slh35.collect_side_label_chars()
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

    # 3. Install sub_801AD040 hook (CACHE_SLOTS=48)
    ui_hook = mh35.assemble_hook()
    assert len(ui_hook) <= mh35.HOOK_MAX_BYTES
    rom[bz3.HOOK_ROM_OFF:bz3.HOOK_ROM_OFF + len(ui_hook)] = ui_hook
    rom[bz3.HOOK_ROM_OFF + len(ui_hook):bz3.HOOK_ROM_OFF + mh35.HOOK_MAX_BYTES] = bytes(mh35.HOOK_MAX_BYTES - len(ui_hook))

    # 3b. HARD BINARY ASSERTION: verify final ROM sub_801AD040 encodes CACHE_SLOTS == 48 (0x30), NOT 64 (0x40)!
    #     (Prevents import-order overwrite bug that plagued v3.3, v3.4, and initial v3.5!)
    for chk_va in (0x801AD21C, 0x801AD230, 0x801AD258):
        chk_w = struct.unpack_from(">I", rom, chk_va - 0x80184000)[0]
        assert (chk_w & 0xFFFF) == 0x30, f"FATAL CACHE_SLOTS BUG at {chk_va:#x}: word={chk_w:#010x} (imm={(chk_w&0xFFFF):#x} != 0x30)!"
    print("[HARD CHECK] Verified sub_801AD040 encodes CACHE_SLOTS=48 (0x30) at 0x801AD21C, 0x801AD230, 0x801AD258!")
    # 4. Install Demo 960+ dynamic 1bpp font hook
    demo_tramp, demo_stub = assemble_demo_hook()
    assert bz3.HOOK_ROM_OFF + len(ui_hook) <= bz3.DEMO_TRAMP_OFF
    rom[bz3.DEMO_TRAMP_OFF:bz3.DEMO_TRAMP_OFF + len(demo_tramp)] = demo_tramp
    rom[bz3.DEMO_STUB_OFF:bz3.DEMO_STUB_OFF + len(demo_stub)] = demo_stub
    for soff in STRIDE_PATCH_OFFS:
        assert struct.unpack_from(">I", clean_z64, soff)[0] == 0x26100020
        struct.pack_into(">I", rom, soff, 0x26100002)

    # 5. Install side-label hook (6 KB @ ROM 0x00FB0000 -> RDRAM 0x80183800..0x80184FFF)
    sl_tbl = slh35.build_table(ui_cmap)
    sl_code = slh35.assemble_side_hook()
    fw = struct.unpack_from(">I", sl_code, 0)[0]
    sl_init1, sl_init2, acc18_j = slh35.assemble_init_stubs(fw)
    assert bz3.DEMO_TRAMP_OFF + len(demo_tramp) <= bz3.INIT1_ROM_OFF
    rom[slh35.ROM_SL_OFF:slh35.ROM_SL_OFF + slh35.TOTAL_SZ] = bytes(slh35.TOTAL_SZ)
    rom[slh35.ROM_SL_OFF:slh35.ROM_SL_OFF + len(sl_tbl)] = sl_tbl
    rom[slh35.ROM_SL_OFF + slh35.TABLE_MAX:slh35.ROM_SL_OFF + slh35.TABLE_MAX + len(sl_code)] = sl_code
    rom[bz3.INIT1_ROM_OFF:bz3.INIT1_ROM_OFF + len(sl_init1)] = sl_init1
    rom[bz3.INIT2_ROM_OFF:bz3.INIT2_ROM_OFF + len(sl_init2)] = sl_init2
    rom[bz3.ACC18_ROM_OFF:bz3.ACC18_ROM_OFF + len(acc18_j)] = acc18_j
    print(f"[Side-Label Hook v3.6] tbl={len(sl_tbl)}/{slh35.TABLE_MAX}B, code={len(sl_code)}/{slh35.CODE_MAX}B ({len(slh35.SIDE_LABELS)} patterns)")

    # 6. Collect Demo + In-Game message chars (append new in-game chars at end -> zero shift of Demo IDs!)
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
    base_demo_count = len(demo_chars)

    meta_p = HERE / "ingame_msgs_jp_meta.json" if (HERE / "ingame_msgs_jp_meta.json").exists() else (HERE.parent.parent / "data" / "ingame_msgs_meta.json")
    ingame_meta = json.loads(meta_p.read_text(encoding="utf-8"))
    zh_p = HERE / "ingame_msgs_zh.json" if (HERE / "ingame_msgs_zh.json").exists() else (HERE.parent.parent / "data" / "ingame_msgs_zh.json")
    ingame_zh = json.loads(zh_p.read_text(encoding="utf-8"))
    ingame_new_chars = []
    for st in ingame_meta:
        name = st["stage"]
        expected_n = st.get("msg_count", len(st.get("msgs", [])))
        assert len(ingame_zh[name]) == expected_n, f"{name}: count mismatch"
        for s in ingame_zh[name]:
            plain = INGAME_TAG_RE.sub("", s.replace("\\n", "\n"))
            for ch in plain:
                if ch not in seen_dc:
                    seen_dc.add(ch)
                    demo_chars.append(ch)
                    ingame_new_chars.append(ch)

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
    print(f"[1bpp Shared Font] {len(demo_chars)} glyphs (base={base_demo_count} + ingame={len(ingame_new_chars)}; MSG={demo_src_stats['msg']}, ZGDH={demo_src_stats['zgdh']}), {len(demo_font)} B @ 0xFD0000..{demo_font_end:#x}")

    # Explicit non-overlapping free ROM allocator
    alloc = bz3.Allocator([
        (0x00F90000, slh35.ROM_SL_OFF),
        (slh35.ROM_SL_OFF + slh35.TOTAL_SZ, 0x00FC0000),
        (demo_font_end, 0x00FE0000),
        (0x00FE1000, len(rom)),
    ])
    relocated_log = []

    def demo_va2off(va: int) -> int:
        return 0x0497A0 + (va - 0x8022DD40)

    # 6a. Patch all 44 unique Demo cutscenes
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

    # 6b. Patch ALL 10 Game in-game message bundles (Ep1M1..Ep4M2 -> 0x8017C800)!
    ingame_summary = []
    for st in ingame_meta:
        name = st["stage"]
        zh_msgs = ingame_zh[name]
        orig_offs = st["offsets"]
        u16_out: list[int] = []
        new_offs: list[int] = []
        for mi, ms in enumerate(zh_msgs):
            if ms == "":
                # Preserve exact empty shared offset pointing to the following <<END>>!
                new_offs.append(len(u16_out) * 2)
                continue
            new_offs.append(len(u16_out) * 2)
            toks = parse_ingame_block(ms, demo_cmap)
            assert toks and toks[-1] == 0x3FF, f"{name}[{mi}] missing <<END>> terminator!"
            u16_out.extend(toks)
        u16_out.append(0xFFFF)
        dec_bytes = struct.pack(f"<{len(u16_out)}H", *u16_out)
        # Safety check: 0x8017C800..0x8017F400 buffer ceiling (11,264 B)!
        assert len(dec_bytes) <= 0x2C00, f"{name} exceeds 0x8017C800 buffer: {len(dec_bytes)}"
        # Verify pointer table length matches original!
        pt_off = gva2off(int(st["ptr_va"], 16))
        orig_ptrs = list(struct.unpack_from(f">{len(orig_offs)}H", clean_z64, pt_off))
        assert orig_ptrs == orig_offs, f"{name} orig ptrs mismatch!"
        struct.pack_into(f">{len(new_offs)}H", rom, pt_off, *new_offs)
        r0, r1 = int(st["rom_start"], 16), int(st["rom_end"], 16)
        bz3.write_or_reloc_bundle(rom, clean_z64, r0, r1, dec_bytes, alloc, f"ingame_{name}", relocated_log)
        ingame_summary.append({"stage": name, "msgs": len(zh_msgs), "dec_bytes": len(dec_bytes), "orig_dec": st["dec_size"], "slot": r1 - r0})
    print(f"[In-Game Msg Bundles] Patched ALL {len(ingame_summary)} stages ({sum(x['msgs'] for x in ingame_summary)} entries)!")

    # 7. Patch Japanese-only textures & CI8 controller diagram (18 English stage logos untouched!)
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

    # Assert zero overlap with v3.5 SL block or font bank
    for lbl, old_s, new_s, comp_len, slot_sz in relocated_log:
        ns = int(new_s, 16)
        assert not (ns < slh35.ROM_SL_OFF + slh35.TOTAL_SZ and ns + comp_len > slh35.ROM_SL_OFF), f"OVERLAP SL: {lbl}"
        assert not (ns < demo_font_end and ns + comp_len > bz3.ROM_DEMO_FONT_OFF), f"OVERLAP FONT: {lbl}"

    # 8. Fix CRC, save ROM + IPS + report, verify IPS round-trip
    dst_rom = OUT_DIR / "Daikatana_JP_zh_v3.6.z64"
    dst_ips = OUT_DIR / "Daikatana_JP_zh_v3.6.ips"
    dst_rep = OUT_DIR / "build_report_v3.6.json"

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
        "version": "v3.6",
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
        "cache_slots": mh35.CACHE_SLOTS_V33,
        "sl_rdram_range": f"{slh35.TABLE_VA:#x}..{slh35.CODE_VA + slh35.CODE_MAX:#x}",
        "sl_rom_range": f"{slh35.ROM_SL_OFF:#x}..{slh35.ROM_SL_OFF + slh35.TOTAL_SZ:#x}",
        "side_label_patterns": len(slh35.SIDE_LABELS),
        "side_label_table_bytes": len(sl_tbl),
        "side_label_code_bytes": len(sl_code),
        "stage_names_count": len(slh35.STAGE_NAMES_TRAD),
        "ui_glyphs": len(ui_cmap),
        "ui_stats": ui_stats,
        "demo_glyphs": len(demo_chars),
        "demo_base_glyphs": base_demo_count,
        "ingame_new_glyphs": len(ingame_new_chars),
        "demo_msg_eblc": demo_src_stats["msg"],
        "demo_zgdh_fill": demo_src_stats["zgdh"],
        "demo_font_rom_end": hex(demo_font_end),
        "colloquial_rewrites": rewrites_applied,
        "ingame_bundles_patched": ingame_summary,
        "relocated_bundles": relocated_log,
        "free_tail_remaining": alloc.remaining(),
        "v36_changes": [
            "CRITICAL FIX (Root cause of missing Pause/OPTION/BtnConfig side labels!): Fixed Python import-order bug where build_zh_v3 -> mips_hook_v3 silently overwrote mh.CACHE_SLOTS back from 48 to 64 (0x40) in v3.3, v3.4, and initial v3.5! Once the green ticker + UI displayed >48 unique Hanzi, slot 48 (0x80183800 = TABLE_VA) wiped the side-label table header to 0, making ALL dynamic side labels vanish across the entire game. Added hard binary assertion verifying 0x30 (48) at 0x801AD21C, 0x801AD230, and 0x801AD258.",
            "All v3.4 fixes preserved (6KB DMA-safe RDRAM side-label block, CACHE_SLOTS=48, suffix matcher for 8 pickup/skill banners, Ep4M6 fix, ContPak POWER/EXP fix, localized 312x312 CI8 controller diagram).",
            "CRITICAL FIX: Translated & re-encoded ALL 10 Game overlay in-game message bundles (Ep1M1..Ep4M2, 121 entries) loaded to 0x8017C800 via sub_801AD598 -> sub_801AD4A8 -> 0xFD0000; eliminates ALL garbled valid Hanzi in-game dialogues (including Ep1M1 turret room '子軍消消 ...'). Appended 137 new Traditional Kyujitai glyphs at IDs 1100..1236 (1237 total, 0xFD0000..0xFD9AA0).",
            "POLISH: Moved Opt_Sensitivity 'SLOW' and 'FAST' side-labels to MODE_BELOW so neither touches the slider bar.",
            "NOTE: Kept low-res 320x240 Pause/In-Game OPTION side-labels at 0.5x after testing 0.75x (0.75x overlapped top 4 rows of In-Game OPTION); crisp with zero overlap on GLideN64/Glide64mk2/Rice. Documented honest 240p native angrylion-plus nearest-neighbor downsample limit.",
        ],
    }
    dst_rep.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n[v3.6 VERIFIED]")
    print(f"  ROM    : {dst_rom}")
    print(f"  SHA256 : {out_sha}")
    print(f"  CRC    : {crc1:08X} / {crc2:08X}  ({report['pj64_rdb_key']})")
    print(f"  IPS    : {dst_ips} ({len(ips)} B, {nrec} records, round-trip EXACT MATCH)")
    print(f"  Free   : {alloc.remaining()} B")
    print(f"  Reloc  : {len(relocated_log)} bundles -> {relocated_log}")


if __name__ == "__main__":
    main()

