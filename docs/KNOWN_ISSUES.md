# Known Issues & Limitations

1. **Project64 3.0 报 `Fatal Error: Stopping emulation` 或黑屏**
   - **原因**：补丁后 ROM 的 CRC 变更，Project64 找不到内置 `[9D7E3C4B-E60F4A6C-C:4A]` 条目，未启用 `Linking=Off`。
   - **解决**：关闭 Project64 后，在 `Config\Project64.rdb` 中添加对应版本条目（并删除旧的 `Config\Project64.cache3`）：
     - `v3.4`（实验版）：`[8FBF5D66-598C6411-C:4A]`
     - `v3.1`（稳定推荐）：`[8FBF4E66-BEED3D6B-C:4A]`
     - `v3.0`：`[8C377166-BF46F845-C:4A]`
     - `v2.0`：`[7A59EE37-5B1051B9-C:4A]`
     - `v1.1`：`[40E96B66-3FD7F4B8-C:4A]`
     内容均需包含：
     ```ini
     Internal Name=DAIKATANA
     Status=Compatible
     32bit=Yes
     Clear Frame=2
     Linking=Off
     ```

2. **Project64（`GLideN64`）过场动画右下角残影绿字闪烁**
   - 原版在 `MainSelect` 底部滚动提示条切入 `Demo` 后，部分帧未清屏底层边角，在 `GLideN64` 双缓冲交换下会出现残留像素闪烁；`Mupen64Plus`（`Glide64mk2`）下未复现。

3. **MAME 0.289 `n64` 驱动未运行测试**
   - 本机 `MAME\roms\` 缺少 `pifntsc.bin`、`normpnt.rom`、`normslp.rom`，无法启动 MAME `n64` 机器；自动化测试在 `Mupen64Plus 2.6.0` 完成，实机短测在 MiSTer FPGA（`N64_20260726.rbf`）完成（`v3.0` 冷启动验证）。

4. **全流程人工 FPS 通关尚未完成**
   - 自动化测试已覆盖启动/扩展卡/记忆卡、主菜单、多人模式、全部 4 角色、全部 7 个 `OPTION` 子页、完整汉化的手柄按键图 `BtnConfig`、全部 17 关 `StageName` 与 11 段跨四章 `Demo` 过场动画，但尚未进行 17 关从头到尾的纯手工 FPS 游玩通关。仓库 `guide/` 目录已随仓提供五章图文攻略，欢迎玩家实机通关后反馈 Bug。

5. **`OPTION` 界面中 `BRIGHTNESS` 页 3D 宫本宏模型与右侧旁注轻微重叠**
   - 原版 `BRIGHTNESS` 页右侧固定站立实时光照预览的 3D 宫本宏模型，会短暂遮挡 `靈敏度` / `自動切槍` 右侧旁注（不影响设置操作）。

6. **字体授权说明**
   - 本仓库**不包含** Windows 专有字体（`msgothic.ttc`、`SimSun2.TTC`）及原版游戏提取的字库二进制。重新构建 `v3.1` 时需本机自带 `C:\Windows\Fonts\msgothic.ttc`，并自行下载 `ZhengGeDianHei-16.ttf`（`yzdnn/ZhengGeDianHei-16` v1.1.0，SIL OFL-1.1）。

7. **日文/繁中混排说明**
   - `Demo` 中仍有 10 个日文码位缺失但繁体存在异码对的汉字（`值 偷 內 查 歲 污 產 篡 絕 說`），以及 58 个 `MS Gothic` 无 16px 内嵌点阵的字，均已由 `ZhengGeDianHei-16` 无缝补齐。
   - `v3.1` / `v3.4` 的 `STATUS BAR VISIBILITY` 右侧旁注为控制不压金属边框已精简为 `狀態`。

8. **`v3.4` 实验版新增说明（诚实边界）**
   - **未自然全通关**：`34/34` 过场与 `18/18` 关卡已通过调试直跳抽检，`Ep1M1` 已通过零金手指闭环导航与原盘一致性对照，但尚未完成 18 关纯手工自然全通关。
   - **MiSTer FPGA 屏黑未实证**：远程 `SSH + .mgl + uinput` 抓图在 `v3.0` / `v3.2` 上均返回 `20,637 B` 纯黑 PNG；`v3.4` 尚未接 HDMI/采集卡现场实测。
   - **非零 `EXP` 的 `ContPak` 读档实拍待补**：静态检查已证实 `POWER   :%d  EXP:%3d` 全范围定宽 `19` 字符，但尚无真实战斗升级后的非零 `EXP` 存读档截图。
