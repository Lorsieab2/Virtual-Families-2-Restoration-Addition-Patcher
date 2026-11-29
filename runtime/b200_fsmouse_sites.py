"""Fix Vanilla Game Bugs, the full screen mouse: every site in the B200 Virtual Families 2 executable (core variant).

Single source of truth for every place of the game the companion DLL vf2fsmouse_b200.dll relies on. It is a port of
the Virtual Families 1 Fun Patcher's vf1fsmouse.dll (its #116), itself the Virtual Villagers Fun Patcher's
"VVFP Fullscreen Mouse.dll": Virtual Families 2 ships the very same SDL2.dll (SDL 2.0.3, SHA-256 D1972860...FABD) and
the same LDW engine event pump.

THE STOCK BUG.  The game draws a fixed 1024x768 picture (theGameState's GetGameWindowWidth / Height, +25CD8h / +25CDCh,
set to 400h / 300h by theGameState's constructor) and lets SDL stretch it over the window (ldwGameWindowImpl's
constructor calls SDL_RenderSetLogicalSize(renderer, w, h)), with black bars when the window is not 4:3. Full screen
is "full screen desktop" (SDL_SetWindowFullscreen(window, 1001h)) and ldw.ini ships FullScreen=1. SDL converts the
coordinates of its own mouse EVENTS to the picture's pixels (its renderer's event watch), but the game never reads
them: on every move, press and release its event pump (ldwGameWindowImpl::CheckForEvents) asks SDL_GetMouseState,
and SDL 2.0.3 answers that in WINDOW pixels. In full screen, or in any window bigger than 1024x768, the game thinks
the pointer is further right and further down than it is: clicks land on the wrong things and the right and bottom
of the picture can't be reached.

THE FIX.  The DLL replaces the game's two import table entries SDL_GetMouseState and SDL_WarpMouseInWindow (no byte
of the game's code or of SDL2.dll is written): SDL_GetMouseState's answer is converted exactly as SDL converts its own
events (the renderer's viewport and scale), kept inside the picture; the pointer warp is converted back.

EVERY CALLER.  An import table entry is shared by every caller, so the DLL may only replace it when it knows every
one of them. The B200 link has TEN calls of SDL_GetMouseState and ONE of SDL_WarpMouseInWindow (the retail
"Virtual Families 2.exe", the original game's own build, has 8 and 1: it is a different compile of the same engine).
All of them are in the engine's own two object files, ldwGameWindow.obj and ldwEventManager.obj (the PINS below are
those functions, byte for byte, OBJ_SYMBOLS names each); no patcher code, generated or companion, reads the mouse.
Each one wants the picture's pixels, and none converts the answer itself (the executable imports none of SDL's
SDL_RenderGetScale, SDL_RenderGetViewport or SDL_RenderGetLogicalSize):

* ldwGameWindowImpl::CheckForEvents (the pump): its three calls (button up, button down, motion) hand (x, y) to
  ldwEventManager::HandleMouse (kinds 3, 2, 1) -- the bug;
* ldwGameWindow::GetCursorPos: the pointer for the game's code (the tool in the hand is drawn there, ToolTray);
* ldwGameWindowImpl::Update: draws the game's own pointer picture at (x, y) into the 1024x768 picture, and shows the
  system pointer at the picture's edge (x <= 0, x >= width - 1, likewise y);
* ldwGameWindow::MakeFullScreen / MakeWindowed / ~ldwGameWindow and ldwGameWindowImpl's constructor: keep (x, y) at
  +50h / +54h, and Update warps the pointer back there 60 frames later (SDL_WarpMouseInWindow, the one warp call);
  CheckForEvents puts the middle of the picture (+8h / 2, +0Ch / 2) there when the window is resized. Those are
  picture pixels too, so the warp is converted back. The constructor's call happens before the DLL starts, while the
  window is exactly the picture's size (scale 1): its numbers are the same either way;
* ldwEventManager::GetLeftButtonDown: buttons only, SDL_GetMouseState(NULL, NULL); unchanged.

So nothing is converted twice. The DLL holds no address: the image is relocated (DYNAMICBASE) and every matrix variant
links the functions elsewhere, so it finds each import table entry through the import directory, the one `jmp [entry]`
thunk of each, every call rel32 to that thunk in the executable sections, and each pinned function (relocated 32-bit
fields and call/jmp rel32 displacements are wildcards, found exactly once, its pinned calls calling the thunk). It
installs only when the calls found are exactly the pinned calls; one call more or less, anywhere, and it installs
nothing. runtime/tools/gen_b200_fsmouse_sites.py proves it on the core variant and every other executable given.
"""
from __future__ import annotations

