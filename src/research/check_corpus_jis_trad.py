import json
import os
import re
import struct
from pathlib import Path
from fontTools.ttLib import TTFont
import opencc

# 1. Load entire v2.0 Chinese corpus
ROOT_BUILD = Path(r"D:\手簿软件研究\老游戏机理研究\汉化游戏研究\N64\zh_build")
ROOT_FULL = Path(r"C:\Users\evilbaby\.gemini\antigravity\brain\1fdc31f7-5a7e-46c8-8772-a8d146c1a11b\scratch\full_zh")
ORIG_FONTS = Path(r"D:\手簿软件研究\老游戏机理研究\汉化游戏研究\N64\orig_fonts")

texts = []
# UI strings
ui = json.loads((ROOT_BUILD / "translations.json").read_text(encoding="utf-8"))
for e in ui["entries"]:
    texts.append(("UI", e["zh"]))

# Texture strings (from texture_zh.py via regex or import)
import sys
sys.path.insert(0, str(ROOT_BUILD))
import texture_zh
for name in ("SYSERR_I4", "KEMCO_I4", "CONTPAK_I4", "MAINSEL_I4", "GAME_I4"):
    for item in getattr(texture_zh, name):
        texts.append((f"TEX_{name}", item[5]))
for item in texture_zh.STAGENAME_TITLES:
    texts.append(("TEX_STAGE", item[3]))
# Also AB prompts in build_zh_v2.py? Let's scan build_zh_v2.py for Chinese literals.
bv2 = (ROOT_BUILD / "build_zh_v2.py").read_text(encoding="utf-8")
for m in re.findall(r'"([^"]*[\u4e00-\u9fff]+[^"]*)"', bv2):
    if "D:\\" not in m and "手簿" not in m and "老游戏" not in m:
        texts.append(("BUILD_V2", m))

# Demo cutscenes
for p in ("demo_zh_part1.json", "demo_zh_part2.json"):
    d = json.loads((ROOT_FULL / p).read_text(encoding="utf-8"))
    def walk(obj):
        if isinstance(obj, str):
            texts.append(("DEMO", obj))
        elif isinstance(obj, list):
            for x in obj:
                walk(x)
        elif isinstance(obj, dict):
            for v in obj.values():
                walk(v)
    walk(d)

def is_cjk(ch):
    cp = ord(ch)
    return (0x4E00 <= cp <= 0x9FFF) or (0x3400 <= cp <= 0x4DBF) or (0xF900 <= cp <= 0xFAFF)

# Deduplicated simplified corpus chars
simp_chars = sorted(set(ch for _, s in texts for ch in s if is_cjk(ch)))
print(f"Total text items: {len(texts)}, unique simplified CJK chars: {len(simp_chars)}")

# 2. Build character sets: JIS X 0208 (shift_jis), CP932, JIS X 0213 (euc_jisx0213), MS Gothic cmap & 16px EBLC
jis0208 = set()
cp932 = set()
for lead in range(0x81, 0xFC):
    if 0xA0 <= lead <= 0xDF:
        continue
    for trail in range(0x40, 0xFD):
        if trail == 0x7F:
            continue
        b = bytes([lead, trail])
        try:
            ch = b.decode("shift_jis")
            if len(ch) == 1 and is_cjk(ch):
                jis0208.add(ord(ch))
        except Exception:
            pass
        try:
            ch = b.decode("cp932")
            if len(ch) == 1 and is_cjk(ch):
                cp932.add(ord(ch))
        except Exception:
            pass

# Plane 1 & Plane 2 of JIS X 0213 separately
jis0213_p1 = set()
jis0213_p2 = set()
for b1 in range(0xA1, 0xFF):
    for b2 in range(0xA1, 0xFF):
        try:
            ch = bytes([b1, b2]).decode("euc_jisx0213")
            if len(ch) == 1 and is_cjk(ch):
                jis0213_p1.add(ord(ch))
        except Exception:
            pass
for b1 in range(0xA1, 0xFF):
    for b2 in range(0xA1, 0xFF):
        try:
            ch = bytes([0x8F, b1, b2]).decode("euc_jisx0213")
            if len(ch) == 1 and is_cjk(ch):
                jis0213_p2.add(ord(ch))
        except Exception:
            pass
jis0213 = jis0213_p1 | jis0213_p2

