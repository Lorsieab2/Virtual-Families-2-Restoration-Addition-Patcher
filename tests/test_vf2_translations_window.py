"""The Translations window and its helpers (src/vf2_translations_window.py, src/vf2_translations.py): the
language list (native names) and the choice written into the modded copies (applies at the next game start, no
re-patching), adding (button and drag and drop share one handler), export, the editor's autosave, progress,
filters, protected placeholders, person choices and "English changed" marks, and Share on GitHub.  Ported from the
Fish and Plant Tycoon Fix Patcher's tests/test_translations_window.py."""
from __future__ import annotations

import json
import sys
import os
from pathlib import Path
import tempfile
import tkinter as tk
from unittest import mock
import urllib.parse

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import vf2_translation_format as tfmt
import vf2_translations as tr
import vf2_translations_window as tw

FOLDER = "Virtual Families 2 Patcher Files"
ENTRIES = [tfmt.Entry(tfmt.make_key("strings", "1050", "Done"), "Done"),
           tfmt.Entry(tfmt.make_key("strings", "4", "Continue"), "Continue"),
           tfmt.Entry(tfmt.make_key("strings", "940", "{name} is sick. {He/She} needs a doctor."),
                      "{name} is sick. {He/She} needs a doctor.")]


def write_translation(folder: Path, language: str, translator: str = "", translations=("Terminé", "", "")) -> Path:
    f = tfmt.new_file("vf2", ENTRIES, language, "fr", translator)
    for row, text in zip(f.rows, translations):
        row.translation = text
    path = folder / tr.installed_name("vf2", language)
    path.write_bytes(tfmt.to_bytes(f))
    return path


def modded_copy(tmp: Path) -> Path:
    copy = tmp / "Virtual Families 2 - Modded"
    (copy / FOLDER).mkdir(parents=True)
    (copy / FOLDER / "vf2tr_b200.dll").write_bytes(b"MZ")
    return copy


# ---------------------------------------------------------------------------------------------- texts


def test_texts():
    assert tr.SHARE_INVITE == ("If you want to share your translation, consider going to the Patcher's GitHub page "
                               "and adding it!")
    assert tfmt.EMAIL_MESSAGE in tr.CREDIT_HINT
    text = " ".join(tw.HELP[1])
    assert "GitHub account" in text and "https://github.com/signup" in text and tfmt.EMAIL_MESSAGE in text
    assert "{il/elle}" in text


def test_languages_show_their_own_names():
    names = dict(tr.LANGUAGES)
    for native in ("Français", "Deutsch", "Español", "Русский", "日本語", "Türkçe", "Polski"):
        assert native in names
    assert "French" not in names and "German" not in names


def test_upload_url():
    url = tr.upload_url()
    assert url == "https://github.com/Lorsieab2/Virtual-Families-2-Restoration-Addition-Patcher/upload/main/translations"
    assert "@" not in urllib.parse.unquote(url) and "?" not in url         # nothing personal goes in the address


def test_the_tools_tab_has_the_window():
    source = (ROOT / "src" / "vf2_tools_gui.py").read_text(encoding="utf-8")
    assert '"Translations...", self.translations' in source and "def translations(self)" in source
    assert "vf2_translations_window.open_window(self, self._known_game_folders(), hold=self._hold)" in source
    how = json.loads((ROOT / "src" / "vf2_how_to_use.json").read_text(encoding="utf-8"))
    assert "translations_tool" in how["controls"]
    assert (ROOT / "work" / "vf2_tools_gui.py").read_text(encoding="utf-8") == source


def test_a_finished_patch_writes_the_choice_into_the_new_copy():
    for tree in ("src", "work"):
        gui = (ROOT / tree / "offline_vf2_patcher_gui.py").read_text(encoding="utf-8")
        assert "self._apply_translation_choice()" in gui
        assert gui.index("self._save_current_paths()") < gui.index("self._apply_translation_choice()")
    tools = (ROOT / "src" / "vf2_tools_gui.py").read_text(encoding="utf-8")
    assert 'vf2_translations.write_choice_into(Path(folder), "vf2")' in tools


