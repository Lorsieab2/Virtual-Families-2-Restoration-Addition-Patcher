"""Change Sex and Gender Presentation (vf2gender_b200.dll) and Original Looks (vf2origlook_b200.dll) for the B200
executable. Nothing here starts the game; there is no live test.

* always: the sites spec (each splice is the stock compare inside its pin, the setcc after it), the generated header
  is the spec's, the exporter's rows and records (requires Cheat Upgrades, the ini switches), the Story DLL's loader,
  the release scripts, the strings, the guides and the kids / history exports;
* with the B209 core executable (VF2_B209_CORE_EXE, or the matrix output folder): the generator proves every pin on
  it and the header is up to date;
* with Visual Studio (VF2_VCVARS32): each DLL's own source built into a harness (/W4 /WX) over a fake family in
  memory and a temporary save folder: the file format, the identity rules (death, Revive, Next Generation's copy, two
  of a name), the game's own changes folded and the patcher's not, another family's file renamed aside, Change sex
  (the field, the current generation's peeps, the birth sex, the Sex Changes line), Gender presentation's drawn sex,
  and Reset to original.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "runtime"))
sys.path.insert(0, str(ROOT / "runtime" / "tools"))
sys.path.insert(0, str(ROOT / "work"))
sys.path.insert(0, str(ROOT / "src"))

VCVARS = os.environ.get("VF2_VCVARS32")
NATIVE = ROOT / "runtime" / "native"
CORE_DEFAULT = Path(r"C:\vf2w\b202-release\outputs\VF2-B209-matrix-core\Virtual Families 2 - B209.exe")


def _core() -> Path:
    p = Path(os.environ.get("VF2_B209_CORE_EXE") or CORE_DEFAULT)
    if not p.is_file():
        pytest.skip("set VF2_B209_CORE_EXE to the B209 core executable")
    return p


# ===================================================================== the sites
def test_each_splice_is_the_stock_compare_before_its_setcc():
    import b200_looks_sites as S
    from gen_b200_looks_sites import _check_splice, _whole_instructions
    spliced = [p for p in S.PINS if p.splice]
    assert [p.name for p in spliced] == ["dv_sex", "detail_sex", "event_sex"]
    for p in spliced:
        off, n = p.splice
        assert p.bytes[off:off + n] == S.SPLICE_BYTES[p.name]
        _whole_instructions(p)
        _check_splice(p)
    assert S.DV_VILLAGER_DISP == S.VILLAGER_ARRAY_OFFSET           # 236C8h - 6A58h: the villager's own start
    assert S.LAYOUT["VILLAGER_GENDER"] == 0x6A58 and S.LAYOUT["PEEP_GENDER"] == 0x1C


def test_the_header_is_the_specs_and_proves_on_the_core():
    import gen_b200_looks_sites as G
    core = _core().read_bytes()
    G.validate(core)
    header = (NATIVE / "b200looks" / "b200looks_sites.h").read_bytes().replace(b"\r\n", b"\n")
    assert header == G.render_header(core).encode("ascii").replace(b"\r\n", b"\n")   # the checkout decides the line endings


def test_the_stubs_repeat_the_registers_the_pins_hold():
    src = (NATIVE / "b200gender" / "b200gender.cpp").read_text(encoding="utf-8")
    assert "lea eax, [esi + ebx + LOOKS_DV_VILLAGER_DISP]" in src       # cmp [esi+ebx+236C8h], eax
    stub = src[src.index("void StubDetail()"):src.index("void StubEvent()")]
    assert "push edi" in stub                                         # cmp [edi+6A58h], ebx
    stub = src[src.index("void StubEvent()"):src.index("static bool InstallSplices()")]
    assert "push ebx" in stub                                         # cmp [ebx+6A58h], eax
    assert src.count("cmp gDrawn, 0") == 3 and src.count("movdqu [esp + 112], xmm7") == 1


def test_both_dlls_follow_a_rename_through_change_name():
    import b200_looks_sites as S
    assert S.RENAME_CALLS == (("vs_rename_message", 0x10), ("vs_rename_selection", 0x10))
    assert S.RENAME_FUNCTION == "ft_change_name"
    common = (NATIVE / "b200looks" / "looks_common.h").read_text(encoding="utf-8")
    assert "next[k] != gPin[LOOKS_RENAME_FUNCTION_PIN] && (!next[k] || InExe(next[k]))" in common
    gender = (NATIVE / "b200gender" / "b200gender.cpp").read_text(encoding="utf-8")
    orig = (NATIVE / "b200origlook" / "b200origlook.cpp").read_text(encoding="utf-8")
    assert "!InstallSplices() || !InstallRenameHooks()" in gender and "!InstallRenameHooks()" in orig
    for src in (gender, orig):
        assert "if (gInstalled) CarryRename(gStore);" in src


def test_gender_presentation_on_or_off_is_logged_only_when_it_changed():
    """The Family History's "Appearance changed" record for Gender presentation (everything must be logged, the owner,
    2026-12-06): written after the setting was stored, never when it was already so or could not be written."""
    gender = (NATIVE / "b200gender" / "b200gender.cpp").read_text(encoding="utf-8")
    body = gender[gender.index("B200Gender_SetPresentation(int slot, int on) {"):]
    body = body[:body.index("\n}\n")]
    logged = body.index('want ? "Gender presentation on" : "Gender presentation off"')
    assert body.index("if ((i >= 0 ? gStore.e[i].v[0] : 0) == want) return 1;") < logged
    assert body.index("if (!Flush(gStore)) {") < body.index("RebuildFlips();") < logged
    assert 'Export(L"vf2history_b200.dll", "B200History_AppearanceChanged")' in body


# ===================================================================== the patcher side
def test_the_rows_and_their_records():
    import export_offline_patch_bundle as exporter
    rows = {s["id"]: s for s in exporter.SETTINGS}
    gender, orig = rows["change_sex_and_gender"], rows["original_looks"]
    assert gender["label"] == "Change Sex and Gender Presentation" and gender["default"] is False
    assert orig["label"] == "Original Looks" and orig["default"] is True
    # Neither needs Cheat Upgrades (the owner, 2026-12-13, #28): Fix Vanilla Game Bugs' DLL starts both, so Change
    # Appearance (Details Screen Upgrades) has Change sex..., Gender presentation and Reset to original.
    for row in (gender, orig):
        assert "**Needs Fix Vanilla Game Bugs (its DLL starts this patch's DLL)" in row["description"]
        assert "Needs Cheat Upgrades" not in row["description"]
        assert "Change Appearance (the Details screen's Upgrade Me!, with Details Screen Upgrades)" in row["description"]
    # Under Main Patches, as Virtual Families 1's row (the owner, 2026-12-13, #29); Original Looks stays Optional.
    assert gender["category"] == "main" and orig["category"] == "optional"
    assert "Off by default and in Select All; Owner's Defaults ticks it" in gender["description"]
    assert "original_looks" in exporter.FINAL_PLAYTEST_DEFAULT_ON_SETTINGS
    assert "change_sex_and_gender" not in exporter.FINAL_PLAYTEST_DEFAULT_ON_SETTINGS
    assert {"change_sex_and_gender", "original_looks"} <= exporter.SOURCE_BACKED_OPTIONAL_SETTINGS
    assert exporter.GENDER_INI_TEXT == "[Patches]\r\nChangeSexAndGender=1\r\n"
    assert exporter.ORIGINAL_LOOKS_INI_TEXT == "[Patches]\r\nOriginalLooks=1\r\n"
    assert exporter.looks_asset_patches(Path("."), None, None, {}) == []          # no Outfit Pictures loader: none
    assert exporter.looks_asset_patches(Path("."), None, None, {"StoryCheatUpgrades": {}}) == []
    with pytest.raises(ValueError, match="--gender-dll"):
        exporter.looks_asset_patches(Path("."), None, None, {"OutfitPictures": {}})
    src = (ROOT / "work" / "export_offline_patch_bundle.py").read_text(encoding="utf-8")
    assert '"requires": ["core_executable", "fix_vanilla_game_bugs", setting_id],' in src
    assert '"cheat_upgrades", setting_id' not in src
    assert "asset_patches.extend(looks_asset_patches(" in src


def test_the_records_stage_each_dll_and_its_switch(tmp_path):
    import export_offline_patch_bundle as exporter
    gender, orig = ROOT / "runtime" / "build" / "vf2gender_b200.dll", ROOT / "runtime" / "build" / "vf2origlook_b200.dll"
    if not gender.is_file() or not orig.is_file():
        pytest.skip("build runtime\\native\\build_b200gender.bat and build_b200origlook.bat first")
    records = exporter.looks_asset_patches(tmp_path, gender, orig, {"OutfitPictures": {}})
    files = {r["file_path"].rsplit("/", 1)[1]: r for r in records}
    assert sorted(files) == ["vf2gender.ini", "vf2gender_b200.dll", "vf2origlook.ini", "vf2origlook_b200.dll"]
    assert files["vf2gender_b200.dll"]["requires"] == ["core_executable", "fix_vanilla_game_bugs",
                                                       "change_sex_and_gender"]
    assert files["vf2origlook.ini"]["requires"] == ["core_executable", "fix_vanilla_game_bugs", "original_looks"]
    assert all(r["remove_when_disabled"] for r in records)


def test_owners_defaults_ticks_both_and_select_all_leaves_gender_off():
    # Select All leaves Change Sex and Gender Presentation off, as the Virtual Villagers patcher (owner, 2026-12-08:
    # "use the same defaults as vv"); Owner's Defaults ticks both.
    import offline_vf2_patcher_gui as gui
    for setting_id in ("change_sex_and_gender", "original_looks"):
        assert setting_id not in gui.OWNERS_DEFAULT_OFF_SETTING_IDS
    assert "change_sex_and_gender" in gui.SELECT_ALL_OFF_SETTING_IDS
    assert "original_looks" not in gui.SELECT_ALL_OFF_SETTING_IDS


def test_the_outfits_dll_starts_them_without_cheat_upgrades():
    # The owner, 2026-12-13, #28: vf2outfits_b200.dll (Fix Vanilla Game Bugs) starts both, after Details Screen
    # Upgrades (Change Appearance asks for their exports when it is used), Original Looks first, as the Story DLL does.
    outfits = (NATIVE / "b200outfits" / "b200outfits.cpp").read_text(encoding="utf-8")
    startup = outfits[outfits.index("B200Outfits_Startup() {"):outfits.index("bool on = SettingOn();")]
    calls = ('StartFixCompanion(L"vf2upgrades_b200.dll", "B200Upgrades_Startup");',
             'StartFixCompanion(L"vf2origlook_b200.dll", "B200OrigLook_Startup");',
             'StartFixCompanion(L"vf2gender_b200.dll", "B200Gender_Startup");')
    for call in calls:
        assert startup.count(call) == 1
    assert startup.index(calls[0]) < startup.index(calls[1]) < startup.index(calls[2])
    # Loaded twice (the Story DLL too, with Cheat Upgrades): each startup installs once.
    gender = (NATIVE / "b200gender" / "b200gender.cpp").read_text(encoding="utf-8")
    orig = (NATIVE / "b200origlook" / "b200origlook.cpp").read_text(encoding="utf-8")
    assert "B200Gender_Startup() {\n    if (gInstalled) return 1;" in gender.replace("\r\n", "\n")
    assert "B200OrigLook_Startup() {\n    if (gInstalled) return 1;" in orig.replace("\r\n", "\n")
    # Change Appearance looks them up by name when used, never at its own startup.
    upgrades = (NATIVE / "b200upgrades" / "b200upgrades.cpp").read_text(encoding="utf-8")
    assert 'Export(L"vf2gender_b200.dll", "B200Gender_ChangeSex")' in upgrades
    assert 'Export(L"vf2origlook_b200.dll", "B200OrigLook_Get")' in upgrades


def test_the_story_dll_loads_them_and_the_release_builds_them():
    story = (NATIVE / "b200story" / "b200story.cpp").read_text(encoding="utf-8")
    assert '#include "story_looks.inc"' in story and "LoadLooksCompanions();" in story
    inc = (NATIVE / "b200story" / "story_looks.inc").read_text(encoding="utf-8")
    assert 'origlook ? L"vf2origlook.ini" : L"vf2gender.ini"' in inc
    assert 'origlook ? L"OriginalLooks" : L"ChangeSexAndGender"' in inc
    assert 'origlook ? "B200OrigLook_Startup" : "B200Gender_Startup"' in inc
    rel = (ROOT / "work" / "export_release_bundle.py").read_text(encoding="utf-8")
    assert '("--gender-dll", args.gender_dll),' in rel and '("--original-looks-dll", args.original_looks_dll),' in rel
    ps = (ROOT / "work" / "release_parallel.ps1").read_text(encoding="utf-8")
    assert '"build_b200gender.bat", "build_b200origlook.bat"' in ps
    for bat, src in (("build_b200gender.bat", "b200gender\\b200gender.cpp"),
                     ("build_b200origlook.bat", "b200origlook\\b200origlook.cpp")):
        text = (NATIVE / bat).read_text(encoding="utf-8")
        assert src in text and "/W4 /WX" in text


def test_the_companions_follow_a_sex_change():
    kids = (NATIVE / "b200kids" / "b200kids.cpp").read_text(encoding="utf-8")
    assert "VvfpFamilyMemberSexChanged(int game, int slot, int oldSex, int newSex)" in kids
    history = (NATIVE / "b200history" / "b200history.cpp").read_text(encoding="utf-8")
    assert "B200History_AppearanceChanged(int slot" in history and 'Write(save, "Appearance changed", Body);' in history
    gender = (NATIVE / "b200gender" / "b200gender.cpp").read_text(encoding="utf-8")
    for dll in ("vf2kids_b200.dll", "vf2revive_b200.dll", "vf2lastnames_b200.dll", "vf2skin_b200.dll",
                "vf2origlook_b200.dll", "vf2history_b200.dll"):
        assert f'L"{dll}"' in gender
    assert '"B200Skin_ToneOf"' in gender and '"B200Skin_ToneGive"' in gender
    orig = (NATIVE / "b200origlook" / "b200origlook.cpp").read_text(encoding="utf-8")
    assert '"B200Skin_ToneReset"' in orig and "VvfpSkinToneResetToBirth" not in orig


# The owner's words (the shared spec, 2026-12-04), exactly.
WORDS = [
    "Change sex...", "Gender presentation: use the other sex's look", "Reset to original", "Sex:", "Change sex",
    "Gender presentation", "Change %s's sex to %s?",
    "This changes the sex the game keeps for %s. The game then draws %s with the %s hairstyles and outfits (the same "
    "head and body numbers).",
    "%s is pregnant. %s stays pregnant, and the baby is born as before.",
    "Babies follow the game's own rule, which reads the sex it keeps: the game gives a couple a baby only when one of "
    "them is female and the other male. Nothing else changes with the sex.",
    "It is done at once. Press Change sex again to change it back.",
    "These stay as they are: the name, the head and body numbers, the skills, the career, the marriage and every "
    "parent record. Children keep %s as the parent recorded at their birth.",
    "The patcher's own records follow %s: the Family Tree, the logs, the skin tone and the original look.",
    "Reset %s to their original look?",
    "Head %s, body %s -- the look %s had when the patcher first saw them. Gender presentation is turned off.",
    "Head %s, body %s, and sex %s -- the look %s had when the patcher first saw them. Gender presentation is turned "
    "off, and the skin tone goes back to the birth tone.",
    "No original look is kept for them yet.",
    "The look could not be kept: the patcher's file for this save could not be written. Nothing was changed.",
]


def test_every_word_is_translatable_and_in_the_template():
    import json
    data = json.loads((ROOT / "src" / "vf2_patch_strings.json").read_text(encoding="utf-8"))
    english = {r["english"] for r in data["literals"]}
    for w in WORDS:
        assert w in english, w
    assert (ROOT / "work" / "vf2_patch_strings.json").read_bytes() == (ROOT / "src" / "vf2_patch_strings.json").read_bytes()


# ===================================================================== the DLLs' own code over a fake family
FAKE = r'''
#define _CRT_SECURE_NO_WARNINGS
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "@SOURCE@"

static char gFolder[MAX_PATH];
static const char *__fastcall FakePath(void *, void *, int slot) {
    static char path[MAX_PATH];
    sprintf(path, "%sVirtual Families 2 - Save %d.ldw", gFolder, slot);
    return path;
}
static void *gVtable[8];
static unsigned char *gState;
static unsigned char *gStateCell;

static void SetName(unsigned char *field, const char *name) { memset(field, 0, 25); memcpy(field, name, strlen(name)); }
static unsigned char *Vill(int slot) { return Villager(slot); }
static void Person(int slot, const char *name, int sex, int head, int body) {
    unsigned char *v = Vill(slot);
    v[LOOKS_VILLAGER_ACTIVE] = 1;
    SetName(v + LOOKS_VILLAGER_NAME, name);
    *(int *)(v + LOOKS_VILLAGER_GENDER) = sex;
    *(int *)(v + LOOKS_VILLAGER_HEAD) = head;
    *(int *)(v + LOOKS_VILLAGER_BODY) = body;
}
static void Gone(int slot) { Vill(slot)[LOOKS_VILLAGER_ACTIVE] = 0; }
static unsigned char *PeepAt(int which) { return Peep(Record(1), which); }
static void SetPeep(int which, const char *name, int slot, int sex, int head, int body) {
    unsigned char *p = PeepAt(which);
    SetName(p, name);
    p[LOOKS_PEEP_VALID] = 1;
    *(int *)(p + LOOKS_PEEP_SLOT) = slot;
    *(int *)(p + LOOKS_PEEP_GENDER) = sex;
    *(int *)(p + LOOKS_PEEP_HEAD) = head;
    *(int *)(p + LOOKS_PEEP_BODY) = body;
}
static void Family(const char *founder) {
    gTreeBase = (unsigned char *)calloc(1, LOOKS_FAMILY_RECORD_SIZE * 32);
    *(int *)(gTreeBase + LOOKS_TREE_GENERATIONS_FIELD) = 1;
    unsigned char *rec = gTreeBase + LOOKS_FAMILY_RECORD_SIZE - LOOKS_FAMILY_RECORD_BASE;
    rec[0] = 1;
    SetPeep(0, founder, 0, 1, 3, 4);
}
static void Setup(const char *folder) {
    strcpy(gFolder, folder);
    gManagerBase = (unsigned char *)calloc(1, LOOKS_VILLAGER_ARRAY_OFFSET + 31 * LOOKS_VILLAGER_STRIDE);
    gState = (unsigned char *)calloc(1, 0x30000);
    gVtable[LOOKS_LDW_PATH_VSLOT / 4] = (void *)FakePath;
    *(void ***)gState = gVtable;
    *(int *)(gState + LOOKS_GAME_STATE_SLOT) = 1;
    gStateCell = (unsigned char *)&gState;
    gStateHolder = (unsigned char *const *)gStateCell;
}
static int Fail(const char *what) { printf("FAIL %s\n", what); return 1; }
#define CHECK(c) do { if (!(c)) return Fail(#c); } while (0)
static char gText[65536];
static const char *FileText(const char *kind, const char *ext) {
    char path[MAX_PATH + 80];
    unsigned got = 0;
    gText[0] = 0;
    if (DataPath(1, kind, ext, path, sizeof(path))) ReadAll(path, gText, sizeof(gText), &got);
    return gText;
}
'''

ORIG_TEST = FAKE + r'''
int main(int, char **argv) {
    Setup(argv[1]);
    Family("Ann");
    gInstalled = true;
    Person(0, "Ann", 1, 3, 4);
    Person(1, "Bob", 0, 7, 8);
    SetPeep(1, "Bob", 1, 0, 7, 8);
    Observe();
    CHECK(gStore.count == 2);
    CHECK(Flush(gStore));
    CHECK(!strcmp(FileText("Original Looks", ".dat"),
                  "VFP ORIGINAL LOOKS 1\r\nGame: VF2\r\nFounder: 416E6E\r\nFounder look: 1 3 4\r\nP 0 416E6E 1 3 4 L 1 3 4\r\nP 1 426F62 0 7 8 L 0 7 8\r\n"));
    // the game's own change (an outfit) is folded into the original
    *(int *)(Vill(1) + LOOKS_VILLAGER_BODY) = 9;
    Observe();
    int sex, head, body;
    CHECK(B200OrigLook_Get(1, &sex, &head, &body) == 1 && body == 9);
    // a patcher writer's change is not
    B200OrigLook_PatcherChange(1);
    *(int *)(Vill(1) + LOOKS_VILLAGER_HEAD) = 20;
    Observe();
    CHECK(B200OrigLook_Get(1, &sex, &head, &body) == 1 && head == 7 && body == 9);
    // Reset to original: head and body back, the current generation's peep follows
    CHECK(B200OrigLook_Reset(1) == 1);
    CHECK(*(int *)(Vill(1) + LOOKS_VILLAGER_HEAD) == 7 && *(int *)(Vill(1) + LOOKS_VILLAGER_BODY) == 9);
    CHECK(*(int *)(PeepAt(1) + LOOKS_PEEP_HEAD) == 7 && *(int *)(PeepAt(1) + LOOKS_PEEP_BODY) == 9);
    Observe();
    CHECK(B200OrigLook_Get(1, &sex, &head, &body) == 1 && head == 7);
    // death keeps the entry (slot -1) with the look they had
    Gone(1);
    Observe();
    CHECK(gStore.count == 2 && gStore.e[1].slot == -1 && gStore.e[1].hasLook && gStore.e[1].look[1] == 7);
    CHECK(B200OrigLook_Get(1, &sex, &head, &body) == 0);
    // a baby named after them (another look) is someone else: a new entry; the departed's stays theirs
    Person(3, "Bob", 0, 30, 31);
    Observe();
    CHECK(gStore.count == 3 && gStore.e[1].slot == -1 && gStore.e[2].slot == 3 && gStore.e[2].v[1] == 30);
    Gone(3);
    Observe();
    // Revive brings them back as they were (the same look): that entry, of the two departed of the name
    Person(1, "Bob", 0, 7, 9);
    Observe();
    CHECK(gStore.count == 3 && gStore.e[1].slot == 1 && gStore.e[1].v[1] == 7 && gStore.e[2].slot == -1);
    // Next Generation's copy: same name, head and body in another slot shares the data
    Person(2, "Bob", 0, 7, 9);
    Observe();
    CHECK(gStore.count == 4 && gStore.e[3].slot == 2 && gStore.e[3].v[1] == 7);
    // two slot -1 entries of a name and look: a newcomer of that name gets a new entry (never a guess)
    Gone(1); Gone(2);
    Observe();
    Person(5, "Bob", 0, 7, 9);
    Observe();
    CHECK(gStore.count == 5 && gStore.e[4].slot == 5 && gStore.e[1].slot == -1 && gStore.e[3].slot == -1);
    // the last-seen look is kept in the file, and read back
    Observe();
    CHECK(Flush(gStore));
    CHECK(strstr(FileText("Original Looks", ".dat"), "P -1 426F62 0 7 9 L 0 7 9\r\nP -1 426F62 0 30 31 L 0 30 31\r\n"));
    // a new session sees the save's look as the last seen, never folded
    gStore.bound = false; gStore.count = 0;
    *(int *)(Vill(5) + LOOKS_VILLAGER_BODY) = 44;
    Observe();
    CHECK(gStore.count == 5 && gStore.e[4].v[2] == 9 && gStore.e[1].hasLook && gStore.e[1].look[2] == 9);
    // a rename on the Details screen (ChangeName, then the game copies the name in): the entry and the founder key
    // follow, written at once; nothing new is made and no file is set aside
    CHECK(Flush(gStore));
    unsigned before = gStore.count;
    BeforeRename(Vill(0));
    SetName(PeepAt(0), "Ann Lee");
    SetName(Vill(0) + LOOKS_VILLAGER_NAME, "Ann Lee");
    Observe();
    CHECK(gStore.count == before && gStore.founder.n == 7);
    CHECK(strstr(FileText("Original Looks", ".dat"), "Founder: 416E6E204C6565\r\nFounder look: 1 3 4\r\nP 0 416E6E204C6565 1 3 4 L 1 3 4\r\n"));
    char renamedAside[MAX_PATH + 80];
    DataPath(1, "Original Looks", ".other-1.dat", renamedAside, sizeof(renamedAside));
    CHECK(!Exists(renamedAside));
    // a rename noted but not made (the same name stays): nothing changes
    BeforeRename(Vill(0));
    Observe();
    CHECK(gStore.count == before && gStore.founder.n == 7);
    // a patcher writer changes the founder's own Family Tree entry: the key follows, nothing is set aside
    *(int *)(PeepAt(0) + LOOKS_PEEP_HEAD) = 6;
    Observe();
    CHECK(gStore.bound && gStore.founderLook[1] == 6 && gStore.count == before && !Exists(renamedAside));
    *(int *)(PeepAt(0) + LOOKS_PEEP_HEAD) = 3;
    Observe();
    CHECK(gStore.founderLook[1] == 3);
    // another family in the slot: the file is renamed aside, a new one started
    CHECK(Flush(gStore));
    SetPeep(0, "Cyd", 0, 1, 3, 4);
    Person(0, "Cyd", 1, 3, 4);
    Observe();
    CHECK(gStore.count >= 1 && gStore.founder.n == 3 && gStore.founder.b[0] == 'C');
    char aside[MAX_PATH + 80];
    DataPath(1, "Original Looks", ".other-1.dat", aside, sizeof(aside));
    CHECK(Exists(aside));
    // a file that does not read is renamed aside too
    CHECK(Flush(gStore));
    char path[MAX_PATH + 80];
    DataPath(1, "Original Looks", ".dat", path, sizeof(path));
    WriteReplace(path, "nonsense\r\n", 10);
    gStore.bound = false;
    Observe();
    DataPath(1, "Original Looks", ".other-2.dat", aside, sizeof(aside));
    CHECK(Exists(aside));
    // the slot with no family (Start Over), then a founder of the same name with another look: another family
    CHECK(Flush(gStore));
    *(int *)(gTreeBase + LOOKS_TREE_GENERATIONS_FIELD) = 0;
    Observe();
    *(int *)(gTreeBase + LOOKS_TREE_GENERATIONS_FIELD) = 1;
    SetPeep(0, "Cyd", 0, 0, 9, 9);
    Observe();
    DataPath(1, "Original Looks", ".other-3.dat", aside, sizeof(aside));
    CHECK(Exists(aside) && gStore.founderLook[0] == 0 && gStore.founderLook[1] == 9);
    // ... and the same family back after a moment with no family (the same look): kept
    CHECK(Flush(gStore));
    *(int *)(gTreeBase + LOOKS_TREE_GENERATIONS_FIELD) = 0;
    Observe();
    *(int *)(gTreeBase + LOOKS_TREE_GENERATIONS_FIELD) = 1;
    Observe();
    DataPath(1, "Original Looks", ".other-4.dat", aside, sizeof(aside));
    CHECK(!Exists(aside));
    // nobody known: refused as "none kept"
    Person(9, "Dee", 0, 1, 1);
    CHECK(B200OrigLook_Reset(8) == -2);
    printf("origlook: ok\n");
    return 0;
}
'''

GENDER_TEST = FAKE + r"""
// The stubs as the game reaches them: the registers the stock compare uses, a jmp into the stub, the setne after.
static int gAfterNe, gAfterEax, gAfterEbx;
static unsigned gSavedEsp;
static __declspec(align(16)) float gXmmIn[4] = { 1.5f, 2.5f, 3.5f, 4.5f };
static __declspec(align(16)) float gXmmOut[4];
static __declspec(naked) void AfterStub() {
    __asm {
        setne cl
        movzx ecx, cl
        mov gAfterNe, ecx
        mov gAfterEax, eax
        mov gAfterEbx, ebx
        movups gXmmOut, xmm0
        mov esp, gSavedEsp
        ret
    }
}
static __declspec(naked) void TrampDv() { __asm { mov gSavedEsp, esp } __asm { jmp StubDrawVillager } }
static __declspec(naked) void TrampDetail() { __asm { mov gSavedEsp, esp } __asm { jmp StubDetail } }
static __declspec(naked) void TrampEvent() { __asm { mov gSavedEsp, esp } __asm { jmp StubEvent } }
static int RunStub(int which, unsigned char *v) {
    gResume[0] = gResume[1] = gResume[2] = (unsigned)AfterStub;
    __asm {
        pushad
        movups xmm0, gXmmIn
        mov edx, v
        xor eax, eax
        xor ebx, ebx
        cmp which, 0
        je dv
        cmp which, 1
        je det
        mov ebx, edx
        call TrampEvent
        jmp done
    det:
        mov edi, edx
        call TrampDetail
        jmp done
    dv:
        mov esi, edx
        sub esi, LOOKS_DV_VILLAGER_DISP
        call TrampDv
    done:
        popad
    }
    return gAfterNe;
}
static bool StubsDraw(unsigned char *v, int drawn) {
    for (int k = 0; k < 3; ++k) {
        gXmmOut[0] = 0;
        if (RunStub(k, v) != drawn) return false;
        if ((k == 1 ? gAfterEbx : gAfterEax) != 0) return false;      // the zero register is still zero
        if (memcmp(gXmmIn, gXmmOut, sizeof(gXmmIn))) return false;
    }
    return true;
}
""" + r'''
int main(int, char **argv) {
    Setup(argv[1]);
    Family("Ann");
    gInstalled = true;
    Person(0, "Ann", 1, 3, 4);
    Person(1, "Bob", 0, 7, 8);
    SetPeep(1, "Bob", 1, 0, 7, 8);
    *(int *)(Vill(1) + LOOKS_VILLAGER_PREGNANT) = 1;
    Observe();
    CHECK(gStore.count == 0);                                   // nobody gets an entry by being seen
    // Gender presentation: the drawn sex flips, the field stays
    CHECK(DrawnSex(Vill(0)) == 1);
    CHECK(B200Gender_SetPresentation(0, 1) == 1 && B200Gender_Presentation(0) == 1);
    CHECK(DrawnSex(Vill(0)) == 0 && *(int *)(Vill(0) + LOOKS_VILLAGER_GENDER) == 1);
    CHECK(StubsDraw(Vill(0), 0) && StubsDraw(Vill(1), 0));     // the three draws see the drawn sex
    SetName(Vill(0) + LOOKS_VILLAGER_NAME, "Zed");             // a newcomer in the slot is never drawn with it
    CHECK(DrawnSex(Vill(0)) == 1 && StubsDraw(Vill(0), 1));
    SetName(Vill(0) + LOOKS_VILLAGER_NAME, "Ann");
    // Change sex: the field, the current generation's peep, the birth sex, the Sex Changes line; pregnancy kept
    CHECK(B200Gender_ChangeSex(1) == 1);
    CHECK(*(int *)(Vill(1) + LOOKS_VILLAGER_GENDER) == 1 && *(int *)(PeepAt(1) + LOOKS_PEEP_GENDER) == 1);
    CHECK(*(int *)(Vill(1) + LOOKS_VILLAGER_PREGNANT) == 1);
    CHECK(*(int *)(Vill(1) + LOOKS_VILLAGER_HEAD) == 7 && *(int *)(Vill(1) + LOOKS_VILLAGER_BODY) == 8);
    CHECK(!strcmp(FileText("Sex Changes", ".txt"), "M\tF\tBob\r\n"));
    CHECK(!strcmp(FileText("Gender Presentation", ".dat"),
                  "VFP GENDER PRESENTATION 1\r\nGame: VF2\r\nFounder: 416E6E\r\nFounder look: 1 3 4\r\nP 0 416E6E 1 -1 L 1 3 4\r\nP 1 426F62 0 0 L 0 7 8\r\n"));
    // pressing again changes it back; the birth sex stays the first one
    CHECK(B200Gender_ChangeSex(1) == 1 && *(int *)(Vill(1) + LOOKS_VILLAGER_GENDER) == 0);
    CHECK(!strcmp(FileText("Sex Changes", ".txt"), "M\tF\tBob\r\nF\tM\tBob\r\n"));
    CHECK(gStore.e[1].v[1] == 0);
    // Reset's part: presentation off and the sex given
    CHECK(B200Gender_ResetSex(0, 0) == 1 && B200Gender_Presentation(0) == 0 && DrawnSex(Vill(0)) == 0);
    CHECK(*(int *)(Vill(0) + LOOKS_VILLAGER_GENDER) == 0 && *(int *)(PeepAt(0) + LOOKS_PEEP_GENDER) == 0);
    // the file cannot be written: nothing is changed
    char path[MAX_PATH + 80];
    DataPath(1, "Gender Presentation", ".dat", path, sizeof(path));
    HANDLE lock = vf2_long_CreateFile(path, GENERIC_READ, 0, 0, OPEN_EXISTING, 0, 0);
    CHECK(lock != INVALID_HANDLE_VALUE);
    CHECK(B200Gender_SetPresentation(1, 1) == 0 && B200Gender_Presentation(1) == 0);
    CHECK(B200Gender_ChangeSex(0) == 0 && *(int *)(Vill(0) + LOOKS_VILLAGER_GENDER) == 0);
    CloseHandle(lock);
    CHECK(B200Gender_ChangeSex(7) == -1);
    // a rename on the Details screen keeps the presentation and the founder key
    CHECK(B200Gender_SetPresentation(1, 1) == 1);
    BeforeRename(Vill(1));
    SetName(Vill(1) + LOOKS_VILLAGER_NAME, "Bob Lee");
    SetName(PeepAt(1), "Bob Lee");
    Observe();
    CHECK(B200Gender_Presentation(1) == 1 && DrawnSex(Vill(1)) == 1);
    BeforeRename(Vill(0));
    SetName(Vill(0) + LOOKS_VILLAGER_NAME, "Ann Lee");
    SetName(PeepAt(0), "Ann Lee");
    Observe();
    CHECK(strstr(FileText("Gender Presentation", ".dat"), "Founder: 416E6E204C6565\r\n"));
    CHECK(strstr(gText, "P 1 426F62204C6565 1 0 L 0 7 8\r\n"));
    printf("gender: ok\n");
    return 0;
}
'''


def _build(tmp: Path, source: str, name: str) -> Path:
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("set VF2_VCVARS32 to Visual Studio's vcvars32.bat")
    src = tmp / f"{name}.cpp"
    src.write_text(source, encoding="utf-8")
    exe = tmp / f"{name}.exe"
    bat = tmp / f"{name}.bat"
    bat.write_text("@echo off\r\n"
                   f'call "{VCVARS}" >nul || exit /b 1\r\n'
                   f'cl /nologo /EHsc /W4 /WX /wd4505 /wd4996 /utf-8 "{src}" /Fo"{tmp}\\\\" '
                   f'/Fe"{exe}" /link kernel32.lib user32.lib /SAFESEH:NO || exit /b 1\r\n', encoding="ascii")
    build = subprocess.run(["cmd", "/c", str(bat)], capture_output=True, text=True)
    assert build.returncode == 0, build.stdout + build.stderr
    return exe


def _run(tmp_path, test: str, source: Path, name: str, done: str, deep: bool = False):
    """The harness over a save folder: tmp_path's "saves", or (deep) one so deep that the game's save path stays under
    MAX_PATH but every file below it is past it (260), each read and written by its long form
    (runtime/native/common/long_path.h). Before it the ANSI calls failed there (ERROR_FILENAME_EXCED_RANGE): no look
    was ever kept. The folder is returned by its long form when it is deep, so the test reads it whatever the machine's
    long-path setting."""
    exe = _build(tmp_path, test.replace("@SOURCE@", source.as_posix()), name)
    saves = tmp_path / "saves"
    if deep:
        from b200_time_emu import deep_folder
        saves = Path(deep_folder(str(saves)))
        assert len(str(saves / "Virtual Families 2 - Save 21.ldw")) < 260
    Path("\\\\?\\" + str(saves)).mkdir(parents=True)
    r = subprocess.run([str(exe), str(saves) + "\\"], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and done in r.stdout, r.stdout + r.stderr
    return Path("\\\\?\\" + str(saves)) if deep else saves


@pytest.mark.parametrize("deep", [False, True], ids=["short_folder", "deep_folder"])
def test_original_looks_keeps_follows_folds_and_resets(tmp_path, deep):
    saves = _run(tmp_path, ORIG_TEST, NATIVE / "b200origlook" / "b200origlook.cpp", "orig", "origlook: ok", deep)
    data = saves / "Virtual Families 2 Patcher" / "Save 1" / "Data" / "Original Looks"
    # the other family's file and the unreadable one, set aside (the new family's is written at its next 2 s)
    assert sorted(p.name for p in data.iterdir()) == [
        "Original Looks - Save 1.dat", "Original Looks - Save 1.other-1.dat", "Original Looks - Save 1.other-2.dat",
        "Original Looks - Save 1.other-3.dat"]
    assert (data / "Original Looks - Save 1.dat").read_bytes().startswith(
        b"VFP ORIGINAL LOOKS 1\r\nGame: VF2\r\nFounder: 437964\r\nFounder look: 0 9 9\r\n")    # the new Cyd's
    assert (data / "Original Looks - Save 1.other-2.dat").read_bytes() == b"nonsense\r\n"
    assert (data / "Original Looks - Save 1.other-1.dat").read_bytes().startswith(
        b"VFP ORIGINAL LOOKS 1\r\nGame: VF2\r\nFounder: 416E6E204C6565\r\nFounder look: 1 3 4\r\n")     # renamed before Cyd's family


@pytest.mark.parametrize("deep", [False, True], ids=["short_folder", "deep_folder"])
def test_change_sex_and_gender_presentation(tmp_path, deep):
    saves = _run(tmp_path, GENDER_TEST, NATIVE / "b200gender" / "b200gender.cpp", "gender", "gender: ok", deep)
    data = saves / "Virtual Families 2 Patcher" / "Save 1" / "Data"
    assert sorted(p.name for p in data.iterdir()) == ["Gender Presentation", "Sex Changes"]
    assert (data / "Sex Changes" / "Sex Changes - Save 1.txt").read_bytes() == b"M\tF\tBob\r\nF\tM\tBob\r\nF\tM\tAnn\r\n"
