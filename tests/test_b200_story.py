"""Story / Cheat Upgrades for the B200 executable (a port of the Virtual Families 1 Fun Patcher's page, its #115 and the
translated reasons of #118, itself the Virtual Villagers patcher's Story / Cheat Upgrades window). Nothing here starts
the game; there is no live test.

* always: the generator's row (free, listed only while the DLL runs), its loader (only an executable with Cheat
  Upgrades built), its purchase (a Story button's row bought as the store buys it), the host struct the same in the
  executable and the DLL, the fields written (only the cheats' own), Virtual Families 1's risk words and question, the
  exporter's DLL staging behind Cheat Upgrades, the release scripts, the strings;
* with Visual Studio (VF2_VCVARS32): the DLL's own source built into a harness (/W4 /WX): StoryCheck over every range,
  refusal and risk with Virtual Families 2's numbers, StoryNumber, the page's layout; and the executable's own C++ (cut
  from the generator) compiled against stand-ins of the game and run: the values read and written through the game's
  setters and their clamps, the Story rows' prices, the purchase of a Story button's row, the DLL's path.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "work"))

VCVARS = os.environ.get("VF2_VCVARS32")
DLL_SOURCE = ROOT / "runtime" / "native" / "b200story" / "b200story.cpp"
DLL = DLL_SOURCE.read_text(encoding="utf-8")
GEN = ROOT / "work" / "patch_mobile_furniture_pack.py"

# Virtual Families 1's own words (native/vf1fun/story_page.inc): the owner's "do this at your own risk" advice and the
# risk question's title, OK / Cancel with Cancel the default.
VF1_ADVICE = "Recommended to make a backup of the save. May cause issues with gameplay. Continue at your own risk!"
VF1_RISK_TITLE = "Story / Cheat Upgrades: do at your own risk"


def gen_text() -> str:
    return GEN.read_text(encoding="utf-8")


def block() -> str:
    """The executable's Story / Cheat Upgrades C++, from its first comment to the next helper."""
    gen = gen_text()
    start = gen.index("// Story / Cheat Upgrades (see STORY_* in the generator; a port")
    return gen[start:gen.index("static void VF2ResetAntPuzzle()", start)]


def function(text: str, head: str) -> str:
    body = text[text.index(head):]
    return body[:body.index("\n}\n") + 3]


def joined(text: str) -> str:
    """The C++ text with its wide string pieces joined (L"a" L"b" -> "ab")."""
    return re.sub(r'"\s*\n?\s*L"', "", text)


# ===================================================================== the executable (the generator)
def test_the_constants_and_the_row():
    import patch_mobile_furniture_pack as G
    assert G.STORY_ITEM_ID == 0x15F and G.STORY_PRICE == 0 and G.STORY_DLL_NAME == "vf2story_b200.dll"
    assert G.STORY_ICON_ITEM in G.VISIBLE_SPECIAL_UPGRADE_ICON_FILES
    # a row of its own: no other row uses the id
    others = [G.REVIVE_ITEM_ID, G.PICK_EVENT_ITEM_ID, G.CUSTOM_EVENTS_ITEM_ID, *G.MOBILE_SPECIAL_UPGRADE_ITEM_IDS]
    assert G.STORY_ITEM_ID not in others + [item["item_id"] for item in G.CHEAT_UPGRADE_ITEMS]
    assert G.STORY_ITEM_ID <= G.INVENTORY_ITEMINFO_LAST_ITEM_ID
    ids = G.special_upgrades_added_ids()
    assert ids.index(G.STORY_ITEM_ID) == ids.index(G.CUSTOM_EVENTS_ITEM_ID) + 1
    gen = gen_text()
    for needle in ("if (itemId == {STORY_ITEM_ID:#x}) {{\n        VF2PurchaseStory();\n        return true;\n    }}",
                   "if (itemId == {STORY_ITEM_ID:#x}) return !VF2StoryRowAvailable();",
                   'f"\\n    case 0x{STORY_ITEM_ID:X}: return "',
                   'f"\\n        case 0x{STORY_ITEM_ID:X}: frame = "',
                   "STORY_ITEM_ID: [STORY_ITEM_ID, visible_special_upgrade_icon_id_for(STORY_ICON_ITEM), 1, STORY_PRICE, 0,",
                   "REVIVE_ITEM_ID, PICK_EVENT_ITEM_ID, CUSTOM_EVENTS_ITEM_ID, STORY_ITEM_ID] + (",
                   "patch_story_manifest(manifest)",
                   '"special_upgrades_rows_flag_on": special_upgrades_list_count() - 4,'):
        assert needle in gen, needle
    for key in ("eString_StoryTitle", "eString_StoryDescription"):
        assert f'("{key}",' in gen
    # the store's price helper leaves the row at its catalog price, 0: nothing to pay, nothing for Free Cheats to waive
    assert "__VF2_STORY_ITEM_ID__" not in gen


def test_only_a_cheat_upgrades_executable_loads_the_dll_and_lists_the_row():
    gen = gen_text()
    wrapper = function(gen, 'extern "C" void *__cdecl VF2GameStateGetAfterTimeControlsLoad() {')
    assert "if (__VF2_CHEAT_UPGRADES_BUILT__) VF2LoadStoryDll();" in wrapper
    assert wrapper.index("VF2LoadCustomEventsDll();") < wrapper.index("VF2LoadStoryDll();")
    text = block()
    assert "return __VF2_CHEAT_UPGRADES_BUILT__ && gVF2StoryModule != 0;" in function(
        text, 'extern "C" bool __cdecl VF2StoryRowAvailable() {')
    # no byte of its own: Cheat Upgrades is the gate
    assert "#pragma section" not in text and not re.search(r"STORY_FLAG", gen)


def test_every_placeholder_of_the_block_is_replaced():
    gen = gen_text()
    rest = gen.replace(block(), "")
    for placeholder in sorted(set(re.findall(r"__VF2_[A-Z0-9_]+__", block()))):
        assert f'"{placeholder}"' in rest, placeholder


def test_the_dll_path_reaches_cpp_as_an_escaped_backslash():
    gen = gen_text()
    line = gen.split('"__VF2_STORY_RELATIVE_PATH__",', 1)[1].split("\n", 2)[1]
    assert line.strip() == 'TIME_CONTROLS_PATCHER_FOLDER + "\\\\\\\\" + STORY_DLL_NAME,'


def struct_fields(text: str) -> list[str]:
    body = text.split("struct VF2StoryHost {", 1)[1].split("};", 1)[0]
    return [re.sub(r"\s+", " ", line.split("//")[0]).strip() for line in body.splitlines() if line.split("//")[0].strip()]


def test_the_host_struct_and_the_numbers_agree():
    assert struct_fields(block()) == struct_fields(DLL)
    fields = re.search(r"enum \{ (STORY_FIELD_AGE_UNITS[^}]*)\}", DLL).group(1)
    assert [f.strip() for f in fields.split(",") if f.strip()] == [
        "STORY_FIELD_AGE_UNITS", "STORY_FIELD_HEALTH", "STORY_FIELD_HAPPINESS", "STORY_FIELD_ENERGY",
        "STORY_FIELD_HUNGER", "STORY_FIELD_CAREER", "STORY_FIELD_PREGNANT"]
    value = function(block(), "static int __cdecl VF2StoryValue(int slot, int field) {")
    assert {int(c) for c in re.findall(r"case (\d+):", value)} == set(range(7))
    rows = re.search(r"enum \{ (STORY_ROW_REVIVE[^}]*)\}", DLL).group(1)
    assert [r.strip() for r in rows.split(",")] == [
        "STORY_ROW_REVIVE", "STORY_ROW_PICK_EVENT", "STORY_ROW_CUSTOM_EVENTS", "STORY_ROW_COUNT"]
    item = function(block(), "static int VF2StoryRowItem(int row) {")
    assert ("row == 0 ? __VF2_REVIVE_ITEM_ID__ : row == 1 ? __VF2_PICK_EVENT_ITEM_ID__" in item
            and "row == 2 ? __VF2_CUSTOM_EVENTS_ITEM_ID__ : 0" in item)
    assert re.search(r"enum \{ STORY_SETTING_MORTALITY_CURVE, STORY_SETTING_FREE_CHEATS \};", DLL)
    setting = function(block(), "static int __cdecl VF2StorySetting(int which) {")
    assert "if (which == 0) return gVF2OlderVillagerMortality == 1 ? 1 : 0;" in setting
    assert "if (which == 1) return gVF2FreeGuaranteedCheats == 1 ? 1 : 0;" in setting


def test_the_page_writes_only_the_cheats_own_fields():
    """Set exact values writes the age as Set Age to 18 writes it and the bars through the game's own setters, kept
    within 1..100, health 0..100 (0, the game's own mark of a death, through SetHealth with cause -1), happiness and
    energy 0 into their own fields (the setters keep 1 or more; the owner, 2026-12-07), and nothing else."""
    sets = function(block(), "static void __cdecl VF2StorySet(int slot, int field, int value) {")
    assert "*reinterpret_cast<int *>(reinterpret_cast<unsigned char *>(villager) + 0x6A54) = value;" in sets
    assert "if (value == 0) state->SetHealth(0, static_cast<ECauseOfDeath>(-1));" in sets
    assert "else state->SetHealth(VF2CustomEventsClamp(value, 1, kVF2VillagerStatMaximum), eCauseOfDeathNone);" in sets
    assert "else state->SetHappiness(VF2CustomEventsClamp(value, 1, kVF2VillagerStatMaximum));" in sets
    assert "else state->SetEnergy(VF2CustomEventsClamp(value, 1, kVF2VillagerStatMaximum));" in sets
    assert "state->SetHunger(VF2CustomEventsClamp(value, 1, 100));" in sets
    # a happiness or energy of 0 is written into the state's own field (+0x38, +0x34, as the cheats know them)
    assert "if (value == 0) reinterpret_cast<int *>(state)[0x38 / 4] = 0;" in sets
    assert "if (value == 0) reinterpret_cast<int *>(state)[0x34 / 4] = 0;" in sets
    # the age and those two zeros are the only fields written directly (the other two are the villager and its state)
    assert len(re.findall(r"[^=<>!]=[^=]", sets)) == 5 and ") = value;" in sets
    # Set Age to 18 writes the same field, in the same units
    assert "*(int *)((unsigned char *)villager + 0x6A54) = timeUnits;" in gen_text()
    # health last: the host never writes to someone at health 0, so the other values go first (Codex, #584)
    writes = [line.strip() for line in DLL.splitlines() if line.strip().startswith("if (value[SF_")]
    assert writes == [
        "if (value[SF_AGE] >= 0) gHost->set(who, STORY_FIELD_AGE_UNITS, (int)(value[SF_AGE] * 20));",
        "if (value[SF_HAPPY] >= 0) gHost->set(who, STORY_FIELD_HAPPINESS, (int)value[SF_HAPPY]);",
        "if (value[SF_ENERGY] >= 0) gHost->set(who, STORY_FIELD_ENERGY, (int)value[SF_ENERGY]);",
        "if (value[SF_FED] >= 0) gHost->set(who, STORY_FIELD_HUNGER, 100 - (int)value[SF_FED]);",
        "if (value[SF_HEALTH] >= 0) gHost->set(who, STORY_FIELD_HEALTH, (int)value[SF_HEALTH]);",
    ]
    assert DLL.count("gHost->set(") == 5
    # no money, event or family call of its own: a Story button only closes the page with its row's number
    for call in ("Money", "FireEvent", "FoodStore", "Impregnate", "SaveCurrentGame"):
        assert call not in DLL, call


