"""Game Mechanics: live countdowns, Refresh, Auto-refresh, the "last written / game is running" line and Browse...
(ported from the Virtual Villagers Fun Patcher's src/vv_game_mechanics_window.py).

Saves are synthetic (tests/fixtures/vf2_saves written into a temporary save folder); nothing real is read or written.
"""
from __future__ import annotations

import os
import struct
import sys
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
import vf2_game_mechanics as gm  # noqa: E402
import vf2_game_mechanics_family as fam  # noqa: E402
import vf2_save_reader as sr  # noqa: E402
from test_game_mechanics_family import fixture, put, record_at  # noqa: E402


# ---------------------------------------------------------------------------
# The due-time math
# ---------------------------------------------------------------------------


def test_the_timer_and_auto_refresh_constants_match_the_virtual_villagers_window():
    import vf2_game_mechanics_window as gmw
    assert gmw.TICK_MS == 1000
    assert gmw.AUTO_REFRESH_SECONDS == 30
    assert gmw.AUTO_REFRESH == "Auto-refresh every 30 seconds"
    assert gm.DUE_NOW == "due now (refresh to see the new state)"


@pytest.mark.parametrize("left, words", [
    (0.4, "in 1 s"), (1, "in 1 s"), (9, "in 9 s"), (59.2, "in 1 min 00 s"), (723, "in 12 min 03 s"),
    (7500, "in 2 h 05 min 00 s"), (3 * 86_400 + 4 * 3600 + 5 * 60 + 6, "in 3 d 4 h 05 min 06 s"),
    (0, gm.DUE_NOW), (-5, gm.DUE_NOW)])
def test_a_countdown_rounds_up_to_the_whole_second_and_is_due_at_zero(left, words):
    assert gm.countdown(1_000_000 + left, 1_000_000) == words


def test_the_countdowns_words_after_a_date():
    assert gm.countdown_span(110, 100) == " (in 10 s)"
    assert gm.countdown_span(100, 100) == ", " + gm.DUE_NOW


def test_each_countdown_goes_right_after_its_own_date():
    first, second = 1_800_000_000, 1_800_003_600
    fact = gm.Fact(gm.FAMILY, f"Grains until {gm.moment(first)}, Meats until {gm.moment(second)}.", gm.VERIFIED_C,
                   due=(first, second))
    text, spans = gm.live_text(fact, first - 65)
    assert text == (f"Grains until {gm.moment(first)} (in 1 min 05 s), Meats until {gm.moment(second)} "
                    f"(in 1 h 01 min 05 s).")
    assert [text[s.column:s.column + s.length] for s in spans] == [" (in 1 min 05 s)", " (in 1 h 01 min 05 s)"]
    assert [s.due for s in spans] == [first, second]


def test_a_moment_the_words_do_not_name_is_added_at_the_end():
    due = 1_800_000_000
    text, spans = gm.live_text(gm.Fact(gm.FAMILY, "Something happens", gm.VERIFIED_C, due=(due,)), due - 9)
    assert text == f"Something happens. Due: {gm.moment(due)} (in 9 s)."
    assert text[spans[0].column:spans[0].column + spans[0].length] == " (in 9 s)"


def test_a_fact_with_no_due_reads_as_before():
    fact = gm.Fact(gm.FAMILY, "Plain words.", gm.VERIFIED_C)
    assert fact.due == () and gm.live_text(fact, 0) == ("Plain words.", [])
    assert gm.render_lines([fact])[1] == ("line", gm.VERIFIED_C, gm.BULLET + "Plain words.")


def test_the_rules_have_no_countdowns():
    """Only the save's own real-time stamps count down: no rule line carries a due."""
    assert all(f.due == () for f in gm.facts())


def _sick_family(tmp_path, folder_name: str = "save", left_home: bool = False):
    """A synthetic save: the first family member with two symptoms (one over, one running), Grains and Meats running
    and Dairy over."""
    data = bytearray(fixture("one_generation_slot3"))
    s = sr.parse_family_save(bytes(data))
    at = record_at(next(v.slot for v in s.villagers if v.active and v.health > 0 and not v.left_home))
    saved = s.clock.real_seconds_at_save
    data[at + 1] = int(left_home)
    data[at + 0x104 + 0] = 1                                        # hiccups, already over
    struct.pack_into("<I", data, at + 0x10C + 0, saved - 60)
    data[at + 0x104 + 3] = 1                                        # a headache, 2 hours to go
    struct.pack_into("<I", data, at + 0x10C + 12, saved + 7200)
    for k in range(4):
        data[at + 0x12C + k] = int(k in (0, 1, 2))
    struct.pack_into("<4I", data, at + 0x130, saved + 3600, saved - 10, saved + 50, saved - 10)
    path = put(tmp_path / folder_name, bytes(data))
    return path, s, saved


