"""Build Daikatana (JP) N64 COMPLETE Chinese Localization (v2.0) + IPS patch.

Includes EVERYTHING:
- v1.1 UI double-byte hook (sub_801AD040) + 96-slot RDRAM cache + 171 UI strings
- v2.0 Demo 960+ dynamic 1bpp font hook (sub_801AD4A8 -> 0x801AD3D0, stride 0x20 -> 0x02)
       supporting up to 6,144 unique cutscene chars from ROM 0xFD0000
- v2.0 ALL 44 translated Demo cutscene scripts (preserving all color/page/end tags)
- v2.0 ALL localized hardware/button/menu/pause/stage-title textures:
    * Resident (A 确定 / B 返回 CI4 keeping original icons)
    * SystemError (1 I4 sprite)
    * Kemco (2 Expansion Pak I4 sprites)
    * ContPak (37 Controller Pak / Save / Load I4 sprites)
    * MainSelect (19 scrolling ticker / mode / stick help I4 sprites + Rumble Pak)
    * StageName (Rumble Pak I4 sprite + all 17 CI4 stage title logos)
    * Game (7 in-game pause help / retry / exit I4 sprites)
- Automatic 16-byte-aligned safe relocation for any grown tag-1 bundle
- CIC-6102/7101 CRC1/CRC2 recalculation + IPS round-trip byte-exact check
"""
import argparse
import hashlib
import json
import os
import re
import struct
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from tag1_codec import decode_tag1, encode_tag1
from cic_crc import fix_n64_crc
from mips_hook import assemble_hook, HOOK_VA, HOOK_MAX_BYTES
from demo_hook import assemble_demo_hook, encode_demo_id, DEMO_TRAMP_VA, SUB_801AD4A8_VA, STRIDE_PATCH_OFFS
from font_render import build_glyph_banks, DEFAULT_FONT
import texture_zh as tzh

CLEAN_ROM = r"D:\手簿软件研究\老游戏机理研究\汉化游戏研究\N64\0350 - John Romero's Daikatana (Japan)(Kemco)(128Mb).n64"
CLEAN_SHA256 = "d733debf3a38c643127d58e84b086f44948bd630bf6449030db8cea1ca51abf8"
FULL_ZH_DIR = r"C:\Users\evilbaby\.gemini\antigravity\brain\1fdc31f7-5a7e-46c8-8772-a8d146c1a11b\scratch\full_zh"

BANK8_OFF, BANK8_END = 0x2FAEE0, 0x2FB590
BANK16_OFF, BANK16_END = 0x2FB590, 0x2FC6B0
HOOK_ROM_OFF = HOOK_VA - 0x80184000
DEMO_TRAMP_OFF = DEMO_TRAMP_VA - 0x80184000
DEMO_STUB_OFF = SUB_801AD4A8_VA - 0x80184000
CHAR_MAP_ROM_OFF = 0x801B4A8C - 0x80184000

ROM_BANK_16_OFF = 0x00F85000
RELOC_A_START, RELOC_A_END = 0x00F90000, 0x00FC0000   # 192 KB
ROM_BANK_12_OFF = 0x00FC0000
ROM_DEMO_FONT_OFF = 0x00FD0000                        # 32B/glyph -> up to 192 KB

FMT_RE = re.compile(r"%[-+0 #]*\d*(?:\.\d+)?[diuoxXfFeEgGcs%]")
TAG_RE = re.compile(r"(<<C:0x[0-9a-fA-F]+>>|<<PAGE>>|<<END>>|\n)")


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


