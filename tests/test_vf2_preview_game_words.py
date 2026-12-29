"""The game's words in the patcher's windows: vf2_translations.game_line / game_text (a game line in the translation
chosen in the Translations window, by its string id, never by its English) and the one window that draws them, the
Upscaling tab's preview of the Details screen (src/vf2_picture_preview.py, screen_words).

* The lookup: by id (two game lines with the same English each get their own translation); every fallback is the
  English with its reason, under vf2tr_b200.dll's rules (no choice, a missing or unusable file, a line not in the
  file, an English column that no longer matches, an untranslated line, a mistake, a line longer than its space, a
  line the game never translates); the first of two rows with one key counts; a changed file is read again.
* The Details screen's words: each is the game line the game's own code asks for (the GetString call at its address
  in the original executable, VF2_VANILLA_EXE) with that English in the game's own table; with French chosen the
  picture shows the French (the public translations/fr.tsv), English chosen shows it exactly as before; a letter
  outside Windows-1252 is drawn with the game's fonts and patcher-made glyphs, or as "?" without them.
* The log line: the language and each word left in English, written once per change.
* src/ and work/ copies are byte for byte the same.
"""
from __future__ import annotations

import contextlib
import os
import shutil
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import vf2_picture_preview as pp  # noqa: E402
import vf2_translation_format as tf  # noqa: E402
import vf2_translation_strings as ts  # noqa: E402
import vf2_translations as trs  # noqa: E402

VANILLA_EXE = Path(os.environ.get("VF2_VANILLA_EXE")
                   or ROOT / "work" / "vanilla_runtime_payload" / "Virtual Families 2.exe")
GAME_DIR = Path(os.environ.get("VF2_VANILLA_GAME_DIR") or VANILLA_EXE.parent)
HAVE_EXE = VANILLA_EXE.is_file()
HAVE_GAME = (GAME_DIR / "Images").is_dir()
needs_exe = pytest.mark.skipif(not HAVE_EXE, reason="no original Virtual Families 2.exe (VF2_VANILLA_EXE)")
needs_game = pytest.mark.skipif(not HAVE_GAME, reason="no original game folder (VF2_VANILLA_EXE's folder)")
GET_STRING = 0x448E90                   # theStringManager::GetString in the original executable
CHOICE = {"vf2": "vf2/test.tsv"}


def write_translation(folder: Path, rows, game_title: str = "Virtual Families 2") -> Path:
    """A translation file of `rows` [(string id, English, translation)] (or [(key, English, translation)])."""
    lines = ["# a test translation", "Key\tEnglish\tTranslation\tNotes", "@format\t1\t1", f"@game\t{game_title}\t",
             "@language\tEnglish\tFrançais", "@code\ten\tfr"]
    for ident, english, translation in rows:
        key = ident if isinstance(ident, str) else tf.make_key("strings", str(ident), english)
        lines.append(f"{key}\t{tf.encode_escapes(english)}\t{tf.encode_escapes(translation)}\t")
    path = folder / "vf2" / "test.tsv"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(("\r\n".join(lines) + "\r\n").encode("utf-8"))
    return path


# ------------------------------------------------------------------ the lookup

def test_the_lookup_is_by_id_never_by_english(tmp_path):
    # "Salary" is two game lines (eString_StartingSalary 115, eString_Salary 123), "Yes" three: each its own words
    write_translation(tmp_path, [(115, "Salary", "Salaire de départ"), (123, "Salary", "Salaire"),
                                 (1886, "Yes", "Oui"), (2650, "Yes", "D'accord")])
    assert trs.game_text(123, "Salary", choices=CHOICE, folder=tmp_path) == "Salaire"
    assert trs.game_text(115, "Salary", choices=CHOICE, folder=tmp_path) == "Salaire de départ"
    assert trs.game_text(1886, "Yes", choices=CHOICE, folder=tmp_path) == "Oui"
    assert trs.game_text(2650, "Yes", choices=CHOICE, folder=tmp_path) == "D'accord"
    line = trs.game_line(123, "Salary", choices=CHOICE, folder=tmp_path)
    assert line.translated and line.why == "" and (line.string_id, line.english) == (123, "Salary")
    # a game line the file does not have is English, whatever other line has the same English
    line = trs.game_line(2380, "Yes", choices=CHOICE, folder=tmp_path)
    assert line.shown == "Yes" and line.why == "the file does not have this line"
    lines = trs.game_lines([(123, "Salary"), (115, "Salary")], choices=CHOICE, folder=tmp_path)
    assert [x.shown for x in lines] == ["Salaire", "Salaire de départ"]


