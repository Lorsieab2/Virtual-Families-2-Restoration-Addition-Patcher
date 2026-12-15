"""One folder per save (owner #38): src/vf2_save_layout.py (twin work/vf2_save_layout.py), the router every reader and writer will ask
(docs/per-save-folders.md section 5; the Virtual Villagers patcher's src/vv_save_layout.py).

One test per routing rule: only the older place, only the new one, both (the one written last), a save's own kind
folder that exists but is empty, a new place too long for MAX_PATH, Unicode names. Then a static audit: every kind
folder the DLLs name under "Virtual Families 2 Patcher Data" is in the router's tables and in the inventory, so a new
sidecar cannot be forgotten. Everything happens in tmp_path; no real save is touched.
"""
from __future__ import annotations

import logging
import os
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import vf2_long_paths as lp  # noqa: E402
import vf2_save_layout as layout  # noqa: E402

DATA = "Virtual Families 2 Patcher Data"
OWN = "Virtual Families 2 Patcher"


def put(path: Path, data: bytes = b"x", written_ns: int | None = None) -> Path:
    target = lp.long_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    if written_ns is not None:
        os.utime(target, ns=(written_ns, written_ns))
    return path


def old_children(save: Path, number: int = 1) -> Path:
    return save / DATA / "Children" / f"Virtual Families 2{number}.ldw.dat"


def new_children(save: Path, slot: int = 1, number: int = 1) -> Path:
    return save / OWN / f"Save {slot}" / "Data" / "Children" / f"Virtual Families 2{number}.ldw.dat"


# ---------------------------------------------------------------- per_save_place: names only

@pytest.mark.parametrize("kind, name, slot", [
    ("Children", "Virtual Families 21.ldw.dat", 1),
    ("Children", "Virtual Families 223.ldw.dat", 3),           # the previous save's goes with its slot
    ("Revive", "Virtual Families 225.ldw.dat", 5),
    ("Revive", "Virtual Families 25.ldw.dat.revive-tmp", 5),   # a temporary file goes with its file
    ("Skin Tones", "Virtual Families 22.ldw.unreadable-4.dat", 2),  # and so does a set-aside one
    ("Outfits", "Virtual Families 24.ldw.dat.tmp", 4),
    ("Item Slots", "Virtual Families 21.ldw.dat", 1),
    ("Furniture Layers", "Virtual Families 222.ldw.dat", 2),
    ("Time Skip", "Virtual Families 23.ldw.dat.new", 3),
    ("Names", "Virtual Families 21.ldw.txt", 1),
])
def test_each_kind_goes_to_its_saves_own_data_folder_keeping_its_name(tmp_path, kind, name, slot):
    old = tmp_path / DATA / kind / name
    assert layout.per_save_place(old) == tmp_path / OWN / f"Save {slot}" / "Data" / kind / name


def test_folder_names_are_matched_whatever_their_case(tmp_path):
    old = tmp_path / DATA.lower() / "skin tones" / "virtual families 221.LDW.dat"
    assert layout.per_save_place(old) == tmp_path / OWN / "Save 1" / "Data" / "Skin Tones" / "virtual families 221.LDW.dat"


@pytest.mark.parametrize("relative", [
    f"{DATA}/Custom Events/Written Events.dat",                 # every save's
    f"{DATA}/Revive/Before backfill/2026-12-01 10-00-00/Virtual Families 21.ldw.dat",  # several saves' copies
    f"{DATA}/Children/Virtual Families 20.ldw.dat",             # the settings file has no sidecar
    f"{DATA}/Children/Virtual Families 26.ldw.dat",             # not a slot
    f"{DATA}/Children/Virtual Families 241.ldw.dat",            # Virtual Families 2 keeps no second older save
    f"{DATA}/Children/Virtual Families1.ldw.dat",               # Virtual Families 1's name
    f"{DATA}/Names/Virtual Families 21.ldw.dat",                # a Names file is .txt
    f"{DATA}/Children/Virtual Families 21.ldw.txt",
    f"{DATA}/Children/notes.txt",
    f"{DATA}/Last Names/Virtual Families 2 Last Names - Save 1.dat",   # Last Names is already per save
    "Virtual Families 21.ldw",                                  # the save itself
    f"{OWN}/Save 1/Data/Children/Virtual Families 21.ldw.dat",  # already in the save's own folder
    f"{OWN}/Save 1/Data/Last Names/Virtual Families 2 Last Names - Save 1 (earlier family).dat",
    f"{OWN}/Save 1/Statistics/Family Statistics.dat",
])
def test_what_never_moves_has_no_per_save_place(tmp_path, relative):
    assert layout.per_save_place(tmp_path / relative) is None


