"""Hybrid MS Gothic (native EBLC bitmap) + ZhengGeDianHei-16 (DotGothic16-derived Traditional pixel font)
renderer for Daikatana (JP) N64 v3.0.

Rules:
- Uses MS Gothic native embedded bitmap whenever the exact Traditional/Kyujitai codepoint has one
  at the target ppem (16px: 6,755 CJK glyphs; 12px: checked dynamically via EBLC).
- Falls back to ZhengGeDianHei-16 for any glyph missing or outline-only in MS Gothic, preserving
  uniform crisp 1px Gothic pixel style and Traditional/Kyujitai forms (zero Shinjitai substitution).
"""
import struct
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from fontTools.ttLib import TTFont

MSG_FONT = r"C:\Windows\Fonts\msgothic.ttc"
ZGDH_FONT = r"C:\Users\evilbaby\.gemini\antigravity\brain\1fdc31f7-5a7e-46c8-8772-a8d146c1a11b\scratch\fonts_dl\ZhengGeDianHei-16.ttf"

_tt_msg = TTFont(MSG_FONT, fontNumber=0)
_msg_cmap = _tt_msg.getBestCmap()
_msg_eblc: dict[int, set[str]] = {}
for _s in _tt_msg["EBLC"].strikes:
    _ppem = _s.bitmapSizeTable.ppemY
    _gs = _msg_eblc.setdefault(_ppem, set())
    for _ist in _s.indexSubTables:
        if hasattr(_ist, "names"):
            _gs.update(_ist.names)

_fcache: dict[tuple[str, int, int], ImageFont.FreeTypeFont] = {}


def _get_font(fp: str, sz: int, idx: int = 0) -> ImageFont.FreeTypeFont:
    k = (fp, sz, idx)
    if k not in _fcache:
        _fcache[k] = ImageFont.truetype(fp, sz, index=idx)
    return _fcache[k]


def has_msg_eblc(ch: str, ppem: int = 16) -> bool:
    cp = ord(ch)
    gn = _msg_cmap.get(cp)
    if not gn:
        return False
    return gn in _msg_eblc.get(ppem, set())


def _render_msg_eblc(ch: str, size: int) -> np.ndarray:
    fnt = _get_font(MSG_FONT, size, 0)
    im = Image.new("1", (size, size + 2), 0)
    dr = ImageDraw.Draw(im)
    dr.fontmode = "1"
    dr.text((0, 1), ch, fill=1, font=fnt)
    return np.asarray(im, dtype=np.uint8)[1 : 1 + size, 0:size]


def _render_zgdh_centered(ch: str, size: int) -> np.ndarray:
    fnt = _get_font(ZGDH_FONT, size, 0)
    pad = 6
    im = Image.new("1", (size + pad * 2, size + pad * 2), 0)
    dr = ImageDraw.Draw(im)
    dr.fontmode = "1"
    dr.text((pad, pad), ch, fill=1, font=fnt)
    arr = np.asarray(im, dtype=np.uint8)
    ys, xs = np.where(arr > 0)
    out = np.zeros((size, size), dtype=np.uint8)
    if len(ys) == 0:
        return out
    sub = arr[int(ys.min()) : int(ys.max()) + 1, int(xs.min()) : int(xs.max()) + 1]
    sh, sw = sub.shape
    if sh > size:
        sub = sub[:size, :]
        sh = size
    if sw > size:
        sub = sub[:, :size]
        sw = size
    oy = (size - sh) // 2
    ox = (size - sw) // 2
    out[oy : oy + sh, ox : ox + sw] = sub
    return out


def render_hybrid_mask(ch: str, size: int = 16) -> tuple[np.ndarray, str]:
    """Return (size x size uint8 0/1 mask, source_tag 'msg' | 'zgdh' | 'space')."""
    if ch == " ":
        return np.zeros((size, size), dtype=np.uint8), "space"
    if has_msg_eblc(ch, size):
        return _render_msg_eblc(ch, size), "msg"
    return _render_zgdh_centered(ch, size), "zgdh"


def render_glyph_1bpp_hybrid(ch: str) -> tuple[bytes, str]:
    """Render 16x16 1bpp big-endian (32 B/glyph, MSB=left) for Demo cutscenes."""
    mask, src = render_hybrid_mask(ch, 16)
    out = bytearray(32)
    for ry in range(16):
        b0 = b1 = 0
        for cx in range(8):
            if mask[ry, cx]:
                b0 |= (0x80 >> cx)
            if mask[ry, 8 + cx]:
                b1 |= (0x80 >> cx)
        out[ry * 2] = b0
        out[ry * 2 + 1] = b1
    return bytes(out), src


def encode_2byte(glyph_id: int) -> bytes:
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


