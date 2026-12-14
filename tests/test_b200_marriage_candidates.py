"""Marriage candidates (owner item #11): the Cheat Upgrades row Marriage Candidates (it was Enable Same-Sex Marriage)
chooses Opposite sex (the default), Same sex or Either, one step a purchase. The choice is the row's saved byte at
InventoryManager + 0x14C + 0x2A3: 0 Opposite sex, 1 Same sex, 2 Either (so a save where the old toggle was on reads as
Same sex, and an older executable, which reads every byte but 0 as on, reads Either as Same sex).

* always: the store row, its messages and the Cheat record's wording, in the generator;
* always (unicorn): the real candidate-gender trampoline bytes the generator writes, run for every choice, both heads'
  sexes, the helper's two answers, and a build without Cheat Upgrades;
* with Visual Studio (VF2_VCVARS32): the generator's own C++ (the step, the helper with its GetRandom(2) roll, the
  Cheat record's words) compiled (/W4 /WX) against stand-ins and run.
"""
from __future__ import annotations

import faulthandler
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "work"))

import patch_mobile_furniture_pack as G  # noqa: E402

faulthandler.disable()   # unicorn's first-chance access violations (tests/b200_time_emu.py does the same)

VCVARS = os.environ.get("VF2_VCVARS32")
GEN = ROOT / "work" / "patch_mobile_furniture_pack.py"


def gen_text() -> str:
    return GEN.read_text(encoding="utf-8").replace("\r\n", "\n")


def function(text: str, head: str) -> str:
    body = text[text.index(head):]
    return body[:body.index("\n}\n") + 3]


# ===================================================================== the generator
def test_the_row_names_the_three_choices():
    row = next(i for i in G.CHEAT_UPGRADE_ITEMS if i["item_id"] == G.SAME_SEX_MARRIAGE_ITEM_ID)
    assert row["name"] == "Marriage Candidates" and row["price"] == 0
    assert row["description"].startswith("Opposite sex, Same sex or Either (50% each).")
    assert G.MARRIAGE_CANDIDATE_CHOICES == ("Opposite sex", "Same sex", "Either")
    assert "Enable Same-Sex Marriage" not in G.cheat_log_names_cpp()
    assert '{ 0x14c, L"Marriage Candidates" },' in G.cheat_log_names_cpp()


def test_the_messages_are_records_after_every_earlier_one():
    rows = dict(G.LATE_PATCH_TEXT_ROWS)
    assert [k for k, _t in G.LATE_PATCH_TEXT_ROWS] == list(G.MARRIAGE_CANDIDATES_MESSAGE_KEYS)
    assert not set(G.MARRIAGE_CANDIDATES_MESSAGE_KEYS) & {k for k, _t in G.PATCH_TEXT_ROWS}
    assert [rows[k] for k in G.MARRIAGE_CANDIDATES_MESSAGE_KEYS] == [
        "Marriage candidates: Opposite sex", "Marriage candidates: Same sex",
        "Marriage candidates: Either (the same or the opposite sex, 50% each)"]
    # the next ids after the highest one, the event popup's second writable row (0x1043)
    ids = [G.patch_text_string_id(k) for k in G.MARRIAGE_CANDIDATES_MESSAGE_KEYS]
    assert ids == [0x1044, 0x1045, 0x1046]
    gen = gen_text()
    for placeholder, key in zip(("__VF2_MARRIAGE_CANDIDATES_OPPOSITE_STRING_ID__",
                                 "__VF2_MARRIAGE_CANDIDATES_SAME_STRING_ID__",
                                 "__VF2_MARRIAGE_CANDIDATES_EITHER_STRING_ID__"), G.MARRIAGE_CANDIDATES_MESSAGE_KEYS):
        assert f'("{placeholder}", MARRIAGE_CANDIDATES_MESSAGE_KEYS[' in gen
        assert gen.count(placeholder) == 2                     # used once, filled once
    # patch_string_manager writes them after the popup's rows, each checked against every id already used
    manager = gen[gen.index("    # The records added after the popup's rows (LATE_PATCH_TEXT_ROWS)"):]
    assert "for key, text in LATE_PATCH_TEXT_ROWS:" in manager[:600]
    assert 'raise RuntimeError(f"Late patch text row id {string_id:#x} is already used")' in manager[:600]


