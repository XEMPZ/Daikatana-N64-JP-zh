# 变更记录：v1.0-beta

## 已合入

- 从 v0.9 单一主线派生，仅翻译两个独立 StageName 格式字段：`EPISODE %d`（ROM `[0x04961C,0x049628)`）→ `第%d章`；`MISSION %d`（ROM `[0x049628,0x049634)`）→ `第%d关`。
- 两字段各 12 字节；字形编码分别为 `F6 25 64 F5 00` 与 `F6 25 64 8B 00`，均保留 `%d`。`第/章/关` 映射与槽位经现有字形表回读。
- 相对 v0.9，正文变化严格限制在这两个槽；正文差异 20 字节，未发现白名单外变化。CIC-6102/7101 CRC 已更新并校验。
- 发布路径继续唯一使用 `dist/Daikatana_JP_zh_latest.z64`；clean/raw 与历史版本保持只读。

## 验收

- 静态源字节、半开边界、12 字节容量、格式符、字形映射、ROM 回读、正文白名单、SHA-256 与 CIC CRC 均已验证。
- 唯一一次 Mupen64Plus 2.5.9 `--emumode 2` + Glide64mk2 冒烟进入 MARSH 游戏 HUD，但没有到达显示 `EPISODE/MISSION` 的 StageName 页面。状态为“静态已写、显示未验”；没有第二次启动。
- v0.9 原有启动冒烟仍记录为未完成；本轮没有重开或宣称通过。自然升级、音频及 4MB/8MB 矩阵均未测试。

## 仍待处理

主菜单底部日文 A/B 和滚动简介、StageName 标题页提示/标题图映射、启动内存扩展包提示、ContPak 逐项证据、SystemError 字形、Game/mGame/HUD 与 Demo/对白仍在 `docs/KNOWN_ISSUES.md` 中列为未完成。
