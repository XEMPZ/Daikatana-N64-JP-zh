"""Exact Daikatana N64 tag-1 LZSS codec.

Matches sub_801A98A8 in Daikatana (JP):
- Byte 0: tag (0x01)
- Bytes 1..4: big-endian u32 TOKEN COUNT (literals + matches, NOT output byte length)
- 4096-byte zero-initialized ring buffer, initial write cursor = 4078 (0xFEE)
- Flag word loaded per 8 tokens as (flag_byte | 0xFF00), shifted right each token:
    bit == 1: literal byte (1 byte input, 1 byte output)
    bit == 0: match pair b0, b1 (2 bytes input)
              moff = b0 | ((b1 & 0xF0) << 4)
              mlen = (b1 & 0x0F) + 3
"""
import struct


RING_SIZE = 4096
RING_MASK = 0xFFF
INIT_POS = 4078
MIN_MATCH = 3
MAX_MATCH = 18


def decode_tag1(buf: bytes, offset: int = 0) -> tuple[bytearray, int]:
    """Return (decompressed_bytes, compressed_bytes_consumed)."""
    if buf[offset] != 1:
        raise ValueError(f"Expected tag 1 at {offset:#x}, got {buf[offset]}")
    token_count = struct.unpack_from(">I", buf, offset + 1)[0]
    p = offset + 5
    ring = bytearray(RING_SIZE)
    r = INIT_POS
    out = bytearray()
    flags = 0
    for _ in range(token_count):
        flags >>= 1
        if (flags & 0x100) == 0:
            flags = buf[p] | 0xFF00
            p += 1
        if flags & 1:
            b = buf[p]
            p += 1
            out.append(b)
            ring[r] = b
            r = (r + 1) & RING_MASK
        else:
            b0 = buf[p]
            b1 = buf[p + 1]
            p += 2
            moff = b0 | ((b1 & 0xF0) << 4)
            mlen = (b1 & 0x0F) + MIN_MATCH
            for k in range(mlen):
                b = ring[(moff + k) & RING_MASK]
                out.append(b)
                ring[r] = b
                r = (r + 1) & RING_MASK
    return out, p - offset


def encode_tag1(data: bytes) -> bytes:
    """Greedy LZSS encoder producing a valid tag-1 stream.

    Fast enough for font banks (10-25 KB) using a 3-byte hash index.
    """
    n = len(data)
    # Build padded view including the initial 4096-byte zero ring?
    # To match ring semantics accurately (including overlapping copies),
    # we maintain the actual ring buffer and track last positions per 3-byte key.
    ring = bytearray(RING_SIZE)
    r = INIT_POS
    # Map 3-byte tuple -> list of ring positions (recent first, capped)
    heads: dict[bytes, list[int]] = {}

    def insert_ring(byte_val: int, pos: int):
        # Record 3-byte sequence ending at (pos-1), starting 2 bytes earlier?
        # Simpler: record at write time? No, track ring bytes as they are written.
        pass

    # Pre-seed isn't needed if we also check zero-run match directly!
    out = bytearray(5)  # placeholder for tag + token_count
    tokens = 0
    i = 0
    flag_pos = -1
    flag_bits = 0
    flag_count = 0

    def push_token_flag(is_lit: int):
        nonlocal flag_pos, flag_bits, flag_count, tokens
        if flag_count == 0:
            flag_pos = len(out)
            out.append(0)
            flag_bits = 0
        if is_lit:
            flag_bits |= (1 << flag_count)
        flag_count += 1
        tokens += 1
        if flag_count == 8:
            out[flag_pos] = flag_bits
            flag_count = 0

    # Maintain ring and position index (keep last occurrence of 3-byte seq in ring)
    # Store index of ring positions containing each 3-byte seq from the initial zeros and data
    # Fast practical approach: scan a small bucket of recent positions for matching bytes.
    # For font banks (~10KB), buckets of size 32 give high compression in < 0.2s.
    from collections import defaultdict, deque
    buckets: dict[int, deque[int]] = defaultdict(lambda: deque(maxlen=32))

    # Seed initial zero run position (0..4077 are all zero in ring)
    zero_key = 0
    for zp in (0, 2048, 4000):
        buckets[zero_key].append(zp)

    def advance_byte(b: int):
        nonlocal r
        ring[r] = b
        # Add 3-byte sequence ending at r (starting at (r-2)&0xFFF)
        s0 = (r - 2) & RING_MASK
        key = (ring[s0] << 16) | (ring[(s0 + 1) & RING_MASK] << 8) | ring[r]
        buckets[key].append(s0)
        r = (r + 1) & RING_MASK

    while i < n:
        best_len = 0
        best_off = 0
        if i + MIN_MATCH <= n:
            max_l = min(MAX_MATCH, n - i)
            key = (data[i] << 16) | (data[i + 1] << 8) | data[i + 2]
            cands = buckets.get(key)
            if cands:
                for cand in reversed(cands):
                    # Verify match length simulating ring writes for overlaps
                    # Fast path: non-overlapping
                    dist = (r - cand) & RING_MASK
                    if dist == 0:
                        dist = RING_SIZE
                    if dist >= max_l:
                        l = 0
                        while l < max_l and ring[(cand + l) & RING_MASK] == data[i + l]:
                            l += 1
                    else:
                        # Overlapping self-copy: simulate small scratch
                        tmp = {}
                        l = 0
                        while l < max_l:
                            src_p = (cand + l) & RING_MASK
                            v = tmp[src_p] if src_p in tmp else ring[src_p]
                            if v != data[i + l]:
                                break
                            tmp[(r + l) & RING_MASK] = v
                            l += 1
                    if l > best_len:
                        best_len = l
                        best_off = cand
                        if best_len == MAX_MATCH:
                            break
        if best_len >= MIN_MATCH:
            push_token_flag(0)
            b0 = best_off & 0xFF
            b1 = ((best_off >> 4) & 0xF0) | (best_len - MIN_MATCH)
            out.append(b0)
            out.append(b1)
            for k in range(best_len):
                advance_byte(data[i + k])
            i += best_len
        else:
            push_token_flag(1)
            b = data[i]
            out.append(b)
            advance_byte(b)
            i += 1

    if flag_count > 0:
        out[flag_pos] = flag_bits

    out[0] = 1
    struct.pack_into(">I", out, 1, tokens)
    return bytes(out)


if __name__ == "__main__":
    import os
    rom_path = r"D:\手簿软件研究\老游戏机理研究\汉化游戏研究\N64\0350 - John Romero's Daikatana (Japan)(Kemco)(128Mb).n64"
    with open(rom_path, "rb") as f:
        raw = f.read()
    rom = bytearray(len(raw))
    rom[0::2] = raw[1::2]
    rom[1::2] = raw[0::2]

    for name, off in [("0x2FAEE0 (8x8)", 0x2FAEE0), ("0x2FB590 (16x16)", 0x2FB590)]:
        orig_dec, orig_comp = decode_tag1(rom, off)
        reenc = encode_tag1(bytes(orig_dec))
        redec, recomp = decode_tag1(reenc, 0)
        assert redec == orig_dec, f"Round-trip mismatch on {name}!"
        assert recomp == len(reenc)
        print(f"{name}: orig_comp={orig_comp} B, reenc={len(reenc)} B, dec={len(orig_dec)} B -> EXACT MATCH")
