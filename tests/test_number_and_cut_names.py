"""Number duplicate names in the save and the logs (src/vf2_number_names.py) and Restore names the Details screen cut
short (src/vf2_cut_names.py): Repair Saves & Logs' two renames, and the Family Tree Maker's Number duplicate names
question -- the Virtual Families 1 patcher's tests/test_number_and_cut_names.py on Virtual Families 2's files.

The Virtual Villagers patcher's src/vv_number_names.py and src/vv_cut_names.py, ported. Every test works on a temp copy
of a real ten-generation save (tests/fixtures/vf2_saves/ten_generations_slot4: Brunory, Logino and Lucky are each the
name of two family members) with the data files built beside it and a fake process list; no real save, game or process
is touched.
"""
from __future__ import annotations

import gzip
import json
import struct
import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
import vf2_close_check as cc  # noqa: E402
import vf2_copy_slot as cs  # noqa: E402
import vf2_cut_names as cn  # noqa: E402
import vf2_family_history as FH  # noqa: E402
import vf2_game_text as T  # noqa: E402
import vf2_genealogy as gen  # noqa: E402
import vf2_last_names as L  # noqa: E402
import vf2_log_tools as lt  # noqa: E402
import vf2_names as names  # noqa: E402
import vf2_number_names as nn  # noqa: E402
import vf2_save_backup as sb  # noqa: E402
import vf2_save_reader as r  # noqa: E402
import vf2_tree_last_names as TL  # noqa: E402
import vf2_tree_memory as tm  # noqa: E402
from test_log_tools import Processes  # noqa: E402
from test_sidecar_rekey import kids_sidecar, layers_sidecar, outfits_sidecar, revive_sidecar, skin_sidecar  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "vf2_saves"
NOW = datetime(2026, 12, 13, 12, 0, 0)
SAVE1, PREVIOUS1 = r.save_file_name(1), r.save_file_name(21)
# Marcino (married in, 18) and his wife Jessie are living family members of the fixture's family.
MARCINO = ("Marcino", 38, 28, "Male")
CUT, FULL = "Maximilian Fi", "Maximilian Fitzroy"


def fixture(name: str) -> bytes:
    return gzip.decompress((FIX / name).read_bytes())


@pytest.fixture
def folder(tmp_path):
    where = tmp_path / "Documents" / "LDW" / "Virtual Families 2 - Modded"
    where.mkdir(parents=True)
    (where / r.save_file_name(0)).write_bytes(fixture("settings_slot0.ldw.gz"))
    (where / SAVE1).write_bytes(fixture("ten_generations_slot4.ldw.gz"))
    return where


def history_path(folder: Path) -> Path:
    path = gen.slot_root(folder, 1) / "Logs" / "Family History" / "Family History 1.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def write_log(folder: Path, records: str) -> Path:
    path = history_path(folder)
    path.write_bytes(("Family: Lorsieab2 (Save 1)\r\n" + records).encode("utf-8"))
    return path


def marriage(spouse: str, sex: str = "Male", head: int = 38, body: int = 28, member: str = "Jessie") -> str:
    return (f"[2026-11-05 10:00:00] Marriage 1\r\n  Family member: {member}\r\n    Age: 18\r\n    Sex: Female\r\n"
            f"    Head: 48\r\n    Body: 49\r\n  Married: {spouse}\r\n    Age: 18\r\n    Sex: {sex}\r\n"
            f"    Head: {head}\r\n    Body: {body}\r\n  Current spouse of {member}: {spouse}\r\n  Generation: 10\r\n\r\n")


def renamed(n: int, old: str, new: str) -> str:
    """The Family History DLL's record of the stock cut: CFamilyTree::ChangeName, as a rename in the Details box."""
    return (f"[2026-11-06 1{n}:00:00] Renamed {n}\r\n  Old name: {old}\r\n  New name: {new}\r\n  Age: 18\r\n"
            "  Sex: Male\r\n  Head: 38\r\n  Body: 28\r\n  Generation: 10\r\n\r\n")


def with_name(data: bytes, key: tuple, new: str) -> bytes:
    """The save with one family member renamed everywhere it names them (vf2_tree_last_names.renamed_save)."""
    return TL.renamed_save(data, {key: new}, lambda text: text)


def with_files(folder: Path) -> dict[str, Path]:
    """Children, outfit pictures, Revive, Skin Tones and Furniture Layers files describing the save, for N and N+20."""
    out = {}
    for number in (1, 21):
        data = (folder / r.save_file_name(number)).read_bytes()
        for kind, make in (("Children", kids_sidecar), ("Outfits", outfits_sidecar), ("Revive", revive_sidecar),
                           ("Skin Tones", skin_sidecar), ("Furniture Layers", layers_sidecar)):
            path = cs.sidecar_path(folder, kind, number)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(make(data))
            out[f"{kind} {number}"] = path
    return out


def files(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*")
            if p.is_file() and sb.BACKUPS_FOLDER not in p.relative_to(folder).parts}


def living(folder: Path) -> dict[tuple, str]:
    return {m.key[1:]: m.name for m in L.read_family(folder, 1).members}


# ------------------------------------------------------------------ the stock Details screen's cut


def test_the_cut_is_what_the_stock_details_screen_leaves():
    """The stock box is 147 pixels of Segoe32Bold (runtime/b200_details_sites.py: "Bartholomew Christopher", 275
    pixels, lost its end), and GetText(.., 13h) keeps 18 bytes."""
    font = T.stock_font(T.load_font("Segoe32Bold"))
    assert T.get_width(font, b"Bartholomew Christopher") == 275
    assert cn.details_cut("Bartholomew Christopher") == "Bartholomew"
    assert cn.details_cut(FULL) == CUT and T.get_width(font, CUT.encode()) <= 147 < T.get_width(font, b"Maximilian Fit")
    assert cn.details_cut("i" * 24) == "i" * 18, "a narrow name: GetText keeps 18 bytes"
    assert cn.details_cut("Ann") == "Ann" and cn.details_cut("Zoë Smith") is None
    assert cn.could_be_cut(FULL, CUT)
    assert not cn.could_be_cut("Chapa Wanjiko", "Chapa"), "a name shortened on purpose is not a cut"
    assert not cn.could_be_cut("Ann", "Ann")


# ------------------------------------------------------------------ Restore names the Details screen cut short


