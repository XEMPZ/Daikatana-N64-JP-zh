# 大刀 (John Romero's Daikatana, JP, N64) 汉化技术报告

> 2026-12-31：v3.7（WB2R2）MiSTer 启动、低/高画质游戏内菜单短测通过。本文为历史研究记录，后续结论见 [实机修复报告](../research_archive/hardware_fix_20261231/README.md)。

- 原始干净 ROM（Z64）：SHA-256 `d733debf3a38c643127d58e84b086f44948bd630bf6449030db8cea1ca51abf8`（`16,777,216 B`，CRC `9D7E3C4B / E60F4A6C`；原文件 V64 字节序 `37 80 40 12`）。
- 本报告仅记录可复现的逆向结果、补丁架构、字库实验与实测验证数据。

## 1. 游戏资源与文字层架构

资源表三元组格式为 `{0x8036A000, rom_start, rom_end}`，贴图描述符 `DkSprite`（16 B）为 `>HHBBBBII`（`w, h, tw, th, fmt, pad, pal_ptr, tex_ptr`；`fmt=2` 为 `CI4`，`fmt=4` 为 `I4`）。

| 文字层 | ROM / RAM 位置 | 原始格式 | 处理方式 |
| --- | --- | --- | --- |
| 动态 UI 字符串（171 条） | `sub_801ACC18 → sub_801AD040` | ASCII，槽位余量普遍 0~3 B | `v2.0` 全替换；`v3.0` **保留原英文**并 Hook 旁注繁体小字 |
| 过场字幕（45 项 / 44 唯一，38 段有台词） | `off_80251628[4*i]` + `off_80251D24[i]` | `tag-1`/`tag-0` LE `u16` 脚本，控码 `0x3C0..0x3FF` | 全量翻译，突破 960 字上限至 6,144 字 |
| 原版过场字库 | `ROM 0x3D75C0 → 0x80172000` | `16×16 1bpp`，16×60=960 槽（699 汉字全在 JIS X 0208） | 重定向至 `ROM 0xFD0000` 线性表（32 B/字） |
| 原版 UI 金属字库 | `0x2FB590`（`16×16 I4`）、`0x2FAEE0`（`16×8 I4`） | 仅 ASCII + 片假名，无汉字 | `v3.0` 完整保留 ASCII 供英文使用，压缩后腾出 RAM 缓存 |
| 日文提示贴图 | `Resident`（A/B）、`SystemError`、`Kemco`、`ContPak`（37）、`MainSelect`（19）、`StageName` 震动包、`Game`（7） | `I4` / `CI4` | 全部汉化 |
| 17 关美术标题 Logo | `st0..st3`（`0x35C6A0..0x3B0060`） | `CI4`（16 色） | `v2.0` 全汉化；`v3.0` **100% 保留原英文美术字**，由 `sub_801ACC18` 旁注 `第X關 ...` |

## 2. 核心 MIPS Hook 架构

1. **`sub_801AD040` 双字节动态字库缓存**（`src/common/mips_hook.py`、`src/v3/mips_hook_v3.py`）
   - `904 / 1128 B`（`0x801AD040..0x801AD3C8`），保留 ASCII（小写 `a-z` 重映射至 `0x34..0x4D`）。
   - 双字节编码：首字节 `0x81..0xFE`，次字节 `0x40..0xFE`（跳过 `0xFF`），最多 1,920 字；按需从 `ROM 0xF85000`（16×16 I4）/ `0xFC0000`（12×12 I4）读取并执行 `osWritebackDCache`（`0x8018BB80`）。
   - `v2.0` 缓存 96 槽（`0x80182000..0x80184FFF`）；`v3.0` 调整为 **64 槽**（`0x80182000..0x80183FFF`），腾出 **`0x80184000..0x80184FFF`（4 KB）** 供旁注 Hook 使用。

2. **`sub_801AD4A8` 突破 960 字上限**（`src/common/demo_hook.py`）
   - 跳板位于 `0x801AD3D0`（`116 B`），`sub_801AD4A8` 改为 `j 0x801AD3D0; nop`。
   - 将两处行步进 `addiu $s0, $s0, 0x20`（`ROM 0x29684`、`0x4A90C`）改为 `0x02`，从 `ROM 0xFD0000`（`0xB0FD0000`）按 `32 B/字` 实时读入 `0x80172000`。
   - 编解码：`0..959 → 0..959`，`1024..65534 → id - 64`，完整保留 `0x3C0..0x3FF` 换行/翻页/说话人颜色控码。