def test_every_fallback_is_the_english_with_why(tmp_path):
    never = int(next(iter(ts.limits()["never"])))
    old_key = tf.make_key("strings", "1924", "Age (older words)")
    write_translation(tmp_path, [
        (old_key, "Age (older words)", "Âge"),          # its English is not the game's: another version of the game
        (1970, "Gender", ""),                           # not translated
        (102, "Married", "Marié {name}"),               # a {name} the English does not have: a mistake
        (1977, "Female", "Féminin"),                    # 8 bytes; the game copies Female into a 6-byte place
        (never, ".", ","),                              # the decimal point: never translated
        (103, "Children", "Enfants"), (103, "Children", "Les enfants"),     # the same key twice: the first counts
    ])

    def why(string_id, english):
        line = trs.game_line(string_id, english, choices=CHOICE, folder=tmp_path)
        assert line.shown == english or line.translated
        return line.why

    assert "another version of the game" in why(1924, "Age")
    assert why(1970, "Gender") == "not translated in the file"
    assert why(102, "Married") == "its translation has a mistake ({name} is not in the English; this line shows English)"
    assert why(1977, "Female") == "too long for its space (8 bytes, at most 6)"
    assert ts.room(1977, "Female") == 6
    assert why(never, ".") == "the game never translates this line"
    assert trs.game_text(103, "Children", choices=CHOICE, folder=tmp_path) == "Enfants"
    # no choice, a choice whose file is gone, a file for another game, a file that is not text
    assert trs.game_line(123, "Salary", choices={"vf2": ""}, folder=tmp_path).why == "English is chosen"
    gone = trs.game_line(123, "Salary", choices={"vf2": "vf2/gone.tsv"}, folder=tmp_path)
    assert gone.shown == "Salary" and "vf2/gone.tsv is not in the translations folder" in gone.why
    write_translation(tmp_path / "other", [(123, "Salary", "Salaire")], game_title="Virtual Families")
    other = trs.game_line(123, "Salary", choices=CHOICE, folder=tmp_path / "other")
    assert other.shown == "Salary" and "cannot be used" in other.why
    bad = tmp_path / "bad" / "vf2" / "test.tsv"
    bad.parent.mkdir(parents=True)
    bad.write_bytes(b"\xff\x00\xfe not text")
    assert trs.game_line(123, "Salary", choices=CHOICE, folder=tmp_path / "bad").shown == "Salary"
    assert trs.game_language("vf2", {"vf2": ""}, tmp_path) == ("", "")
    assert trs.game_language("vf2", CHOICE, tmp_path) == ("Français", "vf2/test.tsv")


def test_a_changed_file_is_read_again(tmp_path):
    path = write_translation(tmp_path, [(123, "Salary", "Salaire")])
    assert trs.game_text(123, "Salary", choices=CHOICE, folder=tmp_path) == "Salaire"
    stamp = path.stat().st_mtime_ns
    write_translation(tmp_path, [(123, "Salary", "Paie")])
    os.utime(path, ns=(stamp + 10_000_000_000, stamp + 10_000_000_000))
    assert trs.game_text(123, "Salary", choices=CHOICE, folder=tmp_path) == "Paie"


def test_the_shipped_french_gives_the_same_words_as_reading_the_whole_file(tmp_path):
    # the lookup reads only the rows it needs; the whole file read by the format module agrees
    shutil.copy(ROOT / "translations" / "fr.tsv", (tmp_path / "vf2").mkdir() or tmp_path / "vf2" / "fr.tsv")
    choice = {"vf2": "vf2/fr.tsv"}
    whole = tf.parse_bytes((tmp_path / "vf2" / "fr.tsv").read_bytes(), "vf2").translations()
    for english, (_at, sid) in pp.WORD_IDS.items():
        line = trs.game_line(sid, english, choices=choice, folder=tmp_path)
        assert line.translated, (english, line.why)
        assert line.shown == whole[tf.make_key("strings", str(sid), english)]