IMAGE_BASE = 0x400000
DLL_NAME = "vf2fsmouse_b200.dll"
STARTUP_EXPORT = "B200FullscreenMouse_Startup"
INSTALLED_EXPORT = "B200FullscreenMouse_Installed"
MOUSE_STATE_IMPORT = "SDL_GetMouseState"
WARP_IMPORT = "SDL_WarpMouseInWindow"
# Imports that would let game code convert the mouse itself (it imports none of them: nothing is converted twice).
CONVERSION_IMPORTS = ("SDL_RenderGetScale", "SDL_RenderGetViewport", "SDL_RenderGetLogicalSize")
# The game's picture (theGameState's constructor: +25CD8h = 400h, +25CDCh = 300h).
PICTURE_W = 1024
PICTURE_H = 768


class Pin:
    """One whole stock function of the core executable (code only; CheckForEvents' jump tables are left out).

    mouse: offsets of its `call <SDL_GetMouseState thunk>` (the E8 byte); warp: of its SDL_WarpMouseInWindow call.
    """

    def __init__(self, name, va, hexbytes, mouse, warp, note):
        self.name = name
        self.va = va
        self.bytes = bytes.fromhex(hexbytes)
        self.mouse = tuple(mouse)
        self.warp = tuple(warp)
        self.note = note