# What origin/main (1f80c061) had, read from it: PATCH_TEXT_ROWS' 79 (id, key, text), 0xFF3..0x1041; the event popup's
# two writable rows, 0x1042 and 0x1043; and vf2_patch_strings.json's table, 1497 (id, key, English).
MAIN_PATCH_TEXT_ROWS_SHA256 = "1352bb2914916ef9545724d76177c86f2f3b10942e88fd4bd3f53f75f5f07d44"
MAIN_TABLE_SHA256 = "3b0d3b3a1b8f3eb333bc4dfde70fcd7574e76584afc9e04ccd8f098d181ee51c"
# the only words that changed, in the same records: the store row's own name and description (3851, 3852)
MAIN_ROW_WORDS = {3851: "Enable Same-Sex Marriage",
                  3852: "Enables same-sex marriage candidates. Buy again to disable this toggle."}


def test_every_id_that_existed_keeps_its_id_and_text():
    """The main PC (owner item #11): a translation is keyed by its id, so no record that existed may move. The new
    records only add ids after the highest."""
    import hashlib
    import json
    rows = [(G.patch_text_string_id(k), k, t) for k, t in G.PATCH_TEXT_ROWS]
    assert len(rows) == 79 and rows[0][0] == 0xFF3 and rows[-1][0] == 0x1041
    text = "\n".join(f"{i}\t{k}\t{t}" for i, k, t in rows)
    assert hashlib.sha256(text.encode()).hexdigest() == MAIN_PATCH_TEXT_ROWS_SHA256
    assert [G.event_popup_slot_string_id(i) for i in range(len(G.EVENT_POPUP_SLOT_ROWS))] == [0x1042, 0x1043]
    for path in (ROOT / "src" / "vf2_patch_strings.json", ROOT / "work" / "vf2_patch_strings.json"):
        table = json.loads(path.read_text(encoding="utf-8"))["table"]
        new = {G.patch_text_string_id(k) for k in G.MARRIAGE_CANDIDATES_MESSAGE_KEYS}
        old = sorted((r for r in table if r["id"] not in new), key=lambda r: r["id"])
        assert len(old) == 1497 and all(r["id"] < min(new) for r in old)
        words = {r["id"]: r["english"] for r in old}
        assert (words[3851], words[3852]) == (
            "Marriage Candidates", next(i["description"] for i in G.CHEAT_UPGRADE_ITEMS if i["item_id"] == 0x14C))
        text = "\n".join(f'{r["id"]}\t{r["key"]}\t{MAIN_ROW_WORDS.get(r["id"], r["english"])}' for r in old)
        assert hashlib.sha256(text.encode()).hexdigest() == MAIN_TABLE_SHA256, path


def test_a_purchase_steps_saves_shows_and_logs():
    gen = gen_text()
    apply = function(gen, 'extern "C" void __cdecl VF2ApplyVisibleSpecialUpgrade(int itemId) {')
    case = apply[apply.index("case 0x14C:"):]
    case = case[:case.index("break;")]
    assert case.index("VF2NextMarriageCandidates(") < case.index("SaveCurrentGame();") < case.index(
        "VF2MarriageCandidatesMessage();")
    # buying the row while it is Same sex or Either (its checkmark) steps on through the same apply, so it logs too
    remove = gen[gen.index('extern "C" bool __cdecl VF2RemoveOwnedUpgrade(int itemId) {{'):]
    branch = remove[remove.index("if (itemId == {SAME_SEX_MARRIAGE_ITEM_ID:#x}) {{"):]
    branch = branch[:branch.index("}}")]
    assert "VF2ApplyVisibleSpecialUpgrade(itemId);" in branch and "return true;" in branch
    assert "= 0;" not in branch
    # the Cheat record: its own kind, "Marriage candidates: <old> -> <new>"
    assert "{0x14C, kVF2CheatLogCandidates}" in gen
    assert 'L"Sock pile", L"Armed", L"", L"Marriage candidates",' in gen
    # Either and Same sex both keep every same-sex couple's private romantic time (the old "on" test, unchanged)
    assert "return *VF2CheatToggleActiveByte({SAME_SEX_MARRIAGE_ITEM_ID:#x}) != 0;" in gen


# ===================================================================== the trampoline, run
FLAG = 0x00300000                     # the byte InventoryManager + 0x14C + 0x2A3
CODE = 0x00100000                     # the trampoline
HELPER = 0x00200000                   # _VF2MarriageCandidateSameSex's stand-in: mov eax, answer; clobber ecx/edx; ret
REJOIN = 0x00180000                   # GeneratePeepCandidate + 0x83
STACK = 0x00400000
STOCK = 0x12345600                    # EAX before the trampoline: `setne al` leaves the rest as it was


