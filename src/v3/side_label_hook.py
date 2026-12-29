"""English-preserving small-Traditional-Chinese side-label hook for Daikatana (JP) N64 v3.0.

Architecture:
- Reduces UI glyph cache from 96 -> 64 slots (0x80182000..0x80183FFF), reserving
  0x80184000..0x80184FFF (4 KB) exclusively for:
    * 0x80184000..0x80184AFF (2,816 B): lookup table + 17 stage names + encoded ZH strings
    * 0x80184B00..0x80184FFF (1,280 B): side-label wrapper code
- Stored in ROM at 0x00FE0000..0x00FE1000 (uncached 0xB0FE0000).
- Lazy-init stub at 0x801AD448 (+ tail at 0x801AD4B0) copies 4 KB to RDRAM once on first
  sub_801ACC18 call, flushes DCache (0x8018BB80) & invalidates ICache (0x8018BC30), then jumps
  into 0x80184B00.
- Original English strings and 0x2FB590 / 0x2FAEE0 metallic fonts remain 100% untouched!
"""
import struct
from capstone import Cs, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_BIG_ENDIAN
from mips_hook_v3 import MipsAsm, _split_addr, REG

TABLE_VA = 0x80184000
TABLE_MAX = 0x0B00  # 2,816 B
CODE_VA = 0x80184B00
CODE_MAX = 0x0500   # 1,280 B
ROM_SL_OFF = 0x00FE0000
ROM_SL_UNCACHED = 0xB0FE0000

INIT_VA_1 = 0x801AD448
INIT_MAX_1 = 0x801AD4A8 - INIT_VA_1  # 96 B
INIT_VA_2 = 0x801AD4B0
INIT_MAX_2 = 0x801AD4EC - INIT_VA_2  # 60 B

SUB_ACC18_VA = 0x801ACC18
OS_WB_DCACHE = 0x8018BB80
OS_INV_ICACHE = 0x8018BC30

# Mode constants:
#   0 = right of English text
#   1 = MainSelect 224px button bar right edge (x = 440*sx) when y=58..246 & x=180..340, else mode 0
#   2 = below English text
#   3 = MultiPlay 192px short bar right edge (x = 424*sx) when y=276..316 & x=200..260, else mode 0
MODE_RIGHT = 0
MODE_BAR_RIGHT = 1
MODE_BELOW = 2
MODE_BAR_SHORT = 3

# (en_pattern, match_len (0=exact, >0=prefix, 255=MISSION stage lookup), mode, dx, dy, zh_trad)
SIDE_LABELS: list[tuple[str, int, int, int, int, str]] = [
    # --- MainSelect Main Menu (224px button bar, x=208..432, y=62/120/142/167/192/217/242) ---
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

    # --- Stats (prefix handles both MainSelect "VITALITY %d" & ContPak "VITALITY:%d" & Game_skill) ---
    ("VITALITY",  8, MODE_RIGHT, 0, 0, "體力"),
    ("  ATTACK",  8, MODE_RIGHT, 0, 0, "攻擊"),
    ("ATTACK",    6, MODE_RIGHT, 0, 0, "攻擊"),
    ("   SPEED",  8, MODE_RIGHT, 0, 0, "速度"),
    ("SPEED",     5, MODE_RIGHT, 0, 0, "速度"),
    ("    ACRO",  8, MODE_RIGHT, 0, 0, "跳躍"),
    ("ACRO",      4, MODE_RIGHT, 0, 0, "跳躍"),
    ("   POWER",  8, MODE_RIGHT, 0, 0, "力量"),
    ("POWER",     5, MODE_RIGHT, 0, 0, "力量"),

    # --- Option Screen (11 rows, y=130..290, 16px step) ---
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

    # --- Button Config (left side labels centered neatly below each English button word) ---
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

    # --- StageName (keeps ALL 17 beveled English logos untouched!) ---
    ("EPISODE ",   8, MODE_RIGHT, 0, 0, "章"),
    ("MISSION ", 255, MODE_BELOW, 0, 2, ""),  # special: word_801ED314/12 -> 17 stage names!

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

    # --- Game Pickups / SystemError ---
    ("YOU GET HP RECOVERY!",       0, MODE_BELOW, 0, 0, "生命回復"),
    ("YOU GET THE ARMOR!",         0, MODE_BELOW, 0, 0, "獲得護甲"),
    ("YOU GET THE SKILL POWERUP.", 0, MODE_BELOW, 0, 0, "技能強化"),
    ("THIS GAME IS NOT DESIGNED",  0, MODE_BELOW, 0, 0, "不適用本主機"),
]