PINS = [
    Pin("gw_impl_ctor", 0x476180, (
        "558BEC81ECD8000000A100E7590033C58945FC8B550C8B451053568BF1899530FFFFFF8B4D088D5E40576804203616C7"
        "0600000000894604894E0889560CC746180000000066C7461C010066C7461F0101C7462400000000C7462800000000C7"
        "462C00000000C70300000000C7430400000000C7464800000000C7464C00000000C7465000000000C7465400000000C7"
        "465C00000000898D2CFFFFFFC7466000000000C7466400000000C7466800000000C7466C00000000E883A205008BF8FF"
        "7718FF7714FF7710FF770C6A20FFB530FFFFFFFFB52CFFFFFF6A00E83CA2050057894630E85DA2050083C428837E3000"
        "7517E83DA205008A088D400184C975F7C6461D01E9C2010000E802F3FFFF8BBD2CFFFFFF8BC86A20FFB530FFFFFF8B10"
        "57680000FF2F680000FF2FFF521450E830A20500FFB530FFFFFF8946385750E844A205008D46445053FF7638E825A205"
        "008D464C508D7E4857FF7638E821A205006A006AFFFF7638E84BA2050083C448894634FFB530FFFFFFFFB52CFFFFFF6A"
        "01680420361650E832A205006840A24F006848A24F0089463CE814A20500FFB530FFFFFFFFB52CFFFFFFFF7634E818A2"
        "050068FF0000006A006A006A00FF7634E80BA20500FF7634E809A2050083C440FF7634E80AA205008B852CFFFFFF83C4"
        "048946688B8530FFFFFFC7466000000000C746640000000089466CE80AA10500894678C746701E000000C74674210000"
        "00E8FAF1FFFF8BC88B108B4230FFD088461EC74650FFFFFFFF84C0756E8D852CFFFFFFC78528FFFFFF00000000508D85"
        "28FFFFFFC7852CFFFFFF0000000050E8B0A005008B8528FFFFFF8946508B852CFFFFFF8946548D46445053FF7638C746"
        "583C000000E8FCA005008D464C5057FF7638E8FBA005006801100000FF7638E8FAA0050083C428C6461F016A0168E869"
        "4F006864A24F00E88EA0050083C40850E89DA0050050FF7638E8ACA005006801040000E8DEA0050083C4148B4DFC8BC6"
        "5F5E33CD5BE8B6A405008BE55DC21400"
    ), (0x24F,), (), "ldwGameWindowImpl::ldwGameWindowImpl: makes the window (resizable, 20h), the renderer and "
                     "the logical size; starting in full screen it keeps the pointer at +50h / +54h."),
    Pin("gw_dtor", 0x476460, (
        "558BEC83EC08568B3185F60F84A5000000807E1D007506C6461D018B3185F60F8491000000807E1E00755B8D45FCC745"
        "F800000000508D45F8C745FC0000000050E8DE9F05008B45F86A00FF76388946508B45FC894654C746583C000000E84B"
        "A00500FF764CFF7648FF7638E82BA00500FF7644FF7640FF7638E811A0050083C428C6461E01FF7638E826A00500FF76"
        "34E878A00500FF7630E8A49F0500FF763CE862A00500E869A005006A7C56E8EDA0050083C4185E8BE55DC3"
    ), (0x41,), (), "ldwGameWindow::~ldwGameWindow: leaving full screen as the game closes, keeps the pointer at "
                    "+50h / +54h."),
    Pin("gw_check_for_events", 0x479470, (
        "558BEC83EC54A100E7590033C58945FC568D45C48BF150E8A070050083C40485C00F84DC020000660F1F840000000000"
        "8B4DC481F9030300000F87FD0100000F84C001000081F900020000776A741581F9000100000F8581020000C6461D01E9"
        "780200008A45D03C05752E837E50FF7406837E580A7F168B4608992BC2D1F88946508B460C992BC2D1F8894654C74658"
        "0A000000E9430200003C0B7509C6462001E9360200003C0A0F852E020000C6462000E9250200008D8100FDFFFF83F801"
        "0F87160200008B55D881FA3A0000407F7074648D42F883F8770F87FD0100000FB6809C974700FF248584974700B8E803"
        "0000E9EC000000B8F5030000E9E2000000B8EA030000E9D8000000B8EB030000E9CE00000081F9000300000F85BB0100"
        "006A08526A05E835AFFFFF8BC8E8AEB1FFFFE9A5010000B8FA030000E9A20000008D82C5FFFFBF83F8170F878C010000"
        "FF248514984700B8FB030000E982000000B8FC030000EB7BF745DC000300000F858A010000B8FD030000EB67B8FE0300"
        "00EB60B8FF030000EB59B800040000EB52B801040000EB4BB802040000EB44B803040000EB3DB8EC030000EB36B8ED03"
        "0000EB2FB8EE030000EB28B8EF030000EB21B8F0030000EB1AB8F1030000EB13B8F2030000EB0CB8F3030000EB05B8F4"
        "030000525033C081F9000300000F95C083C00650E867AEFFFF8BC8E8E0B0FFFFE9D70000008D4DD08D51010F1F440000"
        "8A014184C075F92BCA83F9010F85BA0000000FBE45D0506A006A05E830AEFFFF8BC8E8A9B0FFFFE9A000000081E90004"
        "0000746683E901743383E9010F858A000000807DD4010F85800000008D45C0894DBC508D45BC894DC050E8A56D050083"
        "C408FF75C0FF75BC6A03EB54807DD401755A8D45B8C745B400000000508D45B4C745B80000000050E8776D050083C408"
        "FF75B8FF75B46A02EB268D45B0C745AC00000000508D45ACC745B00000000050E84F6D050083C408FF75B0FF75AC6A01"
        "E88BADFFFF8BC8E8D4B0FFFF8D45C450E8D76D050083C40485C00F8540FDFFFF5E8B4DFC33CDE8A57105008BE55DC3C6"
        "461D018B4DFC33CD5EE8927105008BE55DC3"
    ), (0x26A, 0x298, 0x2C0), (), "ldwGameWindowImpl::CheckForEvents, the event pump: for a left button release "
                                  "(+26Ah), press (+298h) and a move (+2C0h) it asks SDL_GetMouseState and hands "
                                  "(x, y) to ldwEventManager::Get()->HandleMouse(kind 3 / 2 / 1) (+2D0h, +2D7h)."),
    Pin("gw_get_cursor_pos", 0x47C490, (
        "558BEC568B75088D4E04C701000000005156C70600000000E8D73F050083C4088BC65E5DC20400"
    ), (0x18,), (), "ldwGameWindow::GetCursorPos: the pointer as an ldwPoint, for the game's code."),
    Pin("gw_make_full_screen", 0x47C520, (
        "558BEC83EC08568B31807E1E0074648D45FCC745F800000000508D45F8C745FC0000000050E83A3F05008B45F8894650"
        "8B45FC8946548D4644508D4640C746583C00000050FF7638E8893F05008D464C508D464850FF7638E8853F0500680110"
        "0000FF7638E8843F050083C42866C7461E00015E8BE55DC3"
    ), (0x25,), (), "ldwGameWindow::MakeFullScreen: keeps the pointer at +50h / +54h, warped back in 60 frames "
                    "(+58h = 3Ch), then SDL_SetWindowFullscreen(1001h)."),
    Pin("gw_make_windowed", 0x47C5A0, (
        "558BEC83EC08568B31807E1E00755B8D45FCC745F800000000508D45F8C745FC0000000050E8BA3E05008B45F86A00FF"
        "76388946508B45FC894654C746583C000000E8273F0500FF764CFF7648FF7638E8073F0500FF7644FF7640FF7638E8ED"
        "3E050083C428C6461E015E8BE55DC3"
    ), (0x25,), (), "ldwGameWindow::MakeWindowed: keeps the pointer at +50h / +54h the same way."),
    Pin("gw_update", 0x47C8A0, (
        "558BEC83EC08568D45FCC745F800000000508D45F8C745FC00000000508BF1E8C03B05008B4DFC83C408807E1E008B55"
        "F8742685D27E1485C97E108B4608483BD07D088B460C483BC87C0E807E2000752EC64620016A01EB18807E2000742083"
        "7E24007506807E1F007514C64620006A00E80A3C05008B55F883C4048B4DFC8B462485C0741C807E1F007416807E2000"
        "75102B4E2C2B56285152508BCEE81ED3FFFF8B461885C0740950E8C17FFFFF83C404E8333B05008B4E783BC173102BC8"
        "3B4E74730951E8253B050083C404E8173B05000346748946788B4630FF7010FF70146A00FF763CE8B83B0500FF7634E8"
        "C23B05006A006A00FF763CFF7634E8B93B0500FF7634E8B73B05008B565083C42883FAFF74238B4E588D41FF89465885"
        "C97916FF765452FF7638E84B3B050083C40CC74650FFFFFFFF8BCEE890CAFFFF5E8BE55DC3"
    ), (0x1F,), (0x12A,), "ldwGameWindowImpl::Update, once a frame: the pointer (+1Fh) for the edge test and the "
                          "game's own pointer picture, drawn into the picture at (x - +28h, y - +2Ch); when +58h "
                          "runs out, SDL_WarpMouseInWindow(window, +50h, +54h) (+12Ah)."),
    Pin("em_get_left_button_down", 0x4745B0, (
        "6A006A00E8CBBE050083C4082401C3"
    ), (0x04,), (), "ldwEventManager::GetLeftButtonDown: SDL_GetMouseState(NULL, NULL) & 1, buttons only."),
]

