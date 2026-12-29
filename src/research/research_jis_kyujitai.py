import importlib, json, os, re
from fontTools.ttLib import TTFont

print("=== 1. Check installed Chinese conversion libs ===")
for mod in ["opencc", "zhconv", "hanziconv", "snownlp", "pypinyin"]:
    try:
        m = importlib.import_module(mod)
        print(f"  {mod}: INSTALLED ({getattr(m, '__file__', '')})")
    except ImportError:
        print(f"  {mod}: not installed")

print("\n=== 2. Inspect C:\\Windows\\Fonts\\msgothic.ttc (MS Gothic / MS UI Gothic / MS PGothic) ===")
fp = r"C:\Windows\Fonts\msgothic.ttc"
for fi in range(3):
    tt = TTFont(fp, fontNumber=fi)
    name_rec = tt["name"].getDebugName(1)
    cmap = tt.getBestCmap()
    cjk_ext_a = sum(1 for cp in cmap if 0x3400 <= cp <= 0x4DBF)
    cjk_uni   = sum(1 for cp in cmap if 0x4E00 <= cp <= 0x9FFF)
    cjk_comp  = sum(1 for cp in cmap if 0xF900 <= cp <= 0xFAFF)
    strikes = []
    if "EBLC" in tt:
        strikes = [s.bitmapSizeTable.ppemY for s in tt["EBLC"].strikes]
    print(f"  Face {fi} ({name_rec}): total={len(cmap)}, CJK_ExtA={cjk_ext_a}, CJK_Uni={cjk_uni}, CJK_Compat={cjk_comp}, EBLC_ppem={strikes}")

tt0 = TTFont(fp, fontNumber=0)
cmap0 = tt0.getBestCmap()

# Check exact 16px EBLC/EBDT bitmap strike coverage for ALL CJK codepoints in cmap0!
has_16_bmp = set()
if "EBLC" in tt0:
    for strike in tt0["EBLC"].strikes:
        if strike.bitmapSizeTable.ppemY == 16:
            for ist in strike.indexSubTables:
                if hasattr(ist, "names"):
                    has_16_bmp.update(ist.names)
                elif hasattr(ist, "firstGlyphIndex"):
                    pass
    cjk_in_cmap = [(cp, g) for cp, g in cmap0.items() if 0x4E00 <= cp <= 0x9FFF]
    cjk_with_16 = sum(1 for _, g in cjk_in_cmap if g in has_16_bmp)
    print(f"  Face 0 CJK Uni with 16px EBLC bitmap: {cjk_with_16} / {len(cjk_in_cmap)} (has_16_bmp total glyphs={len(has_16_bmp)})")

# Also check Windows JIS/Shift_JIS vs MS Gothic cmap differences!
# Check JIS X 0208 kanji (6355 chars), CP932 NEC/IBM extensions, vs JIS X 0213!
jis0208_kanji = set()
cp932_kanji = set()
eucjp_kanji = set()
for lead in range(0x81, 0xFC):
    if 0xA0 <= lead <= 0xDF:
        continue
    for trail in range(0x40, 0xFD):
        if trail == 0x7F:
            continue
        b = bytes([lead, trail])
        try:
            ch = b.decode("cp932")
            if len(ch) == 1 and (0x4E00 <= ord(ch) <= 0x9FFF or 0xF900 <= ord(ch) <= 0xFAFF):
                cp932_kanji.add(ord(ch))
        except Exception:
            pass
        try:
            ch = b.decode("shift_jis")
            if len(ch) == 1 and 0x4E00 <= ord(ch) <= 0x9FFF:
                jis0208_kanji.add(ord(ch))
        except Exception:
            pass
# Also EUC-JP (JIS X 0208 + 0212)
for b1 in range(0xA1, 0xFF):
    for b2 in range(0xA1, 0xFF):
        try:
            ch = bytes([b1, b2]).decode("euc_jisx0213")
            if len(ch) == 1 and 0x4E00 <= ord(ch) <= 0x9FFF:
                eucjp_kanji.add(ord(ch))
        except Exception:
            pass

print(f"\n=== 3. Standard Japanese encodings vs MS Gothic cmap ===")
print(f"  shift_jis (JIS X 0208) CJK Uni: {len(jis0208_kanji)}, in MS Gothic: {sum(1 for cp in jis0208_kanji if cp in cmap0)}")
print(f"  cp932 (Win SJIS) CJK Uni+Compat: {len(cp932_kanji)}, in MS Gothic: {sum(1 for cp in cp932_kanji if cp in cmap0)}")
print(f"  euc_jisx0213 (0208+0213) CJK Uni: {len(eucjp_kanji)}, in MS Gothic: {sum(1 for cp in eucjp_kanji if cp in cmap0)}")
extra_in_msgothic = sum(1 for cp in cmap0 if 0x4E00 <= cp <= 0x9FFF and cp not in jis0208_kanji)
print(f"  Extra CJK Uni in MS Gothic BEYOND JIS X 0208: {extra_in_msgothic}")
extra_beyond_cp932 = [chr(cp) for cp in sorted(cmap0) if 0x4E00 <= cp <= 0x9FFF and cp not in cp932_kanji]
print(f"  Extra CJK Uni in MS Gothic BEYOND CP932: {len(extra_beyond_cp932)} (sample: {''.join(extra_beyond_cp932[:40])})")

