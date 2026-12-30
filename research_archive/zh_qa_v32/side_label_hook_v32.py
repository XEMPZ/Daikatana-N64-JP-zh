"""v3.2 Candidate side-label hook for Daikatana (JP) N64.

Fixes THREE real bugs found during live 3D gameplay QA of v3.1:
1. [CRITICAL] Low-res 320x240 Game mode (Pause Menu, in-game Option sub-pages, Retry/Exit dialogs,
   pickup banners, SystemError, mGame) rendered GARBLED/SLICED Chinese glyphs because sp_8x8
   (0x801B4A04) uses bmsiz=1 (8bpp) + bmheight=8, whereas ROM_BANK_12 is 4bpp I4 (12x12 inside
   16px stride). Fix: temporarily switch to sp_16x16 (0x801B4A48, bmsiz=0, bmheight=16, bank16
   native 16x16 MS Gothic EBLC + ZhengGeDianHei-16) and sync rsp_dl_next (0x801B4A40 <-> 0x801B4A84)
   while drawing the Chinese side-label, restoring flag & rsp_dl_next immediately afterward!
   Also cleanly aligns the 4 Pause Menu labels right outside the 320x240 red bars (x=212).
2. [BUG] Ep4M6 (EPISODE 4, MISSION 6, ep=3, ms=5, idx=17) clamped to idx=0 and wrongly displayed
   "第1關 沼澤" under "MISSION 6"! Fix: extend STAGE_NAMES_TRAD to 18 entries (idx 17 =
   "第6關 核反應堆大廳") and change sltiu bound from 17 -> 18.
3. [MISSING] Add side-labels for Game pickup/skill banners ("YOU GET THE", "MAX ") and
   SystemError line 2 ("FOR USE ON THIS SYSTEM.").

NOTE: Kept completely independent in zh_qa_v32/ — never overwrites v3.1 or release repo!
"""
import struct
import sys
from capstone import Cs, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_BIG_ENDIAN

sys.path.insert(0, r"X:\N64_PROJECT\zh_build_v3")
from mips_hook_v3 import MipsAsm, _split_addr, REG

TABLE_VA = 0x80184000
TABLE_MAX = 0x0B00  # 2,816 B
CODE_VA = 0x80184B00
CODE_MAX = 0x0500   # 1,280 B (full 0x80184B00..0x80184FFF region)
CODE_MAX_SAFE = CODE_MAX
ROM_SL_OFF = 0x00FE0000
ROM_SL_UNCACHED = 0xB0FE0000

INIT_VA_1 = 0x801AD448
INIT_MAX_1 = 0x801AD4A8 - INIT_VA_1  # 96 B
INIT_VA_2 = 0x801AD4B0
INIT_MAX_2 = 0x801AD4EC - INIT_VA_2  # 60 B

SUB_ACC18_VA = 0x801ACC18
OS_WB_DCACHE = 0x8018BB80
OS_INV_ICACHE = 0x8018BC30

MODE_RIGHT = 0
MODE_BAR_RIGHT = 1
MODE_BELOW = 2
MODE_BAR_SHORT = 3

