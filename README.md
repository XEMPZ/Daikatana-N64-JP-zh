# John Romero's Daikatana (JP, N64) 中文汉化补丁、攻略与研发交接包

本项目为 N64 日版《大刀》（`John Romero's Daikatana (Japan)`）的爱好者汉化研究、补丁与攻略仓库。**不包含任何原版游戏 ROM、已打补丁 ROM、BIOS 或 Windows 专有字体。** 请自备合法持有的干净日版 ROM 应用 IPS 补丁。

> **2026-12-31 实机兼容性更新：v3.7（WB2R2）已通过用户 MiSTer 冷启动及游戏内高/低画质菜单短测。** 修复 v3.6 缓存错误导致的标题黑屏、低画质旁注碎裂与高画质扁字越界。早期 SC64 玩家复现的是旧版，修正版仍待 SC64 复测，不宣称全通关。见 [修复报告](research_archive/hardware_fix_20261231/README.md)。

## 版本选择

| 版本 | 特色 | 补丁文件 | Project64 RDB 键 |
| --- | --- | --- | --- |
| **`v3.7`（最新推荐，MiSTer 实测）** | 修复实机开场黑屏；修复游戏内低/高画质菜单中文旁注，保留 v3.6 全部剧情汉化。 | [patch/Daikatana_JP_zh_v3.7.ips](patch/Daikatana_JP_zh_v3.7.ips) | [DA9A9482-FFC392BD-C:4A] |
| `v3.6`（历史版，实机黑屏） | **在 `v3.4` 基础上补全翻译全部 `10` 个关卡内嵌剧情包（`Ep1M1..Ep4M2`，`121` 条，消除 `Ep1M1` 机枪房等全关乱码，字库 `1,237` 字）、根治 `CACHE_SLOTS` 被导入覆盖回 `64` 导致 `Pause`/`OPTION`/`BUTTON CONFIG` 左半边/`MainSelect` 中文消失的致命 Bug（锁定 `48` 槽 + 硬性二进制断言）、`SLOW`/`FAST` 移至滑块下方居中** | [patch/Daikatana_JP_zh_v3.6.ips](patch/Daikatana_JP_zh_v3.6.ips) | `[DA9A97FA-01AFD0BA-C:4A]` |
| `v3.4`（实验存档） | 扩容 `6 KB` 实机安全 RDRAM 旁注区、补齐 8 类拾取/技能横幅后缀匹配、修复低分渲染同步与 `Ep4M6` 关名、修复 `ContPak` 读档 `POWER/EXP` 溢出（**存在 `CACHE_SLOTS=64` 覆写表头与 10 个关卡内嵌剧情包未译 Bug，请改用 `v3.7`**） | [patch/Daikatana_JP_zh_v3.4.ips](patch/Daikatana_JP_zh_v3.4.ips) | `[8FBF5D66-598C6411-C:4A]` |
| `v3.1`（历史稳定） | 完整汉化 `312×312` 手柄按键图（右侧 6 处暖金繁中说明 + 左侧 4 项动态键位正下方居中）、修复 `0.75×` 缩放花字（1:1 原生 `16px` 混排）、红框外对齐与 `OPTION` 排版精修 | [patch/Daikatana_JP_zh_v3.1.ips](patch/Daikatana_JP_zh_v3.1.ips) | `[8FBF4E66-BEED3D6B-C:4A]` |
| `v3.0` | 繁体旧字形首版（保留英文 UI 与 17 关 Logo + 旁注小字，6 个非 JIS 口语缺字书面化清零） | [patch/Daikatana_JP_zh_v3.0.ips](patch/Daikatana_JP_zh_v3.0.ips) | `[8C377166-BF46F845-C:4A]` |
| `v2.0` | 全简体中文（`SimSun2.TTC`），替换全部 UI、提示贴图与 17 关 Logo，突破 960 字过场字库上限（6,144 字） | [patch/Daikatana_JP_zh_v2.0.ips](patch/Daikatana_JP_zh_v2.0.ips) | `[7A59EE37-5B1051B9-C:4A]` |
| `v1.1` | 仅 UI 简体基线版 | [patch/Daikatana_JP_zh_v1.1.ips](patch/Daikatana_JP_zh_v1.1.ips) | `[40E96B66-3FD7F4B8-C:4A]` |

## 预览（`v3.6` 关键修复验证）

| 自然按键遍历对照：`v3.4`（上排全丢） vs `v3.6`（下排全留） | Steam RetroArch 核心 `v3.6` 实测（含 `Ep1M1[05]` 机枪房） | 全部 `10/10` 关卡内嵌剧情包（`121` 条） |
| --- | --- | --- |
| ![v34_vs_v36](docs/images/v34_vs_v36_PROOF.png) | ![RA_v36](docs/images/ra_ab_v34_vs_v36.png) | ![All10Msgs](docs/images/v35_all10_ingame_msgs_grid.png) |

| `Pause`/`OPTION` 与 `SLOW/FAST` 矩阵 | `Demo 00` 原盘 vs `GLideN64` 过扫描对照 | 全部 9 类拾取/技能横幅 |
| --- | --- | --- |
| ![PauseOpt](docs/images/v35_pause_opt_matrix.png) | ![ReproRA](docs/images/repro_ra_sheet.png) | ![PickupBanners](docs/images/v34_pickup_banners_grid.png) |

> **`v3.6` 说明**：`v3.6` 未重新录制演示视频（Release `v3.1` 保留历史 5 分钟展示视频）。`v3.5` 构建时仍受 `CACHE_SLOTS=64` 导入顺序 Bug 影响，故未单独发布补丁，仅保留 `data/build_report_v3.5.json` 供回溯；请直接使用最新 **`v3.7`**。`Demo 00` 底部闪烁细条已用未修改原盘实证为原游戏 + `GLideN64` 过扫描边界未清屏所致（非汉化引入），在 RetroArch 将 `mupen64plus-OverscanBottom` 调至 `6`～`8` px 即可消除。详见 [QA 报告](docs/QA_REPORT.md) 与 [已知问题](docs/KNOWN_ISSUES.md)。

