"""Custom Events: a player's e-mail events (Kind: email) of vf2customevents_b200.dll (b200customevents_mail.inc).

An e-mail event is bought in the Custom Event window like a popup, waits on the family's computer (mail.dat keeps it: the
game saves none of its letters) and opens in the game's e-mail look when a family member is dropped there. Nothing here
starts the game; there is no live test.

* always: the sites module and its generator agree, the committed header is a fresh render, and the DLL's source holds no
  game address;
* with the B200 core executable (VF2_B200_CORE_EXE; more with VF2_B200_MATRIX_GLOB): every pin is found exactly once, and
  an executable changed at any pinned byte is refused;
* with Visual Studio (VF2_VCVARS32): the DLL's own source, built into a harness, carries e-mails through every step (kept,
  put on the computer, opened, given back), and types one in the Custom Event window; with the executable too, its own
  scan finds the REAL queue functions and runs them.
"""
from __future__ import annotations

import glob
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "runtime"
SRC = RUNTIME / "native" / "b200customevents"
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(RUNTIME / "tools"))
sys.path.insert(0, str(ROOT / "src"))

import b200_events_sites as S  # noqa: E402
import gen_b200_events_sites as G  # noqa: E402
import vf2_custom_events as ce  # noqa: E402

VCVARS = os.environ.get("VF2_VCVARS32")
CORE_EXE = os.environ.get("VF2_B200_CORE_EXE")


def core_exe() -> bytes:
    if not CORE_EXE or not Path(CORE_EXE).is_file():
        pytest.skip("VF2_B200_CORE_EXE is not set to the B200 core executable")
    return Path(CORE_EXE).read_bytes()


# ===================================================================== the executable's places
def test_the_header_is_a_fresh_render():
    G.cross_check()
    assert G.HEADER.read_text(encoding="ascii") == G.render_header()


def test_the_dll_holds_no_game_address():
    source = (SRC / "b200customevents_mail.inc").read_text(encoding="utf-8")
    code = re.sub(r"//.*", "", source)
    assert not re.search(r"0x00[45][0-9A-Fa-f]{5}|0x[45][0-9A-Fa-f]{5}\b", code)
    assert '#include "b200events_sites.h"' in source


def test_every_place_is_found_once_in_the_executables():
    G.prove(core_exe())
    for name in glob.glob(os.environ.get("VF2_B200_MATRIX_GLOB", "")):
        G.prove(Path(name).read_bytes())


def test_a_changed_executable_is_refused():
    data = core_exe()
    exe = G.G.Exe(data)
    for name, va in G.prove(data).items():
        offset = exe.pe.get_offset_from_rva(va - exe.base)
        changed = bytearray(data)
        changed[offset + 1] ^= 1
        with pytest.raises(G.SiteError, match=name):
            G.prove(bytes(changed))
    # the queue's call goes to another function
    va = G.prove(data)["ev_queue_mail"]
    offset = exe.pe.get_offset_from_rva(va - exe.base) + 0x0C
    changed = bytearray(data)
    changed[offset] ^= 1
    with pytest.raises(G.SiteError, match="does not call"):
        G.prove(bytes(changed))


