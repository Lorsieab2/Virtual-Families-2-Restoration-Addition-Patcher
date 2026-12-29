"""The patcher's own windows are translatable (src/vf2_window_text.py): every word they show passes through one lookup,
every such line is in the Translations template, and with no translation the English is unchanged. Ported from the
Virtual Families 1 Fun Patcher's tests/test_window_text.py.

The windows' words come into the lookup a group of windows at a time: the words not converted yet are listed in
runtime/tools/vf2_window_strings.LATER, which only ever shrinks (a name with no words behind it fails here)."""
from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "runtime" / "tools"))

import vf2_translation_format as tfmt  # noqa: E402
import vf2_translation_strings as vts  # noqa: E402
import vf2_window_strings as tool  # noqa: E402
import vf2_window_text as wt  # noqa: E402

# The module that is the Virtual Villagers patcher's byte for byte (its words come through vf2_scrollbars).
NOT_WINDOW_MODULES = {"scroll_both.py"}
# The words a helper's text parameter is called by (HELPER_SINKS).
TEXT_PARAMETERS = {"text", "title", "message", "lines", "question"}


@pytest.fixture(scope="module")
def collected() -> list[dict]:
    return tool.collect()


@pytest.fixture(autouse=True)
def english():
    wt.use({})
    yield
    wt.use({})


def write_translation(path: Path, translations: dict[str, str], code: str = "fr") -> Path:
    entries = [tfmt.Entry(wt.key_of("backups.refresh", "Refresh"), "Refresh")] + vts.window_entries()
    tf = tfmt.new_file("vf2", entries, "Test", code)
    for row in tf.rows:
        if row.key in translations:
            row.translation = translations[row.key]
    path.write_bytes(tfmt.to_bytes(tf))
    return path


# --------------------------------------------------------------------------- the lookup
def test_with_no_translation_every_line_is_its_english_byte_for_byte():
    line = wt.W("test.line", "Save folder:")
    assert line == "Save folder:" and type(wt.T(line)) is str and wt.T(line) == "Save folder:"
    assert wt.T("test.inline", "Refresh") == "Refresh"
    assert wt.T("test.values", "The backups could not be listed ({error}).", error="Access denied") == \
        "The backups could not be listed (Access denied)."
    assert wt.E("test.values", "{n} left", n=3) == "3 left"


def test_a_plural_choice_gives_the_english_words_for_every_count():
    for n, words in ((0, "0 files"), (1, "1 file"), (2, "2 files"), (21, "21 files")):
        assert wt.T("test.files", "{count} {count: one=file | other=files}", count=n) == words


def test_a_translated_line_is_shown_and_a_changed_english_falls_back():
    wt.use({wt.key_of("test.refresh", "Refresh"): "Actualiser"}, "fr")
    assert wt.T("test.refresh", "Refresh") == "Actualiser"
    assert wt.T(wt.W("test.refresh", "Refresh")) == "Actualiser"
    assert wt.T("test.refresh", "Refresh now") == "Refresh now"         # its English changed: English
    assert wt.T("test.other", "Refresh") == "Refresh"                   # another line with the same words
    assert wt.E("test.refresh", "Refresh") == "Refresh"                 # the logs' words stay English


def test_values_and_choices_are_filled_in_the_translation():
    wt.use({wt.key_of("test.files", "{count} {count: one=file | other=files}"):
            "{count} {count: one=fichier | other=fichiers}"}, "fr")
    assert wt.T("test.files", "{count} {count: one=file | other=files}", count=1) == "1 fichier"
    assert wt.T("test.files", "{count} {count: one=file | other=files}", count=0) == "0 fichier"   # French: 0 is one
    assert wt.T("test.files", "{count} {count: one=file | other=files}", count=5) == "5 fichiers"


def test_a_path_is_shown_in_its_ordinary_form():
    assert wt.T("test.path", "{folder} is missing.", folder="\\\\?\\C:\\Games\\VF2") == "C:\\Games\\VF2 is missing."


