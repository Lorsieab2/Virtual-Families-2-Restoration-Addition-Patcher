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


def _dialog_code(name: str, obj_name: str = "IslandEvents.obj", size: int = 0) -> list[tuple[int, str, str, str]]:
    """The game's own method `name` (of IslandEvents.obj by default), disassembled, each instruction with its
    relocation's symbol: up to its first `ret`, or, given `size`, its first `size` bytes (a method with an early
    return)."""
    import os
    import struct
    import sys
    import pytest
    capstone = pytest.importorskip("capstone")
    obj_dir = Path(os.environ.get("VF2_DESKTOP_OBJ_DIR") or ROOT / "work" / "desktop_obj_files")
    if not (obj_dir / obj_name).is_file():
        pytest.skip("needs the B200 desktop objects (work/desktop_obj_files or VF2_DESKTOP_OBJ_DIR)")
    sys.path.insert(0, str(ROOT / "work"))
    from coff_patch import CoffObject
    obj = CoffObject(obj_dir / obj_name)
    sym = obj.symbol(name)
    sec = obj.section(sym.section)
    relocs, at = {}, sec.reloc_ptr
    for _ in range(sec.nreloc):
        va, index, _kind = struct.unpack_from("<IIH", obj.buf, at)
        at += 10
        relocs[va - sym.value] = obj.symbol_by_index[index].name
    start = sec.raw_ptr + sym.value
    out = []
    for ins in capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32).disasm(bytes(obj.buf[start:start + (size or 0x800)]), 0):
        target = next((relocs[k] for k in range(ins.address, ins.address + ins.size) if k in relocs), "")
        out.append((ins.address, ins.mnemonic, ins.op_str, target))
        if ins.mnemonic == "ret" and not size:
            break
    return out


def test_the_games_own_dialog_uses_font_1_for_its_words_and_font_2_for_its_buttons():
    """The fonts the popup copies are the game's own dialog's (the owner, 12-05, via the VV chat: the choice buttons,
    the third and fourth too, use exactly the font the game's own event dialog gives its buttons). CIslandEventDialog's
    constructor keeps GetFont(1) at +0x82C, which its DrawNoFadeScene draws the title and the text with, and labels OK
    and both choice buttons with GetFont(2) in white (cLdwWhite). VF2 has no other button font for this dialog."""
    ctor = _dialog_code("??0CIslandEventDialog@@QAE@PAVCIslandEvent@@@Z")
    get_font = "?GetFont@theStringManager@@QAEPAVldwFont@@W4FontId@@@Z"
    set_text = "?SetText@ldwButton@@QAEXPBDUldwColor@@11PAVldwFont@@@Z"
    fonts = []
    for i, (_a, mnemonic, _ops, target) in enumerate(ctor):
        if mnemonic == "call" and target == get_font:
            pushed = next(ops for _x, m, ops, _t in reversed(ctor[:i]) if m == "push")
            fonts.append(int(pushed, 0))
    assert fonts == [1, 2, 2, 2]                          # the words' font, then OK's and the two choice buttons'
    assert ctor[next(i for i, x in enumerate(ctor) if x[3] == get_font) + 3][1:3] == ("mov", "dword ptr [ebx + 0x82c], eax")
    assert sum(1 for x in ctor if x[3] == set_text) == 3
    assert sum(1 for x in ctor if x[3] == "?cLdwWhite@@3UldwColor@@B") >= 2       # the choice buttons' white
    draw = _dialog_code("?DrawNoFadeScene@CIslandEventDialog@@MAEXXZ")
    text_calls = [i for i, x in enumerate(draw) if x[3].startswith(("?DrawString@ldwGameWindow", "?DrawStringCentered",
                                                                      "?DrawStringJustified"))]
    assert len(text_calls) == 3                           # the title (left or centered) and the text
    assert all(any(ops.endswith("dword ptr [esi + 0x82c]") for _a, _m, ops, _t in draw[max(0, i - 16):i])
               for i in text_calls)                   # every one with the font kept at +0x82C (GetFont(1))
    # ... and the popup gives every label (the dialog's two buttons and the added third and fourth) that same font
    show = func(code_only(event_block()), "static int VF2EventPopupShow(void *scene, const VF2CustomEventsPopup *popup) {")
    assert "ldwFont *labelFont = strings->GetFont((FontId)2);" in show
    assert "for (int k = 0; k < s.choices; ++k)" in show
    assert "->SetText(labels[k], white, white, white, labelFont);" in show