# 17 Traditional Chinese (Kyujitai) stage names indexed by (ep * 4 + mission)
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
]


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
    # Header: u16 count, u16 stages_off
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
    a = MipsAsm(CODE_VA)

    # First insn word is checked by init stub: addiu $sp, $sp, -0x40 == 0x27BDFFC0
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

    a.move("$s0", "$a0")  # orig_str

    # Save globals (0x801C6A48..0x801C6A67)
    hi_g, lo_g = _split_addr(0x801C6A48)
    a.lui("$t0", hi_g)
    a.addiu("$t0", "$t0", lo_g)
    a.lw("$t1", 0x00, "$t0")      # rgba
    a.sw("$t1", 0x18, "$sp")
    a.lw("$t1", 0x04, "$t0")      # cols, rows
    a.sw("$t1", 0x14, "$sp")
    a.lw("$s4", 0x10, "$t0")      # orig_x (0x801C6A58)
    a.lw("$s5", 0x14, "$t0")      # orig_y (0x801C6A5C)
    a.lw("$s6", 0x18, "$t0")      # orig_sx (0x801C6A60)
    a.lw("$s7", 0x1C, "$t0")      # orig_sy (0x801C6A64)

    # Call original sub_801ACC18($s0) FIRST (keeps English untouched!)
    a.emit(0x0C000000 | (((a.pc() + 0) >> 2) & 0))  # placeholder removed below
    a.words.pop()
    a.fixups.append((len(a.words), "jal", "orig_acc18"))
    a.emit(0)
    a.nop()
    a.sw("$v0", 0x10, "$sp")

    # Skip if orig_str == NULL or *orig_str == 0 or *orig_str >= 0x80
    a.beqz("$s0", "ret_only")
    a.nop()
    a.lbu("$t0", 0, "$s0")
    a.beqz("$t0", "ret_only")
    a.sltiu("$at", "$t0", 0x80)
    a.beqz("$at", "ret_only")
    a.nop()

    # Compute en_len ($s1) = strlen($s0), capped at 64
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
    a.li32("$t8", TABLE_VA)       # base
    a.lhu("$t9", 0, "$t8")        # remaining count
    a.addiu("$s2", "$t8", 4)      # entry ptr

    a.label("entry_loop")
    a.beqz("$t9", "ret_only")
    a.lbu("$t0", 0, "$s2")        # match_len (0=exact, 1..254=prefix, 255=MISSION)
    a.lhu("$t1", 4, "$s2")        # en_off
    a.addu("$t1", "$t8", "$t1")   # pat_ptr
    a.move("$t2", "$s0")          # str_ptr

    a.addiu("$t3", "$zero", 255)
    a.beq("$t0", "$t3", "cmp_mission")
    a.move("$t4", "$t0")          # prefix counter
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
    # Compare 8 bytes ("MISSION ")
    a.addiu("$t4", "$zero", 8)
    a.label("cmp_mis_loop")
    a.lbu("$t5", 0, "$t1")
    a.lbu("$t6", 0, "$t2")
    a.bne("$t5", "$t6", "next_entry")
    a.addiu("$t4", "$t4", -1)
    a.addiu("$t1", "$t1", 1)
    a.bnez("$t4", "cmp_mis_loop")
    a.addiu("$t2", "$t2", 1)
    # Matched "MISSION "! Compute stage idx = (ep<<2) + ms clamped 0..16
    hi_e, lo_e = _split_addr(0x801ED314)
    a.lui("$t3", hi_e)
    a.lhu("$t4", lo_e, "$t3")     # ep (0x801ED314)
    hi_m, lo_m = _split_addr(0x801ED312)
    a.lui("$t3", hi_m)
    a.lhu("$t5", lo_m, "$t3")     # ms (0x801ED312)
    a.sll("$t4", "$t4", 2)
    a.addu("$t4", "$t4", "$t5")
    a.sltiu("$at", "$t4", 17)
    a.bnez("$at", "stg_ok")
    a.nop()
    a.move("$t4", "$zero")
    a.label("stg_ok")
    a.lhu("$t5", 2, "$t8")        # stages_off
    a.addu("$t5", "$t8", "$t5")
    a.sll("$t4", "$t4", 1)
    a.addu("$t5", "$t5", "$t4")
    a.lhu("$t6", 0, "$t5")        # zh_off
    a.addu("$t7", "$t8", "$t6")   # $t7 = zh_ptr
    a.b("have_zh")
    a.nop()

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

    # --- Entry matched! Load zh_ptr ($t7) ---
    a.label("matched")
    a.lhu("$t6", 6, "$s2")
    a.beqz("$t6", "ret_only")
    a.addu("$t7", "$t8", "$t6")   # $t7 = zh_ptr

    a.label("have_zh")
    # Save $t7 (zh_ptr) in $a0? Keep in $t7 until compute done, actually save in 0x0C($sp)!
    a.sw("$t7", 0x0C, "$sp")

    # Compute is_hires ($s3) = (*(u32*)0x801D8534 & 0x40000000) != 0, save flags at 0x08($sp)
    hi_d, lo_d = _split_addr(0x801D8534)
    a.lui("$t0", hi_d)
    a.lw("$t1", lo_d, "$t0")
    a.sw("$t1", 0x08, "$sp")
    a.lui("$t2", 0x4000)
    a.and_("$t1", "$t1", "$t2")
    a.sltu("$s3", "$zero", "$t1")

    # Load mode ($t0), dx ($t1), dy ($t2)
    a.lbu("$t0", 1, "$s2")
    a.lb("$t1", 2, "$s2")
    a.lb("$t2", 3, "$s2")

    # FPU helper: $f10 = orig_sx ($s6), $f12 = orig_sy ($s7)
    # Use 1.0x exact pixel scale (0x3F800000) with native 16x16 MS Gothic EBLC + ZhengGeDianHei-16!
    a.emit((0x11 << 26) | (4 << 21) | (REG["$s6"] << 16) | (10 << 11))  # mtc1 $s6, $f10
    a.emit((0x11 << 26) | (4 << 21) | (REG["$s7"] << 16) | (12 << 11))  # mtc1 $s7, $f12
    a.lui("$t4", 0x3F80)  # label_scale = 1.0 (razor-sharp 1:1 native pixel rendering!)

    # en_w = trunc(float(en_len * (16 if hires else 8)) * orig_sx)
    a.bnez("$s3", "ew_16")
    a.sll("$t6", "$s1", 3)
    a.b("ew_mul")
    a.nop()
    a.label("ew_16")
    a.sll("$t6", "$s1", 4)
    a.label("ew_mul")
    a.emit((0x11 << 26) | (4 << 21) | (REG["$t6"] << 16) | (4 << 11))   # mtc1 $t6, $f4
    a.emit((0x11 << 26) | (20 << 21) | (0 << 16) | (4 << 11) | (4 << 6) | 0x20)  # cvt.s.w $f4, $f4
    a.emit((0x11 << 26) | (16 << 21) | (10 << 16) | (4 << 11) | (4 << 6) | 0x02) # mul.s $f4, $f4, $f10
    a.emit((0x11 << 26) | (16 << 21) | (0 << 16) | (4 << 11) | (4 << 6) | 0x0D)  # trunc.w.s $f4, $f4
    a.emit((0x11 << 26) | (0 << 21) | (REG["$t6"] << 16) | (4 << 11))   # mfc1 $t6, $f4 -> $t6 = en_w

    # Determine new_x ($t8), new_y ($t9)
    # mode == 2: BELOW
    a.addiu("$t3", "$zero", 2)
    a.beq("$t0", "$t3", "pos_below")
    a.nop()
    # mode == 3: BAR_SHORT (192px MultiPlay bottom bars x=224..416, y=276..316 -> x=424)
    a.addiu("$t3", "$zero", 3)
    a.beq("$t0", "$t3", "chk_bar_short")
    a.nop()
    # mode == 1: BAR_RIGHT (224px bars x=208..432, y=58..246 -> x=440)
    a.addiu("$t3", "$zero", 1)
    a.bne("$t0", "$t3", "pos_right")
    a.nop()
    a.beqz("$s3", "pos_right")
    a.addiu("$t3", "$s5", -58)
    a.sltiu("$at", "$t3", 189)    # 58..246
    a.beqz("$at", "pos_right")
    a.addiu("$t3", "$s4", -180)
    a.sltiu("$at", "$t3", 161)    # 180..340
    a.beqz("$at", "pos_right")
    a.nop()
    a.b("do_bar_x")
    a.addiu("$t3", "$zero", 440)

    a.label("chk_bar_short")
    a.beqz("$s3", "pos_right")
    a.addiu("$t3", "$s5", -116)
    a.sltiu("$at", "$t3", 12)     # CharSelect top header DEATHMATCH/JEWEL QUEST (y=116..127)
    a.bnez("$at", "do_bar_x_hdr")
    a.addiu("$t3", "$s5", -276)
    a.sltiu("$at", "$t3", 41)     # MultiPlay bottom bars (y=276..316)
    a.beqz("$at", "pos_right")
    a.addiu("$t3", "$s4", -200)
    a.sltiu("$at", "$t3", 61)     # x=200..260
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
    # Write new_x, new_y, label_scale
    a.lui("$t0", hi_g)
    a.addiu("$t0", "$t0", lo_g)
    a.sw("$t8", 0x10, "$t0")      # x
    a.sw("$t9", 0x14, "$t0")      # y
    a.sw("$t4", 0x18, "$t0")      # sx = label_scale
    a.sw("$t4", 0x1C, "$t0")      # sy = label_scale

    # Tint color subtly warm gold (preserve alpha!)
    a.lbu("$t1", 0x00, "$t0")     # r
    a.lbu("$t2", 0x01, "$t0")     # g
    a.lbu("$t3", 0x02, "$t0")     # b
    a.sltiu("$at", "$t1", 181)
    a.bnez("$at", "tint_dim")
    a.sltiu("$at", "$t2", 181)
    a.bnez("$at", "tint_orig")
    a.sltiu("$at", "$t3", 181)
    a.bnez("$at", "tint_orig")
    # Active white -> warm gold (240, 200, 110)
    a.addiu("$t1", "$zero", 240)
    a.addiu("$t2", "$zero", 200)
    a.addiu("$t3", "$zero", 110)
    a.emit(0xA1090000)  # placeholder removed below
    a.words.pop()
    a.b("tint_store")
    a.nop()

    a.label("tint_dim")
    # Unselected bronze (r=140, g=114) -> muted gold (160, 130, 82)
    a.addiu("$t5", "$zero", 140)
    a.bne("$t1", "$t5", "tint_orig")
    a.addiu("$t5", "$zero", 114)
    a.bne("$t2", "$t5", "tint_orig")
    a.addiu("$t1", "$zero", 160)
    a.addiu("$t2", "$zero", 130)
    a.addiu("$t3", "$zero", 82)

    a.label("tint_store")
    # sb $t1, 0($t0); sb $t2, 1($t0); sb $t3, 2($t0)
    a.emit(a._i(0x28, "$t0", "$t1", 0))
    a.emit(a._i(0x28, "$t0", "$t2", 1))
    a.emit(a._i(0x28, "$t0", "$t3", 2))
    a.label("tint_orig")

    # Compute zh_cols (count glyphs: >=0x81 consumes 2 bytes, else 1)
    a.lw("$a0", 0x0C, "$sp")      # zh_ptr
    a.move("$t1", "$a0")
    a.move("$t2", "$zero")        # cols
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
    a.sh("$t2", 0x04, "$t0")      # cols = exact zh_cols
    a.addiu("$t3", "$zero", 1)
    a.sh("$t3", 0x06, "$t0")      # rows = 1

    # Draw crisp 1:1 native MS Gothic EBLC + ZhengGeDianHei-16 side label!
    a.fixups.append((len(a.words), "jal", "orig_acc18"))
    a.emit(0)
    a.nop()
    a.sw("$v0", 0x10, "$sp")

    # Restore ALL saved globals!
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

    # Trampoline to original sub_801ACC18 body
    a.label("orig_acc18")
    a.addiu("$sp", "$sp", -0x20)
    a.sw("$ra", 0x1C, "$sp")
    a.emit(0x08000000 | (((SUB_ACC18_VA + 8) >> 2) & 0x03FFFFFF))
    a.nop()

    # Resolve jal fixups cleanly
    resolved = []
    for idx, kind, lbl in a.fixups:
        if kind == "jal":
            tgt = a.labels[lbl]
            a.words[idx] = 0x0C000000 | ((tgt >> 2) & 0x03FFFFFF)
        else:
            resolved.append((idx, kind, lbl))
    a.fixups = resolved
    code = a.finalize()
    assert len(code) <= CODE_MAX, f"Side-label code overflow: {len(code)} > {CODE_MAX}"
    return code


