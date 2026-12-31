# MiSTer N64 cold-start compatibility: unresolved (2026-12-30)

> 2026-12-31：v3.7（WB2R2）MiSTer 启动、低/高画质游戏内菜单短测通过。本文为历史研究记录，后续结论见 [实机修复报告](../hardware_fix_20261231/README.md)。

This is a diagnostic handoff, not a new release or fix. The v3.6 patch is unchanged.

## Hardware observations
- MiSTer FPGA N64 core N64_20260726.rbf. An initial severe flicker was also seen with unrelated ROMs and MEMTEST; changing the video cable did not remove it, but a cold restart did. Do not treat that flicker as proven caused by translation.
- After cold restart, the original Japanese Daikatana entered menus and played normally. The localized v3.6 and v3.3 reportedly halt on a black screen after pressing A at the title; if no A is pressed, the opening attract animation plays. This is a user-observed hardware issue, not a conclusion from remote screenshots.
- The earlier startup/menu claim in the old report was only an expansion-pak screen; it did not establish entry to the main menu.
- An independent second hardware reproduction is requested before another repair cycle. Root cause unknown.

## Precision emulator control test
Mupen64Plus 2.6.0, CPU Pure Interpreter (--emumode 0), CXD4 RSP Static Interpreter v0.1.1, angrylion RDP Plus v1.6.0, 8 MB, isolated Controller Pak, dummy audio, cheats disabled. Script input A at polls 850–880 and 1050–1080; screenshot frames 240, 315, 390, 500, 650, 900.

All original, v3.6 and bypass variant naturally reached actual main menu (frame 650 and still at 900; Chinese side labels visible in v3.6, English labels in bypass). All exited with status 0 at capture limit. Logs and hashes are included in this directory. The precise CPU/RSP/RDP simulation is not proof of complete cycle equivalence to actual hardware or MiSTer. No original audio/video data is included.

## Single-variable diagnostic
Restore eight original entry bytes at ROM offset 0x28c18 (virtual address 0x801acc18), bypassing v3.6 side-label initializer; recompute CIC CRC. Remaining patches unchanged. SHA-256 and CRC in diagnostic.json. make_diagnostic.py reconstructs this variant from user-supplied original and v3.6; never distribute resulting ROM. No hardware result for this variant yet. Not a proposed fix.

Suspect worth testing, not confirmed: v3+ side-label initialization copies injected code/data from uncached cartridge ROM into RDRAM and invokes cache maintenance. Hardware PI bus timing, PI interrupt races or cache synchronization may differ from emulation. The existing source documents the hook implementation; do not replace it based solely on speculation.

## Reproduce
1. Use the clean Japanese ROM and official v3.6 IPS patch with patch/apply_patch.py.
2. Run make_diagnostic.py ORIGINAL V36 OUTPUT, supplying paths. Local result is only diagnostic.
3. Supply Mupen64Plus 2.6.0 and matching Angrylion Plus, CXD4, script-input DLL files (build C source in src/tools/input_plugin). Provide DLL dependencies on PATH.
4. Run run_precise.py --original ORIGINAL --v36 V36 --bypass OUTPUT --exe CONSOLE_EXE --datadir DATA_DIR --plugins PLUGIN_DIR --out NEW_OUTPUT_DIR. Check screenshots for actual main menu, not merely boot logo.
5. On MiSTer or physical N64, compare identical region/ROM hashes, record hardware/core version, memory/Controller Pak status, cold boot, title and the exact transition after A. If another tester reproduces, compare bypass vs stock v3.6 with identical settings. Report results, even negative.