def test_a_long_line_is_translated_a_part_at_a_time_and_joins_back_whole():
    sentences = [f"Sentence number {n} says a good deal about the patch it belongs to, and then some more." for n in
                 range(20)]
    english = " ".join(sentences)
    assert len(english.encode("utf-8")) > wt.MAX_ENGLISH
    parts = wt.part_names("test.long", english)
    assert len(parts) > 1 and all(len(p[1].encode("utf-8")) <= wt.MAX_ENGLISH for p in parts)
    assert "".join(text + space for _n, text, space in parts) == english
    assert wt.T("test.long", english) == english
    wt.use({wt.key_of(parts[0][0], parts[0][1]): "TRANSLATED."})
    assert wt.T("test.long", english) == "TRANSLATED." + parts[0][2] + english[len(parts[0][1] + parts[0][2]):]


def test_one_long_sentence_is_cut_at_its_commas():
    english = ", ".join(f"item {n} of a very long list" for n in range(40)) + "."
    parts = wt.parts_of(english)
    assert len(parts) > 1 and "".join(a + b for a, b in parts) == english
    assert all(len(a.encode("utf-8")) <= wt.MAX_ENGLISH for a, _b in parts)


def test_the_chosen_translation_file_is_read(tmp_path):
    key = wt.key_of("backups.refresh", "Refresh")
    write_translation(tmp_path / "fr.tsv", {key: "Actualiser"})
    wt.load_chosen({"vf2": "fr.tsv"}, tmp_path)
    assert wt.T("backups.refresh", "Refresh") == "Actualiser"
    wt.load_chosen({"vf2": ""}, tmp_path)
    assert wt.T("backups.refresh", "Refresh") == "Refresh"
    wt.load_chosen({"vf2": "gone.tsv"}, tmp_path)
    assert wt.T("backups.refresh", "Refresh") == "Refresh"
    (tmp_path / "bad.tsv").write_bytes(b"\xff\xfe not a translation")
    wt.load_chosen({"vf2": "bad.tsv"}, tmp_path)
    assert wt.T("backups.refresh", "Refresh") == "Refresh"
    wt.reload({"vf2": "fr.tsv"}, tmp_path)
    assert wt.T("backups.refresh", "Refresh") == "Actualiser"


def test_only_the_window_lines_are_read_and_a_bad_one_shows_english(tmp_path):
    """read_file parses the file's patch/window. rows alone (vf2_translations._only_lines): a game line's translation
    is not a window's, and a window line with a mistake (its {count} left out) shows English."""
    game_key = tfmt.make_key("strings", "113", "Try Again")
    good, bad = wt.key_of("backups.refresh", "Refresh"), wt.key_of("test.files", "{count} files")
    tf = tfmt.new_file("vf2", [tfmt.Entry(game_key, "Try Again"), tfmt.Entry(good, "Refresh"),
                               tfmt.Entry(bad, "{count} files")], "Test", "fr")
    for row, text in zip(tf.rows, ("Réessayer", "Actualiser", "des fichiers")):
        row.translation = text
    path = tmp_path / "fr.tsv"
    path.write_bytes(tfmt.to_bytes(tf))
    words, code = wt.read_file(path)
    assert code == "fr" and words == {good: "Actualiser"}


def test_the_patcher_reads_the_choice_before_its_window_and_again_when_it_changes():
    """offline_vf2_patcher_gui.main reads the chosen translation before the main window is built (its title and tabs),
    and _translation_chosen (the Translations window's on_choice) reads it again."""
    tree = ast.parse((ROOT / "src" / "offline_vf2_patcher_gui.py").read_text(encoding="utf-8"))
    functions = {f.name: f for f in ast.walk(tree) if isinstance(f, ast.FunctionDef)}

    def calls(function) -> list[str]:
        return [ast.unparse(node.func) for node in ast.walk(function) if isinstance(node, ast.Call)]

    main = calls(functions["main"])
    assert main.index("vf2_window_text.load_chosen") < main.index("VF2PatcherGUI")
    assert "vf2_window_text.reload" in calls(functions["_translation_chosen"])


# --------------------------------------------------------------------------- every line in the template
def test_the_window_lines_file_is_what_the_source_gives(collected):
    """src/vf2_window_strings.json (and work/'s twin) is written by runtime/tools/vf2_window_strings.py from every W/T
    call (and the patch list, once the window shows it through the lookup)."""
    text = tool.render(collected)
    assert text == tool.OUT.read_text(encoding="utf-8"), \
        "src/vf2_window_strings.json is out of date: run python runtime/tools/vf2_window_strings.py"
    assert text == tool.TWIN.read_text(encoding="utf-8"), "work/vf2_window_strings.json is not src's"


