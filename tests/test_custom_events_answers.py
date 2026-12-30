"""Custom Events: a question with 5 to 7 answers, and the number keys (b200customevents_answers.inc and CeAsk).

The executable's popup takes four answers. The DLL shows more in that one popup, with buttons of its own over empty lines,
or, when that is not sure to fit, on two popups. Nothing here starts the game; there is no live test.

With Visual Studio (VF2_VCVARS32) the DLL's own source is built into a harness whose popup, dialog, buttons and
ldwDialog::DoModal stand in for the executable's: the same object layouts, calls and order as VF2EventPopupShow
(work/patch_mobile_furniture_pack.py) and the pinned functions (runtime/b200_events_sites.py). That the DLL finds the real
functions in the real executable is tests/test_custom_events_email.py's.
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "runtime" / "native" / "b200customevents"
VCVARS = os.environ.get("VF2_VCVARS32")

HARNESS = r'''
#include "@SOURCE@"
enum { LINE = 20, BH = 40, BW = 300, LETTER = 7, HEAD = 60, TAIL = 20 };
static int gWindow = 600, gClick = -1, gKey = 0, gHeld = 0, gShown, gLive, gFrame;
static unsigned char *gModal;
struct Button { void **vt; int id; int pad[2]; int *parts; };
struct Node { void *control; Node *next; };
struct Scene { void **vt; char *parts; };
static Node **Head(void *scene) { return (Node **)(((Scene *)scene)->parts + 0x18); }

static void *__fastcall BDelete(void *b, void *, int freeIt) {
    free(((Button *)b)->parts); --gLive;
    if (freeIt) free(b);
    return b;
}
static void __fastcall BPlace(void *b, void *, int x, int y) { int *p = ((Button *)b)->parts; p[2] = x; p[3] = y; }
static void __fastcall BRect(void *, void *, int *) {}
static int __fastcall BWidth(void *, void *) { return BW; }
static int __fastcall BHeight(void *, void *) { return BH; }
static void __fastcall BOn(void *, void *, int) {}
static void *gButtonTable[] = { (void *)BDelete, (void *)BPlace, (void *)BRect, (void *)BWidth, (void *)BHeight, (void *)BOn };
static void *__fastcall NewButton(void *self, void *, int id, void *grid, int x, int y, void *, int) {
    Button *b = (Button *)self;
    b->vt = gButtonTable; b->id = id; b->parts = (int *)calloc(1, 0x78 + 4);
    b->parts[2] = x; b->parts[3] = y; b->parts[0x3C / 4] = (int)(size_t)grid;
    ++gLive;
    return b;
}
static void __fastcall SetText(void *b, void *, const char *text, unsigned c1, unsigned c2, unsigned c3, void *font) {
    int *p = ((Button *)b)->parts;
    p[0x60 / 4] = (int)(size_t)font; p[0x64 / 4] = (int)c1; p[0x68 / 4] = (int)c2; p[0x6C / 4] = (int)c3;
    p[0x78 / 4] = (int)(size_t)text;
}
static void __fastcall AddControl(void *scene, void *, void *control) {
    Node *n = new Node; n->control = control; n->next = *Head(scene); *Head(scene) = n;
}
static void __fastcall RemoveControl(void *scene, void *, void *control) {
    for (Node **at = Head(scene); *at; at = &(*at)->next)
        if ((*at)->control == control) { Node *n = *at; *at = n->next; delete n; return; }
}
static int __fastcall TextWidth(void *, void *, const char *text, float) { return LETTER * (int)strlen(text); }

// The executable's popup.
static struct { const VF2CustomEventsPopup *p; void *own[4]; void *ok; bool answered, over; int choice, words, lines, firstLine, top; } S;
static unsigned char gDialog[0x900];
static void *gTable[15];
static char gParts[0x40];
static bool __fastcall Message(void *dialog, void *, int message, long param) {
    if (message == 8 && !S.answered && param >= 2 && param < 2 + S.p->choices) {
        S.answered = true;
        S.choice = (int)param - 2;
        for (int k = 0; k < S.p->choices; ++k) RemoveControl(dialog, 0, S.own[k]);
        AddControl(dialog, 0, S.ok);
        printf("RESULT|%s\n", S.p->results[S.choice]);
        return false;
    }
    if (message == 8 && param == 1) { S.over = true; return true; }
    return false;
}
static bool Shown(void *dialog, int id) {
    for (Node *n = *Head(dialog); n; n = n->next) if (((Button *)n->control)->id == id) return true;
    return false;
}
static bool __fastcall Done(void *, void *) { return S.over; }
static void Show(void *dialog) {
    printf("PANEL|%d|%d|%d\n", *(int *)(gDialog + 0x18), *(int *)(gDialog + 0x20), S.top - BH / 2);
    printf("SHOWN|%d", S.words);
    for (int id = 2; id < 40; ++id)
        for (Node *n = *Head(dialog); n; n = n->next) {
            Button *b = (Button *)n->control;
            if (b->id == id) printf("|%d:%s:%d:%d", id, (const char *)(size_t)b->parts[0x78 / 4], b->parts[2], b->parts[3]);
        }
    printf("\n");
}
static int __fastcall Modal(void *dialog, void *, void *, int) {
    ++gShown;
    printf("TITLE|%s\n", S.p->title);
    Show(dialog);
    void **table = *(void ***)dialog;
    typedef bool (__fastcall *MessageFn)(void *, void *, int, long);
    typedef bool (__fastcall *DoneFn)(void *, void *);
    const int popup = gShown;
    for (gFrame = 0; gFrame < 8; ++gFrame) {
        if (((DoneFn)table[0x28 / 4])(dialog, 0)) return 0;
        const int click = popup == 1 ? gClick : gClick < 0 ? gClick : 1;
        if (gFrame == 3 && click >= 0 && (click == 1 || Shown(dialog, click))) ((MessageFn)table[0x0C / 4])(dialog, 0, 8, click);
        else if (gFrame == 5 && gClick >= 0) ((MessageFn)table[0x0C / 4])(dialog, 0, 8, 1);
    }
    return 0;      // the game's window was closed
}
static int __cdecl Popup(const VF2CustomEventsPopup *p) {
    memset(&S, 0, sizeof(S));
    S.p = p;
    int lines = 1;
    for (const char *t = p->text; *t; ++t) lines += *t == '\n';
    S.words = lines;
    memset(gDialog, 0, sizeof(gDialog));
    *(void **)(gDialog + 4) = gParts;
    *Head(gDialog) = 0;
    const int slots = p->choices ? BH / 2 + p->choices * (BH + BH / 2) : BH;
    // The panel grows in steps of 64 pixels and what is on it stays in its middle (measured in the running game).
    struct Panel { static int Of(int content) { int h = 46; while (h < content) h += 64; return h; } };
    int content = HEAD + lines * LINE + slots + TAIL;
    while (Panel::Of(content) > gWindow - 24 && lines > 3) { --lines; content -= LINE; }
    const int height = Panel::Of(content);
    *(int *)(gDialog + 0x18) = (gWindow - height) / 2;
    *(int *)(gDialog + 0x20) = (gWindow - height) / 2 + height;
    static int font, grid;
    S.ok = NewButton(calloc(1, sizeof(Button)), 0, 1, &grid, 0, 0, gDialog, 0);
    int top = (height - content) / 2 + HEAD    // from the panel's top
         + lines * LINE + BH / 2;
    S.top = top;
    for (int k = 0; k < p->choices; ++k, top += BH + BH / 2) {
        S.own[k] = NewButton(calloc(1, sizeof(Button)), 0, 2 + k, &grid, 50, top, gDialog, 0);
        SetText(S.own[k], 0, p->labels[k], 0xFFFFFF, 0xFFFFFE, 0xFFFFFD, &font);
        AddControl(gDialog, 0, S.own[k]);
    }
    if (!p->choices) AddControl(gDialog, 0, S.ok);
    gTable[0x0C / 4] = (void *)Message; gTable[0x28 / 4] = (void *)Done;
    *(void ***)gDialog = gTable;
    typedef int (__fastcall *ModalFn)(void *, void *, void *, int);
    ((ModalFn)(void *)gModal)(gDialog, 0, 0, 0);
    if (gTable[0x0C / 4] != (void *)Message || gTable[0x28 / 4] != (void *)Done) printf("TABLE LEFT CHANGED\n");
    for (int k = 0; k < p->choices; ++k) BDelete(S.own[k], 0, 1);
    BDelete(S.ok, 0, 1);
    if (!p->choices) return 0;
    return S.answered ? S.choice : -3;
}
static bool Key(int key) { return key == gKey && (gHeld ? gFrame < 99 : gFrame == 2); }

int wmain(int argc, wchar_t **argv) {
    setvbuf(stdout, 0, _IONBF, 0);
    VF2CustomEventsHost host;
    memset(&host, 0, sizeof(host));
    host.version = 3; host.popup = Popup;
    gHost = &host;
    // DoModal's stand-in: "push ebp; mov ebp, esp; pop ebp; nop; jmp Modal", so its first five bytes can be changed
    gModal = (unsigned char *)VirtualAlloc(0, 4096, MEM_COMMIT, PAGE_EXECUTE_READWRITE);
    const unsigned char start[] = { 0x55, 0x8B, 0xEC, 0x5D, 0x90, 0xE9 };
    memcpy(gModal, start, 6);
    const unsigned to = (unsigned)(size_t)Modal - (unsigned)(size_t)(gModal + 10);
    memcpy(gModal + 6, &to, 4);
    DWORD was;
    VirtualProtect(gModal, 4096, PAGE_EXECUTE_READ, &was);
    int count = _wtoi(argv[1]);
    const wchar_t *text = L"What now?";
    bool found = true, email = false, longOne = false;
    for (int k = 2; k < argc; ++k) {
        const wchar_t *a = argv[k], *v = wcschr(a, L'=');
        if (!wcsncmp(a, L"click=", 6)) gClick = _wtoi(v + 1);
        else if (!wcsncmp(a, L"key=", 4)) gKey = _wtoi(v + 1);
        else if (!wcsncmp(a, L"held=", 5)) { gKey = _wtoi(v + 1); gHeld = 1; }
        else if (!wcsncmp(a, L"window=", 7)) gWindow = _wtoi(v + 1);
        else if (!wcscmp(a, L"lines")) text = L"1\n2\n3\n4\n5\n6\n7\n8\n9\n10\n11\n12\n13\n14\n15\n16\n17\n18\n19\n20\n21\n22\n23\n24\n25\n26\n27\n28\n29\n30";
        else if (!wcscmp(a, L"other")) found = false;
        else if (!wcscmp(a, L"locked")) gTestModalLocked = true;
        else if (!wcscmp(a, L"email")) email = true;
        else if (!wcscmp(a, L"long")) longOne = true;
        else return 9;
    }
    gEvFound[1] = found ? 1 : -1;
    gEvAt[EV_DO_MODAL] = (unsigned)(size_t)gModal;
    gEvAt[EV_ADD_CONTROL] = (unsigned)(size_t)AddControl;
    gEvAt[EV_REMOVE_CONTROL] = (unsigned)(size_t)RemoveControl;
    gEvAt[EV_BUTTON] = (unsigned)(size_t)NewButton;
    gEvAt[EV_BUTTON_TEXT] = (unsigned)(size_t)SetText;
    gEvAt[EV_TEXT_WIDTH] = (unsigned)(size_t)TextWidth;
    gTestKey = Key;
    const wchar_t *labels[7] = { L"One", L"Two", L"Three", L"Four", L"Five", L"Six", L"Seven" };
    if (longOne) labels[4] = L"Five is an answer that is far too long for one line";
    const wchar_t *results[7] = { L"r1", L"r2", L"r3", L"r4", L"r5", L"r6", L"r7" };
    const int before = _heapchk() == _HEAPOK ? 0 : 1;
    printf("PICK|%d\n", CeAsk(L"Title", text, -1, email, count, labels, results));
    printf("END|%d|%d|%d|%d\n", gShown, gLive, memcmp(gModal, start, 5) ? 1 : 0, before | (_heapchk() == _HEAPOK ? 0 : 1));
    return 0;
}
'''


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("set VF2_VCVARS32 to Visual Studio's vcvars32.bat")
    tmp = tmp_path_factory.mktemp("answers")
    src, exe, script = tmp / "answers.cpp", tmp / "answers.exe", tmp / "build.bat"
    src.write_text(HARNESS.replace("@SOURCE@", (SRC / "b200customevents.cpp").as_posix()), encoding="utf-8")
    script.write_text(
        "@echo off\r\n"
        f'call "{VCVARS}" >nul || exit /b 1\r\n'
        f'cl /nologo /O2 /MT /EHsc /W4 /WX /DB200CUSTOMEVENTS_TEST /utf-8 "{src}" /Fo"{tmp}\\\\" /Fe"{exe}" '
        "/link kernel32.lib user32.lib gdi32.lib shell32.lib || exit /b 1\r\n", encoding="ascii")
    build = subprocess.run(["cmd", "/c", str(script)], capture_output=True, text=True)
    assert build.returncode == 0, build.stdout + build.stderr
    return exe


def ask(built, count, *args):
    run = subprocess.run([str(built), str(count), *args], capture_output=True, timeout=60)
    assert run.returncode == 0, (run.returncode, run.stdout, run.stderr)
    lines = run.stdout.decode().splitlines()
    out = {"shown": [], "results": [], "panel": []}
    for line in lines:
        kind, _, rest = line.partition("|")
        if kind == "SHOWN":
            words, *buttons = rest.split("|")
            out["shown"].append((int(words), [(int(i), t, int(x), int(y)) for i, t, x, y in (b.split(":") for b in buttons)]))
        elif kind == "PANEL":
            out["panel"].append([int(n) for n in rest.split("|")])
        elif kind == "RESULT":
            out["results"].append(rest)
        elif kind == "PICK":
            out["pick"] = int(rest)
        elif kind == "END":
            out["end"] = [int(n) for n in rest.split("|")]
        else:
            assert kind == "TITLE" and rest == "Title", line
    # every button is gone again, DoModal's bytes and the heap are as they were
    assert out["end"][1:] == [0, 0, 0], lines
    return out


@pytest.mark.parametrize("count", [5, 6, 7])
def test_all_the_answers_are_in_one_popup(built, count):
    names = ["One", "Two", "Three", "Four", "Five", "Six", "Seven"][:count]
    for pick in range(count):
        out = ask(built, count, f"click={2 + pick if pick < 4 else 26 + pick}", "window=768")
        assert out["pick"] == pick
        words, buttons = out["shown"][0]
        assert [b[1] for b in buttons] == names
        tops = [b[3] for b in buttons]
        assert {b[2] for b in buttons} == {50}                                  # one under the other
        steps = {b - a for a, b in zip(tops, tops[1:])}
        assert steps == {60}                                                    # evenly, as the popup's own four
        top, bottom, box = out["panel"][0]
        assert tops[0] >= box - (words - 1) * 20 + 6                            # under the text's one line
        assert 0 <= top and tops[-1] + 40 <= bottom - top - 24                        # inside the panel
        assert len(out["shown"]) == 2 and out["shown"][1] == (1, [])            # then the chosen one's result, with OK


def test_on_a_low_screen_the_buttons_come_closer(built):
    gaps = []
    for window in range(768, 380, -8):
        out = ask(built, 7, "click=32", f"window={window}")
        if len(out["shown"][0][1]) != 7:
            break
        tops = [b[3] for b in out["shown"][0][1]]
        top, bottom, box = out["panel"][0]
        assert tops[0] >= box - (out["shown"][0][0] - 1) * 20 + 6 and tops[-1] + 40 <= bottom - top - 24
        assert out["pick"] == 6 and 0 <= top
        gaps.append(tops[1] - tops[0])
    assert gaps == sorted(gaps, reverse=True) and set(gaps) == {60, 44, 33}


@pytest.mark.parametrize("why", [["other"], ["locked"], ["lines"], ["long"], ["window=300"]])
def test_what_does_not_fit_goes_on_two_popups(built, why):
    out = ask(built, 7, *why, "click=5")
    first, second = out["shown"][:2]
    assert [b[1] for b in first[1]] == ["One", "Two", "Three", "More answers..."]
    assert [b[1] for b in second[1]][0] == "Four" and [b[1] for b in second[1]][-1] == "Seven"
    assert out["results"][0] == "(The other answers come next.)"
    assert out["pick"] == -3                                # the second one was closed without an answer: no effects
    assert ask(built, 7, *why, "click=3")["pick"] == 1


def test_a_question_left_without_an_answer(built):
    out = ask(built, 7, "window=768")
    assert out["pick"] == -3 and len(out["shown"]) == 1 and not out["results"]


def test_the_number_keys_pick_an_answer(built):
    assert ask(built, 3, f"key={ord('2')}")["pick"] == 1
    assert ask(built, 7, f"key={ord('6')}", "window=768")["pick"] == 5
    assert ask(built, 7, f"key={0x60 + 7}", "window=768")["pick"] == 6          # the number pad's
    assert ask(built, 3, f"key={ord('4')}")["pick"] == -3                       # there is no fourth
    assert ask(built, 3, f"held={ord('2')}")["pick"] == -3                      # already down when the popup came
    for enter_or_esc in (0x0D, 0x1B):
        assert ask(built, 3, f"key={enter_or_esc}")["pick"] == -3               # never an answer
    assert ask(built, 3, f"key={ord('2')}", "other")["pick"] == -3              # not this game file: no keys


def test_up_to_four_answers_are_the_games_own_popup(built):
    for more in ([], ["other"], ["locked"]):
        out = ask(built, 4, "click=4", *more)
        assert out["pick"] == 2 and out["results"] == ["r3"] and len(out["shown"]) == 1
        assert [b[1] for b in out["shown"][0][1]] == ["One", "Two", "Three", "Four"] and out["shown"][0][0] == 1


def test_the_layouts_are_the_pinned_functions_own():
    """The object layouts the DLL relies on, read off the pinned machine code."""
    import sys
    sys.path.insert(0, str(ROOT / "runtime"))
    import b200_events_sites as S
    pins = {p.name: p.pattern for p in S.PINS}
    assert "89 46 3C 8B 45 10 89 46 08 8B 45 14 89 46 0C" in pins["ev_button"]          # picture +3Ch, x +8, y +0Ch
    assert "89 77 10" in pins["ev_button"]                                              # the parts at +10h
    text = pins["ev_button_text"]
    assert "89 42 6C" in text and "89 42 64" in text and "89 42 68" in text             # the three colors
    assert "8B 4F 04 8B 49 18" in pins["ev_add_control"]                                # the list at [scene + 4] + 18h
    assert "8B 40 28 FF D0" in pins["ev_do_modal"]                                      # done: +28h
    source = (SRC / "b200customevents_answers.inc").read_text(encoding="utf-8")
    assert not re.search(r"0x00[45][0-9A-Fa-f]{5}|0x[45][0-9A-Fa-f]{5}\b", re.sub(r"//.*", "", source))
