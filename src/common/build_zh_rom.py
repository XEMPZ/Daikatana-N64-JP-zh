"""Build Daikatana (JP) N64 Chinese localization ROM (v1.1) + IPS patch.

Features:
- Clean double-byte hook in sub_801AD040 (0x801AD040..0x801AD4A8)
- 96-slot dynamic RDRAM I4 glyph cache (0x80182000..0x80185000)
- Separate 16x16 bank (0xF85000, 640x480 UI) & 12x12 bank (0xFC0000, 320x240 UI)
- Remaps ASCII 'a'..'z' from slots 0x85..0x9E -> 0x34..0x4D in both 0x2FAEE0 and 0x2FB590
  and truncates both banks to 80 slots so neither ever overwrites the dynamic glyph cache
- Parameterizable font via --font (swap final font anytime with one flag)
- Recalculates CIC-6102/7101 CRC1/CRC2 and verifies IPS round-trip byte-for-byte
"""
import argparse
import hashlib
import json
import os
import re
import struct

from tag1_codec import decode_tag1, encode_tag1
from cic_crc import fix_n64_crc
from mips_hook import assemble_hook, HOOK_VA, HOOK_MAX_BYTES
from font_render import build_glyph_banks, DEFAULT_FONT

CLEAN_ROM = r"D:\手簿软件研究\老游戏机理研究\汉化游戏研究\N64\0350 - John Romero's Daikatana (Japan)(Kemco)(128Mb).n64"
CLEAN_SHA256 = "d733debf3a38c643127d58e84b086f44948bd630bf6449030db8cea1ca51abf8"

BANK8_OFF = 0x2FAEE0
BANK8_END = 0x2FB590   # 1712 bytes slot
BANK16_OFF = 0x2FB590
BANK16_END = 0x2FC6B0  # 4384 bytes slot

HOOK_ROM_OFF = HOOK_VA - 0x80184000          # 0x029040
CHAR_MAP_ROM_OFF = 0x801B4A8C - 0x80184000   # 0x030A8C

ROM_BANK_16_OFF = 0x00F85000
ROM_BANK_12_OFF = 0x00FC0000
FREE_TAIL_START = 0x00F84BC0

FMT_RE = re.compile(r"%[-+0 #]*\d*(?:\.\d+)?[diuoxXfFeEgGcs%]")


def v64_to_z64(raw: bytes) -> bytearray:
    assert raw[:4] == b"\x37\x80\x40\x12", f"Unexpected ROM magic: {raw[:4].hex()}"
    z = bytearray(len(raw))
    z[0::2] = raw[1::2]
    z[1::2] = raw[0::2]
    return z


def make_ips(orig: bytes, mod: bytes) -> bytes:
    """Create standard IPS patch from orig -> mod."""
    assert len(orig) == len(mod)
    out = bytearray(b"PATCH")
    i = 0
    n = len(orig)
    while i < n:
        if orig[i] == mod[i]:
            i += 1
            continue
        start = i
        # Merge small unchanged gaps (< 6 bytes) to reduce record count
        while i < n and (mod[i] != orig[i] or (i + 5 < n and orig[i:i+5] != mod[i:i+5])):
            i += 1
            if i - start >= 0xFFFF:
                break
        chunk = mod[start:i]
        # Avoid 'EOF' offset 0x454F46 collision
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
        if ips[p:p+3] == b"EOF":
            break
        off = int.from_bytes(ips[p:p+3], "big")
        sz = int.from_bytes(ips[p+3:p+5], "big")
        p += 5
        if sz == 0:
            rle_sz = int.from_bytes(ips[p:p+2], "big")
            val = ips[p+2]
            p += 3
            buf[off:off+rle_sz] = bytes([val]) * rle_sz
        else:
            buf[off:off+sz] = ips[p:p+sz]
            p += sz
    return bytes(buf)


