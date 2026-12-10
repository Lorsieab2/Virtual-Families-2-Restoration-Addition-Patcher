"""Pick an Event for the B200 executable: the Special Upgrades row and its purchase (VF2PurchasePickEvent).

A port of the Virtual Families 1 Fun Patcher's Pick an Event (#108, native/vf1fun/events.inc), itself the Virtual
Villagers patcher's Pick Island Event. Layers (nothing here starts the game; there is no live test):

* always: the generator's constants, the row (gServicesList, its record, icon, price, listing), the purchase's code
  (one Windows dialog with the whole list, VV's Pick Island Event: the owner, 2026-12-07, "use vv's approach with the
  windows dialog!!!" and "put a cancel button for those too!!!!"; every other mEventList entry emptied for one
  FireEvent / FireEmailEvent call and every entry put back on every path; no code or vtable write; the money back
  when nothing is picked or the event can't happen; the Family History record), the strings, the exporter row and the
  Family History DLL's export agree;
* with Visual Studio (VF2_VCVARS32): the purchase's own C++ (cut from the generator) is compiled against stand-ins
  of the game and of Windows' dialog calls (/W4 /WX) and run: an event list of stand-in events and a stand-in
  FireEvent that runs the game's own scan rule; the dialog's template (its five controls, inside the window), its
  list (every event, in the loop's order, the game's encoding read right), OK / a double click / a letter typed pick,
  Cancel / Esc / the X pick nothing and refund; the pick fires only the picked event, the list is the same
  afterwards, a refused event refunds; and the template is built for real Windows (CreateDialogIndirectParamW, hidden)
  at 9, 11 and 14 points (100, 125 and 150% display scale): every label fits its control;
* with the B200 desktop objects (work/desktop_obj_files or VF2_DESKTOP_OBJ_DIR): the private FireEvent scans
  mEventList[1..0x60] asking CanFire (+04h) and the e-mail flag (+14h); every one of the 96 events' GetTitle (+08h) is
  `mov eax, id; ret` and every e-mail flag a plain return, so the picker may read them before CanFire; Roll the
  Dice fires FireEvent(scene, false) from the store as the purchase does;
* with the B210 matrix executables (VF2_B200_MATRIX_GLOB): the private FireEvent's scan and both public entries are
  in every variant, the scan's bound 0x61 in the variants without Island Events and past it in the others.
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
sys.path.insert(0, str(ROOT / "work"))

VCVARS = os.environ.get("VF2_VCVARS32")
MATRIX_GLOB = os.environ.get("VF2_B200_MATRIX_GLOB")
OBJ_DIR = Path(os.environ.get("VF2_DESKTOP_OBJ_DIR") or ROOT / "work" / "desktop_obj_files")
SETTING = "pick_an_event"


def gen_text() -> str:
    return (ROOT / "work" / "patch_mobile_furniture_pack.py").read_text(encoding="utf-8")


def block() -> str:
    """The purchase's generated C++, from its first comment to the R Refreshes the Store loader."""
    gen = gen_text()
    start = gen.index("// Pick an Event (see PICK_EVENT_* in the generator;")
    end = gen.index("// R Refreshes the Store loader", start)
    return gen[start:end]


def function(text: str, head: str) -> str:
    body = text[text.index(head):]
    return body[:body.index("\n}\n") + 3]


# ===================================================================== always
def test_the_constants():
    import patch_mobile_furniture_pack as G
    assert G.PICK_EVENT_ITEM_ID == 0x15D and G.PICK_EVENT_PRICE == 2000
    assert G.PICK_EVENT_FLAG_SECTION == ".vf2pkev" and G.PICK_EVENT_SETTING == SETTING
    assert G.PICK_EVENT_ICON_ITEM in G.VISIBLE_SPECIAL_UPGRADE_ICON_FILES
    # a row of its own: no other row uses the id
    assert G.PICK_EVENT_ITEM_ID not in G.MOBILE_SPECIAL_UPGRADE_ITEM_IDS
    assert G.PICK_EVENT_ITEM_ID not in [item["item_id"] for item in G.CHEAT_UPGRADE_ITEMS]
    assert G.PICK_EVENT_ITEM_ID != G.REVIVE_ITEM_ID
    assert G.PICK_EVENT_ITEM_ID <= G.INVENTORY_ITEMINFO_LAST_ITEM_ID
    ids = G.special_upgrades_added_ids()
    assert ids.index(G.PICK_EVENT_ITEM_ID) == ids.index(G.REVIVE_ITEM_ID) + 1
    # the list end follows Island Events
    assert G.pick_event_list_end() >= 0x61
    if not G.ENABLE_ISLAND_EVENTS:
        assert G.pick_event_list_end() == 0x61


def test_the_row_is_listed_priced_and_bought_like_revives():
    gen = gen_text()
    for needle in ("if (itemId == {PICK_EVENT_ITEM_ID:#x}) {{\n        VF2PurchasePickEvent();\n        return true;\n    }}",
                   "if (itemId == {PICK_EVENT_ITEM_ID:#x}) return !VF2PickEventRowAvailable();",
                   "if (itemId == __VF2_PICK_EVENT_ITEM_ID__) return gVF2FreeGuaranteedCheats == 1 ? 0 : -1;",
                   'f"\\n    case 0x{PICK_EVENT_ITEM_ID:X}: return "',
                   'f"\\n        case 0x{PICK_EVENT_ITEM_ID:X}: frame = "',
                   "PICK_EVENT_ITEM_ID: [PICK_EVENT_ITEM_ID, visible_special_upgrade_icon_id_for(PICK_EVENT_ICON_ITEM), 1,",
                   "patch_pick_event_manifest(manifest)"):
        assert needle in gen, needle
    text = block()
    assert "extern \"C\" bool __cdecl VF2PickEventRowAvailable() {\n    return gVF2PickEvent == 1;\n}" in text
    assert '#pragma section(".vf2pkev", read, write)' in text and "volatile unsigned char gVF2PickEvent = 0;" in text


def test_every_placeholder_of_the_block_is_replaced():
    gen = gen_text()
    rest = gen.replace(block(), "")
    for placeholder in sorted(set(re.findall(r"__VF2_[A-Z0-9_]+__", block()))):
        assert f'"{placeholder}"' in rest, placeholder


def test_the_dialog_is_a_windows_list_with_ok_and_cancel():
    """VV's Pick Island Event (dialog 301: the list left, the description right, OK and Cancel), built in memory by the
    executable and modal over the game's window; no game message box and no Next any more."""
    text = block()
    purchase = function(text, 'extern "C" void __cdecl VF2PurchasePickEvent() {')
    assert "theMessageBoxDlg" not in purchase and "VF2TallBox" not in gen_text() and "Next" not in purchase
    assert "picked = VF2PickEventDialog(utf8);" in purchase
    dialog = function(text, "static int VF2PickEventDialog(bool utf8) {")
    assert ("int answer = w.DialogBoxIndirectParamW(GetModuleHandleW(0), gVF2PickTemplate, w.GetActiveWindow(),\n"
            "                                           VF2PickDialogProc, 0);") in dialog
    assert dialog.index("VF2PickWindowed windowed;") < dialog.index("DialogBoxIndirectParamW")   # out of fullscreen
    # the answer is one of the listed entries, or nothing
    assert "if (answer > 0 && list.index[k] == answer) return answer;" in dialog and dialog.rstrip().endswith("return 0;\n}")
    build = function(text, "static bool VF2PickBuildTemplate(")
    assert build.count("VF2PickTemplateItem(") == 5
    for item in ("VF2PickTemplateItem(0x83, ", "VF2PickTemplateItem(0x81, ", "kVF2PickIdList, none);",
                 "kVF2PickIdNote, none);", "1, pick);", "2, cancel);"):
        assert item in build, item
    proc = function(text, "static int __stdcall VF2PickDialogProc(void *dlg, unsigned msg, unsigned wp, long) {")
    assert "if (id == 2) {" in proc and "if (msg == 0x0010) {" in proc and proc.count("w.EndDialog(dlg, 0);") == 2
    assert "if (k >= 0) w.EndDialog(dlg, list.index[k]);" in proc
    # every Windows call by name, from the DLLs the game has loaded: the executable imports nothing new
    load = function(text, "static bool VF2PickWinLoad(VF2PickWin &win) {")
    assert '"DialogBoxIndirectParamW"' in load and '"MultiByteToWideChar"' in load
    assert "__declspec(dllimport)" not in text.replace(
        'extern "C" __declspec(dllimport) void *__stdcall GetModuleHandleW(const unsigned short *name);', "")
    gen = gen_text()
    ldw = gen[gen.index("class ldwDialog {"):]
    assert ldw[:ldw.index("};")].count("virtual ~ldwDialog();") == 1             # #543


