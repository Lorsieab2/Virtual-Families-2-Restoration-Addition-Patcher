"""The added events' popup is laid out like Virtual Families 1's (the owner, 2026-12-08: "all this should be in a
single popup, with scrollbars!!! ... use vvs approach ... for both vf games"; "yeah fix the giant white space too and
other stupid stuff like this!!"). The owner's screenshots showed a huge gap above an e-mail's "Subject:", words spread
far apart, the answers far below the text and a closing quote alone on a line.

* the pure part of the generated helper (VF2PopupWrap / VF2PopupGlued / VF2PopupBoxLines / VF2PopupAnswerTops /
  VF2PopupAnswerLines, a port of VF1's ingame_wrap.h) is built alone and run;
* the game's own objects (with VF2_DESKTOP_OBJ_DIR): the island-event dialog built for an event with only OK puts an
  e-mail's text right under its title (no picture's room), and its OK under the text;
* the generator's C++: the popup is built that way, every line is drawn left-aligned by the game's DrawString (never
  its justified call), the box is the first page's, and the answers are placed right under the text.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GEN = (ROOT / "work" / "patch_mobile_furniture_pack.py").read_text(encoding="utf-8")
VCVARS = os.environ.get("VF2_VCVARS32")   # nothing is compiled unless it is set (Visual Studio may be updating)
PURE_START = "// ---- Event popup: the pure part"
PURE_END = "// ---- end of the pure event-popup part"


def helper_cpp() -> str:
    return GEN.split('special_upgrade_helper_cpp = r"""', 1)[1].split('""".lstrip()', 1)[0]


def func(text: str, head: str) -> str:
    body = text[text.index(head):]
    return body[:body.index("\n}\n") + 3]


def code_only(text: str) -> str:
    return "\n".join(line.split("//", 1)[0] for line in text.splitlines())


def popup_block() -> str:
    cpp = helper_cpp()
    start = cpp.index("// ---- Events in the game's own popup (host version 3).")
    return cpp[start:cpp.index("static int __cdecl VF2CustomEventsPopupShow(", start)]


HARNESS = r'''
#include <stdio.h>
#include <string.h>
@PURE@
// Each byte 10 wide, as a stand-in for the game's font.
static int Measure(void *, const char *, int n) { return n * 10; }
static void wrap(const char *text, int width) {
    int starts[64], lens[64];
    int n = VF2PopupWrap(text, width, &Measure, 0, starts, lens, 64);
    printf("W");
    for (int i = 0; i < n; ++i) printf("|%.*s", lens[i], text + starts[i]);
    printf("\n");
}
int main() {
    // "Hello there goodbye!" fills the 20-byte line exactly: the closing quote after it must not start a line alone
    wrap("Hello there goodbye! \" Next", 200);
    wrap("Hello there goodbye!\" Next", 200);
    wrap("Hello there goodbye. ... Next", 200);
    wrap("Hello there goodbye \xe2\x80\x9d Next", 200);
    wrap("One\n\nTwo three", 200);
    wrap("Don't \"quote\" me", 60);
    // a run of closing marks longer than the box (broken into box-wide pieces, as VF2EventPopupBreakWords does): the
    // glue never takes a line past the box
    static char marks[512];
    int m = 0;
    for (const char *h = "Hello "; *h; ++h) marks[m++] = *h;
    for (int piece = 0; piece < 15; ++piece) {
        for (int k = 0; k < 20; ++k) marks[m++] = '.';
        if (piece < 14) marks[m++] = ' ';
    }
    marks[m] = 0;
    int ms[64], ml[64];
    int mn = VF2PopupWrap(marks, 200, &Measure, 0, ms, ml, 64);
    printf("G");
    for (int i = 0; i < mn; ++i) printf("|%.*s", ml[i], marks + ms[i]);
    printf("\n");
    // the longest word a text box gives (a name box's 1,200 bytes with no space), broken into box-wide pieces (as
    // VF2EventPopupBreakWords does, the box 616 wide), every line in the box
    static char named[1400];
    int q = 0;
    for (const char *h = "Hi "; *h; ++h) named[q++] = *h;
    for (int k = 0; k < 1200; ++k) {
        if (k && k % 61 == 0) named[q++] = ' ';
        named[q++] = (char)('a' + k % 26);
    }
    for (const char *h = ", welcome home."; *h; ++h) named[q++] = *h;
    named[q] = 0;
    int ns[64], nl[64];
    int nn = VF2PopupWrap(named, 616, &Measure, 0, ns, nl, 64);
    printf("N|%d", nn);
    for (int i = 0; i < nn; ++i) printf("|%.*s", nl[i], named + ns[i]);
    printf("\n");
    // answers too tall for the screen: their labels in the text, the buttons only their letters
    const char *labels[4] = { "Go to the very long party", "Stay", "Call a friend", "Sleep" };
    int need = VF2PopupLetteredText("What now?", labels, 4, 0, 0);
    static char lettered[256], cut[16];
    int wrote = VF2PopupLetteredText("What now?", labels, 4, lettered, (int)sizeof(lettered));
    VF2PopupLetteredText("What now?", labels, 4, cut, (int)sizeof(cut));
    printf("A|%d|%d|%d|", need, wrote, (int)strlen(lettered));
    for (const char *c = lettered; *c; ++c) { if (*c == '\n') printf("\\n"); else putchar(*c); }
    printf("|%d|%d\n", (int)strlen(cut), strncmp(cut, lettered, 15) == 0 ? 1 : 0);   // a short buffer: its start
    int lines[][3] = { { 4, 0, 3 }, { 4, 9, 3 }, { 1, 9, 3 }, { 2, 2, 3 }, { 1, 2, 3 }, { 0, 0, 3 } };
    for (int c = 0; c < 6; ++c)
        printf("B|%d|%d|%d\n", lines[c][0], lines[c][1], VF2PopupBoxLines(lines[c][0], lines[c][1], lines[c][2]));
    int one[4] = { 50, 50, 50, 50 }, tall[4] = { 50, 102, 50, 76 }, tops[4];
    for (int n = 0; n <= 4; ++n) {
        int end = VF2PopupAnswerTops(300, one, n, 50, tops);
        printf("T|one|%d|%d", n, end);
        for (int k = 0; k < n; ++k) printf("|%d", tops[k]);
        printf("|L%d\n", VF2PopupAnswerLines(one, n, 50, 44, 19));
    }
    int end = VF2PopupAnswerTops(300, tall, 4, 50, tops);
    printf("T|tall|4|%d|%d|%d|%d|%d|L%d\n", end, tops[0], tops[1], tops[2], tops[3],
           VF2PopupAnswerLines(tall, 4, 50, 44, 19));
    // titles: one that fits is the game's (1 line); a wider one is wrapped at the box's width, every byte kept
    const char *titles[3] = { "A short title", "", "The Very Long Title Of An Event That Never Fits One Line" };
    for (int t = 0; t < 3; ++t) {
        int ts[64], tl[64];
        int n = VF2PopupTitleLines(titles[t], 200, &Measure, 0, ts, tl, 64);
        printf("H|%d", n);
        for (int i = 0; n > 1 && i < n; ++i) printf("|%.*s", tl[i], titles[t] + ts[i]);
        printf("\n");
    }
    printf("X|%d|%d\n", VF2PopupTitleLineX(false, 40, 352, 200), VF2PopupTitleLineX(true, 40, 352, 200));
    return 0;
}
'''


@pytest.fixture(scope="module")
def pure(tmp_path_factory) -> dict[str, list[list[str]]]:
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("set VF2_VCVARS32 to Visual Studio's vcvars32.bat")
    cpp = helper_cpp()
    block = cpp[cpp.index(PURE_START):cpp.index(PURE_END)]
    tmp = tmp_path_factory.mktemp("event_popup")
    (tmp / "popup.cpp").write_text(HARNESS.replace("@PURE@", block), encoding="ascii")
    build = subprocess.run(f'"{VCVARS}" >nul && cd /d "{tmp}" && cl /nologo /EHsc /W4 /WX popup.cpp /Fe:popup.exe',
                           shell=True, capture_output=True, text=True)
    assert build.returncode == 0, build.stdout + build.stderr
    out = subprocess.run([str(tmp / "popup.exe")], capture_output=True, timeout=60)
    assert out.returncode == 0
    rows: dict[str, list[list[str]]] = {}
    for line in out.stdout.decode("latin-1").splitlines():
        parts = line.split("|")
        rows.setdefault(parts[0], []).append(parts[1:])
    return rows


def test_nothing_is_compiled_unless_vf2_vcvars32_is_set():
    """No test guesses where Visual Studio is: a harness is built only with VF2_VCVARS32 set (skipped otherwise), so
    a run while Visual Studio updates compiles nothing."""
    assert VCVARS == os.environ.get("VF2_VCVARS32")
    guessed = re.compile(r'environ\.get\(\s*"VF2_VCVARS32"\s*,')
    for path in sorted((ROOT / "tests").glob("*.py")):
        text = path.read_text(encoding="utf-8")
        assert not guessed.search(text) and "Visual Studio\\18\\Community" not in text, path.name


# ===================================================================== the pure part
def test_a_closing_quote_or_stop_never_starts_a_line_alone(pure):
    spaced, attached, dots, curly, paragraphs, short = pure["W"]
    # the quote and its word go to the next line together (the old breaker left '" Next' on a line of its own)
    assert spaced == ["Hello there", 'goodbye! " Next']
    assert attached == ["Hello there", 'goodbye!" Next']         # a quote touching its word is never split from it
    assert dots == ["Hello there", "goodbye. ... Next"]
    assert curly == ["Hello there", "goodbye \u00e2\u0080\u009d Next"]   # UTF-8's right quote too
    assert paragraphs == ["One", "", "Two three"]                 # "\n" ends a line; an empty line is kept
    assert short == ["Don't", '"quote"', "me"]                    # an opening quote starts a line as usual
    for row in pure["W"]:
        assert all(not re.fullmatch(r"[\"'.,;:!?)\]\u00e2\u0080\u009d\u0099\u00a6]+", line) for line in row), row


def test_a_run_of_closing_marks_never_takes_a_line_past_the_box(pure):
    """The VV-to-VF porting audit (2026-12-10): the closing-mark glue chained a whole run of stops onto the word before
    it with no width check ("Hello " and 300 stops made a 3,100 px line in a 620 px box, cut at 511 bytes). The glue
    now stops where the box ends; nothing is dropped (the owner's rule: never drop text for length)."""
    (row,) = pure["G"]
    assert all(len(line) * 10 <= 200 for line in row), row
    assert "".join(row).replace(" ", "") == "Hello" + "." * 300
    assert row[0].startswith("Hello")


def test_the_longest_word_stays_in_the_box(pure):
    """A word as long as a name box holds (1,200 bytes, no space): broken into box-wide pieces, every line stays in
    the box and nothing is dropped; the text scrolls."""
    ((count, *row),) = pure["N"]
    assert int(count) == len(row) < 64
    assert all(len(line) * 10 <= 616 for line in row), row
    name = "".join(chr(ord("a") + k % 26) for k in range(1200))
    assert "".join(row).replace(" ", "") == "Hi" + name + ",welcomehome."


def test_answers_too_tall_for_the_screen_go_in_the_text_with_their_letters(pure):
    """The VV-to-VF porting audit (2026-12-10): four wrapped answers could make the popup taller than the screen even
    with the shortest (scrolling) text box. Then their labels go in the text, "A: ..." each on a line of its own, and
    the buttons say only "A".."D": every word is still shown and the popup fits."""
    (row,) = pure["A"]
    need, wrote, length, text, cut, same = row
    want = "What now?\\n\\nA: Go to the very long party\\nB: Stay\\nC: Call a friend\\nD: Sleep"
    assert text == want
    assert int(need) == int(wrote) == int(length) == len(want.replace("\\n", "\n"))
    assert (cut, same) == ("15", "1")                  # never past the buffer, always ended
    show = func(helper_cpp(), "static int VF2EventPopupShow(void *scene, const VF2CustomEventsPopup *popup) {")
    assert "VF2PopupLetteredText(popup->text, labels, s.choices" in show
    assert "for (int k = 0; k < s.choices; ++k) labels[k] = kLetters[k];" in show
    assert "->SetText(labels[k], white, white, white, labelFont);" in show
    # only when the shortest box is still too tall and some answer wraps
    assert "if (!built || pass > 0 || height <= limit || s.choices <= 0 || !anyTall) break;" in show


def test_a_title_wider_than_the_box_is_wrapped_and_everything_under_it_moves_down(pure):
    """The reviewer on #669 (as Virtual-Families-1-Fun-Patcher #211): the game's dialog draws an event's title as ONE
    line, however wide, so a long one ran past the panel. A title that fits is still the game's own; a wider one is
    wrapped at the text box's width and drawn by the popup, each line with the game's own text draw, font and color;
    the picture, the text, the answers and the panel move down by the added lines."""
    short, empty, long = pure["H"]
    assert short == ["1"] and empty == ["1"]                       # the game's own draw, unchanged
    n, *lines = long
    assert int(n) == len(lines) > 1
    assert all(len(line) * 10 <= 200 for line in lines)
    assert " ".join(lines) == "The Very Long Title Of An Event That Never Fits One Line"   # nothing cut
    assert pure["X"] == [["252", "40"]]                            # centered as the game centers it; an e-mail's left
    show = func(helper_cpp(), "static int VF2EventPopupShow(void *scene, const VF2CustomEventsPopup *popup) {")
    code = code_only(show)
    assert "VF2PopupTitleLines(s.title.words, kVF2EventPopupTextWidth, &VF2EventPopupMeasure, font," in code
    assert "VF2EventPopupPlaceholder(textLines + extraLines + titleExtra);" in code       # the panel that much taller
    moved = code.index("VF2EventPopupField(0x858) += titleExtra * lineHeight;")
    assert 'VF2EventPopupPointer(0x54) = (void *)"";' in code                   # the game draws an empty title
    assert "if (VF2EventPopupPointer(0x838)) VF2EventPopupField(0x848) += titleExtra * lineHeight;" in code
    assert moved < code.index("int textTop = VF2EventPopupField(0x858) - VF2EventPopupField(0x18);")  # answers follow
    draw = code_only(func(helper_cpp(), "static void VF2EventPopupDrawTitle() {"))
    assert "ldwGameWindow::Get()->DrawString(line, x, VF2EventPopupField(0x850) + i * s.lineHeight, color, font);" in draw
    assert "(ldwFont *)VF2EventPopupPointer(0x82C)" in draw and "VF2EventPopupField(0x834)" in draw
    whole = code_only(func(helper_cpp(), "static void __fastcall VF2EventPopupDraw(void *dialog, void *) {"))
    assert whole.index("s.nativeVtable[0x34 / 4]") < whole.index("VF2EventPopupDrawTitle();")


def test_a_question_closed_without_an_answer_is_not_answered():
    """The VV-to-VF porting audit (2026-12-10): closing the game window while a question was up returned choice 0, which
    the DLL made. Now -3 (never answered); the DLL then makes no choice's effects (tests/test_vf2_event_effect_lines)."""
    show = func(helper_cpp(), "static int VF2EventPopupShow(void *scene, const VF2CustomEventsPopup *popup) {")
    tail = show[show.index("VF2EventPopupDoModalSymbol)(gVF2EventPopupDialog"):]
    assert tail.index("if (!s.choices) return 0;") < tail.index("if (!s.answered) return -3;") \
        < tail.index("return choice >= 0 && choice < s.choices ? choice : 0;")
    message = func(helper_cpp(), "static bool __fastcall VF2EventPopupMessage(")
    assert "s.answered = true;" in message


def test_the_text_box_is_the_first_pages_and_a_longer_result_scrolls(pure):
    boxes = {(int(r[0]), int(r[1])): int(r[2]) for r in pure["B"]}
    assert boxes[(4, 0)] == 4          # only the text: its own lines, however long a result may be
    assert boxes[(4, 9)] == 4          # a longer result scrolls in the text's box
    assert boxes[(1, 9)] == 3          # ... at least 3 lines, so it has room for its arrows
    assert boxes[(2, 2)] == 2 and boxes[(1, 2)] == 2
    assert boxes[(0, 0)] == 1


def test_the_answers_sit_right_under_the_text_half_a_button_apart(pure):
    one = {int(r[1]): r[2:] for r in pure["T"] if r[0] == "one"}
    for n in range(5):
        end, *tops, lines = one[n]
        tops = [int(v) for v in tops]
        assert tops == [300 + 25 + k * 75 for k in range(n)]      # half a button under the text, then 1.5 apart
        assert int(end) == (tops[-1] + 50 if n else 300)
        # the room under the text box: the blank lines plus what the OK-only dialog keeps (OK's height twice)
        assert int(lines[1:]) * 19 + 2 * 44 >= int(end) - 300
        assert (int(lines[1:]) - 1) * 19 + 2 * 44 < int(end) - 300 or lines == "L0"
    tall = next(r for r in pure["T"] if r[0] == "tall")
    end, t0, t1, t2, t3, lines = int(tall[2]), *[int(v) for v in tall[3:7]], tall[7]
    slots = [50, 102, 50, 76]
    assert [t0, t1, t2, t3] == [325, 325 + 50 + 25, 325 + 50 + 25 + 102 + 25, 325 + 50 + 25 + 102 + 25 + 50 + 25]
    assert end == t3 + slots[3]
    assert int(lines[1:]) * 19 + 2 * 44 >= end - 300


# ===================================================================== the game's own objects
def _dialog_code(name: str, size: int) -> list[tuple[int, str, str, str]]:
    import struct
    capstone = pytest.importorskip("capstone")
    obj_dir = Path(os.environ.get("VF2_DESKTOP_OBJ_DIR") or ROOT / "work" / "desktop_obj_files")
    if not (obj_dir / "IslandEvents.obj").is_file():
        pytest.skip("needs the B200 desktop objects (work/desktop_obj_files or VF2_DESKTOP_OBJ_DIR)")
    sys.path.insert(0, str(ROOT / "work"))
    from coff_patch import CoffObject
    obj = CoffObject(obj_dir / "IslandEvents.obj")
    sym = obj.symbol(name)
    sec = obj.section(sym.section)
    relocs, at = {}, sec.reloc_ptr
    for _ in range(sec.nreloc):
        va, index, _kind = struct.unpack_from("<IIH", obj.buf, at)
        at += 10
        relocs[va - sym.value] = obj.symbol_by_index[index].name
    start = sec.raw_ptr + sym.value
    out = []
    for ins in capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32).disasm(bytes(obj.buf[start:start + size]), 0):
        target = next((relocs[k] for k in range(ins.address, ins.address + ins.size) if k in relocs), "")
        out.append((ins.address, ins.mnemonic, ins.op_str, target))
    return out