def test_the_font_ids_are_these_font_pictures_and_the_words_are_the_canvas_color():
    """The owner (12-05): "check what font vf uses for its island events". theStringManager::LoadFonts keeps
    Segoe24 / Segoe24Bold / Segoe32Bold / Segoe36Bold at +10h / +14h / +18h / +1Ch and GetFont(id) returns
    [this + 10h + id*4]: id 1 is Segoe24Bold (Segoe24Bold.png, 19 px), id 2 Segoe32Bold (Segoe32Bold.png, 26 px).
    The dialog's words are its +834h color. The constructor first stores cLdwBlack there, then, once it knows the
    canvas, overwrites it with theGraphicsManager::GetTextColorForCanvas(canvas): canvas 1 (an Email Event) is
    FF804C05h, canvas 2 (a Popup Event) cLdwWhite. The game draws a popup's title and words white (live check 12-05,
    shots 35-popup-wait and 78-closed): an earlier reading of only the first store said black, and was wrong. The
    buttons' labels are cLdwWhite; the popup's scrolled lines and outcome text use the dialog's own +82Ch font and
    +834h color (so they always match the game's words), its buttons GetFont(2) in white."""
    load = _dialog_code("?LoadFonts@theStringManager@@QAEXXZ", "theStringManager.obj")
    made = [(t, next(ops for _a, m, ops, _t in load[i + 1:] if m == "mov" and ops.startswith("dword ptr [esi + 0x")))
            for i, (_a, _m, _o, t) in enumerate(load) if t.startswith("??0Segoe")]
    assert made == [("??0Segoe24Bold@@QAE@XZ", "dword ptr [esi + 0x14], eax"),
                    ("??0Segoe24@@QAE@XZ", "dword ptr [esi + 0x10], eax"),
                    ("??0Segoe32Bold@@QAE@XZ", "dword ptr [esi + 0x18], eax"),
                    ("??0Segoe36Bold@@QAE@XZ", "dword ptr [esi + 0x1c], eax")]
    get = _dialog_code("?GetFont@theStringManager@@QAEPAVldwFont@@W4FontId@@@Z", "theStringManager.obj")
    assert ("mov", "eax, dword ptr [ecx + eax*4 + 0x10]") in [(m, o) for _a, m, o, _t in get]
    ctor = _dialog_code("??0CIslandEventDialog@@QAE@PAVCIslandEvent@@@Z", size=0x6cd)   # past its early return
    assert ctor[-1][1:3] == ("ret", "4")
    stores = [(i, o) for i, (_a, m, o, _t) in enumerate(ctor) if m == "mov" and o.startswith("dword ptr [ebx + 0x834],")]
    assert [o for _i, o in stores] == ["dword ptr [ebx + 0x834], 0xff000000",      # cLdwBlack first ...
                                       "dword ptr [ebx + 0x834], eax"]             # ... then the canvas color
    canvas_call = max(i for i, x in enumerate(ctor[:stores[1][0]])
                      if x[3] == "?GetTextColorForCanvas@theGraphicsManager@@QAE?AUldwColor@@H@Z")
    assert stores[1][0] - canvas_call <= 3                                         # its result, stored at once
    colors = {a: (m, o, t) for a, m, o, t in _dialog_code(
        "?GetTextColorForCanvas@theGraphicsManager@@QAE?AUldwColor@@H@Z", "theGraphicsManager.obj", size=0x44)}
    assert colors[0x0f][:2] == ("sub", "eax, 1") and colors[0x12][:2] == ("je", "0x34")     # canvas 1 ...
    assert colors[0x34][:2] == ("mov", "dword ptr [ebp + 8], 0xff804c05")              # ... an e-mail: FF804C05h
    assert colors[0x14][:2] == ("sub", "eax, 1") and colors[0x17][:2] == ("je", "0x27")     # canvas 2 ...
    assert colors[0x27][2] == "?cLdwWhite@@3UldwColor@@B"                               # ... a popup: white
    block = code_only(event_block())
    draw = func(block, "static void __fastcall VF2EventPopupDraw(void *dialog, void *) {")
    assert "color.value = (unsigned int)VF2EventPopupField(0x834);" in draw
    assert "static const ldwColor kVF2EventPopupWhite = { 0xFFFFFFFFu };" in block    # cLdwWhite's value
    assert "GetFont((FontId)0)" not in block and "GetFont((FontId)3)" not in block    # no other font anywhere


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
    ask = func(DLL, "static int CeAskFour(const wchar_t *title, const wchar_t *text, int person, bool email, int count,")
    game, older = ask.split("    // An older executable (host version 1 or 2) only:", 1)
    assert "bool game = gHost && gHost->version >= 3 && gHost->popup;" in game
    assert "pick = CeAnswersKeys(p);" in game             # the game's popup, with the number keys
    answers = (ROOT / "runtime" / "native" / "b200customevents" / "b200customevents_answers.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert "gHost->popup(&p)" in func(answers, "static int CeAnswersKeys(const VF2CustomEventsPopup &p) {")
    assert "CeShowPopup" not in answers and "return CE_NOT_SHOWN;" in game
    assert "CeShowPopup" not in game                       # no Windows window on the game's path, ever
    assert "CeShowPopup(" in older
    # the DLL's window is reached only from CeAskFour's older-executable branch
    calls = [m.start() for m in re.finditer(r"\bCeShowPopup\(", DLL)]
    definition = DLL.index("static int CeShowPopup(")
    ask_start = DLL.index("static int CeAskFour(")
    ask_end = DLL.index("\n}\n", ask_start)
    assert all(c == definition + len("static int ") or ask_start < c < ask_end for c in calls)
    # an event the game could not show has no effect and is not counted
    me = func(DLL, "static int MePlay(int index, int person) {")
    assert "if (pick == CE_NOT_SHOWN || pick == CE_UNANSWERED) {" in me
    assert "return pick == CE_UNANSWERED ? -1 : CE_NOT_SHOWN;" in me     # not answered: shown, no effect
    happen = func(DLL, "static int MeHappen(int index, int person) {")
    assert happen.index("if (choice == CE_NOT_SHOWN) return 0;") < happen.index("gHost->effect(ME_EVENT_DONE")


def test_the_executable_calls_only_the_list_window_and_the_in_game_plays():
    cpp = helper_cpp()
    for name in ("B200CustomEvents_Play", "B200CustomEvents_MorePlay\""):
        assert f'"{name.rstrip(chr(34))}"' not in cpp, name               # the old Windows-window entry points
    for name in ("B200CustomEvents_Choose", "B200CustomEvents_CustomPlay", "B200CustomEvents_MorePlayIndex",
                 "B200CustomEvents_MoreIndex", "B200CustomEvents_MoreKind", "B200CustomEvents_MoreCan"):
        assert f'"{name}"' in cpp, name