def run_trampoline(choice: int, head: int, answer: int, cheat_upgrades: bool = True) -> tuple[int, int, int, int]:
    """(eax, helper calls, ecx, edx) after the trampoline ran with the saved byte `choice`, the head's gender in EDI and
    the helper answering `answer`."""
    from unicorn import UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_32, Uc
    from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_EDI, UC_X86_REG_EDX, UC_X86_REG_ESP

    code, fixups = G.marriage_candidate_gender_trampoline(cheat_upgrades)
    struct.pack_into("<I", code, fixups["flag"], FLAG)
    for at, target in ((fixups["rejoin_stock"], REJOIN), (fixups["rejoin_same"], REJOIN), (fixups["helper"], HELPER)):
        struct.pack_into("<i", code, at, target - (CODE + at + 4))
    uc = Uc(UC_ARCH_X86, UC_MODE_32)
    for base in (CODE, HELPER, FLAG, STACK - 0x10000, REJOIN & ~0xFFF):
        uc.mem_map(base, 0x10000)
    uc.mem_write(CODE, bytes(code))
    uc.mem_write(HELPER, b"\xB8" + struct.pack("<I", answer) + b"\xB9\xEE\xEE\x00\x00\xBA\xDD\xDD\x00\x00\xC3")
    uc.mem_write(REJOIN, b"\xF4")
    uc.mem_write(FLAG, bytes([choice]))
    uc.reg_write(UC_X86_REG_ESP, STACK - 0x100)
    uc.reg_write(UC_X86_REG_EDI, head)
    uc.reg_write(UC_X86_REG_EAX, STOCK)
    uc.reg_write(UC_X86_REG_ECX, 0x1111)
    uc.reg_write(UC_X86_REG_EDX, 0x2222)
    calls = []
    uc.hook_add(UC_HOOK_CODE, lambda u, addr, size, data: calls.append(addr), begin=HELPER, end=HELPER)
    uc.emu_start(CODE, REJOIN, count=100)
    assert uc.reg_read(UC_X86_REG_ESP) == STACK - 0x100           # the stack as it was
    return (uc.reg_read(UC_X86_REG_EAX), len(calls), uc.reg_read(UC_X86_REG_ECX), uc.reg_read(UC_X86_REG_EDX))


def test_the_trampoline_is_the_stock_code_for_opposite_sex():
    pytest.importorskip("unicorn")
    for head in (0, 1):                                            # 0 male, 1 female: the candidate the opposite
        assert run_trampoline(0, head, 1) == (STOCK | (1 - head), 0, 0x1111, 0x2222)


@pytest.mark.parametrize("choice", [1, 2, 7])
def test_the_trampoline_asks_the_helper_for_same_sex_or_either(choice):
    pytest.importorskip("unicorn")
    for head in (0, 1):
        # the helper's 1: the head's own sex (EAX = edi & 1, as the old Same sex path); its 0: the stock opposite, every
        # register as the stock code leaves it; ECX and EDX kept either way
        assert run_trampoline(choice, head, 1) == (head, 1, 0x1111, 0x2222)
        assert run_trampoline(choice, head, 0) == (STOCK | (1 - head), 1, 0x1111, 0x2222)


def test_the_trampoline_without_cheat_upgrades_is_always_stock():
    pytest.importorskip("unicorn")
    for choice in (0, 1, 2):
        for head in (0, 1):
            assert run_trampoline(choice, head, 1, cheat_upgrades=False) == (STOCK | (1 - head), 0, 0x1111, 0x2222)


def test_the_trampoline_layout():
    code, fixups = G.marriage_candidate_gender_trampoline(True)
    assert len(code) == 45 and fixups == {"flag": 2, "rejoin_stock": 16, "helper": 24, "rejoin_same": 41}
    assert bytes(code[9:15]) == bytes.fromhex("83FF010F95C0")       # the overwritten native computation, exactly
    assert G.MARRIAGE_CANDIDATE_SAME_SEX_HELPER_SYMBOL == "_VF2MarriageCandidateSameSex"
    src = gen_text()
    patch = src[src.index("def patch_same_sex_marriage(manifest):"):src.index("def patch_villager_same_sex_embrace(")]
    assert "choice_helper_symbol, IMAGE_REL_I386_REL32" in patch
    assert 'extern "C" int __cdecl VF2MarriageCandidateSameSex() {{' in src


