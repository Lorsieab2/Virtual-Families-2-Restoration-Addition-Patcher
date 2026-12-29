"""A family member whose sex changed (Change sex, Reset to original: runtime/native/b200gender, b200origlook) is one
person in the Family Tree Maker, the Family History reader and the tree file, whichever sex a record shows
(src/vf2_sex_changes.py, the Virtual Villagers patcher's vv_sex_changes.py ported); the Family History log's
"Old gender presentation" / "New gender presentation" lines (Virtual Villagers' look_change_log.h) are written by the
Family History DLL and read here.  The saves are only read; every file is in tmp_path."""
from __future__ import annotations

import json
import re
from pathlib import Path

from test_family_tree import blank_save, by_name, peep, villager, write_save, two_generations  # (src/ on the path)
import vf2_family_history as fh  # noqa: E402
import vf2_genealogy as gen  # noqa: E402
import vf2_save_reader as r  # noqa: E402
import vf2_sex_changes as sc  # noqa: E402
import vf2_tree_memory as mem  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / "runtime" / "native"


def sex_changes(folder: Path, *lines: bytes, slot: int = 1) -> Path:
    path = sc.path(folder, slot)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"".join(lines))
    return path


# ===================================================================== the file and the rule
def test_the_file_is_the_change_sex_dlls():
    assert sc.path(Path("F"), 2) == Path("F") / "Virtual Families 2 Patcher" / "Save 2" / "Data" / "Sex Changes" / \
        "Sex Changes - Save 2.txt"
    gender = (NATIVE / "b200gender" / "b200gender.cpp").read_text(encoding="utf-8")
    assert 'DataPath(gStore.slot, "Sex Changes", ".txt", path, sizeof(path))' in gender
    assert "t.C(from ? 'F' : 'M').C('\\t').C(to ? 'F' : 'M').C('\\t').Bytes(name.b, name.n).S(\"\\r\\n\");" in gender


def test_parse_reads_each_line_and_skips_what_is_not_a_change():
    raw = (b"M\tF\tCal\r\n"
           b"F\tM\tRen\xe9e\r\n"            # a Latin-1 letter: the save's own single byte (vf2_game_text)
           b"M\tM\tSame\r\n"                # no change
           b"X\tF\tOdd\r\n"                 # not a sex
           b"Male\tFemale\tLong\r\n"        # not one letter
           b"broken line\r\n"
           b"F\tM\t\r\n")                   # no name
    assert sc.parse(raw) == [sc.SexChange("M", "F", "Cal"), sc.SexChange("F", "M", "Renée")]


def test_read_and_changed_names(tmp_path):
    assert sc.read(tmp_path, 1) == [] and sc.changed_names(tmp_path, 1) == set()
    sex_changes(tmp_path, b"M\tF\tCal\r\n", b"F\tM\tCal\r\n")
    assert [c.new for c in sc.read(tmp_path, 1)] == ["F", "M"]
    assert sc.changed_names(tmp_path, 1, extra=("Eve", "")) == {"Cal", "Eve"}
    assert sc.changed_names(tmp_path, 2) == set()                          # another slot's file


def test_the_one_rule():
    assert sc.same_sex("Cal", "Male", "male") and sc.same_sex("Cal", "M", "Male")
    assert sc.same_sex("Cal", "Male", None) and sc.same_sex("Cal", "", "Female")     # a side that does not say
    assert not sc.same_sex("Cal", "Male", "Female")
    assert sc.same_sex("Cal", "Male", "Female", {"Cal"})
    assert sc.same_sex(("Calvin", "Cal"), "Male", "Female", {"Cal"})                 # a rename between
    assert sc.record_name("Cal", "Male", "Female") == "Cal"
    assert sc.record_name("Cal", "Male", "Male") is None and sc.record_name("Cal", None, "Female") is None
    assert sc.is_sex_line("  Old sex: Male") and not sc.is_sex_line("  Sex: Male")


