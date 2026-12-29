# QA 测试报告 (`v3.1`)

被测 ROM：`Daikatana_JP_zh_v3.1.z64`（SHA-256 `97e5b7e558548b42235afc026ac6c5e251dc05f5c309396f470a9118edb366b3`，CRC `8FBF4E66 / BEED3D6B`，PJ64 RDB 键 `[8FBF4E66-BEED3D6B-C:4A]`）。

## 1. `v3.0 → v3.1` 缺陷排查与修复验证

| 问题（`v3.0` 目检发现） | 根因 | `v3.1` 修复 | 复测结果 |
| --- | --- | --- | --- |
| 手柄按键图右侧说明未汉化（用户反馈） | `PAUSE` / `MOVE` / `HEAD MOVEMENT` / `WEAPON SELECT` / `↕ WALK/RUN` / `↔ WEAPON SELECT` 为烘焙在压缩包 `0x32C6D0` 内 `312×312` `CI8` 贴图中的像素文字 | 使用 `controller_zh_v31.py` 占用空闲调色板槽位 `217..219` 绘制暖金 `12px` 原生 `MS Gothic EBLC` 繁体注记并经 `write_or_reloc_bundle` 无损重定位至 `0xF914D0` | **PASS**（[BtnConfig](images/BtnConfig_daikatana-000.png) vs [v3.0 旧版](images/BtnConfig_v30_before.png)） |
| `狀態欄` / `跳躍` 等旁注断笔花字 | `v3.0` 将 `16×16` `MS Gothic` 点阵按 `0.75×` 最近邻缩放至 `12×12`，丢失 25% 笔画 | `side_label_hook.py` 改为 `1.0×` 精确 1:1 渲染原生 `16×16` `bank16`，`STATUS BAR VISIBILITY` 精简为 `狀態` | **PASS**（零断笔失真） |
| `BtnConfig` 左侧测试显示 4 个 `JUMP` | 测试桩跳过 `sub_80231E1C()` 导致键位缓冲全为 `0` | 测试桩补全真实默认值 `0x0010/0x4000/0x8000/0x2000` 并调用 `sub_80231E1C()`；左侧 4 项动态标签改为正下方居中（`MODE_BELOW`） | **PASS**（`JUMP/跳躍`、`WEAPON SELECT/換槍`、`ACTION/互動`、`FIRE WEAPON/開火`） |
| `MULTI PLAY` 与标题栏旁注压红框 | `MODE_BAR_RIGHT` 范围过窄且缺少 192px 短框分支 | 扩展 `y=58..246` 至 `x=440` 并新增 `MODE_BAR_SHORT`（`x=424`） | **PASS**（[MultiPlay](images/MultiPlay_daikatana-000.png)） |
| `OPTION` 子页 3 处微重叠 | `反自由` 触及 `>` 箭头，`無/式` 偏近右侧，`小` 触及滑条边框 | 调整 `dx` 与 `MIN` 为 `MODE_BELOW` | **PASS**（[Opt_Stick](images/Opt_Stick_daikatana-000.png)、[Opt_Cursor](images/Opt_Cursor_daikatana-000.png)、[Opt_StatusBar](images/Opt_StatusBar_daikatana-000.png)） |

## 2. MAME 0.289 检查结果（诚实说明）
- 结果：**无法启动（退出码 1）**，本机 `MAME\roms\` 为空，缺失 BIOS：`pifntsc.bin`、`normpnt.rom`、`normslp.rom`。

## 3. Mupen64Plus 2.6.0 无头回归测试（`Glide64mk2` + `RSP-HLE` + `DynaRec`）

| 测试项 | 覆盖范围 | 结果 | 备注 |
| --- | --- | --- | --- |
| 启动与扩展卡 / 记忆卡提示 | `Boot_ExpPak`（2 帧）、`Boot_NoPak` | **PASS** | `已檢測到內存擴展卡` + `(A) 確定` 与 `WARNING 警告 / 未檢測到記憶卡` 清晰 |
| 主菜单与多人模式 | `MainSelect`、`MultiPlay` | **PASS**（1.9–2.0s） | 全部红框外对齐，1:1 锐利暖金旁注 |
| 全部 4 名角色选择 | `CharSel_0..3` | **4 / 4 PASS** | 宮本宏 / 蘇帕弗萊 / 美紀子 / 三島影 + 5 项属性全检 |
| **全部 7 个 `OPTION` 子页** | `Sound`, `Stick`, `AutoWpn`, `Cursor`, `StatusBar`, `Video`, `Bright` | **7 / 7 PASS** | 修正测试桩 hook 至 `0x8022DFBC` 后逐页实拍核验，全部零重叠 |
| 手柄按键设置（`BtnConfig`） | 完整初始化 `sub_80231E1C()` | **PASS** | 左右两侧全部汉化完成，312×312 手柄图清晰无遮挡 |
| **全部 17 关 `StageName`** | `0-0..0-3`, `1-0..1-3`, `2-0..2-3`, `3-0..3-4` | **17 / 17 PASS**（289–327 KB） | 抽检 `MARSH` / `ACROPOLIS` / `KING GHARROTH'S CASTLE` / `NUCLEAR REACTOR CHAMBER` 全部清晰 |
| **11 段跨四章关键过场（正确入口 `0x8022EF24`）** | `Demo 00, 03, 05, 10, 16, 22, 31, 34, 38, 41, 43` | **11 / 11 PASS**（`rc=0`） | 实拍核验白/金/绿/蓝/紫红 5 色说话人字幕、旧字形与 `ZhengGeDianHei-16` 补字无错乱 |
| 3D `Game` 实机关卡与全程手动通关 | `Ep1M1..Ep4M5` | **未完成全程手工通关（诚实边界）** | 本轮 `capture_game_3d.py` 仅退出 `StageName` 首帧未清 `0xC0000`；仓库已附完整五章攻略 [guide/详细攻略_大刀_N64.html](../guide/详细攻略_大刀_N64.html) 供实机通关检验 |

