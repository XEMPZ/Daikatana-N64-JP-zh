"""Localize the 312x312 CI8 N64 controller diagram (dword_8023317C in bundle 0x32C6D0)
for Daikatana (JP) N64 v3.1.

Preserves the N64 controller art, red/cyan leader lines, ↕/↔ icons, and original English
labels while adding crisp 12px native MS Gothic EBLC Traditional Chinese (warm gold) labels
using unused palette slots 217..220 (zero impact on existing 217 palette entries).
"""
import struct
import sys
import numpy as np
from PIL import Image

sys.path.insert(0, r"D:\手簿软件研究\老游戏机理研究\汉化游戏研究\N64\zh_build_v3")
import font_hybrid as fh

BUNDLE_OFF = 0x32C6D0
BUNDLE_END = 0x345E20
BUNDLE_VA = 0x800F6400
TEX_VA = 0x8012F2A0
PAL_VA = 0x80146EE0
W, H, TW, TH = 312, 312, 24, 24

# Unused palette slots (original max index is 216, npal = 224 -> 217..223 are free!)
IDX_GOLD = 217
IDX_GOLD_MID = 218
IDX_SHADOW = 219


def _rgba5551(r: int, g: int, b: int, a: int = 1) -> int:
    return (((r >> 3) & 0x1F) << 11) | (((g >> 3) & 0x1F) << 6) | (((b >> 3) & 0x1F) << 1) | (a & 1)


def _draw_label_12(idx_arr: np.ndarray, text: str, x0: int, y0: int):
    # Render using MS Gothic native 12px EBLC (falls back to ZGDH if missing)
    mask = fh._render_hybrid_line(text, 12)
    lh, lw = mask.shape
    assert x0 + lw <= W and y0 + lh <= H, f"Label {text!r} out of bounds: ({x0},{y0}) {lw}x{lh}"
    # 1px dark drop shadow
    for ry in range(lh):
        for rx in range(lw):
            if mask[ry, rx]:
                sy, sx = y0 + ry + 1, x0 + rx + 1
                if 0 <= sy < H and 0 <= sx < W and idx_arr[sy, sx] == 0:
                    idx_arr[sy, sx] = IDX_SHADOW
    # Crisp warm gold (top 2/3 bright gold, bottom 1/3 slightly deeper gold matching v3.0 feel)
    for ry in range(lh):
        col = IDX_GOLD if ry < 8 else IDX_GOLD_MID
        for rx in range(lw):
            if mask[ry, rx]:
                idx_arr[y0 + ry, x0 + rx] = col


def patch_controller_diagram(dec_bundle: bytearray) -> np.ndarray:
    """Patch controller diagram inside decoded 0x32C6D0 bundle in-place. Returns preview RGBA array."""
    trel = TEX_VA - BUNDLE_VA
    prel = PAL_VA - BUNDLE_VA
    npal = (len(dec_bundle) - prel) // 2
    assert npal >= 220, f"Expected >=220 palette entries, got {npal}"
    assert max(dec_bundle[trel : trel + W * H]) < IDX_GOLD, "Palette slot 217 already used!"

    # Write warm-gold + deep-gold + shadow palette entries (opaque RGB5551)
    struct.pack_into(">H", dec_bundle, prel + IDX_GOLD * 2, _rgba5551(248, 208, 112, 1))
    struct.pack_into(">H", dec_bundle, prel + IDX_GOLD_MID * 2, _rgba5551(208, 168, 84, 1))
    struct.pack_into(">H", dec_bundle, prel + IDX_SHADOW * 2, _rgba5551(16, 12, 8, 1))

    # Untile 24x24 CI8
    idx_arr = np.zeros((H, W), dtype=np.uint8)
    p = trel
    for ty in range(H // TH):
        for tx in range(W // TW):
            for y in range(TH):
                idx_arr[ty * TH + y, tx * TW : (tx + 1) * TW] = np.frombuffer(
                    dec_bundle[p : p + TW], dtype=np.uint8
                )
                p += TW

    # Add crisp 12px Traditional Chinese annotations beside/below each English diagram label
    # Exact verified English bands:
    #   PAUSE          : y= 15.. 28, x=195..254
    #   MOVE           : y= 62.. 75, x=195..246
    #   HEAD MOVEMENT  : y=108..137, x=195..297
    #   WEAPON SELECT  : y=154..181, x=195..273
    #   ↕ WALK/RUN     : y=200..217, x=177..291
    #   ↔ WEAPON SELECT: y=233..262, x=175..273
    labels = [
        ("暫停",     260,  16),  # right of PAUSE
        ("移動",     252,  63),  # right of MOVE
        ("轉動視角", 195, 140),  # cleanly below HEAD MOVEMENT (gap y=138..153)
        ("切換武器", 195, 185),  # cleanly below WEAPON SELECT (gap y=182..199)
        ("前後走跑", 195, 220),  # cleanly below ↕ WALK/RUN    (gap y=218..232)
        ("切換武器", 195, 265),  # cleanly below ↔ WEAPON SELECT (empty below y=262)
    ]
    for txt, x0, y0 in labels:
        _draw_label_12(idx_arr, txt, x0, y0)

    # Retile 24x24 CI8
    out = bytearray(W * H)
    p = 0
    for ty in range(H // TH):
        for tx in range(W // TW):
            tile = idx_arr[ty * TH : (ty + 1) * TH, tx * TW : (tx + 1) * TW]
            for y in range(TH):
                out[p : p + TW] = tile[y].tobytes()
                p += TW
    dec_bundle[trel : trel + W * H] = out

    # Build preview RGBA on black background
    pal = []
    for i in range(256):
        if i < npal:
            c = struct.unpack_from(">H", dec_bundle, prel + i * 2)[0]
            pal.append((((c >> 11) & 0x1F) * 255 // 31, ((c >> 6) & 0x1F) * 255 // 31, ((c >> 1) & 0x1F) * 255 // 31, 255 if (c & 1) else 0))
        else:
            pal.append((0, 0, 0, 0))
    pal_arr = np.asarray(pal, dtype=np.uint8)
    rgba = pal_arr[idx_arr]
    bg = np.zeros((H, W, 4), dtype=np.uint8)
    bg[:, :, 3] = 255
    m = rgba[:, :, 3] > 0
    bg[m] = rgba[m]
    return bg


if __name__ == "__main__":
    sys.path.insert(0, r"D:\手簿软件研究\老游戏机理研究\汉化游戏研究\N64\zh_build")
    import tag1_codec as tc
    rom = open(r"D:\手簿软件研究\老游戏机理研究\汉化游戏研究\N64\zh_build_v3\Daikatana_JP_zh_v3.0.z64", "rb").read()
    dec, used = tc.decode_tag1(rom, BUNDLE_OFF)
    prev = patch_controller_diagram(dec)
    out_p = r"C:\Users\evilbaby\.gemini\antigravity\brain\1fdc31f7-5a7e-46c8-8772-a8d146c1a11b\scratch\btn_diagram_v31_preview.png"
    Image.fromarray(prev, "RGBA").save(out_p)
    comp = tc.encode_tag1(bytes(dec))
    print(f"orig slot: {BUNDLE_END - BUNDLE_OFF} B (used {used}), new comp: {len(comp)} B (delta {len(comp) - (BUNDLE_END - BUNDLE_OFF):+d} B)")
    print("preview saved:", out_p)