def test_a_story_button_buys_its_row_as_the_store_does():
    purchase = function(block(), 'extern "C" void __cdecl VF2PurchaseStory() {')
    assert '"B200Story_Show"' in purchase
    assert "if (price >= 0 && (double)price <= Money.balance) {" in purchase
    assert "if (price > 0) VF2MoneyAdjustAndAward(&Money, 0, -(float)price, false);" in purchase
    assert purchase.index("VF2MoneyAdjustAndAward") < purchase.index("VF2PurchaseRevive();")
    for row in ("VF2PurchaseRevive();", "VF2PurchasePickEvent();", "VF2PurchaseCustomEvent();"):
        assert row in purchase
    assert "theGameState::Get()->SaveCurrentGame();" in purchase
    price = function(block(), "static int __cdecl VF2StoryRowPrice(int row) {")
    for available, placeholder in (("VF2ReviveRowAvailable()", "__VF2_REVIVE_PRICE__"),
                                   ("VF2PickEventRowAvailable()", "__VF2_PICK_EVENT_PRICE__"),
                                   ("VF2CustomEventsRowAvailable()", "__VF2_CUSTOM_EVENTS_PRICE__")):
        assert f"return {available} ? VF2ApplyPriceMultiplier(freeRows ? 0 : {placeholder}) : -1;" in price
    # each row's own purchase takes back the same price when nothing happens
    gen = gen_text()
    for placeholder in ("__VF2_REVIVE_PRICE__", "__VF2_PICK_EVENT_PRICE__", "__VF2_CUSTOM_EVENTS_PRICE__"):
        assert f"int paid = VF2ApplyPriceMultiplier(gVF2FreeGuaranteedCheats == 1 ? 0 : {placeholder});" in gen
    # the DLL greys out a row that is not listed and refuses a price the family cannot pay
    proc = joined(DLL)
    assert "EnableWindow(GetDlgItem(dlg, link.id), price >= 0);" in proc
    assert "if (price > gHost->money()) {" in proc
    assert "EndDialog(dlg, 1 + link.row);" in proc


def test_virtual_families_1s_risk_words_and_question():
    text = joined(DLL)
    assert f'TRW(L"{VF1_ADVICE}")' in text
    assert f'TRW(L"{VF1_RISK_TITLE}")' in text
    assert "MB_OKCANCEL | MB_ICONWARNING | MB_DEFBUTTON2) == IDOK" in text
    # VF1's own reasons, with Virtual Families 2's numbers where its game differs
    for words in ('TRW(L"Age is a number of years from 0 to 100,000,000.")',
                  'TRW(L"Health is a number from 0 to 100.")',
                  'TRW(L"Fed is a number from 0 (starving) to 99 (the game\'s fullest).")',
                  'TRW(L"Nothing to change: every box holds the value they already have.")',
                  'TRW(L"Pick a family member first.")', 'TRW(L"Set these values for %s?")',
                  'TRW(L"Set these values...")'):
        assert words in text, words
    # the "do this at your own risk" check comes before anything is written, and every box is checked first
    setter = function(DLL, "static void SetStoryValues(HWND dlg) {")
    assert setter.index("StoryRisk(dlg, why)") < setter.index("Confirm(dlg, ask)") < setter.index("gHost->set(")


def test_health_zero_asks_yes_no_first_and_no_writes_nothing():
    """The owner (2026-12-03, both Virtual Families patchers): health may be set to 0, after a Yes / No warning that
    death or unpredictable behaviour may follow. No (the default) returns before anything is written, the other boxes
    too; Yes hands 0 to the executable, which calls the game's own SetHealth(0, -1 Unknown) and nothing else."""
    text = joined(DLL)
    assert "{ 0, 100 },            // health" in DLL
    assert 'TRW(L"Health (0-100):")' in text and "Health (1-100)" not in DLL
    assert ('TRW(L"A health of 0 is how the game marks someone who has died. Setting it may make this family '
            'member die, or the game may behave unpredictably. Set health to 0 anyway?")') in text
    ask = function(DLL, "static bool StoryHealthZero(HWND owner, const wchar_t *warning) {")
    assert "MB_YESNO | MB_ICONWARNING | MB_DEFBUTTON2) == IDYES" in ask
    setter = function(DLL, "static void SetStoryValues(HWND dlg) {")
    ask_line = ("if (verdict == STORY_RISK && !(f == SF_HEALTH ? StoryHealthZero(dlg, why) : StoryRisk(dlg, why))) "
                "return;")
    assert ask_line in setter
    # every question comes before the first write: No leaves every field as it was
    assert setter.index(ask_line) < setter.index("Confirm(dlg, ask)") < setter.index("gHost->set(")
    # the executable's setter: 0 goes to SetHealth with cause -1, nothing else; no death code of its own
    sets = function(block(), "static void __cdecl VF2StorySet(int slot, int field, int value) {")
    assert "if (value == 0) state->SetHealth(0, static_cast<ECauseOfDeath>(-1));" in sets
    for call in ("ReportDeath", "QueueLifeEvent", "VF2ReviveOnDeath"):
        assert call not in sets and call not in DLL, call


def test_set_exact_values_is_logged_with_the_values_before_and_after():
    """Everything must be logged (the owner, 2026-12-06): the Family History's "Values changed" record gets every value
    as the list shows it before the first write and after the last (what the game kept), in the export's order."""
    assert "enum { SF_AGE, SF_HEALTH, SF_HAPPY, SF_ENERGY, SF_FED, SF_COUNT };" in DLL
    setter = function(DLL, "static void SetStoryValues(HWND dlg) {")
    before = setter.index("for (int f = 0; f < SF_COUNT; ++f) before[f] = StoryValue(who, f);")
    after = setter.index("for (int f = 0; f < SF_COUNT; ++f) after[f] = StoryValue(who, f);")
    logged = setter.index('HistoryLogValues(who, L"Set exact values", before, after);')
    assert setter.index("Confirm(dlg, ask)") < before < setter.index("gHost->set(") < after < logged
    assert setter.rindex("gHost->set(") < after
    assert 'StoryHistory("B200History_Values")' in setter
    # Owned Upgrades is logged by the executable's VF2StorySetOwned (one Cheat record per upgrade): never here too
    owned = (DLL_SOURCE.parent / "owned_upgrades.inc").read_text(encoding="utf-8")
    assert "B200History" not in owned and "StoryHistory" not in owned
    assert '"B200History_Cheat"' not in DLL


def test_a_story_row_the_family_cannot_pay_for_is_logged_as_refused():
    """Everything must be logged (the owner, 2026-12-06; the VV-to-VF porting audit, 2026-12-10): a Story button whose
    row the family cannot pay for says so and writes a "Purchase refused" record (vf2history_b200.dll's
    B200History_Purchase, kind 1), with the row's English name, its price, nothing charged and why."""
    short = DLL.index("if (price > gHost->money()) {")
    branch = DLL[short:DLL.index("return TRUE;", short)]
    # the area 1 spec (2026-12-11): checked before the row's own window opens, in a box titled "Not enough money"
    assert 'TRW(L"This costs %s, and your family has %s.")' in branch
    assert 'MessageBoxW(dlg, text, TRW(L"Not enough money"), MB_OK | MB_ICONINFORMATION);' in branch
    assert "EndDialog" not in branch                         # the row's own window never opens
    assert 'StoryHistory("B200History_Purchase")' in branch
    assert 'logged(1, link.item, 0, -1, 0, price, 0, how);' in branch
    assert 'LOG_TEXT("The family had $%d, not enough money."),' in branch
    assert '{ ID_ST_PICK, STORY_ROW_PICK_EVENT, LOG_TEXT("Pick an Event") }' in DLL


# ===================================================================== the exporter and the release scripts
def test_the_exporter_ships_the_dll_behind_cheat_upgrades(tmp_path):
    import export_offline_patch_bundle as exporter
    assert exporter.STORY_DLL_NAME == "vf2story_b200.dll"
    assert exporter.story_asset_patches(tmp_path, None, {}) == []
    contract = {"StoryCheatUpgrades": {"companion_dll": exporter.STORY_DLL_NAME}}
    with pytest.raises(ValueError, match="--story-dll"):
        exporter.story_asset_patches(tmp_path, None, contract)
    with pytest.raises(ValueError, match="another companion"):
        exporter.story_asset_patches(tmp_path, None, {"StoryCheatUpgrades": {"companion_dll": "x.dll"}})
    source = (ROOT / "work" / "export_offline_patch_bundle.py").read_text(encoding="utf-8")
    body = function(source, "def story_asset_patches(")
    assert '"requires": ["core_executable", "cheat_upgrades"],' in body
    assert '"remove_when_disabled": True,' in body and 'f"{TIME_CONTROLS_PATCHER_FOLDER}/{staged.name}"' in body
    assert "asset_patches.extend(story_asset_patches(" in source
    rows = {s["id"]: s for s in exporter.SETTINGS}
    assert "Story / Cheat Upgrades" in rows["cheat_upgrades"]["description"]
    assert rows["cheat_upgrades"]["default"] is False


def test_the_release_scripts_build_and_pass_the_dll():
    rel = (ROOT / "work" / "export_release_bundle.py").read_text(encoding="utf-8")
    assert '("--story-dll", args.story_dll),' in rel and "vf2story_b200.dll" in rel
    assert '"build_b200story.bat"' in (ROOT / "work" / "release_parallel.ps1").read_text(encoding="utf-8")
    bat = (ROOT / "runtime" / "native" / "build_b200story.bat").read_text(encoding="utf-8")
    assert "b200story\\b200story.cpp" in bat and "/W4 /WX" in bat and "vf2story_b200" in bat


def test_the_strings_are_in_the_template():
    import json
    data = json.loads((ROOT / "src" / "vf2_patch_strings.json").read_text(encoding="utf-8"))
    assert (ROOT / "work" / "vf2_patch_strings.json").read_text(encoding="utf-8") == (
        ROOT / "src" / "vf2_patch_strings.json").read_text(encoding="utf-8")
    import patch_mobile_furniture_pack as G
    by_key = {r["key"]: r for r in data["table"]}
    for key in ("eString_StoryTitle", "eString_StoryDescription"):
        assert by_key[key]["id"] == G.patch_text_string_id(key)
        assert by_key[key]["english"] == dict(G.PATCH_TEXT_ROWS)[key]
    english = {r["english"] for r in data["literals"]}
    assert VF1_ADVICE in english and VF1_RISK_TITLE in english