def test_per_save_place_looks_at_nothing():
    old = Path("Q:/nowhere/at all") / DATA / "Children" / "Virtual Families 21.ldw.dat"
    assert layout.per_save_place(old) == Path("Q:/nowhere/at all") / OWN / "Save 1" / "Data" / "Children" / old.name


# ---------------------------------------------------------------- route: one rule each

def test_only_the_older_place_has_it(tmp_path):
    old = put(old_children(tmp_path))
    assert layout.route(old) == old


def test_only_the_new_place_has_it(tmp_path):
    new = put(new_children(tmp_path))
    assert layout.route(old_children(tmp_path)) == new


def test_both_have_it_the_one_written_last_wins(tmp_path):
    old = put(old_children(tmp_path), written_ns=2_000_000_000_000_000_000)
    new = put(new_children(tmp_path), written_ns=1_000_000_000_000_000_000)
    assert layout.route(old) == old                     # an older patch wrote after the move
    os.utime(lp.long_path(new), ns=(3_000_000_000_000_000_000,) * 2)
    assert layout.route(old) == new                     # the newer place was written last
    os.utime(lp.long_path(old), ns=(3_000_000_000_000_000_000,) * 2)
    assert layout.route(old) == new                     # a tie: the new place


def test_neither_has_it_and_the_kind_was_never_moved_stays_old(tmp_path):
    (tmp_path / OWN / "Save 1" / "Data" / "Family Tree").mkdir(parents=True)   # the save's own Data folder alone
    old = old_children(tmp_path)
    assert layout.route(old) == old


def test_the_saves_own_kind_folder_exists_but_is_empty(tmp_path):
    folder = new_children(tmp_path).parent
    folder.mkdir(parents=True)
    assert layout.route(old_children(tmp_path)) == new_children(tmp_path)   # a new file starts in the moved place
    old = put(old_children(tmp_path))
    assert layout.route(old) == old                     # a file is used wherever it is


def test_a_helper_file_follows_its_file(tmp_path):
    put(new_children(tmp_path, 2, 22))
    old_tmp = tmp_path / DATA / "Children" / "Virtual Families 222.ldw.dat.tmp"
    assert layout.route(old_tmp) == new_children(tmp_path, 2, 22).with_name("Virtual Families 222.ldw.dat.tmp")
    aside = tmp_path / DATA / "Children" / "Virtual Families 222.ldw.unreadable-1.dat"
    assert layout.route(aside).parent == new_children(tmp_path, 2, 22).parent


def test_a_new_place_too_long_for_max_path_is_never_used(tmp_path):
    room = layout.MAX_PATH - len(str(new_children(tmp_path))) - 32      # the new place exactly too long
    save = tmp_path / ("d" * room)
    assert not layout._fits(new_children(save)) and layout._fits(old_children(save))
    old = put(old_children(save))
    assert layout.route(old) == old
    new = put(new_children(save), written_ns=4_000_000_000_000_000_000)   # even written last
    assert layout.both_places(old) == [old, new]
    assert layout.route(old) == old
    lp.long_path(old).unlink()
    assert layout.route(old) == old                     # even when only it has the file


def test_a_helper_file_follows_its_file_at_the_length_limit(tmp_path):
    """A new place that fits with the helper names' room: its ".tmp" is longer, but goes where its file goes (the
    length checked is the file's own, which the room is for)."""
    room = layout.MAX_PATH - len(str(new_children(tmp_path))) - 32 - 2        # the file fits by 2, its .tmp does not
    save = tmp_path / ("d" * room)
    assert layout._fits(new_children(save)) and not layout._fits(str(new_children(save)) + ".tmp")
    new = put(new_children(save))
    old = old_children(save)
    assert layout.route(old) == new
    assert layout.route(old.with_name(old.name + ".tmp")) == new.with_name(new.name + ".tmp")
    assert layout.route(old.with_name("Virtual Families 21.ldw.unreadable-12.dat")).parent == new.parent


@pytest.fixture
def junction(tmp_path):
    """make(link, target): a directory junction (mklink /J, inside tmp_path); skips when one cannot be made. Each
    is removed by itself (never recursively) afterwards."""
    import subprocess
    made: list[Path] = []

    def make(link: Path, target: Path) -> Path:
        link.parent.mkdir(parents=True, exist_ok=True)
        target.mkdir(parents=True, exist_ok=True)
        result = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, text=True)
        if result.returncode != 0 or not lp.is_link(link):
            pytest.skip(f"mklink /J is not available here: {result.stdout}{result.stderr}".strip())
        made.append(link)
        return link

    try:
        yield make
    finally:
        for link in reversed(made):
            if lp.is_link(link):
                os.rmdir(link)