# ===================================================================== the DLL
HARNESS = r'''
#include "@SOURCE@"
#include <io.h>
#include <fcntl.h>
static void Put(const wchar_t *s) {
    static char b[262144]; int n = WideCharToMultiByte(CP_UTF8, 0, s ? s : L"", -1, b, sizeof b, 0, 0);
    fwrite(b, 1, n > 0 ? n - 1 : 0, stdout);
}
static void Line(const char *s) { for (; *s; ++s) if (*s == '\n') printf("\\n"); else putchar(*s); }
static unsigned char gState[EV_SAVE_SLOT + 64];
static char gFamily[32] = "Smith";
static const char *gNames[30];
static const char *__cdecl TestFamily() { return gFamily; }
static const char *__cdecl TestName(int slot) { return slot >= 0 && slot < 30 ? gNames[slot] : 0; }
static int __cdecl TestPeople(int *slots, int cap) {
    int n = 0;
    for (int i = 0; i < 30 && n < cap; ++i) if (gNames[i]) slots[n++] = i;
    return n;
}
static void __cdecl TestEffect(int code, int amount, int slot) { printf("EFFECT|%d|%d|%d\n", code, amount, slot); }
static int __cdecl TestQuery(int, int) { return 0; }
static int gAnswer;
static int __cdecl TestPopup(const VF2CustomEventsPopup *p) {
    printf("POPUP|%d|%d|", p->email, p->person); Line(p->title); printf("|"); Line(p->text); printf("|%d", p->choices);
    for (int k = 0; k < p->choices; ++k) { printf("|"); Line(p->labels[k]); }
    printf("\n");
    return gAnswer;
}
static VF2CustomEventsHost gTestHost = { 3, 0, 0, TestPeople, TestName, TestEffect, TestQuery, TestFamily, TestPopup };
static int *Queue() { return (int *)(gState + EV_MAIL_QUEUE); }
static bool Waiting(int type) { for (int i = 0; i < EV_MAIL_PLACES; ++i) if (Queue()[i] == type) return true; return false; }
static void Put1(int type) { for (int i = 0; i < EV_MAIL_PLACES; ++i) if (!Queue()[i]) { Queue()[i] = type; return; } }
static void Letters() {
    printf("LETTERS");
    for (int i = 0; i < EV_MAIL_PLACES; ++i) if (Queue()[i]) printf("|%d", Queue()[i]);
    printf("\n");
}
static void TestPurchase(int what, const char *event, int price, int back, const char *how) {
    printf("PURCHASE|%d|%s|%d|%d|%s\n", what, event, price, back, how);
}
static void __cdecl History(int kind, const char *title, int choice, int person, const char *lines) {
    printf("LOG|%d|%s|%d|%d|", kind, title, choice, person); Line(lines); printf("\n");
}
static bool gRefused;
static int __cdecl Message(HWND owner, const wchar_t *text, UINT) {
    printf("MSG|"); Put(text); printf("\n");
    if (wcsstr(text, L"hoose Popup")) {         // refused: the window stays open for another choice; Cancel here
        gRefused = true;
        PostMessageW(owner, WM_COMMAND, IDCANCEL, 0);
    }
    return IDOK;
}
static void Records() {
    CeMailSync(true);
    for (int k = 0; k < gCeMailCount; ++k)
        printf("RECORD|%d|%d|%s|%d|%d\n", gCeMail[k].state, gCeMail[k].slot, gCeMail[k].family, gCeMail[k].paid,
               gCeMail[k].whoSlot);
    printf("RECORDS|%d|%d\n", gCeMailCount, gCeMailHeld ? 1 : 0);
}
static int gEditors, gPlan;
static void __cdecl Step(HWND dlg, int which) {
    if (which == CE_DLG_LIST) {                 // the library: play its first event
        wchar_t row[200];
        for (int i = 0; SendDlgItemMessageW(dlg, ID_CE_LIST, LB_GETTEXT, i, (LPARAM)row) > 0; ++i) {
            printf("ROW|"); Put(row); printf("\n");
        }
        SendDlgItemMessageW(dlg, ID_CE_LIST, LB_SETCURSEL, 0, 0);
        PostMessageW(dlg, WM_COMMAND, ID_CE_PLAY, 0);
        return;
    }
    if (which == CE_DLG_EDITOR_BACK && gRefused) PostMessageW(dlg, WM_COMMAND, IDCANCEL, 0);
    if (which != CE_DLG_EDITOR) return;
    ++gEditors;
    wchar_t subject[80], note[40];
    GetDlgItemTextW(dlg, ID_WR_SUBJECT, subject, 80);
    GetDlgItemTextW(dlg, ID_WR_NOTE, note, 40);
    printf("EDITOR|%d|%d|", IsDlgButtonChecked(dlg, ID_WR_EMAIL), IsWindowEnabled(GetDlgItem(dlg, ID_WR_SUBJECT)) ? 1 : 0);
    Put(subject); printf("|"); Put(note); printf("\n");
    if (gPlan == 2) { PostMessageW(dlg, WM_COMMAND, ID_WR_LIBRARY, 0); return; }
    if (gPlan == 3) { PostMessageW(dlg, WM_COMMAND, IDCANCEL, 0); return; }
    SetDlgItemTextW(dlg, ID_WR_TITLE, L"Typed");
    SetDlgItemTextW(dlg, ID_WR_TEXT, L"Typed words.");
    SendDlgItemMessageW(dlg, ID_WR_EMAIL, BM_CLICK, 0, 0);
    GetDlgItemTextW(dlg, ID_WR_NOTE, note, 40);
    printf("NOTE|%d|", IsWindowEnabled(GetDlgItem(dlg, ID_WR_FROM)) ? 1 : 0); Put(note); printf("\n");
    wchar_t longWords[62];
    for (int i = 0; i < 61; ++i) longWords[i] = L's';
    longWords[61] = 0;
    SetDlgItemTextW(dlg, ID_WR_SUBJECT, longWords);
    SetDlgItemTextW(dlg, ID_WR_FROM, L"The bank");
    SendMessageW(dlg, WM_COMMAND, IDOK, 0);     // refused: too long
    SetDlgItemTextW(dlg, ID_WR_SUBJECT, L"About money");
    if (gPlan == 1) {                           // back to Popup: the words stay in the boxes; Cancel keeps them too
        SendDlgItemMessageW(dlg, ID_WR_POPUP, BM_CLICK, 0, 0);
        PostMessageW(dlg, WM_COMMAND, IDCANCEL, 0);
        return;
    }
    SendDlgItemMessageW(dlg, ID_WR_WHO, CB_SETCURSEL, 1, 0);
    if (gPlan == 5) { gTestMailSaveFails = 1; SendMessageW(dlg, WM_COMMAND, IDOK, 0); printf("WRITTEN|%d\n", CeWrittenCount()); }
    PostMessageW(dlg, WM_COMMAND, IDOK, 0);
}

// The executable `path` laid out in memory as Windows would, its addresses moved to where it is.
static unsigned char *Lay(const wchar_t *path) {
    FILE *f = 0;
    if (_wfopen_s(&f, path, L"rb") != 0) return 0;
    fseek(f, 0, SEEK_END);
    long size = ftell(f);
    rewind(f);
    unsigned char *file = (unsigned char *)malloc(size);
    if (!file || fread(file, 1, size, f) != (size_t)size) return 0;
    fclose(f);
    const IMAGE_NT_HEADERS32 *nt = (const IMAGE_NT_HEADERS32 *)(file + ((IMAGE_DOS_HEADER *)file)->e_lfanew);
    unsigned char *at = (unsigned char *)VirtualAlloc(0, nt->OptionalHeader.SizeOfImage, MEM_COMMIT | MEM_RESERVE,
                                                      PAGE_EXECUTE_READWRITE);
    if (!at) return 0;
    memcpy(at, file, nt->OptionalHeader.SizeOfHeaders);
    const IMAGE_SECTION_HEADER *s = IMAGE_FIRST_SECTION(nt);
    for (int k = 0; k < nt->FileHeader.NumberOfSections; ++k)
        memcpy(at + s[k].VirtualAddress, file + s[k].PointerToRawData, s[k].SizeOfRawData);
    const unsigned moved = (unsigned)(size_t)at - nt->OptionalHeader.ImageBase;
    const IMAGE_DATA_DIRECTORY &dir = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_BASERELOC];
    for (unsigned p = 0; p < dir.Size;) {
        const IMAGE_BASE_RELOCATION *b = (const IMAGE_BASE_RELOCATION *)(at + dir.VirtualAddress + p);
        const WORD *entry = (const WORD *)(b + 1);
        for (unsigned k = 0; k < (b->SizeOfBlock - sizeof(*b)) / 2; ++k)
            if (entry[k] >> 12 == IMAGE_REL_BASED_HIGHLOW) *(unsigned *)(at + b->VirtualAddress + (entry[k] & 0xFFF)) += moved;
        p += b->SizeOfBlock;
    }
    return at;
}

// argv: the folder of the files beside the save, then one word for each thing that happens
int wmain(int argc, wchar_t **argv) {
    gModule = GetModuleHandleW(0);
    _setmode(_fileno(stdout), _O_BINARY);
    setvbuf(stdout, 0, _IONBF, 0);
    gTestWrittenFolder = argv[1];
    gTestMessage = Message;
    gTestDialog = Step;
    gTestHistory = History;
    gTestPurchase = TestPurchase;
    gTestGameState = gState;
    gTestMailWaiting = Waiting;
    gTestQueueMail = Put1;
    *(int *)(gState + EV_SAVE_SLOT) = 2;
    gNames[3] = "Ann";
    gNames[7] = "Bob";
    B200CustomEvents_Startup(&gTestHost);
    LoadCustomEvents();
    for (int i = 2; i < argc; ++i) {
        const wchar_t *a = argv[i], *v = wcschr(a, L'=');
        const int n = v ? _wtoi(v + 1) : 0;
        if (!wcsncmp(a, L"buy=", 4)) {          // buy=<event>:<paid>:<who>: chosen, and the executable queues it
            int index = 0, paid = 0, who = -1;
            swscanf_s(v + 1, L"%d:%d:%d", &index, &paid, &who);
            gCeWhoNew = 0; gCeMailNew = false; gCePaid = paid;
            CeKeepWho(index, who);
            printf("BUY|%d\n", !CeIsEmail(gCustomEvents[index]) || CeMailBuy(index, paid) ? 1 : 0);
        }
        else if (!wcsncmp(a, L"said=", 5)) B200CustomEvents_Said(n, 500);
        else if (!wcsncmp(a, L"play=", 5)) {    // the store is closed: the executable finds the event and plays it
            const int check = B200CustomEvents_CustomCheck(n), at = B200CustomEvents_CustomFind(check);
            const int played = B200CustomEvents_CustomPlay(at);
            printf("PLAY|%d\n", played);
        }
        else if (!wcscmp(a, L"gone")) {         // its event is no longer in the files
            const int check = B200CustomEvents_CustomCheck(0);
            CeEvent kept = gCustomEvents[0];
            gCustomEvents[0].title = CeDup(L"Another"); gCustomChecksMade = -1;
            printf("FIND|%d\n", B200CustomEvents_CustomFind(check));
            gCustomEvents[0] = kept; gCustomChecksMade = -1;
        }
        else if (!wcscmp(a, L"open")) {         // the letter is taken off the computer and opened
            for (int k = 0; k < EV_MAIL_PLACES; ++k) if (Queue()[k] == EV_MAIL_EVENT) { Queue()[k] = 0; break; }
            printf("OPEN|%d\n", B200CustomEvents_Natural(1));
        }
        else if (!wcscmp(a, L"popup")) printf("NATURAL|%d\n", B200CustomEvents_Natural(2));
        else if (!wcscmp(a, L"tick")) { gCeMailThread = GetCurrentThreadId(); gTestMailTick(0, 0, 0, 0); }
        else if (!wcscmp(a, L"letters")) Letters();
        else if (!wcscmp(a, L"records")) Records();
        else if (!wcscmp(a, L"nomail")) memset(Queue(), 0, 4 * EV_MAIL_PLACES);
        else if (!wcsncmp(a, L"slot=", 5)) *(int *)(gState + EV_SAVE_SLOT) = n;
        else if (!wcsncmp(a, L"family=", 7)) WideCharToMultiByte(CP_UTF8, 0, v + 1, -1, gFamily, 32, 0, 0);
        else if (!wcsncmp(a, L"nobody", 6)) gNames[3] = gNames[7] = 0;
        else if (!wcsncmp(a, L"left=", 5)) gNames[n] = 0;
        else if (!wcsncmp(a, L"savefails=", 10)) gTestMailSaveFails = n;
        else if (!wcsncmp(a, L"answer=", 7)) gAnswer = n;
        else if (!wcscmp(a, L"filtered")) gContentFilters = CE_FILTER_F08;
        else if (!wcscmp(a, L"becomespopup")) gCustomEvents[0].kind = CE_KIND_POPUP;
        else if (!wcscmp(a, L"oldgame")) { gTestQueueMail = 0; gTestExe = (const unsigned char *)GetModuleHandleW(L"kernel32.dll"); }
        else if (!wcsncmp(a, L"exe=", 4)) {     // the game's own functions, on a game state of the harness's
            gTestQueueMail = 0;
            gTestGameState = 0;
            gTestExe = Lay(v + 1);
            if (!gTestExe) return 5;
            if (EvFind()) **(unsigned char ***)(size_t)(gEvAt[EV_GAME_STATE] + EV_GAME_STATE_FIELD) = gState;
            printf("FOUND|%d|%d|%d|%d\n", EvFind() ? 1 : 0, CeGameState() == gState ? 1 : 0, EvFindGroup(1) ? 1 : 0,
                   CeCanKill() ? 1 : 0);
        }
        else if (!wcsncmp(a, L"risk=", 5)) printf("RISK|%d\n", CeRiskOk(0, (n & 1) != 0, (n & 2) != 0, (n & 4) != 0) ? 1 : 0);
        else if (!wcsncmp(a, L"choose=", 7)) {
            gPlan = n;
            printf("CHOSEN|%d\n", B200CustomEvents_ChooseFor(2000));
        }
        else return 9;
    }
    return 0;
}
'''