def test_the_dialog_built_with_only_ok_puts_an_emails_text_under_its_title():
    """CIslandEventDialog's constructor. With choices (HasChoices, the event's +10h) it puts the text under the family
    member's picture (its height plus four lines below the title) even for an e-mail, whose picture it never draws:
    the gap above an e-mail's "Subject:". With only OK it asks the e-mail flag (+14h) first, and an e-mail's text is
    two lines under the title; OK goes 14h above the bottom, its own height under the text."""
    ctor = _dialog_code("??0CIslandEventDialog@@QAE@PAVCIslandEvent@@@Z", 0x6cd)
    ops = [(m, o) for _a, m, o, _t in ctor]
    has = ops.index(("mov", "eax, dword ptr [eax + 0x10]"))
    assert ops[has + 1] == ("call", "eax") and ops[has + 2:has + 6] == [
        ("mov", "ecx, dword ptr [ebx + 0x838]"), ("test", "al, al"), ("je", "0x3ff"), ("test", "ecx, ecx")]
    # with choices: [848h] (the picture) = title y + 2 lines + the picture's height, the text 2 more lines under it
    assert ("mov", "dword ptr [ebx + 0x848], eax") in ops[has:ops.index(("je", "0x3ff")) + 40]
    only_ok = next(i for i, (a, _m, _o, _t) in enumerate(ctor) if a == 0x3ff)
    block = ops[only_ok:only_ok + 30]
    assert block[0:3] == [("test", "ecx, ecx"), ("je", "0x44b"), ("mov", "ecx, dword ptr [ebx + 0x50]")]
    assert block[4:7] == [("mov", "eax, dword ptr [eax + 0x14]"), ("call", "eax"), ("test", "al, al")]
    assert block[7] == ("jne", "0x44b")                             # an e-mail skips the picture's room
    at = next(i for i, (a, _m, _o, _t) in enumerate(ctor) if a == 0x44b)
    assert ops[at:at + 5] == [("mov", "eax, dword ptr [ebx + 0x850]"), ("mov", "dword ptr [ebx + 0x84c], 0x160"),
                              ("add", "eax, esi"), ("mov", "dword ptr [ebx + 0x854], 0x28"),
                              ("mov", "dword ptr [ebx + 0x858], eax")]   # the text: the title's y + 2 lines
    # the panel: the text's y + its height + OK's height twice + 14h; OK 14h above the bottom
    assert ("lea", "eax, [eax*2 + 0x14]") in ops
    assert ("sub", "edi, 0x14") in ops