@pytest.mark.parametrize("linked", [("Data", "Children"), ("Data",), ()])
def test_a_link_on_the_way_to_the_new_place_makes_it_unusable(tmp_path, junction, linked):
    """A junction at Save 1\\Data\\Children, Save 1\\Data or Save 1: the new place is never used through it (the file
    behind the link, even written last, is not read; nothing is written there), and the link is named."""
    save = tmp_path / "save"
    new = new_children(save)
    link = save / OWN / "Save 1"
    for part in linked:
        link = link / part
    junction(link, tmp_path / "Outside")
    put(new, written_ns=4_000_000_000_000_000_000)          # behind the link
    old = old_children(save)
    assert layout.route(old) == old                         # neither has it (but behind the link): the older place
    put(old, written_ns=1_000_000_000_000_000_000)
    assert layout.route(old) == old                         # both: never the one behind the link
    assert layout.route(old.with_name(old.name + ".tmp")) == old.with_name(old.name + ".tmp")
    assert layout.both_places(old) == [old]
    assert layout.link_in_the_way(new) == link and layout.link_in_the_way(old) is None


LINK_LINE = ("A link (a junction or a symbolic link) was found at {link}, so {file} was written in the older place, "
             "{older}, instead.")


@pytest.mark.parametrize("linked", [("Data", "Children"), ("Data",), ()])
def test_a_writer_with_a_link_on_the_way_writes_the_older_place_and_logs_it(tmp_path, junction, linked, caplog):
    """The main PC's rule (2026-12-15): a writer that asks the router, with a junction at Save 3\\Data\\Children,
    Save 3\\Data or Save 3, writes the older place, never through the link, and one log line names the link and the
    older place (paths relative to the save folder)."""
    save = tmp_path / "save"
    link = save / OWN / "Save 3"
    for part in linked:
        link = link / part
    outside = tmp_path / "Outside"
    junction(link, outside)
    old = old_children(save, 3)
    with caplog.at_level(logging.WARNING, logger=layout.LOG.name):
        path = layout.route(old)                            # the writer asks the router where to write
        put(path, b"written")
        line = layout.log_written(path)                     # and says where it wrote, right after
    assert path == old and lp.long_path(old).read_bytes() == b"written"
    assert list(outside.rglob("*")) == []                   # nothing went through the link
    expected = LINK_LINE.format(link=link.relative_to(save), file="Virtual Families 23.ldw.dat",
                                older=Path(DATA) / "Children")
    assert line == expected and caplog.messages == [expected]


def test_a_helper_file_that_is_a_link_is_never_used(tmp_path, junction, caplog):
    """Codex (#761): the file itself is ordinary and routed to the save's own place, but its helper file there
    (".tmp") is a link: the helper's own place is checked for links too, so a writer never writes through it. It
    writes the helper in the older place instead and logs it (log_written); the file itself still routes to the new
    place."""
    save = tmp_path / "save"
    new = put(new_children(save))
    old = old_children(save)
    helper = new.with_name(new.name + ".tmp")
    junction(helper, tmp_path / "Outside")
    assert layout.route(old) == new
    older_helper = old.with_name(old.name + ".tmp")
    with caplog.at_level(logging.WARNING, logger=layout.LOG.name):
        assert layout.route(older_helper) == older_helper
        line = layout.log_written(older_helper)
    assert layout.link_in_the_way(helper) == helper
    expected = LINK_LINE.format(link=helper.relative_to(save), file=older_helper.name, older=Path(DATA) / "Children")
    assert line == expected and caplog.messages == [expected]
    assert layout.log_written(old) is None                  # the file's own place has no link on the way


def test_a_writer_logs_nothing_when_no_link_is_in_the_way(tmp_path, caplog):
    save = tmp_path / "save"
    old = old_children(save, 3)
    with caplog.at_level(logging.WARNING, logger=layout.LOG.name):
        put(old)
        assert layout.route(old) == old and layout.log_written(old) is None          # the older place, no link
        put(new_children(save, 3, 3), written_ns=4_000_000_000_000_000_000)
        assert layout.route(old) == new_children(save, 3, 3)
        assert layout.log_written(new_children(save, 3, 3)) is None                    # the save's own place
        assert layout.log_written(save / DATA / "Custom Events" / "Virtual Families 23.txt") is None  # never moves
    assert caplog.messages == []


def test_no_link_in_the_way_of_an_ordinary_place(tmp_path):
    new = put(new_children(tmp_path))
    assert layout.link_in_the_way(new) is None and layout.link_in_the_way(old_children(tmp_path)) is None
    assert layout.link_in_the_way(tmp_path / "elsewhere" / "file.txt") is None   # not in a save's patcher folders