@pytest.fixture
def cut_folder(folder):
    """Marcino married Jessie as Maximilian Fitzroy; the stock Details screen cut his name (the Family History DLL
    logged it as a rename) in the save and its previous save."""
    data = with_name((folder / SAVE1).read_bytes(), MARCINO, CUT)
    (folder / SAVE1).write_bytes(data)
    (folder / PREVIOUS1).write_bytes(data)
    write_log(folder, marriage(FULL) + renamed(1, FULL, CUT))
    return folder


def test_check_finds_the_cut_name_and_offers_it_ticked(cut_folder):
    result = lt.check(cut_folder, 1)
    fix = next(f for f in result.repairs if f.id == cn.KIND_ID)
    assert fix.default and fix.renames and not fix.addition and fix.found == 1
    assert fix.title == "Restore names the Details screen cut short"
    assert fix.lines[0].startswith(f"{CUT} -> {FULL} (Male, head 38, body 28, age 18: ")
    assert "(names the Details screen cut short)" in result.text and f"{CUT} -> {FULL}" in result.text
    assert fix not in cc.fixes(result), "renames are never asked about by the close-time check"


def test_repair_restores_the_whole_name_everywhere_backed_up_and_logged(cut_folder):
    sidecars = with_files(cut_folder)
    before = (cut_folder / SAVE1).read_bytes()
    done = lt.repair(cut_folder, 1, {cn.KIND_ID}, processes=Processes(), now=NOW)
    assert [f.id for f in done.done] == [cn.KIND_ID]
    backups = sb.list_backups(cut_folder)
    assert len(backups) == 1 and backups[0].before_repair
    assert (backups[0].path / SAVE1).read_bytes() == before
    assert living(cut_folder)[MARCINO[1:]] == FULL
    after = (cut_folder / SAVE1).read_bytes()
    for kind in ("Children", "Outfits", "Revive", "Skin Tones", "Furniture Layers"):
        assert cs.sidecar_describes(kind, sidecars[f"{kind} 1"].read_bytes(), after), f"{kind}: re-matched"
    text = history_path(cut_folder).read_bytes().decode("utf-8")
    assert f"  Married: {FULL}\r\n" in text and f"  Current spouse of Jessie: {FULL}\r\n" in text
    record = text[text.index("] Renamed 2\r\n"):]
    assert f"  Old name: {CUT}\r\n  New name: {FULL}\r\n  Age: 18\r\n  Sex: Male\r\n  Head: 38\r\n  Body: 28\r\n" in record
    assert "  How: Repair Saves & Logs (Restore names the Details screen cut short)\r\n" in record
    again = lt.check(cut_folder, 1)
    assert not [f for f in again.repairs if f.id in (cn.KIND_ID, "logged_renames")], "nothing offered again"
    assert f"{CUT} -> {FULL}" in lt.describe(done) and "(before repair)" in lt.describe(done)


def test_a_long_whole_name_goes_in_the_names_file(folder):
    full, cut = "Bartholomew Christopher", "Bartholomew"
    (folder / SAVE1).write_bytes(with_name((folder / SAVE1).read_bytes(), MARCINO, cut))
    write_log(folder, marriage(full))
    lt.repair(folder, 1, {cn.KIND_ID}, processes=Processes(), now=NOW)
    member = next(m for m in L.read_family(folder, 1).members if m.key[1:] == MARCINO[1:])
    assert member.name == full and member.stored.endswith(names.MARK) and len(member.stored.encode()) <= 18


@pytest.mark.parametrize("records,why", [
    (marriage(FULL, sex="Female"), "another sex"),
    (marriage(FULL, body=99), "other looks"),
    (marriage(FULL) + "[2026-11-07 10:00:00] Death 1\r\n  Name: Maximilian Fitzroy\r\n  Age at death: 18\r\n"
     "  Sex: Male\r\n  Head: 38\r\n  Body: 28\r\n  Generation: 10\r\n\r\n", "dead"),
    (marriage(FULL) + "[2026-11-07 10:00:00] Evict Family 1\r\n  Family members: Jessie\r\n  Generation: 10\r\n\r\n",
     "another family's records"),
])
def test_what_does_not_agree_is_never_matched(folder, records, why):
    (folder / SAVE1).write_bytes(with_name((folder / SAVE1).read_bytes(), MARCINO, CUT))
    write_log(folder, records)
    assert cn.find(folder, 1).cuts == [], why


def test_a_name_shortened_on_purpose_is_never_restored(folder):
    """"Maximilian" is not what the stock screen leaves of "Maximilian Fitzroy" ("Maximilian Fi"): the player typed it."""
    (folder / SAVE1).write_bytes(with_name((folder / SAVE1).read_bytes(), MARCINO, "Maximilian"))
    write_log(folder, marriage(FULL))
    assert cn.find(folder, 1).cuts == []


def test_a_revived_whole_name_is_matched(folder):
    (folder / SAVE1).write_bytes(with_name((folder / SAVE1).read_bytes(), MARCINO, CUT))
    write_log(folder, marriage(FULL) + f"[2026-11-07 10:00:00] Death 1\r\n  Name: {FULL}\r\n  Sex: Male\r\n"
              "  Head: 38\r\n  Body: 28\r\n\r\n" + f"[2026-11-08 10:00:00] Revived 1\r\n  Name: {FULL}\r\n"
              "  Age: 18\r\n  Sex: Male\r\n  Head: 38\r\n  Body: 28\r\n\r\n")
    assert [c.full for c in cn.find(folder, 1).cuts] == [FULL]


def test_two_whole_names_decide_nothing(folder):
    (folder / SAVE1).write_bytes(with_name((folder / SAVE1).read_bytes(), MARCINO, CUT))
    write_log(folder, marriage(FULL) + marriage("Maximilian Fiddle"))
    found = cn.find(folder, 1)
    assert found.cuts == [] and "could be Maximilian Fiddle or Maximilian Fitzroy" in found.notes[0]