def test_the_dialogs_words_are_string_table_records():
    """Translated with the game's text (the Translations window's rows), read in the game's encoding: UTF-8 while the
    Unicode text DLL says so (Custom Events' MeUnicodeText), else Windows-1252."""
    import patch_mobile_furniture_pack as G
    text = block()
    dialog = function(text, "static int VF2PickEventDialog(bool utf8) {")
    for placeholder in ("__VF2_PICK_EVENT_TITLE_STRING_ID__", "__VF2_PICK_EVENT_QUESTION_STRING_ID__",
                        "__VF2_PICK_EVENT_BUTTON_STRING_ID__", "__VF2_PICK_EVENT_CANCEL_STRING_ID__",
                        "__VF2_PICK_EVENT_POPUP_NOTE_STRING_ID__", "__VF2_PICK_EVENT_EMAIL_NOTE_STRING_ID__",
                        "__VF2_PICK_EVENT_REFUND_NOTE_STRING_ID__"):
        assert placeholder in dialog, placeholder
    utf8 = function(text, "static bool VF2PickUtf8Text() {")
    assert '"B200Unicode_UnicodeTextActive"' in utf8
    wide = function(text, "static void VF2PickWide(")
    assert "win.MultiByteToWideChar(65001, 8, text, -1, out, cap)" in wide and "MultiByteToWideChar(1252, 0," in wide
    rows = dict(G.PATCH_TEXT_ROWS)
    assert rows["eString_PickEventQuestion"] == "Choose the event to happen next:"
    assert rows["eString_PickEventCancel"] == "Cancel"
    keys = [k for k, _t in G.PATCH_TEXT_ROWS]
    # the new rows come last, so no earlier row's id moves (the translations and the B212 tables keep theirs)
    assert keys[-4:] == ["eString_PickEventCancel", "eString_PickEventPopupNote", "eString_PickEventEmailNote",
                         "eString_PickEventRefundNote"]
    import json
    data = json.loads((ROOT / "src" / "vf2_patch_strings.json").read_text(encoding="utf-8"))
    by_key = {r["key"]: r for r in data["table"]}
    for key in keys[-4:] + ["eString_PickEventQuestion", "eString_PickEventDescription"]:
        assert by_key[key]["id"] == G.patch_text_string_id(key) and by_key[key]["english"] == rows[key], key


def test_only_the_list_is_written_and_every_entry_is_put_back():
    text = block()
    code = re.sub(r"//[^\n]*", "", text)
    for word in ("VirtualProtect", "VirtualAlloc", "WriteProcessMemory", "0xE9", "0xE8", "vtable["):
        assert word not in code, word
    fire = function(text, "static bool VF2PickEventCall(void *scene, int index, bool test) {")
    assert fire.count("VF2PickEventList[i] = 0;") == 1 and fire.count("VF2PickEventList[i] = kept[i];") == 1
    # the restore runs after the call, unconditionally, before the result is returned
    call = fire.index("bool fired = test")
    restore = fire.index("VF2PickEventList[i] = kept[i];")
    assert call < restore < fire.index("return fired;")
    assert "return" not in fire[call:restore]
    assert "(events, 0, scene, false)" in fire and "(events, 0, scene)" in fire
    # the purchase only asks (the private FireEvent's test: the scan, nothing shown); the delivery fires
    assert "(events, 0, scene, email, true)" in fire
    assert "return VF2PickEventCall(scene, index, false);" in function(
        text, "static bool VF2PickEventFire(void *scene, int index) {")
    # the only writes to the list are those two
    for line in code.splitlines():
        if re.search(r"VF2PickEventList\[[^\]]*\]\s*=[^=]", line):
            assert line.strip() in ("if (i != index) VF2PickEventList[i] = 0;", "VF2PickEventList[i] = kept[i];"), line


def test_the_game_builds_its_event_list_before_it_is_read():
    """The game builds mEventList only on the first CIslandEvents::Get (live test 2026-12-03: a fresh session listed
    none of the game's events). The purchase, the fire and the Custom Events loader (the Content Filters) call Get
    first."""
    purchase = function(block(), 'extern "C" void __cdecl VF2PurchasePickEvent() {')
    assert purchase.index("VF2PickEventIslandEvents();") < purchase.index("VF2PickEventList[i]")
    fire = function(block(), "static bool VF2PickEventFire(void *scene, int index) {")
    assert "VF2PickEventCall(scene, index, false)" in fire                  # the fire and the "can happen" test share it
    call = function(block(), "static bool VF2PickEventCall(void *scene, int index, bool test) {")
    assert call.index("VF2PickEventIslandEvents();") < call.index("VF2PickEventList[index]")
    loader = function(gen_text(), "static void VF2LoadCustomEventsDll() {")
    assert loader.index("VF2PickEventIslandEvents();") < loader.index("startup(&gVF2CustomEventsHost)")


def test_get_builds_the_list_only_on_its_first_call():
    CoffObject = _objects()
    obj = CoffObject(OBJ_DIR / "IslandEvents.obj")
    get = _code(obj, "?Get@CIslandEvents@@SAPAV1@XZ", 0x50)
    assert get[0x23] == 0xA1 and get[0x28:0x2C] == bytes.fromhex("85c0753a")    # if (!mInstance) ...
    assert get[0x2C:0x2E] == bytes.fromhex("6a08") and get[0x46] == 0xE8 and get[0x4B] == 0xA3   # new; ctor; store


def test_the_money_comes_back_when_nothing_happens():
    purchase = function(block(), 'extern "C" void __cdecl VF2PurchasePickEvent() {')
    assert purchase.count("Money.Adjust((float)paid, false);") == 2
    assert "int paid = VF2ApplyPriceMultiplier(gVF2FreeGuaranteedCheats == 1 ? 0 : __VF2_PICK_EVENT_PRICE__);" in purchase
    # nothing shows while the store is open (the owner: "Popup events just appear once the cheat menu is closed"): the
    # pick (a stock one, or an added one: More Events, listed after the stock ones) is only kept, when it can happen now
    assert "} else if (!VF2PendingAddPick(scene, picked, stockEnd, paid)) {" in purchase
    for word in ("VF2PickEventFire(", "VF2PickEventLog(", "MorePlay"):
        assert word not in purchase, word
    assert "VF2MoreEventsLabel(i - stockEnd, label, sizeof(label));" in purchase
    # nothing listed or Windows' calls missing: no dialog, the money back (the same path as Cancel)
    assert purchase.index("if (VF2PickWinLoad(gVF2PickWin)) {") < purchase.index("if (!picked) {")
    assert purchase.rstrip().endswith("theGameState::Get()->SaveCurrentGame();\n}")