# The object file and function each pin is (the generator checks it when the desktop object files are there).
OBJ_SYMBOLS = {
    "gw_impl_ctor": ("ldwGameWindow.obj", "??0ldwGameWindowImpl@@QAE@HHHPBD_N@Z"),
    "gw_dtor": ("ldwGameWindow.obj", "??1ldwGameWindow@@AAE@XZ"),
    "gw_check_for_events": ("ldwGameWindow.obj", "?CheckForEvents@ldwGameWindowImpl@@AAEXXZ"),
    "gw_get_cursor_pos": ("ldwGameWindow.obj", "?GetCursorPos@ldwGameWindow@@QAE?AUldwPoint@@XZ"),
    "gw_make_full_screen": ("ldwGameWindow.obj", "?MakeFullScreen@ldwGameWindow@@QAEXXZ"),
    "gw_make_windowed": ("ldwGameWindow.obj", "?MakeWindowed@ldwGameWindow@@QAEXXZ"),
    "gw_update": ("ldwGameWindow.obj", "?Update@ldwGameWindowImpl@@QAEXXZ"),
    "em_get_left_button_down": ("ldwEventManager.obj", "?GetLeftButtonDown@ldwEventManager@@SA_NXZ"),
}

MOUSE_STATE_CALLS = sum(len(p.mouse) for p in PINS)      # 10
WARP_CALLS = sum(len(p.warp) for p in PINS)              # 1

# For the harness only (never given to the DLL): the pump's calls of ldwEventManager::Get and ::HandleMouse.
PUMP_PIN = "gw_check_for_events"
PUMP_CALL_EVENT_MANAGER = 0x2D0
PUMP_CALL_HANDLE_MOUSE = 0x2D7
# HandleMouse's kinds (the pushes before the shared call): release 3, press 2, move 1.
PUMP_KINDS = {0x26A: 3, 0x298: 2, 0x2C0: 1}