def assemble_init_stubs(first_code_word: int) -> tuple[bytes, bytes, bytes]:
    """Return (stub_for_801AD448, tail_for_801AD4B0, entry_jump_for_801ACC18)."""
    a1 = MipsAsm(INIT_VA_1)
    a1.lui("$t0", 0x8018)
    a1.lw("$t1", 0x4B00, "$t0")
    hi_w = (first_code_word >> 16) & 0xFFFF
    lo_w = first_code_word & 0xFFFF
    a1.lui("$t2", hi_w)
    a1.ori("$t2", "$t2", lo_w)
    a1.beq("$t1", "$t2", "go_hook")
    a1.ori("$t1", "$t0", 0x4000)      # dst = 0x80184000 (delay slot)

    # Wait PI idle (keep $t0 = 0xA4600000 while polling)
    a1.lui("$t0", 0xA460)
    a1.label("wait_pi")
    a1.lw("$t3", 0x0010, "$t0")
    a1.andi("$t3", "$t3", 3)
    a1.bnez("$t3", "wait_pi")
    a1.addiu("$t2", "$zero", 0x400)   # word count (delay slot)

    # Copy 0x400 words (0x1000 B) from 0xB0FE0000 -> 0x80184000
    a1.lui("$t0", 0xB0FE)
    a1.label("cpy")
    a1.lw("$t3", 0, "$t0")
    a1.addiu("$t0", "$t0", 4)
    a1.sw("$t3", 0, "$t1")
    a1.addiu("$t2", "$t2", -1)
    a1.bnez("$t2", "cpy")
    a1.addiu("$t1", "$t1", 4)

    a1.emit(0x08000000 | ((INIT_VA_2 >> 2) & 0x03FFFFFF))
    a1.addiu("$sp", "$sp", -16)       # allocate frame in delay slot

    a1.label("go_hook")
    a1.emit(0x08000000 | ((CODE_VA >> 2) & 0x03FFFFFF))
    a1.nop()
    s1 = a1.finalize()
    assert len(s1) <= INIT_MAX_1, f"INIT_VA_1 overflow: {len(s1)} > {INIT_MAX_1}"

    a2 = MipsAsm(INIT_VA_2)
    a2.sw("$ra", 12, "$sp")
    a2.sw("$a0", 8, "$sp")
    a2.lui("$a0", 0x8018)
    a2.ori("$a0", "$a0", 0x4000)
    a2.jal(OS_WB_DCACHE)
    a2.addiu("$a1", "$zero", 0x1000)
    a2.lui("$a0", 0x8018)
    a2.ori("$a0", "$a0", 0x4B00)
    a2.jal(OS_INV_ICACHE)
    a2.addiu("$a1", "$zero", 0x0500)
    a2.lw("$a0", 8, "$sp")
    a2.lw("$ra", 12, "$sp")
    a2.emit(0x08000000 | ((CODE_VA >> 2) & 0x03FFFFFF))
    a2.addiu("$sp", "$sp", 16)
    s2 = a2.finalize()
    assert len(s2) <= INIT_MAX_2, f"INIT_VA_2 overflow: {len(s2)} > {INIT_MAX_2}"

    entry_j = struct.pack(">II", 0x08000000 | ((INIT_VA_1 >> 2) & 0x03FFFFFF), 0)
    return s1, s2, entry_j


