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
    within 1..100, health 0..100 (0, the game's own mark of a death, through SetHealth with cause -1), and nothing
    else."""
    sets = function(block(), "static void __cdecl VF2StorySet(int slot, int field, int value) {")
    assert "*reinterpret_cast<int *>(reinterpret_cast<unsigned char *>(villager) + 0x6A54) = value;" in sets
    assert "if (value == 0) state->SetHealth(0, static_cast<ECauseOfDeath>(-1));" in sets
    assert "else state->SetHealth(VF2CustomEventsClamp(value, 1, kVF2VillagerStatMaximum), eCauseOfDeathNone);" in sets
    assert "state->SetHappiness(VF2CustomEventsClamp(value, 1, kVF2VillagerStatMaximum));" in sets
    assert "state->SetEnergy(VF2CustomEventsClamp(value, 1, kVF2VillagerStatMaximum));" in sets
    assert "state->SetHunger(VF2CustomEventsClamp(value, 1, 100));" in sets
    # the age is the only field written directly (the other two are the villager and its state)
    assert len(re.findall(r"[^=<>!]=[^=]", sets)) == 3 and ") = value;" in sets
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
        { SF_HAPPY, 0, &adult, STORY_REFUSE, "happiness 0 (SetHappiness keeps 1 or more)" },
        { SF_HAPPY, 1, &adult, STORY_OK, "happiness 1" }, { SF_HAPPY, 100, &adult, STORY_OK, "happiness 100" },
        { SF_HAPPY, 101, &adult, STORY_REFUSE, "happiness 101" },
        { SF_ENERGY, 0, &adult, STORY_REFUSE, "energy 0 (SetEnergy keeps 1 or more)" },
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

// The page's controls: inside the window, and no two (but the group boxes) on top of each other.
static int Layout() {
    const BYTE *p = (const BYTE *)StoryTemplate().Get();
    const DLGTEMPLATE *t = (const DLGTEMPLATE *)p;
    int count = t->cdit, w = t->cx, h = t->cy;
    const WORD *q = (const WORD *)(p + sizeof(DLGTEMPLATE));
    q += 2;                                   // menu, class
    while (*q++) {}                           // title
    ++q;                                      // point size
    while (*q++) {}                           // font
    struct R { int x, y, cx, cy; DWORD style; WORD cls; } r[64];
    for (int i = 0; i < count && i < 64; ++i) {
        if (((const BYTE *)q - p) % 4) ++q;
        const DLGITEMTEMPLATE *it = (const DLGITEMTEMPLATE *)q;
        r[i].x = it->x; r[i].y = it->y; r[i].cx = it->cx; r[i].cy = it->cy; r[i].style = it->style;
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
        }
    printf("layout: %d controls\n", count);
    return gFail ? 1 : 0;
}

int main(int argc, char **argv) {
    gModule = GetModuleHandleW(0);
    const char *mode = argc > 1 ? argv[1] : "";
    if (!strcmp(mode, "story")) return Story();
    if (!strcmp(mode, "layout")) return Layout();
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


def test_story_check_keeps_the_games_ranges_and_asks_before_risks(dll_harness):
    """Health 0-100 (0, the game's mark of a death, asks Yes / No first), happiness and energy 1-100 (the setters
    keep them at 1 or more), Fed 0-99 (hunger 1-100), age 0 to 100,000,000 years; a grown-up made a child, a child made older than
    18, an age past 70 (the game's own old age), past 150 with the Mortality Curve or past the Oldest Villager
    record's 3,276 years ask "at your own risk" first."""
    r = subprocess.run([str(dll_harness), "story"], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and "story:" in r.stdout, r.stdout + r.stderr


def test_the_page_fits_its_window(dll_harness):
    r = subprocess.run([str(dll_harness), "layout"], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and "layout:" in r.stdout, r.stdout + r.stderr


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
struct CVillager { unsigned char raw[0x6C00]; };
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
    return 0;
}
#define GetModuleFileNameW GetModuleFileNameW_
#define LoadLibraryW LoadLibraryW_
#define GetProcAddress GetProcAddress_
'''

EXE_MAIN = r'''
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
    h.set(0, 2, 0); CHECK(*Field(0, 0x6AF4 + 0x38) == 1);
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
    Reset(3999, 2);
    VF2PurchaseStory();
    CHECK(gBought == 0 && Money.balance == 3999 && gSpends == 0);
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
