"""Give last names to everyone in the family tree (src/vf2_tree_last_names.py) and the registry of Check Saves & Logs'
kinds (vf2_log_tools.KINDS) it is one of -- the Virtual Families 1 patcher's tests/test_tree_last_names.py on Virtual
Families 2's files.

The owner (2026-12-04): "repair saves should retroactively give last names to everyone in the family tree", as the
Virtual Villagers patcher's retroactive additions. Every test works on a temp copy of a real ten-generation save
(tests/fixtures/vf2_saves/ten_generations_slot4) with a fake process list; no real save, game or process is touched.
"""
from __future__ import annotations

import gzip
import json
import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
import vf2_close_check as cc  # noqa: E402
import vf2_family_history as FH  # noqa: E402
import vf2_genealogy as gen  # noqa: E402
import vf2_last_names as L  # noqa: E402
import vf2_log_tools as lt  # noqa: E402
import vf2_names as names  # noqa: E402
import vf2_revive as revive  # noqa: E402
import vf2_save_backup as sb  # noqa: E402
import vf2_save_reader as r  # noqa: E402
import vf2_tree_last_names as T  # noqa: E402
import vf2_tree_memory as tm  # noqa: E402
from test_log_tools import Processes  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "vf2_saves"
NOW = datetime(2026, 12, 4, 12, 0, 0)


@pytest.fixture
def folder(tmp_path):
    where = tmp_path / "Documents" / "LDW" / "Virtual Families 2 - Modded"
    where.mkdir(parents=True)
    (where / r.save_file_name(0)).write_bytes(gzip.decompress((FIX / "settings_slot0.ldw.gz").read_bytes()))
    (where / r.save_file_name(1)).write_bytes(gzip.decompress((FIX / "ten_generations_slot4.ldw.gz").read_bytes()))
    return where


def people(folder):
    return gen.load_village(folder, slot=1).people


def person(folder, name):
    return next(p for p in people(folder).values() if p.name == name)


def key(p):
    return (p.name, p.head, p.body, p.sex)


def with_log_and_files(folder):
    """A Family History record of the founder's death, her Revive snapshot and the tree file's memory of her."""
    jess = person(folder, "Jessiana")
    log = FH.files(folder, 1)
    path = gen.slot_root(folder, 1) / "Logs" / "Family History" / "Family History 1.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(("Family: Test (Save 1)\r\n[2026-11-02 12:00:00] Death 1\r\n  Name: Jessiana\r\n"
                      f"  Age at death: 80\r\n  Sex: Female\r\n  Head: {jess.head}\r\n  Body: {jess.body}\r\n"
                      "  Generation: 1\r\n\r\n").encode("utf-8"))
    assert not log or log == FH.files(folder, 1)
    save = (folder / r.save_file_name(1)).read_bytes()
    snap = revive.Snapshot(source=revive.LOG, generation=1, role=0, sex=1, head=jess.head, body=jess.body,
                           name=b"Jessiana", marks={f: revive.UNKNOWN for f in revive.FIELDS})
    rev = revive.sidecar_path(folder, 1)
    rev.parent.mkdir(parents=True, exist_ok=True)
    rev.write_bytes(revive.make_file(save, [snap]))
    tree = tm.tree_file(folder, 1)
    tree.parent.mkdir(parents=True, exist_ok=True)
    tree.write_text(json.dumps({"format": tm.FORMAT, "members": {"list": [
        {"mid": 1, "name": "Jessiana", "sex": "Female", "head": jess.head, "body": jess.body, "state": "died"}]},
        "edits": {"entries": {f"Jessiana|{jess.head}|{jess.body}": {"colour": "red"}}}}), encoding="utf-8")
    return jess, path


def test_everyone_gets_a_last_name_by_the_last_names_rules(folder):
    found = T.suggest(folder, 1)
    assert len(found.renamed) > 50 and found.kept == 0
    by_id = people(folder)
    new = found.renamed
    for p in by_id.values():
        k = key(p)
        if k not in new:
            continue
        last = L.last_of(new[k])
        if p.how in ("Founder", "Married in") and p.father is None and p.mother is None:
            assert last in L.POOL, p.name
        elif p.father is not None and not p.adopted:
            father = by_id[p.father]
            assert last == L.last_of(new.get(key(father), father.name)), f"{p.name}: from the father"
    assert T.suggest(folder, 1).renamed == found.renamed, "the same names every time (the draws are seeded)"
    assert all("the save does not record their family" in s for s in found.skipped)


