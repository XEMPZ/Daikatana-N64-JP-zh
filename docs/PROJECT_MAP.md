# 工程交接地图 (Project Map)

> 2026-12-31：v3.7（WB2R2）MiSTer 启动、低/高画质游戏内菜单短测通过。本文为历史研究记录，后续结论见 [实机修复报告](../research_archive/hardware_fix_20261231/README.md)。

便于其他开发者或玩家自行修 Bug、润色台词、更换字体或调整旁注坐标。

## 目录结构

```text
patch/
  Daikatana_JP_zh_v3.6.ips    # 最新推荐：v3.4 + 10 关内嵌剧情包全译 (121条/1,237字) + CACHE_SLOTS=48 硬断言修复 + SLOW/FAST 居中
  Daikatana_JP_zh_v3.4.ips    # 历史实验：6KB DMA 安全旁注区 + 8 类拾取横幅 + Ep4M6 修复 + ContPak 溢出修复（含 CACHE_SLOTS=64 Bug）
  Daikatana_JP_zh_v3.1.ips    # 稳定推荐：完整汉化 312x312 手柄图 + 1:1 原生16px 旁注修复花字 + 排版精修
  Daikatana_JP_zh_v3.0.ips    # 繁体旧字形首版 (MS Gothic + 正格点黑16) + 英文原样旁注小字 + 6 口语缺字书面化
  Daikatana_JP_zh_v2.0.ips    # 全中文简体版 (SimSun2.TTC，替换全部英文 UI 与关卡 Logo)
  Daikatana_JP_zh_v1.1.ips    # 仅 UI 简体基线版
  apply_patch.py              # 自动识别 V64/Z64、校验 SHA-256 并打补丁
  rom_info.json               # 各版本补丁哈希与 Project64 RDB 条目
  SHA256SUMS.txt
src/
  common/
    tag1_codec.py             # 游戏 tag-1 压缩/解压编解码器（含精确 round-trip）
    cic_crc.py                # CIC-6102/7101 CRC1/CRC2 重算
    mips_hook.py              # sub_801AD040 双字节动态字库缓存 Hook（96 槽）
    demo_hook.py              # sub_801AD4A8 -> 0x801AD3D0 突破 960 字上限 Hook（最高 6,144 字）
    font_render.py            # v1.1/v2.0 通用 I4 字库渲染器（--font 可换字体）
    texture_zh.py             # v2.0 全部 I4/CI4 贴图渲染与打包
    build_zh_rom.py           # v1.1 构建脚本
    build_zh_v2.py            # v2.0 构建脚本
  v3/
    font_hybrid.py            # MS Gothic 原生 EBLC + ZhengGeDianHei-16 混排渲染器
    mips_hook_v3.py           # 将缓存槽从 96 减为 64，腾出 0x80184000..0x80184FFF (4 KB)
    side_label_hook.py        # sub_801ACC18 1:1 16px 英文旁注小字 Hook + 99 条匹配表 + 17 关名表
    controller_zh_v31.py      # 0x32C6D0 内 312x312 CI8 手柄按键图暖金繁体注记补丁（v3.1 新增）
    texture_zh_v3.py          # 仅汉化日文提示贴图（保留全部 17 个英文关卡 Logo）
    build_zh_v3.py            # v3.1 构建脚本
  v34/
    mips_hook_v34.py          # CACHE_SLOTS=48 定义（构建脚本导入顺序问题已在 v36 修复）
    side_label_hook_v34.py    # 107 规则旁注表 + 后缀匹配器 + 18 关名 + ContPak POWER/EXP 修复
    build_v34_candidate.py    # v3.4 独立构建脚本（支持环境变量覆盖路径）
  v36/
    mips_hook_v35.py          # assemble_hook() 内强制锁定 CACHE_SLOTS=48，根治导入覆盖 Bug
    side_label_hook_v35.py    # v3.6 旁注表（Opt_Sensitivity SLOW/FAST 改为 MODE_BELOW 居中）
    build_v36.py              # v3.6 独立构建脚本（10 关剧情包重编码 + 3 处 0x30 二进制硬断言）
    verify_v35_all.py         # 10 关内嵌剧情包与 Demo 截图校验脚本
    verify_v35_final.py       # 暂停/OPTION 矩阵与最终抽检脚本
  tools/input_plugin/
    mupen64plus-input-script.c # 零改 ROM/零抢焦点确定性 Mupen64Plus 输入插件（MITNC-1.0）
    mupen64plus-input-live.c   # 仅绑 127.0.0.1 闭环 RDRAM 遥测插件（MITNC-1.0）
    README.md                  # 构建方法与实测记录
guide/
  详细攻略_大刀_N64.html      # 单文件零外部依赖五章图文攻略（左侧悬浮目录）
  详细攻略_大刀_N64.md        # 攻略 Markdown 源稿
  名词对照.txt                # 与日版 ROM 对齐的中英日术语表
  README_攻略索引.txt         # 攻略资料来源与说明
  research/                   # 字库覆盖与 JIS/旧字形审计脚本
data/
  translations.json           # 171 条 UI 译文（v1.1/v2.0）
  demo_zh_part1.json          # Demo 00..23 过场台词译文（含颜色/翻页/结束控制标签）
  demo_zh_part2.json          # Demo 24..44 过场台词译文
  ingame_msgs_zh.json         # 10 个关卡内嵌剧情包 121 条繁中旧字形译文（Ep1M1..Ep4M2）
  ingame_msgs_meta.json       # 10 个关卡剧情包偏移/槽位/条数元数据（不含原版日文文本）
  b5_l1_missing_jis0208.txt   # Big5 一级常用字在 JIS X 0208 中缺失的 989 字清单
  build_report_v*.json        # 各版本构建报告（偏移、字数、重定位表、剩余空间）
docs/
  TECHNICAL_REPORT.md         # 完整技术报告（架构、Hook、字体与实测）
  KNOWN_ISSUES.md             # 已知问题与模拟器配置
  QA_REPORT.md                # 无头模拟器 + MiSTer FPGA 实测记录
  images/                     # 字体对比图与实机/模拟器截图
```

## 常见修改入口

| 需求 | 修改位置 |
| --- | --- |
| 修改过场台词或修复错别字 | `data/demo_zh_part1.json` / `demo_zh_part2.json`（保留 `<<C:0x...>>`、`<<PAGE>>`、`<<END>>` 与 `\n`） |
| 修改关卡内嵌剧情/提示（如机枪房、NPC 对话） | `data/ingame_msgs_zh.json`（保留 `<<CLR:n>>`、`<<PAGE>>`、`<<3C6>>`、`<<3C7>>`、`<<END>>` 与空共享偏移），用 `src/v36/build_v36.py` 重建 |
| 修改 `v3.6` 英文旁注词条/坐标/颜色 | `src/v36/side_label_hook_v35.py` 中的 `SIDE_LABELS` / `STAGE_NAMES_TRAD` / `tint_store` |
| 更换 `v3.0` 补字字体 | `src/v3/font_hybrid.py` 的 `ZGDH_FONT` |
| 调整 `v3.0` 6 个口语缺字的替换规则 | `src/v3/build_zh_v3.py` 中的 `COLLOQ_RULES` |
| 更换 `v2.0` 整体字体 | `build_zh_v2.py --font <字体路径> --size16 16 --size12 12 --demo-size 15` |
| 修改日文贴图翻译（记忆卡、扩展卡、A/B 提示等） | `src/common/texture_zh.py` / `src/v3/texture_zh_v3.py` |