def test_the_dialogs_own_draw_puts_its_one_title_line_where_the_wrapped_lines_start():
    """The game's DrawNoFadeScene draws the title from the pointer at +54h, at y +850h: at x +854h (DrawString) for an
    e-mail, else centered on +84Ch (DrawStringCentered); the picture at (+844h, +848h). The wrapped title's lines start
    there, and the picture and the text move down by the added lines."""
    draw = _dialog_code("?DrawNoFadeScene@CIslandEventDialog@@MAEXXZ", 0xbc)
    ops = [(m, o, t) for _a, m, o, t in draw]
    picture = next(i for i, x in enumerate(ops) if x[2].startswith("?DrawEventVillager@CVillager"))
    assert ("push", "dword ptr [esi + 0x848]", "") in ops[picture - 4:picture]
    left = next(i for i, x in enumerate(ops) if x[2].startswith("?DrawString@ldwGameWindow"))
    centered = next(i for i, x in enumerate(ops) if x[2].startswith("?DrawStringCentered@ldwGameWindow"))
    assert ops[left - 2:left] == [("push", "dword ptr [esi + 0x854]", ""), ("push", "dword ptr [esi + 0x54]", "")]
    assert ops[centered - 2:centered] == [("push", "dword ptr [esi + 0x84c]", ""), ("push", "dword ptr [esi + 0x54]", "")]
    assert ("push", "dword ptr [esi + 0x850]", "") in ops[left - 8:left]