def test_two_living_members_a_sex_change_makes_alike_are_left_alone(folder):
    """Two living family members with the cut name and the same looks, one a man and one a woman: once an Appearance
    changed record says someone of that name changed sex, the whole name could be either's."""
    data = with_name((folder / SAVE1).read_bytes(), MARCINO, CUT)
    (folder / SAVE1).write_bytes(data)
    members = L.read_family(folder, 1).members
    him = next(m for m in members if m.key[1:] == MARCINO[1:])
    other = next(m for m in members if m.key != him.key)
    buf = bytearray(data)
    bio = r.gs_to_file(r.GS_VILLAGERS) + other.slot * r.VILLAGER_RECORD_SIZE + 0x08
    buf[bio + 0x10:bio + 0x10 + 25] = CUT.encode().ljust(25, b"\0")
    struct.pack_into("<i", buf, bio + 0x04, 1)                              # a woman
    struct.pack_into("<2i", buf, bio + 0x2C, him.head, him.body)
    (folder / SAVE1).write_bytes(bytes(buf))
    write_log(folder, marriage(FULL))
    assert [c.member.sex for c in cn.find(folder, 1).cuts] == ["Male"], "the log's man; no sex change on record"
    write_log(folder, marriage(FULL) + "[2026-11-07 10:00:00] Appearance changed 1\r\n  Name: " + CUT
              + "\r\n  Old sex: Female\r\n  New sex: Male\r\n  Generation: 10\r\n\r\n")
    found = cn.find(folder, 1)
    assert found.cuts == [] and len(found.notes) == 1
    assert found.notes[0].startswith(f"2 living family members are called {CUT} (head 38, body 28), so which of them is "
                                     f"{FULL} cannot be told")


def test_a_sex_changes_line_stays_with_a_dead_namesake(folder):
    """The save's Family Tree still names someone dead by the old name: which of the two changed sex cannot be told,
    so the Sex Changes line keeps the name (the renamed member's own older entry is no namesake)."""
    import vf2_looks_files as LF
    import vf2_sex_changes as SC
    data = (folder / SAVE1).read_bytes()
    save = r.parse_family_save(data)
    him = next(v for v in save.villagers if (v.name, v.head, v.body) == ("Marcino", 38, 28))
    path = SC.path(folder, 1)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"M\tF\tMarcino\r\n")

    def carried(before: bytes) -> list:
        after = L.renamed_save(before, L.read_family(folder, 1).members, {MARCINO: "Marcino Lee"})
        assert r.parse_family_save(after).villagers[him.slot].name == "Marcino Lee"
        return [new for p, _old, new in LF.carry_renames(folder, 1, before, after) if p == path]

    assert carried(data) == [b"M\tF\tMarcino Lee\r\n"]
    buf = bytearray(data)
    peep = r.gs_to_file(r.GS_FAMILY_TREE) + 4 + 0x04                        # the founder, ten generations back
    buf[peep:peep + 25] = b"Marcino".ljust(25, b"\0")
    (folder / SAVE1).write_bytes(bytes(buf))
    assert carried(bytes(buf)) == []

def test_refused_while_the_game_runs_and_nothing_changes(cut_folder):
    before = files(cut_folder)
    with pytest.raises(lt.GameRunning):
        lt.repair(cut_folder, 1, {cn.KIND_ID}, processes=Processes(running=True), now=NOW)
    assert files(cut_folder) == before and not (cut_folder / sb.BACKUPS_FOLDER).exists()


def test_a_failed_write_puts_every_file_back(cut_folder, monkeypatch):
    with_files(cut_folder)
    before = files(cut_folder)
    real = lt._write
    calls = []

    def failing(path, data):
        calls.append(path)
        if len(calls) == 3:
            raise OSError("disk full")
        return real(path, data)

    monkeypatch.setattr(lt, "_write", failing)
    with pytest.raises(lt.LogToolError, match="every file was put back"):
        lt.repair(cut_folder, 1, {cn.KIND_ID}, processes=Processes(), now=NOW)
    assert files(cut_folder) == before


# ------------------------------------------------------------------ Number duplicate names

DUPLICATES = ["Brunory -> Brunory I", "Brunory -> Brunory II", "Logino -> Logino I", "Logino -> Logino II",
              "Lucky -> Lucky I", "Lucky -> Lucky II"]


def test_check_offers_the_numbering_ticked_and_the_close_time_check_never_asks(folder):
    result = lt.check(folder, 1)
    fix = next(f for f in result.repairs if f.id == nn.KIND_ID)
    assert fix.default and fix.renames and not fix.addition and fix.found == 6
    assert fix.title == "Number duplicate names (Soda I, Soda II...), in the game and the logs"
    assert [line.split(" (")[0] for line in fix.lines[:6]] == DUPLICATES
    assert "Family tree (duplicate names)" in result.text
    assert fix not in cc.fixes(result)
    asked = []
    cc.check_after_close(folder, 0, ask=lambda t: asked.append(t) or False, tell=lambda *a, **k: None,
                         processes=Processes())
    assert not [t for t in asked if "Brunory I" in t]


def test_repair_numbers_them_in_the_save_the_logs_and_every_file(folder):
    village = gen.load_village(folder, slot=1, remember=True)      # the Family Tree Maker's memory of the family
    brunory = sorted((p for p in village.known() if p.name == "Brunory"), key=lambda p: p.order_key())
    tree = tm.tree_file(folder, 1)
    data = json.loads(tree.read_text("utf-8"))
    data["edits"] = {"entries": {f"Brunory|{p.head}|{p.body}": {"colour": c} for p, c in zip(brunory, ("red", "blue"))}}
    tree.write_text(json.dumps(data), encoding="utf-8")
    first = brunory[0]
    log = write_log(folder, f"[2026-11-01 10:00:00] Left Home 1\r\n  Name: Brunory\r\n  Age: 19\r\n  Sex: Male\r\n"
                            f"  Head: {first.head}\r\n  Body: {first.body}\r\n  What happened: Brunory is going to "
                            "college!\r\n  Generation: 3\r\n\r\n")
    done = lt.repair(folder, 1, {nn.KIND_ID}, processes=Processes(), now=NOW)
    assert [f.id for f in done.done] == [nn.KIND_ID]
    known = {(p.name, p.head, p.body) for p in gen.load_village(folder, slot=1).known()}
    assert {("Brunory I", first.head, first.body), ("Brunory II", brunory[1].head, brunory[1].body)} <= known
    assert not {n for n, _h, _b in known} & {"Brunory", "Logino", "Lucky"}
    text = log.read_bytes().decode("utf-8")
    assert "  Name: Brunory I\r\n" in text
    records = FH.entries(FH.log_text(log.read_bytes()))
    renames = [(e.get("Old name"), e.get("New name"), e.get("How")) for e in records if e.kind == "Renamed"]
    assert sorted(old + " -> " + new for old, new, _how in renames) == DUPLICATES
    assert {how for _o, _n, how in renames} == {"Repair Saves & Logs (Number duplicate names (Soda I, Soda II...), "
                                               "in the game and the logs)"}
    assert set(json.loads(tree.read_text("utf-8"))["edits"]["entries"]) == {
        f"Brunory I|{first.head}|{first.body}", f"Brunory II|{brunory[1].head}|{brunory[1].body}"}
    again = lt.check(folder, 1)
    assert not [f for f in again.repairs if f.id in (nn.KIND_ID, "logged_renames")], "nothing offered again"