def build_hybrid_ui_banks(chars: list[str]) -> tuple[dict[str, bytes], bytes, bytes, dict]:
    """Build 16x16 I4 and 12x12 I4 banks (both 128 B/glyph, 16px stride) using MS Gothic + ZhengGeDianHei-16."""
    uniq = []
    seen = set()
    for ch in chars:
        if ch not in seen:
            seen.add(ch)
            uniq.append(ch)
    char_map: dict[str, bytes] = {}
    bank16 = bytearray()
    bank12 = bytearray()
    stats = {"msg16": 0, "zgdh16": 0, "msg12": 0, "zgdh12": 0, "zgdh16_chars": []}

    gid = 0
    for ch in uniq:
        if gid % 192 == 191:
            bank16.extend(bytes(128))
            bank12.extend(bytes(128))
            gid += 1
        if gid >= 1920:
            raise ValueError(f"Glyph slot overflow: {gid}")
        char_map[ch] = encode_2byte(gid)

        # Crisp 1bpp pixel mask -> full intensity 15 (0 or 15 in I4) for sharp N64 pixel look
        m16, s16 = render_hybrid_mask(ch, 16)
        stats["msg16" if s16 == "msg" else "zgdh16"] += 1 if s16 != "space" else 0
        if s16 == "zgdh":
            stats["zgdh16_chars"].append(ch)
        bank16.extend(pack_i4((m16 * 15).astype(np.uint8)))

        # 12x12 placed top-left inside 16x16 stride (exact N64 TMEM line alignment)
        m12, s12 = render_hybrid_mask(ch, 12)
        stats["msg12" if s12 == "msg" else "zgdh12"] += 1 if s12 != "space" else 0
        canvas12 = np.zeros((16, 16), dtype=np.uint8)
        canvas12[:12, :12] = m12 * 15
        bank12.extend(pack_i4(canvas12))
        gid += 1

    return char_map, bytes(bank16), bytes(bank12), stats