def render_glyph_1bpp(ch: str, font_path: str, size: int = 15) -> bytes:
    """Render a single char into 32 bytes (16x16 1bpp big-endian, MSB=left)."""
    if ch == " ":
        return bytes(32)
    ss = 2
    img = Image.new("L", (16 * ss, 16 * ss), 0)
    dr = ImageDraw.Draw(img)
    fnt = ImageFont.truetype(font_path, size * ss)
    bb = dr.textbbox((0, 0), ch, font=fnt)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    x = (16 * ss - tw) // 2 - bb[0]
    y = (16 * ss - th) // 2 - bb[1]
    dr.text((x, y), ch, fill=255, font=fnt)
    # Slight stroke thickening for crisp 1bpp legibility
    dr.text((x + 1, y), ch, fill=255, font=fnt)
    small = np.asarray(img.resize((16, 16), Image.Resampling.LANCZOS), dtype=np.uint8)
    out = bytearray(32)
    for ry in range(16):
        b0 = b1 = 0
        for cx in range(8):
            if small[ry, cx] >= 100:
                b0 |= (0x80 >> cx)
            if small[ry, 8 + cx] >= 100:
                b1 |= (0x80 >> cx)
        out[ry * 2] = b0
        out[ry * 2 + 1] = b1
    return bytes(out)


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
        print(f"  [Asset {label:16s}] in-place: {len(comp):6d} / {slot_sz:6d} B")
    else:
        hits = find_triples(clean_z64, old_start, old_end)
        assert hits, f"Cannot relocate {label}: no triple found for {old_start:#x}..{old_end:#x}!"
        new_start = alloc.alloc(len(comp), align=16)
        new_end = new_start + len(comp)
        rom[new_start:new_end] = comp
        for h in hits:
            struct.pack_into(">II", rom, h + 4, new_start, new_end)
        relocated_log.append((label, hex(old_start), hex(new_start), len(comp), slot_sz))
        print(f"  [Asset {label:16s}] RELOCATED -> {new_start:#08x}..{new_end:#08x} ({len(comp)} B > slot {slot_sz} B, patched {len(hits)} triple(s))")


def encode_ui_zh(s: str, char_map: dict[str, bytes]) -> bytes:
    out = bytearray()
    for ch in s:
        if ord(ch) < 0x80:
            out.append(ord(ch))
        else:
            out.extend(char_map[ch])
    return bytes(out)