# ---------------------------------------------------------------- the save's Number Names file (vf2numbers_b200.dll's)
def test_the_file_reads_as_the_dll_writes_it(tmp_path):
    path = nn.setting_path(tmp_path, 1)
    assert path == tmp_path / "Virtual Families 2 Patcher" / "Save 1" / "Data" / "Number Names" / \
        "Virtual Families 2 Number Names - Save 1.dat"
    assert nn.read_auto(tmp_path, 1) is True and nn.read_used(tmp_path, 1) == {}, "no file: on, nothing used"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"VF2 NUMBER NAMES v1\nauto\ton\nused\tCid\t2\nused\tZo\xc3\xab\t3\nused\tCid\tx\n")
    assert nn.read_auto(tmp_path, 1) is True and nn.read_used(tmp_path, 1) == {"Cid": {2}, "Zo\u00eb": {3}}
    path.write_bytes(b"\xef\xbb\xbfVF2 NUMBER NAMES v1\r\nauto\toff\r\n")
    assert nn.read_auto(tmp_path, 1) is False, "a BOM and CRLF are read, as the DLL reads them"
    path.write_bytes(b"VF1 NUMBER NAMES v1\nauto\toff\nused\tCid\t2\n")
    assert nn.read_auto(tmp_path, 1) is True and nn.read_used(tmp_path, 1) == {}, "not this patcher's file"
    assert nn.render(False, {"Cid": {3, 2}}) == b"VF2 NUMBER NAMES v1\nauto\toff\nused\tCid\t2\nused\tCid\t3\n"


def test_a_number_the_file_keeps_is_never_given_again(folder):
    path = nn.setting_path(folder, 1)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"VF2 NUMBER NAMES v1\nauto\ton\nused\tBrunory\t2\n")   # a Brunory II given at a birth
    wanted = nn.pending(folder, 1)
    assert sorted(v for v in wanted.renamed.values() if v.startswith("Brunory")) == ["Brunory I", "Brunory III"]
    assert wanted.used["Brunory"] == {1, 2, 3}


ALL_NUMBERED = (b"used\tBrunory\t1\nused\tBrunory\t2\nused\tLogino\t1\nused\tLogino\t2\n"
                b"used\tLucky\t1\nused\tLucky\t2\n")


def test_the_repair_keeps_every_number_in_the_file(folder):
    path = nn.setting_path(folder, 1)
    assert not path.exists()
    lt.repair(folder, 1, {nn.KIND_ID}, processes=Processes(), now=NOW)
    assert path.read_bytes() == b"VF2 NUMBER NAMES v1\nauto\ton\n" + ALL_NUMBERED
    path.write_bytes(b"VF2 NUMBER NAMES v1\nauto\toff\nused\tSoda\t4\n")
    assert nn.read_used(folder, 1) == {"Soda": {4}}
    assert nn.file_after(folder, 1, nn.pending(folder, 1))[2] == \
        b"VF2 NUMBER NAMES v1\nauto\toff\n" + ALL_NUMBERED + b"used\tSoda\t4\n", "the setting kept"


def test_a_file_that_is_not_ours_is_never_replaced(folder):
    path = nn.setting_path(folder, 1)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"something else\n")
    fix = next(f for f in lt.check(folder, 1).repairs if f.id == nn.KIND_ID)
    assert path not in [c.path for c in fix.changes]
    lt.repair(folder, 1, {nn.KIND_ID}, processes=Processes(), now=NOW)
    assert path.read_bytes() == b"something else\n"


@pytest.mark.skipif(sys.platform != "win32", reason="the \\\\?\\ form is Windows'")
def test_the_file_is_read_past_max_path_as_the_other_save_tools_read_theirs(tmp_path, monkeypatch):
    """A save folder whose Number Names file lies past MAX_PATH (260 characters), on a machine without long paths
    (tests/test_save_long_paths.py no_long_paths): the file is read in the long-path form (vf2_long_paths), as the
    repair writer and the other save tools read theirs, so its "off" stays off, its numbers count, the numbering's
    repair knows the bytes it replaces and the setting can be changed (Codex on #732)."""
    from test_save_long_paths import no_long_paths
    import vf2_long_paths as lp
    folder = tmp_path / ("d" * max(1, 200 - len(str(tmp_path)) - 1))
    path = nn.setting_path(folder, 1)
    assert not lp.too_long(folder) and lp.too_long(path)
    lp.long_path(path.parent).mkdir(parents=True)
    data = b"VF2 NUMBER NAMES v1\nauto\toff\nused\tCid\t2\n"
    lp.long_path(path).write_bytes(data)
    no_long_paths(monkeypatch)
    assert nn.read_auto(folder, 1) is False and nn.read_used(folder, 1) == {"Cid": {2}}
    assert nn.file_after(folder, 1, nn.Numbering(used={"Cid": {2, 3}})) == (
        path, data, b"VF2 NUMBER NAMES v1\nauto\toff\nused\tCid\t2\nused\tCid\t3\n")
    assert lt.save_number_auto(folder, 1, True, processes=Processes()) is True
    assert lp.long_path(path).read_bytes() == b"VF2 NUMBER NAMES v1\nauto\ton\nused\tCid\t2\n"


def test_the_order_is_the_one_asked_for(folder):
    """Jessie (18) and her son Doc (0), both renamed Wren: oldest first by appearance, youngest first when asked."""
    data = with_name(with_name((folder / SAVE1).read_bytes(), ("Jessie", 48, 49, "Female"), "Wren"),
                     ("Doc", 6, 29, "Male"), "Wren")
    (folder / SAVE1).write_bytes(data)
    appearance, youngest = nn.pending(folder, 1), nn.pending(folder, 1, "youngest")
    assert {k: v for k, v in appearance.renamed.items() if k[0] == "Wren"} == {
        ("Wren", 48, 49, "Female"): "Wren I", ("Wren", 6, 29, "Male"): "Wren II"}
    assert {k: v for k, v in youngest.renamed.items() if k[0] == "Wren"} == {
        ("Wren", 48, 49, "Female"): "Wren II", ("Wren", 6, 29, "Male"): "Wren I"}
    lt.repair(folder, 1, {nn.KIND_ID}, processes=Processes(), now=NOW, number_order="youngest")
    known = {(p.name, p.head, p.body, p.sex) for p in gen.load_village(folder, slot=1).known()}
    assert {(new, *key[1:]) for key, new in youngest.renamed.items()} <= known