# Also check JIS X 0208 + 0212 (euc_jp)
jis0212 = set()
for b1 in range(0xA1, 0xFF):
    for b2 in range(0xA1, 0xFF):
        try:
            ch = bytes([0x8F, b1, b2]).decode("euc_jp")
            if len(ch) == 1 and is_cjk(ch):
                jis0212.add(ord(ch))
        except Exception:
            pass
jis0208_0212 = jis0208 | jis0212

# MS Gothic
tt0 = TTFont(r"C:\Windows\Fonts\msgothic.ttc", fontNumber=0)
cmap0 = tt0.getBestCmap()
has_16_bmp = set()
for strike in tt0["EBLC"].strikes:
    if strike.bitmapSizeTable.ppemY == 16:
        for ist in strike.indexSubTables:
            if hasattr(ist, "names"):
                has_16_bmp.update(ist.names)

# Original ROM 960-glyph font
orig_charmap = json.loads((ORIG_FONTS / "demo_font_charmap.json").read_text(encoding="utf-8"))
orig_chars = set(orig_charmap["chars"])
orig_cjk = {ord(c) for c in orig_chars if len(c) == 1 and is_cjk(c)}

def bdown(s):
    uni = sum(1 for cp in s if 0x4E00 <= cp <= 0x9FFF)
    exta = sum(1 for cp in s if 0x3400 <= cp <= 0x4DBF)
    comp = sum(1 for cp in s if 0xF900 <= cp <= 0xFAFF)
    return f"{len(s)}(Uni={uni},ExtA={exta},Comp={comp})"

print(f"Sets:")
print(f"  JIS0208 (shift_jis): {bdown(jis0208)}")
print(f"  CP932 (Win SJIS)   : {bdown(cp932)}")
print(f"  JIS0212 (0x8F euc) : {bdown(jis0212)}")
print(f"  JIS0213 P1         : {bdown(jis0213_p1)}")
print(f"  JIS0213 P2         : {bdown(jis0213_p2)}")
print(f"  JIS0213 P1+P2      : {bdown(jis0213)}")
print(f"  MS_Gothic_16px EBLC: {sum(1 for cp,g in cmap0.items() if is_cjk(chr(cp)) and g in has_16_bmp)}")
print(f"  OrigROM_0x3D75C0   : {bdown(orig_cjk)} (total glyphs={len(orig_charmap['chars'])})")

# Also check MS Gothic cmap breakdown and JIS0208/0213/0212 vs 16px EBLC!
msg_cjk = {cp for cp in cmap0 if is_cjk(chr(cp))}
print(f"  MS_Gothic cmap CJK : {bdown(msg_cjk)}")
print(f"  In JIS0208, NO 16px EBLC: {sum(1 for cp in jis0208 if cp not in cmap0 or cmap0[cp] not in has_16_bmp)}")
print(f"  In JIS0213 P1+P2, in MS Gothic cmap: {sum(1 for cp in jis0213 if cp in cmap0)}, with 16px EBLC: {sum(1 for cp in jis0213 if cp in cmap0 and cmap0[cp] in has_16_bmp)}")
print(f"  In JIS0212, in MS Gothic cmap: {sum(1 for cp in jis0212 if cp in cmap0)}, with 16px EBLC: {sum(1 for cp in jis0212 if cp in cmap0 and cmap0[cp] in has_16_bmp)}")
print(f"  In OrigROM, NOT in JIS0208: {''.join(chr(cp) for cp in sorted(orig_cjk) if cp not in jis0208)}")