def encode_zh_string(s: str, char_map: dict[str, bytes]) -> bytes:
    out = bytearray()
    for ch in s:
        if ord(ch) < 0x80:
            out.append(ord(ch))
        else:
            if ch not in char_map:
                raise KeyError(f"Character missing from glyph bank: {ch!r}")
            out.extend(char_map[ch])
    return bytes(out)


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser()
    ap.add_argument("--font", default=DEFAULT_FONT)
    ap.add_argument("--size16", type=int, default=16)
    ap.add_argument("--size12", type=int, default=12)
    ap.add_argument("--bold", type=int, default=1)
    ap.add_argument("--translations", default=os.path.join(here, "translations.json"))
    ap.add_argument("--out-rom", default=os.path.join(here, "Daikatana_JP_zh_v1.1.z64"))
    ap.add_argument("--out-ips", default=os.path.join(here, "Daikatana_JP_zh_v1.1.ips"))
    args = ap.parse_args()

    # 1. Load clean ROM read-only and verify SHA-256
    with open(CLEAN_ROM, "rb") as f:
        raw = f.read()
    clean_z64 = v64_to_z64(raw)
    clean_sha = hashlib.sha256(clean_z64).hexdigest()
    assert clean_sha == CLEAN_SHA256, f"Clean ROM SHA mismatch: {clean_sha}"
    rom = bytearray(clean_z64)

    # 2. Load translations and collect all unique non-ASCII chars
    with open(args.translations, "r", encoding="utf-8") as f:
        entries = json.load(f)["entries"]

    non_ascii_chars = []
    for e in entries:
        for ch in e["zh"]:
            if ord(ch) >= 0x80:
                non_ascii_chars.append(ch)

    # 3. Render 16x16 & 12x12 glyph banks
    char_map, bank16_data, bank12_data = build_glyph_banks(
        non_ascii_chars,
        font_path=args.font,
        size16=args.size16,
        size12=args.size12,
        bold=args.bold,
    )
    print(f"[Font] {os.path.basename(args.font)}: {len(char_map)} unique glyphs, "
          f"bank16={len(bank16_data)} B, bank12={len(bank12_data)} B")
    assert ROM_BANK_16_OFF + len(bank16_data) <= ROM_BANK_12_OFF
    assert ROM_BANK_12_OFF + len(bank12_data) <= len(rom)
    # Confirm target tail region is clean 0xFF
    assert all(b == 0xFF for b in clean_z64[FREE_TAIL_START:]), "Free ROM tail is not all 0xFF!"

    # 4. Repack 8x8 (0x2FAEE0) and 16x16 (0x2FB590) font banks:
    #    Move lowercase 'a'..'z' (slots 0x85..0x9E) -> 0x34..0x4D and truncate to 80 slots (0x00..0x4F)
    def repack_ascii_bank(src_off: int, end_off: int, slot_size: int, label: str):
        orig_dec, orig_comp = decode_tag1(clean_z64, src_off)
        new_dec = bytearray(80 * slot_size)
        # Keep slots 0x00..0x33 (digits, uppercase, punctuation)
        new_dec[0:0x34 * slot_size] = orig_dec[0:0x34 * slot_size]
        # Copy 'a'..'z' from 0x85..0x9E -> 0x34..0x4D
        for k in range(26):
            src_s = (0x85 + k) * slot_size
            dst_s = (0x34 + k) * slot_size
            new_dec[dst_s:dst_s + slot_size] = orig_dec[src_s:src_s + slot_size]
        comp = encode_tag1(bytes(new_dec))
        max_slot = end_off - src_off
        print(f"[Bank {label}] orig_comp={orig_comp} B, new_comp={len(comp)} B / {max_slot} B, "
              f"new_dec={len(new_dec)} B (ends at {0x8017F800 + len(new_dec):#x})")
        assert len(comp) <= max_slot, f"{label} compressed bank too large: {len(comp)} > {max_slot}"
        # Verify exact round-trip
        check, _ = decode_tag1(comp, 0)
        assert check == new_dec, f"{label} round-trip mismatch!"
        rom[src_off:src_off + len(comp)] = comp
        # Pad remainder up to end_off with 0x00
        if len(comp) < max_slot:
            rom[src_off + len(comp):end_off] = bytes(max_slot - len(comp))
        return len(comp), len(new_dec)

    b8_comp, b8_dec = repack_ascii_bank(BANK8_OFF, BANK8_END, 64, "8x8")
    b16_comp, b16_dec = repack_ascii_bank(BANK16_OFF, BANK16_END, 128, "16x16")

    # 5. Update 0x801B4A8C ASCII table (0x00..0x7F) and zero cache_tag[96] + cache_cursor (0x801B4B8C..0x801B4C8C)
    orig_cmap = list(struct.unpack_from(">256H", clean_z64, CHAR_MAP_ROM_OFF))
    new_cmap = [0] * 256
    for i in range(0x80):
        val = orig_cmap[i] & 0x00FF
        if ord("a") <= i <= ord("z"):
            val = 0x34 + (i - ord("a"))
        new_cmap[i] = val
    # Entries 0x80..0xFF are zeroed -> cache_tag[96] (0x80..0xDF) and cache_cursor (0xE0..0xE1) start at 0!
    struct.pack_into(">256H", rom, CHAR_MAP_ROM_OFF, *new_cmap)

    # 6. Install double-byte MIPS hook into sub_801AD040
    hook_code = assemble_hook()
    assert len(hook_code) <= HOOK_MAX_BYTES
    rom[HOOK_ROM_OFF:HOOK_ROM_OFF + len(hook_code)] = hook_code
    if len(hook_code) < HOOK_MAX_BYTES:
        rom[HOOK_ROM_OFF + len(hook_code):HOOK_ROM_OFF + HOOK_MAX_BYTES] = bytes(HOOK_MAX_BYTES - len(hook_code))
    print(f"[Hook] sub_801AD040 patched: {len(hook_code)} / {HOOK_MAX_BYTES} B")

    # 7. Write extended glyph banks
    rom[ROM_BANK_16_OFF:ROM_BANK_16_OFF + len(bank16_data)] = bank16_data
    rom[ROM_BANK_12_OFF:ROM_BANK_12_OFF + len(bank12_data)] = bank12_data

    # 8. Write all translated UI strings with strict checks
    region_counts = {}
    for e in entries:
        off = int(e["off"], 16)
        cap = e["cap"]
        orig_s = e["orig"]
        zh_s = e["zh"]
        # Verify clean ROM matches expected original string
        end_nul = clean_z64.index(0, off)
        actual_orig = clean_z64[off:end_nul].decode("ascii")
        assert actual_orig == orig_s, f"Orig mismatch at {off:#x}: {actual_orig!r} != {orig_s!r}"
        # Verify format specifiers match identically
        assert FMT_RE.findall(orig_s) == FMT_RE.findall(zh_s), (
            f"Format specifier mismatch at {off:#x}: {orig_s!r} vs {zh_s!r}"
        )
        # Encode and check capacity
        enc = encode_zh_string(zh_s, char_map)
        assert len(enc) <= cap, f"Overflow at {off:#x} ({e['region']}): {len(enc)} > {cap} for {zh_s!r}"
        rom[off:off + cap + 1] = enc + bytes(cap + 1 - len(enc))
        region_counts[e["region"]] = region_counts.get(e["region"], 0) + 1

    print(f"[Strings] Patched {len(entries)} strings across {len(region_counts)} regions: {region_counts}")

    # 9. Recalculate CIC-6102/7101 CRC1/CRC2
    crc1, crc2 = fix_n64_crc(rom)
    print(f"[CRC] CRC1={crc1:08X} / CRC2={crc2:08X}")

    # 10. Save ROM + IPS and verify IPS round-trip
    with open(args.out_rom, "wb") as f:
        f.write(rom)
    ips = make_ips(bytes(clean_z64), bytes(rom))
    with open(args.out_ips, "wb") as f:
        f.write(ips)
    applied = apply_ips(bytes(clean_z64), ips)
    assert applied == bytes(rom), "IPS round-trip verification FAILED!"

    out_sha = hashlib.sha256(rom).hexdigest()
    changed = sum(1 for a, b in zip(clean_z64, rom) if a != b)
    report = {
        "clean_sha256": clean_sha,
        "out_rom": args.out_rom,
        "out_sha256": out_sha,
        "out_ips": args.out_ips,
        "ips_bytes": len(ips),
        "changed_bytes": changed,
        "changed_pct": round(100.0 * changed / len(rom), 4),
        "crc1": f"{crc1:08X}",
        "crc2": f"{crc2:08X}",
        "font": os.path.basename(args.font),
        "size16": args.size16,
        "size12": args.size12,
        "bold": args.bold,
        "unique_glyphs": len(char_map),
        "hook_bytes": len(hook_code),
        "bank8_comp": b8_comp,
        "bank8_dec": b8_dec,
        "bank16_comp": b16_comp,
        "bank16_dec": b16_dec,
        "strings_total": len(entries),
        "strings_by_region": region_counts,
        "glyph_map": {ch: b.hex() for ch, b in char_map.items()},
    }
    report_path = os.path.join(os.path.dirname(args.out_rom), "build_report_v1.1.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(f"[DONE] ROM: {args.out_rom} (SHA-256: {out_sha})")
    print(f"[DONE] IPS: {args.out_ips} ({len(ips)} B, round-trip EXACT MATCH)")
    print(f"[DONE] Changed bytes: {changed} ({report['changed_pct']}%)")


if __name__ == "__main__":
    main()