# ------------------------------------------------------------------ the Details screen's words

@needs_exe
def test_each_word_is_the_game_line_the_details_screen_asks_for():
    capstone = pytest.importorskip("capstone")
    exe = VANILLA_EXE.read_bytes()
    table = ts.read_table(exe)
    changed = {int(r["id"]) for r in ts.patch_data().get("changed", [])}
    assert len({sid for _at, sid in pp.WORD_IDS.values()}) == len(pp.WORD_IDS)
    for english, (_at, sid) in pp.WORD_IDS.items():
        assert table[sid][1].decode("cp1252") == english, (english, sid, table[sid])
        assert sid not in changed                       # no patch rewrites these words: the template has this English
        assert sid not in {int(k) for k in ts.limits()["never"]}
    for value in pp.VALUE_WORDS:
        assert value in pp.WORD_IDS and value in {row[4] for row in pp.ROWS}
    assert {row[0] for row in pp.ROWS} | {m[0] for m in pp.METER_LABELS} | {"Done"} | set(pp.VALUE_WORDS) \
        == set(pp.WORD_IDS)
    # each address is a call of GetString with the word's id pushed just before it (Yes and Female: the screen's
    # Yes/No and Male/Female choice, both ids pushed)
    import struct
    sys.path.insert(0, str(ROOT / "runtime" / "tools"))
    from gen_b200_history_sites import Exe
    image = Exe(exe)
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    pairs = {"Yes": {1886, 1887}, "Female": {1976, 1977}}
    for english, (at, sid) in pp.WORD_IDS.items():
        call = image.read(at, 5)
        assert call[0] == 0xE8 and (at + 5 + struct.unpack("<i", call[1:])[0]) & 0xFFFFFFFF == GET_STRING, english
        before = None
        for back in range(40, 4, -1):
            ins = list(md.disasm(image.read(at - back, back + 5), at - back))
            if ins and ins[-1].address == at:
                before = ins[:-1]
                break
        assert before, english
        pushed = {int(i.op_str, 0) for i in before if i.mnemonic == "push" and i.op_str.startswith("0x")}
        assert pairs.get(english, {sid}) <= pushed, (english, sorted(pushed))
    # the run of label calls is one function, the one that also places Done's picture 297 at (4, 733): the screen
    labels = [at for english, (at, _sid) in pp.WORD_IDS.items() if english not in pp.VALUE_WORDS]
    start, end = min(labels), max(labels)
    body = list(md.disasm(image.read(start, end - start + 5), start))
    assert not any(i.mnemonic == "ret" for i in body)
    head = [i.op_str for i in md.disasm(image.read(start - 0x60, 0x60), start - 0x60)]
    assert "0x129" in head and "ecx, 0x2dd" in head and pp.DONE == (297, 4, 733)


@pytest.fixture(scope="module")
def french_folder(tmp_path_factory):
    folder = tmp_path_factory.mktemp("tr")
    (folder / "vf2").mkdir()
    shutil.copy(ROOT / "translations" / "fr.tsv", folder / "vf2" / "fr.tsv")
    return folder


@pytest.fixture(scope="module")
def english_frame():
    if not HAVE_GAME:
        pytest.skip("no original game folder")
    return pp.details_scene(GAME_DIR)[0]


@needs_game
def test_english_chosen_draws_exactly_as_before(english_frame, tmp_path):
    words = pp.screen_words({"vf2": ""}, tmp_path)
    assert all(w.shown == w.english and w.why == "English is chosen" for w in words.values())
    assert pp.details_scene(GAME_DIR, words)[0].data == english_frame.data