EVENTS = """\
Event: The Parcel
Version: 3
Kind: email
Subject: Is this yours?
From: Mrs. Alder
Text: A parcel came for {name}.
Choice: Keep it
    Money: +50
    Next: later
Choice: Give it back
    Happiness: +5 person
Choice: Open it
    Sick: skin rash person
Page: later
Text: It was a hat.

Event: A Popup
Text: Hello.

Event: Plain
Version: 3
Kind: email
Text: Only words.
"""


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("set VF2_VCVARS32 to Visual Studio's vcvars32.bat")
    tmp = tmp_path_factory.mktemp("email")
    src, exe, script = tmp / "email.cpp", tmp / "email.exe", tmp / "build.bat"
    src.write_text(HARNESS.replace("@SOURCE@", (SRC / "b200customevents.cpp").as_posix()), encoding="utf-8")
    script.write_text(
        "@echo off\r\n"
        f'call "{VCVARS}" >nul || exit /b 1\r\n'
        f'cl /nologo /O2 /MT /EHsc /W4 /WX /DB200CUSTOMEVENTS_TEST /utf-8 "{src}" /Fo"{tmp}\\\\" /Fe"{exe}" '
        "/link kernel32.lib user32.lib gdi32.lib shell32.lib || exit /b 1\r\n", encoding="ascii")
    build = subprocess.run(["cmd", "/c", str(script)], capture_output=True, text=True)
    assert build.returncode == 0, build.stdout + build.stderr
    events = ce.parse(EVENTS, "t.txt")
    assert all(e.ok for e in events), [e.problems for e in events]
    (tmp / ce.COMPILED_NAME).write_bytes(ce.compile_events(events)[0])
    return exe