def test_symptoms_and_food_groups_count_down_to_the_saves_own_real_time_stamps(tmp_path):
    path, s, saved = _sick_family(tmp_path)
    facts = fam.facts(path)
    start = s.header.start_time
    sick = next(f for f in facts if f.text.startswith("Sick with hiccups"))
    assert sick.due == (float(start + saved + 7200),)              # the running symptom only, not the one over
    food = next(f for f in facts if f"Meats until {fam.when(s, saved + 50)}" in f.text)
    assert food.due == (float(start + saved + 3600), float(start + saved + 50))     # Grains and Meats, not Dairy
    text, spans = gm.live_text(food, start + saved)
    assert f"Grains until {fam.when(s, saved + 3600)} (in 1 h 00 min 00 s)" in text
    assert f"Meats until {fam.when(s, saved + 50)} (in 50 s)" in text
    assert f"Dairy until {fam.when(s, saved - 10)} (already over)" in text
    assert len(spans) == 2
    # Nothing else in the group counts down: ages, a pregnancy and careers run on the age clock, not a due moment.
    assert all(f is sick or f.text.startswith("Food groups when the family was saved") for f in facts if f.due)


def test_someone_away_from_home_gets_no_countdown(tmp_path):
    path, _s, _saved = _sick_family(tmp_path, left_home=True)
    facts = fam.facts(path)
    assert any(f.text.startswith("Sick with hiccups") for f in facts)
    assert not any(f.due for f in facts if f.text.startswith("Sick with"))


# ---------------------------------------------------------------------------
# The window
# ---------------------------------------------------------------------------


class Clock:
    def __init__(self, now: float):
        self.now = now

    def __call__(self) -> float:
        return self.now


class NoProcesses:
    def find_game(self, save_folder_name):
        return []


class Running(NoProcesses):
    def __init__(self, names=("Virtual Families 2 - Modded.B202.exe",)):
        self.names = names

    def find_game(self, save_folder_name):
        return [(7, n) for n in self.names if n.split(".", 1)[0].casefold() == save_folder_name.casefold()]


@pytest.fixture(scope="module")
def tk_root():
    tk = pytest.importorskip("tkinter")
    try:
        top = tk.Tk()
    except Exception:
        pytest.skip("no display available for Tk")
    top.withdraw()
    yield top
    top.destroy()


@pytest.fixture
def root(tk_root):
    yield tk_root
    for pending in tk_root.tk.splitlist(tk_root.tk.call("after", "info")):
        tk_root.tk.call("after", "cancel", pending)


@pytest.fixture
def gmw(monkeypatch):
    import vf2_game_mechanics_window as module
    monkeypatch.setattr(module, "PROCESSES", NoProcesses())
    return module


