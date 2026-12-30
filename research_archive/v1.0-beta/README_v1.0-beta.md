# Daikatana 日版简体中文 v1.0-beta

本包基于 v0.9 唯一主线，仅新增两条 StageName 格式串的静态中文替换。它们保留 `%d`，并使用现有已登记字形；其他待办继续列在 `KNOWN_ISSUES.md`。

## 文件与校验

- ROM：`Daikatana_JP_zh_latest.z64`，16 MiB；CIC-6102/7101 CRC1/CRC2：`C9D7A422 / 263327B3`；SHA-256：`407a34ea30a201b5d15a2f6b3252f58556b1ca61912700ff0624a1d137c478d1`。
- IPS：`Daikatana_JP_zh_latest.ips`，适用于标准 `.z64` 字节序的干净日版 ROM；基线 SHA-256 必须为 `d733debf3a38c643127d58e84b086f44948bd630bf6449030db8cea1ca51abf8`，基线 CIC CRC1/CRC2 为 `9D7E3C4B / E60F4A6C`。补丁已回放并逐字节还原交付 ROM。
- 补丁目标 SHA-256：`407a34ea30a201b5d15a2f6b3252f58556b1ca61912700ff0624a1d137c478d1`。不要把这份 IPS 应用到 v0.9 或其他版本。

## 本版新增

- ROM `[0x04961C,0x049628)`：`EPISODE %d` → `第%d章`。
- ROM `[0x049628,0x049634)`：`MISSION %d` → `第%d关`。
- 两段各有 12 字节容量，格式符 `%d` 保留；字形码/槽位与字节回读、CIC CRC 检查通过。没有改动这两个槽以外的正文范围。

## 实测状态与未完成项

本版只做了一次 Mupen64Plus 2.5.9 Dynarec（`--emumode 2`）+ Glide64mk2 冒烟，使用 8MB 配置。截图停在 MARSH 游戏 HUD，没有到达显示这两条字符串的 StageName 页面，因此结论是“静态已写、显示未验”。按项目约定没有重开第二次。v0.9 的启动冒烟仍保持“未完成”，也没有因此改称通过。

主菜单 `A/B`、底部滚动简介修正、StageName 标题页 `A すすむ`、标题图片对应、ContPak 逐项核验、SystemError 缺字形、Game/mGame/HUD、Demo 对白以及日文启动提示仍列为待办，详见 `KNOWN_ISSUES.md`。本包不声称这些项目已经完成。

## 包内文件

- `Daikatana_JP_zh_latest.z64`：唯一主线 ROM。
- `Daikatana_JP_zh_latest.ips`：从上述干净日版基线构建并验证的补丁。
- `README_v1.0-beta.md`、`CHANGELOG_v1.0-beta.md`、`KNOWN_ISSUES.md`：版本说明、变更记录与未完成清单。
- `release_manifest_v1.0-beta.json`：构建、哈希、CRC、补丁回放和冒烟记录。
- `stage_name_single_attempt.png` 与 `smoke_summary.json`：本版唯一一次冒烟的图像和结果记录。