def test_the_setting_is_on_by_default_and_the_window_is_shipped():
    sys.path.insert(0, str(ROOT / "work"))
    import export_offline_patch_bundle as X
    rows = {r["id"]: r for r in X.SETTINGS}
    assert rows["translations"]["default"] is True
    for name in ("vf2_translation_format.py", "vf2_translation_strings.py", "vf2_translation_limits.json",
                 "vf2_patch_strings.json", "vf2_translations.py", "vf2_translations_github.py",
                 "vf2_translations_window.py"):
        assert name in X.GUI_TOOL_FILES
        assert (ROOT / "src" / name).read_bytes().replace(b"\r\n", b"\n") == (ROOT / "work" / name).read_bytes().replace(b"\r\n", b"\n")
    assert tr.DLL_NAME == "vf2tr_b200.dll" and tr.DLL_FOLDERS["vf2"] == FOLDER


# ---------------------------------------------------------------------------------------------- the choice


def test_installed_and_labels(tmp_path):
    folder = tmp_path / "translations"
    folder.mkdir()
    write_translation(folder, "Français", "Ann")
    (folder / "vf2").mkdir()
    write_translation(folder / "vf2", "Deutsch", "Bob")
    items = tr.installed("vf2", folder)
    assert [i.label for i in items] == ["Deutsch (by Bob)", "Français (by Ann)"]
    assert items[0].shipped and not items[1].shipped


def test_choosing_writes_every_copy_and_english_removes_it(tmp_path):
    folder = tmp_path / "translations"
    folder.mkdir()
    copy = modded_copy(tmp_path)
    choices = tmp_path / "choice.json"
    path = write_translation(folder, "Français")
    written = tr.apply_choice("vf2", path, [str(tmp_path / "Virtual Families")], choices, folder)
    assert written == [copy.resolve()]
    ini = (copy / FOLDER / "Translation.ini").read_bytes().decode("utf-8-sig")
    assert "language=Français" in ini and f"file={path.resolve()}" in ini
    assert (copy / FOLDER / "Translation.txt").read_bytes() == path.read_bytes()
    assert tr.load_choices(choices)["vf2"] == path.name
    tr.apply_choice("vf2", None, [str(copy)], choices, folder)
    assert not (copy / FOLDER / "Translation.ini").exists()
    assert tr.load_choices(choices)["vf2"] == ""