# 4. Also check MingLiU / PMingLiU / SimSun for comparison, and check Big5 common chars!
big5_common = set()
big5_all = set()
for lead in range(0xA4, 0xFA):
    for trail in list(range(0x40, 0x7F)) + list(range(0xA1, 0xFF)):
        try:
            ch = bytes([lead, trail]).decode("big5")
            if len(ch) == 1 and 0x4E00 <= ord(ch) <= 0x9FFF:
                big5_all.add(ord(ch))
                if lead <= 0xC6: # Big5 Level 1 (commonly used 5,401 chars)
                    big5_common.add(ord(ch))
        except Exception:
            pass
# Also check exact Big5 Level 1 boundary (0xA440..0xC67E)
b5_l1 = set()
for lead in range(0xA4, 0xC7):
    t_max = 0x7F if lead == 0xC6 else 0xFF
    for trail in list(range(0x40, 0x7F)) + (list(range(0xA1, t_max)) if lead < 0xC6 else []):
        try:
            ch = bytes([lead, trail]).decode("big5")
            if len(ch) == 1 and 0x4E00 <= ord(ch) <= 0x9FFF:
                b5_l1.add(ord(ch))
        except Exception:
            pass
miss_b5_l1_jis = sorted(cp for cp in b5_l1 if cp not in jis0208_kanji)
miss_b5_l1_msg = sorted(cp for cp in b5_l1 if cp not in cmap0)
miss_b5_all_jis = sorted(cp for cp in big5_all if cp not in jis0208_kanji)
miss_b5_all_msg = sorted(cp for cp in big5_all if cp not in cmap0)
print(f"\n=== 4. Big5 Traditional Chinese vs JIS X 0208 & MS Gothic ===")
print(f"  Big5 Level 1 (常用字 {len(b5_l1)}): missing in JIS X 0208 = {len(miss_b5_l1_jis)}, missing in MS Gothic = {len(miss_b5_l1_msg)}")
print(f"  Big5 All (常用+次常用 {len(big5_all)}): missing in JIS X 0208 = {len(miss_b5_all_jis)}, missing in MS Gothic = {len(miss_b5_all_msg)}")

