"""Record all live 640x480 30fps + 44.1kHz original N64 audio reels for Daikatana JP v3.1!

Usage: python record_reels.py batch1   (menus + Ep1M1 3D gameplay w/ All Weapons cheat)
       python record_reels.py batch2   (Demo 00 opening + Ep1/2/3/4/Ending cutscenes)
       python record_reels.py batch3   (Ep2M1, Ep3M1, Ep4M5 3D gameplay w/ All Weapons cheat)
"""
import sys, struct
from pathlib import Path

WORK = Path(r"X:\AGENT_SCRATCH\video_v31")
sys.path.insert(0, str(WORK))
import input_script_hook as ish
import record_clip as rc

B = ish

def make_boot_mainsel():
    def patch(rom: bytearray):
        # Literally ONE instruction: j 0x801AC060; nop -> 100% REAL MainSelect inside real main loop!
        o = 0x801ABFD8 - 0x80184000
        struct.pack_into(">II", rom, o, 0x08000000 | ((0x801AC060 >> 2) & 0x03FFFFFF), 0)
    return patch


def make_boot_campaign(ep: int, ms: int):
    def patch(rom: bytearray):
        # Jump straight into REAL campaign launcher 0x801AC1DC with (ep, ms) preset!
        o = 0x801ABFD8 - 0x80184000
        words = [
            0x3C01801F,
            0x24020000 | (ep & 0xFFFF),
            0xA422D314,
            0x24020000 | (ms & 0xFFFF),
            0xA422D312,
            0x08000000 | ((0x801AC0C4 >> 2) & 0x03FFFFFF),
            0x00000000,
        ]
        for i, w in enumerate(words):
            struct.pack_into(">I", rom, o + i * 4, w)
    return patch


def make_boot_demo(demo_id: int):
    def patch(rom: bytearray):
        o = 0x801ABFD8 - 0x80184000
        words = [
            0x3C01801F,
            0x24020000 | (demo_id & 0xFFFF),
            0xA422D310,
            0x3C02801B,
            0x0C000000 | ((0x801A7DC0 >> 2) & 0x03FFFFFF),
            0x244433F8,
            0x0C000000 | ((0x8022EF24 >> 2) & 0x03FFFFFF),
            0x00000000,
            0x08000000 | (((0x801ABFD8 + 32) >> 2) & 0x03FFFFFF),
            0x00000000,
        ]
        for i, w in enumerate(words):
            struct.pack_into(">I", rom, o + i * 4, w)
    return patch


def cheat_all_weapons(start_f: int, step: int = 8) -> list[tuple[int, int, int, int, int]]:
    # Official JP ROM StageName cheat (0x8022EB94): CL, CD, CR, CU, Z, L, R, CL, CD, CR, CU
    seq = [B.BTN_CL, B.BTN_CD, B.BTN_CR, B.BTN_CU, B.BTN_Z, B.BTN_L, B.BTN_R, B.BTN_CL, B.BTN_CD, B.BTN_CR, B.BTN_CU]
    return [(start_f + i * step, start_f + i * step + 4, btn, 0, 0) for i, btn in enumerate(seq)]


def gameplay_choreo(start_f: int) -> list[tuple[int, int, int, int, int]]:
    """Rich natural 3D FPS action choreography: walk forward, turn left/right, strafe, jump, slash/fire, switch weapon, pause!"""
    f = start_f
    ev = [
        # Wait 60 ticks for level fade-in, then run forward (C-U / DU)
        (f,       f + 90,  B.BTN_CU, 0, 0),
        # Swing / fire weapon while moving forward!
        (f + 40,  f + 50,  B.BTN_Z, 0, 0),
        (f + 65,  f + 78,  B.BTN_Z, 0, 0),
        # Turn smoothly right + keep advancing
        (f + 95,  f + 145, B.BTN_CU, 62, 0),
        (f + 115, f + 125, B.BTN_Z, 0, 0),
        # Strafe right & jump!
        (f + 150, f + 210, B.BTN_CR, 0, 0),
        (f + 165, f + 178, B.BTN_R, 0, 0),    # Jump (0x0010)!
        # Turn smoothly left & sweep view up/down slightly
        (f + 215, f + 275, B.BTN_CU, -65, 0),
        (f + 245, f + 260, B.BTN_Z, 0, 0),
        # Switch weapon (D-Pad Right) + fire burst!
        (f + 280, f + 286, B.BTN_DR, 0, 0),
        (f + 305, f + 335, B.BTN_CU, 0, 0),
        (f + 315, f + 325, B.BTN_Z, 0, 0),
        (f + 340, f + 350, B.BTN_Z, 0, 0),
        # Strafe left + turn + fire
        (f + 360, f + 420, B.BTN_CL, 55, 0),
        (f + 380, f + 392, B.BTN_R, 0, 0),    # Jump
        (f + 400, f + 412, B.BTN_Z, 0, 0),
        # Switch weapon again + look around + move forward
        (f + 430, f + 436, B.BTN_DR, 0, 0),
        (f + 455, f + 530, B.BTN_CU, -45, 0),
        (f + 480, f + 495, B.BTN_Z, 0, 0),
        (f + 510, f + 522, B.BTN_Z, 0, 0),
        # Back up slightly + jump
        (f + 540, f + 600, B.BTN_CD, 60, 0),
        (f + 565, f + 575, B.BTN_Z, 0, 0),
        # Open Pause menu (START) briefly to showcase Pause UI if present!
        (f + 620, f + 628, B.BTN_START, 0, 0),
        (f + 720, f + 728, B.BTN_START, 0, 0),
    ]
    return ev


