# John Romero's Daikatana (JP, N64) 中文汉化补丁、攻略与研发交接包

本项目为 N64 日版《大刀》（`John Romero's Daikatana (Japan)`）的爱好者汉化研究、补丁与攻略仓库。**不包含任何原版游戏 ROM、已打补丁 ROM、BIOS 或 Windows 专有字体。** 请自备合法持有的干净日版 ROM 应用 IPS 补丁。

## 版本选择

| 版本 | 特色 | 补丁文件 | Project64 RDB 键 |
| --- | --- | --- | --- |
| **`v3.1`（推荐）** | **完整汉化 `312×312` 手柄按键图**（右侧 6 处暖金繁中说明 + 左侧 4 项动态键位正下方居中）、**修复 `0.75×` 缩放花字（改用 1:1 原生 `16px` `MS Gothic EBLC` + `ZhengGeDianHei-16` 混排）**、红框外对齐与 `OPTION` 排版精修 | [patch/Daikatana_JP_zh_v3.1.ips](patch/Daikatana_JP_zh_v3.1.ips) | `[8FBF4E66-BEED3D6B-C:4A]` |
| `v3.0` | 繁体旧字形首版（保留英文 UI 与 17 关 Logo + 旁注小字，6 个非 JIS 口语缺字书面化清零） | [patch/Daikatana_JP_zh_v3.0.ips](patch/Daikatana_JP_zh_v3.0.ips) | `[8C377166-BF46F845-C:4A]` |
| `v2.0` | 全简体中文（`SimSun2.TTC`），替换全部 UI、提示贴图与 17 关 Logo，突破 960 字过场字库上限（6,144 字） | [patch/Daikatana_JP_zh_v2.0.ips](patch/Daikatana_JP_zh_v2.0.ips) | `[7A59EE37-5B1051B9-C:4A]` |
| `v1.1` | 仅 UI 简体基线版 | [patch/Daikatana_JP_zh_v1.1.ips](patch/Daikatana_JP_zh_v1.1.ips) | `[40E96B66-3FD7F4B8-C:4A]` |

## 预览（`v3.1`）

| 手柄按键说明（`v3.1` 完整汉化） | 主菜单（1:1 原生 16px 暖金旁注） | 过场字幕（旧字形混排） |
| --- | --- | --- |
| ![BtnConfig](docs/images/BtnConfig_daikatana-000.png) | ![MainSelect](docs/images/MainSelect_daikatana-000.png) | ![Demo31](docs/images/Demo_31_daikatana-001.png) |

| 关卡标题（原版 Logo + 旁注） | 设置菜单（`OPTION` 零重叠精修） | 结局过场（紫红旁白） |
| --- | --- | --- |
| ![Stage](docs/images/Stage_2_3_daikatana-000.png) | ![OptStick](docs/images/Opt_Stick_daikatana-000.png) | ![Demo43](docs/images/Demo_43_daikatana-001.png) |

## 应用补丁

自动支持 V64（`.n64`，`37 80 40 12`）与 Z64（`.z64`，`80 37 12 40`）字节序，校验原盘 SHA-256（`d733debf3a38c643127d58e84b086f44948bd630bf6449030db8cea1ca51abf8`）且不修改原文件：

```powershell
python patch/apply_patch.py "你的干净日版ROM.n64" --version v3.1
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