# Keep exact v3.1 labels + add missing Game/SystemError labels!
SIDE_LABELS: list[tuple[str, int, int, int, int, str]] = [
    # --- MainSelect Main Menu (224px button bar, x=208..432, y=58..246) ---
    ("SINGLE PLAY", 0, MODE_BAR_RIGHT, 0, 0, "單人"),
    ("MULTI PLAY",  0, MODE_BAR_RIGHT, 0, 0, "多人"),
    ("OPTION",      0, MODE_BAR_RIGHT, 0, 0, "設定"),
    ("LOAD GAME",   0, MODE_BAR_RIGHT, 0, 0, "讀檔"),
    ("SAVE GAME",   0, MODE_BAR_RIGHT, 0, 0, "存檔"),

    # --- Multi Play ---
    ("FOR 2 PLAYERS", 0, MODE_RIGHT, 4, 0, "雙人"),
    ("FOR 3 PLAYERS", 0, MODE_RIGHT, 4, 0, "三人"),
    ("FOR 4 PLAYERS", 0, MODE_RIGHT, 4, 0, "四人"),
    ("DEATHMATCH",    0, MODE_BAR_SHORT, 0, 0, "死鬥"),
    ("JEWEL QUEST",   0, MODE_BAR_SHORT, 0, 0, "寶石"),
    ("PLAYER-",       7, MODE_BELOW, 0, 2, "玩家獲勝"),
    ("PLAYER No.",   10, MODE_BELOW, 0, 0, "玩家暫停遊戲"),
    ("PLAYER ",       7, MODE_RIGHT, 4, 0, "玩家"),

    # --- Characters ---
    ("HIRO MIYAMOTO",    0, MODE_RIGHT, 4, 0, "宮本宏"),
    ("SUPERFLY JOHNSON", 0, MODE_RIGHT, 4, 0, "蘇帕弗萊"),
    ("MIKIKO EBIHARA",   0, MODE_RIGHT, 4, 0, "美紀子"),
    ("KAGE MISHIMA",     0, MODE_RIGHT, 4, 0, "三島影"),
    ("HIRO",             0, MODE_RIGHT, 4, 0, "宏"),
    ("SUPERFLY",         0, MODE_RIGHT, 4, 0, "蘇帕"),
    ("MIKIKO",           0, MODE_RIGHT, 4, 0, "美紀"),
    ("KAGE",             0, MODE_RIGHT, 4, 0, "影"),

    # --- Stats ---
    ("VITALITY",  8, MODE_RIGHT, 0, 0, "體力"),
    ("  ATTACK",  8, MODE_RIGHT, 0, 0, "攻擊"),
    ("ATTACK",    6, MODE_RIGHT, 0, 0, "攻擊"),
    ("   SPEED",  8, MODE_RIGHT, 0, 0, "速度"),
    ("SPEED",     5, MODE_RIGHT, 0, 0, "速度"),
    ("    ACRO",  8, MODE_RIGHT, 0, 0, "跳躍"),
    ("ACRO",      4, MODE_RIGHT, 0, 0, "跳躍"),
    ("   POWER",  8, MODE_RIGHT, 0, 0, "力量"),
    ("POWER",     5, MODE_RIGHT, 0, 0, "力量"),

    # --- Option Screen ---
    ("SOUND TYPE",            0, MODE_RIGHT, 0, 0, "聲音"),
    ("BGM VOLUME",            0, MODE_RIGHT, 0, 0, "音樂"),
    ("SE VOLUME",             0, MODE_RIGHT, 0, 0, "音效"),
    ("3D STICK SENSITIVITY",  0, MODE_RIGHT, 0, 0, "靈敏度"),
    ("3D STICK TYPE",         0, MODE_RIGHT, 0, 0, "搖桿"),
    ("BUTTON CONFIG",         0, MODE_BAR_RIGHT, 0, 0, "按鍵"),
    ("AUTO WEAPON MODE",      0, MODE_RIGHT, 0, 0, "自動切槍"),
    ("CURSOR TYPE",           0, MODE_RIGHT, 0, 0, "準星"),
    ("STATUS BAR VISIBILITY", 0, MODE_RIGHT, -4, 0, "狀態"),
    ("VIDEO TYPE",            0, MODE_RIGHT, 0, 0, "畫質"),
    ("BRIGHTNESS",            0, MODE_RIGHT, 0, 0, "亮度"),

    # --- Option Values ---
    ("STEREO",       0, MODE_RIGHT, 0, 0, "立體"),
    ("MONO",         0, MODE_RIGHT, 0, 0, "單聲"),
    ("REVERSE FREE", 0, MODE_RIGHT, 38, 0, "反自由"),
    ("REVERSE FIXED",0, MODE_RIGHT, 32, 0, "反固定"),
    ("NORMAL FREE",  0, MODE_RIGHT, 44, 0, "正自由"),
    ("NORMAL FIXED", 0, MODE_RIGHT, 38, 0, "正固定"),
    ("SLOW",         0, MODE_RIGHT, 0, 0, "慢"),
    ("FAST",         0, MODE_RIGHT, 0, 0, "快"),
    ("NONE",         0, MODE_RIGHT, -2, 0, "無"),
    ("TYPE-",        5, MODE_RIGHT, -4, 0, "式"),
    ("NORMAL",       0, MODE_RIGHT, 0, 0, "標準"),
    ("HIGH",         0, MODE_RIGHT, 0, 0, "高"),
    ("DARK",         0, MODE_RIGHT, 0, 0, "暗"),
    ("BRIGHT",       0, MODE_RIGHT, 0, 0, "亮"),
    ("MIN",          0, MODE_BELOW, 16, 0, "小"),
    ("MAX",          0, MODE_RIGHT, 0, 0, "大"),
    ("ON",           0, MODE_RIGHT, 0, 0, "開"),
    ("OFF",          0, MODE_RIGHT, 0, 0, "關"),

    # --- Button Config ---
    ("RESET TO DEFAULT", 0, MODE_RIGHT, 0, 0, "預設"),
    ("JUMP",             0, MODE_BELOW, 16, 0, "跳躍"),
    ("WEAPON SELECT",    0, MODE_BELOW, 88, 0, "換槍"),
    ("ACTION",           0, MODE_BELOW, 32, 0, "互動"),
    ("FIRE WEAPON",      0, MODE_BELOW, 72, 0, "開火"),

    # --- Dialogs / Pause / Continue ---
    ("CONTINUE?",  0, MODE_RIGHT, 0, 0, "繼續"),
    ("YES",        0, MODE_RIGHT, 0, 0, "是"),
    ("NO",         0, MODE_RIGHT, 0, 0, "否"),
    ("RETURN",     0, MODE_RIGHT, 0, 0, "返回"),
    ("GAME EXIT",  0, MODE_RIGHT, 0, 0, "退出"),
    ("RETRY",      0, MODE_RIGHT, 0, 0, "重試"),
    ("WARNING!",   0, MODE_RIGHT, 0, 0, "警告"),
    ("WARNING",    0, MODE_RIGHT, 0, 0, "警告"),
    ("OK",         0, MODE_RIGHT, 0, 0, "好"),
    ("CANCEL",     0, MODE_RIGHT, 0, 0, "取消"),
    ("New",        0, MODE_RIGHT, 0, 0, "新"),
    ("Empty",      0, MODE_RIGHT, 0, 0, "空"),

    # --- StageName ---
    ("EPISODE ",   8, MODE_RIGHT, 0, 0, "章"),
    ("MISSION ", 255, MODE_BELOW, 0, 2, ""),  # special: word_801ED314/12 -> 18 stage names!

    # --- ContPak Stage Names ---
    ("MARSH",                    0, MODE_RIGHT, 0, 0, "沼澤"),
    ("SOLITARY",                 0, MODE_RIGHT, 0, 0, "牢房"),
    ("ICE LAB",                  0, MODE_RIGHT, 0, 0, "冰窟"),
    ("VAULT",                    0, MODE_RIGHT, 0, 0, "金庫"),
    ("LEMNOS ISLE",              0, MODE_RIGHT, 0, 0, "利姆諾斯"),
    ("CATACOMBS",                0, MODE_RIGHT, 0, 0, "墓穴"),
    ("ACROPOLIS",                0, MODE_RIGHT, 0, 0, "衛城"),
    ("PARTHENON",                0, MODE_RIGHT, 0, 0, "神廟"),
    ("PLAGUE VILLAGE",           0, MODE_RIGHT, 0, 0, "瘟疫村"),
    ("WYNDRAX'S TOWER",          0, MODE_RIGHT, 0, 0, "溫德拉塔"),
    ("NAHARRE'S TOWER",          0, MODE_RIGHT, 0, 0, "納哈雷塔"),
    ("KING GHARROTH'S CASTLE",   0, MODE_RIGHT, 0, 0, "加羅斯城"),
    ("ALCATRAZ",                 0, MODE_RIGHT, 0, 0, "惡魔島"),
    ("MISHIMA RESEARCH CENTER",  0, MODE_RIGHT, 0, 0, "研究中心"),
    ("MISHIMA HIDEOUT",          0, MODE_RIGHT, 0, 0, "祕密基地"),
    ("NAVY SEAL TRAINING COMPLEX", 0, MODE_RIGHT, 0, 0, "訓練基地"),
    ("NUCLEAR REACTOR CHAMBER",  0, MODE_RIGHT, 0, 0, "反應堆"),

    # --- Game Pickups / SystemError (extended in v3.2!) ---
    ("YOU GET HP RECOVERY!",       0, MODE_BELOW, 0, 0, "生命回復"),
    ("YOU GET THE ARMOR!",         0, MODE_BELOW, 0, 0, "獲得護甲"),
    ("YOU GET THE SKILL POWERUP.", 0, MODE_BELOW, 0, 0, "技能強化"),
    ("YOU GET THE",                0, MODE_RIGHT, 2, 0, "獲得"),
    ("MAX ",                       4, MODE_BELOW, 0, 0, "技能已滿"),
    ("THIS GAME IS NOT DESIGNED",  0, MODE_BELOW, 0, 0, "不適用本主機"),
    ("FOR USE ON THIS SYSTEM.",    0, MODE_BELOW, 0, 0, "僅限對應主機"),
]