def test_namesakes_of_the_same_looks_keep_their_name_and_are_listed(folder):
    """A second Brunory with the first one's head, body and sex cannot be told apart from him in the records: the two
    keep their name and are listed, never guessed; the other Brunory is numbered around them."""
    import dataclasses
    village = gen.load_village(folder, slot=1)
    first = next(p for p in village.known() if p.name == "Brunory" and (p.head, p.body) == (8, 32))
    twin = dataclasses.replace(first, id=max(village.people) + 1)
    village.people[twin.id] = twin
    wanted = nn.numbering(village)
    assert ("Brunory", 8, 32, "Male") not in wanted.renamed
    assert wanted.renamed[("Brunory", 6, 23, "Male")] == "Brunory III", "the two take I and II as one block"
    assert any("2 family members are called Brunory and look the same" in note for note in wanted.notes)


def test_the_cut_names_are_restored_first_and_the_numbering_planned_again(folder):
    """Marcino's name was cut to "Maximilian Fi" and his wife is called that too: restoring his whole name first
    leaves her nobody to be numbered with, so only the family's other namesakes are numbered."""
    jessie = ("Jessie", 48, 49, "Female")
    data = with_name(with_name((folder / SAVE1).read_bytes(), MARCINO, CUT), jessie, CUT)
    (folder / SAVE1).write_bytes(data)
    write_log(folder, marriage(FULL, member=CUT))
    assert any(line.startswith(f"{CUT} -> {CUT} I") for line in nn.pending(folder, 1).lines), "before: numbered"
    done = lt.repair(folder, 1, {cn.KIND_ID, nn.KIND_ID}, processes=Processes(), now=NOW)
    assert [f.id for f in done.done] == [cn.KIND_ID, nn.KIND_ID]
    assert living(folder)[MARCINO[1:]] == FULL and living(folder)[jessie[1:]] == CUT
    records = FH.entries(FH.log_text(history_path(folder).read_bytes()))
    news = [e.get("New name") for e in records if e.kind == "Renamed"]
    assert news[0] == FULL and "Brunory I" in news and not {CUT + " I", CUT + " II"} & set(news)


# ------------------------------------------------------------------ the windows


def walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from walk(child)


@pytest.fixture(scope="module")
def tk_root():
    """One Tk root for the module, as tests/test_family_tree.py keeps."""
    import tkinter as tk
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no Tk display: {exc}")
    root.withdraw()
    yield root
    for pending in root.tk.splitlist(root.tk.call("after", "info")):
        root.tk.call("after", "cancel", pending)
    root.destroy()


class FakeApp:
    def __init__(self, root):
        self.root = root
        self.tree_style = None
        self.tree_window = {}
        self.logged = []

    def _run_with_wait(self, label, func, keep_open=False):
        return func()

    def _save_settings(self):
        pass

    def _append_log(self, text):
        self.logged.append(text)


def tree_editor(tk_root, folder, order="appearance"):
    import vf2_family_tree as ft
    import vf2_family_tree_window as w
    village = gen.load_village(folder, gen.GAME, 1, remember=True)
    app = FakeApp(tk_root)
    edits = ft.Edits()
    edits.number_order = order
    editor = w.TreeEditor(app, folder, gen.GAME, 1, gen.GAME_TITLE, None, village, edits)
    editor.withdraw()
    return editor, app


@pytest.mark.parametrize("answer", [False, True])
def test_the_tree_asks_before_numbering_the_save_and_cancel_changes_nothing(tk_root, folder, monkeypatch, answer):
    import vf2_family_tree_window as w
    monkeypatch.setattr(sb, "WindowsProcesses", Processes)
    asked, shown = [], []
    monkeypatch.setattr(w.messagebox, "askokcancel", lambda title, text, **k: asked.append(text) or answer)
    monkeypatch.setattr(w.messagebox, "askyesno", lambda *a, **k: pytest.fail(f"asked again: {a}"))
    monkeypatch.setattr(w.messagebox, "showinfo", lambda title, text, **k: shown.append(text))
    monkeypatch.setattr(w.messagebox, "showerror", lambda title, text, **k: shown.append("ERROR " + text))
    youngest = nn.pending(folder, 1, "youngest")
    editor, app = tree_editor(tk_root, folder, "youngest")
    try:
        before = (folder / SAVE1).read_bytes()
        editor._number_names()
        assert editor.edits.number_names, "numbered on the tree either way"
        assert len(asked) == 1 and "Also number them in the game's save and logs?" in asked[0]
        assert "by age now, youngest first" in asked[0]
        if not answer:
            assert (folder / SAVE1).read_bytes() == before
            assert not (folder / sb.BACKUPS_FOLDER).exists() and shown == [] and app.logged == []
            return
        known = {(p.name, p.head, p.body, p.sex) for p in gen.load_village(folder, slot=1).known()}
        assert {(new, *key[1:]) for key, new in youngest.renamed.items()} <= known, "the tree's order"
        assert sb.list_backups(folder)[0].before_repair
        assert shown and shown[-1].startswith("6 family member(s) numbered in the save and the logs"), shown
        assert app.logged and "Number Duplicate Names (Family Tree Maker)" in app.logged[0] and "Lucky -> Lucky" in \
            app.logged[0]
        assert {"Brunory I", "Brunory II"} <= {p.name for p in editor.village.known()}
    finally:
        editor.destroy()


def test_the_tree_sends_the_player_to_repair_first_while_a_cut_name_is_in_the_save(tk_root, cut_folder, monkeypatch):
    import vf2_family_tree_window as w
    shown = []
    monkeypatch.setattr(w.messagebox, "askokcancel", lambda *a, **k: True)
    monkeypatch.setattr(w.messagebox, "showinfo", lambda title, text, **k: shown.append(text))
    editor, app = tree_editor(tk_root, cut_folder)
    try:
        before = (cut_folder / SAVE1).read_bytes()
        editor._number_names()
        assert shown and "Restore them first with Repair Saves & Logs" in shown[0]
        assert (cut_folder / SAVE1).read_bytes() == before and app.logged == []
    finally:
        editor.destroy()