# 3. Convert full game corpus using OpenCC s2t, s2tw, s2hk and compare!
for cfg in ("s2t", "s2tw", "s2hk"):
    cc = opencc.OpenCC(cfg)
    conv_chars = sorted(set(ch for _, s in texts for ch in cc.convert(s) if is_cjk(ch)))
    miss_jis0208 = [ch for ch in conv_chars if ord(ch) not in jis0208]
    miss_cp932 = [ch for ch in conv_chars if ord(ch) not in cp932]
    miss_jis0213 = [ch for ch in conv_chars if ord(ch) not in jis0213]
    miss_jis0208_0212 = [ch for ch in conv_chars if ord(ch) not in jis0208_0212]
    miss_msg_cmap = [ch for ch in conv_chars if ord(ch) not in cmap0]
    miss_msg_16 = [ch for ch in conv_chars if ord(ch) not in cmap0 or cmap0[ord(ch)] not in has_16_bmp]
    miss_orig = [ch for ch in conv_chars if ord(ch) not in orig_cjk]
    print(f"\n=== Corpus converted with OpenCC {cfg} ({len(conv_chars)} unique CJK) ===")
    print(f"  Missing in JIS X 0208 (strict shift_jis): {len(miss_jis0208)}")
    print(f"    {''.join(miss_jis0208)}")
    print(f"  Missing in CP932 (Win SJIS):              {len(miss_cp932)}")
    print(f"    {''.join(miss_cp932)}")
    print(f"  Missing in JIS X 0208+0212 (euc_jp):      {len(miss_jis0208_0212)}")
    print(f"    {''.join(miss_jis0208_0212)}")
    print(f"  Missing in JIS X 0213 (P1+P2):            {len(miss_jis0213)}")
    print(f"    {''.join(miss_jis0213)}")
    print(f"  Missing in MS Gothic cmap:                {len(miss_msg_cmap)}")
    print(f"    {''.join(miss_msg_cmap)}")
    print(f"  No 16px EBLC bitmap in MS Gothic:         {len(miss_msg_16)}")
    print(f"    (in cmap, outline-only: {len(miss_msg_16) - len(miss_msg_cmap)}) -> {''.join(ch for ch in miss_msg_16 if ord(ch) in cmap0)}")
    print(f"  Missing in Orig ROM 0x3D75C0 (960 slots): {len(miss_orig)} / {len(conv_chars)}")

# 4. Also inspect Big5 Level 1 (常用字) missing in MS Gothic cmap & missing in JIS X 0208
b5_l1 = []
seen = set()
for lead in range(0xA4, 0xC7):
    t_max = 0x7F if lead == 0xC6 else 0xFF
    for trail in list(range(0x40, 0x7F)) + (list(range(0xA1, t_max)) if lead < 0xC6 else []):
        try:
            ch = bytes([lead, trail]).decode("big5")
            if len(ch) == 1 and 0x4E00 <= ord(ch) <= 0x9FFF and ord(ch) not in seen:
                seen.add(ord(ch))
                b5_l1.append(ord(ch))
        except Exception:
            pass

b5_l1.sort()
miss_b5_l1_msg = [chr(cp) for cp in b5_l1 if cp not in cmap0]
miss_b5_l1_jis = [chr(cp) for cp in b5_l1 if cp not in jis0208]
miss_b5_l1_cp932 = [chr(cp) for cp in b5_l1 if cp not in cp932]
miss_b5_l1_0213 = [chr(cp) for cp in b5_l1 if cp not in jis0213]
b5_l1_no_eblc16 = [chr(cp) for cp in b5_l1 if cp in cmap0 and cmap0[cp] not in has_16_bmp]

print(f"\n=== Big5 Level 1 (常用字 {len(b5_l1)}) ===")
print(f"  Missing in JIS X 0208 : {len(miss_b5_l1_jis)}")
print(f"  Missing in CP932      : {len(miss_b5_l1_cp932)}")
print(f"  Missing in JIS X 0213 : {len(miss_b5_l1_0213)}")
print(f"  Missing in MS Gothic cmap : {len(miss_b5_l1_msg)}")
print(f"    ALL {len(miss_b5_l1_msg)}: {''.join(miss_b5_l1_msg)}")
print(f"  In MS Gothic cmap, NO 16px EBLC bitmap (outline-only): {len(b5_l1_no_eblc16)}")
print(f"  In JIS X 0208, NO 16px EBLC? {sum(1 for cp in jis0208 if cp in cmap0 and cmap0[cp] not in has_16_bmp)}")

# Save full miss_b5_l1_jis list to scratch file for clean inspection
out_p = Path(r"C:\Users\evilbaby\.gemini\antigravity\brain\1fdc31f7-5a7e-46c8-8772-a8d146c1a11b\scratch\research\b5_l1_missing_jis0208.txt")
out_p.write_text("".join(miss_b5_l1_jis) + "\n", encoding="utf-8")