# ALL 18 Traditional Chinese (Kyujitai) stage names indexed by (ep * 4 + mission), 0..17!
STAGE_NAMES_TRAD: list[str] = [
    "第1關 沼澤",
    "第2關 牢房",
    "第3關 冰窟",
    "第4關 金庫",
    "第1關 利姆諾斯島",
    "第2關 地下墓穴",
    "第3關 雅典衛城",
    "第4關 帕特農神廟",
    "第1關 瘟疫村",
    "第2關 溫德拉之塔",
    "第3關 納哈雷之塔",
    "第4關 加羅斯王城堡",
    "第1關 惡魔島",
    "第2關 三島研究中心",
    "第3關 三島祕密基地",
    "第4關 海豹突擊訓練基地",
    "第5關 核反應堆大廳",
    "第6關 核反應堆大廳",
]
assert len(STAGE_NAMES_TRAD) == 18


def collect_side_label_chars() -> list[str]:
    chars = []
    for _, _, _, _, _, zh in SIDE_LABELS:
        chars.extend(ch for ch in zh if ord(ch) >= 0x80)
    for nm in STAGE_NAMES_TRAD:
        chars.extend(ch for ch in nm if ord(ch) >= 0x80)
    return chars


def _enc_zh(s: str, ui_cmap: dict[str, bytes]) -> bytes:
    out = bytearray()
    for ch in s:
        if ord(ch) < 0x80:
            out.append(ord(ch))
        else:
            out.extend(ui_cmap[ch])
    out.append(0)
    return bytes(out)


