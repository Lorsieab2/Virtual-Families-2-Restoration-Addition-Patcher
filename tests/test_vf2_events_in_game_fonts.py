"""Every island event is drawn in the game's own popup and fonts (the owner, 12-05: "all island events use the INGAME
FONTS!!!! Especially the added ones!!!"; "why are the new events in a windows dialog rather than in-game
emails/popups???").

With the executable's host version 3, More Events, Custom Events and Pick an Event go to the game's own
CIslandEventDialog (VF2EventPopupShow in the generator), drawn by the game's own font calls only. The DLL's
Windows-font window is left only for an older executable (host version 1 or 2); when the game's popup can't show
an event, nothing happens at all, and no window is shown instead. The Custom Events chooser list stays a Windows window
(it is a list, not an event). The DLL's built harness test is
tests/test_b200_more_events.py::test_with_the_games_popup_no_event_ever_gets_a_windows_window.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GEN = (ROOT / "work" / "patch_mobile_furniture_pack.py").read_text(encoding="utf-8")
DLL = (ROOT / "runtime" / "native" / "b200customevents" / "b200customevents.cpp").read_text(encoding="utf-8")

# Every Windows call that draws text or makes a window, and every Windows font object.
WINDOWS_TEXT = re.compile(
    r"\b(CreateFont\w*|TextOut\w*|ExtTextOut\w*|DrawText\w*|DrawTextEx\w*|MessageBox\w*|DialogBox\w*|CreateDialog\w*|"
    r"CreateWindow\w*|GetDC|BeginPaint|SelectObject|HFONT|LOGFONT\w*|GdiplusStartup|SetWindowText\w*)\b")


def helper_cpp() -> str:
    return GEN.split('special_upgrade_helper_cpp = r"""', 1)[1].split('""".lstrip()', 1)[0]


def event_block() -> str:
    """The generated in-game popup and the waiting picks: from the popup's header to the delivery hook's end."""
    cpp = helper_cpp()
    start = cpp.index("// ---- Events in the game's own popup (host version 3).")
    end_head = 'extern "C" bool __fastcall VF2EventsDeliverPending(void *community, void *) {'
    end = cpp.index("\n}\n", cpp.index(end_head))
    return cpp[start:end]


def func(text: str, head: str) -> str:
    return text.split(head, 1)[1].split("\n}\n", 1)[0]


def code_only(text: str) -> str:
    return "\n".join(line.split("//", 1)[0] for line in text.splitlines())


def test_the_generated_event_popup_uses_no_windows_text_call_or_font():
    block = code_only(event_block())
    assert not WINDOWS_TEXT.findall(block), WINDOWS_TEXT.findall(block)


def test_the_generated_event_popup_draws_with_the_games_own_fonts_only():
    block = code_only(event_block())
    show = func(block, "static int VF2EventPopupShow(void *scene, const VF2CustomEventsPopup *popup) {")
    assert "strings->GetFont((FontId)1);" in show and "strings->GetFont((FontId)2);" in show   # the dialog's own two
    assert "ldwGameWindow *window = ldwGameWindow::Get();" in show
    draw = func(block, "static void __fastcall VF2EventPopupDraw(void *dialog, void *) {")
    assert "ldwGameWindow::Get()->DrawString(line, x, y + i * s.lineHeight, color, font);" in draw
    assert "ldwFont *font = (ldwFont *)VF2EventPopupPointer(0x82C);" in draw          # the dialog's own text font
    assert "s.nativeVtable[0x34 / 4]" in draw                                        # the game's own drawing first
    # every text the popup draws or measures goes through the game's ldwFont / ldwGameWindow
    for call in re.findall(r"\b(DrawString\w*|GetWidth|GetHeight)\(", block):
        assert call in ("DrawString", "DrawStringJustified", "GetHeight", "GetWidth"), call
    # the stand-in event's words are the game's string rows (its own GetString), never a drawn bitmap of ours
    assert "kVF2EventPopupTitleRow" in block and "kVF2EventPopupWordsRow" in block
    assert 'EVENT_POPUP_SLOT_ROWS = (\n    ("eString_VF2EventPopupSlotTitle"' in GEN


def test_the_mouse_wheel_scrolls_a_long_popup_the_vv_way():
    """VV's Scrolling Popups (vvfp_scrolling_popups.c sp_event_watch): an SDL event watch counts SDL_MOUSEWHEEL (0x403,
    its y at +14h) only while a scrolling popup is up; the next draw scrolls 3 lines a notch, the arrows' step."""
    block = code_only(event_block())
    watch = func(block, "static int __cdecl VF2EventPopupWheelWatch(void *, void *event) {")
    assert "*(const unsigned int *)e == 0x403u && gVF2EventPopup.active && gVF2EventPopup.scroll" in watch
    assert "_InterlockedExchangeAdd(&gVF2EventPopupWheel, *(const int *)(e + 0x14));" in watch
    assert "return 1;" in watch                                     # the game still gets the event
    install = func(block, "static void VF2EventPopupInstallWheel() {")
    assert 'GetProcAddress(module, "SDL_AddEventWatch")' in install and "add(&VF2EventPopupWheelWatch, 0);" in install
    draw = func(block, "static void __fastcall VF2EventPopupDraw(void *dialog, void *) {")
    assert "VF2EventPopupScrollBy(-wheel * kVF2EventPopupScrollLines);" in draw
    show = func(block, "static int VF2EventPopupShow(void *scene, const VF2CustomEventsPopup *popup) {")
    assert show.index("if (s.scroll) VF2EventPopupInstallWheel();") < show.index("s.active = true;")
    scroll = func(block, "static void VF2EventPopupScrollBy(int lines) {")
    assert "if (s.firstLine > last) s.firstLine = last;" in scroll and "if (s.firstLine < 0) s.firstLine = 0;" in scroll


