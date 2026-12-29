"""Render and pack all localized I4 / CI4 sprites across Resident, SystemError, Kemco,
ContPak, MainSelect, StageName, and Game bundles."""
import os
import struct
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from font_render import DEFAULT_FONT


def pack_i4_tiled(arr_l: np.ndarray, tw: int, th: int) -> bytes:
    """Pack a (H, W) uint8 array (0..255) into N64 tiled I4 (4bpp intensity)."""
    h, w = arr_l.shape
    assert w % tw == 0 and h % th == 0 and tw % 2 == 0
    # Convert 0..255 -> 0..15 with crisp high-contrast boost
    f = arr_l.astype(np.float32) / 255.0
    f = np.clip(f * 1.45, 0.0, 1.0)
    f = np.power(f, 0.62)
    q = np.round(f * 15.0).astype(np.uint8)
    q[q <= 1] = 0
    q[q >= 12] = 15

    out = bytearray((w * h) // 2)
    p = 0
    stride = tw // 2
    for ty in range(h // th):
        for tx in range(w // tw):
            tile = q[ty * th : (ty + 1) * th, tx * tw : (tx + 1) * tw]
            for y in range(th):
                row = tile[y]
                for x in range(stride):
                    out[p] = ((int(row[x * 2]) & 0xF) << 4) | (int(row[x * 2 + 1]) & 0xF)
                    p += 1
    return bytes(out)


def untile_ci4(buf: bytes, tex_rel: int, pal_rel: int, w: int, h: int, tw: int, th: int) -> tuple[np.ndarray, list[tuple[int, int, int, int]]]:
    pal = []
    for i in range(16):
        c = struct.unpack_from(">H", buf, pal_rel + i * 2)[0]
        pal.append((
            ((c >> 11) & 0x1F) * 255 // 31,
            ((c >> 6) & 0x1F) * 255 // 31,
            ((c >> 1) & 0x1F) * 255 // 31,
            255 if (c & 1) else 0,
        ))
    arr = np.zeros((h, w, 4), dtype=np.uint8)
    p = tex_rel
    st = tw // 2
    for ty in range(h // th):
        for tx in range(w // tw):
            for y in range(th):
                for x in range(st):
                    bv = buf[p + y * st + x]
                    arr[ty * th + y, tx * tw + x * 2] = pal[(bv >> 4) & 0xF]
                    arr[ty * th + y, tx * tw + x * 2 + 1] = pal[bv & 0xF]
            p += (tw * th) // 2
    return arr, pal


def pack_ci4_tiled_indices(idx_arr: np.ndarray, tw: int, th: int) -> bytes:
    h, w = idx_arr.shape
    out = bytearray((w * h) // 2)
    p = 0
    st = tw // 2
    for ty in range(h // th):
        for tx in range(w // tw):
            tile = idx_arr[ty * th : (ty + 1) * th, tx * tw : (tx + 1) * tw]
            for y in range(th):
                row = tile[y]
                for x in range(st):
                    out[p] = ((int(row[x * 2]) & 0xF) << 4) | (int(row[x * 2 + 1]) & 0xF)
                    p += 1
    return bytes(out)


def render_text_box_i4(text: str, w: int, h: int, tw: int, th: int, font_path: str, align: str = "left", pad_x: int = 2) -> bytes:
    """Auto-fit multiline Chinese text crisply inside (w x h) tiled I4."""
    lines = text.split("\n")
    nlines = len(lines)
    # Supersample 2x for crisp edges
    ss = 2
    img = Image.new("L", (w * ss, h * ss), 0)
    dr = ImageDraw.Draw(img)

    # Pick largest font size that fits vertically and horizontally
    max_line_h = (h * ss) // max(1, nlines)
    start_sz = min(15 if h >= 16 else h, max(10, (max_line_h // ss)))
    if nlines == 1 and h == 16:
        start_sz = 14
    chosen_font = None
    for sz in range(start_sz, 7, -1):
        fnt = ImageFont.truetype(font_path, sz * ss)
        max_tw = 0
        for ln in lines:
            bb = dr.textbbox((0, 0), ln, font=fnt)
            max_tw = max(max_tw, bb[2] - bb[0])
        if max_tw <= (w - pad_x * 2) * ss:
            chosen_font = fnt
            chosen_sz = sz
            break
    if chosen_font is None:
        chosen_font = ImageFont.truetype(font_path, 9 * ss)
        chosen_sz = 9

    line_step = (h * ss) / max(1, nlines)
    for i, ln in enumerate(lines):
        bb = dr.textbbox((0, 0), ln, font=chosen_font)
        lw = bb[2] - bb[0]
        lh = bb[3] - bb[1]
        if align == "center":
            x = (w * ss - lw) // 2 - bb[0]
        else:
            x = pad_x * ss - bb[0]
        y = int(i * line_step + (line_step - lh) / 2 - bb[1])
        # Slight horizontal thicken when small/thin (SimSun)
        dr.text((x, y), ln, fill=255, font=chosen_font)
        if chosen_sz >= 12:
            dr.text((x + 1, y), ln, fill=255, font=chosen_font)

    out_im = img.resize((w, h), Image.Resampling.LANCZOS)
    return pack_i4_tiled(np.asarray(out_im, dtype=np.uint8), tw, th)


def patch_ab_prompt_ci4(buf: bytearray, base_va: int, desc_off: int, rom: bytes, label: str, font_path: str):
    """Preserve exact N64 (A)/(B) button icon (left 34 px) and replace Japanese text on right."""
    w, h, tw, th, fmt, pad, pal_ptr, tex_ptr = struct.unpack_from(">HHBBBBII", rom, desc_off)
    assert fmt == 2 and w == 128 and h == 32
    trel, prel = tex_ptr - base_va, pal_ptr - base_va
    rgba, pal = untile_ci4(buf, trel, prel, w, h, tw, th)
    # Build index map of original pixels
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

    # Find transparent index (a == 0) and grayscale luminance palette indices from the original text region (x >= 38)
    trans_idx = next((i for i, c in enumerate(pal) if c[3] == 0), 0)
    text_indices = sorted(set(int(v) for v in idx_arr[:, 38:].ravel() if v != trans_idx))
    if not text_indices:
        text_indices = [i for i, c in enumerate(pal) if c[3] > 0]
    text_indices.sort(key=lambda i: 0.299 * pal[i][0] + 0.587 * pal[i][1] + 0.114 * pal[i][2])
    # Clear old Japanese text region completely (avoid stray speckles beside A/B circle)
    idx_arr[:, 34:] = trans_idx

    # Render crisp Chinese label into x=[38..126], y=[2..30]
    rw, rh = 88, 28
    ss = 2
    im = Image.new("L", (rw * ss, rh * ss), 0)
    dr = ImageDraw.Draw(im)
    fnt = ImageFont.truetype(font_path, 22 * ss)
    bb = dr.textbbox((0, 0), label, font=fnt)
    tw_px, th_px = bb[2] - bb[0], bb[3] - bb[1]
    x = 2 * ss - bb[0]
    y = (rh * ss - th_px) // 2 - bb[1]
    dr.text((x, y), label, fill=255, font=fnt)
    dr.text((x + 2, y), label, fill=255, font=fnt)
    small = np.asarray(im.resize((rw, rh), Image.Resampling.LANCZOS), dtype=np.uint8)
    # Map brightness -> closest grayscale text palette index (vertical gradient like original!)
    for yy in range(rh):
        for xx in range(rw):
            v = small[yy, xx]
            if v < 64:
                continue
            # Dark shadow / mid / bright ramp
            if v >= 190:
                idx_arr[2 + yy, 38 + xx] = text_indices[-1]
            elif v >= 120:
                idx_arr[2 + yy, 38 + xx] = text_indices[len(text_indices) // 2]
            else:
                idx_arr[2 + yy, 38 + xx] = text_indices[0]

    packed = pack_ci4_tiled_indices(idx_arr, tw, th)
    buf[trel : trel + len(packed)] = packed


def patch_stage_title_ci4(buf: bytearray, base_va: int, desc_off: int, rom: bytes, label: str, ep_idx: int, font_path: str):
    """Render Chinese stage title matching each episode's exact original 16-color CI4 palette & style."""
    w, h, tw, th, fmt, pad, pal_ptr, tex_ptr = struct.unpack_from(">HHBBBBII", rom, desc_off)
    assert fmt == 2
    trel, prel = tex_ptr - base_va, pal_ptr - base_va
    _, pal = untile_ci4(buf, trel, prel, w, h, tw, th)
    trans_idx = next((i for i, c in enumerate(pal) if c[3] == 0), 0)
    opaque = [i for i, c in enumerate(pal) if i != trans_idx]
    # Sort opaque indices by perceived brightness (darkest -> brightest)
    opaque.sort(key=lambda i: 0.299 * pal[i][0] + 0.587 * pal[i][1] + 0.114 * pal[i][2])
    # Also find reddest index for Ep3 gothic outline
    reddest = max(opaque, key=lambda i: pal[i][0] - (pal[i][1] + pal[i][2]) * 0.45)

    ss = 2
    mask = Image.new("L", (w * ss, h * ss), 0)
    dr = ImageDraw.Draw(mask)
    # Fit nicely inside w x h
    max_sz = min(int(h * 0.80), 42 if h >= 64 else 28)
    fnt = None
    for sz in range(max_sz, 14, -1):
        f = ImageFont.truetype(font_path, sz * ss)
        bb = dr.textbbox((0, 0), label, font=f)
        if (bb[2] - bb[0]) <= (w - 8) * ss:
            fnt = f
            break
    if fnt is None:
        fnt = ImageFont.truetype(font_path, 14 * ss)
    bb = dr.textbbox((0, 0), label, font=fnt)
    lx = (w * ss - (bb[2] - bb[0])) // 2 - bb[0]
    ly = (h * ss - (bb[3] - bb[1])) // 2 - bb[1]
    dr.text((lx, ly), label, fill=255, font=fnt)
    dr.text((lx + 2, ly), label, fill=255, font=fnt)
    dr.text((lx, ly + 2), label, fill=255, font=fnt)

    # Dilated outline mask
    outline_im = Image.new("L", (w * ss, h * ss), 0)
    odr = ImageDraw.Draw(outline_im)
    for ox in (-3, -2, 0, 2, 3):
        for oy in (-3, -2, 0, 2, 3):
            odr.text((lx + ox, ly + oy), label, fill=255, font=fnt)

    fg = np.asarray(mask.resize((w, h), Image.Resampling.LANCZOS), dtype=np.uint8)
    ol = np.asarray(outline_im.resize((w, h), Image.Resampling.LANCZOS), dtype=np.uint8)

    idx_arr = np.full((h, w), trans_idx, dtype=np.uint8)
    n = len(opaque)
    for y in range(h):
        yf = y / max(1, h - 1)
        for x in range(w):
            if fg[y, x] >= 120:
                if ep_idx == 2:
                    # Ep3 gothic dark fill with crimson outline
                    idx_arr[y, x] = opaque[min(1, n - 1)]
                elif ep_idx == 3:
                    # Ep4 sci-fi dark interior with crisp white outline
                    idx_arr[y, x] = opaque[0]
                else:
                    # Ep1 metallic rust / Ep2 Greek bevel gradient top bright -> bottom dark
                    pos = int((1.0 - yf * 0.72) * (n - 1))
                    idx_arr[y, x] = opaque[max(0, min(n - 1, pos))]
            elif ol[y, x] >= 110:
                if ep_idx == 2:
                    idx_arr[y, x] = reddest
                elif ep_idx == 3:
                    idx_arr[y, x] = opaque[-1]
                else:
                    idx_arr[y, x] = opaque[0]

    packed = pack_ci4_tiled_indices(idx_arr, tw, th)
    buf[trel : trel + len(packed)] = packed


# Complete, verified translation tables for all I4/CI4 texture bundles
SYSERR_I4 = [
    (0x0000, 192, 32, 64, 32, "请先关闭主机电源，\n然后连接手柄。"),
]

KEMCO_I4 = [
    (0x0000, 208, 128, 16, 64, "高画质模式需要\n使用内存扩展卡。\n\n请先关闭电源，\n装上内存扩展卡后，\n再重新开启电源。"),
    (0x3400, 240, 48, 16, 48, "已检测到内存扩展卡。\n如需启用高画质模式，\n请在设置菜单中选择。"),
]

RUMBLE_I4 = (0x0000, 752, 16, 16, 16, "如果使用震动包，请在开始游戏前确认震动包已正确插入手柄。")

CONTPAK_I4 = [
    (0x156d0, 208, 144, 16, 16, "未检测到记忆卡！\n\n保存游戏进度需要\n使用记忆卡。\n请在手柄1上插入\n记忆卡。\n\n若不存档直接继续，\n请按 A 键。"),
    (0x19150, 160, 16, 32, 16, "要保存在这里吗？"),
    (0x19650,  80, 16, 16, 16, "取消"),
    (0x198d0,  48, 16, 16, 16, "保存"),
    (0x19a50, 144, 16, 16, 16, "要删除此存档吗？"),
    (0x19ed0,  48, 16, 16, 16, "删除"),
    (0x1a050, 192, 16, 64, 16, "未检测到记忆卡！"),
    (0x1a650,  64, 16, 32, 16, "重试"),
    (0x1a850, 160, 16, 32, 16, "不存档直接继续"),
    (0x1ad50, 160, 16, 32, 16, "不读档直接继续"),
    (0x1b250, 128, 16, 64, 16, "没有存档数据！"),
    (0x1b650, 224, 32, 32, 16, "请将震动包更换为\n记忆卡。"),
    (0x1c450, 224, 32, 32, 16, "记忆卡可能已损坏，\n或未正确插入。"),
    (0x1d250, 192, 32, 64, 32, "已插入新的\n记忆卡。"),
    (0x1de50, 160, 32, 32, 32, "要不存档直接\n继续游戏吗？"),
    (0x1e850, 128, 16, 64, 16, "要覆盖存档吗？"),
    (0x1ec50, 112, 16, 16, 16, "已保存。"),
    (0x1efd0, 144, 16, 16, 16, "退出存档菜单"),
    (0x1f450,  64, 16, 32, 16, "继续"),
    (0x1f650, 160, 16, 32, 16, "要读取此存档吗？"),
    (0x1fb50,  48, 16, 16, 16, "读取"),
    (0x1fcd0, 224, 32, 32, 32, "记忆卡可能已损坏，\n或插入了其他配件。"),
    (0x20ad0,  96, 16, 32, 16, "尝试修复"),
    (0x20dd0, 112, 16, 16, 16, "修复成功。"),
    (0x21150, 160, 32, 32, 16, "存档数据可能会\n丢失。"),
    (0x21b50, 112, 16, 16, 16, "已读取。"),
    (0x21ed0, 144, 16, 16, 16, "退出读档菜单"),
    (0x22350, 240, 16, 16, 16, "需要1个备注和3页空间。"),
    (0x22ad0, 288, 16, 32, 16, "记忆卡内可用备注数不足。"),
    (0x233d0, 288, 16, 32, 16, "记忆卡内可用页数不足。"),
    (0x23cd0, 192, 32, 64, 32, "手柄或记忆卡\n可能出现故障。"),
    (0x248d0, 208, 64, 16, 16, "如需清理记忆卡空间，\n请按住手柄1的\nSTART键并重启\n主机。"),
    (0x262d0, 160, 16, 16, 16, "修复失败。"),
    (0x267d0, 224, 16, 32, 16, "1号存档已丢失。"),
    (0x26ed0, 224, 16, 32, 16, "2号存档已丢失。"),
    (0x275d0, 224, 16, 32, 16, "3号存档已丢失。"),
    (0x27cd0, 176, 16, 16, 16, "无法保存游戏。"),
]

MAINSEL_I4 = [
    RUMBLE_I4,
    (0x01780, 512, 16, 32, 16, "你将化身宫本宏，跨越时空，击败重重敌人与障碍！"),
    (0x02780, 464, 16, 16, 16, "2～4人对战模式，努力战胜你的对手吧！"),
    (0x03600, 416, 16, 32, 16, "运用游戏经验，按喜好调整各项设置。"),
    (0x04300, 576, 16, 32, 16, "读取存档数据，从上次保存在记忆卡的位置继续冒险。"),
    (0x05500, 416, 16, 32, 16, "保存当前进度至记忆卡。"),
    (0x06200, 176, 16, 16, 16, "请选择地图。"),
    (0x06780, 560, 16, 16, 16, "从宏、苏帕弗莱、美纪子、三岛影4人中选择喜欢的角色。"),
    (0x07900, 512, 16, 32, 16, "如需下蹲，请先按互动键，再按跳跃键。"),
    (0x08900, 192, 96, 64, 32, "多人模式支持\n2～4人同时游玩。\n\n请关闭电源后，\n将额外的手柄\n连接到主机上。"),
    (0x0ad00, 192, 64, 64, 32, "收集5颗宝石，\n最先抵达终点者\n即为本关\n胜者！！"),
    (0x0c500, 192, 48, 64, 16, "为了生存，\n击败所有对手。\n时间无限制！"),
    (0x0d700, 208, 64, 16, 64, "下拉摇杆时\n准星上移。\n松开摇杆后，\n准星不会回中。"),
    (0x0f100, 208, 64, 16, 64, "下拉摇杆时\n准星上移。\n松开摇杆后，\n准星自动回中。"),
    (0x10b00, 208, 64, 16, 64, "上推摇杆时\n准星上移。\n松开摇杆后，\n准星不会回中。"),
    (0x12500, 208, 64, 16, 64, "上推摇杆时\n准星上移。\n松开摇杆后，\n准星自动回中。"),
    (0x13f00, 144, 32, 16, 32, "请按喜好设置\n手柄按键。"),
    (0x14800, 208, 32, 16, 32, "当前武器弹药耗尽时\n自动切换其他武器。"),
    (0x15500, 208, 48, 16, 48, "高画质模式游玩时\n需要安装\n内存扩展卡。"),
    (0x16880, 288, 64, 32, 64, "你彻底战胜了对手！\n所有人都将向这位\n伟大的战士致敬。\n敌人终将屈服于你的脚下。"),
]

GAME_I4 = [
    (0x0000, 208, 64, 16, 64, "下拉摇杆时\n准星上移。\n松开摇杆后，\n准星不会回中。"),
    (0x1a00, 208, 64, 16, 64, "下拉摇杆时\n准星上移。\n松开摇杆后，\n准星自动回中。"),
    (0x3400, 208, 64, 16, 64, "上推摇杆时\n准星上移。\n松开摇杆后，\n准星不会回中。"),
    (0x4e00, 208, 64, 16, 64, "上推摇杆时\n准星上移。\n松开摇杆后，\n准星自动回中。"),
    (0x6800, 208, 32, 16, 32, "当前武器弹药耗尽时\n自动切换其他武器。"),
    (0x7500, 208, 16, 16, 16, "要重新开始本关吗？"),
    (0x7b80, 208, 16, 16, 16, "要返回主菜单吗？"),
]

STAGENAME_TITLES = [
    # (group_idx, asset_rom_off, desc_va, zh_label)
    (0, 0x35C6A0, 0x8022ec04, "沼泽"),
    (0, 0x35C6A0, 0x8022ec14, "牢房"),
    (0, 0x35C6A0, 0x8022ec24, "冰窟"),
    (0, 0x35C6A0, 0x8022ec34, "金库"),
    (1, 0x36E420, 0x8022ec44, "利姆诺斯岛"),
    (1, 0x36E420, 0x8022ec54, "地下墓穴"),
    (1, 0x36E420, 0x8022ec64, "雅典卫城"),
    (1, 0x36E420, 0x8022ec74, "帕特农神庙"),
    (2, 0x382090, 0x8022ec84, "瘟疫村"),
    (2, 0x382090, 0x8022ec94, "温德拉之塔"),
    (2, 0x382090, 0x8022eca4, "纳哈雷之塔"),
    (2, 0x382090, 0x8022ecb4, "加罗斯王城堡"),
    (3, 0x398F90, 0x8022ecc4, "恶魔岛"),
    (3, 0x398F90, 0x8022ecd4, "三岛研究中心"),
    (3, 0x398F90, 0x8022ece4, "三岛秘密基地"),
    (3, 0x398F90, 0x8022ecf4, "海豹突击训练基地"),
    (3, 0x398F90, 0x8022ed04, "核反应堆大厅"),
]


def apply_i4_list(buf: bytearray, items: list, font_path: str):
    for rel, w, h, tw, th, zh in items:
        packed = render_text_box_i4(zh, w, h, tw, th, font_path, align="left")
        assert len(packed) == (w * h) // 2
        buf[rel : rel + len(packed)] = packed