# ===================================================================== the Family Tree Maker
def heir_changed_sex() -> bytes:
    """two_generations, but Cal changed sex after inheriting the house: Change sex wrote his villager record and the
    current generation's entry; his entry among generation 1's children keeps the sex he had then."""
    b = bytearray(two_generations())
    villager(b, 5, "Cal", sex=1, head=4, body=4, age=620)
    peep(b, 1, 0, "Cal", sex=1, head=4, body=4, slot=5, heir=0)
    return bytes(b)


def test_an_heir_whose_sex_changed_is_one_person(tmp_path):
    data = heir_changed_sex()
    write_save(tmp_path, data)
    before = gen.load_village(tmp_path, gen.GAME, 1)
    assert sum(p.name == "Cal" for p in before.people.values()) == 2       # without the file: two Cals (as before)
    sex_changes(tmp_path, b"M\tF\tCal\r\n")
    v = gen.load_village(tmp_path, gen.GAME, 1)
    cal = by_name(v, "Cal")
    assert cal.heir and cal.alive and cal.sex == "Female" and cal.generation == 2 and cal.seat == "g1.c0"
    assert v.sex_changed == {"Cal"}


def test_picture_studio_draws_an_heir_whose_sex_changed_once(tmp_path):
    """Picture Studio's From my save builds the family as the Family Tree does: one Cal, drawn with the sex Cal has
    now (the villager record's), never a second Cal "In the Family Tree" with the old sex."""
    import vf2_people_pictures as pp
    import vf2_picture_maker as pm
    write_save(tmp_path, heir_changed_sex())
    assert [it.group for it in pm.saved_items(tmp_path, 1) if it.label == "Cal"] == ["At home", "At home"]
    sex_changes(tmp_path, b"M\tF\tCal\r\n")
    cals = [it for it in pm.saved_items(tmp_path, 1) if it.label == "Cal"]
    assert len(cals) == 1 and cals[0].group == "At home" and cals[0].person.sex == pp.FEMALE


def test_the_villager_record_matches_whichever_sex_the_entry_kept():
    save = r.parse_family_save(heir_changed_sex())
    entry = r.PeepRecord("Cal", True, 0, 4, 4, 5, 0, -1, "", "")
    assert gen.matching_villager(save, entry) is None
    assert gen.matching_villager(save, entry, {"Cal"}) is save.villagers[5]
    dead = bytearray(heir_changed_sex())
    villager(dead, 5, "Cal", sex=1, head=4, body=4, age=620, health=0, active=0)
    save = r.parse_family_save(bytes(dead))
    assert gen._dead_record(save, entry) is None and gen._dead_record(save, entry, {"Cal"}) is save.villagers[5]


ANN = dict(name="Ann", sex=1, head=1, body=1)
BOB = dict(name="Bob", sex=0, head=2, body=2)


def couple(bob_sex: int = 0, ann_sex: int = 1) -> bytes:
    b = blank_save()
    villager(b, 0, **{**ANN, "sex": ann_sex})
    peep(b, 0, 0, "Ann", sex=ann_sex, head=1, body=1, slot=0)
    villager(b, 1, **{**BOB, "sex": bob_sex})
    peep(b, 0, 1, "Bob", sex=bob_sex, head=2, body=2, slot=1)
    return bytes(b)


def open_tree(tmp_path, data: bytes) -> gen.Village:
    write_save(tmp_path, data)
    return gen.load_village(tmp_path, gen.GAME, 1, remember=True)


def test_the_tree_file_keeps_a_spouse_whose_sex_changed(tmp_path):
    open_tree(tmp_path, couple())
    sex_changes(tmp_path, b"M\tF\tBob\r\n")
    v = open_tree(tmp_path, couple(bob_sex=1))
    assert [p.name for p in v.people.values()] == ["Ann", "Bob"] and by_name(v, "Bob").alive
    data = json.loads(mem.tree_file(tmp_path, 1).read_text("utf-8"))
    bobs = [m for m in data["members"]["list"] if m["name"] == "Bob"]
    assert len(bobs) == 1 and bobs[0]["seat"] == "g1.p2" and bobs[0]["sex"] == "Female"
    assert not bobs[0].get("displaced")