def build_table(ui_cmap: dict[str, bytes]) -> bytes:
    hdr_sz = 4
    entries_sz = len(SIDE_LABELS) * 8
    stages_off = hdr_sz + entries_sz
    pool_off = stages_off + len(STAGE_NAMES_TRAD) * 2

    pool = bytearray()
    str_cache: dict[bytes, int] = {}

    def put(b: bytes) -> int:
        if b in str_cache:
            return str_cache[b]
        off = pool_off + len(pool)
        pool.extend(b)
        str_cache[b] = off
        return off

    stage_offs = [put(_enc_zh(nm, ui_cmap)) for nm in STAGE_NAMES_TRAD]

    buf = bytearray()
    buf.extend(struct.pack(">HH", len(SIDE_LABELS), stages_off))
    for pat, mlen, mode, dx, dy, zh in SIDE_LABELS:
        en_b = pat.encode("ascii") + b"\x00"
        en_off = put(en_b)
        zh_off = put(_enc_zh(zh, ui_cmap)) if zh else 0
        buf.extend(struct.pack(">BBbbHH", mlen, mode, dx, dy, en_off, zh_off))
    for so in stage_offs:
        buf.extend(struct.pack(">H", so))
    buf.extend(pool)
    assert len(buf) <= TABLE_MAX, f"Side-label table overflow: {len(buf)} > {TABLE_MAX}"
    return bytes(buf)


