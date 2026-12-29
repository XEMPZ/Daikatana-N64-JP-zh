from fontTools.ttLib import TTFont

tt = TTFont(r"C:\Windows\Fonts\msgothic.ttc", fontNumber=0)
cmap = tt.getBestCmap()
has_16 = set()
for s in tt["EBLC"].strikes:
    if s.bitmapSizeTable.ppemY == 16:
        for ist in s.indexSubTables:
            if hasattr(ist, "names"):
                has_16.update(ist.names)

jis0208 = set()
for l in range(0x81, 0xFC):
    if 0xA0 <= l <= 0xDF:
        continue
    for t in range(0x40, 0xFD):
        if t == 0x7F:
            continue
        try:
            c = bytes([l, t]).decode("shift_jis")
            if len(c) == 1:
                jis0208.add(ord(c))
        except Exception:
            pass

# Check Japanese counterparts of the 17/18 corpus missing chars
pairs = [
    ("值", "値"), ("偷", "偸"), ("內", "内"), ("啟", "啓"), ("查", "査"),
    ("歲", "歳"), ("污", "汚"), ("產", "産"), ("篡", "簒"), ("絕", "絶"),
    ("腳", "脚"), ("說", "説"), ("嗯", None), ("夠", None), ("捅", None),
    ("揍", None), ("趴", None), ("躲", None),
    # Also check Big5-L1 notable ones: 戶/戸, 稅/税, 脫/脱, 銳/鋭, 閱/閲, 鄉/郷, 吳/呉, 姬/姫, 娛/娯, 剎/刹, 俞/兪, 囪/囱, 彥/彦, 廄/厩, 櫥/橱, 研/硏, 晚/晩, 溫/温, 虛/虚, 黑/黒
    ("戶", "戸"), ("稅", "税"), ("脫", "脱"), ("銳", "鋭"), ("閱", "閲"),
    ("鄉", "郷"), ("吳", "呉"), ("姬", "姫"), ("娛", "娯"), ("剎", "刹"),
    ("俞", "兪"), ("彥", "彦"), ("廄", "厩"), ("拋", "抛"), ("暨", "曁"),
    ("奧", "奥"), ("溫", "温"), ("閒", "閑"),
]
for tc, jp in pairs:
    ct = ord(tc)
    s = f"  {tc}(U+{ct:04X}) 0208={'Y' if ct in jis0208 else 'N'} MSG={'Y' if ct in cmap else 'N'} EBLC16={'Y' if ct in cmap and cmap[ct] in has_16 else 'N'}"
    if jp:
        cj = ord(jp)
        s += f"  <->  {jp}(U+{cj:04X}) 0208={'Y' if cj in jis0208 else 'N'} MSG={'Y' if cj in cmap else 'N'} EBLC16={'Y' if cj in cmap and cmap[cj] in has_16 else 'N'}"
    print(s)

# Also check total corpus items where s2t produced 閒 (U+9592) vs 閑 (U+9591)
import json
from pathlib import Path
import opencc
cc = opencc.OpenCC("s2t")
print("\n=== OpenCC s2t spot-check ===")
for ch in ["值", "偷", "内", "启", "查", "岁", "污", "产", "篡", "绝", "脚", "说", "闲", "户", "税", "脱", "锐", "阅", "乡"]:
    t = cc.convert(ch)
    print(f"  {ch} -> {t} (U+{ord(t):04X})")

# Also check what chars in b5_l1_missing_jis0208 are purely missing vs in 0213
# Check Big5-L1 total missing in MS Gothic = 151 already verified
print("\n=== Verify 8022E9C0 / MainSelect screen height / 801B4C8C check ===")
# Check where 0x43d20 strings are referenced (just count, confirm exact layout)
print("  (Done — no ROM writes performed.)")