@pytest.fixture
def dll(built, tmp_path):
    folder = tmp_path / "beside the save"

    def run(*steps: str) -> list[str]:
        done = subprocess.run([str(built), str(folder), *steps], capture_output=True, timeout=60)
        assert done.returncode == 0, (done.returncode, done.stdout, done.stderr)
        return done.stdout.decode("utf-8").splitlines()
    run.file = folder / "mail.dat"
    run.folder = folder
    return run


HEAD = "From: Mrs. Alder\\nTo: The Smith Family\\n\\n"
MAILED = ("buy=0:500:3", "said=1", "play=0")


def test_an_e_mail_waits_on_the_computer_and_opens_there(dll):
    out = dll(*MAILED, "letters", "records", "open", "letters", "records", "open")
    assert out == [
        "BUY|1",
        "MSG|Your custom event is on its way. It comes as an e-mail: drop a family member on the computer to read it.",
        "PLAY|1", "LETTERS|1", "RECORD|2|2|Smith|500|3", "RECORDS|1|0",           # nothing was shown yet
        f"POPUP|1|3|Is this yours?|{HEAD}A parcel came for Ann.|3|Keep it|Give it back|Open it",
        "EFFECT|1|50|3" if "EFFECT|1|50|3" in out else "EFFECT|1|50|-1",
        "POPUP|1|3|Is this yours?|It was a hat.\\n\\n(no effect)|0",                # later pages: the words only
        next(line for line in out if line.startswith("LOG|2|The Parcel|-1|3|")),
        "OPEN|1", "LETTERS", "RECORDS|0|0", "OPEN|0"]                             # then the game's own e-mail
    assert not dll.file.exists()                                                  # none waits: no file