## 预览（`v3.4` 存档验证）

| `ContPak` 读档修复前（`v3.3` 溢出并错标 `EXP`） | `ContPak` 读档修复后（`v3.4` 红框内精准对齐） | 全部 9 类拾取/技能横幅（`v3.3+`） |
| --- | --- | --- |
| ![ContPakBefore](docs/images/v34_contpak_before_v33.png) | ![ContPakAfter](docs/images/v34_contpak_after.png) | ![PickupBanners](docs/images/v34_pickup_banners_grid.png) |

| 零改 ROM 无头 `.mpk` 存读往返对照 | `18/18` 关卡调试直跳抽检 | `6/6` 关键菜单调试直跳抽检 |
| --- | --- | --- |
| ![SaveLoadRoundtrip](docs/images/v34_headless_saveload_sheet.png) | ![All18Stages](docs/images/v34_all18_3d_grid.png) | ![MenusGrid](docs/images/v34_menus_grid.png) |

> **`v3.4` 实验版边界说明**：已完成 **`34/34`** 逐场过场抽样（`12/12` 高风险 + `22/22` 其余，`Demo 00..33` 调试直跳）、**`18/18`** 关卡调试直跳、**`6/6`** 菜单独立调试测试、隔离真实 `ContPak` `.mpk` 存读往返、**`4MB`（无扩展卡）进关与暂停菜单**实测。**尚未自然零金手指全通关**；**MiSTer FPGA 远程抓图屏黑原因未实证**（未在 HDMI/采集卡现场复测 `v3.4`），详见 [QA 报告](docs/QA_REPORT.md) 与 [已知问题](docs/KNOWN_ISSUES.md)。

## 预览（`v3.1` 稳定版）

| 手柄按键说明（`v3.1` 完整汉化） | 主菜单（1:1 原生 16px 暖金旁注） | 过场字幕（旧字形混排） |
| --- | --- | --- |
| ![BtnConfig](docs/images/BtnConfig_daikatana-000.png) | ![MainSelect](docs/images/MainSelect_daikatana-000.png) | ![Demo31](docs/images/Demo_31_daikatana-001.png) |

| 关卡标题（原版 Logo + 旁注） | 设置菜单（`OPTION` 零重叠精修） | 结局过场（紫红旁白） |
| --- | --- | --- |
| ![Stage](docs/images/Stage_2_3_daikatana-000.png) | ![OptStick](docs/images/Opt_Stick_daikatana-000.png) | ![Demo43](docs/images/Demo_43_daikatana-001.png) |

## 应用补丁

自动支持 V64（`.n64`，`37 80 40 12`，SHA-256 `6b0078ecf8b0db689b0d300c68ae3ca2ecee52088b2b7dc9b9c98bbe7916c261`）与 Z64（`.z64`，`80 37 12 40`，SHA-256 `d733debf3a38c643127d58e84b086f44948bd630bf6449030db8cea1ca51abf8`）字节序，校验原盘 SHA-256 且不修改原文件：

```powershell
# 默认应用最新推荐版 v3.7（也可指定 --version v3.4 / v3.1）
python patch/apply_patch.py "你的干净日版ROM.n64" --version v3.7
```

仅校验不写出 ROM 时加 `--verify`。在 **Project64 3.0** 中运行前，请在 `Config/Project64.rdb` 中添加对应版本条目并设置 `Linking=Off`（详见 [已知问题](docs/KNOWN_ISSUES.md)）。

## 5 分钟发布展示视频

Release **`v3.1`** 附件中包含 `Daikatana_JP_zh_v3.1_showcase_5min.mp4`（`1280×720` `30fps` H.264，含标题、实机、全部菜单与设置子页、手柄图前后对比、全部 17 关 Logo、11 段跨四章剧情过场、字体横评及原创环境合成配乐）。

## 攻略与文档

- [详细图文攻略（单文件离线 HTML，带左侧悬浮目录）](guide/详细攻略_大刀_N64.html)（Markdown 源稿：[guide/详细攻略_大刀_N64.md](guide/详细攻略_大刀_N64.md)，中英日词表：[guide/名词对照.txt](guide/名词对照.txt)）
- [技术报告](docs/TECHNICAL_REPORT.md) — 资源架构、3 套 MIPS Hook 详解、JIS/旧字形审计与字体对比数据
- [QA 测试报告](docs/QA_REPORT.md) — Mupen64Plus 无头回归、手柄/菜单全检、MAME 检查与 MiSTer FPGA 实机短测结果
- [工程交接地图](docs/PROJECT_MAP.md) — 源码结构与常见修改入口（供玩家自行修 Bug / 改译文）
- [已知问题](docs/KNOWN_ISSUES.md) — 模拟器设置与当前限制

## 许可证（MITNC-1.0）

本项目原创代码、构建脚本、译文 JSON、攻略整理、差分补丁与技术文档采用 **[MIT + NO CLAUDE License (MITNC-1.0)](LICENSE)**（详见 [LICENSE-NOTICE.txt](LICENSE-NOTICE.txt)）。

第三方权利声明：原作游戏内容与商标归原权利人所有；`MS Gothic` 属微软专有字体（未随仓分发）；补字参考字体 `ZhengGeDianHei-16`（`yzdnn/ZhengGeDianHei-16` v1.1.0）采用 `SIL OFL-1.1`（未随仓分发，自行重建时请按需下载）。
