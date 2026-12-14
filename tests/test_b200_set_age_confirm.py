"""Set Age to 18 asks first (the owner, 2026-12-03): the Details screen's row (item 0x15A) shows the game's own
two-button box naming the person and the change ("Set Bengor's age to 18? This changes their age from 41 to 18."),
for any age, every time; anything but Yes changes nothing. The Virtual Families 1 patcher asks the same.

* always: the generator's code (the question is asked before the age is written; the three lines are string-table
  records chained after the newest ones, so no established id moves; the placeholders are replaced);
* with Visual Studio (VF2_VCVARS32): the question's own C++ (cut from the generator) is compiled against stand-ins of
  the game (/W4 /WX) and run: the text, the buttons, Yes and No, a missing villager or store scene.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "work"))

VCVARS = os.environ.get("VF2_VCVARS32")


def gen_text() -> str:
    return (ROOT / "work" / "patch_mobile_furniture_pack.py").read_text(encoding="utf-8").replace("\r\n", "\n")


def function(text: str, head: str) -> str:
    body = text[text.index(head):]
    return body[:body.index("\n}\n") + 3]


# ===================================================================== always
def test_the_row_asks_before_the_age_is_written():
    gen = gen_text()
    apply = function(gen, 'extern "C" void __cdecl VF2ApplyVisibleSpecialUpgrade(int itemId) {')
    case = apply[apply.index("case 0x15A:"):apply.index("case 0x15B:")]
    assert case.index("if (!VF2ConfirmSelectedVillagerAge18()) return;") < case.index("VF2SetSelectedVillagerAge(360)")


def test_the_lines_are_records_after_the_newest_ones():
    import patch_mobile_furniture_pack as G
    keys = [k for k, _ in G.PATCH_TEXT_ROWS]
    # Pick an Event's dialog rows (2026-12-08) came after these four; none of the four moved
    at = keys.index("eString_StoryDescription")
    assert keys[at:at + 4] == ["eString_StoryDescription", "eString_SetAge18Question", "eString_SetAge18Yes",
                               "eString_SetAge18No"]
    # (then Pick an Event's override, questions and needs sentences, area 1 2026-12-11: all after these)
    assert keys[at + 4:at + 8] == ["eString_PickEventCancel", "eString_PickEventPopupNote",
                                   "eString_PickEventEmailNote", "eString_PickEventRefundNote"]
    # (and Marriage Candidates' three messages, owner item #11, after those)
    assert keys[-3:] == list(G.MARRIAGE_CANDIDATES_MESSAGE_KEYS)
    assert all(k.startswith(("eString_PickEvent", "eString_PickNeeds")) for k in keys[at + 8:-3])
    assert dict(G.PATCH_TEXT_ROWS)["eString_SetAge18Question"] == (
        "Set {name}'s age to 18? This changes their age from {age} to 18.")
    ids = [G.patch_text_string_id(k) for k in keys[at:at + 4]]
    assert ids == [0x1010, 0x1011, 0x1012, 0x1013]
    for placeholder in ("__VF2_SET_AGE_18_QUESTION_STRING_ID__", "__VF2_SET_AGE_18_YES_STRING_ID__",
                        "__VF2_SET_AGE_18_NO_STRING_ID__"):
        assert f'("{placeholder}", "eString_SetAge18' in gen_text()


# ===================================================================== the question's C++, compiled and run
HARNESS = r'''
#include <stdio.h>
#include <string.h>
enum StringId { eStringDummy = 0 };
class ldwScene;
class CVillager;
static const char *gStrings[0x2000];
struct theStringManager {
    static theStringManager *Get() { static theStringManager m; return &m; }
    const char *GetString(StringId id) { return gStrings[id] ? gStrings[id] : "?"; }
};
static unsigned char gVillager[0x7000];
static CVillager *gSelected;
static void *gScene = (void *)0x1234;
static CVillager *VF2SelectedVillager() { return gSelected; }
extern "C" void *__cdecl VF2ReviveStoreScene() { return gScene; }
static int gBoxes, gAnswer;
static char gText[512], gFirst[64], gSecond[64];
class ldwDialog { public: virtual ~ldwDialog() {} int DoModal(ldwScene *, bool); };
class theMessageBoxDlg : public ldwDialog {
public:
    const char *text; bool two; const char *a, *b;
    theMessageBoxDlg(const char *t, int, bool tw, char *first, char *second) : text(t), two(tw), a(first), b(second) {}
    virtual ~theMessageBoxDlg() {}
};
int ldwDialog::DoModal(ldwScene *, bool) {
    theMessageBoxDlg *box = static_cast<theMessageBoxDlg *>(this);
    ++gBoxes;
    strncpy(gText, box->text, sizeof gText - 1);
    strncpy(gFirst, box->b, sizeof gFirst - 1);             // the green first button (b) answers 0
    strncpy(gSecond, box->a, sizeof gSecond - 1);
    return box->two ? gAnswer : 0;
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
static void person(const char *name, int units) {
    memset(gVillager, 0, sizeof gVillager);
    strcpy((char *)gVillager + 0x6A64, name);
    *(int *)(gVillager + 0x6A54) = units;
    gSelected = (CVillager *)gVillager;
    gBoxes = 0; gText[0] = 0;
}
int main() {
    int failures = 0;
#define CHECK(x) do { if (!(x)) { printf("FAIL %s\n", #x); ++failures; } else printf("ok %s\n", #x); } while (0)
    gStrings[__Q__] = "Set {name}'s age to 18? This changes their age from {age} to 18.";
    gStrings[__Y__] = "Yes"; gStrings[__N__] = "No";
    person("Bengor", 41 * 20 + 7);
    gAnswer = -1;                                  // No
    CHECK(!VF2ConfirmSelectedVillagerAge18() && gBoxes == 1);
    CHECK(strcmp(gText, "Set Bengor's age to 18? This changes their age from 41 to 18.") == 0);
    CHECK(strcmp(gFirst, "Yes") == 0 && strcmp(gSecond, "No") == 0);
    gAnswer = 0;                                   // Yes
    CHECK(VF2ConfirmSelectedVillagerAge18() && gBoxes == 2);
    person("Tia", 6 * 20);                         // a child going up to 18 asks too
    CHECK(VF2ConfirmSelectedVillagerAge18() && gBoxes == 1 && strstr(gText, "Tia's age") && strstr(gText, "from 6 to"));
    person("Ann", 360);                            // already 18: still asks
    gAnswer = -1;
    CHECK(!VF2ConfirmSelectedVillagerAge18() && gBoxes == 1 && strstr(gText, "from 18 to 18."));
    person("Abcdefghijklmnopqrstuvwxyz", 900);     // the bio's name is 25 bytes at most
    gAnswer = 0;
    CHECK(VF2ConfirmSelectedVillagerAge18() && strstr(gText, "Set Abcdefghijklmnopqrstuvwxy's age") != 0);
    gStrings[__Q__] = "{age} -> 18: {name}?";      // a translation may put the two anywhere
    person("Bengor", 41 * 20);
    CHECK(VF2ConfirmSelectedVillagerAge18() && strcmp(gText, "41 -> 18: Bengor?") == 0);
    gSelected = 0; gBoxes = 0;                     // no one selected: nothing asked, nothing changes
    CHECK(!VF2ConfirmSelectedVillagerAge18() && gBoxes == 0);
    person("Bengor", 41 * 20);
    gScene = 0;                                    // no store scene to show the box over: nothing changes
    CHECK(!VF2ConfirmSelectedVillagerAge18() && gBoxes == 0);
    printf("== %d failure(s) ==\n", failures);
    return failures;
}
'''


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    if not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to Visual Studio's vcvars32.bat")
    out = tmp_path_factory.mktemp("set_age")
    text = function(gen_text(), "static bool VF2ConfirmSelectedVillagerAge18() {")
    ids = dict(Q=0x1001, Y=0x1002, N=0x1003)
    for key, value in (("__VF2_SET_AGE_18_QUESTION_STRING_ID__", hex(ids["Q"])),
                       ("__VF2_SET_AGE_18_YES_STRING_ID__", hex(ids["Y"])),
                       ("__VF2_SET_AGE_18_NO_STRING_ID__", hex(ids["N"]))):
        text = text.replace(key, value)
    assert not re.findall(r"__VF2_[A-Z0-9_]+__", text)
    main = MAIN
    for k, v in ids.items():
        main = main.replace(f"__{k}__", hex(v))
    (out / "age.cpp").write_text(HARNESS + text + main, encoding="utf-8")
    run = subprocess.run(f'"{VCVARS}" >nul && cl /nologo /EHsc /W4 /WX /wd4100 /wd4505 /D_CRT_SECURE_NO_WARNINGS age.cpp /Fe:age.exe',
                         shell=True, cwd=out, capture_output=True, text=True)
    assert run.returncode == 0 and (out / "age.exe").is_file(), run.stdout + run.stderr
    return out / "age.exe"


def test_the_question_runs(harness):
    r = subprocess.run([str(harness)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "FAIL" not in r.stdout and "== 0 failure(s) ==" in r.stdout