def test_it_still_waits_after_the_game_is_closed(dll):
    dll(*MAILED)
    data = dll.file.read_bytes()
    assert data[:8] == b"VF2WMAIL" and struct.unpack_from("<II", data, 8) == (1, 1) and len(data) == 24 + 180
    assert not (dll.folder / "mail.tmp").exists()
    # the game keeps no letter: the timer puts it back, once, and only while someone is at home
    assert dll("letters", "tick", "tick", "letters", "nomail", "nobody", "tick", "letters") == [
        "LETTERS", "LETTERS|1", "LETTERS"]
    out = dll("tick", "open")
    assert out[0].startswith("POPUP|1|3|Is this yours?|" + HEAD)


def test_another_family_never_gets_it(dll):
    dll(*MAILED)
    for other in (("slot=3",), ("family=Jones",)):
        assert dll(*other, "tick", "letters", "open") == ["LETTERS", "OPEN|0"]
    assert dll("slot=3", "tick", "letters", "slot=2", "tick", "letters") == ["LETTERS", "LETTERS|1"]


def test_the_oldest_opens_first_and_the_next_letter_comes(dll):
    out = dll("buy=2:0:-1", "play=2", "buy=0:0:7", "play=0", "letters", "open", "tick", "letters", "open")
    popups = [line for line in out if line.startswith("POPUP")]
    assert popups[0].split("|")[3:5] == ["Plain", "From: Your Neighbors\\nTo: The Smith Family\\n\\nOnly words.\\n\\n(no effect)"]
    assert popups[1].startswith("POPUP|1|7|Is this yours?|")
    assert [line for line in out if line.startswith("LETTERS")] == ["LETTERS|1", "LETTERS|1"]