def test_the_familys_rule_is_used(folder):
    (L.record_path(folder, 1)).parent.mkdir(parents=True, exist_ok=True)
    L.record_path(folder, 1).write_bytes(L.render_record(L.Record(rule="mother")))
    found = T.suggest(folder, 1)
    by_id = people(folder)
    for p in by_id.values():
        if key(p) in found.renamed and p.mother is not None and not p.adopted:
            mother = by_id[p.mother]
            assert L.last_of(found.renamed[key(p)]) == L.last_of(found.renamed.get(key(mother), mother.name))


def test_check_lists_it_as_an_addition_unticked_and_the_close_time_check_never_asks(folder):
    result = lt.check(folder, 1)
    fix = next(f for f in result.repairs if f.id == "tree_last_names")
    assert fix.addition and fix.default is False and fix.title == "Give last names to everyone in the family tree"
    assert "Family tree (last names)" in result.text and "have no last name" in result.text
    asked = []
    assert cc.fixes(result) == [f for f in result.repairs if not f.addition and not f.renames]
    outcomes = cc.check_after_close(folder, 0, ask=lambda t: asked.append(t) or False, tell=lambda *a, **k: None,
                                    processes=Processes())
    assert all("Give last names" not in q for q in asked) and outcomes[0][0] == 1


def test_repair_renames_everyone_in_the_save_the_logs_and_every_file(folder):
    jess, log = with_log_and_files(folder)
    found = T.suggest(folder, 1)
    new_jess = found.renamed[key(jess)]
    before = (folder / r.save_file_name(1)).read_bytes()
    lt.repair(folder, 1, {"tree_last_names"}, processes=Processes(), now=NOW)
    backups = sb.list_backups(folder)
    assert len(backups) == 1 and backups[0].before_repair
    assert (backups[0].path / r.save_file_name(1)).read_bytes() == before
    after = people(folder)
    renamed_now = {p.name for p in after.values()}
    for k, new in found.renamed.items():
        assert names.Book(folder).full(1, new) in renamed_now or new in renamed_now, new
    assert new_jess in renamed_now and "Jessiana" not in renamed_now, "the dead founder too"
    text = log.read_bytes().decode("utf-8")
    # the log's own record renamed, none dropped; then (the owner, 2026-12-06: "everything is important and must be
    # logged for everything") one Renamed record per person given a last name, after it
    earlier, added = text.split("[2026-12-04 12:00:00] Renamed 1\r\n", 1)
    assert f"  Name: {new_jess}\r\n" in earlier and earlier.count("\r\n\r\n") == 1, "renamed; no record dropped"
    assert added.count("] Renamed ") == len(found.renamed) - 1 and text.count("\r\n\r\n") == 1 + len(found.renamed)
    how = "  How: Repair Saves & Logs (Give last names to everyone in the family tree)\r\n"
    assert text.count(how) == len(found.renamed)
    assert f"  Old name: {jess.name}\r\n  New name: {new_jess}\r\n  Age: (unknown)\r\n" in text   # died: no age now
    snap = revive.read_file(revive.sidecar_path(folder, 1).read_bytes())
    assert snap is not None and snap.entries[0].name_text == new_jess
    tree = json.loads(tm.tree_file(folder, 1).read_text("utf-8"))
    assert tree["members"]["list"][0]["name"] == new_jess
    assert set(tree["edits"]["entries"]) == {f"{new_jess}|{jess.head}|{jess.body}"}
    assert L.last_of(new_jess) in L.read_record(folder, 1).used
    assert not [f for f in lt.check(folder, 1).repairs if f.id == "tree_last_names"], "not offered again"


def test_a_long_name_goes_in_the_names_file_as_the_save_keeps_its_short_form(folder):
    jess = person(folder, "Jessiana")
    work = T.plan_everyone(folder, 1, {key(jess): "Jessiana Featherstonehaughs"})
    assert work.entries and work.entries[0].full == "Jessiana Featherstonehaughs"
    short = work.entries[0].short
    assert short.endswith(names.MARK) and names.size(short) <= names.MEMBER_ROOM
    data = next(c.updated for c in work.changes if c.path.name == r.save_file_name(1))
    assert short.encode("ascii") in data