def test_the_labels_are_the_family_historys():
    import patch_mobile_furniture_pack as G
    rows = dict(G.PATCH_TEXT_ROWS)
    assert rows["eString_PickEventPopup"] == "Popup Event" and rows["eString_PickEventEmail"] == "Email Event"
    assert rows["eString_PickEventTitle"] == "Pick an Event" and rows["eString_PickEventButton"] == "Pick This Event"
    keys = [k for k, _t in G.PATCH_TEXT_ROWS]
    assert keys.index("eString_PickEventTitle") == keys.index("eString_ReviveDone") + 1       # chained after Revive's
    hist = (ROOT / "runtime" / "native" / "b200history" / "b200history.cpp").read_text(encoding="utf-8")
    assert 'gEventKind = email ? "Email Event" : "Popup Event";' in hist
    export = function(hist, 'extern "C" __declspec(dllexport) void __cdecl B200History_PickedEvent(int cost) {')
    assert 'Write(slot, "Pick an Event", Body);' in export and 't.S("  Cost: $")' in export
    assert "if (!gEventTitle[0] || gInLoad) return;" in export
    assert '"B200History_PickedEvent"' in block()


def test_the_setting_row():
    import export_offline_patch_bundle as X
    row = next(r for r in X.SETTINGS if r["id"] == SETTING)
    assert row["label"] == "Pick an Event" and row["default"] is True and row["category"] == "optional"
    for needle in ("$2,000", "Free and Guaranteed Cheats", "Pick This Event", "Cancel", "Windows dialog", "given back",
                   "**Needs Patch game executable (always on).**", "On by default", "Family History"):
        assert needle in row["description"], needle
    assert SETTING in X.FINAL_PLAYTEST_DEFAULT_ON_SETTINGS and SETTING in X.SOURCE_BACKED_OPTIONAL_SETTINGS
    assert X.RUNTIME_FLAG_SECTION_BY_SETTING[SETTING] == ".vf2pkev"
    assert X.pick_event_post_asset_patches([], output_exe_name="x.exe", build_manifest_data={}) == []
    free = next(r for r in X.SETTINGS if r["id"] == "free_guaranteed_cheats")["description"]
    assert "Pick an Event" in free
    sys.path.insert(0, str(ROOT / "src"))
    import offline_vf2_patcher_gui as gui
    assert SETTING not in gui.OWNERS_DEFAULT_OFF_SETTING_IDS
    import vf2_how_to_use as guides
    assert SETTING in guides.setting_keys()


def test_the_generator_manifest():
    import patch_mobile_furniture_pack as G
    manifest = {}
    G.patch_pick_event_manifest(manifest)
    entry = manifest["PickEvent"]
    assert entry["runtime_flag"]["source_section"] == ".vf2pkev" and entry["runtime_flag"]["default"] == "00"
    assert entry["store_row"]["item_id"] == "0x15d" and entry["store_row"]["price"] == 2000
    assert entry["offline_patcher_setting"] == SETTING and entry["default"] is True