def test_a_copy_without_the_dll_is_left_alone(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    folder = tmp_path / "translations"
    folder.mkdir()
    path = write_translation(folder, "Français")
    assert not tr.write_choice(plain, "vf2", path, "Français")
    assert list(plain.iterdir()) == []


def test_install_refuses_email_and_other_games(tmp_path):
    folder = tmp_path / "translations"
    bad = write_translation(tmp_path, "Français", translations=("Terminé : écrivez à a@b.com", "", ""))
    with pytest.raises(tr.TranslationProblem) as caught:
        tr.install_file(bad, "vf2", ENTRIES, folder)
    assert tfmt.EMAIL_MESSAGE in str(caught.value) and "a@b.com" not in str(caught.value)
    other = tmp_path / "other.txt"
    other.write_bytes(bad.read_bytes().replace(b"@game\tVirtual Families", b"@game\tFish Tycoon"))
    with pytest.raises(tr.TranslationProblem):
        tr.install_file(other, "vf2", ENTRIES, folder)
    good = write_translation(tmp_path, "Polski")
    target, report = tr.install_file(good, "vf2", ENTRIES, folder)
    assert target == folder / "Virtual Families 2 - Polski.txt"
    assert report.coverage == pytest.approx(100 / 3)


def test_a_new_patch_gets_the_chosen_language(tmp_path):
    copy = modded_copy(tmp_path)
    folder = tmp_path / "translations"
    folder.mkdir()
    path = write_translation(folder, "Italiano")
    with mock.patch.object(tr, "TRANSLATIONS_DIR", folder), mock.patch.object(tr, "CHOICE_PATH", tmp_path / "c.json"):
        tr.save_choices({"vf2": path.name})
        assert tr.write_choice_into(copy, "vf2")
    assert "language=Italiano" in (copy / FOLDER / "Translation.ini").read_text(encoding="utf-8-sig")


# ---------------------------------------------------------------------------------------------- the window


@pytest.fixture(scope="module")
def root():
    try:
        r = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no Tk: {exc}")
    r.withdraw()
    yield r
    r.destroy()


@pytest.fixture
def window(root, tmp_path):
    folder = tmp_path / "translations"
    folder.mkdir()
    copy = modded_copy(tmp_path)
    path = write_translation(folder, "Français", "Ann")
    w = tw.TranslationsWindow(root, "vf2", {"vf2": [str(copy)]}, folder=folder, choices_path=tmp_path / "choice.json")
    w.entries_cache["vf2"] = ENTRIES
    w.test = {"folder": folder, "copy": copy, "path": path, "tmp": tmp_path}
    yield w
    if w.window.winfo_exists():
        w.close()


def test_dropdown_and_choice(window):
    values = list(window.language_box.cget("values"))
    assert values == ["English (original)", "Français (by Ann)"]
    window.language_var.set(values[1])
    assert window.choose() == [window.test["copy"].resolve()]
    assert "next start" in window.choice_status.get() and "No patching needed" in window.choice_status.get()


def test_the_row_picked_is_the_one_used_when_two_look_the_same(window):
    second = window.test["folder"] / "Virtual Families 2 - Français 2.txt"
    second.write_bytes(window.test["path"].read_bytes())
    window.refresh()
    values = list(window.language_box.cget("values"))
    assert values[1] == values[2]
    path = window.items[1].path
    window.language_box.current(2)
    window.choose()
    assert tr.chosen_path("vf2", tr.load_choices(window.choices_path), window.folder).resolve() == path.resolve()
    window.refresh()
    assert window.language_box.current() == 2


def test_a_second_edit_shows_the_open_editor(window):
    path = window.test["path"]
    first = window.open_editor(path)
    assert window.open_editor(path) is first and window.editors == [first]
    # both edits are in the file: no second copy of it can save over the first's
    first.file.rows[1].translation = "Continuer"
    first.dirty = True
    first.save()
    first.close()
    again = window.open_editor(path)                          # closed: a new one, from the file as saved
    assert again is not first and window.editors == [again]
    assert again.file.rows[1].translation == "Continuer"


def test_the_patcher_hears_when_the_chosen_words_may_change(window):
    heard = []
    window.on_words = lambda: heard.append(tr.chosen_path("vf2", tr.load_choices(window.choices_path), window.folder))
    window.language_box.current(1)
    window.choose()
    assert heard and heard[-1].resolve() == window.test["path"].resolve()
    count = len(heard)
    window._saved(window.test["path"])
    assert len(heard) > count
    window.language_box.current(0)
    window.choose()
    assert heard[-1] is None


def test_drop_and_button_share_one_handler(window):
    if window.drop.active:
        assert window.drop.handler == window.add_files
    other = write_translation(window.test["tmp"], "Deutsch")
    with mock.patch.object(tw.messagebox, "showinfo") as info:
        added = window.add_files([other])
    assert added == [window.test["folder"] / "Virtual Families 2 - Deutsch.txt"]
    assert "Coverage" in info.call_args[0][1]
    assert len(window.items) == 2


def test_export(window):
    window.listbox.selection_set(1)                                        # row 0 is English (original)
    target = window.test["tmp"] / "exported.txt"
    with mock.patch.object(tw.filedialog, "asksaveasfilename", return_value=str(target)):
        assert window.export() == [target]
    assert target.read_bytes() == window.test["path"].read_bytes()


def test_share_no_does_nothing(window):
    window.listbox.selection_set(1)
    with mock.patch.object(tw.messagebox, "askyesno", return_value=False) as ask, \
            mock.patch.object(tw.webbrowser, "open") as browser, \
            mock.patch.object(tw.TranslationsWindow, "_show_in_folder") as shown, \
            mock.patch.object(tw, "CreditDialog") as credit:
        assert window.share() is None
    assert ask.call_args[0][1] == tr.SHARE_CONFIRMATION
    assert ask.call_args[1]["default"] == "no"
    browser.assert_not_called()
    shown.assert_not_called()
    credit.assert_not_called()
    assert not (window.test["folder"] / "Shared").exists()


def test_share_yes_credit_typed_then_export_and_github(window):
    window.listbox.selection_set(1)
    seen = {}

    def answer(dialog):
        seen["initial"] = dialog.var.get()
        dialog.var.set("me@example.com")
        dialog.ok()
        seen["email_refused"] = dialog.error.get()
        dialog.var.set("")
        dialog.ok()
        seen["empty_refused"] = dialog.error.get()
        dialog.var.set("Ann Lee")
        dialog.ok()
    tw.CreditDialog.test_answer = answer
    try:
        with mock.patch.dict(os.environ, {"USERNAME": "WindowsUser", "GIT_AUTHOR_NAME": "Git Name"}), \
                mock.patch.object(tw.messagebox, "askyesno", return_value=True), \
                mock.patch.object(tw.messagebox, "showinfo"), \
                mock.patch.object(tw.webbrowser, "open") as browser, \
                mock.patch.object(tw.TranslationsWindow, "_show_in_folder") as shown:
            url = window.share()
    finally:
        tw.CreditDialog.test_answer = None
    assert seen["initial"] == ""                                           # never filled in
    assert tfmt.EMAIL_MESSAGE in seen["email_refused"]
    assert "required" in seen["empty_refused"]
    browser.assert_called_once_with(url)
    assert url == tr.upload_url()
    exported = shown.call_args[0][0]
    assert exported.name == "fr-ann-lee.tsv"                               # <code>-<credit>.tsv: never over anyone's file
    assert tfmt.parse_bytes(exported.read_bytes(), "vf2").translator == "Ann Lee"
    assert b"@example" not in exported.read_bytes() and b"WindowsUser" not in exported.read_bytes()


def test_editor_autosave_progress_filter_and_person_choice(window):
    editor = window.open_editor(window.test["path"])
    assert editor.progress.get() == "1 of 3 lines translated (33%)"
    editor.untranslated_only.set(True)
    editor.fill()
    assert [r.english for r in editor.visible.values()] == ["Continue", "{name} is sick. {He/She} needs a doctor."]
    iid = next(i for i, r in editor.visible.items() if r.english.startswith("{name}"))
    editor.tree.selection_set(iid)
    editor.show_row()
    buttons = [b.cget("text") for b in editor.insert_row.winfo_children()]
    assert "Insert {name}" in buttons and "Insert {il/elle}" in buttons
    editor.translation_text.insert("1.0", "{nom} est malade.")
    editor.changed()
    assert "will show English" in editor.message.get()                     # {name} must stay
    editor.translation_text.delete("1.0", "end")
    editor.translation_text.insert("1.0", "{name} est {name: m=malade | f=malade}. {Il/Elle} doit voir un médecin.")
    editor.changed()
    assert editor.message.get() == "OK"
    assert editor.translation_text.tag_ranges("placeholder")               # placeholders shown in colour
    editor.save()
    parsed = tfmt.parse_bytes(window.test["path"].read_bytes(), "vf2")
    assert len(parsed.translations()) == 2
    assert editor.progress.get() == "2 of 3 lines translated (67%)"
    editor.close()


def test_editor_warns_with_the_real_width_and_wraps_to_fit(window):
    """A line wider than the game's 1,024-pixel screen in a game font: the editor says how wide (vf2_screen_edge,
    measured with the game's own letters); Wrap to fit breaks it at the game's line breaks, the placeholder whole."""
    import vf2_screen_edge as E
    editor = window.open_editor(window.test["path"])
    iid = next(i for i, r in editor.visible.items() if r.english.startswith("{name}"))
    editor.tree.selection_set(iid)
    editor.show_row()
    long = "{name} est malade. " + "Il faut appeler le médecin du village tout de suite " * 4
    editor.translation_text.insert("1.0", long)
    editor.changed()
    message = editor.message.get()
    assert "pixels wide in Segoe" in message and "1024-pixel screen" in message and "Wrap to fit" in message
    editor.wrap_to_fit()
    wrapped = editor.translation_text.get("1.0", "end-1c")
    assert "\n" in wrapped and "{name}" in wrapped and not E.too_wide(editor.screen_fonts(), wrapped)
    assert "pixels wide" not in editor.message.get()
    editor.close()


def test_editor_marks_new_and_changed_lines_after_an_update(window):
    changed = tfmt.Entry(tfmt.make_key("strings", "1050", "Done!"), "Done!")
    newer = [changed] + ENTRIES[1:] + [tfmt.Entry(tfmt.make_key("strings", "2", "Status: "), "Status: ")]
    window.entries_cache["vf2"] = newer
    editor = window.open_editor(window.test["path"])
    assert "1 new line" in editor.update_note and "1 with changed English" in editor.update_note
    statuses = {r.english: editor.status(r) for r in editor.file.rows}
    assert statuses["Done"] == "changed" and statuses["Done!"] == "new"   # the old translation kept beside it
    old = next(r for r in editor.file.rows if r.english == "Done")
    assert old.translation == "Terminé"
    assert editor.STATUS["changed"] == "English changed"
    editor.close()


# ---------------------------------------------------------------------------------------------- several at once


def more_translations(window):
    """Rows: 0 English (original), 1 Français (by Zed) (came with the patcher), 2 Deutsch (by Bob), 3 Français (by Ann)."""
    folder = window.test["folder"]
    (folder / "vf2").mkdir()
    shipped = write_translation(folder / "vf2", "Français", "Zed")
    deutsch = write_translation(folder, "Deutsch", "Bob")
    window.refresh()
    window.window.update()
    assert [i.label for i in window.items] == ["Français (by Zed)", "Deutsch (by Bob)", "Français (by Ann)"]
    return shipped, deutsch, window.test["path"]


def click(listbox, row, modifier=""):
    """A synthetic Tk click on a row (Tk's own Listbox bindings do the selecting; the real mouse never moves)."""
    listbox.update()
    x, y, width, height = listbox.bbox(row)
    for event in (f"<{modifier}Button-1>", f"<{modifier}ButtonRelease-1>"):
        listbox.event_generate(event, x=x + width // 2, y=y + height // 2)
    listbox.update()


def button(window, text):
    def walk(widget):
        yield widget
        for child in widget.winfo_children():
            yield from walk(child)
    return next(w for w in walk(window.window) if w.winfo_class() == "TButton" and w.cget("text") == text)


def test_the_list_is_multi_select_click_ctrl_and_shift(window):
    more_translations(window)
    box = window.listbox
    assert box.cget("selectmode") == "extended" and not int(box.cget("exportselection"))
    assert box.get(0).startswith("English (original)")
    click(box, 1)
    assert box.curselection() == (1,)
    click(box, 3, "Shift-")                                                # a range
    assert box.curselection() == (1, 2, 3)
    click(box, 2, "Control-")                                              # Ctrl+click takes one out...
    assert box.curselection() == (1, 3)
    click(box, 0, "Control-")                                              # ...and puts one in
    assert box.curselection() == (0, 1, 3)
    assert [i.label for i in window.selected_items()] == ["Français (by Zed)", "Français (by Ann)"]
    assert window.english_selected()
    assert window.selected() is None                                       # Edit and Check want one
    click(box, 2)                                                          # a plain click selects only that one
    assert box.curselection() == (2,)
    assert window.selected().label == "Deutsch (by Bob)"
    assert window.language_var.get() == "English (original)"               # selecting never chooses the language


def test_select_all_button_and_ctrl_a(window):
    more_translations(window)
    box = window.listbox
    button(window, "Select All").invoke()
    assert box.curselection() == (0, 1, 2, 3)
    box.selection_clear(0, "end")
    for sequence in ("<Control-a>", "<Control-A>"):
        assert box.bind(sequence) and window.window.bind(sequence)
    box.focus_force()
    box.update()
    box.event_generate("<Control-a>")
    box.update()
    if box.curselection() != (0, 1, 2, 3):                                 # no keyboard focus on this desktop
        assert window._select_all_key() == "break"
    assert box.curselection() == (0, 1, 2, 3)
    assert window.language_var.get() == "English (original)"


def test_delete_prompt_lists_the_files_and_no_does_nothing(window):
    shipped, deutsch, francais = more_translations(window)
    window.select_all()
    with mock.patch.object(tw.messagebox, "askyesno", return_value=False) as ask, \
            mock.patch.object(tr, "recycle") as recycle:
        assert window.delete() == []
    recycle.assert_not_called()
    assert shipped.exists() and deutsch.exists() and francais.exists()
    assert ask.call_count == 1
    assert ask.call_args[1]["default"] == "no"
    text = ask.call_args[0][1]
    assert text.startswith("Delete these 3 translations?") and "Windows Recycle Bin" in text
    for name in ("Français (by Zed)", "Deutsch (by Bob)", "Français (by Ann)", deutsch.name, francais.name):
        assert name in text
    assert "comes back with the next patcher update" in text               # one came with the patcher
    assert "English (original) is part of the game and cannot be deleted: it is skipped." in text
    assert "language in the game now" not in text                          # English is the language
    assert len(window.items) == 3 and window.listbox.curselection() == (0, 1, 2, 3)


def test_delete_without_shipped_or_english_says_neither(window):
    _shipped, deutsch, _francais = more_translations(window)
    window.listbox.selection_set(2)
    with mock.patch.object(tw.messagebox, "askyesno", return_value=False) as ask:
        window.delete()
    text = ask.call_args[0][1]
    assert text.startswith("Delete this translation?") and deutsch.name in text
    assert "patcher update" not in text and "cannot be deleted" not in text


def test_delete_english_only_asks_nothing(window):
    window.listbox.selection_set(0)
    with mock.patch.object(tw.messagebox, "askyesno") as ask, mock.patch.object(tw.messagebox, "showinfo") as info, \
            mock.patch.object(tr, "recycle") as recycle:
        assert window.delete() == []
    ask.assert_not_called()
    recycle.assert_not_called()
    assert "cannot be deleted" in info.call_args[0][1]


def recycled(paths):
    for path in paths:
        Path(path).unlink()                    # stands in for the Recycle Bin


def test_delete_yes_recycles_exactly_the_selected_files_and_skips_english(window):
    shipped, deutsch, francais = more_translations(window)
    window.listbox.selection_set(0)
    window.listbox.selection_set(1)
    window.listbox.selection_set(2)
    with mock.patch.object(tw.messagebox, "askyesno", return_value=True), \
            mock.patch.object(tr, "recycle", side_effect=recycled) as recycle:
        assert window.delete() == [shipped, deutsch]
    recycle.assert_called_once_with([shipped, deutsch])                    # English (original) is not a file
    assert not shipped.exists() and not deutsch.exists() and francais.exists()
    assert [i.label for i in window.items] == ["Français (by Ann)"]
    assert window.listbox.get(0).startswith("English (original)") and window.listbox.size() == 2


def test_deleting_the_language_in_the_game_goes_back_to_english(window):
    _shipped, _deutsch, francais = more_translations(window)
    window.language_var.set("Français (by Ann)")
    copy = window.test["copy"]
    assert window.choose() == [copy.resolve()]
    assert (copy / FOLDER / "Translation.ini").exists()
    editor = window.open_editor(francais)
    window.listbox.selection_set(3)
    with mock.patch.object(tw.messagebox, "askyesno", return_value=True) as ask, \
            mock.patch.object(tr, "recycle", side_effect=recycled):
        assert window.delete() == [francais]
    assert "Français (by Ann) is the language in the game now: the game goes back to English (original) from its " \
           "next start." in ask.call_args[0][1]
    assert window.language_var.get() == "English (original)"
    assert tr.load_choices(window.choices_path)["vf2"] == ""               # as choosing English does
    assert not (copy / FOLDER / "Translation.ini").exists() and not (copy / FOLDER / "Translation.txt").exists()
    assert "English" in window.choice_status.get() and "next start" in window.choice_status.get()
    assert editor not in window.editors and not editor.window.winfo_exists()
    window.close()
    assert not francais.exists()                                           # the closed editor did not save it back


def test_recycle_bin_failure_deletes_nothing(window):
    shipped, deutsch, francais = more_translations(window)
    window.language_var.set("Français (by Ann)")
    window.choose()
    window.select_all()
    with mock.patch.object(tw.messagebox, "askyesno", return_value=True), \
            mock.patch.object(tw.messagebox, "showerror") as error, \
            mock.patch.object(tr, "recycle", side_effect=OSError("The Recycle Bin is not available.")):
        assert window.delete() == []
    assert "Nothing was deleted" in error.call_args[0][1] and "Recycle Bin is not available" in error.call_args[0][1]
    assert shipped.exists() and deutsch.exists() and francais.exists()
    assert len(window.items) == 3
    assert window.language_var.get() == "Français (by Ann)"
    assert tr.load_choices(window.choices_path)["vf2"] == francais.name
    assert (window.test["copy"] / FOLDER / "Translation.ini").exists()


def test_export_several_one_file_each(window):
    shipped, deutsch, francais = more_translations(window)
    window.select_all()                                                    # English (original) is not exported
    out = window.test["tmp"] / "out"
    out.mkdir()
    with mock.patch.object(tw.filedialog, "askdirectory", return_value=str(out)) as folder, \
            mock.patch.object(tw.filedialog, "asksaveasfilename") as save_as, \
            mock.patch.object(tw.messagebox, "showinfo") as info:
        written = window.export()
    folder.assert_called_once()
    save_as.assert_not_called()
    assert written == [out / shipped.name, out / deutsch.name, out / "Virtual Families 2 - Français (2).txt"]
    assert [p.read_bytes() for p in written] == [shipped.read_bytes(), deutsch.read_bytes(), francais.read_bytes()]
    assert sorted(p.name for p in out.iterdir()) == sorted(p.name for p in written)
    assert "Exported 3 translation(s)" in info.call_args[0][1]
    assert shipped.exists() and deutsch.exists() and francais.exists()     # exporting copies


def test_export_several_asks_before_replacing(window):
    _shipped, deutsch, francais = more_translations(window)
    window.listbox.selection_set(2, 3)
    out = window.test["tmp"] / "out"
    out.mkdir()
    (out / deutsch.name).write_bytes(b"mine")
    with mock.patch.object(tw.filedialog, "askdirectory", return_value=str(out)), \
            mock.patch.object(tw.messagebox, "askyesno", return_value=False) as ask, \
            mock.patch.object(tw.messagebox, "showinfo"):
        assert window.export() == [out / francais.name]
    assert ask.call_args[1]["default"] == "no" and deutsch.name in ask.call_args[0][1]
    assert (out / deutsch.name).read_bytes() == b"mine"


def test_the_help_explains_selecting_deleting_and_exporting():
    text = " ".join(tw.HELP[1])
    for words in ("Ctrl+click", "Shift+click", "Ctrl+A", "Select All", "Export...", "Delete...", "Recycle Bin",
                  "No does nothing", "comes back with the next patcher update", "back in English"):
        assert words in text, words


# ---------------------------------------------------------------------------------------------- the Recycle Bin


def test_recycle_uses_shfileoperation_with_allow_undo(tmp_path):
    import ctypes
    files = [tmp_path / "a b.txt", tmp_path / "Français.txt"]
    for f in files:
        f.write_bytes(b"x")
    seen = {}

    def operation(pointer):
        op = pointer._obj
        seen["func"], seen["flags"] = op.wFunc, op.fFlags
        size = sum(len(str(f.resolve())) + 1 for f in files) + 1
        seen["from"] = ctypes.wstring_at(op.pFrom, size)
        seen["to"] = op.pTo
        for f in files:
            f.unlink()
        return 0
    tr.recycle(files, operation)
    assert seen["func"] == tr.FO_DELETE == 3
    assert seen["flags"] & tr.FOF_ALLOWUNDO and seen["flags"] & tr.FOF_NOCONFIRMATION
    assert seen["from"] == "\0".join(str(f.resolve()) for f in files) + "\0\0"    # full paths, double-null ended
    assert not seen["to"]
    source = tr.recycle.__code__.co_names
    assert "unlink" not in source and "remove" not in source and "rmtree" not in source   # never a hard delete


@pytest.mark.parametrize("result, aborted, message", [(2, 0, "error 0x2"), (0, 1, "cancelled")])
def test_recycle_reports_a_failure(tmp_path, result, aborted, message):
    path = tmp_path / "t.txt"
    path.write_bytes(b"x")

    def operation(pointer):
        pointer._obj.fAnyOperationsAborted = aborted
        return result
    with pytest.raises(OSError, match=message):
        tr.recycle([path], operation)
    assert path.exists()


class _Drives:
    """A stand-in for SHQueryRecycleBinW: records every drive asked; ``result`` is its HRESULT."""

    def __init__(self, result=0):
        self.asked, self.result = [], result

    def __call__(self, root):
        self.asked.append(root)
        return self.result


@pytest.fixture
def fresh_drives():
    tr._recycle_bin_roots.clear()            # every test asks afresh
    yield
    tr._recycle_bin_roots.clear()


def _made(folder: Path, *names: str) -> list[Path]:
    out = []
    for name in names:
        (folder / name).write_bytes(b"x")
        out.append(folder / name)
    return out


def _bin(calls: list):
    """A stand-in SHFileOperationW: records the flags and takes the temp files away, as the Recycle Bin would."""
    def operation(pointer):
        import ctypes
        op = pointer._obj
        calls.append(op.fFlags)
        address, at = op.pFrom, 0
        while True:
            part = ctypes.wstring_at(address + at * ctypes.sizeof(ctypes.c_wchar))
            if not part:
                break
            Path(part).unlink()
            at += len(part) + 1
        return 0
    return operation


def test_many_files_one_drive_question_and_one_call(tmp_path, fresh_drives):
    """The Virtual Villagers patcher's PR #876: "is there a Recycle Bin?" once per drive, never once per file, and
    a fixed drive once per run; every path in one SHFileOperationW call."""
    calls, drives = [], _Drives()
    with mock.patch.object(tr, "_drive_is_fixed", return_value=True):
        tr.recycle(_made(tmp_path, *[f"f{n}.txt" for n in range(50)]), _bin(calls), drives)
        tr.recycle(_made(tmp_path, "g1.txt", "g2.txt"), _bin(calls), drives)
    assert len(drives.asked) == 1
    assert len(calls) == 2 and all(flags & tr.FOF_ALLOWUNDO for flags in calls)
    assert not any(tmp_path.iterdir())


def test_a_drive_that_is_not_fixed_is_asked_every_time(tmp_path, fresh_drives):
    calls, drives = [], _Drives()
    with mock.patch.object(tr, "_drive_is_fixed", return_value=False):
        tr.recycle(_made(tmp_path, "a.txt"), _bin(calls), drives)
        tr.recycle(_made(tmp_path, "b.txt"), _bin(calls), drives)
    assert len(drives.asked) == 2


def test_a_drive_with_no_recycle_bin_sends_nothing(tmp_path, fresh_drives):
    path = tmp_path / "a.txt"
    path.write_bytes(b"x")
    operation = mock.Mock(return_value=0)
    with pytest.raises(tr.RecycleBinUnavailable, match="no Recycle Bin"):
        tr.recycle([path], operation, _Drives(result=-2147024893))
    operation.assert_not_called()
    assert path.exists()


def test_the_drive_question_asked_early_is_not_asked_again(tmp_path, fresh_drives, monkeypatch):
    monkeypatch.setattr(tr.os, "name", "nt")
    calls, drives = [], _Drives()
    with mock.patch.object(tr, "_drive_is_fixed", return_value=True):
        tr.prepare_recycle_bin(tmp_path, drives).join(10)
        assert tr.prepare_recycle_bin(tmp_path, drives) is None          # answered: nothing more to ask
        tr.recycle(_made(tmp_path, "a.txt"), _bin(calls), drives)
    assert len(drives.asked) == 1 and len(calls) == 1
    tr._recycle_bin_roots.clear()
    refused = _Drives(result=-2147024893)
    path = _made(tmp_path, "b.txt")[0]
    operation = mock.Mock(return_value=0)
    with mock.patch.object(tr, "_drive_is_fixed", return_value=True):
        tr.prepare_recycle_bin(tmp_path, refused).join(10)                # no error escapes the early question
        with pytest.raises(tr.RecycleBinUnavailable):
            tr.recycle([path], operation, refused)
    operation.assert_not_called()
    assert path.exists()


def test_a_whole_folder_can_be_recycled(tmp_path):
    folder = tmp_path / "Logs"
    folder.mkdir()
    (folder / "a.txt").write_bytes(b"x")
    seen = []

    def operation(pointer):
        seen.append(pointer._obj.fFlags)
        return 0
    with pytest.raises(OSError, match="did not move"):         # the stand-in leaves it: reported, never removed
        tr.recycle([folder], operation)
    assert seen and folder.is_dir()


def test_recycle_a_missing_file_touches_nothing(tmp_path):
    here = tmp_path / "here.txt"
    here.write_bytes(b"x")
    operation = mock.Mock(return_value=0)
    with pytest.raises(OSError, match="gone.txt"):
        tr.recycle([here, tmp_path / "gone.txt"], operation)
    operation.assert_not_called()
    assert here.exists()