@needs_game
def test_the_preview_shows_french_with_french_chosen(english_frame, french_folder, monkeypatch):
    choice = {"vf2": "vf2/fr.tsv"}
    words = pp.screen_words(choice, french_folder)
    assert {e: w.shown for e, w in words.items()} == {
        "Done": "Terminé", "Age": "Âge", "Gender": "Sexe", "Married": "Marié(e)", "Children": "Enfants",
        "Likes": "Aime", "Dislikes": "N'aime pas", "Profession": "Métier", "Level": "Niveau", "Salary": "Salaire",
        "Wants kids?": "Veut des enfants ?", "Progress": "Progression", "Happiness": "Bonheur",
        "Health": "Santé", "Fed": "Rassasié", "Energy": "Énergie", "Yes": "Oui", "Female": "Femme"}
    # preview_scene reads the choice the Translations window saved
    (french_folder / "choice.json").write_text('{"vf2": "vf2/fr.tsv"}', encoding="utf-8")
    monkeypatch.setattr(trs, "TRANSLATIONS_DIR", french_folder)
    monkeypatch.setattr(trs, "CHOICE_PATH", french_folder / "choice.json")
    frame, focus = pp.preview_scene(GAME_DIR)
    assert frame.data != english_frame.data
    assert frame.data == pp.details_scene(GAME_DIR, words)[0].data

    def box(image, x0, y0, x1, y1):
        return b"".join(image.data[4 * (y * 1024 + x0):4 * (y * 1024 + x1)] for y in range(y0, y1))

    # each label's place changed (its words are French), the family member and the sample name did not
    for label, _colour, x, y, _value in pp.ROWS:
        assert box(frame, x - 60, y, x, y + 28) != box(english_frame, x - 60, y, x, y + 28), label
    for label, _colour, y in pp.METER_LABELS:
        assert box(frame, pp.METER_LABEL_X - 60, y, pp.METER_LABEL_X, y + 28) != \
            box(english_frame, pp.METER_LABEL_X - 60, y, pp.METER_LABEL_X, y + 28), label
    x, y, w, h = focus
    assert box(frame, x, y, x + w, y + h) == box(english_frame, x, y, x + w, y + h)
    # the sample values that are no single game line stay as they are
    assert box(frame, 626, 33, 700, 61) == box(english_frame, 626, 33, 700, 61)        # Artist


@needs_game
def test_a_letter_outside_windows_1252_is_drawn_as_the_game_draws_it(english_frame, monkeypatch):
    import vf2_text_tool
    words = {"Age": types.SimpleNamespace(shown="年齢 Łódź")}
    with_fonts = pp.details_scene(GAME_DIR, words)[0]
    monkeypatch.setattr(vf2_text_tool, "images_folder", lambda _folder: None)
    without = pp.details_scene(GAME_DIR, words)[0]
    as_marks = pp.details_scene(GAME_DIR, {"Age": "?? ?ód?"})[0]      # what Windows-1252 has of it
    assert without.data == as_marks.data                # no fonts: Windows-1252, the rest as "?"
    assert with_fonts.data != without.data and with_fonts.data != english_frame.data


# ------------------------------------------------------------------ the log

def test_the_log_names_the_language_and_each_english_word(tmp_path):
    write_translation(tmp_path, [(1924, "Age", "Âge"), (1977, "Female", "Féminin")])
    text = pp.words_log(CHOICE, tmp_path)
    assert text.startswith("Upscaling preview: the Details screen's game words are in Français (vf2/test.tsv): "
                           f"1 of {len(pp.WORD_IDS)} translated. In English: ")
    assert "Female (strings/1977: too long for its space (8 bytes, at most 6))" in text
    assert "Gender (strings/1970: the file does not have this line)" in text
    assert pp.words_log({"vf2": ""}, tmp_path) == ("Upscaling preview: the Details screen's game words are in "
                                                    "English (English is chosen).")


def test_the_patcher_logs_the_preview_words_once_per_change(monkeypatch):
    import offline_vf2_patcher_gui as gui
    said = []
    app = types.SimpleNamespace(_append_log=said.append)
    line = ["Upscaling preview: in English."]
    monkeypatch.setattr(pp, "words_log", lambda: line[0])
    gui.VF2PatcherGUI._log_picture_preview_words(app)
    gui.VF2PatcherGUI._log_picture_preview_words(app)
    line[0] = "Upscaling preview: in French."
    gui.VF2PatcherGUI._log_picture_preview_words(app)

    def broken():
        raise OSError("disk gone")
    monkeypatch.setattr(pp, "words_log", broken)
    gui.VF2PatcherGUI._log_picture_preview_words(app)
    assert said == ["Upscaling preview: in English.\n", "Upscaling preview: in French.\n",
                    "Upscaling preview: the Details screen's game words could not be looked up (disk gone); "
                    "English.\n"]