# 5. Check specific Traditional/Kyujitai pairs (especially the 38 missing in JIS0208 and 10 missing in MS Gothic!)
check_38 = [
    ("狀","状"),("步","歩"),("每","毎"),("淚","涙"),("錄","録"),("溫","温"),("虛","虚"),
    ("揭","掲"),("雞","鶏"),("擊","撃"),("黑","黒"),("絕","絶"),("巢","巣"),("瘦","痩"),
    ("增","増"),("徵","徴"),("德","徳"),("晚","晩"),("甁","瓶"),("賴","頼"),("綠","緑"),
    ("戾","戻"),("曆","暦"),("歷","歴"),("鍊","錬"),("說","説"),("稅","税"),("閱","閲"),
    ("脫","脱"),("銳","鋭"),("鄉","郷"),("戶","戸"),("啟","啓"),("黃","黄"),("橫","横"),
    ("歲","歳"),("涉","渉"),("屢","屡"),
    # Also check common Chinese-only / TW variants & other frequent Kyujitai!
    ("為","為"),("爲","為"),("真","真"),("眞","真"),("慎","慎"),("愼","慎"),
    ("研","研"),("硏","研"),("吞","呑"),("吳","呉"),("內","内"),("別","別"),
    ("冰","氷"),("包","包"),("免","免"),("勉","勉"),("喝","喝"),("器","器"),
    ("填","塡"),("夏","夏"),("姫","姫"),("姬","姫"),("娛","娯"),("媛","媛"),
    ("寒","寒"),("將","将"),("尙","尚"),("巢","巣"),("廊","廊"),("彈","弾"),
    ("朗","朗"),("殺","殺"),("海","海"),("漢","漢"),("潮","潮"),("煮","煮"),
    ("產","産"),("畫","画"),("發","発"),("神","神"),("祥","祥"),("禍","禍"),
    ("福","福"),("秘","秘"),("祕","秘"),("突","突"),("節","節"),("繁","繁"),
    ("繪","絵"),("絕","絶"),("羽","羽"),("者","者"),("臭","臭"),("萊","莱"),
    ("萬","万"),("著","著"),("衛","衛"),("衞","衛"),("裝","装"),("裏","裏"),
    ("裡","裏"),("諸","諸"),("賴","頼"),("靜","静"),("響","響"),("頻","頻"),
    ("麵","麺"),("黑","黒"),("齊","斉"),
    ("這","这"),("你","你"),("嗎","吗"),("吧","吧"),("呢","呢"),("哪","哪"),
    ("咱","咱"),("們","们"),("搞","搞"),("甩","甩"),("揍","揍"),("她","她"),
    ("牠","它"),("祂","祂"),("喔","喔"),("哦","哦"),("嗯","嗯"),("啦","啦"),
    ("呀","呀"),("咧","咧"),("嘛","嘛"),("啥","啥"),("咱","咱"),("俺","俺"),
    ("丟","丢"),("並","并"),("乾","干"),("夠","够"),("夥","伙"),("託","托"),
    ("註","注"),("證","证"),("汙","污"),("眾","众"),("羣","群"),("菸","烟"),
    ("著","着"),("臺","台"),("閒","闲"),("豔","艳"),("覆","覆"),("飆","飙"),
]
seen_p = set()
print("\n=== 5. Detailed status of Kyujitai/Traditional pairs ===")
for t, s in check_38:
    if t in seen_p:
        continue
    seen_p.add(t)
    cp_t, cp_s = ord(t), ord(s)
    if cp_t not in jis0208 or t in ("為","爲","真","眞","祕","衞","裏","裡","麵","著","眾","羣","臺"):
        print(
            f"  {t}(U+{cp_t:04X}): "
            f"0208={'Y' if cp_t in jis0208 else 'N'} "
            f"CP932={'Y' if cp_t in cp932 else 'N'} "
            f"0212={'Y' if cp_t in jis0212 else 'N'} "
            f"0213={'Y' if cp_t in jis0213 else 'N'} "
            f"MSG={'Y' if cp_t in cmap0 else 'N'} "
            f"EBLC16={'Y' if (cp_t in cmap0 and cmap0[cp_t] in has_16_bmp) else 'N'} "
            f"OrigROM={'Y' if cp_t in orig_cjk else 'N'}"
            + (f"  || {s}(U+{cp_s:04X}): 0208={'Y' if cp_s in jis0208 else 'N'} MSG={'Y' if cp_s in cmap0 else 'N'} EBLC16={'Y' if (cp_s in cmap0 and cmap0[cp_s] in has_16_bmp) else 'N'} OrigROM={'Y' if cp_s in orig_cjk else 'N'}" if t != s else "")
        )