def _render_hybrid_line(text: str, sz: int) -> np.ndarray:
    """Render a single line of text as uint8 0/1 mask using MS Gothic + ZhengGeDianHei-16.
    ASCII characters use proportional/half-width advance (~sz//2) so numbers & English fit nicely."""
    glyphs = []
    total_w = 0
    for ch in text:
        if ch == " ":
            gw = max(4, sz // 2)
            glyphs.append((None, gw))
            total_w += gw
        elif ord(ch) < 0x80:
            # Render ASCII using MS Gothic half-width
            fnt = _get_font(MSG_FONT, sz, 0)
            im = Image.new("1", (sz + 2, sz + 2), 0)
            dr = ImageDraw.Draw(im)
            dr.fontmode = "1"
            dr.text((0, 1), ch, fill=1, font=fnt)
            a = np.asarray(im, dtype=np.uint8)[1 : 1 + sz, :]
            gw = max(4, sz // 2)
            glyphs.append((a[:, :gw], gw))
            total_w += gw
        else:
            m, _ = render_hybrid_mask(ch, sz)
            # Full-width CJK punctuation trim check? Keep crisp sz width!
            glyphs.append((m, sz))
            total_w += sz
    out = np.zeros((sz, max(1, total_w)), dtype=np.uint8)
    x = 0
    for g, gw in glyphs:
        if g is not None:
            out[:, x : x + gw] = g
        x += gw
    return out


def pack_i4_tiled_binary(arr_01: np.ndarray, tw: int, th: int) -> bytes:
    """Pack binary/0..15 (H, W) uint8 array into N64 tiled I4."""
    h, w = arr_01.shape
    assert w % tw == 0 and h % th == 0 and tw % 2 == 0
    q = (arr_01 * 15).astype(np.uint8) if arr_01.max() <= 1 else arr_01
    out = bytearray((w * h) // 2)
    p = 0
    st = tw // 2
    for ty in range(h // th):
        for tx in range(w // tw):
            tile = q[ty * th : (ty + 1) * th, tx * tw : (tx + 1) * tw]
            for y in range(th):
                row = tile[y]
                for x in range(st):
                    out[p] = ((int(row[x * 2]) & 0xF) << 4) | (int(row[x * 2 + 1]) & 0xF)
                    p += 1
    return bytes(out)


def render_text_box_hybrid_i4(text: str, w: int, h: int, tw: int, th: int, align: str = "left", pad_x: int = 2) -> bytes:
    """Auto-fit crisp MS Gothic + ZhengGeDianHei-16 bitmap text inside (w x h) tiled I4."""
    lines = text.split("\n")
    nlines = len(lines)
    # Pick largest crisp size (prefer 16, 14, 12, 11, 10) where every line fits horizontally & vertically
    chosen_sz = 10
    chosen_lines = None
    for sz in (16, 15, 14, 13, 12, 11, 10, 9):
        if nlines * sz > h and sz > 9:
            # Allow tight 1px overlap only when box strictly demands it (e.g. 4 lines in 64px = 16 exact)
            continue
        rendered = [_render_hybrid_line(ln, sz) for ln in lines]
        max_lw = max(r.shape[1] for r in rendered)
        if max_lw <= w - pad_x * 2:
            chosen_sz = sz
            chosen_lines = rendered
            break
    if chosen_lines is None:
        chosen_sz = max(9, min(12, h // max(1, nlines)))
        chosen_lines = [_render_hybrid_line(ln, chosen_sz) for ln in lines]

    canvas = np.zeros((h, w), dtype=np.uint8)
    step = h / max(1, nlines)
    for i, r in enumerate(chosen_lines):
        lh, lw = r.shape
        if lw > w - pad_x * 2:
            r = r[:, : w - pad_x * 2]
            lw = r.shape[1]
        x = (w - lw) // 2 if align == "center" else pad_x
        y = int(i * step + (step - lh) / 2)
        y = max(0, min(h - lh, y))
        canvas[y : y + lh, x : x + lw] |= r
    return pack_i4_tiled_binary(canvas, tw, th)


def patch_ab_prompt_hybrid_ci4(buf: bytearray, base_va: int, desc_off: int, rom: bytes, label: str):
    """Preserve N64 (A)/(B) button circle (left 34 px) and draw Traditional Chinese label via MS Gothic + ZGDH."""
    w, h, tw, th, fmt, pad, pal_ptr, tex_ptr = struct.unpack_from(">HHBBBBII", rom, desc_off)
    assert fmt == 2 and w == 128 and h == 32
    trel, prel = tex_ptr - base_va, pal_ptr - base_va
    pal = []
    for i in range(16):
        c = struct.unpack_from(">H", rom, prel + i * 2)[0] if prel < len(rom) else 0
        c = struct.unpack_from(">H", buf, prel + i * 2)[0]
        pal.append((((c >> 11) & 0x1F) * 255 // 31, ((c >> 6) & 0x1F) * 255 // 31, ((c >> 1) & 0x1F) * 255 // 31, 255 if (c & 1) else 0))

    idx_arr = np.zeros((h, w), dtype=np.uint8)
    p = trel
    st = tw // 2
    for ty in range(h // th):
        for tx in range(w // tw):
            for y in range(th):
                for x in range(st):
                    bv = buf[p + y * st + x]
                    idx_arr[ty * th + y, tx * tw + x * 2] = (bv >> 4) & 0xF
                    idx_arr[ty * th + y, tx * tw + x * 2 + 1] = bv & 0xF
            p += (tw * th) // 2

    trans_idx = next((i for i, c in enumerate(pal) if c[3] == 0), 0)
    text_indices = sorted(set(int(v) for v in idx_arr[:, 38:].ravel() if v != trans_idx))
    if not text_indices:
        text_indices = [i for i, c in enumerate(pal) if c[3] > 0]
    text_indices.sort(key=lambda i: 0.299 * pal[i][0] + 0.587 * pal[i][1] + 0.114 * pal[i][2])
    idx_arr[:, 34:] = trans_idx

    # Render crisp 22px MS Gothic/ZGDH (exact MS Gothic 22px EBLC exists!)
    line_m = _render_hybrid_line(label, 22)
    # Add subtle 1px vertical thicken for crisp retro bevel match if narrow
    lh, lw = line_m.shape
    x0 = 40
    if x0 + lw > w - 2:
        line_m = _render_hybrid_line(label, 18)
        lh, lw = line_m.shape
    y0 = (h - lh) // 2
    # Optional 1px dark shadow offset (down-right) matching original A/B buttons
    shadow_idx = text_indices[0]
    mid_idx = text_indices[len(text_indices) // 2]
    hi_idx = text_indices[-1]
    for ry in range(lh):
        for rx in range(lw):
            if line_m[ry, rx]:
                sy, sx = y0 + ry + 1, x0 + rx + 1
                if 0 <= sy < h and 36 <= sx < w:
                    idx_arr[sy, sx] = shadow_idx
    for ry in range(lh):
        col_i = hi_idx if ry < (lh * 2 // 3) else mid_idx
        for rx in range(lw):
            if line_m[ry, rx]:
                yy, xx = y0 + ry, x0 + rx
                if 0 <= yy < h and 36 <= xx < w:
                    idx_arr[yy, xx] = col_i

    out = bytearray((w * h) // 2)
    p = 0
    for ty in range(h // th):
        for tx in range(w // tw):
            tile = idx_arr[ty * th : (ty + 1) * th, tx * tw : (tx + 1) * tw]
            for y in range(th):
                row = tile[y]
                for x in range(st):
                    out[p] = ((int(row[x * 2]) & 0xF) << 4) | (int(row[x * 2 + 1]) & 0xF)
                    p += 1
    buf[trel : trel + len(out)] = out