def run_batch1():
    # 1a. Complete live MainSelect tour (100% real main loop): Main -> MULTI PLAY (2-4p hint) -> OPTION -> BtnConfig -> AUTO WPN -> STATUS -> BRIGHT -> SINGLE PLAY -> real Ep1M1!
    ev_menu = [
        (70,  74,  B.BTN_DD, 0, 0),    # -> MULTI PLAY (shows live 2-4p Traditional Chinese explanation!)
        (170, 174, B.BTN_DD, 0, 0),    # -> OPTION
        (225, 229, B.BTN_A,  0, 0),    # enter OPTION (SOUND)
        (290, 294, B.BTN_DD, 0, 0),    # BGM
        (335, 339, B.BTN_DD, 0, 0),    # SE
        (380, 384, B.BTN_DD, 0, 0),    # 3D STICK TYPE
        (460, 464, B.BTN_DD, 0, 0),    # SENSITIVITY
        (510, 514, B.BTN_DD, 0, 0),    # BUTTON CONFIG
        (560, 564, B.BTN_A,  0, 0),    # enter BUTTON CONFIG!
        (780, 784, B.BTN_B,  0, 0),    # back to OPTION
        (835, 839, B.BTN_DD, 0, 0),    # AUTO WEAPON
        (900, 904, B.BTN_DD, 0, 0),    # CURSOR
        (960, 964, B.BTN_DD, 0, 0),    # STATUS BAR
        (1020,1024,B.BTN_DD, 0, 0),    # VIDEO
        (1080,1084,B.BTN_DD, 0, 0),    # BRIGHTNESS (3D Hiro!)
        (1170,1174,B.BTN_B,  0, 0),    # back to Main Menu
        (1230,1234,B.BTN_DU, 0, 0),    # -> MULTI PLAY
        (1275,1279,B.BTN_DU, 0, 0),    # -> SINGLE PLAY
        (1340,1346,B.BTN_A,  0, 0),    # LAUNCH REAL SINGLE PLAY -> enters Demo / StageName!
    ]
    m1 = rc.record_clip("reel1a_menus", ev_menu, duration_s=40.0, boot_patch_fn=make_boot_mainsel())
    rc.make_contact_sheet(m1, WORK / "reel1a_menus_sheet.png", 4, 4)

    # 1c. REAL campaign Ep1M1 (0x801AC0C4!) -> StageName MARSH (All-Weapons cheat!) -> A -> REAL 3D GAMEPLAY!
    # Also press A at frame 200 & 350 to advance any pre-stage cutscene cleanly into StageName/Game?
    # Note: Ep1M1 starts at StageName (MARSH) -> wait 2.5s so MARSH ticker animates -> cheat -> A -> 3D!
    ev_ep1 = cheat_all_weapons(60, step=6) + [(160, 168, B.BTN_A, 0, 0)] + gameplay_choreo(280)
    m2 = rc.record_clip("reel1c_ep1_play", ev_ep1, duration_s=38.0, boot_patch_fn=make_boot_campaign(0, 0))
    rc.make_contact_sheet(m2, WORK / "reel1c_ep1_play_sheet.png", 4, 4)


def run_batch2():
    specs = [
        ("demo00_open", 0,  46.0),
        ("demo05_ep1",  5,  24.0),
        ("demo16_ep2",  16, 22.0),
        ("demo22_ep3",  22, 22.0),
        ("demo31_ep4",  31, 22.0),
        ("demo38_ep4",  38, 20.0),
        ("demo43_end",  43, 28.0),
    ]
    for nm, did, dur in specs:
        mp4 = rc.record_clip(nm, [], duration_s=dur, boot_patch_fn=make_boot_demo(did))
        rc.make_contact_sheet(mp4, WORK / f"{nm}_sheet.png", 4, 3)


def run_batch3():
    for nm, ep, ms in [("reel3_ep2_play", 1, 0), ("reel3_ep3_play", 2, 0), ("reel3_ep4_final", 3, 4)]:
        ev = cheat_all_weapons(60, step=6) + [(160, 168, B.BTN_A, 0, 0)] + gameplay_choreo(280)
        mp4 = rc.record_clip(nm, ev, duration_s=32.0, boot_patch_fn=make_boot_campaign(ep, ms))
        rc.make_contact_sheet(mp4, WORK / f"{nm}_sheet.png", 4, 4)


if __name__ == "__main__":
    b = sys.argv[1]
    if b == "batch1": run_batch1()
    elif b == "batch2": run_batch2()
    elif b == "batch3": run_batch3()
