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
    # out of fullscreen for the dialog and every box after it (the purchase keeps it so until it returns)
    purchase_body = purchase[purchase.index("VF2PickWindowed windowed;"):]
    assert "picked = VF2PickEventDialog(utf8);" in purchase_body and "VF2PickConfirm(title, paid)" in purchase_body
    assert "VF2PickWindowed windowed;" in function(text, "static int VF2PickBox(")
    # the answer is one of the listed entries, or nothing
    assert "if (answer > 0 && list.index[k] == answer) return answer;" in dialog and dialog.rstrip().endswith("return 0;\n}")
    build = function(text, "static bool VF2PickBuildTemplate(")
    assert build.count("VF2PickTemplateItem(") == 6
    for item in ("VF2PickTemplateItem(0x83, ", "VF2PickTemplateItem(0x81, ", "kVF2PickIdList, none);",
                 "kVF2PickIdNote, none);", "1, pick);", "2, cancel);", "kVF2PickIdPrompt, prompt);",
                 "VF2PickTemplateItem(0x80, 0x0003 | tab, 8, 198, 384, 12, kVF2PickIdOverride, overrideText);"):
        assert item in build, item
    # resizable (VV's dialog kit): WS_THICKFRAME, no DS_MODALFRAME, never smaller than it opens, controls anchored
    assert "0x00040000UL" in build and "0x80 | 0x40" not in build
    proc = function(text, "static int __stdcall VF2PickDialogProc(void *dlg, unsigned msg, unsigned wp, long lp) {")
    assert "if (id == 2) {" in proc and "if (msg == 0x0010) {" in proc and proc.count("w.EndDialog(dlg, 0);") == 2
    assert "if (VF2PickTakeable(k)) {" in proc and "w.EndDialog(dlg, list.index[k]);" in proc
    assert "gVF2PickOverride = false;" in proc                       # unticked every time it opens
    assert "if (msg == 0x0024) {" in proc and "if (msg == 0x0005) {" in proc and "VF2PickRememberPlaces(dlg);" in proc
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
    assert rows["eString_PickEventQuestion"] == "Choose the event that will happen next:"
    assert rows["eString_PickEventCancel"] == "Cancel"
    keys = [k for k, _t in G.PATCH_TEXT_ROWS]
    # the new rows come last, so no earlier row's id moves (the translations and the B212 tables keep theirs): B213's
    # override rows, then the needs sentences, after the four of the Windows dialog
    # (Marriage Candidates' three messages, owner item #11, came after all of them)
    added = [k for k, _t in G.PATCH_TEXT_ROWS[keys.index("eString_PickEventNotPossibleSuffix"):
                                              keys.index("eString_MarriageCandidatesOpposite")]]
    start = keys.index("eString_PickEventNotPossibleSuffix")
    assert keys[start - 4:start] == ["eString_PickEventCancel", "eString_PickEventPopupNote",
                                     "eString_PickEventEmailNote", "eString_PickEventRefundNote"]
    assert added[-len(G.PICK_NEEDS_KEYS):] == G.PICK_NEEDS_KEYS
    # the area 1 spec's exact words (the Virtual Families 1 patcher uses the same)
    for key, words in (("eString_PickEventNotPossibleSuffix", " - not possible right now"),
                       ("eString_PickEventOverrideOnlySuffix", " (only with the override)"),
                       ("eString_PickEventNotPossibleNow", "Not possible right now: {needs}."),
                       ("eString_PickEventNotEvenOverride", "Not possible even with the override: {needs}."),
                       ("eString_PickEventOverrideBox", "Override: allow events that are normally not possible"),
                       ("eString_PickEventOverrideWarning3", "Press OK to turn the override on, or Cancel."),
                       ("eString_PickEventConfirm", "Do you want to buy Pick an Event ({event}) for {price}?"),
                       ("eString_PickEventConfirmPress", "Press OK to confirm, or Cancel."),
                       ("eString_PickEventOnItsWay", "{event} is on its way."),
                       ("eString_PickEventNoMoney", "This costs {price}, and your family has {money}."),
                       ("eString_PickEventCannot", "That event can't happen right now, so nothing happened. Your "
                                                   "{price} was given back."),
                       ("eString_PickEventCannotFree", "That event can't happen right now, so nothing happened. "
                                                       "No money has been deducted.")):
        assert rows[key] == words, key
    # "No money has been deducted" only for a free pick (nothing paid); the unused "Not enough money" title is gone, its
    # place (so no later row's id moves) taken by the free pick's refund
    assert [k for k, v in rows.items() if k.startswith("eString_Pick") and "No money has been deducted" in v] == [
        "eString_PickEventCannotFree"]
    assert "eString_PickEventNoMoneyTitle" not in rows
    assert keys.index("eString_PickEventCannotFree") == keys.index("eString_PickEventOnItsWay") + 1
    refund = function(text, "static bool VF2PickRefundMessage(int paid) {")
    assert "if (paid <= 0) {" in refund and "__VF2_PICK_EVENT_CANNOT_FREE_STRING_ID__" in refund
    assert "paid > 0 ? __VF2_PICK_EVENT_NONE_STRING_ID__" in text
    keys = keys[-4:] + added
    import json
    data = json.loads((ROOT / "src" / "vf2_patch_strings.json").read_text(encoding="utf-8"))
    by_key = {r["key"]: r for r in data["table"]}
    for key in keys + ["eString_PickEventQuestion", "eString_PickEventDescription"]:
        assert by_key[key]["id"] == G.patch_text_string_id(key) and by_key[key]["english"] == rows[key], key


def test_only_the_list_is_written_and_every_entry_is_put_back():
    text = block()
    code = re.sub(r"//[^\n]*", "", text)
    for word in ("VirtualProtect", "VirtualAlloc", "WriteProcessMemory", "0xE9", "0xE8", "vtable["):
        assert word not in code, word
    fire = function(text, "static bool VF2PickEventCall(void *scene, int index, bool test, bool force = false) {")
    assert fire.count("VF2PickEventList[i] = 0;") == 1 and fire.count("VF2PickEventList[i] = kept[i];") == 1
    # the restore runs after the call, unconditionally, before the result is returned; the forced event's own table
    # pointer is put back first
    call = fire.index("bool fired = false;")
    own = fire.index("if (force) *(void ***)event = gVF2PickForceOwn;")
    restore = fire.index("VF2PickEventList[i] = kept[i];")
    assert call < own < restore < fire.index("return fired;")
    assert "return" not in fire[call:restore]
    assert "(events, 0, scene, false)" in fire and "(events, 0, scene)" in fire
    # the purchase only asks (the private FireEvent's test: the scan, nothing shown); the delivery fires
    assert "(events, 0, scene, email, true)" in fire
    assert "return VF2PickEventCall(scene, index, false, force);" in function(
        text, "static bool VF2PickEventFire(void *scene, int index, bool force = false) {")
    # the only writes to the list are those two
    for line in code.splitlines():
        if re.search(r"VF2PickEventList\[[^\]]*\]\s*=[^=]", line):
            assert line.strip() in ("if (i != index) VF2PickEventList[i] = 0;", "VF2PickEventList[i] = kept[i];"), line
    # the only write to a game object's table pointer: the forced event's, to the copy and back, only for an event its
    # traced row allows; the copy is the whole table (17 entries, the word before them) with only CanFire (+04h) changed
    writes = [line.strip() for line in code.splitlines() if re.search(r"\*\(void \*\*\*\)event\s*=[^=]", line)]
    assert writes == ["*(void ***)event = gVF2PickForceTable + 1;", "if (force) *(void ***)event = gVF2PickForceOwn;"]
    assert "force = force && VF2PickForceAllowed(index);" in fire
    assert "static const int kVF2PickForceSlots = 17;" in text
    assert "gVF2PickForceTable[1 + 1] = (void *)&VF2PickForceCanFire;" in fire