def test_the_checklist_shows_both_rows_and_the_run_log_gets_every_change(tk_root, folder, tmp_path, monkeypatch):
    import offline_vf2_patcher_gui as gui
    import vf2_rename_family as rename
    import vf2_tools_gui as tools
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "s.json")
    monkeypatch.setattr(sb, "documents_folder", lambda: folder.parents[1])
    monkeypatch.setattr(sb, "WindowsProcesses", Processes)
    shown = []
    for name in ("showinfo", "showerror"):
        monkeypatch.setattr(tools.messagebox, name, lambda *a, _n=name, **k: shown.append((_n, a)))
    app = gui.VF2PatcherGUI(tk_root)
    app._run_with_wait = lambda message, work, keep_open=False: work()
    dialog = app.repair_saves_and_logs()
    info = next(i for i in rename.read_slots(folder) if i.slot == 1)
    checklist = app._repair_logs(dialog, folder, info)
    ticks = dict((fix_id, var.get()) for fix_id, var in checklist._vf2_ticks)
    assert ticks.get(nn.KIND_ID) is True
    texts = [str(w.cget("text")) for w in walk(checklist) if w.winfo_class() in ("TLabel", "TCheckbutton")]
    assert any(t.startswith("Number duplicate names (Soda I, Soda II...), in the game and the logs: 6 found")
               for t in texts)
    assert any(t.startswith("Restore names the Details screen cut short: 0 found") for t in texts)
    for fix_id, var in checklist._vf2_ticks:
        var.set(fix_id == nn.KIND_ID)
    checklist._vf2_start()
    assert shown[-1][0] == "showinfo" and "Lucky -> Lucky II" in shown[-1][1][1]
    run_log = app.log_text.get("1.0", "end")
    assert "Repair Saves & Logs: Save 1" in run_log and "Brunory -> Brunory I" in run_log and "(before repair)" in run_log
    dialog.destroy()


# ---------------------------------------------------------------- the save's automatic numbering setting (Repair)
def test_the_auto_tick_follows_the_virtual_villagers_rule():
    import vf2_tools_gui as tools
    assert tools.auto_number_tick(True, True, False, False) == (True, True), "on with names: ticked by the setting"
    assert tools.auto_number_tick(True, True, True, False) == (True, False), "a tick the player made stays theirs"
    assert tools.auto_number_tick(False, True, True, True) == (False, False), "off: the setting's tick taken back"
    assert tools.auto_number_tick(False, True, True, False) == (True, False), "off: the player's tick stays"
    assert tools.auto_number_tick(True, False, False, False) == (False, False), "nothing to number"


def test_the_setting_is_kept_with_the_numbers_and_refused_while_the_game_runs(folder):
    path = nn.setting_path(folder, 1)
    assert lt.save_number_auto(folder, 1, True, processes=Processes()) is False, "no file is on: nothing to write"
    assert not path.exists()
    assert lt.save_number_auto(folder, 1, False, processes=Processes()) is True
    assert path.read_bytes() == b"VF2 NUMBER NAMES v1\nauto\toff\n" and nn.read_auto(folder, 1) is False
    path.write_bytes(b"VF2 NUMBER NAMES v1\nauto\toff\nused\tCid\t2\n")
    with pytest.raises(lt.GameRunning):
        lt.save_number_auto(folder, 1, True, processes=Processes(running=True))
    assert lt.save_number_auto(folder, 1, True, processes=Processes()) is True
    assert path.read_bytes() == b"VF2 NUMBER NAMES v1\nauto\ton\nused\tCid\t2\n", "the numbers kept"
    path.write_bytes(b"something else\n")
    with pytest.raises(lt.LogToolError, match="not this patcher's file"):
        lt.save_number_auto(folder, 1, False, processes=Processes())
    assert path.read_bytes() == b"something else\n"


def test_a_repair_of_the_setting_alone_backs_the_save_folder_up_first(folder):
    # The Virtual Villagers patcher's Repair backs the save folder up whatever is ticked (approve_repair).
    with pytest.raises(lt.GameRunning):
        lt.back_up(folder, processes=Processes(running=True))
    done = lt.back_up(folder, processes=Processes())
    assert done.backup_folder.is_dir() and any(done.backup_folder.rglob("*.*"))


def test_the_checklist_holds_the_numbering_while_automatic_and_keeps_the_setting(tk_root, folder, tmp_path,
                                                                                  monkeypatch):
    import offline_vf2_patcher_gui as gui
    import vf2_rename_family as rename
    import vf2_tools_gui as tools
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "s.json")
    monkeypatch.setattr(sb, "documents_folder", lambda: folder.parents[1])
    monkeypatch.setattr(sb, "WindowsProcesses", Processes)
    shown = []
    for name in ("showinfo", "showerror"):
        monkeypatch.setattr(tools.messagebox, name, lambda *a, _n=name, **k: shown.append((_n, a)))
    app = gui.VF2PatcherGUI(tk_root)
    app._run_with_wait = lambda message, work, keep_open=False: work()
    dialog = app.repair_saves_and_logs()
    info = next(i for i in rename.read_slots(folder) if i.slot == 1)
    checklist = app._repair_logs(dialog, folder, info)
    rows = dict(checklist._vf2_rows)
    ticks = dict(checklist._vf2_ticks)
    assert str(rows["number_names_auto"].cget("text")).startswith("Number family members who share a name "
                                                                    "automatically")
    assert checklist._vf2_number_auto.get() is True, "no file: on"
    assert ticks[nn.KIND_ID].get() is True and rows[nn.KIND_ID].instate(["disabled"]), "held ticked while on"
    checklist._vf2_number_auto.set(False)
    assert not rows[nn.KIND_ID].instate(["disabled"]) and ticks[nn.KIND_ID].get() is True, "the default tick stays"
    for fix_id, var in checklist._vf2_ticks:
        var.set(False)
    before = {p for p in folder.rglob("*") if p.is_file()}
    checklist._vf2_start()                      # only the setting changed: a Repair as VV's, backed up first
    kind, (title, report) = shown[-1]
    assert kind == "showinfo" and title == "Repair Saves & Logs"
    assert report.startswith("Number family members who share a name automatically: off.\nBackup: "), report
    backups = [p for p in folder.rglob("*") if p.is_file() and p not in before and "Backups" in p.parts]
    assert backups, "the save folder was backed up first"
    assert nn.setting_path(folder, 1).read_bytes() == b"VF2 NUMBER NAMES v1\nauto\toff\n"
    assert "Number family members who share a name automatically: off." in app.log_text.get("1.0", "end")
    dialog.destroy()



