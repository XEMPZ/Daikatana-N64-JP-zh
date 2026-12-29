"""Build Daikatana (JP) N64 v3.0 — Traditional (Kyujitai) MS Gothic + ZhengGeDianHei-16 Hybrid
+ English-Preserving Small-Chinese Side Labels + 6 Non-JIS Colloquial Char Rewrites.

Outputs (keeps v1.1 and v2.0 untouched in zh_build\\):
- zh_build_v3\\Daikatana_JP_zh_v3.0.z64
- zh_build_v3\\Daikatana_JP_zh_v3.0.ips
- zh_build_v3\\build_report_v3.0.json
- Artifact comparison PNG: colloquial_rewrite_compare.png
"""
import hashlib
import json
import os
import re
import struct
import sys
from pathlib import Path

import numpy as np
import opencc
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, r"D:\手簿软件研究\老游戏机理研究\汉化游戏研究\N64\zh_build")

from tag1_codec import decode_tag1, encode_tag1
from cic_crc import fix_n64_crc
from demo_hook import assemble_demo_hook, encode_demo_id, DEMO_TRAMP_VA, SUB_801AD4A8_VA, STRIDE_PATCH_OFFS
from mips_hook_v3 import assemble_hook, HOOK_VA, HOOK_MAX_BYTES, CACHE_SLOTS_V3
import font_hybrid as fh
import side_label_hook as slh
import texture_zh_v3 as tzh3
import controller_zh_v31 as ctrl31

CLEAN_ROM = r"D:\手簿软件研究\老游戏机理研究\汉化游戏研究\N64\0350 - John Romero's Daikatana (Japan)(Kemco)(128Mb).n64"
CLEAN_SHA256 = "d733debf3a38c643127d58e84b086f44948bd630bf6449030db8cea1ca51abf8"
FULL_ZH_DIR = r"C:\Users\evilbaby\.gemini\antigravity\brain\1fdc31f7-5a7e-46c8-8772-a8d146c1a11b\scratch\full_zh"
ART_DIR = Path(r"C:\Users\evilbaby\.gemini\antigravity\brain\1fdc31f7-5a7e-46c8-8772-a8d146c1a11b")

BANK8_OFF, BANK8_END = 0x2FAEE0, 0x2FB590
BANK16_OFF, BANK16_END = 0x2FB590, 0x2FC6B0
HOOK_ROM_OFF = HOOK_VA - 0x80184000
DEMO_TRAMP_OFF = DEMO_TRAMP_VA - 0x80184000
DEMO_STUB_OFF = SUB_801AD4A8_VA - 0x80184000
INIT1_ROM_OFF = slh.INIT_VA_1 - 0x80184000
INIT2_ROM_OFF = slh.INIT_VA_2 - 0x80184000
ACC18_ROM_OFF = slh.SUB_ACC18_VA - 0x80184000
CHAR_MAP_ROM_OFF = 0x801B4A8C - 0x80184000

ROM_BANK_16_OFF = 0x00F85000
RELOC_A_START, RELOC_A_END = 0x00F90000, 0x00FC0000
ROM_BANK_12_OFF = 0x00FC0000
ROM_DEMO_FONT_OFF = 0x00FD0000
ROM_SL_OFF = slh.ROM_SL_OFF  # 0x00FE0000..0x00FE1000

TAG_RE = re.compile(r"(<<C:0x[0-9a-fA-F]+>>|<<PAGE>>|<<END>>|\n)")

