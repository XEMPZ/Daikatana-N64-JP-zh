# Daikatana N64 简体中文：当前待办

本页记录 v1.0-beta 当前状态；根目录 `KNOWN_ISSUES.md` 保留为历史记录，本页不覆盖它。技能术语和目标格式串已锁定，具体见 [GLOSSARY.md](GLOSSARY.md)。

## 尚未完整汉化的可见文本

- **启动内存扩展包提示：**v0.9 单次启动截图显示日文：“メモリ拡張パックを発見しました。高画質モードでゲームをする時は、オプションで選択して下さい。” 建议译为“检测到内存扩展包。要以高画质模式游戏，请在选项中选择。”截图文件为 `runtime_smoke/menu_640x480.png`（交付包中为 `smoke_test_capture.png`）。
- **主菜单 A/B 提示：**v0.5 MainSelect 主菜单截帧确认右下角仍显示 `A すすむ / B もどる`。现有导出未闭合这组提示对应的文本/图像资源槽、边界与字形来源；候选 `A 继续 / B 返回` 所需“返、回”也未收录于当前字形表。未确认写入槽位，不做 ROM 修改。它与 StageName 标题页的 `A すすむ` → `A 继续` 是不同文本项。
- **Demo 剩余对白/提示：**已确认 index 0 的六段事件边界；另有 38 个 tag‑1 资源级预览，但未建立完整文本、字形与实际运行字幕之间的对应清单。不得把资源预览视为已译台词，详见[核验报告](PHASE1_DEMO_VISUAL_VALIDATION_2026-12-20.md)。
- **单人游戏 HUD：**仍有英文状态/属性标签；来源与绘制链未闭合。
- **暂停提示：**`PLAYER No.%d HAS PAUSED THE GAME!` 尚未纳入本地化；静态区间为 ROM `[0x0E3A00,0x0E3A22)`，但“已、暂、停、了”及全角感叹号缺当前字形覆盖，运行时显示路径也未实证。
- **其他菜单和系统提示：**MainSelect、ContPak、StageName、SystemError、Game、mGame 尚有未逐项收口的可见文字；按模块继续整理。

## MainSelect / ContPak 批次补充

- **ContPak：**旧记录称“已提取的玩家可见字符串均已有中文”，但没有逐项原文/译文、准确区间、容量、字形映射或 ContPak 专属运行截图；本轮无法确认覆盖范围，没有安全新候选。
- **MainSelect `MIN/MAX` 与 `YES/NO`：**字段分别位于 `0x043F58/0x043F5C`、`0x044024/0x044028`，含义明确；但准确译文所需汉字不在当前字形表中，跳过安全替换。
- **MainSelect 底部滚动简介：**v0.5 已汉化为“化身宫本博，穿越时空，克服敌人与障碍。”，19 字形/304px 纹理曾通过验证；但旧 manifest 转录 `こえ` 与截图读作 `こえて` 不一致，原文仍未确认。ROM descriptor 候选以 `0x04415C` 为准（不是 `0x04425C`）；运行时缓冲为 `0x8017C800`，生成/字形来源仍未闭合，不猜原文或新改译文。
- **MainSelect 帮助文本显示：**现有中文滚动简介仍有边缘裁切和屏外空白，见下方显示问题记录。
- **主菜单 A/B 提示：**具体画面证据与未闭合项见上方；目前不修改未证实的文本/图像槽。

## StageName / SystemError 批次补充

- **StageName 格式串：**v1.0-beta 已静态合入两个独立字符串：`EPISODE %d`（`[0x04961C,0x049628)`）→ `第%d章`，`MISSION %d`（`[0x049628,0x049634)`）→ `第%d关`。两槽各 12 字节，保留 `%d`；字节、字形码/槽位及 CIC CRC 回读通过。唯一一次 Dynarec + Glide64mk2 冒烟进入了 MARSH 游戏 HUD，未到显示这两条文本的 StageName 页面，故标记“静态已写、显示未验”，不重开。
- **StageName 标题页提示：**`A すすむ` → `A 继续` 的准确资源槽、边界、数据来源与绘制链未闭合；字形覆盖只证明可表示，不证明这是可写字符串。暂不修改。
- **StageName 标题图：**关卡标题来自图片资源，不是字符串表。现有 17 个旧标题候选对应 18 个代码分支；`Nuclear Reactor Chamber 01/02` 两张图的分支映射尚未确认，不能按猜测配对。
- **底部滚动提示：**截图中提示文字被裁切，全文无法确认；不猜译。
- **SystemError：**`0x0317FC` `THIS GAME IS NOT DESIGNED` → `本游戏并非为`；`0x031818` `FOR USE ON THIS SYSTEM.` → `此系统设计。` 的两行边界和容量已核验，但缺“并、非、为、此、系、统、计、。”共 8 个字形，且没有 SystemError 专属运行时绘制证据，本轮不合入。

## Game / mGame 静态文本批次补充

- 多数设置标签、选项值、拾取提示与武器名只有静态候选，尚缺逐项边界、字形与运行显示闭环；本轮没有新的安全候选。所有 `%s`、`%d`、`%3d` 格式占位符必须保留，重复出现的武器名与拾取提示用语保持一致。
- **`MIN/MAX`：**与 MainSelect 相同，准确中文所需字形不在当前字形表中，暂不替换。
- **`KINETOCORE`：**尚未定位其绘制引用，暂不猜译或改写。
- **mGame `OK`：**已找到绘制调用，但尚未确认对应字符串的 ROM 偏移；不能仅凭调用位置改串。
- **`PLAYER %d : %3d`：**数值含义尚不明确，暂不定译。

## 已有中文但仍有显示问题

- **主菜单底部剧情简介：**已有中文“化身宫本博，穿越时空，克服敌人与障碍。”；滚动时仍会边缘裁切并出现短暂空白。其日文源文转录仍有 `こえ/こえて` 差异，不能据此断言原句。
- **选项列表：**部分中文行距拥挤/重叠，属于布局问题。

## 留给本机或非阻塞复核

- v0.8 隔离状态注入已通过游戏原生格式化/绘制路径显示“体力提升!!”。自然 EXP 升级与满级提示的实机显示留给用户本机游玩顺手确认；不安排云端刷怪、抓帧或 4MB/8MB 组合复测。
- v0.9 单次 Dynarec + Glide64mk2 启动冒烟未完成：截图到达上述日文提示，但没有到中文主菜单；原进程已退出，未重开第二轮。v1.0-beta 的一次 StageName 冒烟只到 MARSH 游戏 HUD，目标显示未验；按要求未重开。
- 音频、ParaLLEl-RDP 高精度验收及 tag‑4 候选区均按用户要求冻结。

## 记录依据

- [v1.0-beta StageName 构建清单](../work/phase2_stage_c_v10beta_stage_name/build_manifest_v1.0-beta.json)
- [v1.0-beta 唯一一次 StageName 冒烟摘要](../work/phase2_stage_c_v10beta_stage_name/runtime_smoke/smoke_summary.json)
- [v0.8 技能提示构建报告](../work/phase2_stage_c_v08_skillup_text/BUILD_REPORT.md)
- [下一 UI 项候选复核](../work/phase2_stage_c_next_ui_review_2026-12-20/REPORT.md)
- [Demo 字库与脚本离线审计](PHASE1_DEMO_VISUAL_VALIDATION_2026-12-20.md)
- [MainSelect/overlay 静态导出复核](../work/ida_export_review_2026-12-20.md)
- [v0.7 运行报告](../work/phase2_stage_c_v07/RUNTIME_REPORT_v0.7.md)