# ===================================================================== the DLL's own source, built
DLL_HARNESS = r'''
#include <windows.h>
#include <stdio.h>
// every message box of the source answers here (none is shown): the answer No, the text kept
static int gBoxes; static wchar_t gBoxText[8192];
static int WINAPI FakeMessageBoxW(HWND, LPCWSTR text, LPCWSTR, UINT) {
    ++gBoxes; wcsncpy(gBoxText, text, 8191); return IDNO;
}
#define MessageBoxW FakeMessageBoxW
// the Family History DLL (vf2history_b200.dll) when a check turns it on: its B200History_Purchase records kept here
static int gRecords, gRecordWhat, gRecordPrice, gRecordBack;
static char gRecordItem[128], gRecordEvent[128], gRecordDetail[128], gRecordHow[256];
static void __cdecl FakePurchase(int what, const char *item, const char *event, int, const char *detail, int price,
                                 int back, const char *how) {
    ++gRecords; gRecordWhat = what; gRecordPrice = price; gRecordBack = back;
    strncpy(gRecordItem, item ? item : "(null)", 127); strncpy(gRecordEvent, event ? event : "(null)", 127);
    strncpy(gRecordDetail, detail ? detail : "(null)", 127); strncpy(gRecordHow, how ? how : "(null)", 255);
}
static bool gHistoryLoaded;
static HMODULE const kFakeHistory = (HMODULE)(INT_PTR)0x5150;
static HMODULE WINAPI FakeGetModuleHandleW(LPCWSTR name) {
    if (name && !wcscmp(name, L"vf2history_b200.dll")) return gHistoryLoaded ? kFakeHistory : 0;
    return GetModuleHandleW(name);
}
static FARPROC WINAPI FakeGetProcAddress(HMODULE module, LPCSTR name) {
    if (module == kFakeHistory) return !strcmp(name, "B200History_Purchase") ? (FARPROC)(void *)FakePurchase : 0;
    return GetProcAddress(module, name);
}
#define GetModuleHandleW FakeGetModuleHandleW
#define GetProcAddress FakeGetProcAddress
#include "@SOURCE@"
static int gFail;
#define CHECK(c, ...) do { if (!(c)) { ++gFail; printf("FAIL: "); printf(__VA_ARGS__); printf("\n"); } } while (0)

// Story / Cheat Upgrades' Set exact values: every range, every refusal and every "at your own risk" question.
static int Story() {
    const wchar_t *why;
    StoryWho child = { 10 * 20, false, false, false };
    StoryWho adult = { 30 * 20, true, false, false };
    StoryWho careerless = { 25 * 20, false, false, false };   // e.g. revived at 20 with no career
    StoryWho youngMother = { 17 * 20, false, true, false };   // a pregnancy under 18 counts as grown up
    StoryWho youngWorker = { 17 * 20, true, false, false };   // a career under 18 too (GetMatriarch's own test)
    StoryWho curve = { 30 * 20, true, false, true };
    struct Case { int field; long long value; const StoryWho *who; int want; const char *what; };
    const Case kCases[] = {
        { SF_HEALTH, 0, &adult, STORY_RISK, "health 0 (the game's mark of a death: asks Yes / No first)" },
        { SF_HEALTH, 1, &adult, STORY_OK, "health 1" }, { SF_HEALTH, 100, &adult, STORY_OK, "health 100" },
        { SF_HEALTH, 101, &adult, STORY_REFUSE, "health 101" }, { SF_HEALTH, -1, &adult, STORY_REFUSE, "health -1" },
        { SF_HAPPY, 0, &adult, STORY_RISK, "happiness 0 (the game keeps 1 or more: asks first)" },
        { SF_HAPPY, -1, &adult, STORY_REFUSE, "happiness -1" },
        { SF_HAPPY, 1, &adult, STORY_OK, "happiness 1" }, { SF_HAPPY, 100, &adult, STORY_OK, "happiness 100" },
        { SF_HAPPY, 101, &adult, STORY_REFUSE, "happiness 101" },
        { SF_ENERGY, 0, &adult, STORY_RISK, "energy 0 (the game keeps 1 or more: asks first)" },
        { SF_ENERGY, 100, &adult, STORY_OK, "energy 100" }, { SF_ENERGY, -1, &adult, STORY_REFUSE, "energy -1" },
        { SF_ENERGY, 1, &adult, STORY_OK, "energy 1" }, { SF_ENERGY, 101, &adult, STORY_REFUSE, "energy 101" },
        { SF_FED, 0, &adult, STORY_OK, "Fed 0 (hunger 100)" }, { SF_FED, 99, &adult, STORY_OK, "Fed 99 (hunger 1)" },
        { SF_FED, 100, &adult, STORY_REFUSE, "Fed 100 (hunger 0, under SetHunger's minimum)" },
        { SF_AGE, -1, &adult, STORY_REFUSE, "age -1" }, { SF_AGE, 0, &child, STORY_OK, "a child made 0" },
        { SF_AGE, 17, &child, STORY_OK, "a child made 17" }, { SF_AGE, 18, &child, STORY_OK, "a child made 18" },
        { SF_AGE, 19, &child, STORY_RISK, "a child made 19 (the college step)" },
        { SF_AGE, 40, &child, STORY_RISK, "a child made 40" },
        { SF_AGE, 17, &adult, STORY_RISK, "a grown-up made 17" }, { SF_AGE, 0, &adult, STORY_RISK, "a grown-up made 0" },
        { SF_AGE, 18, &adult, STORY_OK, "a grown-up made 18" }, { SF_AGE, 70, &adult, STORY_OK, "70" },
        { SF_AGE, 71, &adult, STORY_RISK, "71 with the stock old age (nobody lives past 70)" },
        { SF_AGE, 71, &curve, STORY_OK, "71 with the Mortality Curve" },
        { SF_AGE, 150, &curve, STORY_OK, "150 with the Mortality Curve" },
        { SF_AGE, 151, &curve, STORY_RISK, "151 with the Mortality Curve (94 in 100 a birthday)" },
        { SF_AGE, 3276, &adult, STORY_RISK, "3,276 with the stock old age" },
        { SF_AGE, 3277, &curve, STORY_RISK, "3,277 (past the Oldest Villager record)" },
        { SF_AGE, 100000000, &curve, STORY_RISK, "100,000,000 years" },
        { SF_AGE, 100000001, &curve, STORY_REFUSE, "100,000,001 years (past the age field)" },
        { SF_AGE, 10, &careerless, STORY_RISK, "a 25-year-old with no career made 10" },
        { SF_AGE, 16, &youngMother, STORY_RISK, "a pregnant 17-year-old made 16" },
        { SF_AGE, 30, &youngMother, STORY_OK, "a pregnant 17-year-old made 30 (already a grown-up)" },
        { SF_AGE, 12, &youngWorker, STORY_RISK, "a 17-year-old with a career made 12" },
        { SF_COUNT, 1, &adult, STORY_REFUSE, "no such field" },
    };
    for (const Case &c : kCases) {
        int got = StoryCheck(c.field, c.value, *c.who, &why);
        CHECK(got == c.want, "StoryCheck, %s: %d, not %d", c.what, got, c.want);
        CHECK(c.field == SF_COUNT || (got == STORY_OK) == (why == 0),
              "StoryCheck, %s: a reason only when refused or risky", c.what);
    }
    // health 0 asks with the owner's warning as it is (2026-12-03); health 101 is refused with the 0-100 range
    StoryCheck(SF_HEALTH, 0, adult, &why);
    CHECK(why && !wcscmp(why, L"A health of 0 is how the game marks someone who has died. Setting it may make this "
                              L"family member die, or the game may behave unpredictably. Set health to 0 anyway?"),
          "health 0's warning is not the owner's words");
    StoryCheck(SF_HEALTH, 101, adult, &why);
    CHECK(why && !wcscmp(why, L"Health is a number from 0 to 100."), "health 101's reason is not the 0-100 range");
    // happiness and energy 0 ask first with the reason (the owner, 2026-12-07); 101 is refused with the 0-100 range
    StoryCheck(SF_HAPPY, 0, adult, &why);
    CHECK(why && !wcscmp(why, L"The game itself keeps happiness at 1 or more; 0 is allowed, and the game raises it "
                              L"again the next time it changes it."), "happiness 0's reason");
    StoryCheck(SF_ENERGY, 0, adult, &why);
    CHECK(why && !wcscmp(why, L"The game itself keeps energy at 1 or more; 0 is allowed, and the game raises it again "
                              L"the next time it changes it."), "energy 0's reason");
    StoryCheck(SF_HAPPY, 101, adult, &why);
    CHECK(why && !wcscmp(why, L"Happiness is a number from 0 to 100."), "happiness 101's reason");
    StoryCheck(SF_ENERGY, 101, adult, &why);
    CHECK(why && !wcscmp(why, L"Energy is a number from 0 to 100."), "energy 101's reason");
    // the record's reason, not the curve's, past 3,276
    StoryCheck(SF_AGE, 3277, curve, &why);
    CHECK(why && wcsstr(why, L"3,276"), "past 3,276: the Oldest Villager record's reason");
    CHECK(kOldestRecordYears == 3276, "the Oldest Villager record holds 0xFFFF age units: 3,276 years");
    // the widest age, in age units plus a day's catch-up, stays inside the age field
    CHECK(kMaxAgeYears * 20 + 144 < 0x7FFFFFFFLL, "the widest age overflows the age field");
    CHECK(StoryNumber(L"") == -1 && StoryNumber(L"   ") == -1, "a blank box is not 'keep'");
    CHECK(StoryNumber(L"42") == 42 && StoryNumber(L" 42 ") == 42, "42 is not read");
    CHECK(StoryNumber(L"1,000") == 1000, "1,000 is not read");
    CHECK(StoryNumber(L"4x") == -2 && StoryNumber(L"4 2") == -2 && StoryNumber(L"-3") == -2, "a non-number is read");
    CHECK(StoryNumber(L"99999999999999999999") == kMaxAgeYears + 1, "a long number is not kept out of range");
    wchar_t out[64];
    const wchar_t *args[3] = { L"Zo\x00eb", L"7", L"8" };
    FormatW(out, 64, L"%s\t%s%%%s", args, 3);
    CHECK(wcscmp(out, L"Zo\x00eb\t7%8") == 0, "FormatW");
    FormatW(out, 64, L"%s %s %s", args, 1);
    CHECK(wcscmp(out, L"Zo\x00eb  ") == 0, "FormatW with fewer arguments than places");
    PutNumber(out, 1234567, true);
    CHECK(wcscmp(out, L"$1,234,567") == 0, "PutNumber");
    PutNumber(out, 0, false);
    CHECK(wcscmp(out, L"0") == 0, "PutNumber 0");
    printf("story: %d cases\n", (int)(sizeof kCases / sizeof kCases[0]));
    return gFail ? 1 : 0;
}

// Owned Upgrades against a stand-in host (version 2): the list, the ticks read, No changes nothing, Yes changes
// exactly the rows whose box differs, through setOwned, and a row the game did not change is named.
static int gOwnedState[0x200];
static int gSetCalls, gSetItem[64], gSetOn[64], gAsks;
static wchar_t gAsked[8192];
static int __cdecl FakeOwned(int item) { return item >= 0 && item < 0x200 ? gOwnedState[item] : -1; }
static int __cdecl FakeSetOwned(int item, int on) {
    gSetItem[gSetCalls] = item; gSetOn[gSetCalls] = on; ++gSetCalls;
    if (item != 0x116) gOwnedState[item] = on ? 1 : 0;         // the Gardener stands for a change the game refused
    return gOwnedState[item];
}
static int __cdecl FakePeople(int *, int) { return 0; }
static const char *__cdecl FakeName(int) { return ""; }
static int __cdecl FakeValue(int, int) { return 0; }
static void __cdecl FakeSet(int, int, int) {}
static int __cdecl FakeRowPrice(int) { return -1; }
static int __cdecl FakeMoney() { return 0; }
static int __cdecl FakeSetting(int) { return 0; }
static int gAskAnswer;
static int FakeAsk(HWND, const wchar_t *text) { ++gAsks; wcsncpy(gAsked, text, 8191); return gAskAnswer; }
static int Owned() {
    VF2StoryHost v2 = { 2, FakePeople, FakeName, FakeValue, FakeSet, FakeRowPrice, FakeMoney, FakeSetting,
                        FakeOwned, FakeSetOwned };
    VF2StoryHost v1 = v2; v1.version = 1; v1.owned = 0; v1.setOwned = 0;
    VF2StoryHost broken = v2; broken.setOwned = 0;
    VF2StoryHost v3 = v2; v3.version = 3;
    CHECK(B200Story_Startup(&v1) == 1 && !OwnedAvailable(), "a version 1 host: the button is greyed out");
    CHECK(B200Story_Startup(&broken) == 0, "a version 2 host without setOwned is accepted");
    CHECK(B200Story_Startup(&v3) == 0, "a version 3 host without spawnChild is accepted");
    CHECK(B200Story_Startup(&v2) == 1 && OwnedAvailable(), "a version 2 host: the window is not available");
    // the list: the ten Home Renovations, then the store's and the Special Upgrades' one-time upgrades
    static const int kWant[] = { 0xE1, 0xE2, 0xE3, 0xE4, 0xE5, 0xE6, 0xE7, 0xE8, 0xE9, 0xEA,
                                 0x158, 0x159, 0x115, 0x116, 0x117, 0x118, 0x119, 0x11A };
    CHECK(kOwnedCount == 18, "%d rows, not 18", kOwnedCount);
    for (int i = 0; i < kOwnedCount && i < 18; ++i) CHECK(kOwnedRows[i].item == kWant[i], "row %d is %#x", i, kOwnedRows[i].item);
    CHECK(ID_OU_FIRST + kOwnedCount <= ID_OU_APPLY, "the tick boxes run into Apply's id");
    for (int i = 0; i < 0x200; ++i) gOwnedState[i] = -1;
    for (int item : kWant) gOwnedState[item] = 0;
    gOwnedState[0xE4] = 1; gOwnedState[0x158] = 1; gOwnedState[0x118] = 1;
    gOwnedState[0x159] = -1;                                    // a row this executable does not have
    bool shown[18], want[18];
    for (int i = 0; i < kOwnedCount; ++i) {
        shown[i] = OwnedRowShown(kOwnedRows[i].item, FakeOwned(kOwnedRows[i].item), true);   // as WM_INITDIALOG
                                                                // reads them, with Free and Guaranteed Cheats
        want[i] = FakeOwned(kOwnedRows[i].item) == 1;           // the ticks as they open
    }
    CHECK(!shown[11] && shown[10] && want[3] && want[10] && want[15] && !want[0], "the ticks do not read the host");
    // nothing changed: said so, nothing asked, nothing written
    gBoxes = 0;
    CHECK(OwnedApply(0, want, shown, FakeAsk) == 0 && gAsks == 0 && gSetCalls == 0 && gBoxes == 1
          && wcsstr(gBoxText, L"Nothing to change"), "an Apply with no change");
    // Anti-spam off, Deck Expansion and the Brokerage Account on, the Gardener on; the hidden row's tick ignored
    want[10] = false; want[0] = true; want[14] = true; want[13] = true; want[11] = true;
    gAskAnswer = IDNO;
    CHECK(OwnedApply(0, want, shown, FakeAsk) == 0 && gAsks == 1 && gSetCalls == 0, "No changed something");
    CHECK(gOwnedState[0x158] == 1 && gOwnedState[0xE1] == 0 && gOwnedState[0x117] == 0, "No wrote a record");
    CHECK(wcsstr(gAsked, L"Change the upgrades your family owns?") == gAsked, "the question's first line");
    CHECK(wcsstr(gAsked, L"\n\nTurn on (free):\n    Deck Expansion\n    On Call Gardening Service\n    Brokerage Account")
          != 0, "the question does not list what is turned on");
    CHECK(wcsstr(gAsked, L"\n\nTurn off:\n    Anti-spam Software\n\nNot fully undone") != 0, "Turn off");
    CHECK(wcsstr(gAsked, L"Brokerage Account: each purchase adds 2%") != 0, "the Brokerage Account's note");
    CHECK(!wcsstr(gAsked, L"Rockhound"), "a hidden row is listed");
    CHECK(wcsstr(gAsked, L"\n\nYes changes them now. No changes nothing.") != 0, "the question's last line");
    gAskAnswer = IDYES; gBoxes = 0;
    int changed = OwnedApply(0, want, shown, FakeAsk);
    CHECK(changed == 3, "Yes changed %d, not 3", changed);
    CHECK(gSetCalls == 4 && gSetItem[0] == 0xE1 && gSetOn[0] == 1 && gSetItem[1] == 0x158 && gSetOn[1] == 0
          && gSetItem[2] == 0x116 && gSetOn[2] == 1 && gSetItem[3] == 0x117 && gSetOn[3] == 1,
          "Yes did not call setOwned for exactly the changed rows (%d calls)", gSetCalls);
    CHECK(gOwnedState[0x159] == -1 && gOwnedState[0xE4] == 1 && gOwnedState[0x118] == 1, "an unchanged row was written");
    CHECK(gBoxes == 1 && wcsstr(gBoxText, L"The game did not change these:\n    On Call Gardening Service"),
          "the row the game did not change is not named");
    // the Brokerage Account's note only when it changes
    for (int i = 0; i < kOwnedCount; ++i) want[i] = FakeOwned(kOwnedRows[i].item) == 1;
    want[5] = !want[5];
    gAskAnswer = IDNO; OwnedApply(0, want, shown, FakeAsk);
    CHECK(!wcsstr(gAsked, L"Not fully undone"), "a note without the Brokerage Account");
    // the Anti-spam Software and the Rockhound Certificate need Free and Guaranteed Cheats (as their Ownership rows on
    // the Special Upgrades page): without it they are hidden, so Apply never changes them
    CHECK(!OwnedRowShown(0x158, 1, false) && !OwnedRowShown(0x159, 0, false) && OwnedRowShown(0x158, 0, true)
          && !OwnedRowShown(0x159, -1, true) && OwnedRowShown(0xE1, 0, false) && OwnedRowShown(0x117, 1, false)
          && !OwnedRowShown(0xE1, -1, false), "the rows' visibility");
    gOwnedState[0x158] = 0;
    for (int i = 0; i < kOwnedCount; ++i) {
        shown[i] = OwnedRowShown(kOwnedRows[i].item, FakeOwned(kOwnedRows[i].item), false);
        want[i] = FakeOwned(kOwnedRows[i].item) == 1;
    }
    want[10] = true; want[1] = !want[1];                        // Anti-spam (hidden) on, and one shown change
    gAskAnswer = IDYES; gSetCalls = 0;
    OwnedApply(0, want, shown, FakeAsk);
    CHECK(gOwnedState[0x158] == 0 && gSetCalls == 1 && gSetItem[0] == 0xE2 && !wcsstr(gAsked, L"Anti-spam"),
          "the Anti-spam Software was changed without Free and Guaranteed Cheats");
    printf("owned: %d rows\n", kOwnedCount);
    return gFail ? 1 : 0;
}

// Add children (the owner's item #12) against a stand-in host: grayed out with a version 2 host, each button's call,
// the age box read as Virtual Families 1 reads it, every refusal in Virtual Families 1's words, the typed name's stored
// form (no Unicode Text DLL here: cut to the 24-byte field in whole characters).
static int gSpawnCalls, gSpawnArgs[3], gSpawnAnswer;
static char gSpawnName[64];
static int __cdecl FakeSpawn(int outside, int gender, int ageUnits, const char *name) {
    ++gSpawnCalls; gSpawnArgs[0] = outside; gSpawnArgs[1] = gender; gSpawnArgs[2] = ageUnits;
    strncpy(gSpawnName, name ? name : "(null)", 63);
    return gSpawnAnswer;
}
static int Spawn() {
    VF2StoryHost v2 = { 2, FakePeople, FakeName, FakeValue, FakeSet, FakeRowPrice, FakeMoney, FakeSetting,
                        FakeOwned, FakeSetOwned };
    VF2StoryHost v3 = v2; v3.version = 3; v3.spawnChild = FakeSpawn;
    VF2StoryHost v4 = v3; v4.version = 4;
    CHECK(B200Story_Startup(&v4) == 0, "a version 4 host is accepted");
    CHECK(B200Story_Startup(&v2) == 1 && !ChildrenAvailable(), "a version 2 host: Add children is not grayed out");
    CHECK(SpawnFromPage(0, ID_ST_CHILD_BOY, L"5", L"") == -1 && gSpawnCalls == 0, "a version 2 host was called");
    CHECK(B200Story_Startup(&v3) == 1 && ChildrenAvailable(), "a version 3 host: Add children is grayed out");
    const struct { int id, outside, gender; } kButtons[] = {
        { ID_ST_CHILD_BOY, 0, 0 }, { ID_ST_CHILD_GIRL, 0, 1 }, { ID_ST_ADOPT_BOY, 1, 0 }, { ID_ST_ADOPT_GIRL, 1, 1 } };
    for (const auto &b : kButtons) {
        gSpawnCalls = 0; gBoxes = 0; gSpawnAnswer = SPAWN_DONE;
        CHECK(SpawnFromPage(0, b.id, L"5", L"") == SPAWN_DONE && gSpawnCalls == 1 && gSpawnArgs[0] == b.outside
              && gSpawnArgs[1] == b.gender && gSpawnArgs[2] == 100 && !strcmp(gSpawnName, ""),
              "button %d: (%d, %d, %d, '%s')", b.id, gSpawnArgs[0], gSpawnArgs[1], gSpawnArgs[2], gSpawnName);
        CHECK(gBoxes == 0, "a child put in the house says something (Virtual Families 1 says nothing)");
    }
    const struct { const wchar_t *box; int units; } kAges[] = {
        { L"", 0 }, { L"abc", 0 }, { L"2", 40 }, { L"13", 260 }, { L"14", 280 }, { L"1", 20 }, { L"0013", 260 } };
    for (const auto &a : kAges) {
        SpawnFromPage(0, ID_ST_CHILD_BOY, a.box, L"");
        CHECK(gSpawnArgs[2] == a.units, "age box '%ls': %d units, not %d", a.box, gSpawnArgs[2], a.units);
    }
    SpawnFromPage(0, ID_ST_CHILD_BOY, L"9999999", L"");
    CHECK(gSpawnArgs[2] > 260, "a long age is not kept out of range");
    const struct { int reason; const wchar_t *text; } kRefusals[] = {
        { SPAWN_NO_FAMILY, L"There is no family yet." },
        { SPAWN_FULL_SIX, L"This family already has six children." },
        { SPAWN_FULL_28, L"This family has no room for another child (28 at most)." },
        { SPAWN_AGE, L"Enter an age from 2 to 13." },
        { SPAWN_NO_PARENT, L"A child needs at least one parent in the house." },
        { SPAWN_HOUSE_FULL, L"The house is full." },
        { 99, L"The house is full." },
    };
    for (const auto &r : kRefusals) {
        gSpawnAnswer = r.reason; gBoxes = 0;
        CHECK(SpawnFromPage(0, ID_ST_ADOPT_GIRL, L"5", L"") == r.reason && gBoxes == 1 && !wcscmp(gBoxText, r.text),
              "reason %d: '%ls'", r.reason, gBoxText);
    }
    CHECK(gRecords == 0, "a refusal was logged with no Family History DLL loaded");
    // every refusal is logged (the owner's rule, everything is logged, 2026-12-13): one "Purchase refused" record each,
    // with the button, the age as typed, nothing charged and the refusal in English; a child put in the house writes no
    // refusal record (the executable writes its "Arrived" record)
    gHistoryLoaded = true;
    const struct { int id; const char *item; } kLogged[] = {
        { ID_ST_CHILD_BOY, "Spawn child in house (male)" }, { ID_ST_CHILD_GIRL, "Spawn child in house (female)" },
        { ID_ST_ADOPT_BOY, "Spawn outside child in house (male)" },
        { ID_ST_ADOPT_GIRL, "Spawn outside child in house (female)" } };
    const struct { const wchar_t *box; const char *detail; } kTyped[] = {
        { L"5", "Age typed: 5" }, { L"", "Age typed: (blank)" }, { L"14", "Age typed: 14" },
        { L"1x\x4e2d", "Age typed: 1x?" }, { L"7  ", "Age typed: 7" } };
    int records = 0;
    for (const auto &b : kLogged)
        for (const auto &r : kRefusals)
            for (const auto &a : kTyped) {
                gSpawnAnswer = r.reason; gBoxes = 0; gRecords = 0; gRecordItem[0] = gRecordDetail[0] = 0;
                SpawnFromPage(0, b.id, a.box, L"Zoe");
                char how[256];
                WideCharToMultiByte(CP_ACP, 0, r.text, -1, how, sizeof how, 0, 0);
                CHECK(gRecords == 1 && gRecordWhat == 1 && !strcmp(gRecordItem, b.item) && !strcmp(gRecordEvent,
                      "(null)") && !strcmp(gRecordDetail, a.detail) && gRecordPrice == 0 && gRecordBack == 0
                      && !strcmp(gRecordHow, how) && gBoxes == 1 && !wcscmp(gBoxText, r.text),
                      "button %d, reason %d, age '%ls': %d records, %d '%s' '%s' '%s' $%d/%d", b.id, r.reason, a.box,
                      gRecords, gRecordWhat, gRecordItem, gRecordDetail, gRecordHow, gRecordPrice, gRecordBack);
                records += gRecords;
            }
    gSpawnAnswer = SPAWN_DONE;
    for (const auto &b : kLogged) {
        gRecords = 0; gBoxes = 0;
        CHECK(SpawnFromPage(0, b.id, L"5", L"Zoe") == SPAWN_DONE && gRecords == 0 && gBoxes == 0,
              "button %d: a child put in the house wrote %d refusal records", b.id, gRecords);
    }
    gHistoryLoaded = false;
    printf("spawn: %d refusal records\n", records);
    // the typed name: its stored form (Windows-1252 bytes where they read back the same, else UTF-8), cut to the
    // 24-byte field in whole characters; spaces around it dropped; blank keeps the game's own name
    char out[32];
    const struct { const wchar_t *typed; const char *stored; } kNames[] = {
        { L"", "" }, { L"   ", "" }, { L"  Zo\x00eb  ", "Zo\xeb" },
        { L"AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", "AAAAAAAAAAAAAAAAAAAAAAAA" },
        { L"\x4e2d\x6587", "\xe4\xb8\xad\xe6\x96\x87" },
        { L"\x4e2d\x4e2d\x4e2d\x4e2d\x4e2d\x4e2d\x4e2d\x4e2d\x4e2d",
          "\xe4\xb8\xad\xe4\xb8\xad\xe4\xb8\xad\xe4\xb8\xad\xe4\xb8\xad\xe4\xb8\xad\xe4\xb8\xad"
          "\xe4\xb8\xad" },
        { L"Ann \xD83D\xDE00", "Ann \xf0\x9f\x98\x80" },
        { L"Bo\tb", "Bob" },
    };
    for (const auto &n : kNames) {
        int k = ChildName(n.typed, out);
        CHECK(k == (int)strlen(n.stored) && !strcmp(out, n.stored), "name '%ls': '%s' (%d bytes)", n.typed, out, k);
    }
    SpawnFromPage(0, ID_ST_CHILD_GIRL, L"5", L"Zo\x00eb");
    CHECK(!strcmp(gSpawnName, "Zo\xeb"), "the typed name is not handed over: '%s'", gSpawnName);
    printf("spawn: %d buttons\n", (int)(sizeof kButtons / sizeof kButtons[0]));
    return gFail ? 1 : 0;
}

// The page's controls: inside the window, and no two (but the group boxes) on top of each other.
static int Layout(const DLGTEMPLATE *page) {
    const BYTE *p = (const BYTE *)page;
    const DLGTEMPLATE *t = (const DLGTEMPLATE *)p;
    int count = t->cdit, w = t->cx, h = t->cy;
    const WORD *q = (const WORD *)(p + sizeof(DLGTEMPLATE));
    q += 2;                                   // menu, class
    while (*q++) {}                           // title
    ++q;                                      // point size
    while (*q++) {}                           // font
    struct R { int x, y, cx, cy; DWORD style; WORD cls; WORD id; } r[64];
    for (int i = 0; i < count && i < 64; ++i) {
        if (((const BYTE *)q - p) % 4) ++q;
        const DLGITEMTEMPLATE *it = (const DLGITEMTEMPLATE *)q;
        r[i].x = it->x; r[i].y = it->y; r[i].cx = it->cx; r[i].cy = it->cy; r[i].style = it->style; r[i].id = it->id;
        q = (const WORD *)(it + 1);
        r[i].cls = q[1];
        q += 2;
        while (*q++) {}                       // text
        ++q;                                  // creation data
        CHECK(r[i].x >= 0 && r[i].y >= 0 && r[i].x + r[i].cx <= w && r[i].y + r[i].cy <= h,
              "control %d is outside the window", i);
    }
    for (int i = 0; i < count; ++i)
        for (int j = i + 1; j < count; ++j) {
            bool group = (r[i].cls == 0x80 && (r[i].style & 0xF) == BS_GROUPBOX)
                      || (r[j].cls == 0x80 && (r[j].style & 0xF) == BS_GROUPBOX);
            bool apart = r[i].x + r[i].cx <= r[j].x || r[j].x + r[j].cx <= r[i].x
                      || r[i].y + r[i].cy <= r[j].y || r[j].y + r[j].cy <= r[i].y;
            CHECK(group || apart, "controls %d and %d overlap", i, j);
            // one id, one control (GetDlgItem finds the first: the Owned Upgrades button shared 830 with the Looks
            // line, so it was never grayed out)
            CHECK(r[i].id == 0xFFFF || r[i].id != r[j].id, "controls %d and %d share the id %d", i, j, r[i].id);
        }
    printf("layout: %d controls\n", count);
    return gFail ? 1 : 0;
}

int main(int argc, char **argv) {
    gModule = GetModuleHandleW(0);
    const char *mode = argc > 1 ? argv[1] : "";
    if (!strcmp(mode, "story")) return Story();
    if (!strcmp(mode, "layout")) return Layout(StoryTemplate().Get());
    if (!strcmp(mode, "owned_layout")) return Layout(OwnedUpgradesTemplate().Get());
    if (!strcmp(mode, "owned")) return Owned();
    if (!strcmp(mode, "spawn")) return Spawn();
    return 2;
}
'''