def test_the_dialogs_own_draw_justifies_its_text_buffer():
    """DrawNoFadeScene draws +58h with DrawStringJustified (a short line's words spread apart): the popup keeps only
    empty lines there and draws every line itself."""
    draw = _dialog_code("?DrawNoFadeScene@CIslandEventDialog@@MAEXXZ", 0xbc)
    calls = [t for _a, m, _o, t in draw if m == "call" and t]
    assert calls[-1] == "?DrawStringJustified@ldwGameWindow@@QAEHPBDHHHUldwColor@@PAVldwFont@@_N3H@Z"
    assert ("lea", "eax, [esi + 0x58]") in [(m, o) for _a, m, o, _t in draw]


# ===================================================================== the generator's C++
def test_the_popup_is_built_as_an_event_with_only_ok_and_about_its_real_person():
    block = code_only(popup_block())
    carrier = block[block.index("class VF2EventPopupCarrier {"):block.index("static VF2EventPopupCarrier gVF2EventPopupCarrier;")]
    assert "virtual bool HasChoices() { return false; }" in carrier
    assert ("virtual CVillager *GetTargetVillager() { return VF2CustomEventsMember(gVF2EventPopup.popup->person); }"
            in carrier)                                     # nobody else's picture, no picture's room for nobody
    show = func(block, "static int VF2EventPopupShow(void *scene, const VF2CustomEventsPopup *popup) {")
    assert "VF2EventPopupPointer(0x838) = 0;" not in show
    assert "VF2EventPopupPointer(0x860)" not in show and "VF2EventPopupPointer(0x864)" not in show
    # every answer is this file's button (ids 2..5), and OK waits until one is clicked
    made = show.index("s.buttons[k] = VF2EventPopupNewButton(2 + k, buttonGrid);")
    off = show.index("VF2EventPopupControl((void *)&VF2EventPopupRemoveControlSymbol, VF2EventPopupPointer(0x868));")
    assert made < off
    message = func(block, "static bool __fastcall VF2EventPopupMessage(void *dialog, void *, int message, long param) {")
    assert "VF2EventPopupControl((void *)&VF2EventPopupAddControlSymbol, VF2EventPopupPointer(0x868));" in message
    assert "for (int k = 0; k < 4; ++k) VF2EventPopupDeleteButton(s.buttons[k], s.buttonShown[k]);" in show
    # an answer that can't be made: nothing is shown (the DLL makes no effect), never a popup without its answers
    assert "if (!made) {" in show and show.count("return -1;") >= 3