COLLOQ_RULES = [
    (3,  3, "嗯…其實…", "唔…其實…", "嗯→唔"),
    (3,  8, "非揍扁他不可", "非痛擊他不可", "揍→痛擊"),
    (4, 11, "嗯…在要塞外面", "唔…在要塞外面", "嗯→唔"),
    (5,  0, "嗯…\n", "唔…\n", "嗯→唔"),
    (13, 3, "嗯？", "唔？", "嗯→唔"),
    (15, 7, "嗯…", "唔…", "嗯→唔"),
    (16, 10, "真是夠破敗的村子啊", "真是太破敗的村子啊", "夠→太"),
    (23, 10, "嗯？…對了", "唔？…對了", "嗯→唔"),
    (31, 1, "打趴在這兒", "打倒在這兒", "趴→倒"),
    (32, 1, "嗯…我沒事", "唔…我沒事", "嗯→唔"),
    (34, 4, "集中力不夠吧", "集中力不足吧", "夠→足"),
    (38, 3, "捅進那麼猛烈的能量裏", "刺進那麼猛烈的能量裏", "捅→刺"),
    (43, 3, "不是凡人能夠掌控的", "不是凡人所能掌控的", "夠→所"),
    (43, 27, "躲進那口棺材裏", "藏進那口棺材裏", "躲→藏"),
]


def v64_to_z64(raw: bytes) -> bytearray:
    assert raw[:4] == b"\x37\x80\x40\x12"
    z = bytearray(len(raw))
    z[0::2] = raw[1::2]
    z[1::2] = raw[0::2]
    return z


def dec_any(buf: bytes, off: int) -> tuple[bytearray, int]:
    tag = buf[off]
    if tag == 1:
        return decode_tag1(buf, off)
    elif tag == 0:
        sz = struct.unpack_from(">I", buf, off + 1)[0]
        return bytearray(buf[off + 5 : off + 5 + sz]), sz + 5
    raise ValueError(f"Unknown tag {tag} at {off:#x}")


class Allocator:
    def __init__(self, ranges: list[tuple[int, int]]):
        self.ranges = [[s, e] for s, e in ranges]

    def alloc(self, size: int, align: int = 16) -> int:
        for r in self.ranges:
            cur = (r[0] + align - 1) & ~(align - 1)
            if cur + size <= r[1]:
                r[0] = cur + size
                return cur
        raise MemoryError(f"Out of free ROM space requesting {size} B! remaining={self.remaining()}")

    def remaining(self) -> int:
        return sum(e - s for s, e in self.ranges)


def make_ips(orig: bytes, mod: bytes) -> bytes:
    assert len(orig) == len(mod)
    out = bytearray(b"PATCH")
    i, n = 0, len(orig)
    while i < n:
        if orig[i] == mod[i]:
            i += 1
            continue
        start = i
        while i < n and (mod[i] != orig[i] or (i + 5 < n and orig[i:i + 5] != mod[i:i + 5])):
            i += 1
            if i - start >= 0xFFFF:
                break
        chunk = mod[start:i]
        if start == 0x454F46:
            start -= 1
            chunk = mod[start:i]
        out.extend(start.to_bytes(3, "big"))
        out.extend(len(chunk).to_bytes(2, "big"))
        out.extend(chunk)
    out.extend(b"EOF")
    return bytes(out)


def apply_ips(orig: bytes, ips: bytes) -> bytes:
    assert ips[:5] == b"PATCH"
    buf = bytearray(orig)
    p = 5
    while p < len(ips):
        if ips[p:p + 3] == b"EOF":
            break
        off = int.from_bytes(ips[p:p + 3], "big")
        sz = int.from_bytes(ips[p + 3:p + 5], "big")
        p += 5
        if sz == 0:
            rle_sz = int.from_bytes(ips[p:p + 2], "big")
            val = ips[p + 2]
            p += 3
            buf[off:off + rle_sz] = bytes([val]) * rle_sz
        else:
            buf[off:off + sz] = ips[p:p + sz]
            p += sz
    return bytes(buf)


def find_triples(rom: bytes, old_start: int, old_end: int) -> list[int]:
    pat = struct.pack(">III", 0x8036A000, old_start, old_end)
    hits = []
    idx = 0
    while True:
        p = rom.find(pat, idx, 0x2FAEE0)
        if p == -1:
            break
        hits.append(p)
        idx = p + 4
    return hits