def test_src_and_work_hold_the_same_window_text():
    assert (ROOT / "src" / "vf2_window_text.py").read_bytes() == (ROOT / "work" / "vf2_window_text.py").read_bytes()


def test_every_window_line_is_in_the_translations_template_after_the_patches_lines(collected):
    rows = collected
    entries = vts.window_entries()
    assert [e.key for e in entries] == [wt.key_of(r["name"], r["english"]) for r in rows]
    for entry in entries:
        assert entry.is_format is False and vts.is_format_key(entry.key) is False and vts.is_window_key(entry.key)
        assert int(1.6 * len(entry.english.encode("utf-8"))) <= entry.max_length <= wt.ROOM_MAX
        assert "the patcher's own window" in entry.notes
    names = {r["name"] for r in rows}
    assert {"gui.app_name", "gui.tab_patches", "gui.tab_upscaling", "gui.tab_tools"} <= names
    shows = any(tool.shows_settings(p.read_text(encoding="utf-8-sig")) for p in (ROOT / "src").glob("*.py"))
    settings = {f"setting.{s['id']}.label" for s in tool.bundle_settings()}
    assert settings <= names if shows else not settings & names, "every patch's name, once the window shows it"


def test_the_patches_lines_come_before_the_windows_lines():
    """vf2tr_b200.dll keeps the first "patch/" line of an English, and passes the windows' lines over: a window line
    with the same English as a line the game shows never takes its place."""
    template = vts.entries_for(None)
    windows = vts.window_entries()
    assert windows and template[-len(windows):] == windows
    assert template[-len(windows) - len(vts.patch_entries()):-len(windows)] == vts.patch_entries()
    assert not any(vts.is_window_key(e.key) for e in vts.patch_entries())


def test_the_patch_list_can_be_lines_of_the_template():
    """Every patch's name and description in work/export_offline_patch_bundle.SETTINGS (the eleven Difficulty Sliders'
    rows too) makes lines: no description has a sentence too long for a line, and its parts join back whole."""
    import vf2_difficulty_sliders as sliders
    settings = tool.bundle_settings()
    lines = tool.manifest_lines(settings)
    names = {name for name, _english, _where in lines}
    assert {f"setting.{s}.label" for s in sliders.SETTING_IDS} <= names
    assert {"setting.core_executable.label", "setting.core_executable.description"} <= names
    rows = tool.rows_of(lines)
    assert len(rows) > len(lines)                       # the long descriptions are several lines each
    by_name = {r["name"]: r["english"] for r in rows}
    for name, english, _where in lines:
        assert "".join(by_name[part] + space for part, _e, space in wt.part_names(name, english)) == english


def test_a_new_translation_has_every_window_line_and_reads_back(tmp_path):
    entries = vts.window_entries()
    tf = tfmt.new_file("vf2", vts.patch_entries() + entries, "Français", "fr")
    data = tfmt.to_bytes(tf)
    again = tfmt.parse_bytes(data, "vf2")
    keys = {r.key for r in again.rows}
    assert {e.key for e in entries} <= keys
    assert not again.errors


# --------------------------------------------------------------------------- no word around the lookup
def test_no_window_line_is_handed_to_a_window_without_the_lookup():
    """Every title, label, button, menu, message box and status line in the window modules passes through T (a
    module constant in words is declared with W), but the words LATER leaves for later; see
    runtime/tools/vf2_window_strings.py bypasses_in."""
    found = tool.bypasses()
    assert not found, "words shown without vf2_window_text.T:\n" + "\n".join(found[:80]) + (
        f"\n... and {len(found) - 80} more" if len(found) > 80 else "")


