"""Pick an Event for the B200 executable: the Special Upgrades row and its purchase (VF2PurchasePickEvent).

A port of the Virtual Families 1 Fun Patcher's Pick an Event (#108, native/vf1fun/events.inc), itself the Virtual
Villagers patcher's Pick Island Event. Layers (nothing here starts the game; there is no live test):

* always: the generator's constants, the row (gServicesList, its record, icon, price, listing), the purchase's code
  (the game's own two-button box with the picked button last, #546; every other mEventList entry emptied for one
  FireEvent / FireEmailEvent call and every entry put back on every path; no code or vtable write; the money back
  when nothing is picked or the event can't happen; the Family History record), the strings, the exporter row and the
  Family History DLL's export agree;
* with Visual Studio (VF2_VCVARS32): the purchase's own C++ (cut from the generator) is compiled against stand-ins
  of the game (/W4 /WX) and run: an event list of stand-in events and a stand-in FireEvent that runs the game's own
  scan rule; the pick fires only the picked event, the list is the same afterwards, a refused event refunds;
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


def test_the_box_puts_the_pick_last_and_the_dialog_has_its_virtual_destructor():
    text = block()
    # #546: theMessageBoxDlg(text, image, two, a, b): b is the green first button and answers 0
    assert "theMessageBoxDlg choice(text, 0, true, nextButton, pickButton);" in text
    # its DoModal (VF2TallBoxModal) with a "Pick This Event" too wide for its button wrapped in it (12-06)
    assert "if (VF2TallBoxModal(choice, scene) == 0) picked = i;" in text
    assert "for (int room = VF2TallBoxRoom(pickButton); room > 0; --room) VF2ReviveAppend(text, sizeof(text), \"\\n \");" in text
    gen = gen_text()
    ldw = gen[gen.index("class ldwDialog {"):]
    assert ldw[:ldw.index("};")].count("virtual ~ldwDialog();") == 1             # #543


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
    assert "total += added;" in purchase and "VF2MoreEventsLabel(i - stockEnd, label, sizeof(label));" in purchase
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
    for needle in ("$2,000", "Free and Guaranteed Cheats", "Pick This Event", "Next", "given back",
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
static int gBoxes, gPickAt, gMessages;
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
    if (!box->two) { ++gMessages; return 0; }
    ++gBoxes;
    return gBoxes == gPickAt ? 0 : -1;          // the green first button (b) answers 0
}
extern "C" void *VF2PickEventList[0x80];
void *VF2PickEventList[0x80];
// stand-in events: vtable +04h CanFire, +08h GetTitle, +14h the e-mail flag
struct Ev { void **vt; int title; bool email; bool can; int fired; };
static bool __fastcall CanFire(Ev *e, void *) { return e->can; }
static int __fastcall Title(Ev *e, void *) { return e->title; }
static bool __fastcall Email(Ev *e, void *) { return e->email; }
static void *gVt[6] = { 0, (void *)CanFire, (void *)Title, 0, 0, (void *)Email };
static int gEntriesSeen;
// the game's private FireEvent's scan: entries 1..end-1 that can fire and whose e-mail flag equals the argument
static bool Scan(void *, bool email, bool fire) {
    Ev *found = 0; int n = 0;
    for (int i = 1; i < 0x61; ++i) {
        Ev *e = (Ev *)VF2PickEventList[i];
        if (!e) continue;
        ++gEntriesSeen;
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
extern "C" void *__stdcall GetModuleHandleW_(const unsigned short *) { return (void *)1; }
static void __cdecl Picked(int cost) { gLogged = cost; }
extern "C" void *__stdcall GetProcAddress_(void *, const char *name) {
    return strcmp(name, "B200History_PickedEvent") == 0 ? (void *)Picked : 0;
}
#define GetModuleHandleW GetModuleHandleW_
#define GetProcAddress GetProcAddress_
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
static void reset(int pickAt) {
    const int titles[8] = { 10, 11, 12, 10, 13, 14, 15, 16 };
    for (int k = 0; k < 8; ++k) {
        events[k].vt = gVt; events[k].title = titles[k]; events[k].email = (k == 4); events[k].can = true;
        events[k].fired = 0;
    }
    fill();
    events[6].can = false;                       // an event that can't happen now
    gBoxes = 0; gPickAt = pickAt; gMessages = 0; gLogged = -1; Money.total = 0; gKept = 0; gKeptPaid = -1;
}
// the store is closed: the kept pick plays over the main scene and is logged (VF2PendingPlay's stock path)
static void close_store() {
    if (gKept && VF2PickEventFire(gMainScene, gKept)) VF2PickEventLog(gKeptPaid);
    gKept = 0;
}
static int same_list() {
    for (int i = 0; i < 0x80; ++i) {
        void *want = (i >= 1 && (i - 1) % 3 == 0 && (i - 1) / 3 < 8) ? (void *)&events[(i - 1) / 3] : 0;
        if (VF2PickEventList[i] != want) return 0;
    }
    return 1;
}
int main() {
    int failures = 0;
#define CHECK(x) do { if (!(x)) { printf("FAIL %s\n", #x); ++failures; } else printf("ok %s\n", #x); } while (0)
    gStrings[10] = "The Earthquake"; gStrings[11] = "The Bake Sale"; gStrings[12] = "The Kite Contest";
    gStrings[13] = "Subject: Tax Audit"; gStrings[14] = "The Craft Fair"; gStrings[15] = "The RSVP";
    gStrings[16] = "The NCA";
    gStrings[__Q__] = "Pick this event?"; gStrings[__B__] = "Pick This Event"; gStrings[__N__] = "Next";
    gStrings[__P__] = "Popup Event"; gStrings[__E__] = "Email Event"; gStrings[__X__] = "No event was picked.";
    gStrings[__C__] = "That event can't happen right now.";
    // the third event (pop-up), picked at the third box: kept while the store is open, played once it is closed
    reset(3);
    Money.total = -2000;                          // the store took the price
    VF2PurchasePickEvent();
    CHECK(events[2].fired == 0 && gKept == 7 && gKeptPaid == 2000 && gLogged == -1);   // nothing in the store
    CHECK(same_list());
    CHECK(Money.total == -2000 && gMessages == 0);
    CHECK(theGameState::Get()->saves == 1);
    close_store();
    CHECK(events[2].fired == 1 && events[0].fired == 0 && events[1].fired == 0 && gLogged == 2000);
    CHECK(same_list());
    // the box's text: the question, the label as the Family History names it, the place
    reset(4);
    Money.total = -2000;
    VF2PurchasePickEvent();
    CHECK(strstr(gLast, "Popup Event: The Earthquake (2)") != 0);   // the fourth event repeats the first's title
    CHECK(strstr(gLast, "(4 / 8)") != 0 && strncmp(gLast, "Pick this event?", 16) == 0);
    close_store();
    CHECK(events[3].fired == 1 && same_list());
    // a "Pick This Event" too wide for its button: the blank lines its taller button needs, under the message
    reset(4);
    gRoom = 2;
    VF2PurchasePickEvent();
    size_t n = strlen(gLast);
    CHECK(n > 11 && strcmp(gLast + n - 11, "(4 / 8)\n \n ") == 0);
    gRoom = 0;
    close_store();
    // an Email Event is kept too (it waits for the computer) and then fires through FireEmailEvent
    reset(5);
    VF2PurchasePickEvent();
    CHECK(events[4].fired == 0 && gKept == 13 && strstr(gLast, "Email Event: Subject: Tax Audit"));
    close_store();
    CHECK(events[4].fired == 1 && same_list());
    // an event that can't happen now: nothing is kept, the money comes back, the list is the same
    reset(7);
    Money.total = -2000;
    VF2PurchasePickEvent();
    CHECK(events[6].fired == 0 && gKept == 0 && Money.total == 0 && gMessages == 1 && gLogged == -1);
    CHECK(strcmp(gLast, "That event can't happen right now.") == 0 && same_list());
    // nothing picked: every event offered once, the money back
    reset(99);
    Money.total = -2000;
    VF2PurchasePickEvent();
    CHECK(gBoxes == 8 && Money.total == 0 && gMessages == 1 && strcmp(gLast, "No event was picked.") == 0);
    CHECK(same_list());
    // a fresh session: the list is empty until the game's own Get builds it; every event is still offered
    reset(99);
    memset(VF2PickEventList, 0, sizeof VF2PickEventList);
    gBuildList = fill;
    Money.total = -2000;
    VF2PurchasePickEvent();
    CHECK(gBuildList == 0 && gBoxes == 8 && same_list());
    CHECK(strstr(gLast, "No event was picked.") != 0 && Money.total == 0);
    // ... and a pick in a fresh session fires that event
    reset(2);
    memset(VF2PickEventList, 0, sizeof VF2PickEventList);
    gBuildList = fill;
    VF2PurchasePickEvent();
    CHECK(gBuildList == 0 && events[1].fired == 0 && gKept != 0 && same_list());   // kept while the store is open
    close_store();
    CHECK(events[1].fired == 1 && same_list());
    // free: nothing to give back
    gVF2FreeGuaranteedCheats = 1;
    reset(99);
    VF2PurchasePickEvent();
    CHECK(Money.total == 0);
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
    # More Events' DLL calls: no added events here (tests/test_b200_more_events.py plays them)
    text = text.replace("static int VF2MoreEventsCount();", "static int VF2MoreEventsCount() { return 0; }")
    text = text.replace("static int VF2MoreEventsLabel(int n, char *out, int cap);",
                        "static int VF2MoreEventsLabel(int, char *out, int) { *out = 0; return 0; }")
    # the kept pick (VF2PendingAddPick is with the Custom Events loader): a stand-in that keeps a stock pick that can
    # happen now, as the real one does before writing it to Pending Events.dat
    keep = "static bool VF2PendingAddPick(void *scene, int picked, int stockEnd, int paid);"
    assert keep in text
    text = text.replace(keep, "static int gKept, gKeptPaid;\n"
                              "static bool VF2PendingAddPick(void *scene, int picked, int stockEnd, int paid) {\n"
                              "    if (picked >= stockEnd || !VF2PickEventCall(scene, picked, true)) return false;\n"
                              "    gKept = picked; gKeptPaid = paid; return true;\n}")
    # the tall "Pick This Event" (its button made tall in the game's dialog: the in-game wrap is the generator's own
    # test, tests/test_vf2_tall_buttons.py): here only the blank lines it asks for and the DoModal it wraps
    room = "static int VF2TallBoxRoom(const char *label);"
    modal = "static int VF2TallBoxModal(theMessageBoxDlg &box, void *scene);"
    assert room in text and modal in text
    text = text.replace(room, "static int gRoom;\nstatic int VF2TallBoxRoom(const char *) { return gRoom; }")
    text = text.replace(modal, "static int VF2TallBoxModal(theMessageBoxDlg &box, void *scene) "
                               "{ return box.DoModal((ldwScene *)scene, false); }")
    text = text.replace("extern \"C\" void *__cdecl VF2PickEventIslandEvents();", "")
    text = text.replace("extern \"C\" void __cdecl VF2PickEventFireEventSymbol();", "")
    text = text.replace("extern \"C\" void __cdecl VF2PickEventFireEmailEventSymbol();", "")
    text = text.replace("extern \"C\" void __cdecl VF2PickEventFireAnySymbol();", "")
    text = text.replace("(void *)&VF2PickEventFireAnySymbol", "(void *)&VF2PickEventFireAnySymbolImpl")
    text = text.replace("extern \"C\" __declspec(dllimport) void *__stdcall GetModuleHandleW(const unsigned short *name);", "")
    text = text.replace("(void *)&VF2PickEventFireEmailEventSymbol", "(void *)&VF2PickEventFireEmailEventSymbolImpl")
    text = text.replace("(void *)&VF2PickEventFireEventSymbol", "(void *)&VF2PickEventFireEventSymbolImpl")
    ids = dict(Q=0x1001, B=0x1002, N=0x1003, P=0x1004, E=0x1005, X=0x1006, C=0x1007)
    for key, value in (("__VF2_PICK_EVENT_LIST_END__", "0x61"), ("__VF2_PICK_EVENT_PRICE__", "2000"),
                       ("__VF2_PICK_EVENT_QUESTION_STRING_ID__", hex(ids["Q"])),
                       ("__VF2_PICK_EVENT_BUTTON_STRING_ID__", hex(ids["B"])),
                       ("__VF2_REVIVE_NEXT_STRING_ID__", hex(ids["N"])),
                       ("__VF2_PICK_EVENT_POPUP_STRING_ID__", hex(ids["P"])),
                       ("__VF2_PICK_EVENT_EMAIL_STRING_ID__", hex(ids["E"])),
                       ("__VF2_PICK_EVENT_NONE_STRING_ID__", hex(ids["X"])),
                       ("__VF2_PICK_EVENT_CANNOT_STRING_ID__", hex(ids["C"]))):
        text = text.replace(key, value)
    assert not re.findall(r"__VF2_[A-Z0-9_]+__", text)
    main = MAIN
    for k, v in ids.items():
        main = main.replace(f"__{k}__", hex(v))
    (out / "pick.cpp").write_text(HARNESS + text + main, encoding="utf-8")
    run = subprocess.run(f'"{VCVARS}" >nul && cl /nologo /EHsc /W4 /WX /wd4100 /wd4505 /D_CRT_SECURE_NO_WARNINGS pick.cpp /Fe:pick.exe',
                         shell=True, cwd=out, capture_output=True, text=True)
    assert run.returncode == 0 and (out / "pick.exe").is_file(), run.stdout + run.stderr
    return out / "pick.exe"


def test_the_purchase_runs(harness):
    r = subprocess.run([str(harness)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "FAIL" not in r.stdout and "== 0 failure(s) ==" in r.stdout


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