# ===================================================================== the purchase's C++, compiled and run
HARNESS = r'''
#include <stdio.h>
#include <string.h>
#include <wchar.h>
enum StringId { eStringDummy = 0 };
class ldwScene;
static const char *gStrings[0x2000];
struct theStringManager {
    static theStringManager *Get() { static theStringManager m; return &m; }
    const char *GetString(StringId id) { return gStrings[id] ? gStrings[id] : "?"; }
};
struct CMoney { float total; void Adjust(float v, bool) { total += v; } };
CMoney Money = { 0 };
struct theGameState { int saves; static theGameState *Get() { static theGameState s; return &s; }
                      void SaveCurrentGame() { ++saves; } };
extern "C" volatile unsigned char gVF2FreeGuaranteedCheats = 0;
extern "C" int __cdecl VF2ApplyPriceMultiplier(int price) { return price; }
static void *gStoreScene = (void *)0x1234;
extern "C" void *__cdecl VF2ReviveStoreScene() { return gStoreScene; }
static int gMessages;
static char gLast[512];
class ldwDialog { public: virtual ~ldwDialog() {} int DoModal(ldwScene *, bool); };
class theMessageBoxDlg : public ldwDialog {
public:
    const char *text; bool two; const char *a, *b;
    theMessageBoxDlg(const char *t, int, bool tw, char *first, char *second) : text(t), two(tw), a(first), b(second) {}
    virtual ~theMessageBoxDlg() {}
};
int ldwDialog::DoModal(ldwScene *, bool) {
    theMessageBoxDlg *box = static_cast<theMessageBoxDlg *>(this);
    strncpy(gLast, box->text, sizeof gLast - 1);
    ++gMessages;
    return 0;
}
extern "C" void *VF2PickEventList[0x80];
void *VF2PickEventList[0x80];
// stand-in events: vtable +04h CanFire, +08h GetTitle, +14h the e-mail flag
struct Ev { void **vt; int title; bool email; bool can; int fired; };
static bool __fastcall CanFire(Ev *e, void *) { return e->can; }
static int __fastcall Title(Ev *e, void *) { return e->title; }
static bool __fastcall Email(Ev *e, void *) { return e->email; }
static void *gVt[6] = { 0, (void *)CanFire, (void *)Title, 0, 0, (void *)Email };
// the game's private FireEvent's scan: entries 1..end-1 that can fire and whose e-mail flag equals the argument
static bool Scan(void *, bool email, bool fire) {
    Ev *found = 0; int n = 0;
    for (int i = 1; i < 0x61; ++i) {
        Ev *e = (Ev *)VF2PickEventList[i];
        if (!e) continue;
        if (e->can && e->email == email) { found = e; ++n; }
    }
    if (n != 1) return false;
    if (fire) ++found->fired;
    return true;
}
static void *gMainScene = (void *)0x4321;       // where a kept pick plays: the game's main scene, the store closed
extern "C" bool __fastcall VF2PickEventFireEventSymbolImpl(void *t, void *, void *scene, bool test) {
    return !test && scene == gMainScene && Scan(t, false, true);
}
extern "C" bool __fastcall VF2PickEventFireEmailEventSymbolImpl(void *t, void *, void *scene) {
    return scene == gMainScene && Scan(t, true, true);
}
// the private FireEvent(scene, email, test): the purchase only tests (the scan; nothing fires, nothing shows)
extern "C" bool __fastcall VF2PickEventFireAnySymbolImpl(void *t, void *, void *scene, bool email, bool test) {
    return test && scene == gStoreScene && Scan(t, email, false);
}
extern "C" void __cdecl VF2PickEventFireEventSymbol() {}
extern "C" void __cdecl VF2PickEventFireEmailEventSymbol() {}
// CIslandEvents::Get: the game builds mEventList on its first call only (a fresh session's list is empty until then)
static void (*gBuildList)() = 0;
extern "C" void *__cdecl VF2PickEventIslandEvents() {
    if (gBuildList) { void (*build)() = gBuildList; gBuildList = 0; build(); }
    return (void *)0x5678;
}
static int gLogged = -1;
static void __cdecl Picked(int cost) { gLogged = cost; }
// the Family History log's purchase records (B200History_Purchase): the last one, and how many
enum { kVF2PurchaseCancelled = 0, kVF2PurchaseRefused = 1, kVF2PurchaseRefunded = 2 };
static int gBought, gBoughtWhat, gBoughtKind, gBoughtPrice, gBoughtBack;
static char gBoughtItem[80], gBoughtEvent[200], gBoughtHow[200];
static void __cdecl Bought(int what, const char *item, const char *event, int kind, const char *detail, int price,
                           int back, const char *how) {
    ++gBought; gBoughtWhat = what; gBoughtKind = kind; gBoughtPrice = price; gBoughtBack = back;
    strncpy(gBoughtItem, item ? item : "", 79); gBoughtItem[79] = 0;
    strncpy(gBoughtEvent, event ? event : "", 199); gBoughtEvent[199] = 0;
    strncpy(gBoughtHow, how ? how : "", 199); gBoughtHow[199] = 0;
    if (detail) gBoughtKind = 99;                 // the executable writes no detail line
}
static bool bought(int what, const char *item, const char *event, int kind, int price, int back, const char *how) {
    return gBought == 1 && gBoughtWhat == what && !strcmp(gBoughtItem, item) && !strcmp(gBoughtEvent, event)
        && gBoughtKind == kind && gBoughtPrice == price && gBoughtBack == back && !strcmp(gBoughtHow, how);
}

// ---- Windows, stood in: the modules by name, the dialog calls a model of a dialog with a list box and a note box
extern "C" __declspec(dllimport) int __stdcall MultiByteToWideChar(unsigned, unsigned long, const char *, int,
                                                                  wchar_t *, int);
static bool gUnicodeActive, gNoUser32;
static int __stdcall UnicodeActive() { return gUnicodeActive ? 1 : 0; }
static bool Named(const unsigned short *name, const char *want) {
    if (!name) return false;
    int i = 0;
    for (; want[i]; ++i) if (name[i] != (unsigned short)(unsigned char)want[i]) return false;
    return name[i] == 0;
}
extern "C" void *__stdcall GetModuleHandleW_(const unsigned short *name) {
    if (!name) return (void *)0x400000;
    if (Named(name, "kernel32.dll")) return (void *)0x7001;
    if (Named(name, "vf2history_b200.dll")) return (void *)0x7002;
    if (Named(name, "vf2unicode_b200.dll")) return (void *)0x7003;
    return 0;                                     // SDL2.dll, the Unicode Font DLL: not loaded here
}
static int gLibraries;
extern "C" void *__stdcall LoadLibraryW_(const unsigned short *name) {
    ++gLibraries;
    if (gNoUser32) return 0;
    if (Named(name, "user32.dll")) return (void *)0x7010;
    if (Named(name, "gdi32.dll")) return (void *)0x7011;
    return 0;
}
// the dialog
enum { kList = 0x1001, kNote = 0x1002, kDlg = 0x2000 };
static int gDialogs, gEnded, gEndResult, gCursel, gRows, gData[2048], gExtent, gWidest;
static wchar_t gRow[2048][300], gNote[8192];
static void *gOwner, *gInstance;
static void *gListProc;                           // the subclass the dialog sets on its list
static int gDefaultChars;                         // characters the list box's own procedure got
static const void *gTemplate;
static int __stdcall FakeEndDialog(void *dlg, int result) {
    if (dlg != (void *)kDlg || gEnded) return 0;
    gEnded = 1; gEndResult = result; return 1;
}
static void *__stdcall FakeGetDlgItem(void *, int id) {
    return id == 3001 ? (void *)kList : id == 3002 ? (void *)kNote : 0;
}
static long __stdcall FakeSendMessageW(void *window, unsigned msg, unsigned wp, long lp) {
    if (window != (void *)kList) return 0;
    switch (msg) {
    case 0x0180: wcsncpy(gRow[gRows], (const wchar_t *)lp, 299); gData[gRows] = -1; return gRows++;   // LB_ADDSTRING
    case 0x019A: gData[wp] = (int)lp; return 0;                                                   // LB_SETITEMDATA
    case 0x0199: return (int)wp < gRows ? gData[wp] : -1;                                          // LB_GETITEMDATA
    case 0x0188: return gCursel;                                                                   // LB_GETCURSEL
    case 0x0186: gCursel = (int)wp < gRows ? (int)wp : -1; return gCursel;                         // LB_SETCURSEL
    case 0x018B: return gRows;                                                                     // LB_GETCOUNT
    case 0x0194: gExtent = (int)wp; return 0;                                                      // LB_SETHORIZONTALEXTENT
    case 0x0031: return 0x99;                                                                      // WM_GETFONT
    }
    return 0;
}
static int __stdcall FakeSetWindowTextW(void *window, const unsigned short *text) {
    if (window == (void *)kNote) wcsncpy(gNote, (const wchar_t *)text, 8191);
    return 1;
}
static void *__stdcall FakeGetActiveWindow() { return (void *)0x6000; }
static long __stdcall ListOwnProc(void *, unsigned msg, unsigned, long) { if (msg == 0x0102) ++gDefaultChars; return 0; }
static long __stdcall FakeSetWindowLongW(void *window, int index, long value) {
    if (window != (void *)kList || index != -4) return 0;
    gListProc = (void *)value; return (long)(void *)&ListOwnProc;
}
static long __stdcall FakeCallWindowProcW(void *proc, void *window, unsigned msg, unsigned wp, long lp) {
    return ((long (__stdcall *)(void *, unsigned, unsigned, long))proc)(window, msg, wp, lp);
}
static void *__stdcall FakeCharUpperW(void *c) {
    unsigned long v = (unsigned long)c;
    if (v >= 'a' && v <= 'z') v -= 32;
    if (v == 0xE9) v = 0xC9;
    return (void *)v;
}
static void *__stdcall FakeGetDC(void *) { return (void *)0x55; }
static int __stdcall FakeReleaseDC(void *, void *) { return 1; }
static void *__stdcall FakeSelectObject(void *, void *o) { return o == (void *)0x99 ? (void *)0x66 : (void *)0x99; }
static int __stdcall FakeTextExtent(void *, const unsigned short *, int n, int *size) {
    size[0] = n * 6; size[1] = 15; if (size[0] > gWidest) gWidest = size[0]; return 1;
}
// what the player does in the dialog
enum { DO_OK, DO_DOUBLE, DO_CANCEL, DO_CLOSE, DO_TYPE };
static int gDo = DO_CANCEL, gDoRow, gDoChar, gDoSecondChar;
struct Item { unsigned long style; short x, y, cx, cy; unsigned short id, cls; wchar_t text[200]; };
static Item gItems[16];
static int gItemCount, gCx, gCy, gPoint;
static wchar_t gTitle[200], gFace[40];
static const unsigned short *Words(const unsigned short *q, wchar_t *out, int cap) {
    int n = 0;
    while (*q) { if (n < cap - 1) out[n++] = *q; ++q; }
    out[n] = 0;
    return q + 1;
}
static void ReadTemplate(const void *t) {
    const unsigned short *q = (const unsigned short *)t;
    gItemCount = q[4]; gCx = (short)q[7]; gCy = (short)q[8];
    q += 9;
    q += 2;                                       // no menu, the dialog class
    q = Words(q, gTitle, 200);
    gPoint = *q++;
    q = Words(q, gFace, 40);
    for (int i = 0; i < gItemCount && i < 16; ++i) {
        if (((const unsigned char *)q - (const unsigned char *)t) % 4) ++q;
        Item &it = gItems[i];
        it.style = q[0] | ((unsigned long)q[1] << 16);
        it.x = (short)q[4]; it.y = (short)q[5]; it.cx = (short)q[6]; it.cy = (short)q[7]; it.id = q[8];
        it.cls = q[10];
        q = Words(q + 11, it.text, 200);
        ++q;                                      // creation data
    }
}
typedef int (__stdcall *Proc)(void *, unsigned, unsigned, long);
static int __stdcall FakeDialogBox(void *instance, const void *t, void *owner, Proc proc, long) {
    ++gDialogs; gInstance = instance; gOwner = owner; gTemplate = t; gEnded = 0; gEndResult = -1;
    gRows = 0; gCursel = -1; gExtent = 0; gWidest = 0; gListProc = 0; gNote[0] = 0; gDefaultChars = 0;
    ReadTemplate(t);
    proc((void *)kDlg, 0x0110, 0, 0);             // WM_INITDIALOG
    if (gDo == DO_TYPE) {
        typedef long (__stdcall *Keys)(void *, unsigned, unsigned, long);
        ((Keys)gListProc)((void *)kList, 0x0102, (unsigned)gDoChar, 0);
        if (gDoSecondChar) ((Keys)gListProc)((void *)kList, 0x0102, (unsigned)gDoSecondChar, 0);
        ((Keys)gListProc)((void *)kList, 0x0100, 0x28, 0);      // any other message: the list box's own
        proc((void *)kDlg, 0x0111, 1, 0);
    } else if (gDo == DO_OK || gDo == DO_DOUBLE) {
        gCursel = gDoRow;
        proc((void *)kDlg, 0x0111, 3001 | (1u << 16), 0);       // LBN_SELCHANGE
        proc((void *)kDlg, 0x0111, gDo == DO_OK ? 1 : (3001 | (2u << 16)), 0);
    } else if (gDo == DO_CANCEL) {
        proc((void *)kDlg, 0x0111, 2, 0);
    } else {
        proc((void *)kDlg, 0x0010, 0, 0);         // WM_CLOSE
    }
    return gEnded ? gEndResult : -1;
}
extern "C" void *__stdcall GetProcAddress_(void *module, const char *name) {
    if (!strcmp(name, "B200History_PickedEvent")) return (void *)Picked;
    if (!strcmp(name, "B200History_Purchase")) return (void *)Bought;
    if (!strcmp(name, "B200Unicode_UnicodeTextActive")) return module == (void *)0x7003 ? (void *)UnicodeActive : 0;
    static const struct { const char *name; void *fn; } calls[] = {
        { "DialogBoxIndirectParamW", (void *)FakeDialogBox }, { "EndDialog", (void *)FakeEndDialog },
        { "GetDlgItem", (void *)FakeGetDlgItem }, { "SendMessageW", (void *)FakeSendMessageW },
        { "SetWindowTextW", (void *)FakeSetWindowTextW }, { "GetActiveWindow", (void *)FakeGetActiveWindow },
        { "SetWindowLongW", (void *)FakeSetWindowLongW }, { "CallWindowProcW", (void *)FakeCallWindowProcW },
        { "CharUpperW", (void *)FakeCharUpperW }, { "GetDC", (void *)FakeGetDC }, { "ReleaseDC", (void *)FakeReleaseDC },
        { "SelectObject", (void *)FakeSelectObject }, { "GetTextExtentPoint32W", (void *)FakeTextExtent },
        { "MultiByteToWideChar", (void *)MultiByteToWideChar },
    };
    for (const auto &c : calls) if (!strcmp(name, c.name)) return c.fn;
    return 0;
}
#define GetModuleHandleW GetModuleHandleW_
#define GetProcAddress GetProcAddress_
#define LoadLibraryW LoadLibraryW_
static void VF2ReviveMessage(void *scene, const char *text) {
    char ok[4] = "OK";
    theMessageBoxDlg box(text, 0, false, ok, 0);
    box.DoModal((ldwScene *)scene, false);
}
static void VF2ReviveAppend(char *out, int cap, const char *text) {
    int n = 0;
    while (out[n] && n < cap - 1) ++n;
    while (*text && n < cap - 1) out[n++] = *text++;
    out[n] = '\0';
}
static void VF2ReviveAppendNumber(char *out, int cap, int value) {
    char t[16]; sprintf(t, "%d", value); VF2ReviveAppend(out, cap, t);
}
'''