def parse_demo_block(s: str, demo_cmap: dict[str, int]) -> list[int]:
    """Convert translated block text with <<C:0x...>>, <<PAGE>>, <<END>>, \\n into u16 token list."""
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


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser()
    ap.add_argument("--font", default=DEFAULT_FONT)
    ap.add_argument("--size16", type=int, default=16)
    ap.add_argument("--size12", type=int, default=12)
    ap.add_argument("--bold", type=int, default=1)
    ap.add_argument("--demo-size", type=int, default=15)
    ap.add_argument("--out-rom", default=os.path.join(here, "Daikatana_JP_zh_v2.0.z64"))
    ap.add_argument("--out-ips", default=os.path.join(here, "Daikatana_JP_zh_v2.0.ips"))
    args = ap.parse_args()

    # 1. Load clean ROM
    raw = open(CLEAN_ROM, "rb").read()
    clean_z64 = v64_to_z64(raw)
    clean_sha = hashlib.sha256(clean_z64).hexdigest()
    assert clean_sha == CLEAN_SHA256
    rom = bytearray(clean_z64)

    # 2. v1.1 UI strings + dual-res I4 font banks
    ui_entries = json.load(open(os.path.join(here, "translations.json"), encoding="utf-8"))["entries"]
    ui_chars = [ch for e in ui_entries for ch in e["zh"] if ord(ch) >= 0x80]
    ui_cmap, bank16_data, bank12_data = build_glyph_banks(
        ui_chars, font_path=args.font, size16=args.size16, size12=args.size12, bold=args.bold
    )
    rom[ROM_BANK_16_OFF:ROM_BANK_16_OFF + len(bank16_data)] = bank16_data
    rom[ROM_BANK_12_OFF:ROM_BANK_12_OFF + len(bank12_data)] = bank12_data
    print(f"[UI Font] {os.path.basename(args.font)}: {len(ui_cmap)} glyphs (16x16={len(bank16_data)}B, 12x12={len(bank12_data)}B)")

    # Repack 8x8 & 16x16 ASCII banks (a-z moved to 0x34..0x4D, truncated to 80 slots)
    for src_off, end_off, slot_sz, lbl in [(BANK8_OFF, BANK8_END, 64, "8x8"), (BANK16_OFF, BANK16_END, 128, "16x16")]:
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

    # Install v1.1 sub_801AD040 hook
    ui_hook = assemble_hook()
    assert len(ui_hook) <= HOOK_MAX_BYTES
    rom[HOOK_ROM_OFF:HOOK_ROM_OFF + len(ui_hook)] = ui_hook
    rom[HOOK_ROM_OFF + len(ui_hook):HOOK_ROM_OFF + HOOK_MAX_BYTES] = bytes(HOOK_MAX_BYTES - len(ui_hook))
    print(f"[UI Hook] sub_801AD040: {len(ui_hook)} / {HOOK_MAX_BYTES} B")

    # Apply 171 UI strings
    for e in ui_entries:
        off, cap = int(e["off"], 16), e["cap"]
        end_nul = clean_z64.index(0, off)
        assert clean_z64[off:end_nul].decode("ascii") == e["orig"]
        assert FMT_RE.findall(e["orig"]) == FMT_RE.findall(e["zh"])
        enc = encode_ui_zh(e["zh"], ui_cmap)
        assert len(enc) <= cap, f"Overflow {off:#x}: {len(enc)} > {cap}"
        rom[off:off + cap + 1] = enc + bytes(cap + 1 - len(enc))
    print(f"[UI Strings] Patched {len(ui_entries)} strings across 7 regions")

    # 3. v2.0 Demo 960+ dynamic 1bpp font hook
    demo_tramp, demo_stub = assemble_demo_hook()
    assert HOOK_ROM_OFF + len(ui_hook) <= DEMO_TRAMP_OFF, "UI hook overlaps Demo trampoline!"
    rom[DEMO_TRAMP_OFF:DEMO_TRAMP_OFF + len(demo_tramp)] = demo_tramp
    rom[DEMO_STUB_OFF:DEMO_STUB_OFF + len(demo_stub)] = demo_stub
    for soff in STRIDE_PATCH_OFFS:
        orig_insn = struct.unpack_from(">I", clean_z64, soff)[0]
        assert orig_insn == 0x26100020, f"Unexpected insn at {soff:#x}: {orig_insn:#x}"
        struct.pack_into(">I", rom, soff, 0x26100002)  # addiu $s0, $s0, 0x02
    print(f"[Demo Hook] trampoline @ {DEMO_TRAMP_VA:#x} ({len(demo_tramp)} B), stub @ {SUB_801AD4A8_VA:#x}, 2 stride patches")

    # 4. Load ALL 44 translated Demo scripts, build 1bpp font bank at ROM 0xFD0000
    jp_meta = json.load(open(os.path.join(FULL_ZH_DIR, "demo_scripts_jp.json"), encoding="utf-8"))
    zh_p1 = json.load(open(os.path.join(FULL_ZH_DIR, "demo_zh_part1.json"), encoding="utf-8"))
    zh_p2 = json.load(open(os.path.join(FULL_ZH_DIR, "demo_zh_part2.json"), encoding="utf-8"))
    zh_demos = {**zh_p1, **zh_p2}

    demo_chars = [" "]
    seen_dc = {" "}
    for k in sorted(zh_demos.keys(), key=int):
        for blk in zh_demos[k]:
            clean_txt = TAG_RE.sub("", blk)
            for ch in clean_txt:
                if ch not in seen_dc:
                    seen_dc.add(ch)
                    demo_chars.append(ch)

    demo_cmap: dict[str, int] = {}
    demo_font = bytearray()
    for gid, ch in enumerate(demo_chars):
        demo_cmap[ch] = encode_demo_id(gid)
        demo_font.extend(render_glyph_1bpp(ch, args.font, size=args.demo_size))

    rom[ROM_DEMO_FONT_OFF:ROM_DEMO_FONT_OFF + len(demo_font)] = demo_font
    demo_font_end = (ROM_DEMO_FONT_OFF + len(demo_font) + 15) & ~15
    print(f"[Demo Font] {len(demo_chars)} unique glyphs -> {ROM_DEMO_FONT_OFF:#08x}..{demo_font_end:#08x} ({len(demo_font)} B)")

    # Initialize free ROM allocator (everything remaining after bank16, bank12, demo_font!)
    alloc = Allocator([
        (RELOC_A_START, RELOC_A_END),
        (demo_font_end, len(rom)),
    ])
    relocated_log = []

    # 5. Encode & write all 44 Demo cutscene subtitle bundles + update off_80251D24 block offsets
    def demo_va2off(va: int) -> int:
        return 0x0497A0 + (va - 0x8022DD40)

    demo_count = 0
    for dm in jp_meta:
        did = dm["demo_id"]
        if dm["duplicate_of"] is not None:
            continue
        assert str(did) in zh_demos, f"Missing Demo {did} translation!"
        zh_blocks = zh_demos[str(did)]
        assert len(zh_blocks) == len(dm["blocks_text"]), (
            f"Demo {did} block count mismatch: {len(zh_blocks)} != {len(dm['blocks_text'])}"
        )
        u16_out = []
        new_blk_offs = []
        for bt in zh_blocks:
            new_blk_offs.append(len(u16_out) * 2)
            toks = parse_demo_block(bt, demo_cmap)
            u16_out.extend(toks)
        u16_out.append(0xFFFF)
        dec_bytes = struct.pack(f"<{len(u16_out)}H", *u16_out)
        assert len(dec_bytes) <= 0x3000, f"Demo {did} exceeds 0x8017C800..0x8017F800 RAM buffer!"

        # Update block offset table in-place
        pt_off = demo_va2off(int(dm["ptrs_va"], 16))
        struct.pack_into(f">{len(new_blk_offs)}H", rom, pt_off, *new_blk_offs)

        # Write or relocate compressed script bundle
        r0, r1 = int(dm["rom_start"], 16), int(dm["rom_end"], 16)
        write_or_reloc_bundle(rom, clean_z64, r0, r1, dec_bytes, alloc, f"demo_{did:02d}", relocated_log)
        demo_count += 1
    print(f"[Demo Scripts] Patched {demo_count} unique cutscenes")

    # 6. Patch ALL localized I4 / CI4 hardware, button, ticker, pause, and stage-title texture bundles
    print("[Textures] Rendering and packing localized UI/prompt/title textures...")

    # 6a. Resident (0x2FC9B0..0x2FDDA0): A 确定, B 返回
    d_res, _ = dec_any(clean_z64, 0x2FC9B0)
    tzh.patch_ab_prompt_ci4(d_res, 0x80061400, 0x801B4CCC - 0x80184000, clean_z64, "确定", args.font)
    tzh.patch_ab_prompt_ci4(d_res, 0x80061400, 0x801B4CDC - 0x80184000, clean_z64, "返回", args.font)
    write_or_reloc_bundle(rom, clean_z64, 0x2FC9B0, 0x2FDDA0, bytes(d_res), alloc, "res_AB", relocated_log)

    # 6b. SystemError (0x2FC6B0..0x2FC9B0)
    d_sys, _ = dec_any(clean_z64, 0x2FC6B0)
    tzh.apply_i4_list(d_sys, tzh.SYSERR_I4, args.font)
    write_or_reloc_bundle(rom, clean_z64, 0x2FC6B0, 0x2FC9B0, bytes(d_sys), alloc, "syserr", relocated_log)

    # 6c. Kemco Expansion Pak notices (0x302290..0x3030F0)
    d_kem, _ = dec_any(clean_z64, 0x302290)
    tzh.apply_i4_list(d_kem, tzh.KEMCO_I4, args.font)
    write_or_reloc_bundle(rom, clean_z64, 0x302290, 0x3030F0, bytes(d_kem), alloc, "kemco_exppak", relocated_log)

    # 6d. ContPak warnings/save/load prompts (0x31F7E0..0x32C6D0)
    d_cp, _ = dec_any(clean_z64, 0x31F7E0)
    tzh.apply_i4_list(d_cp, tzh.CONTPAK_I4, args.font)
    write_or_reloc_bundle(rom, clean_z64, 0x31F7E0, 0x32C6D0, bytes(d_cp), alloc, "contpak_I4", relocated_log)

    # 6e. MainSelect scrolling tickers / help / Rumble Pak (0x345E20..0x34C640)
    d_ms, _ = dec_any(clean_z64, 0x345E20)
    tzh.apply_i4_list(d_ms, tzh.MAINSEL_I4, args.font)
    write_or_reloc_bundle(rom, clean_z64, 0x345E20, 0x34C640, bytes(d_ms), alloc, "mainsel_I4", relocated_log)

    # 6f. StageName Rumble Pak prompt (0x3B0060..0x3B0850)
    d_rp, _ = dec_any(clean_z64, 0x3B0060)
    tzh.apply_i4_list(d_rp, [tzh.RUMBLE_I4], args.font)
    write_or_reloc_bundle(rom, clean_z64, 0x3B0060, 0x3B0850, bytes(d_rp), alloc, "stage_rumble", relocated_log)

    # 6g. Game in-game pause/control/retry help (0x3D5280..0x3D75C0)
    d_gm, _ = dec_any(clean_z64, 0x3D5280)
    tzh.apply_i4_list(d_gm, tzh.GAME_I4, args.font)
    write_or_reloc_bundle(rom, clean_z64, 0x3D5280, 0x3D75C0, bytes(d_gm), alloc, "game_help_I4", relocated_log)

    # 6h. StageName ALL 17 CI4 stage title logos (st0..st3)
    st_groups = [
        (0, 0x35C6A0, 0x36E420, "stage_ep1"),
        (1, 0x36E420, 0x382090, "stage_ep2"),
        (2, 0x382090, 0x398F90, "stage_ep3"),
        (3, 0x398F90, 0x3B0060, "stage_ep4"),
    ]
    for gidx, r0, r1, lbl in st_groups:
        d_st, _ = dec_any(clean_z64, r0)
        for gi, aro, dva, zh_lbl in tzh.STAGENAME_TITLES:
            if gi == gidx:
                doff = 0x487B0 + (dva - 0x8022DD40)
                tzh.patch_stage_title_ci4(d_st, 0x800D6400, doff, clean_z64, zh_lbl, gidx, args.font)
        write_or_reloc_bundle(rom, clean_z64, r0, r1, bytes(d_st), alloc, lbl, relocated_log)

    print(f"[Space] Remaining free ROM tail after all relocations: {alloc.remaining()} B")

    # 7. Fix CRC1/CRC2 & write ROM + IPS + report
    crc1, crc2 = fix_n64_crc(rom)
    open(args.out_rom, "wb").write(rom)
    ips = make_ips(bytes(clean_z64), bytes(rom))
    open(args.out_ips, "wb").write(ips)
    assert apply_ips(bytes(clean_z64), ips) == bytes(rom), "IPS round-trip FAILED!"

    out_sha = hashlib.sha256(rom).hexdigest()
    changed = sum(1 for a, b in zip(clean_z64, rom) if a != b)
    report = {
        "version": "v2.0",
        "out_rom": args.out_rom,
        "out_sha256": out_sha,
        "out_ips": args.out_ips,
        "ips_bytes": len(ips),
        "changed_bytes": changed,
        "changed_pct": round(100.0 * changed / len(rom), 4),
        "crc1": f"{crc1:08X}",
        "crc2": f"{crc2:08X}",
        "font": os.path.basename(args.font),
        "ui_glyphs": len(ui_cmap),
        "ui_strings": len(ui_entries),
        "demo_glyphs": len(demo_chars),
        "demo_scripts": demo_count,
        "relocated_bundles": relocated_log,
        "free_tail_remaining": alloc.remaining(),
    }
    with open(os.path.join(here, "build_report_v2.0.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(f"[DONE] ROM: {args.out_rom}")
    print(f"[DONE] SHA-256: {out_sha}")
    print(f"[DONE] CRC: {crc1:08X} / {crc2:08X}  (Project64 RDB key: [{crc1:08X}-{crc2:08X}-C:4A])")
    print(f"[DONE] IPS: {args.out_ips} ({len(ips)} B, round-trip EXACT MATCH)")
    print(f"[DONE] Changed: {changed} B ({report['changed_pct']}%)")


if __name__ == "__main__":
    main()