def test_every_line_is_drawn_left_aligned_never_justified():
    block = code_only(popup_block())
    assert "DrawStringJustified" not in block                 # neither to measure nor to draw
    assert "DrawStringJustified" not in code_only(helper_cpp())
    draw = func(block, "static void __fastcall VF2EventPopupDraw(void *dialog, void *) {")
    lines = draw[draw.index("VF2EventPopupText &text = s.texts[s.current];"):]
    assert "if (!s.scroll) return;" not in draw               # every popup's lines, not only a scrolling one's
    assert "ldwGameWindow::Get()->DrawString(line, x, y + i * s.lineHeight, color, font);" in lines
    assert "int x = VF2EventPopupField(0x854);" in lines      # the dialog's own left edge for every line
    show_text = func(block, "static void VF2EventPopupShowText(int index) {")
    assert "0x58" not in show_text                            # +58h keeps only the empty lines
    wrap = func(block, "static void VF2EventPopupWrap(VF2EventPopupText &text, ldwFont *font, int width) {")
    assert "VF2PopupWrap(text.words, width, &VF2EventPopupMeasure, font, text.lineStart, text.lineLength," in wrap


def test_the_box_is_the_first_pages_and_the_answers_sit_right_under_the_text():
    block = code_only(popup_block())
    show = func(block, "static int VF2EventPopupShow(void *scene, const VF2CustomEventsPopup *popup) {")
    assert "textLines = VF2PopupBoxLines(s.texts[0].lineCount, tallest, kVF2EventPopupMinimumLines);" in show
    assert "if (i > 0 && s.texts[i].lineCount > tallest) tallest = s.texts[i].lineCount;" in show
    assert "VF2EventPopupPlaceholder(textLines + extraLines + titleExtra);" in show
    assert "if (s.texts[i].lineCount > s.visibleLines) s.scroll = true;" in show
    assert "int textTop = VF2EventPopupField(0x858) - VF2EventPopupField(0x18);" in show
    assert "VF2PopupAnswerTops(textTop + s.visibleLines * lineHeight, slots, s.choices, buttonHeight, tops);" in show
    assert "VF2EventPopupButtonPlace(s.buttons[k], (panelWidth - width) / 2, tops[k]);" in show
    assert "GetImageGrid((EImage)0x128)" in show              # OK's own art: the room the OK-only dialog keeps
    assert "VF2PopupAnswerLines(slots, s.choices, buttonHeight, okHeight, lineHeight);" in show
    assert "if (s.scroll) VF2EventPopupInstallWheel();" in show
