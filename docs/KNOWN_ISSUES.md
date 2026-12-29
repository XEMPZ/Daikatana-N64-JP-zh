# Known Issues & Limitations

1. **Project64 3.0 报 `Fatal Error: Stopping emulation`**
   - **原因**：补丁后 ROM 的 CRC 变更，Project64 找不到内置 `[9D7E3C4B-E60F4A6C-C:4A]` 条目，未启用 `Linking=Off`。
   - **解决**：关闭 Project64 后，在 `Config\Project64.rdb` 中添加对应版本条目（并删除旧的 `Config\Project64.cache3`）：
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
   - 本机 `MAME\roms\` 缺少 `pifntsc.bin`、`normpnt.rom`、`normslp.rom`，无法启动 MAME `n64` 机器；自动化测试在 `Mupen64Plus 2.6.0` 完成，实机短测在 MiSTer FPGA（`N64_20260726.rbf`）完成。

4. **全流程人工通关未完成**
   - 本项目无现成的 Daikatana N64 全关流程攻略，且未进行从头到尾的手工通关游玩。自动化测试通过引导跳转覆盖 `ContPak`、全部 17 关 `StageName`、4 章节 + 最终关 `Game` 载入与多段 `Demo` 过场动画。

5. **字体授权说明**
   - 本仓库**不包含** Windows 专有字体（`msgothic.ttc`、`SimSun2.TTC`）及原版游戏提取的字库二进制。重新构建 `v3.0` 时需本机自带 `C:\Windows\Fonts\msgothic.ttc`，并自行下载 `ZhengGeDianHei-16.ttf`（`yzdnn/ZhengGeDianHei-16` v1.1.0，SIL OFL-1.1）。

6. **日文/繁中旁注与微调建议**
   - `v3.0` 设置菜单（`OPTION`）中行距为 `16 px`、`STATUS BAR VISIBILITY` 等长英文右侧空间较窄，若后续扩充译名请控制在 2~4 字以内以免接近 640 px 右边界。
   - 多人暂停菜单 `PLAYER No.%d HAS PAUSED THE GAME!` 位于 320×240 模式，中文旁注已设为正下方（`MODE_BELOW`）。
   - `Demo` 中仍有 10 个日文码位缺失但繁体存在异码对的汉字（`值 偷 內 查 歲 污 產 篡 絕 說`），以及 58 个 `MS Gothic` 无 16px 内嵌点阵的字，均已由 `ZhengGeDianHei-16` 无缝补齐。