def assemble_side_hook() -> bytes:
    """v3.2 compact & fixed hook (fits strictly under CODE_MAX_SAFE = 0x410 so QA input hook @ 0x80184F10 never collides!)."""
    a = MipsAsm(CODE_VA)

    a.addiu("$sp", "$sp", -0x40)
    a.sw("$ra", 0x3C, "$sp")
    a.sw("$s0", 0x38, "$sp")
    a.sw("$s1", 0x34, "$sp")
    a.sw("$s2", 0x30, "$sp")
    a.sw("$s3", 0x2C, "$sp")
    a.sw("$s4", 0x28, "$sp")
    a.sw("$s5", 0x24, "$sp")
    a.sw("$s6", 0x20, "$sp")
    a.sw("$s7", 0x1C, "$sp")

    a.move("$s0", "$a0")

    # Save globals 0x801C6A48..0x801C6A67
    hi_g, lo_g = _split_addr(0x801C6A48)
    a.lui("$t0", hi_g)
    a.addiu("$t0", "$t0", lo_g)
    a.lw("$t1", 0x00, "$t0")
    a.sw("$t1", 0x18, "$sp")
    a.lw("$t1", 0x04, "$t0")
    a.sw("$t1", 0x14, "$sp")
    a.lw("$s4", 0x10, "$t0")      # orig_x
    a.lw("$s5", 0x14, "$t0")      # orig_y
    a.lw("$s6", 0x18, "$t0")      # orig_sx
    a.lw("$s7", 0x1C, "$t0")      # orig_sy

    # Call original sub_801ACC18($s0) FIRST
    a.fixups.append((len(a.words), "jal", "orig_acc18"))
    a.emit(0)
    a.nop()
    a.sw("$v0", 0x10, "$sp")

    # Skip if orig_str == NULL or *orig_str == 0 or >= 0x80
    a.beqz("$s0", "ret_only")
    a.nop()
    a.lbu("$t0", 0, "$s0")
    a.beqz("$t0", "ret_only")
    a.sltiu("$at", "$t0", 0x80)
    a.beqz("$at", "ret_only")
    a.nop()

    # strlen($s0) capped at 64 -> $s1
    a.move("$s1", "$zero")
    a.move("$t1", "$s0")
    a.label("len_loop")
    a.lbu("$t0", 0, "$t1")
    a.beqz("$t0", "len_done")
    a.sltiu("$at", "$s1", 64)
    a.beqz("$at", "len_done")
    a.addiu("$t1", "$t1", 1)
    a.b("len_loop")
    a.addiu("$s1", "$s1", 1)
    a.label("len_done")

    # Search lookup table at TABLE_VA (0x80184000)
    a.lui("$t8", 0x8018)
    a.ori("$t8", "$t8", 0x4000)
    a.lhu("$t9", 0, "$t8")
    a.addiu("$s2", "$t8", 4)

    a.label("entry_loop")
    a.beqz("$t9", "ret_only")
    a.lbu("$t0", 0, "$s2")
    a.lhu("$t1", 4, "$s2")
    a.addu("$t1", "$t8", "$t1")
    a.move("$t2", "$s0")

    a.addiu("$t3", "$zero", 255)
    a.beq("$t0", "$t3", "cmp_mission")
    a.move("$t4", "$t0")
    a.beqz("$t0", "cmp_exact")
    a.nop()

    a.label("cmp_prefix")
    a.lbu("$t5", 0, "$t1")
    a.lbu("$t6", 0, "$t2")
    a.bne("$t5", "$t6", "next_entry")
    a.addiu("$t4", "$t4", -1)
    a.addiu("$t1", "$t1", 1)
    a.bnez("$t4", "cmp_prefix")
    a.addiu("$t2", "$t2", 1)
    a.b("matched")
    a.nop()

    a.label("cmp_mission")
    a.addiu("$t4", "$zero", 8)
    a.label("cmp_mis_loop")
    a.lbu("$t5", 0, "$t1")
    a.lbu("$t6", 0, "$t2")
    a.bne("$t5", "$t6", "next_entry")
    a.addiu("$t4", "$t4", -1)
    a.addiu("$t1", "$t1", 1)
    a.bnez("$t4", "cmp_mis_loop")
    a.addiu("$t2", "$t2", 1)
    # Compute stage idx = (ep<<2) + ms clamped 0..17 (FIX Ep4M6!)
    hi_e, lo_e = _split_addr(0x801ED314)
    a.lui("$t3", hi_e)
    a.lhu("$t4", lo_e, "$t3")
    lhu_m = _split_addr(0x801ED312)[1]
    a.lhu("$t5", lhu_m, "$t3")    # same 0x801F hi!
    a.sll("$t4", "$t4", 2)
    a.addu("$t4", "$t4", "$t5")
    a.sltiu("$at", "$t4", 18)     # FIX: 18 missions (Ep1M1..Ep4M6)!
    a.bnez("$at", "stg_ok")
    a.nop()
    a.move("$t4", "$zero")
    a.label("stg_ok")
    a.lhu("$t5", 2, "$t8")
    a.addu("$t5", "$t8", "$t5")
    a.sll("$t4", "$t4", 1)
    a.addu("$t5", "$t5", "$t4")
    a.lhu("$t6", 0, "$t5")
    a.b("have_zh")
    a.addu("$t7", "$t8", "$t6")

    a.label("cmp_exact")
    a.lbu("$t5", 0, "$t1")
    a.lbu("$t6", 0, "$t2")
    a.bne("$t5", "$t6", "next_entry")
    a.nop()
    a.beqz("$t5", "matched")
    a.addiu("$t1", "$t1", 1)
    a.b("cmp_exact")
    a.addiu("$t2", "$t2", 1)

    a.label("next_entry")
    a.addiu("$t9", "$t9", -1)
    a.b("entry_loop")
    a.addiu("$s2", "$s2", 8)

    a.label("matched")
    a.lhu("$t6", 6, "$s2")
    a.beqz("$t6", "ret_only")
    a.addu("$t7", "$t8", "$t6")

    a.label("have_zh")
    a.sw("$t7", 0x0C, "$sp")

    # is_hires ($s3) = (*(u32*)0x801D8534 & 0x40000000) != 0
    hi_d, lo_d = _split_addr(0x801D8534)
    a.lui("$t0", hi_d)
    a.lw("$t1", lo_d, "$t0")
    a.lui("$t2", 0x4000)
    a.and_("$t1", "$t1", "$t2")
    a.sltu("$s3", "$zero", "$t1")

    a.lbu("$t0", 1, "$s2")   # mode
    a.lb("$t1", 2, "$s2")    # dx
    a.lb("$t2", 3, "$s2")    # dy

    # $f10 = orig_sx, $f12 = orig_sy
    a.emit((0x11 << 26) | (4 << 21) | (REG["$s6"] << 16) | (10 << 11))
    a.emit((0x11 << 26) | (4 << 21) | (REG["$s7"] << 16) | (12 << 11))

    # label_scale ($t4): 1.0 (0x3F800000) in hires 640x480; 0.5 (0x3F000000 -> exact 8x8 2:1!) in lowres 320x240!
    a.bnez("$s3", "sc_hires")
    a.lui("$t4", 0x3F80)
    a.lui("$t4", 0x3F00)     # 8x8 exact 2:1 downsample -> zero vertical overlap on 9px-pitch Game OPTION rows!
    a.emit((0x00 << 26) | (REG["$t1"] << 16) | (REG["$t1"] << 11) | (1 << 6) | 0x03)  # sra $t1, $t1, 1 (halve dx in lowres!)
    a.label("sc_hires")

    # en_w = trunc(float(en_len * (16 if hires else 8)) * orig_sx)
    a.bnez("$s3", "ew_16")
    a.sll("$t6", "$s1", 3)
    a.b("ew_mul")
    a.nop()
    a.label("ew_16")
    a.sll("$t6", "$s1", 4)
    a.label("ew_mul")
    a.emit((0x11 << 26) | (4 << 21) | (REG["$t6"] << 16) | (4 << 11))
    a.emit((0x11 << 26) | (20 << 21) | (0 << 16) | (4 << 11) | (4 << 6) | 0x20)
    a.emit((0x11 << 26) | (16 << 21) | (10 << 16) | (4 << 11) | (4 << 6) | 0x02)
    a.emit((0x11 << 26) | (16 << 21) | (0 << 16) | (4 << 11) | (4 << 6) | 0x0D)
    a.emit((0x11 << 26) | (0 << 21) | (REG["$t6"] << 16) | (4 << 11))

    # Position selection
    a.addiu("$t3", "$zero", 2)
    a.beq("$t0", "$t3", "pos_below")
    a.addiu("$t3", "$zero", 3)
    a.beq("$t0", "$t3", "chk_bar_short")
    a.addiu("$t3", "$zero", 1)
    a.bne("$t0", "$t3", "chk_lowres_pause")
    a.nop()
    # MODE_BAR_RIGHT: check hires main bars OR lowres pause bar!
    a.beqz("$s3", "chk_lowres_pause")
    a.addiu("$t3", "$s5", -58)
    a.sltiu("$at", "$t3", 189)
    a.beqz("$at", "pos_right")
    a.addiu("$t3", "$s4", -180)
    a.sltiu("$at", "$t3", 161)
    a.beqz("$at", "pos_right")
    a.nop()
    a.b("do_bar_x")
    a.addiu("$t3", "$zero", 440)

    a.label("chk_lowres_pause")
    # In 320x240 Game Pause Menu, red bars span x=112..207, y=34..86 -> align right outside at x=212!
    a.bnez("$s3", "pos_right")
    a.addiu("$t3", "$s5", -34)
    a.sltiu("$at", "$t3", 53)
    a.beqz("$at", "pos_right")
    a.addiu("$t3", "$s4", -112)
    a.sltiu("$at", "$t3", 54)     # 112..165
    a.beqz("$at", "pos_right")
    a.nop()
    a.addiu("$t8", "$zero", 212)
    a.b("pos_done")
    a.move("$t9", "$s5")

    a.label("chk_bar_short")
    a.beqz("$s3", "pos_right")
    a.addiu("$t3", "$s5", -116)
    a.sltiu("$at", "$t3", 12)
    a.bnez("$at", "do_bar_x_hdr")
    a.addiu("$t3", "$s5", -276)
    a.sltiu("$at", "$t3", 41)
    a.beqz("$at", "pos_right")
    a.addiu("$t3", "$s4", -200)
    a.sltiu("$at", "$t3", 61)
    a.beqz("$at", "pos_right")
    a.nop()
    a.b("do_bar_x")
    a.addiu("$t3", "$zero", 424)

    a.label("do_bar_x_hdr")
    a.addiu("$t3", "$zero", 440)

    a.label("do_bar_x")
    a.emit((0x11 << 26) | (4 << 21) | (REG["$t3"] << 16) | (4 << 11))
    a.emit((0x11 << 26) | (20 << 21) | (0 << 16) | (4 << 11) | (4 << 6) | 0x20)
    a.emit((0x11 << 26) | (16 << 21) | (10 << 16) | (4 << 11) | (4 << 6) | 0x02)
    a.emit((0x11 << 26) | (16 << 21) | (0 << 16) | (4 << 11) | (4 << 6) | 0x0D)
    a.emit((0x11 << 26) | (0 << 21) | (REG["$t8"] << 16) | (4 << 11))
    a.addu("$t8", "$t8", "$t1")
    a.b("pos_done")
    a.addu("$t9", "$s5", "$t2")

    a.label("pos_below")
    a.addu("$t8", "$s4", "$t1")
    a.bnez("$s3", "below_16")
    a.addiu("$t9", "$s5", 10)
    a.b("pos_done")
    a.addu("$t9", "$t9", "$t2")
    a.label("below_16")
    a.addiu("$t9", "$s5", 18)
    a.b("pos_done")
    a.addu("$t9", "$t9", "$t2")

    a.label("pos_right")
    a.addu("$t8", "$s4", "$t6")
    a.bnez("$s3", "right_16")
    a.addiu("$t8", "$t8", 4)
    a.addu("$t8", "$t8", "$t1")
    a.b("pos_done")
    a.addu("$t9", "$s5", "$t2")
    a.label("right_16")
    a.addiu("$t8", "$t8", 8)
    a.addu("$t8", "$t8", "$t1")
    a.addu("$t9", "$s5", "$t2")

    a.label("pos_done")
    a.lui("$t0", hi_g)
    a.addiu("$t0", "$t0", lo_g)
    a.sw("$t8", 0x10, "$t0")
    a.sw("$t9", 0x14, "$t0")
    a.sw("$t4", 0x18, "$t0")
    a.sw("$t4", 0x1C, "$t0")

    # Warm gold tint (preserve shadows & alpha)
    a.lbu("$t1", 0x00, "$t0")
    a.lbu("$t2", 0x01, "$t0")
    a.lbu("$t3", 0x02, "$t0")
    a.sltiu("$at", "$t1", 181)
    a.bnez("$at", "tint_dim")
    a.sltiu("$at", "$t2", 181)
    a.bnez("$at", "tint_orig")
    a.sltiu("$at", "$t3", 181)
    a.bnez("$at", "tint_orig")
    a.addiu("$t1", "$zero", 240)
    a.addiu("$t2", "$zero", 200)
    a.b("tint_store")
    a.addiu("$t3", "$zero", 110)

    a.label("tint_dim")
    a.addiu("$t5", "$zero", 140)
    a.bne("$t1", "$t5", "tint_orig")
    a.addiu("$t5", "$zero", 114)
    a.bne("$t2", "$t5", "tint_orig")
    a.addiu("$t1", "$zero", 160)
    a.addiu("$t2", "$zero", 130)
    a.addiu("$t3", "$zero", 82)

    a.label("tint_store")
    a.emit(a._i(0x28, "$t0", "$t1", 0))
    a.emit(a._i(0x28, "$t0", "$t2", 1))
    a.emit(a._i(0x28, "$t0", "$t3", 2))
    a.label("tint_orig")

    # Compute zh_cols
    a.lw("$a0", 0x0C, "$sp")
    a.move("$t1", "$a0")
    a.move("$t2", "$zero")
    a.label("zlen_loop")
    a.lbu("$t3", 0, "$t1")
    a.beqz("$t3", "zlen_done")
    a.sltiu("$at", "$t3", 0x81)
    a.bnez("$at", "zlen_1")
    a.addiu("$t2", "$t2", 1)
    a.addiu("$t1", "$t1", 1)
    a.label("zlen_1")
    a.b("zlen_loop")
    a.addiu("$t1", "$t1", 1)
    a.label("zlen_done")
    a.sh("$t2", 0x04, "$t0")
    a.addiu("$t3", "$zero", 1)
    a.sh("$t3", 0x06, "$t0")

    # CRITICAL v3.2 FIX: If lowres (is_hires == 0), switch to sp_16x16 (bmsiz=0, 16x16 bank16)!
    # 1) Copy sp_8x8->rsp_dl_next (0x801B4A40) -> sp_16x16->rsp_dl_next (0x801B4A84)
    # 2) Temporarily set bit 0x40000000 in *(u32*)0x801D8534
    a.bnez("$s3", "do_draw_zh")
    a.nop()
    a.lui("$t5", 0x801B)
    a.lw("$t6", 0x4A40, "$t5")
    a.sw("$t6", 0x4A84, "$t5")
    a.lui("$t5", hi_d)
    a.lw("$t6", lo_d, "$t5")
    a.lui("$t7", 0x4000)
    a.or_("$t6", "$t6", "$t7")
    a.sw("$t6", lo_d, "$t5")

    a.label("do_draw_zh")
    a.fixups.append((len(a.words), "jal", "orig_acc18"))
    a.emit(0)
    a.nop()
    a.sw("$v0", 0x10, "$sp")

    # Restore lowres flag & sp_8x8->rsp_dl_next if we switched!
    a.bnez("$s3", "restore_g")
    a.nop()
    a.lui("$t5", 0x801B)
    a.lw("$t6", 0x4A84, "$t5")
    a.sw("$t6", 0x4A40, "$t5")
    a.lui("$t5", hi_d)
    a.lw("$t6", lo_d, "$t5")
    a.lui("$t7", 0xBFFF)
    a.ori("$t7", "$t7", 0xFFFF)
    a.and_("$t6", "$t6", "$t7")
    a.sw("$t6", lo_d, "$t5")

    a.label("restore_g")
    a.lui("$t0", hi_g)
    a.addiu("$t0", "$t0", lo_g)
    a.lw("$t1", 0x18, "$sp")
    a.sw("$t1", 0x00, "$t0")
    a.lw("$t1", 0x14, "$sp")
    a.sw("$t1", 0x04, "$t0")
    a.sw("$s4", 0x10, "$t0")
    a.sw("$s5", 0x14, "$t0")
    a.sw("$s6", 0x18, "$t0")
    a.sw("$s7", 0x1C, "$t0")

    a.label("ret_only")
    a.lw("$v0", 0x10, "$sp")
    a.lw("$s7", 0x1C, "$sp")
    a.lw("$s6", 0x20, "$sp")
    a.lw("$s5", 0x24, "$sp")
    a.lw("$s4", 0x28, "$sp")
    a.lw("$s3", 0x2C, "$sp")
    a.lw("$s2", 0x30, "$sp")
    a.lw("$s1", 0x34, "$sp")
    a.lw("$s0", 0x38, "$sp")
    a.lw("$ra", 0x3C, "$sp")
    a.jr("$ra")
    a.addiu("$sp", "$sp", 0x40)

    a.label("orig_acc18")
    a.addiu("$sp", "$sp", -0x20)
    a.sw("$ra", 0x1C, "$sp")
    a.emit(0x08000000 | (((SUB_ACC18_VA + 8) >> 2) & 0x03FFFFFF))
    a.nop()

    resolved = []
    for idx, kind, lbl in a.fixups:
        if kind == "jal":
            tgt = a.labels[lbl]
            a.words[idx] = 0x0C000000 | ((tgt >> 2) & 0x03FFFFFF)
        else:
            resolved.append((idx, kind, lbl))
    a.fixups = resolved
    code = a.finalize()
    assert len(code) <= CODE_MAX_SAFE, f"Side-label code too large for QA tail safety: {len(code)} > {CODE_MAX_SAFE}"
    return code


def assemble_init_stubs(first_code_word: int) -> tuple[bytes, bytes, bytes]:
    sys.path.insert(0, r"X:\N64_PROJECT\zh_build_v3")
    import side_label_hook as old_slh
    return old_slh.assemble_init_stubs(first_code_word)


if __name__ == "__main__":
    code = assemble_side_hook()
    fw = struct.unpack_from(">I", code, 0)[0]
    s1, s2, ej = assemble_init_stubs(fw)
    chars = list(dict.fromkeys(collect_side_label_chars()))
    dmap = {ch: bytes((0x81, 0x40 + (i % 64))) for i, ch in enumerate(chars)}
    tbl = build_table(dmap)
    md = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_BIG_ENDIAN)
    assert len(list(md.disasm(code, CODE_VA))) == len(code) // 4
    print(f"v3.2 side_hook code: {len(code)} / {CODE_MAX_SAFE} B (safe, leaves 0x80184F10..FFF free!)")
    print(f"v3.2 side_table    : {len(tbl)} / {TABLE_MAX} B ({len(SIDE_LABELS)} patterns, {len(STAGE_NAMES_TRAD)} stages, {len(chars)} unique ZH chars)")
    print("V3.2 SIDE LABEL HOOK DISASM PASSED")