def snapshot(folder: Path) -> dict:
    return {p.name: p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def _open(gmw, root, monkeypatch, now, families, **kw):
    clock = Clock(now)
    monkeypatch.setattr(gmw, "clock", clock)
    window = gmw.open_game_mechanics(root, families, **kw)
    root.update_idletasks()
    return window, clock


def _walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from _walk(child)


def test_auto_refresh_is_off_by_default_and_the_buttons_are_there(gmw, root, tmp_path, monkeypatch):
    folder = tmp_path / "Virtual Families 2 - Modded"
    put(folder, fixture("one_generation_slot3"), 1)
    window, _clock = _open(gmw, root, monkeypatch, 1_800_000_000, fam.find_families([folder]))
    assert window.mechanics_auto.get() is False
    labels = [w.cget("text") for w in _walk(window) if w.winfo_class() in ("TButton", "TCheckbutton")]
    for label in ("Refresh", gmw.AUTO_REFRESH, "Browse...", "Close"):
        assert label in labels
    assert "tick" in window.mechanics_jobs                          # the one timer is running
    window.mechanics_close()


def test_the_window_ticks_the_countdowns_in_place_and_writes_nothing(gmw, root, tmp_path, monkeypatch):
    path, s, saved = _sick_family(tmp_path, "Virtual Families 2 - Modded")
    before = snapshot(path.parent)
    start = s.header.start_time
    refused = AssertionError("the Game Mechanics window must not write")
    with mock.patch("pathlib.Path.write_bytes", side_effect=refused), \
            mock.patch("pathlib.Path.write_text", side_effect=refused):
        window, clock = _open(gmw, root, monkeypatch, start + saved + 3590, fam.find_families([path.parent]))
        page = window.mechanics_page.get("1.0", "end")
        assert f"Grains until {fam.when(s, saved + 3600)} (in 10 s)" in page
        assert f"Meats until {fam.when(s, saved + 50)}, {gm.DUE_NOW}" in page
        assert f"a headache (its time ends {fam.when(s, saved + 7200)} (in 1 h 00 min 10 s), real time)" in page
        reads = []
        monkeypatch.setattr(fam, "facts", lambda p: reads.append(p) or [])
        clock.now += 5
        window.mechanics_tick()
        page = window.mechanics_page.get("1.0", "end")
        assert f"Grains until {fam.when(s, saved + 3600)} (in 5 s)" in page
        assert "(in 1 h 00 min 05 s), real time)" in page
        clock.now += 5
        window.mechanics_tick()
        assert f"Grains until {fam.when(s, saved + 3600)}, {gm.DUE_NOW}" in window.mechanics_page.get("1.0", "end")
        assert reads == []                                          # a tick reads no file
        assert str(window.mechanics_page.cget("state")) == "disabled"
        window.mechanics_close()
    assert snapshot(path.parent) == before


def test_auto_refresh_reads_again_every_30_seconds_only_when_ticked(gmw, root, tmp_path, monkeypatch):
    folder = tmp_path / "Virtual Families 2 - Modded"
    put(folder, fixture("one_generation_slot3"), 1)
    window, clock = _open(gmw, root, monkeypatch, 1_800_000_000, fam.find_families([folder]))
    reads = []
    real = fam.facts
    monkeypatch.setattr(fam, "facts", lambda p: reads.append(p) or real(p))
    clock.now += gmw.AUTO_REFRESH_SECONDS + 1
    window.mechanics_tick()
    assert reads == []                                              # off by default: nothing read again
    window.mechanics_auto_button.invoke()                           # ticking it starts a full 30 seconds
    assert window.mechanics_auto.get() is True
    clock.now += gmw.AUTO_REFRESH_SECONDS - 1
    window.mechanics_tick()
    assert reads == []
    clock.now += 1
    window.mechanics_tick()
    assert len(reads) == 1
    window.mechanics_close()


def test_refresh_reads_the_families_again_and_keeps_the_chosen_one(gmw, root, tmp_path, monkeypatch):
    folder = tmp_path / "Virtual Families 2 - Modded"
    first = put(folder, fixture("one_generation_slot3"), 1)
    put(folder, fixture("pending_birth_slot1"), 2)
    window, _clock = _open(gmw, root, monkeypatch, 1_800_000_000, fam.find_families([folder]),
                           find=lambda: fam.find_families([folder]))
    window.family_box.current(1)
    window.family_box.event_generate("<<ComboboxSelected>>")
    window.update()
    first.unlink()                                                  # the test's own temporary copy
    window.mechanics_refresh()
    assert list(window.family_box.cget("values")) == [f"Save 2: Lorsieab2 ({folder.name})"]
    assert "Wizzy: Female, 28 years" in window.mechanics_page.get("1.0", "end")
    window.mechanics_close()


def test_the_line_says_when_the_save_was_written_and_when_the_game_is_running(gmw, root, tmp_path, monkeypatch):
    folder = tmp_path / "Virtual Families 2 - Modded"
    path = put(folder, fixture("one_generation_slot3"), 1)
    os.utime(path, (1_800_000_000, 1_800_000_000))
    window, _clock = _open(gmw, root, monkeypatch, 1_800_000_100, fam.find_families([folder]))
    assert window.mechanics_status.cget("text") == f"The save was last written {gm.moment(1_800_000_000)}."
    window.mechanics_close()
    monkeypatch.setattr(gmw, "PROCESSES", Running())
    window, _clock = _open(gmw, root, monkeypatch, 1_800_000_100, fam.find_families([folder]))
    words = window.mechanics_status.cget("text")
    assert words.startswith(f"The game is running: values are from the last save at {gm.moment(1_800_000_000)}.")
    assert "every 2 real-life minutes by its autosave" in words and gm.INDEX in words
    assert str(window.mechanics_status.cget("foreground")) == gmw.RUNNING_RED
    window.mechanics_close()


def test_game_running_looks_for_the_folders_game_and_the_chosen_exe(gmw, tmp_path):
    folder = tmp_path / "Virtual Families 2 - Modded"
    assert gmw.game_running(folder, None, Running())
    assert not gmw.game_running(folder, None, Running(("Other.exe",)))
    assert gmw.game_running(folder, tmp_path / "Other.exe", Running(("Other.exe",)))
    assert not gmw.game_running(folder, tmp_path / "Other.exe", Running(("Other.B202.exe",)))
    assert not gmw.game_running(folder, None, NoProcesses())
    assert gmw.save_status(None, False) == ""


def test_browse_keeps_the_exe_for_the_save_folder_and_never_writes_the_save(gmw, root, tmp_path, monkeypatch):
    folder = tmp_path / "Virtual Families 2 - Modded"
    put(folder, fixture("one_generation_slot3"), 1)
    before = snapshot(folder)
    exe = tmp_path / "Games" / "VF2 Modded.exe"
    exe.parent.mkdir()
    exe.write_bytes(b"MZ")
    asked, kept = [], []
    monkeypatch.setattr(gmw, "ask_exe", lambda parent, f, current: asked.append((f, current)) or str(exe))
    exes: dict = {}
    window, _clock = _open(gmw, root, monkeypatch, 1_800_000_000, fam.find_families([folder]), exes=exes,
                           save_exes=lambda store: kept.append(dict(store)))
    window.mechanics_browse_exe()
    assert asked == [(folder, None)]
    assert kept == [{str(folder): str(exe)}] and exes == {str(folder): str(exe)}
    window.mechanics_browse_exe()                                   # remembered for the folder
    assert asked[-1] == (folder, exe)
    window.mechanics_close()
    assert snapshot(folder) == before


def test_browse_refuses_a_file_that_is_not_a_program(gmw, root, tmp_path, monkeypatch):
    folder = tmp_path / "Virtual Families 2 - Modded"
    put(folder, fixture("one_generation_slot3"), 1)
    note = tmp_path / "notes.txt"
    note.write_text("x")
    monkeypatch.setattr(gmw, "ask_exe", lambda parent, f, current: str(note))
    shown, kept = [], []
    monkeypatch.setattr(gmw.messagebox, "showerror", lambda *a, **k: shown.append(a))
    window, _clock = _open(gmw, root, monkeypatch, 1_800_000_000, fam.find_families([folder]),
                           save_exes=lambda store: kept.append(store))
    window.mechanics_browse_exe()
    assert shown and "is not a program (.exe). Nothing was changed." in shown[-1][1]
    assert kept == []
    window.mechanics_close()


def test_the_settings_file_keeps_the_exes_and_every_other_key(tmp_path):
    import json

    import offline_vf2_patcher_gui as gui
    path = tmp_path / "patcher_local_settings.json"
    path.write_text(json.dumps({"vanilla_game_dir": "C:/Games/VF2"}), encoding="utf-8")
    assert gui.load_saved_game_mechanics_exes(path) == {}
    gui.save_saved_game_mechanics_exes({"C:/Saves/VF2": "C:/Games/VF2/VF2.exe"}, path)
    assert gui.load_saved_game_mechanics_exes(path) == {"C:/Saves/VF2": "C:/Games/VF2/VF2.exe"}
    assert json.loads(path.read_text(encoding="utf-8"))["vanilla_game_dir"] == "C:/Games/VF2"


def test_closing_cancels_the_timer(gmw, root, tmp_path, monkeypatch):
    window, _clock = _open(gmw, root, monkeypatch, 1_800_000_000, [])
    path = str(window)
    window.mechanics_close()
    assert window.mechanics_jobs == {} and window.mechanics_live["closed"] is True
    pending = [root.tk.call("after", "info", job) for job in root.tk.splitlist(root.tk.call("after", "info"))]
    assert not any(path in " ".join(map(str, root.tk.splitlist(script))) for script in pending)


def test_destroying_the_window_also_cancels_the_timer(gmw, root, monkeypatch):
    window, _clock = _open(gmw, root, monkeypatch, 1_800_000_000, [])
    window.destroy()
    assert window.mechanics_jobs == {} and window.mechanics_live["closed"] is True
