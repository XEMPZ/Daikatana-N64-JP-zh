"""N64 CIC-6102 / 7101 CRC1 & CRC2 recalculator."""
import struct


def _rol(val: int, shift: int) -> int:
    val &= 0xFFFFFFFF
    return ((val << shift) | (val >> (32 - shift))) & 0xFFFFFFFF


def compute_n64_crc(rom: bytes, seed: int = 0xF8CA4DDC) -> tuple[int, int]:
    """Compute (CRC1, CRC2) for a big-endian Z64 ROM image (CIC-6102/7101 default)."""
    t1 = t2 = t3 = t4 = t5 = t6 = seed

    for i in range(0x001000, 0x101000, 4):
        d = struct.unpack_from(">I", rom, i)[0]
        if ((t6 + d) & 0xFFFFFFFF) < t6:
            t4 = (t4 + 1) & 0xFFFFFFFF
        t6 = (t6 + d) & 0xFFFFFFFF
        t3 ^= d
        r = _rol(d, d & 0x1F)
        t5 = (t5 + r) & 0xFFFFFFFF
        if t2 > d:
            t2 ^= r
        else:
            t2 ^= (t6 ^ d) & 0xFFFFFFFF
        t1 = (t1 + (t5 ^ d)) & 0xFFFFFFFF

    crc1 = (t6 ^ t4 ^ t3) & 0xFFFFFFFF
    crc2 = (t5 ^ t2 ^ t1) & 0xFFFFFFFF
    return crc1, crc2


def fix_n64_crc(rom: bytearray) -> tuple[int, int]:
    crc1, crc2 = compute_n64_crc(rom)
    struct.pack_into(">II", rom, 0x10, crc1, crc2)
    return crc1, crc2


if __name__ == "__main__":
    clean_path = r"D:\手簿软件研究\老游戏机理研究\汉化游戏研究\N64\0350 - John Romero's Daikatana (Japan)(Kemco)(128Mb).n64"
    with open(clean_path, "rb") as f:
        raw = f.read()
    clean = bytearray(len(raw))
    clean[0::2] = raw[1::2]
    clean[1::2] = raw[0::2]
    h1, h2 = struct.unpack_from(">II", clean, 0x10)
    c1, c2 = compute_n64_crc(clean)
    print(f"Clean header: {h1:08X} / {h2:08X}")
    print(f"Clean calc  : {c1:08X} / {c2:08X}")
    assert (h1, h2) == (c1, c2), "CRC mismatch on clean ROM!"

    beta_path = r"C:\Users\evilbaby\.gemini\antigravity\brain\1fdc31f7-5a7e-46c8-8772-a8d146c1a11b\scratch\v10_beta\Daikatana_JP_zh_latest.z64"
    with open(beta_path, "rb") as f:
        beta = f.read()
    bh1, bh2 = struct.unpack_from(">II", beta, 0x10)
    bc1, bc2 = compute_n64_crc(beta)
    print(f"Beta header : {bh1:08X} / {bh2:08X}")
    print(f"Beta calc   : {bc1:08X} / {bc2:08X}")
    assert (bh1, bh2) == (bc1, bc2), "CRC mismatch on v1.0-beta ROM!"
    print("CRC VERIFICATION PASSED")