def test_the_one_picked_who_left_home_is_replaced(dll):
    out = dll("buy=0:0:7", "play=0", "left=7", "open")
    assert any(line.startswith("POPUP|1|3|") and "A parcel came for Ann." in line for line in out)


def test_with_no_family_name(dll):
    out = dll("family=", "buy=2:0:-1", "play=2", "open")
    assert any("From: Your Neighbors\\nTo: Your Family\\n\\nOnly words." in line for line in out)


def test_a_popup_event_is_carried_as_before(dll):
    out = dll("buy=1:500:3", "said=1", "play=1", "letters", "records")
    assert out[:3] == ["BUY|1", "MSG|Your custom event is on its way.", "POPUP|0|3|A Popup|Hello.\\n\\n(no effect)|0"]
    assert out[-3:] == ["PLAY|1", "LETTERS", "RECORDS|0|0"] and not dll.file.exists()


def test_a_bought_one_is_never_given_back_by_the_dll(dll):
    """The executable owns the money until the letter is on the computer."""
    # the purchase could not be queued: the record goes with it
    out = dll("buy=0:500:3", "said=0", "records", "play=0", "letters")
    assert out[1:] == ["MSG|No custom event was queued. Your $500 was given back.", "RECORDS|0|0", "PLAY|0", "LETTERS"]
    # its event is gone when it is due: the same
    assert dll("buy=0:500:3", "gone", "records") == ["BUY|1", "FIND|-1", "RECORDS|0|0"]
    # it could not be kept (nothing is bought), or not made a letter (the executable gives it back): no EFFECT, no box
    assert dll("savefails=1", "buy=0:500:3", "records") == ["BUY|0", "RECORDS|0|0"]
    assert dll("buy=0:500:3", "savefails=1", "play=0", "records", "letters") == [
        "BUY|1", "PLAY|0", "RECORDS|0|0", "LETTERS"]
    # ... and one that is only bought is never opened
    assert dll("buy=0:500:3", "tick", "letters", "open") == ["BUY|1", "LETTERS", "OPEN|0"]


def test_one_that_cannot_happen_when_it_is_opened_is_given_back_once(dll):
    dll(*MAILED)
    how = "It could not happen when its e-mail was opened."
    out = dll("filtered", "tick", "open", "records", "open")
    assert out == ["EFFECT|1|500|-1", f"PURCHASE|2|The Parcel|500|500|{how}",
                   "MSG|Your e-mail event could not happen, so it was not played. Your $500 was given back.",
                   "OPEN|1", "RECORDS|0|0", "OPEN|0"]
    # the game's popup could not show it
    dll(*MAILED)
    assert "EFFECT|1|500|-1" in dll("answer=-2", "open")
    # a free one: nothing to give back
    out = dll("buy=0:0:3", "play=0", "filtered", "open")
    assert "MSG|Your e-mail event could not happen, so it was not played. Nothing was charged." in out
    assert not any(line.startswith("EFFECT") for line in out)