# ---------------------------------------------------------------- a link in the way, a setting not kept, read again
def junction(link, target) -> None:
    """A directory junction (mklink /J) at ``link`` naming ``target``; skips the test where none can be made."""
    import subprocess
    made = subprocess.run(["cmd.exe", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, text=True)
    if made.returncode != 0:
        pytest.skip("mklink /J is not available here: " + made.stdout + made.stderr)


def test_the_setting_is_never_written_through_a_link(folder, tmp_path):
    # As every other writer of the save folder: a junction on the way would put the file outside the save.
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    data = nn.setting_path(folder, 1).parent
    data.parent.mkdir(parents=True)
    junction(data, elsewhere)
    with pytest.raises(lt.LogToolError, match="is a link"):
        lt.save_number_auto(folder, 1, False, processes=Processes())
    assert list(elsewhere.iterdir()) == [], "nothing written where the link points"
    fix = next(f for f in lt.check(folder, 1).repairs if f.id == nn.KIND_ID)
    assert nn.setting_path(folder, 1) not in [c.path for c in fix.changes], "nor by the numbering"


def checklist_for(tk_root, folder, tmp_path, monkeypatch):
    import offline_vf2_patcher_gui as gui
    import vf2_rename_family as rename
    import vf2_tools_gui as tools
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "s.json")
    monkeypatch.setattr(sb, "documents_folder", lambda: folder.parents[1])
    monkeypatch.setattr(sb, "WindowsProcesses", Processes)
    shown = []
    for name in ("showinfo", "showerror"):
        monkeypatch.setattr(tools.messagebox, name, lambda *a, _n=name, **k: shown.append((_n, a)))
    app = gui.VF2PatcherGUI(tk_root)
    app._run_with_wait = lambda message, work, keep_open=False: work()
    dialog = app.repair_saves_and_logs()
    info = next(i for i in rename.read_slots(folder) if i.slot == 1)
    checklist = app._repair_logs(dialog, folder, info)
    for _fix_id, var in checklist._vf2_ticks:
        var.set(False)
    return app, dialog, checklist, shown


def test_a_setting_not_kept_is_said_in_the_summary_and_the_run_log(tk_root, folder, tmp_path, monkeypatch):
    app, dialog, checklist, shown = checklist_for(tk_root, folder, tmp_path, monkeypatch)
    checklist._vf2_number_auto.set(False)

    def refused(*args, **kwargs):
        raise lt.LogToolError("the disk is full")

    monkeypatch.setattr(lt, "save_number_auto", refused)
    checklist._vf2_start()
    not_kept = "The numbering setting was not kept. the disk is full"
    assert shown[-1][0] == "showinfo" and not_kept in shown[-1][1][1], shown
    assert not_kept in app.log_text.get("1.0", "end")
    assert nn.read_auto(folder, 1) is True
    dialog.destroy()


def test_the_setting_is_read_again_at_each_repair(tk_root, folder, tmp_path, monkeypatch):
    # The setting kept meanwhile (another Repair, or the Family Tree Maker's): this Repair has no change to report.
    app, dialog, checklist, shown = checklist_for(tk_root, folder, tmp_path, monkeypatch)
    checklist._vf2_number_auto.set(False)
    lt.save_number_auto(folder, 1, False, processes=Processes())
    checklist._vf2_start()
    assert not any("automatically: off." in str(args) for _kind, args in shown), shown
    assert "automatically: off." not in app.log_text.get("1.0", "end")
    dialog.destroy()


# ---------------------------------------------------------------- the earlier family's file waits to be set aside
EARLIER_NUMBERS = b"VF2 NUMBER NAMES v1\nauto\ton\nused\tBrunory\t7\n"
WAITING_NUMBERS = b"VF2 NUMBER NAMES v1\nauto\ton\nused\tCole\t2\n"


def waiting_numbers(folder: Path, numbered: int = 1) -> Path:
    """vf2lastnames_b200.dll could not set the earlier family's Number Names file aside: it stays as it is, the
    family's numbers are in the waiting file beside it, and ``numbered`` families that began while it waited are kept
    in "(earlier family) <k>.dat"."""
    live = nn.setting_path(folder, 1)
    live.parent.mkdir(parents=True, exist_ok=True)
    live.write_bytes(EARLIER_NUMBERS)
    nn.waiting_path(folder, 1).write_bytes(WAITING_NUMBERS)
    for k in range(2, 2 + numbered):
        live.with_name(f"{live.stem} (earlier family) {k}.dat").write_bytes(b"VF2 NUMBER NAMES v1\nused\tDunn\t2\n")
    return live


def test_the_waiting_number_names_file_is_said_with_its_lines_and_numbered_files(folder):
    live = nn.setting_path(folder, 1)
    assert nn.waiting_state(folder, 1) is None and nn.numbered_paths(folder, 1) == []
    waiting_numbers(folder, numbered=2)
    live.with_name(f"{live.stem} (earlier family) 5x.dat").write_bytes(b"not numbered\n")
    live.with_name("Virtual Families 2 Number Names - Save 2 (earlier family) 3.dat").write_bytes(b"another slot\n")
    waits = nn.waiting_state(folder, 1)
    assert waits.record == live and waits.path == nn.waiting_path(folder, 1)
    assert waits.lines == ["auto\ton", "used\tCole\t2"], "the waiting file's lines, after its header"
    assert [p.name for p in waits.numbered] == [f"{live.stem} (earlier family) 2.dat",
                                                f"{live.stem} (earlier family) 3.dat"]


def test_the_numbering_and_the_setting_write_the_waiting_file_never_the_earlier_familys(folder):
    live = waiting_numbers(folder)
    fix = next(f for f in lt.check(folder, 1).repairs if f.id == nn.KIND_ID)
    assert live not in [c.path for c in fix.changes] and nn.waiting_path(folder, 1) in [c.path for c in fix.changes]
    assert "Cole II" in nn.taken_names(nn.read_used(folder, 1)), "the waiting file's numbers, never the earlier's"
    assert lt.save_number_auto(folder, 1, False, processes=Processes()) is True
    assert live.read_bytes() == EARLIER_NUMBERS
    assert nn.waiting_path(folder, 1).read_bytes() == b"VF2 NUMBER NAMES v1\nauto\toff\nused\tCole\t2\n"


def test_the_checklist_says_plainly_the_number_names_file_waits_and_keeps_the_setting_in_the_waiting_file(
        tk_root, folder, tmp_path, monkeypatch):
    live = waiting_numbers(folder)
    app, dialog, checklist, shown = checklist_for(tk_root, folder, tmp_path, monkeypatch)
    text = checklist._vf2_numbers_waiting_var.get()
    assert "is waiting to be set aside" in text and live.name in text, text
    assert nn.waiting_path(folder, 1).name in text and f"{live.stem} (earlier family) 2.dat" in text, text
    assert checklist._vf2_numbers_waiting_frame.winfo_manager() == "pack"
    assert list(checklist._vf2_numbers_waiting_list.get(0, "end")) == ["auto   on", "used   Cole   2"]
    checklist._vf2_number_auto.set(False)
    checklist._vf2_start()
    assert live.read_bytes() == EARLIER_NUMBERS, "the earlier family's file, byte for byte"
    assert nn.waiting_path(folder, 1).read_bytes() == b"VF2 NUMBER NAMES v1\nauto\toff\nused\tCole\t2\n"
    dialog.destroy()