def test_a_tree_record_marked_absent_is_renamed_too(folder):
    """A spouse who died childless: the game clears the Family Tree record's present byte but keeps the name and
    looks, and the family is read with them, so the record is renamed too (else the addition is offered again)."""
    data = (folder / r.save_file_name(1)).read_bytes()
    found = T.suggest(folder, 1)
    book = names.Book(folder)
    sexes = {0: "Male", 1: "Female"}
    hits = [(at, k) for at in L._peep_offsets() if data[at] and data[at + 0x1A]
            for k in [(book.full(1, T._text(data, at, L.FIELD)), T._i32(data, at + 0x20), T._i32(data, at + 0x24),
                       sexes.get(T._i32(data, at + 0x1C)))]
            if k in found.renamed]
    assert hits
    at, key = hits[0]
    absent = bytearray(data)
    absent[at + 0x1A] = 0
    stored = {key: found.renamed[key]}
    renamed = T.renamed_save(bytes(absent), stored, lambda n: book.full(1, n))
    assert T._text(renamed, at, L.FIELD) == found.renamed[key] and renamed[at + 0x1A] == 0


def test_the_previous_saves_own_files_are_left_with_it(folder):
    """The previous save (slot + 20) is left as it is, so the data files that describe it are too: the game matches
    their entries by name, and a renamed entry would no longer find its person in that save."""
    import vf2_copy_slot as copy_slot
    jess = person(folder, "Jessiana")
    current = (folder / r.save_file_name(1)).read_bytes()
    previous = current[:-1] + bytes([current[-1] ^ 1])               # another version of the save
    (folder / r.save_file_name(21)).write_bytes(previous)
    kid = gen.ExtraChild(9, 1, "dead", jess.head, jess.body, 80, "Jessiana")
    old = copy_slot.sidecar_path(folder, "Children", 21)
    old.parent.mkdir(parents=True, exist_ok=True)
    old.write_bytes(gen.make_children_sidecar(previous, 1, 0, 0, [kid]))
    own = copy_slot.sidecar_path(folder, "Children", 1)
    own.write_bytes(gen.make_children_sidecar(current, 1, 0, 0, [kid]))
    before = old.read_bytes()
    found = T.suggest(folder, 1)
    lt.repair(folder, 1, {"tree_last_names"}, processes=Processes(), now=NOW)
    assert old.read_bytes() == before and (folder / r.save_file_name(21)).read_bytes() == previous
    side = gen.read_children_sidecar(own.read_bytes())
    assert side.children[0].name == found.renamed[key(jess)], "the slot's own file follows its save"


def remembered_spouse(folder):
    """The Family Tree Maker's real memory of the family (written by opening the tree), plus Eve: an earlier wife of
    the founding generation whom the save no longer holds, so only the tree file remembers her."""
    path = tm.tree_file(folder, 1)
    gen.load_village(folder, slot=1, remember=True)
    data = json.loads(path.read_text("utf-8"))
    members = data["members"]
    wife = next(m for m in members["list"] if m.get("seat", "").endswith(".p2") and m.get("sex") == "Female")
    eve = dict(wife, mid=members["next"], name="Eve", head=1, body=1, state="died", displaced=True,
               seat=wife["seat"].split(".")[0] + ".p2#1", left="Died with no children.", left_seen=wife["last_seen"])
    eve.pop("parents", None)
    members["next"] += 1
    members["list"].append(eve)
    path.write_text(json.dumps(data, indent=1), encoding="utf-8")
    return path


def test_a_relative_only_the_tree_remembers_gets_a_last_name_and_the_tree_stays_this_familys(folder):
    path = remembered_spouse(folder)
    before = path.read_bytes()
    found = T.suggest(folder, 1)
    new = {k[0]: v for k, v in found.renamed.items()}
    assert L.last_of(new["Eve"]) in L.POOL, "a remembered spouse: married in, a last name from the list"
    assert path.read_bytes() == before, "Check only reads the tree file"
    assert next(f for f in lt.check(folder, 1).repairs if f.id == "tree_last_names")
    assert path.read_bytes() == before
    lt.repair(folder, 1, {"tree_last_names"}, processes=Processes(), now=NOW)
    village = gen.load_village(folder, slot=1, remember=True)
    assert not list(path.parent.glob("*earlier family*")), "the renamed save is still this tree's family"
    now = {p.name for p in village.people.values()}
    assert new["Eve"] in now and "Eve" not in now and "Jessiana" not in now
    assert not [f for f in lt.check(folder, 1).repairs if f.id == "tree_last_names"], "not offered again"