MAIN = r'''
static Ev events[8];
static void fill() {
    memset(VF2PickEventList, 0, sizeof VF2PickEventList);
    for (int k = 0; k < 8; ++k) VF2PickEventList[1 + k * 3] = &events[k];
}
static void reset(int what, int row) {
    const int titles[8] = { 10, 11, 12, 10, 13, 14, 15, 16 };
    for (int k = 0; k < 8; ++k) {
        events[k].vt = gVt; events[k].title = titles[k]; events[k].email = (k == 4); events[k].can = true;
        events[k].fired = 0;
    }
    fill();
    events[6].can = false;                       // an event that can't happen now
    gDo = what; gDoRow = row; gDoChar = 0; gDoSecondChar = 0;
    gDialogs = 0; gMessages = 0; gLogged = -1; Money.total = 0; gKept = 0; gKeptPaid = -1; gLast[0] = 0; gBought = 0;
}
// the store is closed: the kept pick plays over the main scene and is logged (VF2PendingPlay's stock path)
static void close_store() {
    if (gKept > 0 && gKept < 0x61 && VF2PickEventFire(gMainScene, gKept)) VF2PickEventLog(gKeptPaid);
    gKept = 0;
}
static int same_list() {
    for (int i = 0; i < 0x80; ++i) {
        void *want = (i >= 1 && (i - 1) % 3 == 0 && (i - 1) / 3 < 8) ? (void *)&events[(i - 1) / 3] : 0;
        if (VF2PickEventList[i] != want) return 0;
    }
    return 1;
}
static bool layout_ok() {
    if (gItemCount != 5 || gCx != 400 || gCy != 236 || gPoint != 9 || wcscmp(gFace, L"Segoe UI")) return false;
    for (int i = 0; i < gItemCount; ++i) {
        const Item &a = gItems[i];
        if (a.x < 0 || a.y < 0 || a.x + a.cx > gCx || a.y + a.cy > gCy) return false;
        if (!(a.style & 0x40000000) || !(a.style & 0x10000000)) return false;            // WS_CHILD | WS_VISIBLE
        for (int j = i + 1; j < gItemCount; ++j) {
            const Item &b = gItems[j];
            bool apart = a.x + a.cx <= b.x || b.x + b.cx <= a.x || a.y + a.cy <= b.y || b.y + b.cy <= a.y;
            if (!apart) return false;
        }
    }
    return gItems[0].cls == 0x82 && gItems[1].cls == 0x83 && gItems[1].id == 3001 && gItems[2].cls == 0x81
        && gItems[2].id == 3002 && gItems[3].cls == 0x80 && gItems[3].id == 1 && (gItems[3].style & 0xF) == 1
        && gItems[4].cls == 0x80 && gItems[4].id == 2 && (gItems[4].style & 0xF) == 0
        && (gItems[1].style & 0x00300000) == 0x00300000 && (gItems[2].style & 0x0800)          // both scroll bars; read-only
        && !wcscmp(gTitle, L"Pick an Event") && !wcscmp(gItems[0].text, L"Choose the event to happen next:")
        && !wcscmp(gItems[3].text, L"Pick This Event") && !wcscmp(gItems[4].text, L"Cancel");
}
int main() {
    int failures = 0;
#define CHECK(x) do { if (!(x)) { printf("FAIL %s\n", #x); ++failures; } else printf("ok %s\n", #x); } while (0)
    gStrings[10] = "The Earthquake"; gStrings[11] = "The Bake Sale"; gStrings[12] = "The Kite Contest";
    gStrings[13] = "Subject: Tax Audit"; gStrings[14] = "The Craft Fair"; gStrings[15] = "The RSVP";
    gStrings[16] = "The NCA";
    gStrings[__Q__] = "Choose the event to happen next:"; gStrings[__B__] = "Pick This Event";
    gStrings[__P__] = "Popup Event"; gStrings[__E__] = "Email Event"; gStrings[__X__] = "No event was picked.";
    gStrings[__C__] = "That event can't happen right now."; gStrings[__T__] = "Pick an Event";
    gStrings[__K__] = "Cancel"; gStrings[__PN__] = "POPUP NOTE"; gStrings[__EN__] = "EMAIL NOTE";
    gStrings[__RN__] = "REFUND NOTE";
    // the third event (pop-up), picked with OK on the third row: kept while the store is open, played once closed
    reset(DO_OK, 2);
    Money.total = -2000;                          // the store took the price
    VF2PurchasePickEvent();
    CHECK(gDialogs == 1 && layout_ok());
    CHECK(gOwner == (void *)0x6000 && gInstance == (void *)0x400000);   // modal over the game's own window
    CHECK(gRows == 8 && gData[0] == 0 && gData[7] == 7 && gExtent == gWidest + 8 && gWidest > 0);
    CHECK(!wcscmp(gRow[0], L"Popup Event: The Earthquake") && !wcscmp(gRow[3], L"Popup Event: The Earthquake (2)"));
    CHECK(!wcscmp(gRow[4], L"Email Event: Subject: Tax Audit"));
    CHECK(!wcscmp(gNote, L"Popup Event: The Kite Contest\r\n\r\nPOPUP NOTE\r\n\r\nREFUND NOTE"));
    CHECK(events[2].fired == 0 && gKept == 7 && gKeptPaid == 2000 && gLogged == -1);   // nothing in the store
    CHECK(same_list());
    CHECK(Money.total == -2000 && gMessages == 0);
    CHECK(theGameState::Get()->saves == 1);
    close_store();
    CHECK(events[2].fired == 1 && events[0].fired == 0 && events[1].fired == 0 && gLogged == 2000);
    CHECK(gBought == 0);                          // bought and delivered: its own record only
    CHECK(same_list());
    // an Email Event, by a double click: kept too (it waits for the computer); its note is the e-mail's
    reset(DO_DOUBLE, 4);
    VF2PurchasePickEvent();
    CHECK(events[4].fired == 0 && gKept == 13 && !wcscmp(gNote, L"Email Event: Subject: Tax Audit\r\n\r\nEMAIL NOTE"
                                                              L"\r\n\r\nREFUND NOTE"));
    close_store();
    CHECK(events[4].fired == 1 && same_list());
    // a letter typed jumps to the next event whose title starts with it: "s" to Subject: Tax Audit (row 4), OK picks it
    reset(DO_TYPE, 0);
    gDoChar = 's';
    VF2PurchasePickEvent();
    CHECK(gCursel == 4 && gKept == 13 && gDefaultChars == 0);          // the list box's own search never saw it
    close_store();
    // "t" from the first row: The Bake Sale (the next "T" after The Earthquake), then "t" again: The Kite Contest
    reset(DO_TYPE, 0);
    gDoChar = 't'; gDoSecondChar = 't';
    VF2PurchasePickEvent();
    CHECK(gCursel == 2 && gKept == 7);
    close_store();
    // a letter no title starts with: the selection stays
    reset(DO_TYPE, 0);
    gDoChar = 'z';
    VF2PurchasePickEvent();
    CHECK(gCursel == 0 && gKept == 1);
    close_store();
    // an event that can't happen now: nothing is kept, the money comes back, the list is the same
    reset(DO_OK, 6);
    Money.total = -2000;
    VF2PurchasePickEvent();
    CHECK(events[6].fired == 0 && gKept == 0 && Money.total == 0 && gMessages == 1 && gLogged == -1);
    CHECK(strcmp(gLast, "That event can't happen right now.") == 0 && same_list());
    CHECK(bought(kVF2PurchaseRefunded, "Pick an Event", "The RSVP", 0, 2000, 2000, "it could not happen now"));
    // Cancel (or Esc): nothing picked, the money back, nothing kept
    reset(DO_CANCEL, 0);
    Money.total = -2000;
    VF2PurchasePickEvent();
    CHECK(gDialogs == 1 && gKept == 0 && Money.total == 0 && gMessages == 1 && strcmp(gLast, "No event was picked.") == 0);
    CHECK(bought(kVF2PurchaseCancelled, "Pick an Event", "", -1, 2000, 2000, "Cancel (or Esc)"));
    CHECK(same_list());
    // the window's X: the same
    reset(DO_CLOSE, 0);
    Money.total = -2000;
    VF2PurchasePickEvent();
    CHECK(gKept == 0 && Money.total == 0 && strcmp(gLast, "No event was picked.") == 0);
    CHECK(bought(kVF2PurchaseCancelled, "Pick an Event", "", -1, 2000, 2000, "the window's X"));
    // a fresh session: the list is empty until the game's own Get builds it; every event is still listed
    reset(DO_CANCEL, 0);
    memset(VF2PickEventList, 0, sizeof VF2PickEventList);
    gBuildList = fill;
    Money.total = -2000;
    VF2PurchasePickEvent();
    CHECK(gBuildList == 0 && gRows == 8 && same_list());
    CHECK(strstr(gLast, "No event was picked.") != 0 && Money.total == 0);
    // ... and a pick in a fresh session fires that event
    reset(DO_OK, 1);
    memset(VF2PickEventList, 0, sizeof VF2PickEventList);
    gBuildList = fill;
    VF2PurchasePickEvent();
    CHECK(gBuildList == 0 && events[1].fired == 0 && gKept == 4 && same_list());   // kept while the store is open
    close_store();
    CHECK(events[1].fired == 1 && same_list());
    // More Events' added events come after the game's own; their kind from their line
    reset(DO_OK, 9);
    gAdded = 2;
    VF2PurchasePickEvent();
    CHECK(gRows == 10 && !wcscmp(gRow[8], L"Popup Event: The Sea Shell") && !wcscmp(gRow[9], L"Email Event: The Letter"));
    CHECK(gKept == 0x61 + 1 && !wcscmp(gNote, L"Email Event: The Letter\r\n\r\nEMAIL NOTE\r\n\r\nREFUND NOTE"));
    gAdded = 0; gKept = 0;
    // the game's encoding: UTF-8 while the Unicode text DLL says so, else Windows-1252
    gStrings[11] = "Caf\xc3\xa9 Day";
    gUnicodeActive = true;
    reset(DO_CANCEL, 0);
    VF2PurchasePickEvent();
    CHECK(!wcscmp(gRow[1], L"Popup Event: Caf\x00e9 Day"));
    gUnicodeActive = false;
    reset(DO_CANCEL, 0);
    VF2PurchasePickEvent();
    CHECK(!wcscmp(gRow[1], L"Popup Event: Caf\x00c3\x00a9 Day"));      // the same bytes as Windows-1252 letters
    gStrings[11] = "Caf\xe9 Day";
    gUnicodeActive = true;
    reset(DO_CANCEL, 0);
    VF2PurchasePickEvent();
    CHECK(!wcscmp(gRow[1], L"Popup Event: Caf\x00e9 Day"));            // not UTF-8: read as Windows-1252
    gUnicodeActive = false;
    gStrings[11] = "The Bake Sale";
    // Windows' dialog calls not there: no dialog, nothing picked, the money back
    reset(DO_OK, 2);
    gNoUser32 = true;
    Money.total = -2000;
    VF2PurchasePickEvent();
    CHECK(gDialogs == 0 && gKept == 0 && Money.total == 0 && strcmp(gLast, "No event was picked.") == 0);
    CHECK(bought(kVF2PurchaseRefunded, "Pick an Event", "", -1, 2000, 2000, "the list could not be shown"));
    gNoUser32 = false;
    // nothing to list: no dialog
    reset(DO_OK, 0);
    memset(VF2PickEventList, 0, sizeof VF2PickEventList);
    Money.total = -2000;
    VF2PurchasePickEvent();
    CHECK(gDialogs == 0 && Money.total == 0 && strcmp(gLast, "No event was picked.") == 0);
    // free: nothing to give back
    gVF2FreeGuaranteedCheats = 1;
    reset(DO_CANCEL, 0);
    VF2PurchasePickEvent();
    CHECK(Money.total == 0);
    CHECK(bought(kVF2PurchaseCancelled, "Pick an Event", "", -1, 0, 0, "Cancel (or Esc)"));   // free: nothing back
    gVF2FreeGuaranteedCheats = 0;
    printf("== %d failure(s) ==\n", failures);
    return failures;
}
'''


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    if not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to Visual Studio's vcvars32.bat")
    out = tmp_path_factory.mktemp("pick_event")
    text = block()
    # the generated block, with the game's symbols given to the stand-ins
    text = text.replace('#pragma comment(linker, "/alternatename:', "// (alternatename) ")
    text = text.replace("extern \"C\" void *VF2PickEventList[];", "")
    # More Events' DLL calls: two added events when the run asks for them (tests/test_b200_more_events.py plays them)
    text = text.replace("static int VF2MoreEventsCount();",
                        "static int gAdded;\nstatic int VF2MoreEventsCount() { return gAdded; }")
    text = text.replace("static int VF2MoreEventsLabel(int n, char *out, int cap);",
                        "static int VF2MoreEventsLabel(int n, char *out, int cap) {\n"
                        "    strncpy(out, n == 0 ? \"Popup Event: The Sea Shell\" : \"Email Event: The Letter\", cap - 1);\n"
                        "    out[cap - 1] = 0; return (int)strlen(out);\n}")
    # the kept pick (VF2PendingAddPick is with the Custom Events loader): a stand-in that keeps a stock pick that can
    # happen now, as the real one does before writing it to Pending Events.dat
    keep = "static bool VF2PendingAddPick(void *scene, int picked, int stockEnd, int paid);"
    assert keep in text
    text = text.replace(keep, "static int gKept, gKeptPaid;\n"
                              "static bool VF2PendingAddPick(void *scene, int picked, int stockEnd, int paid) {\n"
                              "    if (picked >= stockEnd) { gKept = picked; gKeptPaid = paid; return true; }\n"
                              "    if (!VF2PickEventCall(scene, picked, true)) return false;\n"
                              "    gKept = picked; gKeptPaid = paid; return true;\n}")
    text = text.replace("extern \"C\" void *__cdecl VF2PickEventIslandEvents();", "")
    text = text.replace("extern \"C\" void __cdecl VF2PickEventFireEventSymbol();", "")
    text = text.replace("extern \"C\" void __cdecl VF2PickEventFireEmailEventSymbol();", "")
    text = text.replace("extern \"C\" void __cdecl VF2PickEventFireAnySymbol();", "")
    text = text.replace("(void *)&VF2PickEventFireAnySymbol", "(void *)&VF2PickEventFireAnySymbolImpl")
    text = text.replace("extern \"C\" __declspec(dllimport) void *__stdcall GetModuleHandleW(const unsigned short *name);", "")
    text = text.replace("(void *)&VF2PickEventFireEmailEventSymbol", "(void *)&VF2PickEventFireEmailEventSymbolImpl")
    text = text.replace("(void *)&VF2PickEventFireEventSymbol", "(void *)&VF2PickEventFireEventSymbolImpl")
    ids = dict(Q=0x1001, B=0x1002, T=0x1003, P=0x1004, E=0x1005, X=0x1006, C=0x1007, K=0x1008, PN=0x1009,
               EN=0x100A, RN=0x100B)
    for key, value in (("__VF2_PICK_EVENT_LIST_END__", "0x61"), ("__VF2_PICK_EVENT_PRICE__", "2000"),
                       ("__VF2_PICK_EVENT_QUESTION_STRING_ID__", hex(ids["Q"])),
                       ("__VF2_PICK_EVENT_BUTTON_STRING_ID__", hex(ids["B"])),
                       ("__VF2_PICK_EVENT_TITLE_STRING_ID__", hex(ids["T"])),
                       ("__VF2_PICK_EVENT_CANCEL_STRING_ID__", hex(ids["K"])),
                       ("__VF2_PICK_EVENT_POPUP_NOTE_STRING_ID__", hex(ids["PN"])),
                       ("__VF2_PICK_EVENT_EMAIL_NOTE_STRING_ID__", hex(ids["EN"])),
                       ("__VF2_PICK_EVENT_REFUND_NOTE_STRING_ID__", hex(ids["RN"])),
                       ("__VF2_PICK_EVENT_POPUP_STRING_ID__", hex(ids["P"])),
                       ("__VF2_PICK_EVENT_EMAIL_STRING_ID__", hex(ids["E"])),
                       ("__VF2_PICK_EVENT_NONE_STRING_ID__", hex(ids["X"])),
                       ("__VF2_PICK_EVENT_CANNOT_STRING_ID__", hex(ids["C"]))):
        text = text.replace(key, value)
    assert not re.findall(r"__VF2_[A-Z0-9_]+__", text)
    main = MAIN
    for k, v in sorted(ids.items(), key=lambda kv: -len(kv[0])):
        main = main.replace(f"__{k}__", hex(v))
    (out / "pick.cpp").write_text(HARNESS + text + main, encoding="utf-8")
    run = subprocess.run(f'"{VCVARS}" >nul && cl /nologo /EHsc /W4 /WX /wd4100 /wd4505 /D_CRT_SECURE_NO_WARNINGS pick.cpp '
                         f'/Fe:pick.exe /link kernel32.lib',
                         shell=True, cwd=out, capture_output=True, text=True)
    assert run.returncode == 0 and (out / "pick.exe").is_file(), run.stdout + run.stderr
    return out / "pick.exe"