# ===================================================================== the C++, compiled and run
HARNESS = r'''
#include <stdio.h>
#include <string.h>
#include <wchar.h>
static unsigned char gByte;
static int gRolls, gRollAnswer, gRollLimit;
static unsigned char *__cdecl VF2CheatToggleActiveByte(int itemId) { return itemId == 0x14C ? &gByte : 0; }
struct ldwGameState { static int __cdecl GetRandom(int limit) { ++gRolls; gRollLimit = limit; return gRollAnswer; } };
struct VF2HistoryText {
    wchar_t s[1024]; int n;
    void Init() { n = 0; s[0] = 0; }
    VF2HistoryText &W(const wchar_t *w) { while (*w && n < 1023) s[n++] = *w++; s[n] = 0; return *this; }
    VF2HistoryText &I(long long v) { wchar_t b[32]; swprintf(b, 32, L"%lld", v); return W(b); }
};
static const wchar_t *VF2CheatLogName(int) { return L"x"; }
'''

MAIN = r'''
int main() {
    int failures = 0;
#define CHECK(x) do { if (!(x)) { printf("FAIL %s\n", #x); ++failures; } else printf("ok %s\n", #x); } while (0)
    // one step a purchase: Opposite sex -> Same sex -> Either -> Opposite sex; any other byte counts as Same sex
    CHECK(VF2NextMarriageCandidates(0) == 1 && VF2NextMarriageCandidates(1) == 2 && VF2NextMarriageCandidates(2) == 0);
    CHECK(VF2NextMarriageCandidates(7) == 2 && VF2NextMarriageCandidates(255) == 2);
    // the trampoline's helper: Same sex always 1 with no roll; Either one GetRandom(2) a candidate, 0 -> the same sex
    gByte = 1; gRolls = 0;
    CHECK(VF2MarriageCandidateSameSex() == 1 && gRolls == 0);
    gByte = 7;
    CHECK(VF2MarriageCandidateSameSex() == 1 && gRolls == 0);
    gByte = 0;
    CHECK(VF2MarriageCandidateSameSex() == 0 && gRolls == 0);
    gByte = 2; gRollAnswer = 0;
    CHECK(VF2MarriageCandidateSameSex() == 1 && gRolls == 1 && gRollLimit == 2);
    gRollAnswer = 1;
    CHECK(VF2MarriageCandidateSameSex() == 0 && gRolls == 2);
    // the Cheat record's words
    static VF2HistoryText t;
    t.Init(); VF2CheatLogValue(t, kVF2CheatLogCandidates, 0); CHECK(!wcscmp(t.s, L"Opposite sex"));
    t.Init(); VF2CheatLogValue(t, kVF2CheatLogCandidates, 1); CHECK(!wcscmp(t.s, L"Same sex"));
    t.Init(); VF2CheatLogValue(t, kVF2CheatLogCandidates, 2); CHECK(!wcscmp(t.s, L"Either"));
    t.Init(); VF2CheatLogValue(t, kVF2CheatLogCandidates, 9); CHECK(!wcscmp(t.s, L"Same sex"));
    printf("== %d failure(s) ==\n", failures);
    return failures;
}
'''


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    if not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to Visual Studio's vcvars32.bat")
    gen = gen_text()
    enum = gen[gen.index("enum { kVF2CheatLogNone,"):]
    enum = enum[:enum.index("};") + 2]
    helper = gen[gen.index('extern "C" int __cdecl VF2MarriageCandidateSameSex() {{'):]
    helper = helper[:helper.index("\n}}\n") + 4]           # an f-string's function: its braces doubled
    helper = helper.replace("{{", "{").replace("}}", "}").replace(
        "{SAME_SEX_MARRIAGE_ITEM_ID:#x}", hex(G.SAME_SEX_MARRIAGE_ITEM_ID))
    armed = function(gen, "static void VF2CheatLogArmedNames(VF2HistoryText &t, long long mask) {")
    text = (HARNESS + enum + "\n" + function(gen, "static unsigned char VF2NextMarriageCandidates(unsigned char now) {")
            + helper + armed + function(gen, "static void VF2CheatLogValue(VF2HistoryText &t, int kind, long long value) {")
            + MAIN)
    assert not re.findall(r"__VF2_[A-Z0-9_]+__", text)
    out = tmp_path_factory.mktemp("candidates")
    (out / "candidates.cpp").write_text(text, encoding="utf-8")
    run = subprocess.run(f'"{VCVARS}" >nul && cl /nologo /EHsc /W4 /WX /wd4100 /wd4505 /D_CRT_SECURE_NO_WARNINGS '
                         'candidates.cpp /Fe:candidates.exe', shell=True, cwd=out, capture_output=True, text=True)
    assert run.returncode == 0 and (out / "candidates.exe").is_file(), run.stdout + run.stderr
    return out / "candidates.exe"


def test_the_cpp_runs(harness):
    r = subprocess.run([str(harness)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "FAIL" not in r.stdout and "== 0 failure(s) ==" in r.stdout