# Check Shinjitai vs Kyujitai specifically in JIS X 0208 & MS Gothic!
# Notice we want to see: for MS Gothic (JIS X 0208+0213), are common Kyujitai / Traditional glyphs present?
pairs_check = [
    ("體","体"),("國","国"),("學","学"),("會","会"),("來","来"),("傳","伝"),("殘","残"),
    ("戰","戦"),("賣","売"),("廣","広"),("氣","気"),("經","経"),("縣","県"),("險","険"),
    ("權","権"),("檢","検"),("嚴","厳"),("實","実"),("寫","写"),("獸","獣"),("處","処"),
    ("狀","状"),("乘","乗"),("淨","浄"),("讓","譲"),("觸","触"),("圖","図"),("數","数"),
    ("聲","声"),("靜","静"),("齊","斉"),("攝","摂"),("淺","浅"),("線","線"),("藏","蔵"),
    ("對","対"),("滯","滞"),("擇","択"),("單","単"),("値","値"),("遲","遅"),("晝","昼"),
    ("鐵","鉄"),("轉","転"),("黨","党"),("鬥","闘"),("獨","独"),("讀","読"),("腦","脳"),
    ("發","発"),("拔","抜"),("髮","髪"),("拂","払"),("邊","辺"),("變","変"),("步","歩"),
    ("寶","宝"),("每","毎"),("萬","万"),("滿","満"),("譯","訳"),("藥","薬"),("與","与"),
    ("豫","予"),("餘","余"),("搖","揺"),("樣","様"),("覽","覧"),("兩","両"),("淚","涙"),
    ("勵","励"),("靈","霊"),("齡","齢"),("戀","恋"),("勞","労"),("錄","録"),("灣","湾"),
    ("惡","悪"),("壓","圧"),("圍","囲"),("醫","医"),("爲","為"),("營","営"),("驛","駅"),
    ("圓","円"),("鹽","塩"),("奧","奥"),("應","応"),("溫","温"),("假","仮"),("價","価"),
    ("畫","画"),("擴","拡"),("覺","覚"),("嶽","岳"),("樂","楽"),("勸","勧"),("觀","観"),
    ("關","関"),("館","館"),("僞","偽"),("戲","戯"),("犧","犠"),("舊","旧"),("據","拠"),
    ("舉","挙"),("虛","虚"),("峽","峡"),("狹","狭"),("驅","駆"),("勳","勲"),("惠","恵"),
    ("溪","渓"),("繼","継"),("揭","掲"),("螢","蛍"),("輕","軽"),("雞","鶏"),("藝","芸"),
    ("擊","撃"),("缺","欠"),("研","研"),("劍","剣"),("圈","圏"),("堅","堅"),("獻","献"),
    ("謙","謙"),("顯","顕"),("驗","験"),("效","効"),("礦","鉱"),("號","号"),("黑","黒"),
    ("穀","穀"),("碎","砕"),("劑","剤"),("櫻","桜"),("殺","殺"),("雜","雑"),("慘","惨"),
    ("贊","賛"),("暫","暫"),("齒","歯"),("兒","児"),("辭","辞"),("濕","湿"),("捨","捨"),
    ("壽","寿"),("收","収"),("從","従"),("澀","渋"),("縱","縦"),("肅","粛"),("條","条"),
    ("燒","焼"),("稱","称"),("證","証"),("剩","剰"),("疊","畳"),("孃","嬢"),("壤","壌"),
    ("釀","醸"),("囑","嘱"),("寢","寝"),("慎","慎"),("眞","真"),("盡","尽"),("粹","粋"),
    ("醉","酔"),("髓","髄"),("樞","枢"),("淒","凄"),("絕","絶"),("專","専"),("踐","践"),
    ("錢","銭"),("潛","潜"),("纖","繊"),("禪","禅"),("雙","双"),("壯","壮"),("搜","捜"),
    ("插","挿"),("巢","巣"),("爭","争"),("瘦","痩"),("總","総"),("騷","騒"),("增","増"),
    ("贈","贈"),("臟","臓"),("續","続"),("墮","堕"),("帶","帯"),("臺","台"),("瀧","滝"),
    ("澤","沢"),("擔","担"),("膽","胆"),("團","団"),("彈","弾"),("斷","断"),("癡","痴"),
    ("蟲","虫"),("鑄","鋳"),("廳","庁"),("徵","徴"),("聽","聴"),("懲","懲"),("鎭","鎮"),
    ("遞","逓"),("點","点"),("盜","盗"),("燈","灯"),("當","当"),("德","徳"),("屆","届"),
    ("繩","縄"),("貳","弐"),("惱","悩"),("廢","廃"),("拜","拝"),("麥","麦"),("晚","晩"),
    ("蠻","蛮"),("濱","浜"),("賓","賓"),("頻","頻"),("甁","瓶"),("佛","仏"),("辨","弁"),
    ("辯","弁"),("瓣","弁"),("穗","穂"),("豐","豊"),("沒","没"),("飜","翻"),("默","黙"),
    ("譽","誉"),("謠","謡"),("賴","頼"),("亂","乱"),("欄","欄"),("龍","竜"),("綠","緑"),
    ("壘","塁"),("類","類"),("禮","礼"),("戾","戻"),("曆","暦"),("歷","歴"),("練","練"),
    ("鍊","錬"),("爐","炉"),("朗","朗"),("樓","楼"),("浪","浪"),("廊","廊"),("說","説"),
    ("稅","税"),("閱","閲"),("脫","脱"),("銳","鋭"),("增","増"),("僧","僧"),("層","層"),
    ("裝","装"),("鄉","郷"),("響","響"),("戶","戸"),("啟","啓"),("教","教"),("況","況"),
    ("恆","恒"),("既","既"),("概","概"),("黃","黄"),("橫","横"),("歲","歳"),("涉","渉"),
    ("冰","氷"),("並","並"),("勉","勉"),("隆","隆"),("冷","冷"),("連","連"),("郎","郎"),
    ("屢","屡"),("爲","為"),("僞","偽"),("裏","裏"),("裡","裏"),
]
seen_t = set()
kyu_miss_jis = []
kyu_miss_msg = []
kyu_has_jis = []
for trad, shin in pairs_check:
    if trad == shin or trad in seen_t:
        continue
    seen_t.add(trad)
    cp = ord(trad)
    if cp not in jis0208_kanji:
        kyu_miss_jis.append((trad, shin))
    else:
        kyu_has_jis.append((trad, shin))
    if cp not in cmap0:
        kyu_miss_msg.append((trad, shin))

print(f"\n=== 5. Classic Kyujitai/Traditional vs Shinjitai check ({len(seen_t)} pairs) ===")
print(f"  Present in JIS X 0208: {len(kyu_has_jis)}")
print(f"  MISSING in JIS X 0208: {len(kyu_miss_jis)} -> {[(t,s) for t,s in kyu_miss_jis]}")
print(f"  MISSING in MS Gothic : {len(kyu_miss_msg)} -> {[(t,s) for t,s in kyu_miss_msg]}")