def test_one_left_without_an_answer_is_over(dll):
    out = dll(*MAILED, "answer=-3", "open", "records")
    assert not any(line.startswith("EFFECT") for line in out) and out[-2:] == ["OPEN|1", "RECORDS|0|0"]


def test_it_never_plays_twice(dll):
    """It is taken out of the file before it plays; when it cannot be, it waits and its letter comes again."""
    out = dll(*MAILED, "savefails=1", "open", "records", "letters", "tick", "letters", "open")
    at = out.index("OPEN|1")
    assert not any(line.startswith("POPUP") for line in out[:at])
    assert out[at + 1:at + 5] == ["RECORD|2|2|Smith|500|3", "RECORDS|1|0", "LETTERS", "LETTERS|1"]
    assert out[at + 5].startswith("POPUP|1|3|")


def test_an_event_that_became_a_popup_still_opens_from_its_letter(dll):
    out = dll(*MAILED, "becomespopup", "open")
    assert any(line.startswith("POPUP|1|3|Is this yours?|") for line in out)


def test_an_e_mail_is_never_shown_as_a_popup(dll):
    """No record of it (mail.dat is gone): the executable gives the money back."""
    out = dll("play=0", "letters")
    assert out == ["PLAY|0", "LETTERS"]


@pytest.mark.parametrize("change", [lambda d: d[:-1], lambda d: d + b"\0", lambda d: d[:30] + b"\7" + d[31:], lambda d: b""])
def test_a_damaged_file_is_set_aside(dll, change):
    dll(*MAILED)
    damaged = change(dll.file.read_bytes())
    dll.file.write_bytes(damaged)
    (dll.folder / "mail.b1").write_bytes(b"an earlier one")
    out = dll("open", *MAILED, "records")
    assert out[0].startswith("PURCHASE|1||0|0|The file of waiting e-mail events could not be read")
    assert out[1] == "OPEN|0" and out[-1] == "RECORDS|1|0"
    assert (dll.folder / "mail.b1").read_bytes() == b"an earlier one"
    assert (dll.folder / "mail.b2").read_bytes() == damaged


def test_a_newer_patchers_file_is_left_alone(dll):
    dll(*MAILED)
    data = bytearray(dll.file.read_bytes()[:-8])
    data[8] = 2
    h = 14695981039346656037
    for b in data:
        h = (h ^ b) * 1099511628211 & (1 << 64) - 1
    newer = bytes(data) + struct.pack("<Q", h)
    dll.file.write_bytes(newer)
    assert dll("open", "buy=0:500:3", "records") == ["OPEN|0", "BUY|0", "RECORDS|0|1"]
    assert dll.file.read_bytes() == newer and len(list(dll.folder.iterdir())) == 1


def test_at_most_32_wait_for_a_family(dll):
    out = dll(*["buy=2:0:-1"] * 32, "choose=0")
    assert "MSG|32 bought e-mails are already waiting on the computer, so no more can be queued now. Read one first, or " \
           "choose Popup." in out
    assert out.count("BUY|1") == 32 and out[-1] == "CHOSEN|0" and not any("Do you want to buy" in line for line in out)


# ---- the Custom Event window
def test_typed_in_the_custom_event_window(dll):
    out = dll("choose=1", "choose=0", "said=1", "play=3", "open")
    assert out[0] == "EDITOR|0|0||It happens shortly, once the store is c"
    assert out[1] == "NOTE|1|It comes as an e-mail: drop a family me"
    assert out[2] == "MSG|The subject is longer than 60 characters."
    assert out[3] == "CHOSEN|0"
    # the draft: a popup again, and the subject typed is still there
    assert out[4].startswith("EDITOR|0|0|About money|It happens shortly")
    assert "MSG|Do you want to buy Custom Event for $2,000?" == out[7]
    written = (dll.folder / "Written Events.dat").read_text(encoding="utf-8")
    assert written.startswith("VF2CE\t3\nE\tTyped\t0\t1\t2\tAbout money\tThe bank\t1\t1\n")
    assert "POPUP|1|3|About money|From: The bank\\nTo: The Smith Family\\n\\nTyped words.\\n\\n(no effect)|0" in out