def test_the_game_builds_its_event_list_before_it_is_read():
    """The game builds mEventList only on the first CIslandEvents::Get (live test 2026-12-03: a fresh session listed
    none of the game's events). The purchase, the fire and the Custom Events loader (the Content Filters) call Get
    first."""
    purchase = function(block(), 'extern "C" void __cdecl VF2PurchasePickEvent() {')
    assert purchase.index("VF2PickEventIslandEvents();") < purchase.index("VF2PickEventList[i]")
    fire = function(block(), "static bool VF2PickEventFire(void *scene, int index, bool force = false) {")
    assert "VF2PickEventCall(scene, index, false, force)" in fire     # the fire and the "can happen" test share it
    call = function(block(), "static bool VF2PickEventCall(void *scene, int index, bool test, bool force = false) {")
    assert call.index("VF2PickEventIslandEvents();") < call.index("VF2PickEventList[index]")
    loader = function(gen_text(), "static void VF2LoadCustomEventsDll() {")
    assert loader.index("VF2PickEventIslandEvents();") < loader.index("startup(&gVF2CustomEventsHost)")


def test_get_builds_the_list_only_on_its_first_call():
    CoffObject = _objects()
    obj = CoffObject(OBJ_DIR / "IslandEvents.obj")
    get = _code(obj, "?Get@CIslandEvents@@SAPAV1@XZ", 0x50)
    assert get[0x23] == 0xA1 and get[0x28:0x2C] == bytes.fromhex("85c0753a")    # if (!mInstance) ...
    assert get[0x2C:0x2E] == bytes.fromhex("6a08") and get[0x46] == 0xE8 and get[0x4B] == 0xA3   # new; ctor; store


def test_the_test_call_shows_nothing():
    """The picker marks each row with the game's own test (VF2PickEventCall with test: the private FireEvent(scene,
    email, true)). In the game's code that call asks only each event's CanFire (+04h) and e-mail flag (+14h) and
    returns before it draws a random number, builds the event's dialog, shows it or marks the event as fired."""
    CoffObject = _objects()
    obj = CoffObject(OBJ_DIR / "IslandEvents.obj")
    code = _code(obj, "?FireEvent@CIslandEvents@@AAE_NPAVldwScene@@_N1@Z", 0x10E)
    test = code.index(bytes.fromhex("807D1000 7404 B001 EB".replace(" ", "")))     # if (test) return true;
    assert test == 0x89
    scan = code[:test]
    assert scan.count(bytes.fromhex("FFD0")) == 2                                   # the two calls: CanFire, the flag
    assert bytes.fromhex("8B4004FFD0") in scan and bytes.fromhex("8B4014FFD0") in scan
    # everything with an effect comes after the test: GetRandom, the dialog, DoModal, mEventHasFired
    relocs = {}
    sym = obj.symbol("?FireEvent@CIslandEvents@@AAE_NPAVldwScene@@_N1@Z")
    sec = obj.sections[sym.section - 1]
    for k in range(sec.nreloc):
        va, idx, _typ = struct.unpack_from("<IIH", obj.buf, sec.reloc_ptr + 10 * k)
        if idx in obj.symbol_by_index:
            relocs[va - sym.value] = obj.symbol_by_index[idx].name
    effects = [at for at, name in relocs.items() if "GetRandom" in name or "CIslandEventDialog" in name
               or "DoModal" in name or "mEventHasFired" in name]
    assert len(effects) >= 4 and min(effects) > test


