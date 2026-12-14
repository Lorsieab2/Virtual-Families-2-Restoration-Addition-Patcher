"""Cheat Upgrades in the Family History log (the owner, 2026-12-06, every Virtual Villagers and Virtual Families game:
"everything is important and must be logged for everything"). The executable writes, through vf2history_b200.dll when
it is loaded (B200History_Cheat / B200History_Values, the native side's exports):

* one Cheat record per store row clicked that changed something (VF2ApplyVisibleSpecialUpgrade): the row's English
  name, the family member it acted on (the Details screen's) or -1, and old -> new where the game keeps the value;
  nothing when nothing changed; Divorce Spouse none (the DLL's own Divorce record covers it);
* Set Age to 18: a Values record (age, health, happiness, energy, fed, before and after);
* Owned Upgrades (the Story page): one Cheat record per upgrade changed, never one per purchase the Brokerage Account
  takes to be owned;
* Story's "Set these values" is logged by the Story DLL itself (b200story.cpp), never here, so it is never twice.

Without the DLL, or with one that lacks the export, nothing is written and nothing else changes.

* always: the generator's code and the names table;
* with Visual Studio (VF2_VCVARS32): the history helpers (cut from the generator) compiled against stand-ins of
  Windows' GetModuleHandleW / GetProcAddress (/W4 /WX) and run.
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
GEN = ROOT / "work" / "patch_mobile_furniture_pack.py"


def gen_text() -> str:
    return GEN.read_text(encoding="utf-8").replace("\r\n", "\n")


def function(text: str, head: str) -> str:
    body = text[text.index(head):]
    return body[:body.index("\n}\n") + 3]


def helpers() -> str:
    """The history helpers, from their first comment to the end of VF2HistoryOwnedChange."""
    gen = gen_text()
    start = gen.index("// Family History records for the patcher's own changes")
    end = gen.index("static void VF2HistoryOwnedChange(int item, int was, int now) {", start)
    return gen[start:end] + function(gen[end:], "static void VF2HistoryOwnedChange(int item, int was, int now) {")


# ===================================================================== always
def test_every_cheat_row_has_its_store_name_but_divorce():
    import patch_mobile_furniture_pack as G
    table = G.cheat_log_names_cpp()
    for item in G.CHEAT_UPGRADE_ITEMS:
        line = f'    {{ {item["item_id"]:#x}, L"{item["name"]}" }},'
        assert (line in table) == (item["item_id"] != G.DIVORCE_SPOUSE_ITEM_ID), item["name"]
    for item_id, name in {0x117: "Brokerage Account", 0x11A: "Lucky Rock", 0xE6: "2nd Bathroom",
                          0x115: "On Call Maid Service"}.items():
        assert f'    {{ {item_id:#x}, L"{name}" }},' in table
    assert table.isascii()                                           # the helper file is written as ASCII
    assert "case " not in table         # a store effect's switch is found by its first "case <item>:" line
    assert '.replace("__VF2_CHEAT_LOG_NAMES__", cheat_log_names_cpp())' in gen_text()


def test_no_logging_helper_has_a_case_line_of_a_store_item():
    # work/test_special_upgrades_release_parity.py finds a row's effect by the first "case 0x<item>:" in the file, so
    # the logging helpers that come before VF2ApplyVisibleSpecialUpgrade read their rows from tables and ifs.
    gen = gen_text()
    start = gen.index("// Family History records for the patcher's own changes")
    end = gen.index('extern "C" void __cdecl VF2ApplyVisibleSpecialUpgrade(int itemId) {', start)
    assert "case 0x" not in gen[start:end]


def test_the_store_row_reads_first_and_writes_after_the_save():
    apply = function(gen_text(), 'extern "C" void __cdecl VF2ApplyVisibleSpecialUpgrade(int itemId) {')
    assert apply.index("VF2CheatLogRead(itemId, logBefore);") < apply.index("switch (itemId) {")
    tail = apply[apply.rindex("theGameState::Get()->SaveCurrentGame();"):]
    assert "VF2HistoryValues(logSlot, VF2CheatLogName(0x15A), oldValues, newValues);" in tail
    assert "VF2CheatLogWrite(itemId, logBefore, logSlot);" in tail
    # a row that returns early (nothing happened: No on Set Age to 18, a full like list, no spouse) writes nothing
    for early in ("if (!VF2ConfirmSelectedVillagerAge18()) return;", "if (!VF2AddSelectedVillagerLike(0x1D)) return;",
                  "if (!VF2DivorceSpouse()) return;"):
        assert early in apply
    # Force Marriage Email with no one to propose: nothing queued, no record
    marriage = apply[apply.index("case 0x132:"):apply.index("case 0x14C:")]
    assert "logged = false;" in marriage
    # the renovation styles return before anything is read: a look chosen, not a cheat
    assert apply.index("if (VF2ApplyMobileRenovationStyle(itemId)) return;") < apply.index("VF2CheatLogRead(")


def test_nothing_changed_writes_nothing_and_quiet_writes_nothing():
    write = function(gen_text(), "static void VF2CheatLogWrite(int itemId, const VF2CheatLogState &before, int slot) {")
    assert "if (!what || gVF2HistoryQuiet) return;" in write
    assert "if (before.value == after.value) return;" in write
    assert "if (!any) return;" in write                                  # the bars: no one's changed
    owned = function(gen_text(), "static int __cdecl VF2StorySetOwned(int item, int on) {")
    assert owned.index("VF2HistoryQuiet(true);") < owned.index("VF2ApplyVisibleSpecialUpgrade(item);")
    assert owned.index("VF2HistoryQuiet(false);") < owned.index("VF2HistoryOwnedChange(item, owned, now);")


def test_story_set_values_is_logged_by_the_story_dll_never_here():
    story_set = function(gen_text(), "static void __cdecl VF2StorySet(int slot, int field, int value) {")
    assert "History" not in story_set


def test_heal_cure_and_the_collection_rows_stay_free():
    """The owner (2026-12-13, upgrade-menu batch A #23): Full Heal / Cure All and Complete / Reset All Collections stay
    free. Their store rows cost $0, and no price cheat or the Prices slider can make $0 anything else: the multiplier
    applies only to a price above 0, and the slider's scale returns a price of 0 or less unchanged."""
    import patch_mobile_furniture_pack as G
    rows = {item["item_id"]: item for item in G.CHEAT_UPGRADE_ITEMS}
    for item_id, name in {0x153: "Clear All Illnesses", 0x157: "Max out Health Bar",
                          0x126: "Reset all collections", 0x127: "Complete all collections"}.items():
        assert rows[item_id]["name"] == name and rows[item_id]["price"] == 0, name
    for item_id in G.WELLBEING_CHEAT_ITEM_IDS:                       # the other bars too (happiness, energy, fed)
        assert rows[item_id]["price"] == 0
    gen = gen_text()
    start = gen.index('extern "C" int __cdecl VF2ApplyPriceMultiplier(int price) {{')
    multiplier = gen[start:gen.index("\n}}\n", start)]                # an f-string block: its braces are doubled
    assert "if (price > 0 && multiplier != 1) {{" in multiplier
    assert multiplier.endswith("    return VF2SliderScalePrice(price);")
    sliders = (ROOT / "src" / "vf2_difficulty_sliders.py").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert "static int vf2s_scale_round(int x, unsigned int t) {\n    unsigned __int64 w;\n    if (x <= 0) return x;" in sliders
    assert "return t == VF2S_ONE ? price : vf2s_scale_round(price, t);" in sliders


# ===================================================================== the helpers, compiled and run
HARNESS = r'''
#include <stdio.h>
#include <string.h>
#include <wchar.h>
static int gHaveDll = 1, gHaveCheat = 1, gHaveValues = 1, gHaveLogName = 1;
static int gCheats, gValues, gSlot;
static wchar_t gWhat[256], gDetail[1024], gHow[256];
static int gOld[5], gNew[5];
static void __cdecl Cheat(int slot, const wchar_t *what, const wchar_t *detail) {
    ++gCheats; gSlot = slot; wcsncpy(gWhat, what, 255); wcsncpy(gDetail, detail, 1023);
}
static void __cdecl Values(int slot, const wchar_t *how, const int *o, const int *n) {
    ++gValues; gSlot = slot; wcsncpy(gHow, how, 255); memcpy(gOld, o, sizeof gOld); memcpy(gNew, n, sizeof gNew);
}
// the DLL's B200History_LogName: a short form's whole name, in UTF-8
static int __cdecl LogName(const char *stored, char *out, int cap) {
    const char *whole = strcmp(stored, "Zoe") == 0 ? "Zo\xc3\xab \xf0\x9f\x8c\xb8" : stored;
    int n = (int)strlen(whole); if (n >= cap) n = cap - 1;
    memcpy(out, whole, (size_t)n); out[n] = 0; return n;
}
static void *__stdcall GetModuleHandleW_(const unsigned short *name) {
    static const char want[] = "vf2history_b200.dll";
    for (int i = 0; want[i] || name[i]; ++i) if ((unsigned short)want[i] != name[i]) return 0;
    return gHaveDll ? (void *)0x1000 : 0;
}
static void *__stdcall GetProcAddress_(void *, const char *name) {
    if (!strcmp(name, "B200History_Cheat")) return gHaveCheat ? (void *)Cheat : 0;
    if (!strcmp(name, "B200History_Values")) return gHaveValues ? (void *)Values : 0;
    if (!strcmp(name, "B200History_LogName")) return gHaveLogName ? (void *)LogName : 0;
    return 0;
}
#define GetModuleHandleW GetModuleHandleW_
#define GetProcAddress GetProcAddress_
'''

MAIN = r'''
int main() {
    int failures = 0;
#define CHECK(x) do { if (!(x)) { printf("FAIL %s\n", #x); ++failures; } else printf("ok %s\n", #x); } while (0)
    // the record: what, who, the detail
    VF2HistoryCheat(3, L"Add Running Like", L"Likes: running added");
    CHECK(gCheats == 1 && gSlot == 3 && !wcscmp(gWhat, L"Add Running Like") && !wcscmp(gDetail, L"Likes: running added"));
    VF2HistoryCheat(-1, L"No Money", 0);                                // no detail: an empty one
    CHECK(gCheats == 2 && gSlot == -1 && gDetail[0] == 0);
    int o[5] = { 41, 80, 60, 70, 50 }, n[5] = { 18, 80, 60, 70, 50 };
    VF2HistoryValues(2, L"Set Age to 18", o, n);
    CHECK(gValues == 1 && gSlot == 2 && !wcscmp(gHow, L"Set Age to 18") && gOld[0] == 41 && gNew[0] == 18 && gNew[4] == 50);
    // no DLL, or one without the exports: nothing written, nothing breaks
    gHaveDll = 0;
    VF2HistoryCheat(1, L"No Food", L"Food: 5 -> 0"); VF2HistoryValues(1, L"Set Age to 18", o, n);
    CHECK(gCheats == 2 && gValues == 1);
    gHaveDll = 1; gHaveCheat = 0; gHaveValues = 0;
    VF2HistoryCheat(1, L"No Food", L"Food: 5 -> 0"); VF2HistoryValues(1, L"Set Age to 18", o, n);
    CHECK(gCheats == 2 && gValues == 1);
    gHaveCheat = 1; gHaveValues = 1;
    // the detail text: numbers, and a name as the log writes it (the whole name, UTF-8 to UTF-16)
    static VF2HistoryText t;
    t.Init(); t.W(L"Money: $").I(0).W(L" -> $").I(4000000000ll).W(L" ").I(-12);
    CHECK(!wcscmp(t.s, L"Money: $0 -> $4000000000 -12"));
    t.Init(); t.Name("Zoe");
    CHECK(t.n == 6 && t.s[2] == 0x00EB && t.s[4] == 0xD83C && t.s[5] == 0xDF38);
    gHaveLogName = 0;
    t.Init(); t.Name("Ren\xe9");                                         // no whole name: the stored bytes
    CHECK(t.n == 4 && t.s[3] == 0x00E9);
    gHaveLogName = 1;
    t.Init(); for (int i = 0; i < 300; ++i) t.W(L"abcd");                // never past the buffer
    CHECK(t.n == 1023 && t.s[1023] == 0);
    // the names
    CHECK(!wcscmp(VF2CheatLogName(0x11B), L"No Money") && VF2CheatLogName(0x14B) == 0 && VF2CheatLogName(0x7) == 0);
    // Owned Upgrades: one record a change, none when nothing changed or the row is not in this executable
    int before = gCheats;
    VF2HistoryOwnedChange(0x118, 0, 1);
    CHECK(gCheats == before + 1 && !wcscmp(gWhat, L"Owned Upgrades") && !wcscmp(gDetail, L"Food Club: not owned -> owned"));
    VF2HistoryOwnedChange(0xE4, 1, 0);
    CHECK(gCheats == before + 2 && !wcscmp(gDetail, L"Bedroom 1: owned -> not owned"));
    VF2HistoryOwnedChange(0xE4, 0, 0); VF2HistoryOwnedChange(0x300, -1, -1); VF2HistoryOwnedChange(0x118, 0, -1);
    CHECK(gCheats == before + 2);
    // quiet: the store rows write nothing (the flag only; VF2CheatLogWrite reads it)
    VF2HistoryQuiet(true); CHECK(gVF2HistoryQuiet); VF2HistoryQuiet(false); CHECK(!gVF2HistoryQuiet);
    printf("== %d failure(s) ==\n", failures);
    return failures;
}
'''


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    if not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to Visual Studio's vcvars32.bat")
    import patch_mobile_furniture_pack as G
    out = tmp_path_factory.mktemp("cheat_history")
    text = helpers().replace("__VF2_CHEAT_LOG_NAMES__", G.cheat_log_names_cpp())
    assert not re.findall(r"__VF2_[A-Z0-9_]+__", text)
    (out / "cheat.cpp").write_text(HARNESS + text + MAIN, encoding="utf-8")
    run = subprocess.run(f'"{VCVARS}" >nul && cl /nologo /EHsc /W4 /WX /wd4100 /wd4505 /D_CRT_SECURE_NO_WARNINGS '
                         'cheat.cpp /Fe:cheat.exe', shell=True, cwd=out, capture_output=True, text=True)
    assert run.returncode == 0 and (out / "cheat.exe").is_file(), run.stdout + run.stderr
    return out / "cheat.exe"


def test_the_helpers_run(harness):
    r = subprocess.run([str(harness)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "FAIL" not in r.stdout and "== 0 failure(s) ==" in r.stdout