def test_the_executable_gives_the_dll_the_games_popup():
    host = helper_cpp().split("static VF2CustomEventsHost gVF2CustomEventsHost = {", 1)[1].split("};", 1)[0]
    assert host.split()[0] == "3," and host.rstrip().endswith("VF2CustomEventsPopupShow,")
    assert "CUSTOM_EVENTS_HOST_VERSION = 3" in GEN
    assert "if (host->version >= 3 && !host->popup) return 0;" in DLL


def test_the_dll_never_falls_back_to_its_window_with_the_games_popup():
    ask = func(DLL, "static int CeAsk(const wchar_t *title, const wchar_t *text, int person, bool email, int count,")
    game, older = ask.split("    // An older executable (host version 1 or 2) only:", 1)
    assert "bool game = gHost && gHost->version >= 3 && gHost->popup;" in game
    assert "pick = gHost->popup(&p);" in game and "return CE_NOT_SHOWN;" in game
    assert "CeShowPopup" not in game                       # no Windows window on the game's path, ever
    assert "CeShowPopup(" in older
    # the DLL's window is reached only from CeAsk's older-executable branch
    calls = [m.start() for m in re.finditer(r"\bCeShowPopup\(", DLL)]
    definition = DLL.index("static int CeShowPopup(")
    ask_start = DLL.index("static int CeAsk(")
    ask_end = DLL.index("\n}\n", ask_start)
    assert all(c == definition + len("static int ") or ask_start < c < ask_end for c in calls)
    # an event the game could not show has no effect and is not counted
    assert "if (pick == CE_NOT_SHOWN) {" in func(DLL, "static int MePlay(int index, int person) {")
    happen = func(DLL, "static bool MeHappen(int index, int person) {")
    assert happen.index("if (choice == CE_NOT_SHOWN) return false;") < happen.index("gHost->effect(ME_EVENT_DONE")


def test_the_executable_calls_only_the_list_window_and_the_in_game_plays():
    cpp = helper_cpp()
    for name in ("B200CustomEvents_Play", "B200CustomEvents_MorePlay\""):
        assert f'"{name.rstrip(chr(34))}"' not in cpp, name               # the old Windows-window entry points
    for name in ("B200CustomEvents_Choose", "B200CustomEvents_CustomPlay", "B200CustomEvents_MorePlayIndex",
                 "B200CustomEvents_MoreIndex", "B200CustomEvents_MoreKind", "B200CustomEvents_MoreCan"):
        assert f'"{name}"' in cpp, name
