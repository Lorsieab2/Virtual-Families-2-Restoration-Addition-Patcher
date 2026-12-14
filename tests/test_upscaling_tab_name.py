"""The tab with the AI 4K Filter, Pixel-Sharp, Strength and the preview is called "Upscaling" (the owner, 2026-12-11:
"instead of calling the upscaling tab "Picture", call it "Upscaling".").

No word a player can read still calls it the Picture tab: the tab's own label, the patcher's strings (help, messages,
tooltips, the text it writes), How to Use, the README, the Transparency Logs, the translations and the comment line
"Sharp Picture.ini" carries, in src/ and in its work/ mirror. Picture Studio and Picture Maker are other tools and
keep their names; file, section and key names (Sharp Picture.ini, [Sharp Picture]) are unchanged.
"""
from __future__ import annotations

import ast
import re
import importlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
OLD = "Picture tab"
# "Every picture" is Picture Maker's own tab (a different tool), so "Every picture tab" is not the old name.
OLD_NAME = re.compile(r"(?<!every )\bpicture tab", re.IGNORECASE)
# The picture kit (src/picture_kit, shared byte for byte with every patcher and pinned by SHA256SUMS) is not scanned:
# it keeps its own notes, and the patcher rewrites the kit's comment line when it writes "Sharp Picture.ini".


def _docstring_nodes(tree: ast.AST) -> set[int]:
    """The ids of the module's, classes' and functions' docstring constants (developer notes, not shown)."""
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                found.add(id(first.value))
    return found


@pytest.mark.parametrize("folder", ["src", "work"])
def test_the_tab_is_labeled_upscaling(folder):
    gui = (ROOT / folder / "offline_vf2_patcher_gui.py").read_text(encoding="utf-8")
    # the tab's name is a window line (src/vf2_window_text.py): "Upscaling" in English, else in the chosen translation
    assert 'self.notebook.add(picture_holder, text=T("gui.tab_upscaling", "Upscaling"))' in gui
    assert 'text="Picture")' not in gui


@pytest.mark.parametrize("folder", ["src", "work"])
def test_no_patcher_string_says_picture_tab(folder):
    """Every string literal in the patcher's code (comments and docstrings are notes, not shown) and every f-string
    piece: none names the Picture tab."""
    bad = []
    for path in sorted((ROOT / folder).glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        docs = _docstring_nodes(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs:
                if OLD_NAME.search(node.value):
                    bad.append(f"{folder}/{path.name}:{node.lineno}: {node.value[:80]!r}")
    assert not bad, bad


def test_no_document_says_picture_tab():
    files = [ROOT / "README.md", ROOT / "How to Use.txt", ROOT / "Transparency Log.txt",
             ROOT / "docs" / "Transparency Log.txt", ROOT / "src" / "vf2_how_to_use.json",
             ROOT / "work" / "vf2_how_to_use.json", ROOT / "src" / "vf2_patch_strings.json",
             ROOT / "work" / "vf2_patch_strings.json", *sorted((ROOT / "translations").glob("*"))]
    bad = [f"{p.relative_to(ROOT)}: {line.strip()[:80]}" for p in files if p.is_file()
           for line in p.read_text(encoding="utf-8").splitlines() if OLD_NAME.search(line)]
    assert not bad, bad
    # nor with the two words on two lines (a wrapped paragraph)
    split = [f"{p.relative_to(ROOT)}: {m.group(0)!r}" for p in files if p.is_file()
             for m in re.finditer(r"(?<!every)\s\bpicture\s*\n\s*tab\b", p.read_text(encoding="utf-8"), re.IGNORECASE)]
    assert not split, split
    guides = json.loads((ROOT / "src" / "vf2_how_to_use.json").read_text(encoding="utf-8"))
    assert "The Upscaling tab" in json.dumps(guides), "How to Use names the tab by its new name"


def test_the_ini_comment_names_the_upscaling_tab():
    patcher = importlib.import_module("offline_vf2_patcher")
    for style in ("ai-4k", "pixel-sharp"):
        for fit in ("bars", "stretch"):
            text = patcher.sharp_picture_ini_text(fit, style, 50).decode("utf-8")
            first = text.splitlines()[0]
            assert first.startswith(";") and "(the Upscaling tab)" in first, first
            assert not OLD_NAME.search(text)
            assert "[Sharp Picture]" in text          # the section name is unchanged


def test_the_command_line_help_names_the_upscaling_tab():
    patcher = importlib.import_module("offline_vf2_patcher")
    import argparse
    parser = patcher.build_parser()
    parsers = [parser] + [sub for action in parser._actions if isinstance(action, argparse._SubParsersAction)
                          for sub in action.choices.values()]
    help_text = " ".join(" ".join(p.format_help() for p in parsers).split())
    assert not OLD_NAME.search(help_text) and "the Upscaling tab" in help_text
