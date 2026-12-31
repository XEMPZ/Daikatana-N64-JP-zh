# Known Issues & Limitations

1. **Project64 3.0 报 `Fatal Error: Stopping emulation` 或黑屏**
   - **原因**：补丁后 ROM 的 CRC 变更，Project64 找不到内置 `[9D7E3C4B-E60F4A6C-C:4A]` 条目，未启用 `Linking=Off`。
   - **解决**：关闭 Project64 后，在 `Config\Project64.rdb` 中添加对应版本条目（并删除旧的 `Config\Project64.cache3`）：
     - `v3.7`（最新推荐）：`[DA9A9482-FFC392BD-C:4A]`
     - `v3.6`（历史版）：`[DA9A97FA-01AFD0BA-C:4A]`
     - `v3.4`（实验存档）：`[8FBF5D66-598C6411-C:4A]`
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

2. **RetroArch（`GLideN64`）演示模式 `Demo 00` 底部闪烁细条 / 过场右下角残影**
   - **`Demo 00` 底部闪烁细条**：已用未修改原版日版 ROM 与汉化版对照实证——`GLideN64` 下两者均在 `y=469..473` 出现完全相同的未清屏残影（`max=64`），而 `Glide64mk2` 与周期精确的 `angrylion-plus` 下原盘均为纯黑（`0`）。属原游戏 + `GLideN64` 过扫描边界问题，**非汉化引入**。在 RetroArch `Mupen64Plus-Next` 核心选项中，将 `mupen64plus-OverscanBottom` 调至 `6`～`8` px 即可消除。
   - **过场右下角残影绿字闪烁**：原版在 `MainSelect` 底部滚动提示条切入 `Demo` 后，部分帧未清屏底层边角，在 `GLideN64` 双缓冲交换下会出现残留像素闪烁；`Mupen64Plus`（`Glide64mk2`）下未复现。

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

8. **`v3.6` / `v3.4` 诚实边界与已知局限**
   - **`v3.6` 已修复 `v3.3`/`v3.4`/早期 `v3.5` 的两项严重缺陷**：（a）`10` 个关卡内嵌剧情包（`121` 条，含 `Ep1M1` 机枪房乱码）未翻译；（b）Python 导入顺序导致 `CACHE_SLOTS` 被覆盖回 `64`，在浏览超过 48 个不重复汉字后覆写 `0x80183800` 旁注表头，使 `BUTTON CONFIG` 左半边、主菜单、游戏内 `Pause` / `OPTION` 全部丢失中文。旧版 `v3.4` 仅作历史存档保留。
   - **历史 v3.6 原生 `240p` 缩放局限（v3.7 改善）**：低分 `320×240` 模式下的游戏内暂停/`OPTION` 旁注采用 `0.5×` 最近邻缩放，在 `angrylion-plus` 原生 `240p` 输出下笔画偏糊（实测 `0.75×` 会与游戏内 `OPTION` 顶部 4 行重叠，故保持 `0.5×`；在 `GLideN64`/`Glide64mk2`/`Rice` 高分缩放下清晰无重叠）。
   - **未自然全通关**：`34/34` 过场与 `18/18` 关卡已通过调试直跳抽检，`Ep1M1` 已通过零金手指闭环导航与原盘一致性对照，但尚未完成 18 关纯手工自然全通关。
   - **旧版 MiSTer FPGA 标题转主菜单黑屏（v3.7 已修复）**：2026-12-30 冷重启后原盘正常，现场观察汉化 v3.6/v3.3 在标题按 A 后黑屏，未按 A 时吸引动画正常播放。原盘/v3.6/仅旁注初始化旁路版均通过纯解释器/CXD4/Angrylion 的主菜单测试；2026-12-31 SC64 玩家独立复现，MiSTer 旁路诊断版、WB2 和 WB2R2 均经用户验证。v3.7 修正错误 D-cache 调用及双画质旁注。SC64 新版待复测。见 [修复报告](../research_archive/hardware_fix_20261231/README.md)。
   - **非零 `EXP` 的 `ContPak` 读档实拍待补**：静态检查已证实 `POWER   :%d  EXP:%3d` 全范围定宽 `19` 字符，但尚无真实战斗升级后的非零 `EXP` 存读档截图。