def write_or_reloc_bundle(rom: bytearray, clean_z64: bytes, old_start: int, old_end: int, new_dec: bytes, alloc: Allocator, label: str, relocated_log: list):
    comp = encode_tag1(new_dec)
    chk, _ = decode_tag1(comp, 0)
    assert chk == new_dec, f"tag-1 round-trip failed for {label}!"
    slot_sz = old_end - old_start
    if len(comp) <= slot_sz:
        rom[old_start:old_start + len(comp)] = comp
        if len(comp) < slot_sz:
            rom[old_start + len(comp):old_end] = bytes(slot_sz - len(comp))
    else:
        hits = find_triples(clean_z64, old_start, old_end)
        assert hits, f"Cannot relocate {label}: no triple found!"
        new_start = alloc.alloc(len(comp), align=16)
        new_end = new_start + len(comp)
        rom[new_start:new_end] = comp
        for h in hits:
            struct.pack_into(">II", rom, h + 4, new_start, new_end)
        relocated_log.append((label, hex(old_start), hex(new_start), len(comp), slot_sz))


def parse_demo_block(s: str, demo_cmap: dict[str, int]) -> list[int]:
    tokens = []
    pos = 0
    for m in TAG_RE.finditer(s):
        chunk = s[pos:m.start()]
        for ch in chunk:
            tokens.append(demo_cmap[ch])
        tag = m.group(1)
        if tag == "\n":
            tokens.append(960)
        elif tag == "<<PAGE>>":
            tokens.append(961)
        elif tag == "<<END>>":
            tokens.append(1023)
        elif tag.startswith("<<C:"):
            tokens.append(int(tag[4:-2], 16))
        pos = m.end()
    for ch in s[pos:]:
        tokens.append(demo_cmap[ch])
    return tokens


def render_colloquial_compare_png():
    pairs = [
        ("Demo 03[08] 揍→痛擊", "可惡的三島！非揍扁他不可！！", "可惡的三島！非痛擊他不可！！"),
        ("Demo 16[10] 夠→太",   "真是夠破敗的村子啊…",         "真是太破敗的村子啊…"),
        ("Demo 31[01] 趴→倒",   "本大爺這就把你打趴在這兒！！", "本大爺這就把你打倒在這兒！！"),
        ("Demo 34[04] 夠→足",   "大概是集中力不夠吧…",         "大概是集中力不足吧…"),
        ("Demo 38[03] 捅→刺",   "捅進那麼猛烈的能量裏，",       "刺進那麼猛烈的能量裏，"),
        ("Demo 43[03] 夠→所",   "不是凡人能夠掌控的…",         "不是凡人所能掌控的…"),
        ("Demo 43[27] 躲→藏",   "躲進那口棺材裏…",             "藏進那口棺材裏…"),
        ("Demo 05[00] 嗯→唔",   "嗯… 你們是…誰？",             "唔… 你們是…誰？"),
    ]
    lf_sm = ImageFont.truetype(r"C:\Windows\Fonts\msjh.ttc", 13)
    lf_bd = ImageFont.truetype(r"C:\Windows\Fonts\msjhbd.ttc", 18)

    SC = 2
    W = 1180
    RH = 52
    H = 78 + len(pairs) * RH + 20
    im = Image.new("RGB", (W, H), (14, 14, 18))
    dr = ImageDraw.Draw(im)
    dr.text((18, 12), "试验 2a：6 个日文完全缺失的口语字 — 书面化替换前后对比（MS Gothic + 正格点黑16 混排，2×放大）", fill=(255, 225, 130), font=lf_bd)
    dr.text((18, 42), "红线 = 原字库缺失（正格点黑16补）  |  青线 = 原字库无16px点阵（正格点黑16补）  |  无线 = MS Gothic 原生16px点阵（全14处替换后，6个非JIS口语字清零）", fill=(195, 195, 205), font=lf_sm)

    def draw_s(text, x, y):
        arr = np.zeros((19, len(text) * 16, 3), dtype=np.uint8)
        for i, ch in enumerate(text):
            if ch == " ":
                continue
            m, src = fh.render_hybrid_mask(ch, 16)
            arr[:16, i*16:(i+1)*16][m > 0] = (240, 240, 240)
            if src == "zgdh":
                is_miss = fh._msg_cmap.get(ord(ch)) is None
                arr[17:18, i*16+4:i*16+12] = (255, 80, 80) if is_miss else (70, 175, 255)
        st = Image.fromarray(arr, mode="RGB").resize((len(text) * 16 * SC, 19 * SC), Image.Resampling.NEAREST)
        im.paste(st, (x, y))

    for i, (lbl, before, after) in enumerate(pairs):
        y = 78 + i * RH
        dr.rectangle([16, y - 4, W - 16, y + RH - 10], fill=(0, 0, 0), outline=(55, 55, 70))
        dr.text((26, y + 8), lbl, fill=(175, 195, 230), font=lf_sm)
        draw_s(before, 200, y)
        dr.text((640, y + 8), "→", fill=(255, 210, 100), font=lf_bd)
        draw_s(after, 670, y)

    out_p = ART_DIR / "colloquial_rewrite_compare.png"
    im.save(out_p)
    print(f"[Compare PNG] Saved {out_p} ({im.size})")