def test_the_purchase_runs(harness):
    r = subprocess.run([str(harness)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "FAIL" not in r.stdout and "== 0 failure(s) ==" in r.stdout


FIT = r'''
#include <windows.h>
#include <stdio.h>
enum { kVF2PickIdList = 3001, kVF2PickIdNote = 3002 };
@TEMPLATE@
static INT_PTR CALLBACK Quiet(HWND, UINT msg, WPARAM, LPARAM) { return msg == WM_INITDIALOG; }
// Every label fits its control, measured with the dialog's own font (DrawTextW, as the control draws it): one line for
// the prompt and the buttons (a button keeps 4 pixels each side for its frame), the wrapped notes in their box.
static int Check(int point) {
    int failures = 0;
    static const wchar_t title[] = L"Pick an Event", prompt[] = L"Choose the event to happen next:",
                         pick[] = L"Pick This Event", cancel[] = L"Cancel";
    VF2PickBuildTemplate((const unsigned short *)title, (const unsigned short *)prompt,
                         (const unsigned short *)pick, (const unsigned short *)cancel);
    unsigned short *t = gVF2PickTemplate;
    int at = 9 + 2 + (int)wcslen(title) + 1;
    t[at] = (unsigned short)point;                         // the display scale, as the font's size
    HWND dlg = CreateDialogIndirectParamW(GetModuleHandleW(0), (LPCDLGTEMPLATEW)t, 0, Quiet, 0);
    if (!dlg) { printf("FAIL no dialog at %d points\n", point); return 1; }
    static const wchar_t notes[] = L"Popup Event: The Earthquake (2)\r\n\r\nA Popup Event shows in the game's own "
        L"popup as soon as the store is closed.\r\n\r\nIf the event can't happen right now, nothing happens and your "
        L"money is given back. Cancel picks nothing and gives your money back.";
    SetDlgItemTextW(dlg, 3002, notes);
    int ids[4] = { -1, 1, 2, 3002 };
    HWND children[4] = { 0, GetDlgItem(dlg, 1), GetDlgItem(dlg, 2), GetDlgItem(dlg, 3002) };
    for (HWND c = GetWindow(dlg, GW_CHILD); c; c = GetWindow(c, GW_HWNDNEXT))
        if (GetDlgCtrlID(c) == 0xFFFF || GetDlgCtrlID(c) == -1) children[0] = c;
    for (int i = 0; i < 4; ++i) {
        HWND c = children[i];
        if (!c) { printf("FAIL control %d missing\n", ids[i]); ++failures; continue; }
        wchar_t text[600];
        GetWindowTextW(c, text, 600);
        RECT box; GetClientRect(c, &box);
        HDC dc = GetDC(c);
        HGDIOBJ was = SelectObject(dc, (HFONT)SendMessageW(c, WM_GETFONT, 0, 0));
        RECT need = { 0, 0, box.right - (ids[i] == 3002 ? 0 : 0), 0 };
        if (ids[i] == 3002) {
            // the notes wrap in the box (less its scroll bar); a longer text scrolls, this English must not need to
            need.right = box.right;
            DrawTextW(dc, text, -1, &need, DT_CALCRECT | DT_WORDBREAK | DT_EDITCONTROL);
            if (need.bottom > box.bottom) { printf("FAIL the notes need %d of %d pixels at %d points\n", (int)need.bottom, (int)box.bottom, point); ++failures; }
        } else {
            DrawTextW(dc, text, -1, &need, DT_CALCRECT | DT_SINGLELINE);
            int room = box.right - (ids[i] == -1 ? 0 : 8);
            if (need.right > room || need.bottom > box.bottom) {
                printf("FAIL %ls needs %dx%d of %dx%d at %d points\n", text, (int)need.right, (int)need.bottom, room, (int)box.bottom, point);
                ++failures;
            }
        }
        SelectObject(dc, was);
        ReleaseDC(c, dc);
    }
    DestroyWindow(dlg);
    printf("%d points: %d failure(s)\n", point, failures);
    return failures;
}
int main() {
    int failures = 0;
    static const int points[3] = { 9, 11, 14 };
    for (int point : points) failures += Check(point);   // 100%, 125% and 150% of the display scale
    return failures;
}
'''


def test_every_label_fits_its_control_at_every_display_scale(tmp_path):
    """The template, built for real Windows (CreateDialogIndirectParamW, never shown): the prompt, Pick This Event,
    Cancel and an event's notes fit their controls at 9, 11 and 14 points. A dialog's size is in dialog units, which
    grow with its font, so the font's size stands for the display scale (100, 125, 150%)."""
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to Visual Studio's vcvars32.bat")
    text = block()
    start = text.index("static __declspec(align(4)) unsigned short gVF2PickTemplate[2048];")
    end = text.index("// While the dialog is open the game leaves fullscreen")
    (tmp_path / "fit.cpp").write_text(FIT.replace("@TEMPLATE@", text[start:end]), encoding="utf-8")
    run = subprocess.run(f'"{VCVARS}" >nul && cl /nologo /EHsc /W4 /WX fit.cpp /Fe:fit.exe /link user32.lib gdi32.lib',
                         shell=True, cwd=tmp_path, capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr
    r = subprocess.run([str(tmp_path / "fit.exe")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and "14 points: 0 failure(s)" in r.stdout, r.stdout + r.stderr


# ===================================================================== the game's objects
def _objects():
    if not (OBJ_DIR / "IslandEvents.obj").is_file():
        pytest.skip("needs the B200 desktop objects (work/desktop_obj_files or VF2_DESKTOP_OBJ_DIR)")
    from coff_patch import CoffObject
    return CoffObject


def _code(obj, name, length):
    sym = obj.symbol(name)
    start = obj.section(sym.section).raw_ptr + sym.value
    return bytes(obj.buf[start:start + length])


def test_the_scan_and_the_event_methods_are_what_the_picker_reads():
    CoffObject = _objects()
    obj = CoffObject(OBJ_DIR / "IslandEvents.obj")
    scan = _code(obj, "?FireEvent@CIslandEvents@@AAE_NPAVldwScene@@_N1@Z", 0x110)
    assert bytes.fromhex("8B01 8B4004 FFD0 84C0".replace(" ", "")) in scan            # CanFire, vtable +04h
    assert bytes.fromhex("8B01 8B4014 FFD0".replace(" ", "")) in scan                 # the e-mail flag, +14h
    assert bytes.fromhex("be01000000") in scan and bytes.fromhex("83fe617cc0") in scan   # i = 1 .. < 0x61
    public = _code(obj, "?FireEvent@CIslandEvents@@QAE_NPAVldwScene@@_N@Z", 0x3C)
    assert public[:0x0B] == bytes.fromhex("558becff750c6a00ff7508")       # FireEvent(scene, email 0, test)
    email = _code(obj, "?FireEmailEvent@CIslandEvents@@QAE_NPAVldwScene@@@Z", 0x35)
    assert email[:0x0A] == bytes.fromhex("558bec6a006a01ff7508")          # FireEvent(scene, email 1, test 0)
    titles = flags = 0
    for sym in obj.symbols:
        if sym.section <= 0:
            continue
        if sym.name.startswith("?GetTitle@CEvent"):
            code = _code(obj, sym.name, 6)
            assert code[0] == 0xB8 and code[5] == 0xC3, sym.name                     # mov eax, id; ret
            titles += 1
        if sym.name.startswith("?IsEmailEvent@CEvent"):
            assert _code(obj, sym.name, 3) in (b"\xB0\x01\xC3", b"\x32\xC0\xC3"), sym.name
            flags += 1
    assert titles == 96


def test_roll_the_dice_fires_from_the_store_as_the_purchase_does():
    CoffObject = _objects()
    obj = CoffObject(OBJ_DIR / "ScrollingStoreScene.obj")
    names = [obj.symbol_by_index[idx].name for sec in obj.sections for idx in
             (struct.unpack_from("<IIH", obj.buf, sec.reloc_ptr + 10 * k)[1] for k in range(sec.nreloc))
             if idx in obj.symbol_by_index]
    assert names.count("?FireEvent@CIslandEvents@@QAE_NPAVldwScene@@_N@Z") == 2


# ===================================================================== the B210 matrix executables
def test_every_matrix_executable_has_the_scan_and_both_entries():
    found = sorted(Path(p) for p in glob.glob(MATRIX_GLOB)) if MATRIX_GLOB else []
    if not found:
        pytest.skip("VF2_B200_MATRIX_GLOB is not set to the matrix executables")
    public = re.compile(rb"\x55\x8B\xEC\xFF\x75\x0C\x6A\x00\xFF\x75\x08\xE8....\x84\xC0\x74\x28", re.DOTALL)
    email = re.compile(rb"\x55\x8B\xEC\x6A\x00\x6A\x01\xFF\x75\x08\xE8....\x84\xC0\x74\x22", re.DOTALL)
    scan = re.compile(rb"\x8B\x01\x8B\x40\x14\xFF\xD0\x84\xDB\x75\x06\x84\xC0\x74\x06\xEB\x0C\x84\xC0\x74\x08"
                      rb"\x89\xB4\xBD\x6C\xFE\xFF\xFF\x47\x46\x83\xFE(.)\x7C\xC0", re.DOTALL)
    import patch_mobile_furniture_pack as G
    assert G.ENABLE_ISLAND_EVENTS          # the default generator: the Island Events list end
    for exe in found:
        data = exe.read_bytes()
        assert len(public.findall(data)) == 1 and len(email.findall(data)) == 1, exe
        bounds = scan.findall(data)
        assert len(bounds) == 1, exe
        bound = bounds[0][0]
        island = "island_events" in exe.parent.name or "final_all_enabled" in exe.parent.name
        assert bound == (G.pick_event_list_end() if island else 0x61), (exe, hex(bound))