def test_picked_from_the_library(dll):
    out = dll("choose=2", "said=1", "play=0", "records")
    assert [line for line in out if line.startswith("ROW")] == [
        "ROW|Email Event: The Parcel", "ROW|Popup Event: A Popup", "ROW|Email Event: Plain"]
    assert "CHOSEN|1" in out and "RECORD|2|2|Smith|2000|-1" in out


def test_an_event_that_could_not_be_kept_is_not_queued_and_the_window_stays(dll):
    out = dll("choose=5", "records")
    assert any(line.startswith("MSG|The event could not be saved in your Documents folder, so it was not queued.") for line in out)
    assert "WRITTEN|0" in out and "CHOSEN|4" in out and "RECORDS|1|0" in out


def test_with_another_game_file_e_mail_is_refused_before_anything_is_asked(dll):
    out = dll("oldgame", "choose=2")
    assert "MSG|E-mail events are not available with this game file, so no event was queued. Choose Popup instead." in out
    assert not any("Do you want to buy" in line for line in out) and out[-1] == "CHOSEN|0"


def test_the_at_your_own_risk_question_keeps_its_sentences_apart(dll):
    """Whatever the event can change, a line break stands between any two of the question's sentences."""
    body, family = "This event can lower health or set the food to 0.", \
        "This event can change a family member or the family for good."
    dies = "A family member can die in this event."
    for which, first in ((1, body), (2, family), (3, family + "\n" + body), (5, dies + "\n" + body),
                         (7, "\n".join((dies, family, body)))):
        text = "\n".join(dll(f"risk={which}"))
        assert text.startswith("MSG|" + first + "\n\nRecommended to make a backup of the save.") and "RISK|1" in text


# ---- the executable's own functions
def test_the_dll_finds_and_runs_the_games_own_queue(dll):
    core_exe()
    out = dll(f"exe={CORE_EXE}", *MAILED, "letters", "tick", "letters", "open", "letters")
    assert out[0] == "FOUND|1|1|1|1" and [line for line in out if line.startswith("LETTERS")] == [
        "LETTERS|1", "LETTERS|1", "LETTERS"]


def test_the_dll_refuses_a_changed_executable(dll, tmp_path):
    data = core_exe()
    exe = G.G.Exe(data)
    for name, va in G.prove(data).items():
        changed = bytearray(data)
        changed[exe.pe.get_offset_from_rva(va - exe.base) + S.ENTRY_TAKEN.get(name, 0) + 1] ^= 1
        path = tmp_path / f"{name}.exe"
        path.write_bytes(changed)
        at = [p.name for p in S.PINS].index(name)                      # the e-mail's, the answers', the words'
        want = "FOUND|0|0|1|1" if at < S.MAIL_PIN_COUNT else "FOUND|1|1|0|1" if at < S.MAIL_PIN_COUNT + S.ANSWER_PIN_COUNT \
            else "FOUND|1|1|1|0" if name == "ev_set_health" else "FOUND|1|1|1|1"
        assert dll(f"exe={path}")[0] == want, name
        path.unlink()


def test_the_answers_are_found_while_unicode_text_has_the_games_text_width(dll, tmp_path):
    """Unicode Text puts a jump at the start of ldwFont::GetWidth before the first popup comes: 5 to 7 answers in one
    popup and the number keys must still work with it."""
    unicode_source = (RUNTIME / "native" / "b200unicode" / "b200unicode.cpp").read_text(encoding="utf-8")
    assert f"PlanJump(plan, SITE(GET_WIDTH), (const void *)&UniGetWidth, {S.ENTRY_TAKEN['ev_text_width']});" in unicode_source
    data = core_exe()
    at = G.G.Exe(data).pe.get_offset_from_rva(G.prove(data)["ev_text_width"] - G.G.Exe(data).base)
    path = tmp_path / "unicode.exe"
    path.write_bytes(data[:at] + b"\xE9\x11\x22\x33\x04" + data[at + 5:])
    assert dll(f"exe={path}")[0] == "FOUND|1|1|1|1"