def test_the_money_comes_back_when_nothing_happens():
    purchase = function(block(), 'extern "C" void __cdecl VF2PurchasePickEvent() {')
    assert purchase.count("Money.Adjust((float)paid, false);") == 2
    assert "int paid = VF2ApplyPriceMultiplier(gVF2FreeGuaranteedCheats == 1 ? 0 : __VF2_PICK_EVENT_PRICE__);" in purchase
    # nothing shows while the store is open (the owner: "Popup events just appear once the cheat menu is closed"): the
    # pick (a stock one, or an added one: More Events, listed after the stock ones) is only kept, when it can happen now
    assert "} else if (!VF2PendingAddPick(scene, picked, stockEnd, paid, gVF2PickForced)) {" in purchase
    for word in ("VF2PickEventFire(", "VF2PickEventLog(", "MorePlay"):
        assert word not in purchase, word
    assert "VF2MoreEventsLabel(i - stockEnd, label, sizeof(label));" in purchase
    # nothing listed or Windows' calls missing: no dialog, the money back (the same path as Cancel)
    assert purchase.index("bool windows = VF2PickWinReady();") < purchase.index("if (!picked) {")
    assert purchase.rstrip().endswith("theGameState::Get()->SaveCurrentGame();\n}")
    # the area 1 spec: Cancel, Esc, the X or Cancel on the price shows no message; the refund says what was given back
    assert "__VF2_PICK_EVENT_NONE_STRING_ID__" in purchase[purchase.index("} else {"):]
    cancelled = purchase[purchase.index("if (gVF2PickHow) {"):purchase.index("} else {")]
    assert "VF2PickBox" not in cancelled and "VF2ReviveMessage" not in cancelled
    assert "VF2PickRefundMessage(paid);" in purchase
    # the purchase is logged when it is made ("Purchase made", "Override: on" when it was used)
    assert ('VF2PurchaseLog(kVF2PurchaseMade, "Pick an Event", title, kind, paid, paid, 0,\n'
            '                       gVF2PickForced ? "Override: on" : 0);') in purchase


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
                   "**Needs Patch game executable (always on).**", "On by default", "Family History",
                   # B213 (the reviewer on #680): the override, its marks, the price question and the record
                   "Override: allow events that are normally not possible", '" - not possible right now"',
                   '" (only with the override)"', "Cancel is the default", "truly impossible",
                   '"Do you want to buy Pick an Event (the event) for $2,000?"', "Purchase made record",
                   "Override: on", "a free pick says nothing was charged"):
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
struct CMoney { double balance; float total; void Adjust(float v, bool) { total += v; } };
CMoney Money = { 0, 0 };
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
// stand-in events: vtable +04h CanFire, +08h GetTitle, +14h the e-mail flag; t1 at +04h as the game's (`target`), the
// whole table 17 entries with the word before it, as every one of the game's 96 (the override copies them)
struct Ev { void **vt; void *target; void *t2; int award; int title; bool email; bool can; int fired; int asked; };
static bool __fastcall CanFire(Ev *e, void *) { ++e->asked; return e->can; }
static int __fastcall Title(Ev *e, void *) { return e->title; }
static bool __fastcall Email(Ev *e, void *) { return e->email; }
static void *gVtFull[1 + 17] = { (void *)0x5151, 0, (void *)CanFire, (void *)Title, 0, 0, (void *)Email };
static void **gVt = gVtFull + 1;
// the game's private FireEvent's scan: entries 1..end-1 whose CanFire (through the object's table, as the game's)
// says yes and whose e-mail flag equals the argument
static bool Scan(void *, bool email, bool fire) {
    Ev *found = 0; int n = 0;
    for (int i = 1; i < 0x61; ++i) {
        Ev *e = (Ev *)VF2PickEventList[i];
        if (!e) continue;
        bool can = ((bool (__fastcall *)(Ev *, void *))e->vt[1])(e, 0);
        bool mail = ((bool (__fastcall *)(Ev *, void *))e->vt[5])(e, 0);
        if (can && mail == email) { found = e; ++n; }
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
static int gTests;
extern "C" bool __fastcall VF2PickEventFireAnySymbolImpl(void *t, void *, void *scene, bool email, bool test) {
    ++gTests;
    return test && scene == gStoreScene && Scan(t, email, false);
}
extern "C" void __cdecl VF2PickEventFireEventSymbol() {}
extern "C" void __cdecl VF2PickEventFireEmailEventSymbol() {}
// CVillagerManager::GetRandomVillager(selector, gender, count): a family member when the run has one
extern "C" { char VF2PickVillagerManager[16]; }
static void *gRandomVillager = (void *)0x7777;
static int gRandomSelector = -1;
extern "C" void *__fastcall VF2PickRandomVillagerImpl(void *manager, void *, int selector, int gender, int *count) {
    if (manager != VF2PickVillagerManager || gender != -1 || count) return 0;
    gRandomSelector = selector;
    return gRandomVillager;
}
// CIslandEvents::Get: the game builds mEventList on its first call only (a fresh session's list is empty until then)
static void (*gBuildList)() = 0;
extern "C" void *__cdecl VF2PickEventIslandEvents() {
    if (gBuildList) { void (*build)() = gBuildList; gBuildList = 0; build(); }
    return (void *)0x5678;
}
static int gLogged = -1;
static void __cdecl Picked(int cost) { gLogged = cost; }
// the Family History log's purchase records (B200History_Purchase): the last one, and how many
enum { kVF2PurchaseCancelled = 0, kVF2PurchaseRefused = 1, kVF2PurchaseRefunded = 2, kVF2PurchaseMade = 3 };
// (as Revive's block declares it, before this one)
static void VF2PurchaseLog(int what, const char *item, const char *event, int eventKind, int price, int givenBack,
                           const char *how, const char *detail = 0);
static int gBought, gBoughtWhat, gBoughtKind, gBoughtPrice, gBoughtBack;
static char gBoughtItem[80], gBoughtEvent[200], gBoughtHow[200], gBoughtDetail[80];
static void __cdecl Bought(int what, const char *item, const char *event, int kind, const char *detail, int price,
                           int back, const char *how) {
    ++gBought; gBoughtWhat = what; gBoughtKind = kind; gBoughtPrice = price; gBoughtBack = back;
    strncpy(gBoughtItem, item ? item : "", 79); gBoughtItem[79] = 0;
    strncpy(gBoughtEvent, event ? event : "", 199); gBoughtEvent[199] = 0;
    strncpy(gBoughtHow, how ? how : "", 199); gBoughtHow[199] = 0;
    strncpy(gBoughtDetail, detail ? detail : "", 79); gBoughtDetail[79] = 0;
}
static bool bought(int what, const char *item, const char *event, int kind, int price, int back, const char *how,
                   const char *detail = "") {
    return gBought == 1 && gBoughtWhat == what && !strcmp(gBoughtItem, item) && !strcmp(gBoughtEvent, event)
        && gBoughtKind == kind && gBoughtPrice == price && gBoughtBack == back && !strcmp(gBoughtHow, how)
        && !strcmp(gBoughtDetail, detail);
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
enum { kList = 0x1001, kNote = 0x1002, kBox = 0x1003, kPrompt = 0x1004, kOk = 0x1005, kCancelButton = 0x1006,
       kDlg = 0x2000 };
static int gDialogs, gEnded, gEndResult, gCursel, gRows, gData[2048], gExtent, gWidest, gChecked, gOkEnabled;
static wchar_t gRow[2048][300], gNote[8192];
static void *gOwner, *gInstance;
static void *gListProc;                           // the subclass the dialog sets on its list
static int gDefaultChars;                         // characters the list box's own procedure got
static const void *gTemplate;
// Windows message boxes (MessageBoxW): each one's words, title and type, and the answers the run gives, in order
static int gBoxes, gBoxType[16], gAnswers[16], gAnswerCount;
static wchar_t gBoxText[16][1024], gBoxTitle[16][100];
static void (*gOnBox)(int box) = 0;               // runs while box n is shown (the run changes the game meanwhile)
static int __stdcall FakeMessageBoxW(void *, const unsigned short *text, const unsigned short *caption, unsigned type) {
    int n = gBoxes++;
    if (n < 16) {
        wcsncpy(gBoxText[n], (const wchar_t *)text, 1023); gBoxText[n][1023] = 0;
        wcsncpy(gBoxTitle[n], (const wchar_t *)caption, 99); gBoxTitle[n][99] = 0;
        gBoxType[n] = (int)type;
    }
    if (gOnBox) gOnBox(n);
    return n < gAnswerCount ? gAnswers[n] : 1;    // IDOK unless the run says otherwise
}
static void answers(int a, int b = 0, int c = 0) { gAnswers[0] = a; gAnswers[1] = b; gAnswers[2] = c;
                                                   gAnswerCount = c ? 3 : b ? 2 : a ? 1 : 0; }
static int __stdcall FakeEndDialog(void *dlg, int result) {
    if (dlg != (void *)kDlg || gEnded) return 0;
    gEnded = 1; gEndResult = result; return 1;
}
static void *__stdcall FakeGetDlgItem(void *, int id) {
    switch (id) {
    case 3001: return (void *)kList;
    case 3002: return (void *)kNote;
    case 3003: return (void *)kBox;
    case 3004: return (void *)kPrompt;
    case 1: return (void *)kOk;
    case 2: return (void *)kCancelButton;
    }
    return 0;
}
static long __stdcall FakeSendMessageW(void *window, unsigned msg, unsigned wp, long lp) {
    if (window == (void *)kBox) {
        if (msg == 0x00F0) return gChecked;                                                        // BM_GETCHECK
        if (msg == 0x00F1) { gChecked = (int)wp; return 0; }                                       // BM_SETCHECK
        return 0;
    }
    if (window != (void *)kList) return 0;
    switch (msg) {
    case 0x0180: wcsncpy(gRow[gRows], (const wchar_t *)lp, 299); gData[gRows] = -1; return gRows++;   // LB_ADDSTRING
    case 0x0184: gRows = 0; gCursel = -1; return 0;                                                // LB_RESETCONTENT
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
static int __stdcall FakeEnableWindow(void *window, int enable) {
    if (window == (void *)kOk) gOkEnabled = enable;
    return 1;
}
// the dialog's own place, in pixels: 800 x 500 (client 784 x 461), each control at a place of its own
static int gMoved, gMovedId[16], gMovedRect[16][4];
static long ControlRect(void *w, int k) {
    long r[6][4] = { {16, 12, 480, 32}, {16, 36, 480, 388}, {496, 36, 784, 388}, {16, 396, 784, 420},
                     {424, 428, 616, 460}, {624, 428, 784, 460} };
    void *ids[6] = { (void *)kPrompt, (void *)kList, (void *)kNote, (void *)kBox, (void *)kOk, (void *)kCancelButton };
    for (int i = 0; i < 6; ++i) if (ids[i] == w) return r[i][k];
    return 0;
}
static int __stdcall FakeGetWindowRect(void *window, long *r) {
    if (window == (void *)kDlg) { r[0] = 100; r[1] = 50; r[2] = 900; r[3] = 550; return 1; }
    for (int k = 0; k < 4; ++k) r[k] = ControlRect(window, k) + (k % 2 ? 1000 : 2000);   // screen: moved far
    return 1;
}
static int __stdcall FakeGetClientRect(void *window, long *r) {
    if (window != (void *)kDlg) return 0;
    r[0] = 0; r[1] = 0; r[2] = 784; r[3] = 461; return 1;
}
static int __stdcall FakeMapWindowPoints(void *from, void *to, long *p, unsigned count) {
    if (from != 0 || to != (void *)kDlg || count != 2) return 0;
    p[0] -= 2000; p[1] -= 1000; p[2] -= 2000; p[3] -= 1000; return 1;
}
static int __stdcall FakeMoveWindow(void *window, int x, int y, int cx, int cy, int) {
    if (gMoved < 16) {
        int n = gMoved++;
        gMovedId[n] = (int)(long)window; gMovedRect[n][0] = x; gMovedRect[n][1] = y;
        gMovedRect[n][2] = x + cx; gMovedRect[n][3] = y + cy;
    }
    return 1;
}
// what the player does in the dialog
enum { DO_OK, DO_DOUBLE, DO_CANCEL, DO_CLOSE, DO_TYPE, DO_OVERRIDE, DO_OK_DISABLED };
static int gDo = DO_CANCEL, gDoRow, gDoChar, gDoSecondChar;
static int gOkAt[8], gOkAtCount;                  // OK's state after each step of DO_OVERRIDE
static wchar_t gRowAfter[2048][300];              // the list's lines after the override was ticked
static int gRowsAfter;
static wchar_t gNoteAfter[8192];
struct Item { unsigned long style; short x, y, cx, cy; unsigned short id, cls; wchar_t text[200]; };
static Item gItems[16];
static int gItemCount, gCx, gCy, gPoint;
static unsigned long gDialogStyle;
static wchar_t gTitle[200], gFace[40];
static const unsigned short *Words(const unsigned short *q, wchar_t *out, int cap) {
    int n = 0;
    while (*q) { if (n < cap - 1) out[n++] = *q; ++q; }
    out[n] = 0;
    return q + 1;
}
static void ReadTemplate(const void *t) {
    const unsigned short *q = (const unsigned short *)t;
    gDialogStyle = q[0] | ((unsigned long)q[1] << 16);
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
static long gMinTrack[2];
static int __stdcall FakeDialogBox(void *instance, const void *t, void *owner, Proc proc, long) {
    ++gDialogs; gInstance = instance; gOwner = owner; gTemplate = t; gEnded = 0; gEndResult = -1;
    gRows = 0; gCursel = -1; gExtent = 0; gWidest = 0; gListProc = 0; gNote[0] = 0; gDefaultChars = 0;
    gChecked = 0; gOkEnabled = -1; gOkAtCount = 0; gMoved = 0; gRowsAfter = 0;
    ReadTemplate(t);
    proc((void *)kDlg, 0x0110, 0, 0);             // WM_INITDIALOG
    long info[10] = { 0 };                        // MINMAXINFO: never smaller than it opens
    proc((void *)kDlg, 0x0024, 0, (long)info);
    gMinTrack[0] = info[6]; gMinTrack[1] = info[7];
    proc((void *)kDlg, 0x0005, 0, (961 << 16) | 984);          // WM_SIZE: 200 x 500 pixels bigger
    if (gDo == DO_TYPE) {
        typedef long (__stdcall *Keys)(void *, unsigned, unsigned, long);
        ((Keys)gListProc)((void *)kList, 0x0102, (unsigned)gDoChar, 0);
        if (gDoSecondChar) ((Keys)gListProc)((void *)kList, 0x0102, (unsigned)gDoSecondChar, 0);
        ((Keys)gListProc)((void *)kList, 0x0100, 0x28, 0);      // any other message: the list box's own
        proc((void *)kDlg, 0x0111, 1, 0);
    } else if (gDo == DO_OK || gDo == DO_DOUBLE || gDo == DO_OK_DISABLED) {
        gCursel = gDoRow;
        proc((void *)kDlg, 0x0111, 3001 | (1u << 16), 0);       // LBN_SELCHANGE
        proc((void *)kDlg, 0x0111, gDo == DO_DOUBLE ? (3001 | (2u << 16)) : 1, 0);
        if (gDo == DO_OK_DISABLED && !gEnded) proc((void *)kDlg, 0x0111, 2, 0);   // OK did nothing: Cancel
    } else if (gDo == DO_OVERRIDE) {
        // pick the row (OK off), tick the box (the warning: the run's answer), then OK
        gCursel = gDoRow;
        proc((void *)kDlg, 0x0111, 3001 | (1u << 16), 0);
        gOkAt[gOkAtCount++] = gOkEnabled;
        gChecked = 1;
        proc((void *)kDlg, 0x0111, 3003, 0);                    // BN_CLICKED
        gOkAt[gOkAtCount++] = gOkEnabled;
        for (int r = 0; r < gRows; ++r) wcscpy(gRowAfter[r], gRow[r]);
        gRowsAfter = gRows;
        wcscpy(gNoteAfter, gNote);
        proc((void *)kDlg, 0x0111, 1, 0);
        if (!gEnded) proc((void *)kDlg, 0x0111, 2, 0);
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
        { "MessageBoxW", (void *)FakeMessageBoxW }, { "EnableWindow", (void *)FakeEnableWindow },
        { "GetWindowRect", (void *)FakeGetWindowRect }, { "GetClientRect", (void *)FakeGetClientRect },
        { "MoveWindow", (void *)FakeMoveWindow }, { "MapWindowPoints", (void *)FakeMapWindowPoints },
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
// events at 1, 4, 7, 10, 13, 16, 19 and 22: the table's rows 19 (The Tax Audit Gift: only a kind of family member,
// never forced) and 22 (The Spam: Car Insurance: forced when it says no) are the two that can't happen now
static void reset(int what, int row) {
    const int titles[8] = { 10, 11, 12, 10, 13, 14, 15, 16 };
    for (int k = 0; k < 8; ++k) {
        events[k].vt = gVt; events[k].title = titles[k]; events[k].email = (k == 4); events[k].can = true;
        events[k].fired = 0; events[k].asked = 0; events[k].target = 0; events[k].t2 = 0;
    }
    fill();
    events[6].can = false;                       // an event that can't happen now, not even with the override
    events[7].can = false;                       // one the override may force
    gDo = what; gDoRow = row; gDoChar = 0; gDoSecondChar = 0;
    gDialogs = 0; gMessages = 0; gLogged = -1; Money.total = 0; gKept = 0; gKeptPaid = -1; gKeptForce = false;
    gLast[0] = 0; gBought = 0; gBoxes = 0; gOnBox = 0; answers(0); gTests = 0; gRandomSelector = -1;
}
// the store is closed: the kept pick plays over the main scene and is logged (VF2PendingPlay's stock path)
static void close_store() {
    if (gKept > 0 && gKept < 0x61 && VF2PickEventFire(gMainScene, gKept, gKeptForce)) VF2PickEventLog(gKeptPaid);
    gKept = 0;
}
static int same_list() {
    for (int i = 0; i < 0x80; ++i) {
        void *want = (i >= 1 && (i - 1) % 3 == 0 && (i - 1) / 3 < 8) ? (void *)&events[(i - 1) / 3] : 0;
        if (VF2PickEventList[i] != want) return 0;
    }
    for (int k = 0; k < 8; ++k) if (events[k].vt != gVt) return 0;     // every event's own table, always
    return 1;
}
static int box_is(int n, const wchar_t *text, int type) {
    return n < gBoxes && !wcscmp(gBoxText[n], text) && !wcscmp(gBoxTitle[n], L"Pick an Event") && gBoxType[n] == type;
}
static bool layout_ok() {
    if (gItemCount != 6 || gCx != 400 || gCy != 236 || gPoint != 9 || wcscmp(gFace, L"Segoe UI")) return false;
    if (!(gDialogStyle & 0x00040000) || (gDialogStyle & 0x80)) return false;                 // WS_THICKFRAME, resizable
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
    return gItems[0].cls == 0x82 && gItems[0].id == 3004 && gItems[1].cls == 0x83 && gItems[1].id == 3001
        && gItems[2].cls == 0x81 && gItems[2].id == 3002
        && gItems[3].cls == 0x80 && gItems[3].id == 3003 && (gItems[3].style & 0xF) == 3                // BS_AUTOCHECKBOX
        && gItems[4].cls == 0x80 && gItems[4].id == 1 && (gItems[4].style & 0xF) == 1
        && gItems[5].cls == 0x80 && gItems[5].id == 2 && (gItems[5].style & 0xF) == 0
        && (gItems[1].style & 0x00300000) == 0x00300000 && (gItems[2].style & 0x0800)          // both scroll bars; read-only
        && !wcscmp(gTitle, L"Pick an Event") && !wcscmp(gItems[0].text, L"Choose the event that will happen next:")
        && !wcscmp(gItems[3].text, L"Override: allow events that are normally not possible")
        && !wcscmp(gItems[4].text, L"Pick This Event") && !wcscmp(gItems[5].text, L"Cancel");
}
static int moved(int id, int l, int t, int r, int b) {
    for (int n = 0; n < gMoved; ++n)
        if (gMovedId[n] == id) return gMovedRect[n][0] == l && gMovedRect[n][1] == t && gMovedRect[n][2] == r
            && gMovedRect[n][3] == b;
    return 0;
}
static void spoil(int) { events[2].can = false; }     // while the price question is up, the event stops being possible
int main() {
    int failures = 0;
#define CHECK(x) do { if (!(x)) { printf("FAIL %s\n", #x); ++failures; } else printf("ok %s\n", #x); } while (0)
    gStrings[10] = "The Earthquake"; gStrings[11] = "The Bake Sale"; gStrings[12] = "The Kite Contest";
    gStrings[13] = "Subject: Tax Audit"; gStrings[14] = "The Craft Fair"; gStrings[15] = "The RSVP";
    gStrings[16] = "The NCA";
    // the generator's own English for every row the purchase reads
    for (int i = 0; i < kStringCount; ++i) gStrings[kStrings[i].id] = kStrings[i].text;
    gStrings[__PN__] = "POPUP NOTE"; gStrings[__EN__] = "EMAIL NOTE"; gStrings[__RN__] = "REFUND NOTE";
    gVF2PickEvent = 1;                            // the row is on
    // the third event (pop-up), picked with OK on the third row, then OK on the price question: kept while the store
    // is open, "on its way", and the purchase is logged; played once the store is closed
    reset(DO_OK, 2);
    Money.total = -2000;                          // the store took the price
    VF2PurchasePickEvent();
    CHECK(gDialogs == 1 && layout_ok());
    CHECK(gOwner == (void *)0x6000 && gInstance == (void *)0x400000);   // modal over the game's own window
    CHECK(gRows == 8 && gData[0] == 0 && gData[7] == 7 && gExtent == gWidest + 8 && gWidest > 0);
    CHECK(!wcscmp(gRow[0], L"Popup Event: The Earthquake") && !wcscmp(gRow[3], L"Popup Event: The Earthquake (2)"));
    CHECK(!wcscmp(gRow[4], L"Email Event: Subject: Tax Audit"));
    CHECK(!wcscmp(gRow[6], L"Popup Event: The RSVP - not possible right now"));
    CHECK(!wcscmp(gRow[7], L"Popup Event: The NCA - not possible right now"));
    CHECK(!wcscmp(gNote, L"Popup Event: The Kite Contest\r\n\r\nPOPUP NOTE\r\n\r\nREFUND NOTE"));
    CHECK(gOkEnabled == 1 && gMinTrack[0] == 800 && gMinTrack[1] == 500);   // never smaller than it opened
    // grown by 200 x 500 pixels: the list and the notes share the width as they did, the box and buttons stay below
    CHECK(moved(kList, 16, 36, 603, 888) && moved(kNote, 619, 36, 984, 888) && moved(kBox, 16, 896, 984, 920));
    CHECK(moved(kOk, 624, 928, 816, 960) && moved(kCancelButton, 824, 928, 984, 960) && moved(kPrompt, 16, 12, 603, 32));
    CHECK(gBoxes == 2);
    CHECK(box_is(0, L"Do you want to buy Pick an Event (The Kite Contest) for $2,000?\r\n\r\nPress OK to confirm, or "
                    L"Cancel.", 0x21));
    CHECK(box_is(1, L"The Kite Contest is on its way.", 0x40));
    CHECK(events[2].fired == 0 && gKept == 7 && gKeptPaid == 2000 && !gKeptForce && gLogged == -1);   // nothing in the store
    CHECK(bought(kVF2PurchaseMade, "Pick an Event", "The Kite Contest", 0, 2000, 2000, ""));
    CHECK(same_list());
    CHECK(Money.total == -2000 && gMessages == 0);
    CHECK(theGameState::Get()->saves == 1);
    close_store();
    CHECK(events[2].fired == 1 && events[0].fired == 0 && events[1].fired == 0 && gLogged == 2000);
    CHECK(gBought == 1);                          // the delivery adds only the event's own record
    CHECK(same_list());
    // listing asks each event only the game's own test: nothing fires, nothing is charged or saved, the list is the
    // same (the private FireEvent with test runs only CanFire and the e-mail flag: test_the_test_call_shows_nothing)
    reset(DO_CANCEL, 0);
    Money.total = -2000;
    int saves = theGameState::Get()->saves;
    VF2PurchasePickEvent();
    CHECK(gTests >= 8 && events[0].asked > 0 && events[7].asked > 0);
    int fired = 0;
    for (int k = 0; k < 8; ++k) fired += events[k].fired;
    CHECK(fired == 0 && same_list() && Money.total == 0 && theGameState::Get()->saves == saves + 1);
    // Cancel (or Esc): nothing picked, the money back, nothing kept, no message (the area 1 spec), logged
    CHECK(gDialogs == 1 && gKept == 0 && gMessages == 0 && gBoxes == 0);
    CHECK(bought(kVF2PurchaseCancelled, "Pick an Event", "", -1, 2000, 2000,
                 "The player pressed Cancel (or Esc) in the list of events."));
    // the window's X: the same
    reset(DO_CLOSE, 0);
    Money.total = -2000;
    VF2PurchasePickEvent();
    CHECK(gKept == 0 && Money.total == 0 && gMessages == 0 && gBoxes == 0);
    CHECK(bought(kVF2PurchaseCancelled, "Pick an Event", "", -1, 2000, 2000,
                 "The player closed the list of events with the window's X."));
    // Cancel on the price question: nothing kept, the money back, no message, logged with the event
    reset(DO_OK, 2);
    answers(2);
    Money.total = -2000;
    VF2PurchasePickEvent();
    CHECK(gKept == 0 && Money.total == 0 && gMessages == 0 && gBoxes == 1 && events[2].fired == 0);
    CHECK(bought(kVF2PurchaseCancelled, "Pick an Event", "The Kite Contest", 0, 2000, 2000,
                 "The player pressed Cancel on the price question."));
    // an Email Event, by a double click: kept too (it waits for the computer); its note is the e-mail's
    reset(DO_DOUBLE, 4);
    VF2PurchasePickEvent();
    CHECK(events[4].fired == 0 && gKept == 13 && !wcscmp(gNote, L"Email Event: Subject: Tax Audit\r\n\r\nEMAIL NOTE"
                                                              L"\r\n\r\nREFUND NOTE"));
    CHECK(bought(kVF2PurchaseMade, "Pick an Event", "Subject: Tax Audit", 1, 2000, 2000, ""));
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
    // an event that can't happen now: marked, its reason beside it, OK off (OK does nothing), so only Cancel is left
    reset(DO_OK_DISABLED, 6);
    Money.total = -2000;
    VF2PurchasePickEvent();
    CHECK(gOkEnabled == 0 && events[6].fired == 0 && gKept == 0 && Money.total == 0 && gBoxes == 0);
    CHECK(!wcscmp(gNote, L"Popup Event: The RSVP\r\n\r\nNot possible right now: it needs a family member 14 or older "
                         L"who has a job, lives at home and is not pregnant.\r\n\r\nPOPUP NOTE\r\n\r\nREFUND NOTE"));
    CHECK(bought(kVF2PurchaseCancelled, "Pick an Event", "", -1, 2000, 2000,
                 "The player pressed Cancel (or Esc) in the list of events."));
    // an event that could happen when it was picked but not when it is kept: the money back, the refund's own words
    reset(DO_OK, 2);
    gOnBox = spoil;
    Money.total = -2000;
    VF2PurchasePickEvent();
    CHECK(events[2].fired == 0 && gKept == 0 && Money.total == 0 && gMessages == 0 && gLogged == -1 && gBoxes == 2);
    CHECK(box_is(1, L"That event can't happen right now, so nothing happened. Your $2,000 was given back.", 0x40));
    CHECK(bought(kVF2PurchaseRefunded, "Pick an Event", "The Kite Contest", 0, 2000, 2000, "It could not happen right now."));
    CHECK(same_list());
    // the override: ticking it shows the warning (OK / Cancel, Cancel the default); Cancel unticks it, OK stays off
    reset(DO_OVERRIDE, 7);
    answers(2);
    Money.total = -2000;
    VF2PurchasePickEvent();
    CHECK(gBoxes == 1 && box_is(0, L"With the override ticked you can pick events the game would not run right now. "
        L"Such an event happens anyway, with the family members your family has: it may not make story sense, and its "
        L"effects happen as the event says.\r\n\r\nEvents that are truly impossible (no family member the event's own "
        L"code needs, or no room left in the game's records) stay closed.\r\n\r\nPress OK to turn the override on, or "
        L"Cancel.", 0x131));
    CHECK(gChecked == 0 && gOkAt[0] == 0 && gOkAt[1] == 0 && gKept == 0 && Money.total == 0);
    CHECK(!wcscmp(gRowAfter[7], L"Popup Event: The NCA - not possible right now"));
    // ... OK turns it on: the row the table allows is marked "(only with the override)" and OK is on for it; one
    // that is not even possible with it keeps its mark and says why
    reset(DO_OVERRIDE, 7);
    answers(1, 1, 1);
    Money.total = -2000;
    VF2PurchasePickEvent();
    CHECK(gChecked == 1 && gOkAt[0] == 0 && gOkAt[1] == 1 && gRowsAfter == 8);
    CHECK(!wcscmp(gRowAfter[7], L"Popup Event: The NCA (only with the override)"));
    CHECK(!wcscmp(gRowAfter[6], L"Popup Event: The RSVP - not possible right now"));
    CHECK(!wcscmp(gNoteAfter, L"Popup Event: The NCA\r\n\r\nNormally not possible right now (it needs a family without "
        L"the Anti-Spam Software). With the override it happens anyway, with the family members the family has: it may "
        L"not make story sense, and its effects happen.\r\n\r\nPOPUP NOTE\r\n\r\nREFUND NOTE"));
    CHECK(gBoxes == 3 && box_is(1, L"Do you want to buy Pick an Event (The NCA) for $2,000?\r\n\r\nPress OK to confirm, "
                                   L"or Cancel.", 0x21) && box_is(2, L"The NCA is on its way.", 0x40));
    CHECK(gKept == 22 && gKeptForce && events[7].fired == 0 && same_list());
    CHECK(bought(kVF2PurchaseMade, "Pick an Event", "The NCA", 0, 2000, 2000, "", "Override: on"));
    close_store();                                // played forced: its own CanFire still says no
    CHECK(events[7].fired == 1 && events[7].can == false && same_list() && gLogged == 2000);
    // the box is unticked every time the dialog opens: the same row is marked again and OK is off for it
    reset(DO_OK_DISABLED, 7);
    VF2PurchasePickEvent();
    CHECK(gChecked == 0 && gOkEnabled == 0 && gKept == 0 && !wcscmp(gRow[7], L"Popup Event: The NCA - not possible right now"));
    // with the override on, an event it can't force stays closed, its reason the table's
    reset(DO_OVERRIDE, 6);
    answers(1);
    VF2PurchasePickEvent();
    CHECK(gOkAt[1] == 0 && gKept == 0 && events[6].fired == 0);
    CHECK(!wcscmp(gNoteAfter, L"Popup Event: The RSVP\r\n\r\nNot possible even with the override: it needs a family "
        L"member 14 or older who has a job, lives at home and is not pregnant.\r\n\r\nPOPUP NOTE\r\n\r\nREFUND NOTE"));
    // asked to force it anyway (as a stale Pending Events.dat line could), the call still says no and fires nothing
    CHECK(!VF2PickEventCall(gStoreScene, 19, true, true) && !VF2PickEventCall(gStoreScene, 19, false, true));
    CHECK(events[6].fired == 0 && same_list());
    // a forced event whose CanFire picks no one: its row's selector fills the family member it needs, as its own would
    reset(DO_OVERRIDE, 0);
    events[0].can = false;                       // row 1, The Secret Admirer: one family member 14+ with a job
    answers(1, 1, 1);
    VF2PurchasePickEvent();
    CHECK(gKept == 1 && gKeptForce && gRandomSelector == 2);            // the test filled the family member it needs
    gRandomSelector = -1;
    close_store();
    CHECK(events[0].fired == 1 && events[0].target == gRandomVillager && gRandomSelector == 2 && same_list());
    // ... and with no such family member at all it does not happen, forced or not: the money back when it is due
    reset(DO_OVERRIDE, 0);
    events[0].can = false;
    gRandomVillager = 0;
    answers(1, 1, 1);
    Money.total = -2000;
    VF2PurchasePickEvent();
    CHECK(gKept == 0 && Money.total == 0 && events[0].fired == 0 && gOkAt[1] == 0);
    gRandomVillager = (void *)0x7777;
    // a fresh session: the list is empty until the game's own Get builds it; every event is still listed
    reset(DO_CANCEL, 0);
    memset(VF2PickEventList, 0, sizeof VF2PickEventList);
    gBuildList = fill;
    Money.total = -2000;
    VF2PurchasePickEvent();
    CHECK(gBuildList == 0 && gRows == 8 && same_list() && Money.total == 0);
    // ... and a pick in a fresh session fires that event
    reset(DO_OK, 1);
    memset(VF2PickEventList, 0, sizeof VF2PickEventList);
    gBuildList = fill;
    VF2PurchasePickEvent();
    CHECK(gBuildList == 0 && events[1].fired == 0 && gKept == 4 && same_list());   // kept while the store is open
    close_store();
    CHECK(events[1].fired == 1 && same_list());
    // More Events' added events come after the game's own; their kind from their line; one that can't happen now is
    // marked (its words the story's), and the override asks More Events' own override answer
    reset(DO_OK_DISABLED, 9);
    gAdded = 2;
    VF2PurchasePickEvent();
    CHECK(gRows == 10 && !wcscmp(gRow[8], L"Popup Event: The Sea Shell")
          && !wcscmp(gRow[9], L"Email Event: The Letter - not possible right now"));
    CHECK(gKept == 0 && gOkEnabled == 0);
    reset(DO_OVERRIDE, 9);
    answers(1, 1, 1);
    VF2PurchasePickEvent();
    CHECK(!wcscmp(gRowAfter[9], L"Email Event: The Letter (only with the override)") && gKept == 0x61 + 1 && gKeptForce);
    CHECK(!wcscmp(gNoteAfter, L"Email Event: The Letter\r\n\r\nNormally not possible right now (it needs the family to "
        L"be as the event's story describes). With the override it happens anyway, with the family members the family "
        L"has: it may not make story sense, and its effects happen.\r\n\r\nEMAIL NOTE\r\n\r\nREFUND NOTE"));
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
    // Windows' dialog calls not there: no dialog, nothing picked, the money back, the game's own message box says so
    reset(DO_OK, 2);
    gNoUser32 = true;
    gVF2PickWinReady = false;
    Money.total = -2000;
    VF2PurchasePickEvent();
    CHECK(gDialogs == 0 && gKept == 0 && Money.total == 0 && gMessages == 1 && gBoxes == 0);
    CHECK(!strcmp(gLast, "The list of events could not be shown, so nothing happened. Your $2,000 was given back."));
    CHECK(bought(kVF2PurchaseRefunded, "Pick an Event", "", -1, 2000, 2000, "The list of events could not be shown."));
    gNoUser32 = false;
    // nothing to list: no dialog; Windows' box says so
    reset(DO_OK, 0);
    memset(VF2PickEventList, 0, sizeof VF2PickEventList);
    Money.total = -2000;
    VF2PurchasePickEvent();
    CHECK(gDialogs == 0 && Money.total == 0 && gBoxes == 1 && gMessages == 0);
    CHECK(box_is(0, L"The list of events could not be shown, so nothing happened. Your $2,000 was given back.", 0x40));
    // free: nothing to give back; the price question says $0
    gVF2FreeGuaranteedCheats = 1;
    reset(DO_CANCEL, 0);
    VF2PurchasePickEvent();
    CHECK(Money.total == 0);
    CHECK(bought(kVF2PurchaseCancelled, "Pick an Event", "", -1, 0, 0,
                 "The player pressed Cancel (or Esc) in the list of events."));
    reset(DO_OK, 2);
    VF2PurchasePickEvent();
    CHECK(box_is(0, L"Do you want to buy Pick an Event (The Kite Contest) for $0?\r\n\r\nPress OK to confirm, or Cancel.",
                 0x21));
    CHECK(bought(kVF2PurchaseMade, "Pick an Event", "The Kite Contest", 0, 0, 0, ""));
    close_store();
    // ... a free pick that can't happen when it is kept: nothing was paid, so never "Your $0 was given back" (the
    // reviewer on #680, as Virtual Families 1)
    reset(DO_OK, 2);
    gOnBox = spoil;
    VF2PurchasePickEvent();
    CHECK(events[2].fired == 0 && gKept == 0 && Money.total == 0 && gBoxes == 2);
    CHECK(box_is(1, L"That event can't happen right now, so nothing happened. No money has been deducted.", 0x40));
    CHECK(bought(kVF2PurchaseRefunded, "Pick an Event", "The Kite Contest", 0, 0, 0, "It could not happen right now."));
    CHECK(same_list());
    // ... and a free pick with nothing to list says the same
    reset(DO_OK, 0);
    memset(VF2PickEventList, 0, sizeof VF2PickEventList);
    VF2PurchasePickEvent();
    CHECK(gDialogs == 0 && Money.total == 0 && gBoxes == 1);
    CHECK(box_is(0, L"That event can't happen right now, so nothing happened. No money has been deducted.", 0x40));
    gVF2FreeGuaranteedCheats = 0;
    // the store's own refusal of the row: the spec's words in the game's purchase dialog, logged as Purchase refused;
    // every other row keeps the game's words and logs nothing
    {
        static char store[0x200];
        *(int *)(store + 0x160) = __PICK_ITEM__;
        gStrings[0x6C2] = "You don't have enough money.";
        Money.balance = 1234.9;
        reset(DO_CANCEL, 0);
        const char *text = VF2StoreNoMoneyText(0, 0x6C2, store, 2000);
        CHECK(!strcmp(text, "This costs $2,000, and your family has $1,234."));
        CHECK(bought(kVF2PurchaseRefused, "Pick an Event", "", -1, 2000, 0, "The family had $1,234, not enough money."));
        gVF2PickEvent = 0;                        // the row is not on: the game's own words
        reset(DO_CANCEL, 0);
        CHECK(!strcmp(VF2StoreNoMoneyText(0, 0x6C2, store, 2000), "You don't have enough money.") && gBought == 0);
        gVF2PickEvent = 1;
        *(int *)(store + 0x160) = __PICK_ITEM__ + 1;
        CHECK(!strcmp(VF2StoreNoMoneyText(0, 0x6C2, store, 2000), "You don't have enough money.") && gBought == 0);
    }
    printf("== %d failure(s) ==\n", failures);
    return failures;
}
'''


def _c_string(text: str) -> str:
    """A C string literal of `text` (Windows-1252 bytes; every byte past ASCII as a 3-digit octal escape)."""
    out = []
    for b in text.encode("cp1252"):
        ch = chr(b)
        if ch in '\\"':
            out.append("\\" + ch)
        elif 32 <= b < 127:
            out.append(ch)
        else:
            out.append(f"\\{b:03o}")
    return '"' + "".join(out) + '"'


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    if not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to Visual Studio's vcvars32.bat")
    import patch_mobile_furniture_pack as G
    out = tmp_path_factory.mktemp("pick_event")
    text = block()
    # the generated block, with the game's symbols given to the stand-ins
    text = text.replace('#pragma comment(linker, "/alternatename:', "// (alternatename) ")
    text = text.replace("extern \"C\" void *VF2PickEventList[];", "")
    # More Events' DLL calls: two added events when the run asks for them (tests/test_b200_more_events.py plays them);
    # the first can happen now, the second only with the override (More Events' own answers)
    text = text.replace("static int VF2MoreEventsCount();",
                        "static int gAdded;\nstatic int VF2MoreEventsCount() { return gAdded; }")
    text = text.replace("static int VF2MoreEventsLabel(int n, char *out, int cap);",
                        "static int VF2MoreEventsLabel(int n, char *out, int cap) {\n"
                        "    strncpy(out, n == 0 ? \"Popup Event: The Sea Shell\" : \"Email Event: The Letter\", cap - 1);\n"
                        "    out[cap - 1] = 0; return (int)strlen(out);\n}")
    more = "static int VF2MoreEventsCall(const char *name, int value, int missing);"
    assert more in text
    text = text.replace(more, "static int VF2MoreEventsCall(const char *name, int value, int missing) {\n"
                              "    if (!strcmp(name, \"B200CustomEvents_MoreIndex\")) return value;\n"
                              "    if (!strcmp(name, \"B200CustomEvents_MoreCan\")) return value == 0;\n"
                              "    if (!strcmp(name, \"B200CustomEvents_MoreCanOverride\")) return 1;\n"
                              "    return missing;\n}")
    # the kept pick (VF2PendingAddPick is with the Custom Events loader): a stand-in that keeps a stock pick that can
    # happen now (forced with the override, as the real one asks), as the real one does before writing Pending Events.dat
    keep = "static bool VF2PendingAddPick(void *scene, int picked, int stockEnd, int paid, bool force);"
    assert keep in text
    text = text.replace(keep, "static int gKept, gKeptPaid;\nstatic bool gKeptForce;\n"
                              "static bool VF2PendingAddPick(void *scene, int picked, int stockEnd, int paid, bool force) {\n"
                              "    if (picked >= stockEnd) { gKept = picked; gKeptPaid = paid; gKeptForce = force; return true; }\n"
                              "    if (!VF2PickEventCall(scene, picked, true, force)) return false;\n"
                              "    gKept = picked; gKeptPaid = paid; gKeptForce = force; return true;\n}")
    text = text.replace("extern \"C\" void *__cdecl VF2PickEventIslandEvents();", "")
    text = text.replace("extern \"C\" void __cdecl VF2PickEventFireEventSymbol();", "")
    text = text.replace("extern \"C\" void __cdecl VF2PickEventFireEmailEventSymbol();", "")
    text = text.replace("extern \"C\" void __cdecl VF2PickEventFireAnySymbol();", "")
    text = text.replace("(void *)&VF2PickEventFireAnySymbol", "(void *)&VF2PickEventFireAnySymbolImpl")
    text = text.replace("extern \"C\" __declspec(dllimport) void *__stdcall GetModuleHandleW(const unsigned short *name);", "")
    text = text.replace("(void *)&VF2PickEventFireEmailEventSymbol", "(void *)&VF2PickEventFireEmailEventSymbolImpl")
    text = text.replace("(void *)&VF2PickEventFireEventSymbol", "(void *)&VF2PickEventFireEventSymbolImpl")
    assert "(void *)&VF2PickRandomVillagerSymbol" in text
    text = text.replace("(void *)&VF2PickRandomVillagerSymbol", "(void *)&VF2PickRandomVillagerImpl")
    text = text.replace('#pragma section(".vf2pkev", read, write)', "")
    text = text.replace('extern "C" __declspec(allocate(".vf2pkev"))', 'extern "C"')
    # the generator's own placeholders, as it fills them (the real force table and sentence order)
    rows = dict(G.PATCH_TEXT_ROWS)
    fills = {"__VF2_PICK_EVENT_LIST_END__": "0x61", "__VF2_PICK_EVENT_PRICE__": "2000",
             "__VF2_PICK_EVENT_ITEM_ID__": hex(G.PICK_EVENT_ITEM_ID),
             "__VF2_PICK_FORCE_ROWS__": G.pick_force_rows_cpp(),
             "__VF2_PICK_NEEDS_OWN_CODE__": str(G.PICK_NEEDS_KEYS.index("eString_PickNeedsOwnCode")),
             "__VF2_PICK_NEEDS_STORY__": str(G.PICK_NEEDS_KEYS.index("eString_PickNeedsStory")),
             "__VF2_PICK_NEEDS_FIRST_STRING_ID__": hex(G.patch_text_string_id(G.PICK_NEEDS_KEYS[0]))}
    gen = gen_text()
    for placeholder, key in re.findall(r'\("(__VF2_PICK_[A-Z0-9_]+_STRING_ID__)", "(eString_[A-Za-z0-9_]+)"\)', gen):
        fills.setdefault(placeholder, hex(G.patch_text_string_id(key)))
    for key, value in fills.items():
        text = text.replace(key, value)
    assert not re.findall(r"__VF2_[A-Z0-9_]+__", text), sorted(set(re.findall(r"__VF2_[A-Z0-9_]+__", text)))
    table = ",\n".join(f"    {{ {G.patch_text_string_id(k)}, {_c_string(v)} }}" for k, v in G.PATCH_TEXT_ROWS)
    strings = ("struct HarnessString { int id; const char *text; };\n"
               f"static const HarnessString kStrings[] = {{\n{table}\n}};\n"
               "static const int kStringCount = (int)(sizeof kStrings / sizeof kStrings[0]);\n")
    main = MAIN
    for k, key in (("PN", "eString_PickEventPopupNote"), ("EN", "eString_PickEventEmailNote"),
                   ("RN", "eString_PickEventRefundNote")):
        main = main.replace(f"__{k}__", hex(G.patch_text_string_id(key)))
    main = main.replace("__PICK_ITEM__", hex(G.PICK_EVENT_ITEM_ID))
    assert rows["eString_PickEventTitle"] == "Pick an Event"
    (out / "pick.cpp").write_text(HARNESS + text + strings + main, encoding="utf-8")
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
enum { kVF2PickIdList = 3001, kVF2PickIdNote = 3002, kVF2PickIdOverride = 3003, kVF2PickIdPrompt = 3004 };
@TEMPLATE@
static INT_PTR CALLBACK Quiet(HWND, UINT msg, WPARAM, LPARAM) { return msg == WM_INITDIALOG; }
// Every label fits its control, measured with the dialog's own font (DrawTextW, as the control draws it): one line for
// the heading, the Override box (its tick takes 20 pixels) and the buttons (a button keeps 4 pixels each side for its
// frame), the wrapped notes in their box.
static int Check(int point) {
    int failures = 0;
    static const wchar_t title[] = L"Pick an Event", prompt[] = L"Choose the event that will happen next:",
                         pick[] = L"Pick This Event", cancel[] = L"Cancel",
                         boxText[] = L"Override: allow events that are normally not possible";
    VF2PickBuildTemplate((const unsigned short *)title, (const unsigned short *)prompt,
                         (const unsigned short *)pick, (const unsigned short *)cancel, (const unsigned short *)boxText);
    unsigned short *t = gVF2PickTemplate;
    int at = 9 + 2 + (int)wcslen(title) + 1;
    t[at] = (unsigned short)point;                         // the display scale, as the font's size
    HWND dlg = CreateDialogIndirectParamW(GetModuleHandleW(0), (LPCDLGTEMPLATEW)t, 0, Quiet, 0);
    if (!dlg) { printf("FAIL no dialog at %d points\n", point); return 1; }
    static const wchar_t notes[] = L"Popup Event: The Earthquake (2)\r\n\r\nNot possible right now: it needs a family "
        L"member 14 or older who has a job, lives at home and is not pregnant.\r\n\r\nA Popup Event shows in the game's "
        L"own popup as soon as the store is closed.\r\n\r\nIf the event can't happen right now, nothing happens and "
        L"your money is given back. Cancel picks nothing and gives your money back.";
    SetDlgItemTextW(dlg, 3002, notes);
    int ids[5] = { 3004, 1, 2, 3002, 3003 };
    HWND children[5] = { GetDlgItem(dlg, 3004), GetDlgItem(dlg, 1), GetDlgItem(dlg, 2), GetDlgItem(dlg, 3002),
                         GetDlgItem(dlg, 3003) };
    for (int i = 0; i < 5; ++i) {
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
            int room = box.right - (ids[i] == 3004 ? 0 : ids[i] == 3003 ? 20 : 8);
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
    end = text.index("// The dialog over the listed events:")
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


def _event_classes(obj):
    """{index: class} from CIslandEvents' constructor: each `new` stores its class's table, then mEventList[index]."""
    sym = obj.symbol("??0CIslandEvents@@AAE@XZ")
    sec = obj.sections[sym.section - 1]
    relocs = []
    for k in range(sec.nreloc):
        va, idx, _typ = struct.unpack_from("<IIH", obj.buf, sec.reloc_ptr + 10 * k)
        relocs.append((va, obj.symbol_by_index[idx].name))
    out, cls = {}, None
    for va, name in sorted(relocs):
        if name.startswith("??_7"):
            cls = name[4:name.index("@@")]
        elif name.startswith("?mEventList@") and cls:
            out[struct.unpack_from("<I", obj.buf, sec.raw_ptr + va)[0] // 4] = cls
            cls = None
    return out


def _table(obj, cls):
    sym = obj.symbol(f"??_7{cls}@@6B@")
    sec = obj.sections[sym.section - 1]
    names = {}
    for k in range(sec.nreloc):
        va, idx, _typ = struct.unpack_from("<IIH", obj.buf, sec.reloc_ptr + 10 * k)
        names[va] = obj.symbol_by_index[idx].name
    return [names.get(sym.value + 4 * i, "") for i in range((sec.raw_size - sym.value) // 4)]


def _calls(obj, name):
    sym = obj.symbol(name)
    sec = obj.sections[sym.section - 1]
    out = []
    for k in range(sec.nreloc):
        va, idx, _typ = struct.unpack_from("<IIH", obj.buf, sec.reloc_ptr + 10 * k)
        out.append((va - sym.value, obj.symbol_by_index[idx].name))
    return sorted(out)


# What a forced event's own code may touch: the family's money (CMoney::Adjust, which never goes below $0), its own
# family members' moods, plans, careers and symptoms, the weather, weeds, the food store, sounds and random numbers.
# Nothing that adds or removes a person, an item or a record.
_FORCE_SAFE_CALLS = re.compile(
    r"\?(Adjust@CMoney|UpdateInterest@CMoney|GetRandom@ldwGameState|GetRandomVillager@CVillagerManager|"
    r"GetVillagerDoing@CVillagerManager|Population@CVillagerManager|GetNumChildren@CVillagerManager|"
    r"GetPatriarch@CVillagerManager|GetMatriarch@CVillagerManager|ForgetPlans@CVillagerPlans|PlanToGo@CVillagerPlans|"
    r"PlanToPlayAnim@CVillagerPlans|StartNewBehavior@CVillagerPlans|Play@CSound|SetCurrent@CWeather|SetNext@CWeather|"
    r"HaveUpgrade@CInventoryManager|IsInWorld@CFurnitureManager|AdjustHappinessTrend@CVillagerState|"
    r"SetSymptom@CVillagerState|AdvanceCareer@CVillagerSkills|Adjust@CFoodStore|Get@theGameState|"
    r"CareerType@CVillagerSkills)@|^\?(Money|VillagerManager|Weather|InventoryManager|FurnitureManager|FoodStore|"
    r"CollectableItem|Sound)@@3|^__real@|^\?\?_C@")


def test_the_needs_table_is_the_games_own_code():
    """The per-event table (the area 1 spec: "a per-event needs table, traced for each game"; PICK_FORCE_ROWS, the
    evidence in docs/PICK_AN_EVENT_OVERRIDE.md), against the B200 desktop objects: every one of the 96 events is the
    table's index; every event the override may force has the 17-entry table the stand-in copies; a forced event whose
    row fills its family member picks that kind the event's own way (its CanFire's GetRandomVillager selector); a
    forced choice event always has its family member (its GetTargetVillager would ask CanFire again without one); and
    a forced event's own code (CanFire, CalcAward, GetResultDescription, ImpactGame) only touches money (never below
    $0), moods, plans, careers, symptoms, weather, weeds, food and sounds."""
    import patch_mobile_furniture_pack as G
    CoffObject = _objects()
    obj = CoffObject(OBJ_DIR / "IslandEvents.obj")
    classes = _event_classes(obj)
    assert sorted(classes) == list(range(1, 0x61))
    assert set(G.PICK_FORCE_ROWS) <= set(classes)
    choice = {i for i, c in classes.items() if "ChoiceAB" in _table(obj, c)[4]}
    assert choice == set(range(64, 0x61)) and G.pick_force_rows_cpp().count("\n") == 0x60
    forced = {i for i, (_n, _r, flags) in G.PICK_FORCE_ROWS.items() if flags & G.PICK_FORCE_OK}
    # 60 The Photo Contest (the reviewer on #680): its CanFire only counts the family, its own code only the money
    assert forced == {1, 5, 12, 13, 17, 18, 20, 21, 22, 23, 28, 33, 34, 37, 41, 44, 52, 53, 60, 61, 80, 90, 91}
    photo = classes[60]
    assert [n for _va, n in _calls(obj, f"?CanFire@{photo}@@UAE_NXZ")] == [
        "?VillagerManager@@3VCVillagerManager@@A", "?Population@CVillagerManager@@QAE?BHXZ"]
    for i in sorted(forced):
        cls = classes[i]
        table = _table(obj, cls)
        assert len(table) == 17, (i, cls)
        flags = G.PICK_FORCE_ROWS[i][2]
        if i in choice:
            assert flags & G.PICK_FORCE_NEEDS_TARGET, (i, cls)
        selector = flags >> 4
        if selector:
            assert flags & G.PICK_FORCE_NEEDS_TARGET
            can = f"?CanFire@{cls}@@UAE_NXZ"
            at = next(va for va, name in _calls(obj, can) if name.startswith("?GetRandomVillager@"))
            sym = obj.symbol(can)
            code = bytes(obj.buf[obj.sections[sym.section - 1].raw_ptr + sym.value:][:at])
            assert bytes([0x6A, selector]) in code, (i, cls)
        for method in table:
            if f"@{cls}@@" not in method or method.startswith(("??_E", "?GetTitle", "?GetDescription", "?IsEmail")):
                continue
            for _va, name in _calls(obj, method):
                assert _FORCE_SAFE_CALLS.search(name), (i, method, name)
    # CMoney::Adjust never leaves the family below $0 (a forced fee with too little money takes what there is)
    money = CoffObject(OBJ_DIR / "Money.obj")
    adjust = _code(money, "?Adjust@CMoney@@QAEXM_N@Z", 0xC9)
    assert adjust.endswith(bytes.fromhex("660F2FC2 7604 F20F1106 5E 5D C20800".replace(" ", "")))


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
