"""Apply IPS patch to clean John Romero's Daikatana (Japan) (N64) ROM.

Supports both byte-swapped V64 (.n64, header 37 80 40 12) and big-endian Z64 (.z64, header 80 37 12 40).
Never modifies the input ROM. Verifies clean SHA-256 and patched SHA-256.
"""
import argparse
import hashlib
import json
from pathlib import Path

CLEAN_Z64_SHA256 = "d733debf3a38c643127d58e84b086f44948bd630bf6449030db8cea1ca51abf8"


def to_z64(raw: bytes) -> bytes:
    hdr = raw[:4]
    if hdr == b"\x80\x37\x12\x40":
        return raw
    if hdr == b"\x37\x80\x40\x12":
        z = bytearray(len(raw))
        z[0::2] = raw[1::2]
        z[1::2] = raw[0::2]
        return bytes(z)
    raise ValueError(f"Unsupported N64 ROM header magic: {hdr.hex(' ')}")


def apply_ips(orig: bytes, ips: bytes) -> bytes:
    if ips[:5] != b"PATCH":
        raise ValueError("Invalid IPS header")
    buf = bytearray(orig)
    p = 5
    while p < len(ips):
        if ips[p : p + 3] == b"EOF":
            break
        off = int.from_bytes(ips[p : p + 3], "big")
        sz = int.from_bytes(ips[p + 3 : p + 5], "big")
        p += 5
        if sz == 0:
            rle_sz = int.from_bytes(ips[p : p + 2], "big")
            val = ips[p + 2]
            p += 3
            buf[off : off + rle_sz] = bytes([val]) * rle_sz
        else:
            buf[off : off + sz] = ips[p : p + sz]
            p += sz
    return bytes(buf)


def main():
    ap = argparse.ArgumentParser(description="Apply Daikatana (JP) N64 Chinese localization IPS patch")
    ap.add_argument("rom", help="Path to clean Daikatana (JP) ROM (.n64 V64 or .z64 Z64)")
    ap.add_argument("--version", choices=["v3.7", "v3.6", "v3.4", "v3.1", "v3.0", "v2.0", "v1.1"], default="v3.7")
    ap.add_argument("-o", "--out", help="Output .z64 path")
    ap.add_argument("--verify", action="store_true", help="Verify only; do not write output ROM")
    args = ap.parse_args()

    here = Path(__file__).resolve().parent
    info = json.loads((here / "rom_info.json").read_text(encoding="utf-8"))
    ver_info = info["patches"][args.version]
    ips_path = here / ver_info["ips"]

    raw = Path(args.rom).read_bytes()
    clean_z64 = to_z64(raw)
    clean_sha = hashlib.sha256(clean_z64).hexdigest()
    if clean_sha != CLEAN_Z64_SHA256:
        raise SystemExit(f"Clean ROM SHA-256 mismatch!\n  got:      {clean_sha}\n  expected: {CLEAN_Z64_SHA256}")

    patched = apply_ips(clean_z64, ips_path.read_bytes())
    out_sha = hashlib.sha256(patched).hexdigest()
    if out_sha != ver_info["output_sha256"]:
        raise SystemExit(f"Patched ROM SHA-256 mismatch!\n  got:      {out_sha}\n  expected: {ver_info['output_sha256']}")

    print(f"[OK] {args.version} verified!")
    print(f"     SHA-256 : {out_sha}")
    print(f"     PJ64 RDB: {ver_info['pj64_rdb_key']} (add Linking=Off, 32bit=Yes, Clear Frame=2)")
    if not args.verify:
        out_p = Path(args.out) if args.out else Path(args.rom).with_name(f"Daikatana_JP_zh_{args.version}.z64")
        if out_p.exists() and hashlib.sha256(out_p.read_bytes()).hexdigest() != out_sha:
            raise SystemExit(f"Refusing to overwrite different existing file: {out_p}")
        out_p.write_bytes(patched)
        print(f"     Written : {out_p}")


if __name__ == "__main__":
    main()