def test_the_looks_files_follow_the_renames_when_that_module_is_there(folder, monkeypatch):
    """vf2_looks_files.carry_renames (Original Looks, PR #592) gets the save before and after; its changes are written
    with the save."""
    import types
    looks = folder / "looks.dat"
    looks.write_bytes(b"old")
    seen = []

    def carry_renames(where, slot, before, after, *departed):
        seen.append((where, slot, before, after))
        return [(looks, b"old", b"new")]
    monkeypatch.setitem(sys.modules, "vf2_looks_files",
                        types.SimpleNamespace(carry_renames=carry_renames, stored_bytes=lambda s: s.encode("utf-8")))
    before = (folder / r.save_file_name(1)).read_bytes()
    lt.repair(folder, 1, {"tree_last_names"}, processes=Processes(), now=NOW)
    assert looks.read_bytes() == b"new"
    # (the check after the repair plans Number duplicate names, whose renames carry the looks files too)
    after = (folder / r.save_file_name(1)).read_bytes()
    assert any(s[:3] == (folder, 1, before) and s[3] == after for s in seen)


def test_the_real_looks_files_follow_the_renames(folder):
    """The real vf2_looks_files (Original Looks and Gender Presentation, PR #592): the founder key and each renamed
    person's entry take the new stored name."""
    import vf2_looks_files as lf
    save = folder / r.save_file_name(1)
    people_before, founder_before = lf._names(save.read_bytes())
    slot = next(k for k, n in people_before.items() if n)
    for kind, magic in lf.KINDS:
        p = lf.path(folder, 1, kind)
        p.parent.mkdir(parents=True, exist_ok=True)
    jess = person(folder, "Jessiana")                                       # the dead founder: a slot -1 entry
    gone = b"Jessiana".hex().upper()
    for kind, magic in lf.KINDS:
        p = lf.path(folder, 1, kind)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(f"{magic}\r\nGame: VF2\r\nFounder: {founder_before.hex().upper()}\r\nFounder look: 1 0 0\r\n"
                      f"P {slot} {people_before[slot].hex().upper()} 0 1 1\r\n"
                      f"P -1 {gone} 1 0 0 L 1 {jess.head} {jess.body}\r\n"
                      f"P -1 {gone} 1 0 0 L 1 {jess.head + 1} {jess.body}\r\n".encode("ascii"))
    new_jess = T.suggest(folder, 1).renamed[key(jess)]
    lt.repair(folder, 1, {"tree_last_names"}, processes=Processes(), now=NOW)
    people_after, founder_after = lf._names(save.read_bytes())
    assert founder_after != founder_before and people_after[slot] != people_before[slot]
    book = names.Book(folder)
    for kind, magic in lf.KINDS:
        text = lf.path(folder, 1, kind).read_bytes().decode("ascii")
        assert f"Founder: {founder_after.hex().upper()}\r\nFounder look: 1 0 0\r\n" in text
        assert f"P {slot} {people_after[slot].hex().upper()} 0 1 1\r\n" in text
        departed = [line.split(" ") for line in text.split("\r\n") if line.startswith("P -1 ")]
        assert len(departed) == 2
        renamed_one = bytes.fromhex(departed[0][2]).decode("utf-8")
        assert book.full(1, renamed_one) == new_jess, "her kept look: renamed"
        assert departed[1][2] == gone, "another look: not her, left"


def test_the_head_look_and_sex_changes_files_follow_the_renames(folder):
    """Head Look and Sex Changes follow the tree's renames as Original Looks does: the living by slot and name, the
    renamed dead (slot -1) by their kept look, and a Sex Changes line by its one certain new name."""
    import vf2_game_text as game_text
    import vf2_looks_files as lf
    import vf2_sex_changes as sc
    save = folder / r.save_file_name(1)
    people_before, founder_before = lf._names(save.read_bytes())
    slot = next(k for k, n in people_before.items() if n)
    jess = person(folder, "Jessiana")
    gone = b"Jessiana".hex().upper()
    head = lf.path(folder, 1, "Head Look")
    head.parent.mkdir(parents=True, exist_ok=True)
    head.write_bytes(f"VFP HEAD LOOK 1\r\nGame: VF2\r\nFounder: {founder_before.hex().upper()}\r\n"
                     f"P {slot} {people_before[slot].hex().upper()} 2\r\n"
                     f"P -1 {gone} 1 L 1 {jess.head} {jess.body}\r\n".encode("ascii"))
    sex = sc.path(folder, 1)
    sex.parent.mkdir(parents=True, exist_ok=True)
    sex.write_bytes(b"F\tM\t" + people_before[slot] + b"\r\nM\tF\tJessiana\r\n")
    new_jess = T.suggest(folder, 1).renamed[key(jess)]
    lt.repair(folder, 1, {"tree_last_names"}, processes=Processes(), now=NOW)
    people_after, founder_after = lf._names(save.read_bytes())
    book = names.Book(folder)
    text = head.read_bytes().decode("ascii")
    assert f"Founder: {founder_after.hex().upper()}\r\n" in text
    assert f"P {slot} {people_after[slot].hex().upper()} 2\r\n" in text
    dead = [line.split(" ") for line in text.split("\r\n") if line.startswith("P -1 ")]
    assert book.full(1, bytes.fromhex(dead[0][2]).decode("utf-8")) == new_jess
    lines = sex.read_bytes().split(b"\r\n")
    assert lines[0] == b"F\tM\t" + people_after[slot]
    assert book.full(1, game_text.decode(lines[1].split(b"\t")[2])) == new_jess