3. **`sub_801ACC18` 英文原样 + 中文旁注小字 Hook**（`src/v3/side_label_hook.py`）
   - 因原英文字符串槽位余量普遍为 `0..3 B`，无法在字符串内部追加中文。
   - `v3.0` 将 4 KB 载荷（查表 `2,669 B` + Hook 代码 `992 B`）置于 `ROM 0xFE0000..0xFE1000`，由 `0x801AD448`（`88 B`）与 `0x801AD4B0`（`56 B`）懒加载至 `0x80184000..0x80184FFF`，调用 `osWritebackDCache`（`0x8018BB80`）与 `osInvalICache`（`0x8018BC30`）。
   - 先调用原版 `sub_801ACC18` 绘制英文，再按 99 条匹配规则（精确 / 前缀 / `MISSION` 读取 `0x801ED314/0x801ED312` 映射 17 关名）以 `scale = 0.75`（640 模式 `12×12 px`）和暖金/暗金配色绘制繁体小注，随后完整恢复 `0x801C6A48..0x801C6A67` 全局状态。

## 3. 原字库识别与繁体旧字形补字实验

- **原版过场字库 `0x3D75C0`** 高度匹配 Windows `MS Gothic`（`msgothic.ttc` Face 0）16px 内嵌 `1bpp` 点阵（35 字位移 IoU 均值 `0.7680`，10 字完全一致 `1.0000`）。
- **`MS Gothic` 关键限制**：`cmap` 共 `12,851` 个汉字，但 `EBLC` 16px 内嵌点阵仅覆盖 **`6,755` 字**（`JIS X 0208` 6,356 字 100% 有点阵；超出部分多数仅矢量轮廓）。
- **本游戏全量转繁体（`OpenCC s2t`，保留旧字形）审计**：
  - `JIS X 0208` 缺 **83 字**，`CP932` 缺 **79 字**，`JIS X 0213` 缺 **18 字**，`MS Gothic cmap` 完全缺失 **17 字**（`值偷內嗯夠捅揍查歲污產篡絕腳說趴躲`）。
  - 6 个纯中文口语字（`嗯 夠 捅 揍 趴 躲`）在全部 14 处语境下书面化替换（`嗯→唔`、`夠→太/足/所`、`捅→刺`、`揍→痛擊`、`趴→倒`、`躲→藏`）后清零；其余 10 个日汉异码对（`值(値) 偷(偸) 內(内) 查(査) 歲(歳) 污(汚) 產(産) 篡(簒) 絕(絶) 說(説)`）及 58 个无点阵字由 **`ZhengGeDianHei-16`**（正格点黑 16，`yzdnn/ZhengGeDianHei-16` v1.1.0，SIL OFL-1.1）补齐。
- **候选补字量化对比（基准：`MS Gothic` 原生 16px，平均密度 `79.6 px`、字高 `15.0 px`）**：
  - `ZhengGeDianHei-16`：密度 `78.2 px`、字高 `14.7 px`、`IoU 0.559`（最佳融合度）
  - `ChillBitmap_16px`：密度 `79.4 px`、字高 `15.6 px`、`IoU 0.561`（底边多 1 px）
  - `MS JhengHei 正黑 mono16`：密度 `79.8 px`、字高 `14.4 px`、`IoU 0.509`
  - `MingLiU 细明16 (y-1)`：密度 `82.8 px`、字高 `15.0 px`、`IoU 0.537`（带衬线）
  - `SimSun2 宋体16`：密度 `80.5 px`、字高 `15.4 px`、`IoU 0.485`（带衬线）

## 4. 版本统计汇总

| 版本 | 字体与风格 | UI 汉字 | 过场字数 | IPS 大小 | CRC / PJ64 RDB 键 | 剩余尾部空间 |
| --- | --- | ---: | ---: | ---: | --- | ---: |
| `v1.1` | `SimSun2.TTC` 简体，仅 UI | — | — | `75,669 B` | `40E96B66 / 3FD7F4B8` | — |
| `v2.0` | `SimSun2.TTC` 简体，全汉化含英文 Logo | — | 1,099 | `599,105 B` | `7A59EE37 / 5B1051B9` | `238,530 B` |
| **`v3.0`** | **`MS Gothic` + `ZhengGeDianHei-16` 繁体旧字形 + 英文旁注小字 + 6 口语缺字清零** | **177**（172 原生 / 5 补） | **1,100**（1,031 原生 / 68 补） | **`218,492 B`** | **`8C377166 / BF46F845`** | **`348,599 B`** |
| `v3.1` | 1:1 原生 `16px` 旁注 + `312×312 CI8` 手柄图汉化 + `OPTION` 精修 | `176`（171 / 5） | `1,100`（1,031 / 68） | `327,784 B` | `8FBF4E66 / BEED3D6B` | `239,100 B` |
| **`v3.4`（实验版）** | `CACHE_SLOTS=48` + `6 KB` 实机安全旁注区 + 后缀匹配 8 类横幅 + `Ep4M6` 修复 + `ContPak POWER/EXP` 修复 | **`189`**（184 / 5） | **`1,100`**（1,031 / 68） | **`333,545 B`**（444 records） | **`8FBF5D66 / 598C6411`** | **`232,956 B`** |

## 5. 效果对比图

