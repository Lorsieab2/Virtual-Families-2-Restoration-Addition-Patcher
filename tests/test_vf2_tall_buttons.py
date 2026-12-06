"""A long answer wraps inside its button and the button grows to fit (the coordinator, 12-06, after the live check of
#611: "A long answer must wrap inside its button, and the button art grows to fit it. VF1 #163 did this: the middle row
of the game's own button image is repeated, the rounded top and bottom are kept, and the click area grows. Do the same
in VF2, with a test."). Also: the scroll arrows only while the text shown is longer than its box ("Hide them on an
outcome page that fits"), and "Pick This Event" never overflows its green button ("grow the button or wrap").

* the pure part of the generated helper (VF2TallWrap / VF2TallSlot / VF2TallSlices / VF2TallTops, a port of VF1's
  ingame_wrap.h) is built alone and run: lines, heights, the art's three parts and the answers' places;
* the game's own objects (with VF2_DESKTOP_OBJ_DIR): every call and field the in-game part uses is the game's;
* the generator's C++: where the popup and the Pick an Event chooser use it.
"""
from __future__ import annotations

import os
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GEN = (ROOT / "work" / "patch_mobile_furniture_pack.py").read_text(encoding="utf-8")
VCVARS = os.environ.get("VF2_VCVARS32", r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")
PURE_START = "// ---- Tall buttons: the pure part"
PURE_END = "// ---- end of the pure tall-button part"


def helper_cpp() -> str:
    return GEN.split('special_upgrade_helper_cpp = r"""', 1)[1].split('""".lstrip()', 1)[0]


def func(text: str, head: str) -> str:
    body = text[text.index(head):]
    return body[:body.index("\n}\n") + 3]


def code_only(text: str) -> str:
    return "\n".join(line.split("//", 1)[0] for line in text.splitlines())


HARNESS = r'''
#include <stdio.h>
#include <string.h>
@PURE@
// Each byte 10 wide (a UTF-8 letter's bytes 10 together), as a stand-in for the game's font.
static int Measure(void *, const char *s, int n) {
    int w = 0;
    for (int i = 0; i < n; ++i) if (((unsigned char)s[i] & 0xC0) != 0x80) w += 10;
    return w;
}
static void wrap(const char *text, int width) {
    int starts[64], lens[64];
    int n = VF2TallWrap(text, width, &Measure, 0, starts, lens, 64);
    printf("W|%d", n);
    for (int i = 0; i < n; ++i) printf("|%.*s", lens[i], text + starts[i]);
    printf("\n");
}
int main(int argc, char **argv) {
    (void)argc; (void)argv;
    // VF2's choice button: ultra_wide_button 405 wide; its room VF1's 12 each side
    wrap("Leave the gift on the doorstep and walk away quietly before anyone sees", 405 - 24);
    wrap("Stay", 405 - 24);
    wrap("Pick This Event", 120 - 24);
    wrap("Aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa b", 405 - 24);
    wrap("\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9", 40);
    int slots[] = { VF2TallSlot(1, 26, 50), VF2TallSlot(3, 26, 50), VF2TallSlot(2, 26, 60), VF2TallSlot(2, 20, 50) };
    printf("S|%d|%d|%d|%d\n", slots[0], slots[1], slots[2], slots[3]);
    int cases[][2] = { { 50, 102 }, { 50, 50 }, { 51, 130 }, { 50, 40 } };
    for (int c = 0; c < 4; ++c) {
        int top, mid, bottom;
        VF2TallSlices(cases[c][0], cases[c][1], &top, &mid, &bottom);
        printf("A|%d|%d|%d|%d|%d\n", cases[c][0], cases[c][1], top, mid, bottom);
    }
    int one[4] = { 50, 50, 50, 50 }, tall[4] = { 50, 102, 50, 76 }, tops[4];
    for (int n = 1; n <= 4; ++n) {
        VF2TallTops(one, n, 50, 600, tops);
        printf("T|one|%d", n);
        for (int k = 0; k < n; ++k) printf("|%d", tops[k]);
        printf("\n");
    }
    VF2TallTops(tall, 4, 50, 600, tops);
    printf("T|tall|4|%d|%d|%d|%d\n", tops[0], tops[1], tops[2], tops[3]);
    return 0;
}
'''


@pytest.fixture(scope="module")
def pure(tmp_path_factory) -> dict[str, list[list[str]]]:
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("set VF2_VCVARS32 to Visual Studio's vcvars32.bat")
    cpp = helper_cpp()
    block = cpp[cpp.index(PURE_START):cpp.index(PURE_END)]
    tmp = tmp_path_factory.mktemp("tall_buttons")
    (tmp / "tall.cpp").write_text(HARNESS.replace("@PURE@", block), encoding="ascii")
    build = subprocess.run(f'"{VCVARS}" >nul && cd /d "{tmp}" && cl /nologo /EHsc /W4 /WX tall.cpp /Fe:tall.exe',
                           shell=True, capture_output=True, text=True)
    assert build.returncode == 0, build.stdout + build.stderr
    out = subprocess.run([str(tmp / "tall.exe")], capture_output=True, timeout=60)
    assert out.returncode == 0
    rows: dict[str, list[list[str]]] = {}
    for line in out.stdout.decode("utf-8").splitlines():
        parts = line.split("|")
        rows.setdefault(parts[0], []).append(parts[1:])
    return rows


def test_a_long_answer_wraps_at_spaces_inside_its_button_and_nothing_is_dropped(pure):
    long, short, pick, word, letters = pure["W"]
    text = "Leave the gift on the doorstep and walk away quietly before anyone sees"
    assert int(long[0]) == len(long) - 1 >= 2
    assert all(len(line) * 10 <= 405 - 24 for line in long[1:])
    assert " ".join(long[1:]) == text                         # every word, in order, the breaks at spaces
    assert short == ["1", "Stay"]                             # a label that fits: one line, the game's own button
    assert pick == ["2", "Pick This", "Event"]                # "Pick This Event" on Pick an Event's green button


def test_a_word_wider_than_the_button_is_broken_between_letters_never_inside_one(pure):
    _long, _short, _pick, word, letters = pure["W"]
    assert int(word[0]) == 2 and word[1] == "A" + "a" * 37        # as much of the word as fits, then the rest
    assert word[2] == "a" * 15 + " b"
    assert all(len(line) * 10 <= 405 - 24 for line in word[1:])
    assert int(letters[0]) == 3 and all(line and len(line.encode("utf-8")) % 2 == 0 for line in letters[1:])
    assert "".join(letters[1:]) == "\u00e9" * 10


def test_a_wrapped_answer_keeps_the_room_one_line_has_and_its_art_is_the_buttons_own_three_parts(pure):
    # one line: the button's own height; more: the lines plus the room around one line (VF1's IgAnswerSlot)
    assert pure["S"] == [["50", "102", "86", "70"]]
    for cell, art, top, mid, bottom in ([int(v) for v in row] for row in pure["A"]):
        if art <= cell:                                      # no taller than the image: drawn as it is
            assert (top, mid, bottom) == (cell, 0, 0)
            continue
        assert top == cell // 2 and bottom == cell - top - 1    # the rounded top and bottom kept whole
        assert top + mid + bottom == art                        # the middle row repeated to the answer's height


def test_the_answers_are_placed_the_island_event_dialogs_own_way_from_the_bottom_up(pure):
    one = {int(r[1]): [int(v) for v in r[2:]] for r in pure["T"] if r[0] == "one"}
    # the game's constructor for two answers: the second 2 buttons above the bottom, the first 3.5 (bh 50, panel 600)
    assert one[2] == [600 - 3 * 50 - 50 // 2, 600 - 2 * 50]
    # the popup's earlier places for 1, 3 and 4 (the last 2 above the bottom, 1.5 buttons apart)
    for n in (1, 3, 4):
        assert one[n] == [600 - 2 * 50 - (n - 1 - k) * 75 for k in range(n)]
    tall = [int(v) for v in next(r for r in pure["T"] if r[0] == "tall")[2:]]
    slots = [50, 102, 50, 76]
    assert tall[3] + slots[3] == 600 - 50                     # the last ends a button above the bottom
    for k in range(3):
        assert tall[k] + slots[k] + 25 == tall[k + 1]         # half a button between the answers, any height


# ===================================================================== the game's own objects
def _obj(name: str):
    obj_dir = Path(os.environ.get("VF2_DESKTOP_OBJ_DIR") or ROOT / "work" / "desktop_obj_files")
    if not (obj_dir / name).is_file():
        pytest.skip("needs the B200 desktop objects (work/desktop_obj_files or VF2_DESKTOP_OBJ_DIR)")
    sys.path.insert(0, str(ROOT / "work"))
    from coff_patch import CoffObject
    return CoffObject(obj_dir / name)


def _vtable(obj, name: str) -> list[str]:
    sym = obj.symbol(name)
    sec = obj.section(sym.section)
    relocs, at = {}, sec.reloc_ptr
    for _ in range(sec.nreloc):
        va, index, _kind = struct.unpack_from("<IIH", obj.buf, at)
        at += 10
        relocs[va - sym.value] = obj.symbol_by_index[index].name
    return [relocs[k] for k in sorted(relocs) if k >= 0]


def test_every_game_call_and_table_the_tall_buttons_name_is_the_games():
    cpp = helper_cpp()
    for obj_name, symbol in (("ldwScene.obj", "?GetBounds@ldwScene@@QAEXAAUldwRect@@@Z"),
                             ("ldwButton.obj", "??_7ldwButton@@6B@"),
                             ("ldwFont.obj", "?GetWidth@ldwFont@@QAEHPBDM@Z"),
                             ("ldwFont.obj", "?GetHeight@ldwFont@@QAEHPBD@Z")):
        assert f"={symbol}\")" in cpp, symbol
        obj = _obj(obj_name)
        assert obj.symbol(symbol).section > 0, symbol          # defined there (and external: the linker's)
    window = _obj("ldwGameWindow.obj")
    assert window.symbol("?Draw@ldwGameWindow@@QAEXPAVldwImage@@HHAAUldwRect@@M@Z").section > 0
    assert "void Draw(ldwImage *image, int x, int y, ldwRect &source, float alpha);" in cpp
    assert _obj("ldwImage.obj").symbol("?GetCellRect@ldwImageGrid@@QAEXHAAUldwRect@@@Z").section > 0
    assert "void GetCellRect(int cell, ldwRect &rect);" in cpp
    # the button's own table: +04h SetPos, +0Ch / +10h its size (the popup's VF2EventPopupButtonSize / Place)
    button = _vtable(_obj("ldwButton.obj"), "??_7ldwButton@@6B@")
    assert button[1] == "?SetPos@ldwButton@@UAEXHH@Z" and button[3] == "?GetWidth@ldwButton@@UAEHXZ"
    # theMessageBoxDlg: 15 calls, +34h its DrawNoFadeScene (drawn before the controls, as the island-event dialog's)
    box = _vtable(_obj("theMessageBoxDlg.obj"), "??_7theMessageBoxDlg@@6B@")
    assert len(box) == 15 and box[0x34 // 4] == "?DrawNoFadeScene@theMessageBoxDlg@@MAEXXZ"
    assert "static void *gVF2TallBoxVtable[15];" in cpp and "gVF2TallBoxVtable[0x34 / 4] = (void *)&VF2TallBoxDraw;" in cpp


def test_the_button_draws_its_image_frame_at_its_box_and_none_without_an_image():
    """ldwButtonImpl::Draw(frame): nothing when hidden (+28h); the scene's bounds plus the box's left/top (+10h, +14h);
    the image (+3Ch) only when there is one: so a tall button (image kept aside) draws no art of its own."""
    capstone = pytest.importorskip("capstone")
    obj = _obj("ldwButton.obj")
    sym = obj.symbol("?Draw@ldwButtonImpl@@QAEXH@Z")
    sec = obj.section(sym.section)
    code = bytes(obj.buf[sec.raw_ptr + sym.value:sec.raw_ptr + sym.value + 0x80])
    ops = [(i.mnemonic, i.op_str) for i in capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32).disasm(code, 0)]
    assert ("cmp", "byte ptr [ebx + 0x28], 0") in ops
    assert ("add", "edx, dword ptr [ebx + 0x10]") in ops and ("add", "edx, dword ptr [ebx + 0x14]") in ops
    at = ops.index(("mov", "eax, dword ptr [ebx + 0x3c]"))
    assert ops[at + 2] == ("test", "eax, eax") and ops[at + 3][0] == "je"


def test_pick_this_event_uses_the_message_boxs_own_first_button_image_and_font():
    """theMessageBoxDlg::Init: its first button (id 1, the green Yes place) is image 128h, labelled in GetFont(3)."""
    capstone = pytest.importorskip("capstone")
    obj = _obj("theMessageBoxDlg.obj")
    sym = obj.symbol("?Init@theMessageBoxDlg@@IAEXPBDHW4EMessageBoxType@@00@Z")
    sec = obj.section(sym.section)
    code = bytes(obj.buf[sec.raw_ptr + sym.value:sec.raw_ptr + sym.value + 0x140])
    ops = [(i.mnemonic, i.op_str) for i in capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32).disasm(code, 0)]
    first = ops.index(("push", "0x128"))
    assert ops[first + 3] == ("push", "1")                     # its id
    assert ("push", "3") in ops[first:]                        # its label's font
    room = func(helper_cpp(), "static int VF2TallBoxRoom(const char *label) {")
    assert "strings->GetFont((FontId)3)" in room and "GetImageGrid((EImage)0x128)" in room
    assert "strings->GetFont((FontId)1)" in room               # the message's own font: the blank lines' height


# ===================================================================== the generator's C++
def test_the_popup_measures_every_answer_and_leaves_room_for_the_taller_ones():
    cpp = helper_cpp()
    show = code_only(func(cpp, "static int VF2EventPopupShow(void *scene, const VF2CustomEventsPopup *popup) {"))
    measure = show.index("VF2TallMeasureLabel(s.tall[k], buttonGrid, popup->labels[k] ? popup->labels[k] : \"\", labelFont)")
    room = show.index("int extraLines = ((s.choices > 2 ? (s.choices - 2) * buttonHeight * 3 / 2 : 0) + grown")
    build = show.index("VF2EventPopupPlaceholder(textLines + extraLines);")
    assert measure < room < build                              # measured before the dialog is sized
    assert "grown += slots[k] - buttonHeight;" in show
    place = show.index("VF2TallTops(slots, s.choices, buttonHeight, panelHeight, tops);")
    assert "if (s.choices != 2 || anyTall) {" in show
    apply = show.index("VF2TallApply(s.tall[k], s.buttons[k], false);")
    assert place < apply                                       # grown down from its place, the image still set
    restore = show.index("for (int k = 0; k < 4; ++k) VF2TallRestore(s.tall[k]);")
    modal = show.index("VF2EventPopupDoModalSymbol")
    assert modal < restore < show.index("VF2EventPopupDeleteButton(s.buttons[k], s.buttonShown[k]);")
    assert restore < show.rindex("VF2EventPopupDialogDtorSymbol)(gVF2EventPopupDialog, 0);")   # its own buttons go


def test_a_tall_answer_is_drawn_only_while_it_is_shown_and_the_click_area_is_the_whole_answer():
    cpp = helper_cpp()
    draw = code_only(func(cpp, "static void __fastcall VF2EventPopupDraw(void *dialog, void *) {"))
    assert "if (s.buttonShown[k] && s.tall[k].button) VF2TallDraw(s.tall[k], dialog);" in draw
    apply = code_only(func(cpp, "static void VF2TallApply(VF2TallButton &t, void *button, bool up) {"))
    assert "if (up) box[1] = box[3] - t.slot;" in apply and "else box[3] = box[1] + t.slot;" in apply
    assert "*(ldwImageGrid **)(look + 0x3C) = 0;" in apply     # the game draws no art of its own
    assert '((ldwButton *)button)->SetText("", white, white, white, t.font);' in apply
    tall = code_only(func(cpp, "static void VF2TallDraw(VF2TallButton &t, void *scene) {"))
    assert "t.grid->GetCellRect(state, cell);" in tall         # the frame the game would draw (up, over, down)
    assert tall.count("window->Draw((ldwImage *)t.grid,") == 3
    assert "int shift = state == 2 ? 2 : 0;" in tall           # pressed: 2 down and right, as the game's label
    assert "window->DrawString(line, x + (cw - w) / 2 + shift, first + i * t.lineHeight + shift, white, t.font);" in tall


def test_the_arrows_show_only_while_the_shown_text_is_longer_than_its_box():
    cpp = helper_cpp()
    sync = code_only(func(cpp, "static void VF2EventPopupSyncArrows() {"))
    assert "bool want = s.scroll && s.texts[s.current].lineCount > s.visibleLines;" in sync
    draw = code_only(func(cpp, "static void __fastcall VF2EventPopupDraw(void *dialog, void *) {"))
    assert draw.index("VF2EventPopupSyncArrows();") < draw.index("if (!s.scroll) return;")
    show = code_only(func(cpp, "static int VF2EventPopupShow(void *scene, const VF2CustomEventsPopup *popup) {"))
    assert "VF2EventPopupAddControlSymbol, arrow)" not in show    # never added up front, only by the draw
    assert "VF2EventPopupDeleteButton(s.arrows[a], s.arrowShown[a]);" in show
    message = code_only(func(cpp, "static bool __fastcall VF2EventPopupMessage(void *dialog, void *, int message, long param) {"))
    assert "arrow" not in message.replace("param == 10 || param == 11", "")   # a click never adds or takes them


def test_pick_this_event_grows_up_into_blank_lines_under_the_message():
    cpp = helper_cpp()
    modal = code_only(func(cpp, "static int VF2TallBoxModal(theMessageBoxDlg &box, void *scene) {"))
    assert "VF2TallFindButton(&box, 1)" in modal and "VF2TallApply(t, button, true);" in modal
    assert modal.index("int answer = box.DoModal((ldwScene *)scene, false);") < modal.index("*(void ***)&box = native;")
    assert modal.index("*(void ***)&box = native;") < modal.index("VF2TallRestore(t);")
    room = code_only(func(cpp, "static int VF2TallBoxRoom(const char *label) {"))
    assert "return (t.slot - t.cellHeight + lineHeight - 1) / lineHeight;" in room
    pick = code_only(func(cpp, 'extern "C" void __cdecl VF2PurchasePickEvent() {'))
    lines = pick.index("for (int room = VF2TallBoxRoom(pickButton); room > 0; --room)")
    assert lines < pick.index("theMessageBoxDlg choice(text, 0, true, nextButton, pickButton);")
    assert "char text[640];" in pick
