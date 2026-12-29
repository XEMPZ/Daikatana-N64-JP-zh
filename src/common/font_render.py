"""Parameterizable N64 I4 (4bpp) Chinese glyph bank renderer.

Defaults to SimSun2.TTC (huge crisp glyph coverage, 0 missing chars).
Swap fonts anytime via CLI `--font <path>` without changing the hook or translation files.

Output format:
- bank_16: 16x16 4bpp I4, 128 bytes/glyph (for 640x480 UI: MainSelect, ContPak, StageName, SystemError)
- bank_12: 12x12 4bpp I4 placed at top-left of 16x16 stride, 128 bytes/glyph (for 320x240 UI: Game, mGame)
  (16px stride = 8 bytes/row, exact N64 TMEM line alignment!)
"""
from PIL import Image, ImageDraw, ImageFont
import numpy as np

DEFAULT_FONT = r"D:\手簿软件研究\老游戏机理研究\汉化常用字体及说明\SimSun2.TTC"


def encode_2byte(glyph_id: int) -> bytes:
    """Encode glyph_id (0..1919) into 2 safe bytes (lead in 0x81..0xFE, trail in 0x40..0xFE)."""
    if not (0 <= glyph_id < 1920):
        raise ValueError(f"glyph_id out of range: {glyph_id}")
    row = glyph_id // 192
    col = glyph_id % 192
    b0 = 0x81 + row
    b1 = 0x40 + col
    if b1 == 0xFF:
        raise ValueError(f"Invalid trail byte 0xFF for glyph_id={glyph_id}")
    return bytes((b0, b1))


def pack_i4(arr: np.ndarray) -> bytes:
    """Pack a (H, W) uint8 array with values 0..15 into big-endian I4 (high nibble = left pixel)."""
    h, w = arr.shape
    assert w % 2 == 0
    out = bytearray((h * w) // 2)
    idx = 0
    for y in range(h):
        row = arr[y]
        for x in range(0, w, 2):
            out[idx] = ((int(row[x]) & 0xF) << 4) | (int(row[x + 1]) & 0xF)
            idx += 1
    return bytes(out)


def render_glyph_i4(
    ch: str,
    font_path: str,
    cell_size: int,
    font_size: int,
    buf_size: int = 16,
    gamma: float = 0.8,
    contrast: float = 1.25,
    bold: int = 0,
    y_offset: int = 0,
) -> bytes:
    """Render a single character into a (buf_size x buf_size) 4bpp I4 byte block."""
    # Supersample 2x for crisp anti-aliased strokes, then downsample cleanly
    ss = 2
    img = Image.new("L", (cell_size * ss, cell_size * ss), 0)
    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype(font_path, font_size * ss)

    bbox = draw.textbbox((0, 0), ch, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    x = (cell_size * ss - tw) // 2 - bbox[0]
    y = (cell_size * ss - th) // 2 - bbox[1] + y_offset * ss
    # Optional slight stroke thicken for legibility at low N64 resolution
    if bold > 0:
        for dx in range(0, bold + 1):
            draw.text((x + dx, y), ch, fill=255, font=font)
    else:
        draw.text((x, y), ch, fill=255, font=font)

    img = img.resize((cell_size, cell_size), Image.Resampling.LANCZOS)
    arr = np.asarray(img, dtype=np.float32) / 255.0
    # Boost contrast & curve so N64 G_IM_FMT_I (4bpp intensity=alpha) stays solid and bright on dark UI
    arr = np.clip(arr * contrast, 0.0, 1.0)
    arr = np.power(arr, gamma)
    # Snap strong strokes to full intensity (15) to avoid dim thin lines on dark backgrounds
    q = np.round(arr * 15.0).astype(np.uint8)
    q[q <= 2] = 0
    q[q >= 11] = 15

    canvas = np.zeros((buf_size, buf_size), dtype=np.uint8)
    canvas[:cell_size, :cell_size] = q
    return pack_i4(canvas)


def build_glyph_banks(
    chars: list[str],
    font_path: str = DEFAULT_FONT,
    size16: int = 16,
    size12: int = 12,
    bold: int = 1,
) -> tuple[dict[str, bytes], bytes, bytes]:
    """Return (char_to_2bytes, bank_16_bytes, bank_12_bytes)."""
    # Deduplicate preserving order
    uniq = []
    seen = set()
    for ch in chars:
        if ch not in seen:
            seen.add(ch)
            uniq.append(ch)
    if len(uniq) > 1920:
        raise ValueError(f"Too many unique glyphs: {len(uniq)} > 1920")

    char_map: dict[str, bytes] = {}
    bank16 = bytearray()
    bank12 = bytearray()

    gid = 0
    for ch in uniq:
        if gid % 192 == 191:
            # Skip trail byte 0xFF slot (reserved)
            bank16.extend(bytes(128))
            bank12.extend(bytes(128))
            gid += 1
        if gid >= 1920:
            raise ValueError(f"Glyph slot overflow: {gid} >= 1920")
        char_map[ch] = encode_2byte(gid)
        bank16.extend(render_glyph_i4(ch, font_path, cell_size=16, font_size=size16, buf_size=16, bold=bold, gamma=0.55, contrast=1.75))
        bank12.extend(render_glyph_i4(ch, font_path, cell_size=12, font_size=size12, buf_size=16, bold=0, gamma=0.55, contrast=1.75))
        gid += 1

    return char_map, bytes(bank16), bytes(bank12)


if __name__ == "__main__":
    # Quick preview strip saved to zh_build/font_preview.png
    import os
    sample = "单人游戏多人游戏设置读档存档第章关体力攻击速度跳跃力量确定取消"
    cmap, b16, b12 = build_glyph_banks(list(sample))
    n = len(cmap)
    sheet = Image.new("L", (n * 32, 32 * 2 + 16), 24)
    for i in range(n):
        for row, bank, cell in [(0, b16, 16), (1, b12, 12)]:
            chunk = bank[i * 128:(i + 1) * 128]
            tile = Image.new("L", (16, 16), 0)
            px = tile.load()
            for y in range(16):
                for x in range(0, 16, 2):
                    bv = chunk[y * 8 + x // 2]
                    px[x, y] = ((bv >> 4) & 0xF) * 17
                    px[x + 1, y] = (bv & 0xF) * 17
            tile = tile.resize((32, 32), Image.Resampling.NEAREST)
            sheet.paste(tile, (i * 32, row * 40))
    out_p = os.path.join(os.path.dirname(__file__), "font_preview.png")
    sheet.save(out_p)
    print(f"Rendered {n} glyphs with {os.path.basename(DEFAULT_FONT)} -> {out_p}")
    print(f"bank16={len(b16)} B, bank12={len(b12)} B")