def test_a_founder_whose_sex_changed_is_not_a_new_family(tmp_path):
    open_tree(tmp_path, couple())
    sex_changes(tmp_path, b"F\tM\tAnn\r\n")
    v = open_tree(tmp_path, couple(ann_sex=0))
    assert not any("new family" in n for n in v.notes)
    assert not any("earlier family" in p.name for p in mem.tree_file(tmp_path, 1).parent.iterdir())
    assert mem.same_family({"founder": ["Ann", 1, 1, 1]}, {"founder": ["Ann", 0, 1, 1]}, {"Ann"})
    assert not mem.same_family({"founder": ["Ann", 1, 1, 1]}, {"founder": ["Ann", 0, 1, 1]})


# ===================================================================== the Family History log
def appearance(n: int, name: str, old_sex: str, new_sex: str, how: str, extra: str = "") -> str:
    return (f"[2026-12-12 10:0{n}:00] Appearance changed {n}\n  Name: {name}\n  Old head: 2\n  Old body: 2\n"
            f"  New head: 2\n  New body: 2\n  Old sex: {old_sex}\n  New sex: {new_sex}\n{extra}  How: {how}\n"
            "  Generation: 1\n\n")


MARRIAGE = ("[2026-12-12 09:00:00] Marriage 1\n  Family member: Ann\n    Age: 21\n    Sex: Female\n    Head: 1\n"
            "    Body: 1\n  Married: Bob\n    Age: 22\n    Sex: Male\n    Head: 2\n    Body: 2\n"
            "  Current spouse of Ann: Bob\n  Generation: 1\n\n")


def test_the_log_records_a_sex_change_and_a_gender_presentation():
    h = fh.parse(MARRIAGE + appearance(1, "Bob", "Male", "Female", "Change sex")
                 + appearance(2, "Ann", "Female", "Female", "Gender presentation on",
                              "  Old gender presentation: Own look\n  New gender presentation: Other sex's look\n"))
    assert h.sex_changed == {"Bob"}
    assert h.presentations == [("Ann", "Own look", "Other sex's look", "Gender presentation on", 1)]


def test_the_log_alone_keeps_a_spouse_whose_sex_changed_one_person(tmp_path):
    path = gen.slot_root(tmp_path, 1) / "Logs" / "Family History" / "Family History 1.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("Family: Testfamily (Save 1)\n" + MARRIAGE, encoding="utf-8")
    write_save(tmp_path, couple(bob_sex=1))
    before = gen.load_village(tmp_path, gen.GAME, 1)
    assert sum(p.name == "Bob" for p in before.people.values()) == 2      # without a record: the log's Bob is another
    path.write_text("Family: Testfamily (Save 1)\n" + MARRIAGE + appearance(1, "Bob", "Male", "Female", "Change sex"),
                    encoding="utf-8")
    v = gen.load_village(tmp_path, gen.GAME, 1)
    bob = by_name(v, "Bob")
    assert bob.sex == "Female" and bob.alive and "Bob" in v.sex_changed


def test_a_rename_after_a_sex_change_keeps_one_person(tmp_path):
    """Bob married, changed sex, and was renamed Bea, then Beth: the marriage's Bob is the female Beth."""
    renames = "".join(f"[2026-12-12 11:0{n}:00] Renamed {n}\n  Old name: {old}\n  New name: {new}\n  Age: 22\n"
                      f"  Sex: Female\n  Head: 2\n  Body: 2\n  Generation: 1\n\n"
                      for n, (old, new) in enumerate([("Bob", "Bea"), ("Bea", "Beth")], 1))
    log = "Family: Testfamily (Save 1)\n" + MARRIAGE + appearance(1, "Bob", "Male", "Female", "Change sex") + renames
    assert {"Bob", "Bea", "Beth"} <= fh.parse(log).sex_changed
    path = gen.slot_root(tmp_path, 1) / "Logs" / "Family History" / "Family History 1.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(log, encoding="utf-8")
    b = bytearray(couple(bob_sex=1))
    villager(b, 1, "Beth", sex=1, head=2, body=2)
    peep(b, 0, 1, "Beth", sex=1, head=2, body=2, slot=1)
    write_save(tmp_path, bytes(b))
    v = gen.load_village(tmp_path, gen.GAME, 1)
    assert sorted(p.name for p in v.people.values()) == ["Ann", "Beth"]


