# `mupen64plus-input-script.dll` — 跨游戏可复用 N64 后台确定性 QA 输入插件

许可：`MITNC-1.0`（项目自研，零外部依赖）

## 解决的核心问题
替代传统基于 **ROM hook（改游戏代码）** 或 **`SetForegroundWindow` + `keybd_event`（抢用户桌面焦点）** 的 QA 脚本方案。
实现标准的 **Mupen64Plus v2.0 Input Plugin ABI**（x86_64 Windows DLL），对**任意 N64 游戏**（原版或汉化补丁）均实现：
- **零 ROM 修改**（直接测未改动的发布候选 ROM 与干净原版 ROM）
- **零抢焦点 / 零桌面截屏依赖**（可完全后台运行，配合 `--nospeedlimit --audio dummy --testshots --sshotdir` 直出帧缓冲 PNG）
- **原生 Controller Pak / Mempak 支持**（`PLUGIN_MEMPAK = 2`），可做真实存读档 `.mpk` 往返验证
- **精确确定性日志**（`M64P_INPUT_LOG` 记录每次状态变化与总 `GetKeys` 轮询数）

## 构建方法（MinGW x64）
> 注意：Windows 下 MinGW `ld` 与 `mupen64plus-ui-console.exe` 均仅支持 ASCII 路径，请先复制到纯英文目录再编译/加载。

```powershell
gcc -O2 -Wall -Wextra -shared -o mupen64plus-input-script.dll mupen64plus-input-script.c -static-libgcc
```

## 脚本格式（`M64P_INPUT_SCRIPT`）
每行一条区间记录（`#` 为注释）：
```text
<start_poll> <end_poll> <buttons> <stick_x> <stick_y>
```
- `start_poll` / `end_poll`：`GetKeys(port)` 的 0-based 调用序号（含头不含尾）。
- `buttons`：支持 `|`/`+`/`,` 组合的键名（`A`, `B`, `Z`, `START`, `DU`, `DD`, `DL`, `DR`, `L`, `R`, `CU`, `CD`, `CL`, `CR`, `NONE`）或十六进制掩码（如 `0x0080`）。
- `stick_x` / `stick_y`：有符号摇杆值 `[-80, 80]`（上限 `[-127, 127]`）。

## 环境变量
| 变量 | 说明 | 默认 |
|---|---|---|
| `M64P_INPUT_SCRIPT` | 输入脚本绝对路径（ASCII） | 无（中性输入） |
| `M64P_INPUT_LOG` | 诊断日志输出路径（ASCII） | 无 |
| `M64P_INPUT_PAK` | 外设类型（`1`=NONE，`2`=MEMPAK，`5`=RUMBLE） | `2` |
| `M64P_INPUT_PORT` | 控制器端口（`0..3`） | `0` |

## 复现示例（《大刀》日版原盘 vs `v3.4`）
```powershell
M64P_INPUT_SCRIPT=script.txt M64P_INPUT_LOG=input.log mupen64plus-ui-console --input mupen64plus-input-script.dll --audio dummy --nospeedlimit "Daikatana_JP_zh_v3.4.z64"
```

## 本项目实证的正确 / 错误假设记录
- **错误假设（已推翻）**：以为 `Kemco` / `ExpPak` 后 `A` 键失效是汉化补丁破坏了手柄轮询逻辑。
  - **实证真相**：`Kemco` 覆盖层与 `sub_801A46E0` 差异均为 `0 B`；旧 `input_script_hook.py` 存在两处致命缺陷：① 覆写了 `0x801A46FC` 处 `jal 0x8019F160` 的延迟槽指令 `sw $s0, 0x10($sp)`；② 硬编码 `PLAYER_ROM_OFF = 0xFE0F10`，在 `v3.3/v3.4` 将旁注区迁至 `0xFB0000` 后不再被拷入 RDRAM。
- **错误假设（已修正）**：以为 `GetKeys` 与 VI 帧率是固定恒比（如全程 `2.68 polls/frame`）。
  - **实证真相**：启动期约 `2.68 polls/frame`，进入 `MainSelect` 后约 `1.0~1.5 polls/frame`；先跑一次中性探测读取 `M64P_INPUT_LOG` 的 `total polls` 再排脚本区间，即可在同游戏原版与补丁间获得帧级一致的确定性回放。
- **可迁移改进方向**：后续可在 DLL 内增加可选的 `Frame` 计步（按 `UpdateScreen` / 挂钩 `RomOpen` 外挂回调），把 poll 索引升级为 VI 帧索引，进一步降低跨画面速率差异。

## 闭环遥测扩展：`mupen64plus-input-live.dll`（`MITNC-1.0`）
在 `mupen64plus-input-script.dll` 基础上新增 **仅绑定 `127.0.0.1` 回环 TCP** 的闭环控制与实时 RDRAM 只读观测插件（`58,938 B`，MinGW x64 `-lws2_32` 零警告编译）：
- 通过 `PluginStartup(CoreLibHandle)` 获取 `DebugMemGetPointer(M64P_DBG_PTR_RDRAM)`，以 Mupen64Plus 原生 XOR 端序（`off^3` / `off^2` / `off`）无锁直读 8 MB RDRAM（实测非调试构建 `DebugMemRead*` 会阻塞/返回 0，直读指针稳定且零开销）。
- **禁止**在 `GetKeys()` 内同步调用 `CoreDoCommand(M64CMD_TAKE_NEXT_SCREENSHOT)`（实测会死锁核心互斥锁）；截图请使用 `--testshots` 或录制的 `mupen64plus-input-script.dll` 离线回放。
- 支持按需 `READ <va_hex> <len>` 导出实时关卡碰撞/触发网格（如《大刀》`0x80152400` 30×10×30 体素网与 `0x801E856C` 活动实体表），配合 `headroom=1` 3D A* + PID 偏航控制即可在**零改 ROM、零金手指、零抢焦点**下跨游戏自动导航、拾取物品、开关触发及与原盘做逐轮询物理一致性对照。

### 核心可复用脚本
- `extract_ep1m1_graph.py`：从实时 RDRAM 导出 `Ep1M1` 7,323 体素与实体/出口表
- `live_ep1m1_autopilot_v3.py`：206 航点 `A* + PID + 锚点防卡死` 自动导航与轨迹录制器
- `test_ep1m1_parity.py`：`clean_jp` vs 未修改 `v3.4` 同控制器闭环里程碑一致性对照
- `test_nonzero_exp_saveload.py`：非零属性种入存档 + 未修改 `v3.4` 冷重启读回脚本（本轮因 `0x807FF16C` 停机时机未提交 Slot 0，待改为从正常 `MainSelect` 返回或通过真实升级产生存档）
