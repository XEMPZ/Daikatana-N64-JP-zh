# John Romero's Daikatana (JP, N64) 中文汉化补丁与研发交接包

本项目为 N64 日版《大刀》（`John Romero's Daikatana (Japan)`）的爱好者汉化研究与补丁仓库。**不包含任何原版游戏 ROM、已打补丁 ROM、BIOS 或 Windows 专有字体。** 请自备合法持有的干净日版 ROM 应用 IPS 补丁。

## 版本选择

| 版本 | 特色 | 补丁文件 | Project64 RDB 键 |
| --- | --- | --- | --- |
| **`v3.0`（推荐）** | **繁体旧字形**（`MS Gothic` 原生 16px 点阵 + `ZhengGeDianHei-16` 混排）、**英文 UI 与 17 关美术 Logo 原样保留 + 暖金繁体小字旁注**、6 个日文完全缺失的口语字书面化清零 | [patch/Daikatana_JP_zh_v3.0.ips](patch/Daikatana_JP_zh_v3.0.ips) | `[8C377166-BF46F845-C:4A]` |
| `v2.0` | 全简体中文（`SimSun2.TTC`），替换全部 UI、提示贴图与 17 关 Logo，突破 960 字过场字库上限（6,144 字） | [patch/Daikatana_JP_zh_v2.0.ips](patch/Daikatana_JP_zh_v2.0.ips) | `[7A59EE37-5B1051B9-C:4A]` |
| `v1.1` | 仅 UI 简体基线版 | [patch/Daikatana_JP_zh_v1.1.ips](patch/Daikatana_JP_zh_v1.1.ips) | `[40E96B66-3FD7F4B8-C:4A]` |

## 预览（`v3.0`）

| 主菜单（英文原样 + 繁体小注） | 关卡标题（原版 Logo + 旁注） | 过场字幕（旧字形混排） |
| --- | --- | --- |
| ![MainSelect](docs/images/MainSelect_daikatana-000.png) | ![Stage](docs/images/Stage_2_3_daikatana-000.png) | ![Demo16](docs/images/Demo_16_daikatana-001.png) |

## 应用补丁

自动支持 V64（`.n64`，`37 80 40 12`）与 Z64（`.z64`，`80 37 12 40`）字节序，校验原盘 SHA-256（`d733debf3a38c643127d58e84b086f44948bd630bf6449030db8cea1ca51abf8`）且不修改原文件：

```powershell
python patch/apply_patch.py "你的干净日版ROM.n64" --version v3.0
```

仅校验不写出 ROM 时加 `--verify`。在 **Project64 3.0** 中运行前，请在 `Config/Project64.rdb` 中添加对应版本条目并设置 `Linking=Off`（详见 [已知问题](docs/KNOWN_ISSUES.md)）。

## 文档与交接资料

- [技术报告](docs/TECHNICAL_REPORT.md) — 资源架构、3 套 MIPS Hook 详解、JIS/旧字形审计与字体对比数据
- [QA 测试报告](docs/QA_REPORT.md) — Mupen64Plus 无头回归、MAME 检查与 MiSTer FPGA 实机短测结果
- [工程交接地图](docs/PROJECT_MAP.md) — 源码结构与常见修改入口（供玩家自行修 Bug / 改译文）
- [已知问题](docs/KNOWN_ISSUES.md) — 模拟器设置与当前限制

## 许可证（MITNC-1.0）

本项目原创代码、构建脚本、译文 JSON、差分补丁与技术文档采用 **[MIT + NO CLAUDE License (MITNC-1.0)](LICENSE)**（详见 [LICENSE-NOTICE.txt](LICENSE-NOTICE.txt)）。

第三方权利声明：原作游戏内容与商标归原权利人所有；`MS Gothic` 属微软专有字体（未随仓分发）；补字参考字体 `ZhengGeDianHei-16`（`yzdnn/ZhengGeDianHei-16` v1.1.0）采用 `SIL OFL-1.1`（未随仓分发，自行重建时请按需下载）。