def test_a_sex_change_only_the_log_has_is_known_before_the_family_is_built(tmp_path):
    """No Sex Changes file, only the log's Appearance changed record: the heir is one person, and the tree file's
    memory keeps one member."""
    path = gen.slot_root(tmp_path, 1) / "Logs" / "Family History" / "Family History 1.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    write_save(tmp_path, two_generations())
    gen.load_village(tmp_path, gen.GAME, 1, remember=True)
    path.write_text("Family: Testfamily (Save 1)\n" + appearance(1, "Cal", "Male", "Female", "Change sex"),
                    encoding="utf-8")
    write_save(tmp_path, heir_changed_sex())
    v = gen.load_village(tmp_path, gen.GAME, 1, remember=True)
    cal = by_name(v, "Cal")
    assert (cal.seat, cal.sex, cal.heir, cal.generation) == ("g1.c0", "Female", True, 2)
    members = json.loads(mem.tree_file(tmp_path, 1).read_text("utf-8"))["members"]["list"]
    assert sum(m["name"] == "Cal" for m in members) == 1

# ===================================================================== the DLLs write the lines
def test_the_family_history_dll_writes_vvs_gender_presentation_lines():
    history = (NATIVE / "b200history" / "b200history.cpp").read_text(encoding="utf-8")
    assert 'return on ? "Other sex\'s look" : "Own look";' in history
    record = history[history.index("static void AppearanceRecord("):]
    record = record[:record.index("\n}\n")]
    assert record.index('"  New sex: "') < record.index('"  Old gender presentation: "') \
        < record.index('"  New gender presentation: "') < record.index('Field(t, "  ", "How", how);')
    assert "&& oldPresentation != newPresentation" in record                 # only when it changed
    for export in ("B200History_AppearanceChanged(int slot", "B200History_AppearanceChangedEx(int slot",
                   "B200History_PresentationChanged(int slot"):
        assert export in history
    old = history[history.index("B200History_AppearanceChanged(int slot"):]
    assert "AppearanceRecord(slot, oldHead, oldBody, newHead, newBody, oldSex, newSex, -1, -1, how);" in old


def test_gender_presentation_and_reset_hand_over_the_presentation():
    gender = (NATIVE / "b200gender" / "b200gender.cpp").read_text(encoding="utf-8")
    body = gender[gender.index("B200Gender_SetPresentation(int slot, int on) {"):]
    body = body[:body.index("\n}\n")]
    assert '"B200History_PresentationChanged"' in body and "logged(slot, 1 - want, want, how);" in body
    assert body.index('"B200History_PresentationChanged"') < body.index('"B200History_AppearanceChanged"')
    orig = (NATIVE / "b200origlook" / "b200origlook.cpp").read_text(encoding="utf-8")
    reset = orig[orig.index("B200OrigLook_Reset(int slot) {"):]
    reset = reset[:reset.index("\n}\n")]
    assert reset.count('Export(L"vf2gender_b200.dll", "B200Gender_Presentation")') == 2
    assert reset.index("oldPresentation = CallSafe") < reset.index('"B200Gender_ResetSex"') \
        < reset.index("newPresentation = CallSafe") < reset.index('"B200History_AppearanceChangedEx"')


def test_change_appearance_hides_the_gender_controls_when_the_row_is_off():
    """As Virtual Villagers (sex_change_ui.h): Change sex... and the Gender presentation box are not shown at all
    without Change Sex and Gender Presentation, never shown greyed out."""
    src = (NATIVE / "b200upgrades" / "b200upgrades.cpp").read_text(encoding="utf-8")
    init = src[src.index("static INT_PTR CALLBACK ChooserProc("):]
    init = init[:init.index("case WM_COMMAND")]
    assert "ShowWindow(GetDlgItem(dlg, ID_CA_SEX), genderHere ? SW_SHOW : SW_HIDE);" in init
    assert "ShowWindow(GetDlgItem(dlg, ID_CA_PRESENTATION), genderHere ? SW_SHOW : SW_HIDE);" in init
    assert not re.search(r"EnableWindow\(GetDlgItem\(dlg, ID_CA_SEX\)", init)