## 4. MiSTer FPGA 实机短测（`N64_20260726.rbf` + `MiSTerClaw v0.8.1`）

- 此前对 **`v3.0`**（核心 Hook 同源）已在实体 MiSTer FPGA 完成冷启动短测：
  - `t+06s`（[mister_n64_boot.png](images/mister_n64_boot.png)）：版权画面正常；
  - `t+16s` / `t+28s`（[mister_n64_exppak.png](images/mister_n64_exppak.png)）：扩展卡检测与 `(A) 確定` 清晰稳定。
- 本次 **`v3.1`** 新增内容（`side_label_hook.py` 简化与 `0x32C6D0` 手柄图重定位）已在 `Mupen64Plus 2.6.0` 全检通过，尚未在 MiSTer 上单独复测 `BtnConfig`。

---

# QA 测试报告 (`v3.4` 实验版 / Pre-release)

被测 ROM：`Daikatana_JP_zh_v3.4.z64`（SHA-256 `eca77d158d31004628783e0aee69340f211b001b96c2973ce9c82835f273b7bf`，CRC `8FBF5D66 / 598C6411`，PJ64 RDB 键 `[8FBF5D66-598C6411-C:4A]`）。
对应 IPS：`patch/Daikatana_JP_zh_v3.4.ips`（`333,545 B`，`444` records，SHA-256 `022737956809f57f3b3897cd630ba6905fa4d707898e9a4edccf86c12e34c1b6`，从干净日版 `.n64` 经 V64→Z64 独立重建往返逐字节一致）。

## 5. `v3.4` 实测覆盖矩阵（严格区分自然输入与调试直跳）

| 测试项 | 方法 | 结果 | 证据与备注 |
| --- | --- | --- | --- |
| **34/34 逐场过场抽样** | 调试覆盖层直跳（`Demo 00..33`） | **34 / 34 PASS**（`rc=0`） | `12/12` 高风险（含 `Demo 19/25/31` 多帧探针）[demos_sampled](images/v34_demos_sampled_grid.png) + `22/22` 其余 [demos_remaining22](images/v34_demos_remaining22_grid.png) |
| **18/18 关卡 3D** | 调试覆盖层直跳（`Ep1M1..Ep4M6`） | **18 / 18 PASS**（`rc=0`） | [v34_all18_3d_grid.png](images/v34_all18_3d_grid.png) |
| **6/6 关键菜单** | 独立调试测试 | **6 / 6 PASS**（`rc=0`） | `Boot_ExpPak`（注：该帧落在 Kemco Logo）、`MultiPlay`、`Opt_Stick`、`BtnConfig`、`Stage_Ep4M5`、`Stage_Ep4M6` [v34_menus_grid.png](images/v34_menus_grid.png) |
| **隔离真实 `ContPak` 存读往返** | 真实宿主 `SendInput` + 无头 `input-script` 插件（零改 ROM、隔离 `.mpk`） | **PASS** | 修复 `v3.3` [溢出图](images/v34_contpak_before_v33.png) → `v3.4` [对齐图](images/v34_contpak_after.png)；无头往返对照 [sheet](images/v34_headless_saveload_sheet.png) |
| **`4MB`（无扩展卡）进关与暂停** | `DisableExtraMem=True` 自然输入 | **PASS** | `MainSelect -> StageName MARSH -> 3D Ep1M1 -> Pause Menu` |
| **拾取/技能横幅（继承自 `v3.3`）** | `sub_80243534` debug 触发 + 真实零金手指拾取 `Ion Blaster` | **9 / 9 PASS** | [v34_pickup_banners_grid.png](images/v34_pickup_banners_grid.png) |
| **`Ep1M1` 闭环导航与原盘一致性** | `mupen64plus-input-live` 零改 ROM、零金手指 | **一致（未通关）** | `Ion Blaster` 拾取 `p=2222` 完全同步；自动切枪 `p=2562` 完全同步；开关 `p=2924 vs 2926` / 解锁 `p=3144 vs 3142`；同盲冲战斗路线 `clean_jp` 死于 `wi=118/206`、`v3.4` 对照局死于 `wi=82/206` |
| **静态 ROM/RDRAM 与 `4MB` 安全审计** | 自动断言与反汇编 | **PASS** | `SL ROM 0xFB0000..0xFB1800` 纯 32 位 `lw` 拷贝；所有新增 RDRAM 均 `< 0x80400000` 且互不重叠 |

## 6. 诚实未覆盖与已知限制（不夸大）

- **未自然全通关**：18 关纯手工零金手指全程通关尚未完成。
- **MiSTer FPGA 屏黑未实证**：通过 `SSH + .mgl + uinput` 远程抓图路径在 `v3.0` 与 `v3.2` 上均产出相同 `20,637 B` 纯黑 `1080×1451` PNG；`v3.4` 尚未在接显示器/采集卡的 MiSTer 实机上现场验证。
- **非零 `EXP` 的 `ContPak` 读档截图未视觉提交**：调试存桩停在未提交 Slot 0 状态；静态检查确认 `POWER   :%d  EXP:%3d` 在 `EXP=0..999` 严格定宽 `19` 字符。
- **MAME 0.289 未运行测试**：本机缺少 `pifntsc.bin`、`normpnt.rom`、`normslp.rom`。
- 机器可读汇总：[data/qa_report_v3.4.json](../data/qa_report_v3.4.json)。