def _build(tmp: Path, source: str, name: str, defines: str = "") -> Path:
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("set VF2_VCVARS32 to Visual Studio's vcvars32.bat")
    src = tmp / f"{name}.cpp"
    src.write_text(source, encoding="utf-8")
    exe = tmp / f"{name}.exe"
    bat = tmp / f"{name}.bat"
    bat.write_text("@echo off\r\n"
                   f'call "{VCVARS}" >nul || exit /b 1\r\n'
                   f'cl /nologo /EHsc /W4 /WX {defines} /utf-8 "{src}" /Fo"{tmp}\\\\" '
                   f'/Fe"{exe}" /link kernel32.lib user32.lib || exit /b 1\r\n', encoding="ascii")
    build = subprocess.run(["cmd", "/c", str(bat)], capture_output=True, text=True)
    assert build.returncode == 0, build.stdout + build.stderr
    return exe


@pytest.fixture(scope="module")
def dll_harness(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("story_dll")
    return _build(tmp, DLL_HARNESS.replace("@SOURCE@", DLL_SOURCE.as_posix()), "harness",
                  "/DB200STORY_TEST /D_CRT_SECURE_NO_WARNINGS")


def test_add_children_calls_the_host_and_says_vf1s_refusals(dll_harness):
    """Add children (the owner's item #12, 2026-12-13): Virtual Families 1's four buttons through the version 3 host's
    spawnChild (grayed out with an older executable), the age box as Virtual Families 1 reads it, its refusals in its
    words, the typed name's stored form cut to the 24-byte field."""
    r = subprocess.run([str(dll_harness), "spawn"], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and "spawn: 4 buttons" in r.stdout, r.stdout + r.stderr


def test_a_refused_spawn_is_logged_once_with_its_reason(dll_harness):
    """Everything is logged (the main PC on item #12, 2026-12-13): each refused spawn writes one "Purchase refused"
    record (B200History_Purchase kind 1, as a Story row the family cannot pay for) with the button's English name, the
    age as typed and the refusal in English, still says the refusal, and a child put in the house writes none."""
    r = subprocess.run([str(dll_harness), "spawn"], capture_output=True, text=True, timeout=60)
    # 4 buttons x 7 refusals x 5 ages typed, one record each
    assert r.returncode == 0 and "spawn: 140 refusal records" in r.stdout, r.stdout + r.stderr
    spawn = function(DLL, "static int SpawnFromPage(HWND dlg, int id, const wchar_t *age, const wchar_t *typed) {")
    assert spawn.index("LogSpawnRefusal(id, age, reason);") < spawn.index("Message(dlg, why)")
    log = function(DLL, "static void LogSpawnRefusal(int id, const wchar_t *age, int reason) {")
    assert 'StoryHistory("B200History_Purchase")' in log
    assert "logged(1, SpawnButtonLog(id), 0, -1, detail, 0, 0, why);" in log
    assert '"B200History_Cheat"' not in DLL


def test_add_children_is_vf1s_area_and_words():
    text = joined(DLL)
    for words in ("Add children (age 2-13)", "Name (optional):", "Age 2-13:", "Spawn child in house (male)",
                  "Spawn child in house (female)", "Spawn outside child in house (male)",
                  "Spawn outside child in house (female)"):
        assert f'TRW(L"{words}")' in text, words
    proc = function(DLL, "static INT_PTR CALLBACK StoryProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {")
    assert 'SetDlgItemTextW(dlg, ID_ST_CHILDAGE, L"5");' in proc
    assert "SendDlgItemMessageW(dlg, ID_ST_CHILDNAME, EM_LIMITTEXT, kNameBoxBytes, 0);" in proc
    assert "for (int child : kChildIds) EnableWindow(GetDlgItem(dlg, child), ChildrenAvailable());" in proc
    assert '"B200Unicode_StoreName"' in DLL
    # the executable's side: every check and every call, and the struct's version 3
    spawn = function(block(), "static int __cdecl VF2StorySpawnChild(int outside, int gender, int ageUnits, "
                              "const char *name) {")
    order = ["FamilyTree.GetCurrentFamily()", "FamilyTree.EmptyOffspringSlots()", "ageUnits < 2 * 20",
             "if (a < 0) return 5;", "if (slot < 0) return 6;", '"B200LastNames_Spawned"', "FamilyTree.AddOffspring(child)",
             "Achievement.IncrementProgress((EAchievement)0x0C, 1);", '"B200Skin_ToneInherit"', '"B200History_Arrived"']
    assert [spawn.index(o) for o in order] == sorted(spawn.index(o) for o in order)
    assert "VillagerManager.SpawnSpecificPeep(1, sex, ageUnits);" in spawn
    assert "SaveCurrentGame" not in spawn and "Money" not in spawn       # free; the page's closing saves
    assert "    3, VF2CustomEventsPeople," in block() and "VF2StorySetOwned, VF2StorySpawnChild," in block()


def test_story_check_keeps_the_games_ranges_and_asks_before_risks(dll_harness):
    """Health 0-100 (0, the game's mark of a death, asks Yes / No first), happiness and energy 0-100 (0, which the
    setters never keep, asks OK / Cancel first), Fed 0-99 (hunger 1-100), age 0 to 100,000,000 years; a grown-up made a child, a child made older than
    18, an age past 70 (the game's own old age), past 150 with the Mortality Curve or past the Oldest Villager
    record's 3,276 years ask "at your own risk" first."""
    r = subprocess.run([str(dll_harness), "story"], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and "story:" in r.stdout, r.stdout + r.stderr


def test_the_page_fits_its_window(dll_harness):
    for mode in ("layout", "owned_layout"):
        r = subprocess.run([str(dll_harness), mode], capture_output=True, text=True, timeout=60)
        assert r.returncode == 0 and "layout:" in r.stdout, mode + r.stdout + r.stderr


def test_owned_upgrades_reads_the_ticks_and_no_changes_nothing(dll_harness):
    """Owned Upgrades (the owner, 2026-12-03): a tick box for every one-time upgrade, read from the executable; No
    changes nothing; Yes changes exactly the rows whose box differs, through the host's setOwned; a version 1 host
    greys the button out."""
    r = subprocess.run([str(dll_harness), "owned"], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and "owned: 18 rows" in r.stdout, r.stdout + r.stderr


def test_owned_upgrades_is_a_button_on_the_page_and_uses_the_stores_own_calls():
    owned = (DLL_SOURCE.parent / "owned_upgrades.inc").read_text(encoding="utf-8")
    assert '#include "owned_upgrades.inc"' in DLL
    assert 'ID_ST_OWNED, TRW(L"Owned Upgrades..."));' in DLL and "ShowOwnedUpgrades(dlg);" in DLL
    assert "EnableWindow(GetDlgItem(dlg, ID_ST_OWNED), OwnedAvailable());" in DLL
    assert "MB_YESNO | MB_ICONWARNING | MB_DEFBUTTON2" in owned
    text = block()
    set_owned = function(text, "static int __cdecl VF2StorySetOwned(int item, int on) {")
    for call in ("VF2ApplyVisibleSpecialUpgrade(item);", "VF2StoryTakeUpgrade(item);", "VF2RemoveOwnedUpgrade(item);",
                 "SaveCurrentGame();", "VF2HistoryQuiet(true);", "VF2HistoryQuiet(false);",
                 "VF2HistoryOwnedChange(item, owned, now);"):
        assert call in set_owned, call
    gen = GEN.read_text(encoding="utf-8")
    state = gen.split('extern "C" int __cdecl VF2StoryOwnedState(int item) {{', 1)[1].split("\n}}\n", 1)[0]
    assert "VF2StoreRowShowsActive(item)" in state and "VF2StockOwnershipActive(item)" in state
    assert "InventoryManager.HaveUpgrade((EInventoryItem)item)" in state
    take = gen.split('extern "C" void __cdecl VF2StoryTakeUpgrade(int item) {{', 1)[1].split("\n}}\n", 1)[0]
    assert "VF2SetStockOwnership(item, true);" in take and "VF2ActivateNativeRenovation(item);" in take
    assert "InventoryManager.TakeOne((EInventoryItem)item);" in take
    assert "(item == 0x115 ? 0x25AF8 : 0x25AFC)) = 1;" in take


# ===================================================================== the executable's C++, compiled and run
EXE_HARNESS = r'''
#include <initializer_list>
#include <stdio.h>
#include <string.h>
#include <wchar.h>
enum ECauseOfDeath { eCauseOfDeathNone = 0 };
// the game's own setters, as CVillagerState's code does them (VillagerState.obj): 1..100, health stores its cause
struct CVillagerState {
    int f[0x40];
    void SetHealth(int v, ECauseOfDeath cause) { if (v <= 0) { f[0x0C / 4] = 0; f[0x10 / 4] = cause; return; }
                                                f[0x0C / 4] = v > 100 ? 100 : v; f[0x10 / 4] = -1; }
    void SetHappiness(int v) { f[0x38 / 4] = v <= 0 ? 1 : v > 100 ? 100 : v; }
    void SetEnergy(int v) { f[0x34 / 4] = v <= 0 ? 1 : v > 100 ? 100 : v; }
    void SetHunger(int v) { f[0x40 / 4] = v <= 0 ? 1 : v > 100 ? 100 : v; }
};
enum ECareerType { eCareerNone = 0 };
struct CVillagerSkills { int career; ECareerType CareerType() { return career < 0 ? eCareerNone : (ECareerType)1; } };
struct CVillager { unsigned char raw[0x1BB88]; };   // the bio at +0x6A54, the active flag at +0x1BB84
static CVillager gVillagers[30];
static bool gExists[30];
static CVillagerState *VF2ResidentState(CVillager &v) { return reinterpret_cast<CVillagerState *>(v.raw + 0x6AF4); }
static const int kVF2VillagerStatMaximum = 100;
static const int kVF2ResidentSlotCount = 30;
// Custom Events' own callbacks (the block before this one), as the generator has them
static CVillager *VF2CustomEventsMember(int slot) {
    if (slot < 0 || slot >= kVF2ResidentSlotCount || !gExists[slot]) return 0;
    if (*reinterpret_cast<int *>(gVillagers[slot].raw + 0x6B00) <= 0) return 0;
    return &gVillagers[slot];
}
static int __cdecl VF2CustomEventsPeople(int *slots, int cap) {
    int n = 0;
    for (int slot = 0; slot < kVF2ResidentSlotCount && n < cap; ++slot)
        if (VF2CustomEventsMember(slot)) slots[n++] = slot;
    return n;
}
static const char *__cdecl VF2CustomEventsName(int slot) {
    CVillager *v = VF2CustomEventsMember(slot);
    return v ? reinterpret_cast<const char *>(v->raw) + 0x6A54 + 0x10 : 0;
}
static int VF2CustomEventsClamp(int value, int low, int high) { return value < low ? low : value > high ? high : value; }
// Add children (host version 3): the game's calls VF2StorySpawnChild makes, stood in. The Family Tree's record (its
// parents' places at +0x04 and +0xDC: valid +0x1A, household slot +0x28), its room, and its AddOffspring's answer.
enum EGender { eGenderMale = 0, eGenderFemale = 1 };
enum EAchievement { eAchievementNone = 0 };
static int gProgress[0x20];
struct CAchievement { void IncrementProgress(EAchievement a, int n) { gProgress[a] += n; } };
static CAchievement Achievement;
extern "C" volatile unsigned char gVF2UpTo28Children = 0;
static unsigned char gRecord[0x200];
static bool gHasFamily, gTreeTakes = true;
static int gRoom = 6, gOffspring, gOffspringSlot = -1;
struct CFamilyTree {
    struct SFamilyRecord;
    SFamilyRecord *GetCurrentFamily() { return gHasFamily ? (SFamilyRecord *)gRecord : 0; }
    int EmptyOffspringSlots() { return gRoom; }
    bool AddOffspring(CVillager const &v) {
        ++gOffspring; gOffspringSlot = (int)(&v - gVillagers);
        return gTreeTakes;
    }
};
static CFamilyTree FamilyTree;
// the twelve-argument call's arguments as they came, and the three-argument call's; a new child in the first free slot
static int gFull[9], gShort[3], gFullCalls, gShortCalls; static const char *gFullNames[2]; static bool gHouseFull;
static int gX, gY; static bool gAdopted;
static int NewChild(int gender, int age) {
    if (gHouseFull) return -1;
    for (int s = 0; s < kVF2ResidentSlotCount; ++s) {
        if (gExists[s]) continue;
        memset(gVillagers[s].raw, 0, sizeof gVillagers[s].raw);
        gExists[s] = true;
        gVillagers[s].raw[0x1BB84] = 1;
        *reinterpret_cast<int *>(gVillagers[s].raw + 0x6B00) = 100;
        *reinterpret_cast<int *>(gVillagers[s].raw + 0x6A54) = age;
        *reinterpret_cast<int *>(gVillagers[s].raw + 0x6A54 + 4) = gender;
        strcpy(reinterpret_cast<char *>(gVillagers[s].raw) + 0x6A54 + 0x10, "Random");
        return s;
    }
    return -1;
}
struct CVillagerManager {
    CVillager &GetVillager(int id) { return gVillagers[id]; }
    int const SpawnSpecificPeep(int seed, EGender gender, int age) {
        ++gShortCalls; gShort[0] = seed; gShort[1] = gender; gShort[2] = age;
        return NewChild(gender, age);
    }
    int const SpawnSpecificPeep(int seed, EGender gender, int age, const char *fatherName, const char *motherName,
                                int fatherBody, int fatherHead, int motherBody, int motherHead, int x, int y,
                                bool adopted) {
        ++gFullCalls;
        gFull[0] = seed; gFull[1] = gender; gFull[2] = age; gFullNames[0] = fatherName; gFullNames[1] = motherName;
        gFull[3] = fatherBody; gFull[4] = fatherHead; gFull[5] = motherBody; gFull[6] = motherHead;
        gX = x; gY = y; gAdopted = adopted;
        return NewChild(gender, age);
    }
};
static CVillagerManager VillagerManager;
// the companions' exports (vf2lastnames_b200.dll, vf2skin_b200.dll, vf2history_b200.dll), when loaded
static bool gCompanions = true;
static int gLastNameCalls, gLastName[4], gLastNameAt, gSkinCalls, gSkin[3], gArrivedCalls, gArrived[4];
static char gNameAtLastName[32];
static int __cdecl LastNamesSpawned(void *v, int adopted, int a, int b) {
    ++gLastNameCalls; gLastName[0] = (int)((CVillager *)v - gVillagers); gLastName[1] = adopted; gLastName[2] = a;
    gLastName[3] = b; gLastNameAt = gOffspring;
    strcpy(gNameAtLastName, reinterpret_cast<const char *>(v) + 0x6A54 + 0x10);
    return 1;
}
static int __cdecl SkinInherit(int slot, int a, int b) {
    ++gSkinCalls; gSkin[0] = slot; gSkin[1] = a; gSkin[2] = b; return 3;
}
static void __cdecl HistoryArrived(int slot, int how, int a, int b) {
    ++gArrivedCalls; gArrived[0] = slot; gArrived[1] = how; gArrived[2] = a; gArrived[3] = b;
}
static unsigned short gAskedModule[64];
static void *__stdcall GetModuleHandleW_(const unsigned short *name) {
    int n = 0; while ((gAskedModule[n] = name[n]) != 0 && n < 62) ++n;
    return gCompanions ? (void *)0x6000 : 0;
}
struct CMoney { double balance; void Adjust(float a, bool) { balance += a; } };
static CMoney Money = { 0 };
static int gSpends;
extern "C" void __fastcall VF2MoneyAdjustAndAward(CMoney *m, void *, float a, bool award) {
    ++gSpends; if (!award) m->Adjust(a, award);
}
struct theGameState { int saves; static theGameState *Get() { static theGameState s; return &s; }
                      void SaveCurrentGame() { ++saves; } };
extern "C" volatile unsigned char gVF2FreeGuaranteedCheats = 0;
extern "C" volatile unsigned char gVF2OlderVillagerMortality = 0;
extern "C" int __cdecl VF2ApplyPriceMultiplier(int price) { return price * 2; }   // a 2x price cheat
static bool gRevive = true, gPick = true, gCustom = false;
extern "C" bool __cdecl VF2ReviveRowAvailable() { return gRevive; }
extern "C" bool __cdecl VF2PickEventRowAvailable() { return gPick; }
extern "C" bool __cdecl VF2CustomEventsRowAvailable() { return gCustom; }
static int gBought; static double gMoneyAtPurchase;
extern "C" void __cdecl VF2PurchaseRevive() { gBought = 0x15C; gMoneyAtPurchase = Money.balance; }
extern "C" void __cdecl VF2PurchasePickEvent() { gBought = 0x15D; gMoneyAtPurchase = Money.balance; }
extern "C" void __cdecl VF2PurchaseCustomEvent() { gBought = 0x15E; gMoneyAtPurchase = Money.balance; }
// the Family History log's purchase records (VF2PurchaseLog, with Pick an Event): how many, and the last one
enum { kVF2PurchaseCancelled = 0, kVF2PurchaseRefused = 1, kVF2PurchaseRefunded = 2 };
static int gPurchaseRecords, gPurchaseWhat, gPurchasePrice, gPurchaseBack;
static const char *gPurchaseItem, *gPurchaseHow;
static void VF2PurchaseLog(int what, const char *item, const char *, int, int price, int back, const char *how) {
    ++gPurchaseRecords; gPurchaseWhat = what; gPurchaseItem = item; gPurchasePrice = price; gPurchaseBack = back;
    gPurchaseHow = how;
}
// the Windows calls the loader makes
static unsigned short gLoaded[512];
static unsigned long __stdcall GetModuleFileNameW_(void *, unsigned short *out, unsigned long cap) {
    const char *exe = "C:\\Games\\VF2\\Virtual Families 2.exe";
    unsigned long n = 0;
    for (; exe[n] && n + 1 < cap; ++n) out[n] = (unsigned short)exe[n];
    out[n] = 0;
    return n;
}
static void *__stdcall LoadLibraryW_(const unsigned short *path) {
    int n = 0; while ((gLoaded[n] = path[n]) != 0 && n < 510) ++n;
    return (void *)0x5000;
}
struct VF2StoryHost;
static const VF2StoryHost *gGotHost;
static int gShowAnswer;
static int __cdecl Startup(const VF2StoryHost *host) { gGotHost = host; return 1; }
static int __cdecl Show() { return gShowAnswer; }
static void *__stdcall GetProcAddress_(void *, const char *name) {
    if (!strcmp(name, "B200Story_Startup")) return (void *)Startup;
    if (!strcmp(name, "B200Story_Show")) return (void *)Show;
    if (!strcmp(name, "B200LastNames_Spawned")) return (void *)LastNamesSpawned;
    if (!strcmp(name, "B200Skin_ToneInherit")) return (void *)SkinInherit;
    if (!strcmp(name, "B200History_Arrived")) return (void *)HistoryArrived;
    return 0;
}
// Owned Upgrades: the store's calls the host's setOwned makes (the later helper block's, stood in)
static int gStock[0x200]; static float gRate = 0.01f; static int gApplied, gTaken, gRemoved;
extern "C" int __cdecl VF2StoryOwnedState(int item) {
    if (item == 0x117) return gRate > 0.1001f ? 1 : 0;
    return item >= 0 && item < 0x200 ? gStock[item] : -1;
}
// the Family History calls (defined with the store rows' records): quiet while a Special Upgrade is bought until owned
static bool gQuiet; static int gQuietApplied, gRecords, gRecordItem, gRecordWas, gRecordNow;
static void VF2HistoryQuiet(bool quiet);
static void VF2HistoryOwnedChange(int item, int was, int now);
extern "C" void __cdecl VF2ApplyVisibleSpecialUpgrade(int item) {
    ++gApplied;
    if (gQuiet) ++gQuietApplied;
    if (item != 0x117) { gStock[item] = !gStock[item]; return; }
    if (gRate > 0.1001f) { gRate = 0.01f; return; }
    gRate += 0.02f; if (gRate > 0.11f) gRate = 0.11f;
}
extern "C" void __cdecl VF2StoryTakeUpgrade(int item) { gTaken = item; gStock[item] = 1; }
extern "C" bool __cdecl VF2RemoveOwnedUpgrade(int item) { gRemoved = item; gStock[item] = 0; return true; }
#define GetModuleFileNameW GetModuleFileNameW_
#define LoadLibraryW LoadLibraryW_
#define GetProcAddress GetProcAddress_
#define GetModuleHandleW GetModuleHandleW_
'''

EXE_MAIN = r'''
static void VF2HistoryQuiet(bool quiet) { gQuiet = quiet; }
static void VF2HistoryOwnedChange(int item, int was, int now) {
    ++gRecords; gRecordItem = item; gRecordWas = was; gRecordNow = now;
}
static int failures;
#define CHECK(x) do { if (!(x)) { printf("FAIL %s\n", #x); ++failures; } } while (0)
static int *Field(int slot, int off) { return reinterpret_cast<int *>(gVillagers[slot].raw + off); }
static void Reset(double money, int answer) {
    Money.balance = money; gShowAnswer = answer; gBought = 0; gSpends = 0; gMoneyAtPurchase = -1;
}
int main() {
    // three at home: slot 0 a grown-up with a career, slot 3 a pregnant mother, slot 5 a child; slot 7 has died
    for (int s : { 0, 3, 5, 7 }) gExists[s] = true;
    *Field(0, 0x6A54) = 30 * 20; *Field(3, 0x6A54) = 25 * 20; *Field(5, 0x6A54) = 9 * 20;
    for (int s : { 0, 3, 5 }) *Field(s, 0x6B00) = 50;
    *Field(7, 0x6B00) = 0;
    *Field(0, 0x6B8C) = 4; *Field(3, 0x6B8C) = 0x30; *Field(5, 0x6B8C) = -1;
    *Field(3, 0x6AF4 + 0x24) = 560;
    strcpy(reinterpret_cast<char *>(gVillagers[0].raw) + 0x6A54 + 0x10, "Zo\xc3\xab");
    VF2LoadStoryDll();
    CHECK(gGotHost == (const VF2StoryHost *)&gVF2StoryHost && VF2StoryRowAvailable() == __CHEAT__);
    wchar_t path[512]; int n = 0; while ((path[n] = gLoaded[n]) != 0) ++n;
    CHECK(wcscmp(path, L"C:\\Games\\VF2\\Virtual Families 2 Patcher Files\\vf2story_b200.dll") == 0);
    const VF2StoryHost &h = gVF2StoryHost;
    int slots[30];
    CHECK(h.people(slots, 30) == 3 && slots[0] == 0 && slots[1] == 3 && slots[2] == 5);
    CHECK(strcmp(h.name(0), "Zo\xc3\xab") == 0 && h.name(7) == 0);
    CHECK(h.value(0, 0) == 600 && h.value(5, 0) == 180 && h.value(0, 1) == 50);
    CHECK(h.value(0, 5) == 1 && h.value(5, 5) == 0 && h.value(3, 6) == 1 && h.value(0, 6) == 0);
    CHECK(h.value(7, 1) == 0 && h.value(99, 0) == 0);                      // gone: nothing is read
    // writes: the age as Set Age to 18 writes it, the bars through the setters, kept within 1..100
    h.set(5, 0, 2000000000); CHECK(*Field(5, 0x6A54) == 2000000000);
    h.set(5, 0, -5); CHECK(*Field(5, 0x6A54) == 2000000000);               // never a negative age
    // health 0 (the owner, 2026-12-03; the DLL asked Yes / No): the game's own SetHealth(0, -1 Unknown), nothing more
    h.set(0, 1, 0); CHECK(*Field(0, 0x6B00) == 0 && *Field(0, 0x6AF4 + 0x10) == -1);
    CHECK(h.people(slots, 30) == 2 && slots[0] == 3);                       // the game's mark of a death: not at home
    h.set(0, 1, 50); CHECK(*Field(0, 0x6B00) == 0);                         // the dead are never touched
    *Field(0, 0x6B00) = 50; *Field(0, 0x6AF4 + 0x10) = -1;                  // back, for the cases below
    h.set(0, 1, 77); CHECK(*Field(0, 0x6B00) == 77 && *Field(0, 0x6AF4 + 0x10) == -1);
    // happiness and energy 0 (the owner, 2026-12-07; the DLL asked OK / Cancel): written into the fields themselves
    h.set(0, 2, 0); CHECK(*Field(0, 0x6AF4 + 0x38) == 0 && h.value(0, 2) == 0);
    h.set(0, 3, 0); CHECK(*Field(0, 0x6AF4 + 0x34) == 0 && h.value(0, 3) == 0);
    h.set(0, 2, 1); CHECK(*Field(0, 0x6AF4 + 0x38) == 1);                    // 1 and up: the setters, as before
    h.set(0, 2, -3); CHECK(*Field(0, 0x6AF4 + 0x38) == 1);                   // never below 0
    h.set(0, 2, 150); CHECK(*Field(0, 0x6AF4 + 0x38) == 100);
    h.set(0, 3, 42); CHECK(*Field(0, 0x6AF4 + 0x34) == 42);
    h.set(0, 4, 1); CHECK(*Field(0, 0x6AF4 + 0x40) == 1);
    h.set(0, 4, 100); CHECK(*Field(0, 0x6AF4 + 0x40) == 100);
    h.set(7, 1, 100); CHECK(*Field(7, 0x6B00) == 0);                        // the dead are never touched
    // the settings
    CHECK(h.setting(0) == 0 && h.setting(1) == 0);
    gVF2OlderVillagerMortality = 1; gVF2FreeGuaranteedCheats = 1;
    CHECK(h.setting(0) == 1 && h.setting(1) == 1);
    gVF2OlderVillagerMortality = 0; gVF2FreeGuaranteedCheats = 0;
    // the rows' prices: the row's own price through the price cheats, -1 while not listed
    CHECK(h.rowPrice(0) == 50000 && h.rowPrice(1) == 4000 && h.rowPrice(2) == -1 && h.rowPrice(3) == -1);
    gVF2FreeGuaranteedCheats = 1;
    CHECK(h.rowPrice(0) == 0 && h.rowPrice(1) == 0 && h.rowPrice(2) == -1);
    gVF2FreeGuaranteedCheats = 0;
    Money.balance = 1234.9; CHECK(h.money() == 1234);
    Money.balance = -5; CHECK(h.money() == 0);
    // the purchase: the page closed, nothing bought
    Reset(100000, 0);
    VF2PurchaseStory();
    CHECK(gBought == 0 && Money.balance == 100000 && gSpends == 0);
    // Pick an Event: paid through the store's money call before its own purchase runs
    Reset(100000, 2);
    VF2PurchaseStory();
    CHECK(gBought == 0x15D && gMoneyAtPurchase == 96000 && Money.balance == 96000 && gSpends == 1);
    // Revive
    Reset(100000, 1);
    VF2PurchaseStory();
    CHECK(gBought == 0x15C && Money.balance == 50000);
    // a row not listed is never bought
    Reset(100000, 3);
    VF2PurchaseStory();
    CHECK(gBought == 0 && Money.balance == 100000);
    // a price the family cannot pay buys nothing
    // (without Cheat Upgrades built no page is shown: nothing is bought and nothing is logged)
    CHECK(gPurchaseRecords == (gVF2StoryModule ? 1 : 0));                  // the row not listed: refused, logged
    Reset(3999, 2);
    VF2PurchaseStory();
    CHECK(gBought == 0 && Money.balance == 3999 && gSpends == 0);
    CHECK(!gVF2StoryModule || (gPurchaseRecords == 2 && gPurchaseWhat == kVF2PurchaseRefused
                               && !strcmp(gPurchaseItem, "Pick an Event") && gPurchasePrice == 4000
                               && gPurchaseBack == 0 && !strcmp(gPurchaseHow, "not enough money")));
    // free: nothing paid, the row still bought
    gVF2FreeGuaranteedCheats = 1;
    Reset(0, 1);
    VF2PurchaseStory();
    CHECK(gBought == 0x15C && Money.balance == 0 && gSpends == 0);
    gVF2FreeGuaranteedCheats = 0;
    // an answer the DLL never gives buys nothing
    Reset(100000, 9);
    VF2PurchaseStory();
    CHECK(gBought == 0 && Money.balance == 100000);
    CHECK(theGameState::Get()->saves == 7);                                // every purchase saves
    // Owned Upgrades (host version 2): each change the store's own way, then a save; no change, no call
    int savesBefore = theGameState::Get()->saves;
    for (int i = 0; i < 0x200; ++i) gStock[i] = -1;
    for (int item : { 0xE4, 0x158, 0x115, 0x118 }) gStock[item] = 0;
    CHECK(h.version == 3 && h.owned == VF2StoryOwned && h.setOwned == VF2StorySetOwned);
    CHECK(h.owned(0x117) == 0 && h.setOwned(0x117, 1) == 1 && gApplied == 5 && gRate > 0.1001f);   // 1% to 11%
    // the Family History (the owner, 2026-12-06): the five purchases quiet, then one record for the change
    CHECK(gQuietApplied == 5 && !gQuiet && gRecords == 1 && gRecordItem == 0x117 && gRecordWas == 0 && gRecordNow == 1);
    CHECK(h.setOwned(0x117, 1) == 1 && gApplied == 5 && gRecords == 1);    // already owned: nothing, no record
    CHECK(h.setOwned(0x117, 0) == 0 && gApplied == 6 && gRate < 0.0101f);  // removed to 1%
    CHECK(gRecords == 2 && gRecordWas == 1 && gRecordNow == 0);
    CHECK(h.setOwned(0x118, 1) == 1 && gApplied == 7 && gTaken == 0);      // a Special Upgrade by its own purchase
    CHECK(h.setOwned(0xE4, 1) == 1 && gTaken == 0xE4 && gRemoved == 0);
    CHECK(h.setOwned(0xE4, 0) == 0 && gRemoved == 0xE4);
    CHECK(h.setOwned(0x158, 1) == 1 && gTaken == 0x158);
    CHECK(gRecords == 6 && gRecordItem == 0x158 && gRecordNow == 1 && gQuietApplied == 7);   // one record a change
    CHECK(h.setOwned(0x115, 0) == 0 && gRemoved == 0xE4 && gRecords == 6);  // already off: nothing, no record
    CHECK(h.setOwned(0x300, 1) == -1 && h.owned(0x300) == -1 && gTaken == 0x158);   // not in this executable
    CHECK(theGameState::Get()->saves == savesBefore + 6);                            // one save a change (six)
    // Add children (host version 3, the owner's item #12): Virtual Families 1's checks in its order, then the child
    CHECK(h.spawnChild == VF2StorySpawnChild);
    for (int s = 0; s < 30; ++s) gExists[s] = false;
    gExists[0] = gExists[3] = true;                                        // the couple: slot 0 a man, slot 3 a woman
    *Field(0, 0x6B00) = 50; *Field(3, 0x6B00) = 50;
    *Field(0, 0x6A54 + 4) = 0; *Field(3, 0x6A54 + 4) = 1;
    *Field(0, 0x6A54 + 0x2C) = 3; *Field(0, 0x6A54 + 0x30) = 4;            // his head and body
    *Field(3, 0x6A54 + 0x2C) = 7; *Field(3, 0x6A54 + 0x30) = 8;            // hers
    *Field(3, 0x6A54 + 0x0C) = 0x1234;                                     // her name seed
    strcpy(reinterpret_cast<char *>(gVillagers[3].raw) + 0x6A54 + 0x10, "Ann");
    gRecord[0x04 + 0x1A] = 1; *reinterpret_cast<int *>(gRecord + 0x04 + 0x28) = 0;
    gRecord[0xDC + 0x1A] = 1; *reinterpret_cast<int *>(gRecord + 0xDC + 0x28) = 3;
    int savesNow = theGameState::Get()->saves;
    CHECK(h.spawnChild(0, 0, 100, "") == 1 && gFullCalls == 0 && gShortCalls == 0);         // no family yet
    gHasFamily = true; gRoom = 0;
    CHECK(h.spawnChild(0, 0, 100, "") == 2 && h.spawnChild(1, 0, 100, "") == 2);           // six children
    gVF2UpTo28Children = 1;
    CHECK(h.spawnChild(0, 0, 100, "") == 3 && h.spawnChild(1, 1, 100, "") == 3);           // 28 children
    gVF2UpTo28Children = 0; gRoom = 2;
    CHECK(h.spawnChild(0, 0, 39, "") == 4 && h.spawnChild(1, 0, 261, "") == 4 && h.spawnChild(0, 0, 0, "") == 4);
    *reinterpret_cast<int *>(gRecord + 0x04 + 0x28) = -1;                 // he has died (the tree's -1) ...
    *Field(3, 0x6B00) = 0;                                                 // ... and she is at health 0
    CHECK(h.spawnChild(0, 1, 100, "") == 5 && gFullCalls == 0);            // no parent in the house
    gHouseFull = true;
    CHECK(h.spawnChild(1, 1, 100, "") == 6 && gShortCalls == 1);           // an outside child needs no parent
    gHouseFull = false;
    CHECK(gOffspring == 0 && gLastNameCalls == 0 && gArrivedCalls == 0 && gSkinCalls == 0);
    // the couple's own child, a girl of 5 named Zoe: the twelve-argument call as Impregnate makes it
    *reinterpret_cast<int *>(gRecord + 0x04 + 0x28) = 0; *Field(3, 0x6B00) = 50;
    CHECK(h.spawnChild(0, 1, 100, "Zoe") == 0);
    int child = gOffspringSlot;
    CHECK(gFullCalls == 1 && child == 1 && gOffspring == 1 && gExists[1]);
    CHECK(gFull[0] == 0x1234 && gFull[1] == 1 && gFull[2] == 100 && gFull[3] == 4 && gFull[4] == 3 && gFull[5] == 8
          && gFull[6] == 7 && gX == 0 && gY == 0 && !gAdopted);
    CHECK(gFullNames[0] == reinterpret_cast<char *>(gVillagers[0].raw) + 0x6A54 + 0x10
          && gFullNames[1] == reinterpret_cast<char *>(gVillagers[3].raw) + 0x6A54 + 0x10);
    CHECK(!strcmp(reinterpret_cast<char *>(gVillagers[1].raw) + 0x6A54 + 0x10, "Zoe"));
    CHECK(gLastNameCalls == 1 && gLastName[0] == 1 && gLastName[1] == 0 && gLastName[2] == 0 && gLastName[3] == 3
          && gLastNameAt == 0 && !strcmp(gNameAtLastName, "Zoe"));      // before AddOffspring, the name already in
    CHECK(gSkinCalls == 1 && gSkin[0] == 1 && gSkin[1] == 0 && gSkin[2] == 3);
    CHECK(gArrivedCalls == 1 && gArrived[0] == 1 && gArrived[1] == 1 && gArrived[2] == 0 && gArrived[3] == 3);
    CHECK(gProgress[0x0C] == 0 && gProgress[0x0D] == 0);                   // not an adoption
    // the parents in the other order (the record's first place hers): he is still the father
    *reinterpret_cast<int *>(gRecord + 0x04 + 0x28) = 3; *reinterpret_cast<int *>(gRecord + 0xDC + 0x28) = 0;
    CHECK(h.spawnChild(0, 0, 260, "") == 0 && gFull[0] == 0x1234 && gFull[3] == 4 && gFull[4] == 3 && gFull[5] == 8
          && gFull[6] == 7 && gSkin[1] == 0 && gSkin[2] == 3 && gArrived[2] == 0 && gArrived[3] == 3);
    CHECK(!strcmp(reinterpret_cast<char *>(gVillagers[2].raw) + 0x6A54 + 0x10, "Random"));   // no name: the game's
    // one parent in the house stands for both (her place empty)
    gRecord[0x04 + 0x1A] = 0;
    CHECK(h.spawnChild(0, 0, 40, "") == 0 && gFull[0] == 0 && gFull[3] == 4 && gFull[5] == 4 && gFull[4] == 3
          && gFull[6] == 3 && gSkin[1] == 0 && gSkin[2] == 0 && gLastName[2] == 0 && gLastName[3] == 0);
    gRecord[0x04 + 0x1A] = 1;
    // an outside child, adopted: the three-argument call (seed 1), no parents, the achievements' progress
    CHECK(h.spawnChild(1, 0, 13 * 20, "A twenty-four byte name!!") == 0);
    child = gOffspringSlot;
    CHECK(gShortCalls == 2 && gShort[0] == 1 && gShort[1] == 0 && gShort[2] == 260 && gFullCalls == 3);
    CHECK(!strcmp(reinterpret_cast<char *>(gVillagers[child].raw) + 0x6A54 + 0x10, "A twenty-four byte name!"));
    CHECK(gLastName[0] == child && gLastName[1] == 1 && gLastName[2] == -1 && gLastName[3] == -1);
    CHECK(gSkinCalls == 3 && gArrived[0] == child && gArrived[1] == 2 && gArrived[2] == -1 && gArrived[3] == -1);
    CHECK(gProgress[0x0C] == 1 && gProgress[0x0D] == 1);
    // the Family Tree refuses: the spawn undone, as VF2AdoptRandomChildChoice undoes it; nothing logged or counted
    gTreeTakes = false;
    int arrivedBefore = gArrivedCalls;
    CHECK(h.spawnChild(1, 1, 100, "") == 2);
    CHECK(gVillagers[gOffspringSlot].raw[0x1BB84] == 0 && gArrivedCalls == arrivedBefore && gProgress[0x0C] == 1);
    gTreeTakes = true;
    // without the companions loaded: the child all the same, nothing asked of them
    gCompanions = false; gLastNameCalls = gSkinCalls = gArrivedCalls = 0;
    CHECK(h.spawnChild(0, 0, 100, "") == 0 && gLastNameCalls == 0 && gSkinCalls == 0 && gArrivedCalls == 0);
    CHECK(theGameState::Get()->saves == savesNow);                         // the page's closing saves, not each child
    printf("== %d failure(s) ==\n", failures);
    return failures;
}
'''


@pytest.fixture(scope="module", params=["true", "false"])
def exe_harness(request, tmp_path_factory):
    tmp = tmp_path_factory.mktemp(f"story_exe_{request.param}")
    text = block()
    for key, value in (("__VF2_CHEAT_UPGRADES_BUILT__", request.param), ("__VF2_REVIVE_ITEM_ID__", "0x15c"),
                       ("__VF2_PICK_EVENT_ITEM_ID__", "0x15d"), ("__VF2_CUSTOM_EVENTS_ITEM_ID__", "0x15e"),
                       ("__VF2_REVIVE_PRICE__", "25000"), ("__VF2_PICK_EVENT_PRICE__", "2000"),
                       ("__VF2_CUSTOM_EVENTS_PRICE__", "2000"),
                       ("__VF2_STORY_RELATIVE_PATH__", "Virtual Families 2 Patcher Files\\\\vf2story_b200.dll")):
        text = text.replace(key, value)
    assert not re.findall(r"__VF2_[A-Z0-9_]+__", text)
    main = EXE_MAIN.replace("__CHEAT__", request.param)
    if request.param == "false":
        # without Cheat Upgrades built the wrapper never calls the loader and the row is never listed
        main = main.replace("VF2LoadStoryDll();\n", "VF2LoadStoryDll();\n    gVF2StoryModule = 0;\n", 1)
    return _build(tmp, EXE_HARNESS + text + main, "story_exe",
                  "/wd4100 /wd4505 /wd4127 /D_CRT_SECURE_NO_WARNINGS"), request.param


def test_the_executables_story_code_runs(exe_harness):
    exe, cheat = exe_harness
    r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
    if cheat == "true":
        assert r.returncode == 0 and "== 0 failure(s) ==" in r.stdout, r.stdout + r.stderr
    else:
        # the row is not listed without Cheat Upgrades built; the purchase then shows no page and buys nothing
        # (the harness's checks pass but the three that expect a row bought)
        fails = [line for line in r.stdout.splitlines() if line.startswith("FAIL")]
        assert r.returncode == 3 and len(fails) == 3 and all(" gBought == 0x15" in f for f in fails), r.stdout


def test_happiness_and_energy_zero_ask_first_and_the_page_says_what_zero_does():
    """The owner (2026-12-07): "allow us to set these values to 0 for both games. and use vv's dialog etc". 0 asks with
    StoryRisk (OK / Cancel, Cancel the default) before anything is written; the boxes say 0-100; a warning line under
    the boxes (VV's Custom Island Event dialog has one under its Health box) says what 0 does."""
    text = joined(DLL)
    assert "{ 0, 100 },            // happiness" in DLL and "{ 0, 100 },            // energy" in DLL
    assert 'TRW(L"Happiness (0-100):")' in text and 'TRW(L"Energy (0-100):")' in text
    assert "(1-100)" not in DLL
    assert ('TRW(L"Warning: health 0 is how the game marks a death (it asks Yes / No first). Happiness or energy 0 '
            'asks first; the game raises them again.")') in text
    setter = function(DLL, "static void SetStoryValues(HWND dlg) {")
    # only health asks Yes / No; happiness and energy go through StoryRisk's OK / Cancel
    assert ("if (verdict == STORY_RISK && !(f == SF_HEALTH ? StoryHealthZero(dlg, why) : StoryRisk(dlg, why))) "
            "return;") in setter