if __name__ == "__main__":
    code = assemble_side_hook()
    fw = struct.unpack_from(">I", code, 0)[0]
    s1, s2, ej = assemble_init_stubs(fw)
    print(f"side_hook code : {len(code)} / {CODE_MAX} B (first word={fw:#010x})")
    print(f"init_stub_1    : {len(s1)} / {INIT_MAX_1} B")
    print(f"init_stub_2    : {len(s2)} / {INIT_MAX_2} B")
    # Quick disasm verify
    md = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_BIG_ENDIAN)
    assert len(list(md.disasm(code, CODE_VA))) == len(code) // 4
    assert len(list(md.disasm(s1, INIT_VA_1))) == len(s1) // 4
    assert len(list(md.disasm(s2, INIT_VA_2))) == len(s2) // 4
    # Build dummy table check
    chars = collect_side_label_chars()
    uniq = list(dict.fromkeys(chars))
    dmap = {ch: bytes((0x81, 0x40 + (i % 64))) for i, ch in enumerate(uniq)}
    tbl = build_table(dmap)
    print(f"side_table     : {len(tbl)} / {TABLE_MAX} B ({len(SIDE_LABELS)} patterns, {len(uniq)} unique ZH chars)")
    print("SIDE LABEL HOOK DISASM PASSED")