def main():
    cc = opencc.OpenCC("s2t")

    # 1. Load clean ROM
    raw = open(CLEAN_ROM, "rb").read()
    clean_z64 = v64_to_z64(raw)
    assert hashlib.sha256(clean_z64).hexdigest() == CLEAN_SHA256
    rom = bytearray(clean_z64)

    # 2. Build hybrid Traditional UI glyph banks (for side labels ONLY — original English strings stay intact!)
    sl_chars = slh.collect_side_label_chars()
    ui_cmap, bank16_data, bank12_data, ui_stats = fh.build_hybrid_ui_banks(sl_chars)
    assert ROM_BANK_16_OFF + len(bank16_data) <= RELOC_A_START
    assert ROM_BANK_12_OFF + len(bank12_data) <= ROM_DEMO_FONT_OFF
    rom[ROM_BANK_16_OFF:ROM_BANK_16_OFF + len(bank16_data)] = bank16_data
    rom[ROM_BANK_12_OFF:ROM_BANK_12_OFF + len(bank12_data)] = bank12_data
    print(f"[UI Hybrid Font] {len(ui_cmap)} glyphs (MSG16={ui_stats['msg16']}, ZGDH16={ui_stats['zgdh16']}: {''.join(ui_stats['zgdh16_chars'])})")

    # Repack 8x8 & 16x16 ASCII banks (a-z moved to 0x34..0x4D, truncated to 80 slots) — original English glyphs UNTOUCHED!
    for src_off, end_off, slot_sz in [(BANK8_OFF, BANK8_END, 64), (BANK16_OFF, BANK16_END, 128)]:
        orig_dec, _ = dec_any(clean_z64, src_off)
        new_dec = bytearray(80 * slot_sz)
        new_dec[0:0x34 * slot_sz] = orig_dec[0:0x34 * slot_sz]
        for k in range(26):
            new_dec[(0x34 + k) * slot_sz:(0x35 + k) * slot_sz] = orig_dec[(0x85 + k) * slot_sz:(0x86 + k) * slot_sz]
        comp = encode_tag1(bytes(new_dec))
        assert len(comp) <= (end_off - src_off)
        rom[src_off:src_off + len(comp)] = comp
        rom[src_off + len(comp):end_off] = bytes((end_off - src_off) - len(comp))

    orig_cmap = list(struct.unpack_from(">256H", clean_z64, CHAR_MAP_ROM_OFF))
    new_cmap = [0] * 256
    for i in range(0x80):
        v = orig_cmap[i] & 0xFF
        if ord("a") <= i <= ord("z"):
            v = 0x34 + (i - ord("a"))
        new_cmap[i] = v
    struct.pack_into(">256H", rom, CHAR_MAP_ROM_OFF, *new_cmap)

    # Install v3 sub_801AD040 hook (CACHE_SLOTS = 64 -> frees 0x80184000..0x80184FFF!)
    ui_hook = assemble_hook()
    assert len(ui_hook) <= HOOK_MAX_BYTES
    rom[HOOK_ROM_OFF:HOOK_ROM_OFF + len(ui_hook)] = ui_hook
    rom[HOOK_ROM_OFF + len(ui_hook):HOOK_ROM_OFF + HOOK_MAX_BYTES] = bytes(HOOK_MAX_BYTES - len(ui_hook))
    print(f"[UI Hook] sub_801AD040 (CACHE_SLOTS={CACHE_SLOTS_V3}): {len(ui_hook)} / {HOOK_MAX_BYTES} B")

    # 3. Install Demo 960+ dynamic 1bpp font hook
    demo_tramp, demo_stub = assemble_demo_hook()
    assert HOOK_ROM_OFF + len(ui_hook) <= DEMO_TRAMP_OFF
    rom[DEMO_TRAMP_OFF:DEMO_TRAMP_OFF + len(demo_tramp)] = demo_tramp
    rom[DEMO_STUB_OFF:DEMO_STUB_OFF + len(demo_stub)] = demo_stub
    for soff in STRIDE_PATCH_OFFS:
        assert struct.unpack_from(">I", clean_z64, soff)[0] == 0x26100020
        struct.pack_into(">I", rom, soff, 0x26100002)

    # 4. Install English-preserving small-Chinese side-label hook (table + code @ ROM 0xFE0000 -> RDRAM 0x80184000)
    sl_tbl = slh.build_table(ui_cmap)
    sl_code = slh.assemble_side_hook()
    fw = struct.unpack_from(">I", sl_code, 0)[0]
    sl_init1, sl_init2, acc18_j = slh.assemble_init_stubs(fw)
    assert DEMO_TRAMP_OFF + len(demo_tramp) <= INIT1_ROM_OFF, "Demo trampoline overlaps init1!"
    rom[ROM_SL_OFF:ROM_SL_OFF + len(sl_tbl)] = sl_tbl
    rom[ROM_SL_OFF + slh.TABLE_MAX:ROM_SL_OFF + slh.TABLE_MAX + len(sl_code)] = sl_code
    rom[INIT1_ROM_OFF:INIT1_ROM_OFF + len(sl_init1)] = sl_init1
    rom[INIT2_ROM_OFF:INIT2_ROM_OFF + len(sl_init2)] = sl_init2
    rom[ACC18_ROM_OFF:ACC18_ROM_OFF + len(acc18_j)] = acc18_j
    print(f"[Side-Label Hook] tbl={len(sl_tbl)}B, code={len(sl_code)}B, init1={len(sl_init1)}B, init2={len(sl_init2)}B ({len(slh.SIDE_LABELS)} patterns)")

    # 5. Convert ALL 44 Demo cutscene scripts to Traditional (s2t Kyujitai) + 6-colloquial-char rewrites
    jp_meta = json.load(open(os.path.join(FULL_ZH_DIR, "demo_scripts_jp.json"), encoding="utf-8"))
    zh_p1 = json.load(open(os.path.join(FULL_ZH_DIR, "demo_zh_part1.json"), encoding="utf-8"))
    zh_p2 = json.load(open(os.path.join(FULL_ZH_DIR, "demo_zh_part2.json"), encoding="utf-8"))
    zh_raw = {**zh_p1, **zh_p2}

    zh_demos = {}
    rewrites_applied = 0
    for k in sorted(zh_raw.keys(), key=int):
        kid = int(k)
        blks = []
        for bi, b in enumerate(zh_raw[k]):
            tb = cc.convert(b)
            for did, bix, old, new, _ in COLLOQ_RULES:
                if did == kid and bix == bi:
                    assert old in tb, f"Missing rewrite rule in D{kid}[{bi}]: {old!r}"
                    tb = tb.replace(old, new)
                    rewrites_applied += 1
            blks.append(tb)
        zh_demos[k] = blks
    print(f"[Demo Text] Converted 44 cutscenes via s2t (Kyujitai) + {rewrites_applied} colloquial rewrites")

    # Build hybrid 1bpp Demo font bank at ROM 0xFD0000
    demo_chars = [" "]
    seen_dc = {" "}
    for k in sorted(zh_demos.keys(), key=int):
        for blk in zh_demos[k]:
            for ch in TAG_RE.sub("", blk):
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

    assert ROM_DEMO_FONT_OFF + len(demo_font) <= ROM_SL_OFF, "Demo font overflows into 0xFE0000!"
    rom[ROM_DEMO_FONT_OFF:ROM_DEMO_FONT_OFF + len(demo_font)] = demo_font
    demo_font_end = (ROM_DEMO_FONT_OFF + len(demo_font) + 15) & ~15
    print(f"[Demo Hybrid Font] {len(demo_chars)} glyphs -> MSG EBLC={demo_src_stats['msg']}, ZGDH={demo_src_stats['zgdh']} ({len(demo_font)} B)")

    # Free ROM allocator (protecting 0xFE0000..0xFE1000!)
    alloc = Allocator([
        (RELOC_A_START, RELOC_A_END),
        (demo_font_end, ROM_SL_OFF),
        (ROM_SL_OFF + 0x1000, len(rom)),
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
            u16_out.extend(parse_demo_block(bt, demo_cmap))
        u16_out.append(0xFFFF)
        dec_bytes = struct.pack(f"<{len(u16_out)}H", *u16_out)
        assert len(dec_bytes) <= 0x3000
        pt_off = demo_va2off(int(dm["ptrs_va"], 16))
        struct.pack_into(f">{len(new_blk_offs)}H", rom, pt_off, *new_blk_offs)
        r0, r1 = int(dm["rom_start"], 16), int(dm["rom_end"], 16)
        write_or_reloc_bundle(rom, clean_z64, r0, r1, dec_bytes, alloc, f"demo_{did:02d}", relocated_log)
        demo_count += 1
    print(f"[Demo Scripts] Patched {demo_count} unique cutscenes")

    # 6. Patch ONLY Japanese-text textures (ALL 17 English stage CI4 logos MARSH..NUCLEAR REACTOR CHAMBER stay 100% UNTOUCHED!)
    print("[Textures] Rendering Japanese-only textures in Traditional (MS Gothic + ZGDH-16)...")
    d_res, _ = dec_any(clean_z64, 0x2FC9B0)
    fh.patch_ab_prompt_hybrid_ci4(d_res, 0x80061400, 0x801B4CCC - 0x80184000, clean_z64, "確定")
    fh.patch_ab_prompt_hybrid_ci4(d_res, 0x80061400, 0x801B4CDC - 0x80184000, clean_z64, "返回")
    write_or_reloc_bundle(rom, clean_z64, 0x2FC9B0, 0x2FDDA0, bytes(d_res), alloc, "res_AB", relocated_log)

    d_sys, _ = dec_any(clean_z64, 0x2FC6B0)
    tzh3.apply_i4_list_v3(d_sys, tzh3.SYSERR_I4_V3)
    write_or_reloc_bundle(rom, clean_z64, 0x2FC6B0, 0x2FC9B0, bytes(d_sys), alloc, "syserr", relocated_log)

    d_kem, _ = dec_any(clean_z64, 0x302290)
    tzh3.apply_i4_list_v3(d_kem, tzh3.KEMCO_I4_V3)
    write_or_reloc_bundle(rom, clean_z64, 0x302290, 0x3030F0, bytes(d_kem), alloc, "kemco_exppak", relocated_log)

    d_cp, _ = dec_any(clean_z64, 0x31F7E0)
    tzh3.apply_i4_list_v3(d_cp, tzh3.CONTPAK_I4_V3)
    write_or_reloc_bundle(rom, clean_z64, 0x31F7E0, 0x32C6D0, bytes(d_cp), alloc, "contpak_I4", relocated_log)

    d_ms, _ = dec_any(clean_z64, 0x345E20)
    tzh3.apply_i4_list_v3(d_ms, tzh3.MAINSEL_I4_V3)
    write_or_reloc_bundle(rom, clean_z64, 0x345E20, 0x34C640, bytes(d_ms), alloc, "mainsel_I4", relocated_log)

    # Localize the 312x312 CI8 N64 controller diagram (BtnConfig right-side labels)
    d_ctrl, _ = dec_any(clean_z64, ctrl31.BUNDLE_OFF)
    ctrl31.patch_controller_diagram(d_ctrl)
    write_or_reloc_bundle(rom, clean_z64, ctrl31.BUNDLE_OFF, ctrl31.BUNDLE_END, bytes(d_ctrl), alloc, "btn_diagram_CI8", relocated_log)

    d_rp, _ = dec_any(clean_z64, 0x3B0060)
    tzh3.apply_i4_list_v3(d_rp, [tzh3.RUMBLE_I4_V3])
    write_or_reloc_bundle(rom, clean_z64, 0x3B0060, 0x3B0850, bytes(d_rp), alloc, "stage_rumble", relocated_log)

    d_gm, _ = dec_any(clean_z64, 0x3D5280)
    tzh3.apply_i4_list_v3(d_gm, tzh3.GAME_I4_V3)
    write_or_reloc_bundle(rom, clean_z64, 0x3D5280, 0x3D75C0, bytes(d_gm), alloc, "game_help_I4", relocated_log)

    # 7. Fix CRC1/CRC2 & write ROM + IPS + report
    out_rom = os.path.join(HERE, "Daikatana_JP_zh_v3.1.z64")
    out_ips = os.path.join(HERE, "Daikatana_JP_zh_v3.1.ips")
    crc1, crc2 = fix_n64_crc(rom)
    open(out_rom, "wb").write(rom)
    ips = make_ips(bytes(clean_z64), bytes(rom))
    open(out_ips, "wb").write(ips)
    assert apply_ips(bytes(clean_z64), ips) == bytes(rom), "IPS round-trip FAILED!"

    out_sha = hashlib.sha256(rom).hexdigest()
    changed = sum(1 for a, b in zip(clean_z64, rom) if a != b)
    report = {
        "version": "v3.1",
        "out_rom": out_rom,
        "out_sha256": out_sha,
        "out_ips": out_ips,
        "ips_bytes": len(ips),
        "changed_bytes": changed,
        "changed_pct": round(100.0 * changed / len(rom), 4),
        "crc1": f"{crc1:08X}",
        "crc2": f"{crc2:08X}",
        "pj64_rdb_key": f"[{crc1:08X}-{crc2:08X}-C:4A]",
        "font_strategy": "MS Gothic native EBLC (16px Demo + 12px 1:1 UI side-labels) + ZhengGeDianHei-16 hybrid (Traditional Kyujitai)",
        "english_ui": "100% preserved with 1:1 12px Traditional Chinese side-label hook (sub_801ACC18) & localized 312x312 CI8 N64 controller diagram",
        "side_label_patterns": len(slh.SIDE_LABELS),
        "ui_glyphs": len(ui_cmap),
        "ui_stats": ui_stats,
        "demo_glyphs": len(demo_chars),
        "demo_msg_eblc": demo_src_stats["msg"],
        "demo_zgdh_fill": demo_src_stats["zgdh"],
        "demo_zgdh_chars": "".join(demo_zgdh_chars),
        "colloquial_rewrites": rewrites_applied,
        "relocated_bundles": relocated_log,
        "free_tail_remaining": alloc.remaining(),
    }
    json.dump(report, open(os.path.join(HERE, "build_report_v3.1.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    render_colloquial_compare_png()
    print(f"[DONE] ROM : {out_rom}")
    print(f"[DONE] SHA : {out_sha}")
    print(f"[DONE] CRC : {crc1:08X} / {crc2:08X}  ({report['pj64_rdb_key']})")
    print(f"[DONE] IPS : {out_ips} ({len(ips)} B, round-trip EXACT MATCH)")
    print(f"[DONE] Free tail remaining: {alloc.remaining()} B")


if __name__ == "__main__":
    main()