def test_unicode_names(tmp_path):
    save = tmp_path / "Zoë 日本 👩🏽‍💻" / "LDW" / "Virtual Families"
    assert layout.per_save_place(old_children(save, 21)) == new_children(save, 1, 21)
    old = put(old_children(save, 21))
    assert layout.route(old) == old
    new = put(new_children(save, 1, 21), written_ns=5_000_000_000_000_000_000)
    os.utime(lp.long_path(old), ns=(1_000_000_000_000_000_000,) * 2)
    assert layout.route(old) == new
    assert layout.both_places(old) == [old, new]


def test_not_one_saves_file_is_routed_where_it_is(tmp_path):
    written = put(tmp_path / DATA / "Custom Events" / "Written Events.dat")
    assert layout.route(written) == written
    assert layout.both_places(written) == [written]
    assert layout.both_places(tmp_path / DATA / "Custom Events" / "Other.dat") == []


def test_both_places_older_first(tmp_path):
    old, new = old_children(tmp_path, 3), new_children(tmp_path, 3, 3)
    assert layout.both_places(old) == []
    put(new)
    assert layout.both_places(old) == [new]
    put(old)
    assert layout.both_places(old) == [old, new]


# ---------------------------------------------------------------- fits: counted as Windows and the DLLs count

def test_fits_leaves_room_for_the_longest_helper_name():
    assert layout._fits("C:\\" + "a" * (layout.MAX_PATH - 32 - 4))      # 259 with the room
    assert not layout._fits("C:\\" + "a" * (layout.MAX_PATH - 32 - 3))


def test_fits_counts_a_character_outside_the_bmp_as_two_utf16_units():
    room = layout.MAX_PATH - 32 - 4
    assert layout._fits("C:\\" + "é" * room)
    assert not layout._fits("C:\\" + "é" * (room - 1) + "👩")


def test_fits_counts_the_ansi_bytes_the_dlls_build(monkeypatch):
    room = layout.MAX_PATH - 32 - 4
    monkeypatch.setattr(layout, "_ansi_length", len)                    # a single-byte code page
    assert layout._fits("C:\\" + "a" * (room - 1) + "日")              # one UTF-16 unit
    monkeypatch.setattr(layout, "_ansi_length", lambda text: len(text.encode("cp932", "replace")))
    assert not layout._fits("C:\\" + "a" * (room - 1) + "日")          # two bytes in a double-byte code page


# ---------------------------------------------------------------- the static audit

LITERAL = re.compile(r'L?"((?:[^"\\\n]|\\.)*)"')


def native_kinds() -> dict[str, list[str]]:
    """Every kind folder (and file) a native source names under the patcher's data folder: a string literal that
    goes on from "Patcher Data\\\\" or, in a source that names that folder, one that is only "\\\\<Kind>[\\\\]" or
    "\\\\<file>.ini"."""
    found: dict[str, list[str]] = {}
    for path in sorted((ROOT / "runtime" / "native").rglob("*")):
        if path.suffix.lower() not in (".c", ".cpp", ".h", ".inc") or "harness" in path.name:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if "Patcher Data" not in text:
            continue
        for number, line in enumerate(text.splitlines(), 1):
            if line.lstrip().startswith(("//", "/*", "*")):
                continue
            for literal in LITERAL.finditer(line.split("//")[0]):
                s = literal.group(1)
                m = (re.search(r"Patcher Data\\\\([A-Za-z][A-Za-z ]*[A-Za-z])", s)
                     or re.fullmatch(r"\\\\([A-Za-z][A-Za-z ]*[A-Za-z])(?:\\\\)?", s)
                     or re.fullmatch(r"\\\\([A-Za-z][^\\]*\.ini)", s))
                if m:
                    found.setdefault(m.group(1).replace("%d", "<S>"), []).append(
                        f"{path.relative_to(ROOT).as_posix()}:{number}")
    return found


def test_every_native_kind_folder_is_in_the_inventory():
    found = native_kinds()
    assert {"Children", "Revive", "Skin Tones", "Outfits", "Furniture Layers", "Time Skip"} <= set(found)  # the scan works
    known = set(layout.KINDS) | set(layout.NEVER_MOVED)
    assert {k: v for k, v in found.items() if k not in known} == {}, \
        "a DLL names a new per-save file: add it to vf2_save_layout and docs/per-save-folders.md"
    doc = (ROOT / "docs" / "per-save-folders.md").read_text(encoding="utf-8")
    for kind in found:
        assert f"`{kind}`" in doc, kind


def test_every_routed_kind_is_still_written_by_a_dll():
    assert set(layout.KINDS) | set(layout.NEVER_MOVED) == set(native_kinds())


def test_src_and_work_are_twins():
    assert (ROOT / "src" / "vf2_save_layout.py").read_bytes() == (ROOT / "work" / "vf2_save_layout.py").read_bytes()