def test_every_module_that_makes_a_window_is_a_window_module():
    """WINDOW_MODULES is every module of the patcher that makes a window (imports tkinter), and more: a new window
    module is checked from the start."""
    for path in sorted((ROOT / "src").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        tk = any(isinstance(n, ast.Import) and any(a.name.split(".")[0] == "tkinter" for a in n.names)
                 or isinstance(n, ast.ImportFrom) and (n.module or "").split(".")[0] == "tkinter"
                 for n in ast.walk(tree))
        if tk and path.name not in NOT_WINDOW_MODULES:
            assert path.name in wt.WINDOW_MODULES, path.name
    for file_name in wt.WINDOW_MODULES:
        assert (ROOT / "src" / file_name).is_file(), file_name


def _defined(file_name: str) -> set[str]:
    tree = ast.parse((ROOT / "src" / file_name).read_text(encoding="utf-8-sig"))
    defined = {t.id for node in tree.body if isinstance(node, (ast.Assign, ast.AnnAssign))
               for t in (node.targets if isinstance(node, ast.Assign) else [node.target]) if isinstance(t, ast.Name)}
    return defined | {f.name for f in ast.walk(tree)
                      if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}


def test_every_name_left_for_later_and_every_module_listed_is_there():
    """LATER and NOT_WINDOW_WORDS name things that exist: a renamed or removed one is taken off, never kept as a
    blanket exception."""
    for listing in (tool.LATER, tool.NOT_WINDOW_WORDS):
        for file_name, names in listing.items():
            assert file_name in wt.WINDOW_MODULES, file_name
            assert names and len(set(names)) == len(names), file_name
            assert not set(names) - _defined(file_name), (file_name, sorted(set(names) - _defined(file_name)))


def test_every_name_left_for_later_still_has_words_behind_it():
    """The ratchet: a LATER name whose words all pass through T now (or are gone) is taken off. LATER only shrinks."""
    stale = []
    for file_name, names in tool.LATER.items():
        needed = tool.later_needed((ROOT / "src" / file_name).read_text(encoding="utf-8-sig"), file_name)
        stale += [f"{file_name}: {name}" for name in names if not needed.get(name)]
    assert not stale, "take these off vf2_window_strings.LATER (nothing left for later):\n" + "\n".join(stale)


def test_every_name_kept_out_of_the_lookup_is_a_constant_in_words():
    """A NOT_WINDOW_WORDS name is a module constant the check would take for a window's words: one that is no longer
    in words (or no longer a constant) is taken off."""
    kept = dict(tool.NOT_WINDOW_WORDS)
    try:
        tool.NOT_WINDOW_WORDS.clear()
        for file_name, names in kept.items():
            found = {constant for _line, _what, constant in
                     tool.found_in((ROOT / "src" / file_name).read_text(encoding="utf-8-sig"), file_name)}
            assert not set(names) - found, (file_name, sorted(set(names) - found))
    finally:
        tool.NOT_WINDOW_WORDS.update(kept)


def test_the_bypass_check_catches_each_kind_of_sink():
    source = '''
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk
from vf2_window_text import T, W
NOTE = "A sentence in a constant."
GOOD = W("x.good", "Fine.")
def f(window, status_var, n):
    window.title("Raw title")
    ttk.Label(window, text="Raw label")
    ttk.Label(window, text=f"{n} raw items")
    messagebox.showinfo("Raw", "Raw message", parent=window)
    simpledialog.askstring("Raw ask", prompt="Raw prompt", parent=window)
    status_var.set("Raw status")
    choice = tk.StringVar(value="Raw choice")
    ttk.Label(window, text=T("x.ok", "Translated"))
    ttk.Label(window, text=T(GOOD))
    ttk.Label(window, text=f"{n}")
    ttk.Label(window, text="...")
'''
    found = "\n".join(tool.bypasses_in(source, "example.py"))
    for words in ("A sentence in a constant.", "Raw title", "Raw label", " raw items", "'Raw'", "Raw message",
                  "Raw ask", "Raw prompt", "Raw status", "Raw choice"):
        assert words in found, words
    for words in ("Translated", "Fine.", "'...'"):
        assert words not in found, words


def test_the_bypass_check_catches_each_helper_that_takes_a_windows_words():
    calls = []
    for name, (places, keywords) in tool.HELPER_SINKS.items():
        for place in places:
            args = ["None"] * place + [f'"Raw {name} {place}"']
            calls.append(f"    self.{name}({', '.join(args)})")
            calls.append(f"    self.{name}({', '.join(['None'] * place + [repr_t(name, place)])})")
        for keyword in keywords:
            calls.append(f'    self.{name}({keyword}="Raw {name} {keyword}")')
    source = "from vf2_window_text import T\ndef f(self):\n" + "\n".join(calls) + "\n"
    found = "\n".join(tool.bypasses_in(source, "example.py"))
    for name, (places, keywords) in tool.HELPER_SINKS.items():
        for place in places:
            assert f"Raw {name} {place}" in found, (name, place)
        for keyword in keywords:
            assert f"Raw {name} {keyword}" in found, (name, keyword)
    assert "Translated" not in found


def repr_t(name: str, place: int) -> str:
    return f'T("x.{name.strip("_").lower()}_{place}", "Translated")'


def test_every_helper_that_takes_a_windows_words_is_there_with_that_parameter():
    """HELPER_SINKS names the patcher's own helpers as they are: each is defined in a window module, and each place
    and keyword it lists is a parameter of words (text, title, message, lines or question)."""
    defined: dict[str, list] = {}
    for file_name in wt.WINDOW_MODULES:
        tree = ast.parse((ROOT / "src" / file_name).read_text(encoding="utf-8-sig"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                init = next((f for f in node.body if isinstance(f, ast.FunctionDef) and f.name == "__init__"), None)
                if init is not None:
                    defined.setdefault(node.name, []).append(init)
            elif isinstance(node, ast.FunctionDef):
                defined.setdefault(node.name, []).append(node)
    for name, (places, keywords) in tool.HELPER_SINKS.items():
        assert name in defined, f"{name} is not defined in any window module: take it off HELPER_SINKS"
        for function in defined[name]:
            params = [a.arg for a in function.args.posonlyargs + function.args.args]
            if params[:1] == ["self"]:
                params = params[1:]
            for place in places:
                assert place < len(params) and params[place] in TEXT_PARAMETERS, (name, place, params)
            assert set(keywords) <= set(params) & TEXT_PARAMETERS, (name, keywords, params)


# --------------------------------------------------------------------------- what W, T and E are in a module
def test_the_tool_refuses_a_module_where_t_is_both_the_lookup_and_another_thing():
    """Game Font Text, Unicode Font and Picture Studio call vf2_game_text "T": a window line there is wt.T(...)."""
    with pytest.raises(tool.WindowTextError, match="both vf2_window_text.T and vf2_game_text"):
        tool.calls_in("import vf2_game_text as T\nfrom vf2_window_text import T\n", "example.py")
    with pytest.raises(tool.WindowTextError, match="both vf2_window_text.T and its own T"):
        tool.calls_in("from vf2_window_text import T\nT = str\n", "example.py")
    with pytest.raises(tool.WindowTextError, match="T is the module vf2_game_text here"):
        tool.calls_in('import vf2_game_text as T\nlabel = T("x.a", "Words")\n', "example.py")
    with pytest.raises(tool.WindowTextError, match="T is the module vf2_game_text here"):
        tool.bypasses_in('def f():\n    import vf2_game_text as T\n    return T("x.a", "Words")\n', "example.py")
    source = 'import vf2_game_text as T\nimport vf2_window_text as wt\nlabel = wt.T("x.a", "Words")\nT.fit("s")\n'
    assert [(n, e) for n, e, _w in tool.calls_in(source, "example.py")] == [("x.a", "Words")]


def test_the_modules_that_call_the_game_text_t_are_not_refused():
    for file_name in ("vf2_text_tool.py", "vf2_unicode_font.py", "vf2_picture_maker.py"):
        source = (ROOT / "src" / file_name).read_text(encoding="utf-8-sig")
        assert "import vf2_game_text as T" in source, file_name
        assert "T" not in tool.stand_ins(ast.parse(source), file_name), file_name
        tool.calls_in(source, file_name)


def test_a_stand_ins_words_are_no_lines_and_are_caught_when_shown():
    """vf2_reconcile's English stand-in (`T = E = en`, its words written for a lookup to come) and a module importing
    it: their calls are no lines of the template yet, and what they hand a window is caught."""
    source = '''
from vf2_reconcile import T
def f(window):
    ttk.Label(window, text=T("x.a", "Raw stand-in words"))
    return [lambda tr: tr("x.b", "More words")]
'''
    assert tool.stand_ins(ast.parse(source), "example.py") == {"T", "tr"}
    assert tool.calls_in(source, "example.py") == []
    assert "Raw stand-in words" in "\n".join(tool.bypasses_in(source, "example.py"))
    real = (ROOT / "src" / "vf2_reconcile.py").read_text(encoding="utf-8-sig")
    assert tool.calls_in(real, "vf2_reconcile.py") == [] and {"T", "E"} <= tool.stand_ins(ast.parse(real), "x")


def test_the_tool_refuses_an_f_string_and_a_name_used_with_two_englishes():
    with pytest.raises(tool.WindowTextError, match="f-string"):
        tool.calls_in('T("x.a", f"{n} items", n=n)', "example.py")
    with pytest.raises(tool.WindowTextError, match="written out"):
        tool.calls_in('T(name, "Words")', "example.py")
    with pytest.raises(tool.WindowTextError, match="two different Englishes"):
        tool.rows_of(tool.calls_in('T("x.a", "Words")\nT("x.a", "Other words")\n', "example.py"))


def test_the_tool_check_mode_passes():
    result = subprocess.run([sys.executable, str(ROOT / "runtime" / "tools" / "vf2_window_strings.py"), "--check"],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_the_bundle_ships_the_lookup_and_its_lines():
    sys.path.insert(0, str(ROOT / "work"))
    try:
        import export_offline_patch_bundle as bundle
        import verify_offline_bundle_zip as verify
    finally:
        sys.path.remove(str(ROOT / "work"))
    for name in ("vf2_window_text.py", "vf2_window_strings.json"):
        assert name in bundle.GUI_TOOL_FILES and name in verify.REQUIRED_RUNNERS, name
        assert (ROOT / "work" / name).is_file(), name
    assert json.loads((ROOT / "work" / "vf2_window_strings.json").read_text(encoding="utf-8"))["strings"]


def test_the_upscaling_tabs_style_words_are_still_the_picture_kits():
    """The styles' names and lines and the Strength label are the picture kit's (src/picture_kit, byte for byte), shown
    through window lines of the same English: a kit update that rewords one shows here, not as a stale line."""
    import offline_vf2_patcher_gui as gui
    from picture_kit import styles as picture_styles
    assert set(gui.UPSCALING_STYLE_WORDS) == {value for value, _label, _about in gui.PICTURE_STYLES}
    for value, label, about in picture_styles.STYLES:
        if value in gui.UPSCALING_STYLE_WORDS:
            assert tuple(map(str, gui.UPSCALING_STYLE_WORDS[value])) == (label, about), value
    assert str(gui.UPSCALING_STRENGTH_LABEL) == picture_styles.STRENGTH_LABEL


def test_the_patch_windows_words_are_still_the_words_they_stand_for():
    """Words the Patches tab and its Settings... windows show as window lines whose English is another module's (the
    patcher's Experimental warning, the skin tones' choices and the Difficulty presets): the same English, so the
    window shows what it always showed when no translation is chosen."""
    import offline_vf2_patcher as patcher
    import offline_vf2_patcher_gui as gui
    import vf2_difficulty_sliders as sliders
    import vf2_skin_tones as tones
    assert str(gui.EXPERIMENTAL_WARNING) == patcher.EXPERIMENTAL_WARNING
    assert tuple(map(str, gui.SKIN_TONE_TWINS_SLIDER_LABELS)) == tones.TWINS_NAMES
    assert tuple(map(str, gui.SKIN_TONE_PREFERENCE_WORDS)) == tones.PREFERENCE_CHOICES
    assert len(gui.SKIN_TONE_PREFERENCE_WORDS) == len(tones.PREFERENCE_VALUES)
    assert {name: str(words) for name, words in sliders.PRESET_WORDS.items()} == {n: n for n in sliders.PRESET_NAMES}
    assert gui.PATCH_SETTINGS_BUTTON is sliders.SETTINGS_BUTTON


def test_a_translated_skin_tone_choice_is_read_back_by_its_place(tmp_path, monkeypatch):
    """The Preferred skin tone box shows its choices in the chosen translation and gives back the tone by the
    choice's place, never by its words."""
    tk = pytest.importorskip("tkinter")
    import offline_vf2_patcher_gui as gui
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "s.json")
    words = {wt.key_of(w.name, str(w)): f"[{w}]" for w in gui.SKIN_TONE_PREFERENCE_WORDS}
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display available for Tk")
    root.withdraw()
    wt.use(words, "xx")
    try:
        app = gui.VF2PatcherGUI(root)
        window = app.open_skin_tone_settings()
        box = window._vf2_box
        assert list(box.cget("values"))[4] == "[S3 Light golden]"
        box.set("[S3 Light golden]")
        box.event_generate("<<ComboboxSelected>>")
        assert app.skin_tone_preference == gui.vf2_skin_tones.PREFERENCE_VALUES[4]
        assert box.get() == "[S3 Light golden]"
        window._vf2_close()
    finally:
        wt.use({})
        root.destroy()