- [pixel_fonts_sentences_compare.png](images/pixel_fonts_sentences_compare.png) — 6 组方案真实台词对比
- [pixel_fonts_grid_compare.png](images/pixel_fonts_grid_compare.png) — 17 缺字 + 15 旧字形/口语字逐像素对比
- [colloquial_rewrite_compare.png](images/colloquial_rewrite_compare.png) — 6 个口语缺字书面化替换前后对比
- [MainSelect_daikatana-000.png](images/MainSelect_daikatana-000.png) — `v3.0` 主菜单英文原样 + 繁体小字旁注
- [Stage_1_2_daikatana-000.png](images/Stage_1_2_daikatana-000.png) / [Stage_2_3_daikatana-000.png](images/Stage_2_3_daikatana-000.png) / [Stage_3_4_daikatana-000.png](images/Stage_3_4_daikatana-000.png) — 原版英文美术 Logo + 繁体章节/关名旁注
- [Demo_05_daikatana-001.png](images/Demo_05_daikatana-001.png) / [Demo_16_daikatana-001.png](images/Demo_16_daikatana-001.png) / [Demo_38_daikatana-002.png](images/Demo_38_daikatana-002.png) / [Demo_43_daikatana-001.png](images/Demo_43_daikatana-001.png) — 实机渲染繁体旧字形过场字幕
- [mister_n64_exppak.png](images/mister_n64_exppak.png) — MiSTer FPGA（`N64_20260726.rbf`）实机扩展卡提示截图

## 6. `v3.2 → v3.4`（实验版）架构增量与配套工具

1. **6 KB 实机安全旁注区（`src/v34/mips_hook_v34.py`、`src/v34/side_label_hook_v34.py`）**
   - 实测局内 `OPTION` 同帧唯一汉字峰值 `33` 字；将动态 UI 字库缓存槽由 `64` 减为 **`48`**（`0x80182000..0x801837FF`，留 `1.45×` 余量），释放 `0x80183800..0x80184FFF`（`6,144 B`）。
   - 查表（`2,920 / 4,352 B`，`107` 规则）与 Hook 代码（`1,204 / 1,792 B`）置于空闲 ROM `0xFB0000..0xFB17FF`，启动时由 `init_stub_1` 以纯 32 位 `lw` 拷入 RDRAM 并执行 `osWritebackDCache` / `osInvalICache`（零 `lbu`/`lhu` 读非缓存卡带地址，全区间低于 `4 MB` 边界 `0x80400000`）。
2. **通用后缀匹配器（`match_len = 254`）与 8 类拾取/技能横幅**
   - 置于属性前缀（`VITALITY`/`ATTACK`/`SPEED`/`ACRO`/`POWER`）之前，避免 `%s SKILL UP!!` 被属性名吞没。
   - 完整补齐：` WEAPON! → 武器`、` CARTRIDGE! → 彈藥`、` MAGIC POWER! → 魔力`、` SKILL UP!! → 技能提升`、`MAX  → 技能已滿`（`MODE_RIGHT`）。
3. **`ContPak` 合并行 `POWER/EXP` 溢出修复（`v3.4` 唯一补丁增量）**
   - ROM `0x0386F8` 原串 `POWER   :%d  EXP:%3d` 在 `v3.3` 中因匹配前缀 `POWER` 把 `力量` 绘制在 `EXP:  0` 右侧（`x=564..594`），溢出红色框线（`x=572..575`）且错标 `EXP`。
   - `v3.4` 在 `POWER` 前新增高优先级前缀规则 `("POWER   :", 9, MODE_BELOW, 0, -3, "力量          經驗")`，新增 `經`、`驗` 两字均为 `MS Gothic` 原生 `EBLC` 点阵（UI 字库 `187 → 189`）；静态验证 `EXP` 在 `0..999` 范围严格定宽 `19` 字符。
   - 修复前后实测图：[v34_contpak_before_v33.png](images/v34_contpak_before_v33.png) vs [v34_contpak_after.png](images/v34_contpak_after.png)。
4. **跨游戏后台/闭环 Mupen64Plus 输入插件（`src/tools/input_plugin/`，`MITNC-1.0`）**
   - `mupen64plus-input-script.c`：零改 ROM、零抢焦点、原生 `PLUGIN_MEMPAK=2` 的确定性 `GetKeys` 轮询回放插件（实测启动期约 `2.68 polls/frame`，菜单期约 `1.0~1.5 polls/frame`）。
   - `mupen64plus-input-live.c`：仅绑定 `127.0.0.1` 回环 TCP 的实时 RDRAM 只读观测与闭环控制扩展（通过 `DebugMemGetPointer(M64P_DBG_PTR_RDRAM)` XOR 端序无锁读取），用于 `Ep1M1` 实时体素导航网格提取与原盘 vs `v3.4` 同控制器物理一致性对照。
   - 详见 [src/tools/input_plugin/README.md](../src/tools/input_plugin/README.md) 与机器可读数据 [data/qa_report_v3.4.json](../data/qa_report_v3.4.json)。