def test_refused_while_the_game_runs_and_nothing_changes(folder):
    before = {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()}
    with pytest.raises(lt.GameRunning):
        lt.repair(folder, 1, {"tree_last_names"}, processes=Processes(running=True), now=NOW)
    assert {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()} == before


def test_kinds_are_a_registry_a_new_kind_drops_in(folder, monkeypatch):
    assert [k.id for k in lt.KINDS] == ["reset_values", "end_cut_records", "restore_whole_names", "set_aside",
                                        "lost_babies", "logged_renames", "missing_joins", "missing_deaths", "revive_records",
                                        "cut_names", "tree_last_names", "number_names"]
    assert [k.id for k in lt.KINDS if k.renames] == ["cut_names", "number_names"]
    assert [k.id for k in lt.KINDS if k.addition] == ["lost_babies", "logged_renames", "missing_joins", "missing_deaths",
                                                      "revive_records", "tree_last_names"]
    extra = lt.Kind("say_hello", "Say hello", lambda ctx: (ctx.report.add("Hello", "NOTE", "hello."),
                                                            lt.Repair("say_hello", "Say hello"))[1],
                    default=False, addition=True)
    monkeypatch.setattr(lt, "KINDS", lt.KINDS + (extra,))
    result = lt.check(folder, 1)
    hello = next(f for f in result.repairs if f.id == "say_hello")
    assert hello.addition and not hello.default and "== Hello" in result.text


def test_the_checklist_shows_the_addition_unticked_under_its_heading(folder, tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    import offline_vf2_patcher_gui as gui
    import vf2_tools_gui as tools
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "s.json")
    monkeypatch.setattr(sb, "documents_folder", lambda: folder.parents[1])
    monkeypatch.setattr(sb, "WindowsProcesses", Processes)
    shown = []
    monkeypatch.setattr(tools.messagebox, "showinfo", lambda *a, **k: shown.append(a))
    monkeypatch.setattr(tools.messagebox, "showerror", lambda *a, **k: pytest.fail(f"error: {a}"))
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display available for Tk")
    root.withdraw()
    try:
        app = gui.VF2PatcherGUI(root)
        app._run_with_wait = lambda message, work, keep_open=False: work()
        dialog = app.repair_saves_and_logs()
        index = dialog._vf2_slot_list.curselection()[0]
        info = [i for i in __import__("vf2_rename_family").read_slots(folder)][index]
        checklist = app._repair_logs(dialog, folder, info)
        # the fixture's namesakes (Brunory, Logino, Lucky): Number duplicate names, ticked when found
        assert [(fix_id, var.get()) for fix_id, var in checklist._vf2_ticks] == [("tree_last_names", False),
                                                                                ("number_names", True)]

        def walk(w):
            for c in w.winfo_children():
                yield c
                yield from walk(c)
        texts = [str(w.cget("text")) for w in walk(checklist) if w.winfo_class() in ("TLabel", "TCheckbutton")]
        assert "Add what older records lack:" in texts
        assert any(t.startswith("Give last names to everyone in the family tree: ") and t.endswith(" found")
                   for t in texts)
        for fix_id, var in checklist._vf2_ticks:
            var.set(fix_id == "tree_last_names")
        checklist._vf2_start()
        assert "(before repair)" in shown[-1][1]
        assert "Jessiana" not in {p.name for p in people(folder).values()}
    finally:
        root.destroy()
