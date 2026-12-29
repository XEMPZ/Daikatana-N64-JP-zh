# QA 测试报告 (`v3.0`)

被测 ROM：`Daikatana_JP_zh_v3.0.z64`（SHA-256 `3a39fb22eead672dd7534fb82a6baf61bbe8e2f470bec2a720be072530322e91`，CRC `8C377166 / BF46F845`）。

## 1. MAME 0.289 检查结果（诚实说明）
- 命令：`mame.exe n64 -cart Daikatana_JP_zh_v3.0.z64 -video none -sound none -seconds_to_run 10 -nothrottle`
- 结果：**无法启动（退出码 1）**，缺失 BIOS：`pifntsc.bin`、`normpnt.rom`、`normslp.rom`（`MAME\roms\` 为空）。故未在 MAME 中运行。

## 2. Mupen64Plus 2.6.0 无头回归测试（`Glide64mk2` + `RSP-HLE` + `DynaRec`）

| 测试项 | 覆盖范围 | 结果 | 备注 |
| --- | --- | --- | --- |
| 启动与扩展卡提示 | `Boot_ExpPak`（frame 900） | **PASS** | `已檢測到內存擴展卡。 / 如需啓用高畫質模式， / 請在設置菜單中選擇。` + `(A) 確定` 清晰无杂点 |
| 主菜单与滚动提示条 | `MainSelect`（frame 160） | **PASS** | 5 项英文金属字与底条原样保留，右侧 `單人/多人/設定/讀檔/存檔` 垂直对齐、选中暖金/未选暗金随状态切换 |
| 记忆卡入口 | `ContPak`（frame 140） | **PASS**（224 KB） | 截图抓到开场 `DAIKATANA` 标题图（`(A) 確定` 已显示） |
| **全部 17 关 `StageName`** | `0-0..0-3`, `1-0..1-3`, `2-0..2-3`, `3-0..3-4` | **17 / 17 PASS**（每张 289~326 KB） | 抽检 `MARSH` / `ACROPOLIS` / `KING GHARROTH'S CASTLE` / `NUCLEAR REACTOR CHAMBER` 均原样保留，`EPISODE X 章` 与 `第X關 ...` 清晰 |
| 3D `Game` 直跳测试 | `0-0`, `1-0`, `2-0`, `3-0`, `3-4` | **未通过（测试桩限制）** | 直接绕过 `StageName` 进入 `0x8022DD80` 导致缺少初始化而超时；需从 `StageName` 正常按键进入 |
| 10 段关键过场字幕 | `Demo 00, 03, 05, 16, 31, 34, 38, 41, 43, 44` | **8 / 10 PASS** | `Demo 03/05/16/31/34/38/41/43` 全部 `rc=0` 且画面非空；实拍核验 `Demo 05/16/38/43` 繁体旧字形与说话人配色无错字。<br>`Demo 00` 已抓到 2 张有效帧（155 KB / 189 KB），仅第 3 帧（frame 5800）超出 45s 超时。<br>`Demo 44` 本身为空过场脚本（1 空块，972 B 黑屏） |

> 注：本项目**未完成**全流程从头到尾的手工通关测试，也未在仓库中找到 Daikatana N64 流程攻略；上述结果为自动化引导跳转与实拍截图回归验证。

## 3. MiSTer FPGA 实机短测（`N64_20260726.rbf` + `MiSTerClaw v0.8.1`）

- 连接方式：本地 SSH 密钥隧道至 `192.168.137.2`，`misterclaw` 仅绑定设备 `127.0.0.1:9900`，测试后已切回 `MENU` 并关闭进程。
- 测试路径：隔离目录 `/media/fat/games/N64/DOT_QA_Daikatana_v3/Daikatana_JP_zh_v3.0.z64`（SHA-256 核验一致）。
- 结果：**冷启动通过**：
  - `t+06s`（[mister_n64_boot.png](images/mister_n64_boot.png)，22,959 B）：正常显示 `ION STORM and DAIKATANA ... LICENSED BY NINTENDO`；
  - `t+16s` / `t+28s`（[mister_n64_exppak.png](images/mister_n64_exppak.png)，25,731 B）：扩展卡检测成功，清晰显示 `已檢測到內存擴展卡。 / 如需啓用高畫質模式， / 請在設置菜單中選擇。` 及 `(A) 確定`。
- 边界说明：本次仅作短启动实机核验，未进行 MiSTer 上长流程按键操作或通关测试。