def test_the_checklist_shows_no_waiting_without_a_waiting_number_names_file(tk_root, folder, tmp_path, monkeypatch):
    app, dialog, checklist, shown = checklist_for(tk_root, folder, tmp_path, monkeypatch)
    assert checklist._vf2_numbers_waiting_var.get() == ""
    assert not checklist._vf2_numbers_waiting_frame.winfo_manager()
    dialog.destroy()


# ---------------------------------------------------------------- every Repair: the numbers in use, the game, no refusal
def jessie(folder: Path) -> tuple:
    return ("Jessie",) + next(key for key, name in living(folder).items() if name == "Jessie")


@pytest.fixture
def numbered(folder):
    """Jessie is Jessie II in the save and its previous save (and the log's marriage); no Number Names file."""
    data = with_name((folder / SAVE1).read_bytes(), jessie(folder), "Jessie II")
    (folder / SAVE1).write_bytes(data)
    (folder / PREVIOUS1).write_bytes(data)
    write_log(folder, marriage("Marcino", member="Jessie II"))
    return folder


def test_every_repair_keeps_every_number_in_use_after_the_backup(numbered):
    # As the Virtual Villagers patcher's Repair (record_used when the numbering does not run): a number a family member
    # carries is kept in the save's Number Names file, so the DLL never gives it again, even once they are gone.
    path = nn.setting_path(numbered, 1)
    assert not path.exists()
    lt.back_up(numbered, processes=Processes(), slot=1, now=NOW)
    assert b"\nused\tJessie\t2\n" in path.read_bytes() and path.read_bytes().startswith(b"VF2 NUMBER NAMES v1\nauto\ton\n")
    path.write_bytes(b"VF2 NUMBER NAMES v1\nauto\toff\nused\tSoda\t4\n")
    lt.back_up(numbered, processes=Processes(), slot=1, now=datetime(2026, 12, 13, 12, 5, 0))
    after = path.read_bytes()
    assert after.startswith(b"VF2 NUMBER NAMES v1\nauto\toff\n"), "the setting kept"
    assert b"used\tJessie\t2\n" in after and b"used\tSoda\t4\n" in after
    path.write_bytes(b"something else\n")
    lt.back_up(numbered, processes=Processes(), slot=1, now=datetime(2026, 12, 13, 12, 10, 0))
    assert path.read_bytes() == b"something else\n", "a file that is not the patcher's is never replaced"


def test_every_repair_keeps_the_numbers_in_the_waiting_file_never_the_earlier_familys(numbered):
    # While the earlier family's Number Names file waits to be set aside, the numbers in use go to the waiting file
    # (kept_path, as the DLL and save_number_auto write); the earlier family's file stays byte for byte.
    live = waiting_numbers(numbered)
    lt.back_up(numbered, processes=Processes(), slot=1, now=NOW)
    assert live.read_bytes() == EARLIER_NUMBERS
    after = nn.waiting_path(numbered, 1).read_bytes()
    assert after.startswith(b"VF2 NUMBER NAMES v1\nauto\ton\n") and b"used\tCole\t2\n" in after
    assert b"used\tJessie\t2\n" in after


def test_a_repair_of_another_kind_keeps_every_number_in_use_too(numbered):
    data = with_name((numbered / SAVE1).read_bytes(), MARCINO, CUT)
    (numbered / SAVE1).write_bytes(data)
    (numbered / PREVIOUS1).write_bytes(data)
    write_log(numbered, marriage(FULL, member="Jessie II") + renamed(1, FULL, CUT))
    done = lt.repair(numbered, 1, {cn.KIND_ID}, processes=Processes(), now=NOW)
    assert [f.id for f in done.done] == [cn.KIND_ID]
    assert b"used\tJessie\t2\n" in nn.setting_path(numbered, 1).read_bytes()


def test_a_game_started_during_the_backup_stops_the_repair_with_the_backup_kept(numbered, monkeypatch):
    # As the Virtual Villagers patcher's approve_repair: the game checked again once the backup is made, before any
    # change (the numbers, the setting or the answers).
    processes = Processes()
    copy = sb.copy_save_folder

    def started_meanwhile(*args, **kwargs):
        made = copy(*args, **kwargs)
        processes.running = True                # the game started while the backup was made
        return made

    monkeypatch.setattr(sb, "copy_save_folder", started_meanwhile)
    with pytest.raises(lt.GameRunning):
        lt.back_up(numbered, processes=processes, slot=1, now=NOW)
    assert len(sb.list_backups(numbered)) == 1, "the backup is kept"
    assert not nn.setting_path(numbered, 1).exists(), "nothing changed"


def test_a_ticked_repair_with_nothing_left_to_do_changes_nothing_and_says_so(cut_folder):
    before = files(cut_folder)
    with pytest.raises(lt.NothingToRepair):
        lt.repair(cut_folder, 1, {"no_such_repair"}, processes=Processes(), now=NOW)
    assert issubclass(lt.NothingToRepair, lt.LogToolError)
    assert files(cut_folder) == before and sb.list_backups(cut_folder) == []


def test_a_ticked_repair_that_turns_out_empty_still_backs_up_and_keeps_the_setting(tk_root, folder, tmp_path,
                                                                                   monkeypatch):
    # The Virtual Villagers patcher's Repair has no such refusal: it backs up and keeps the setting all the same.
    app, dialog, checklist, shown = checklist_for(tk_root, folder, tmp_path, monkeypatch)
    checklist._vf2_number_auto.set(False)
    checklist._vf2_ticks.append((cn.KIND_ID, checklist._vf2_number_auto.__class__(master=checklist, value=True)))
    checklist._vf2_start()                      # nothing to restore: a Repair all the same
    kind, (_title, report) = shown[-1]
    assert kind == "showinfo", shown[-1]
    assert "Number family members who share a name automatically: off." in report and "Backup: " in report, report
    assert len(sb.list_backups(folder)) == 1 and nn.read_auto(folder, 1) is False
    dialog.destroy()