# ------------------------------------------------------------------ the Translations window tells the patcher

def test_choosing_french_redraws_the_preview_in_french_with_no_other_action(tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    import json
    import time
    import offline_vf2_patcher_gui as gui
    folder = tmp_path / "translations"
    write_translation(folder, [(1924, "Age", "Âge"), (1977, "Female", "Femme")])
    (tmp_path / "choice.json").write_text(json.dumps({"vf2": ""}), encoding="utf-8")
    monkeypatch.setattr(trs, "TRANSLATIONS_DIR", folder)
    monkeypatch.setattr(trs, "CHOICE_PATH", tmp_path / "choice.json")
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "s.json")
    (tmp_path / "s.json").write_text(json.dumps({}), encoding="utf-8")
    drawn = []

    def scene(game_folder):                 # the real scene's words, without its seconds of drawing
        drawn.append({english: w.shown for english, w in pp.screen_words().items()})
        return None
    monkeypatch.setattr(pp, "preview_scene", scene)
    try:
        root = tk.Tk()
    except Exception:
        pytest.skip("no display available for Tk")
    root.withdraw()

    def wait_for(count):
        end = time.monotonic() + 60
        while len(drawn) < count and time.monotonic() < end:
            root.update()
            time.sleep(0.02)
        assert len(drawn) == count, drawn

    try:
        app = gui.VF2PatcherGUI(root)
        logged = []
        real_log = app._append_log
        monkeypatch.setattr(app, "_append_log", lambda text: (logged.append(text), real_log(text)))
        app.game_dir_var.set(str(tmp_path))
        app.notebook.select(app.picture_holder)          # the Upscaling tab: the preview draws, in English
        root.update()
        app._picture_preview_shown()
        wait_for(1)
        assert drawn[0]["Age"] == "Age" and drawn[0]["Female"] == "Female"
        window = app.translations()                      # Tools tab, Translations...
        assert window.on_choice == app._translation_chosen
        labels = list(window.language_box.cget("values"))
        window.language_var.set(next(label for label in labels if label.startswith("Français")))
        window.choose()                                  # what choosing in its list does (<<ComboboxSelected>>)
        wait_for(2)                                      # redrawn by itself, in French
        assert drawn[1]["Age"] == "Âge" and drawn[1]["Female"] == "Femme" and drawn[1]["Gender"] == "Gender"
        french = [t for t in logged if "game words are in Français" in t]
        assert len(french) == 1 and "2 of 18 translated" in french[0]
        window.language_var.set(labels[0])               # English (original)
        window.choose()
        wait_for(3)
        assert drawn[2]["Age"] == "Age"
        english = [t for t in logged if "game words are in English" in t]
        assert len(english) == 2                         # when first drawn, and now: once per change
        app._translation_chosen()                        # told again with nothing changed: no new line
        assert sum("game words are in English" in t for t in logged) == 2
    finally:
        with contextlib.suppress(tk.TclError):
            root.destroy()


def test_a_failing_patcher_window_never_stops_the_choice(tmp_path):
    import vf2_translations_window as trw
    said, status = [], []

    def broken():
        raise RuntimeError("no preview")
    window = types.SimpleNamespace(               # TranslationsWindow.choose's own fields, without a Tk window
        game="vf2", items=[], folder=tmp_path, choices_path=tmp_path / "c.json", log=said.append, on_choice=broken,
        language_box=types.SimpleNamespace(cget=lambda _name: (trw.ENGLISH,), current=lambda: 0),
        language_var=types.SimpleNamespace(get=lambda: trw.ENGLISH),
        choice_status=types.SimpleNamespace(set=status.append), game_folders=lambda _game: [],
        _words_changed=lambda: None)
    assert trw.TranslationsWindow.choose(window) == []
    assert said == ["The patcher's window could not follow the new language: no preview\n"]
    assert trs.load_choices(tmp_path / "c.json")["vf2"] == "" and status

def test_src_and_work_are_the_same():
    for name in ("vf2_translations.py", "vf2_picture_preview.py", "offline_vf2_patcher_gui.py",
                 "vf2_translations_window.py"):
        assert (ROOT / "src" / name).read_bytes() == (ROOT / "work" / name).read_bytes(), name
