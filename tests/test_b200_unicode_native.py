"""The Unicode text and Copy and Paste DLLs' own source, with no game and no emulator (needs only VF2_VCVARS32): the
harness (tests/native_harness/b200_unicode_harness.cpp) includes b200unicode.cpp and calls its functions. It never opens
the real clipboard. The hooks themselves run in tests/test_b200_unicode_dll.py, test_name_limit.py and
test_clip_text_boxes.py, which need the B200 core executable."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import vf2_game_text as T  # noqa: E402
import vf2_glyph_render as R  # noqa: E402

VCVARS = os.environ.get("VF2_VCVARS32")
HARNESS = ROOT / "tests" / "native_harness" / "b200_unicode_harness.cpp"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to Visual Studio's vcvars32.bat")
    out = tmp_path_factory.mktemp("uni")
    lines = ["@echo off", f'call "{VCVARS}" >nul || exit /b 1']
    for name, define in (("text", ""), ("clip", "/DB200UNICODE_CLIP")):
        (out / name).mkdir()
        lines.append(f'cl /nologo /O2 /MT /EHsc /W4 /WX /wd4505 /GS {define} "{HARNESS}" /Fo"{out / name}\\\\" '
                     f'/Fe"{out / name}.exe" /link kernel32.lib gdi32.lib user32.lib || exit /b 1')
    (out / "build.bat").write_text("\r\n".join(lines) + "\r\n", encoding="ascii")
    r = subprocess.run(["cmd.exe", "/c", str(out / "build.bat")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return out


def run(exe: Path, *args: str) -> list[str]:
    r = subprocess.run([str(exe), *args], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, (r.returncode, r.stdout, r.stderr)
    return r.stdout.splitlines()


# ---------------------------------------------------------------- Copy and Paste (VF2-65)
def paste(built: Path, clipboard: str, limit: int = T.NAME_BOX_BYTES) -> str:
    block = built / "clipboard.txt"
    block.write_text((clipboard + "\0").encode("utf-16-le").hex(), encoding="ascii")
    return T.decode(bytes.fromhex(run(built / "clip.exe", str(limit), str(block))[0]))


def test_a_paste_never_loses_the_marks_of_its_last_character(built):
    """1,199 letters and a q with an acute accent: the q's mark is the clipboard's 1,201st character. The q with its
    mark does not fit the box, so neither goes in; a plain q (another letter) never does."""
    assert paste(built, "a" * 1199 + "q\u0301") == "a" * 1199
    assert paste(built, "a" * 1199 + "qz") == "a" * 1199 + "q"
    assert paste(built, "a" * 5000) == "a" * 1200
    assert paste(built, "ab\r\nc") == "ab c"


# ---------------------------------------------------------------- long names (VF2-86)
def store(built: Path, held: int, name: str) -> str:
    return run(built / "text.exe", "store", str(held), T.encode(name).hex())[0]


def test_no_short_form_is_given_for_a_name_that_could_not_be_kept(built):
    """The table holds 1,024 names. One more long name gets the stock rule (0), never a "..." name that stands for
    nothing; a name already kept in another slot keeps its short form."""
    assert store(built, 10, "Maximilianus Fitzgerald the Third") == "18 of 11 Maximilianus Fi..."
    assert store(built, 1024, "Maximilianus Fitzgerald the Third") == "0 of 1024 "
    assert store(built, 1024, "Another Quite Long Family Name") == "12 of 1024 Someone 0..."
    assert store(built, 1024, "Ann") == "3 of 1024 Ann"


# ---------------------------------------------------------------- shaped runs in a wrapped text (VF2-96)


def drawn(built: Path, text: str) -> list[tuple[str, str]]:
    out = []
    for line in run(built / "text.exe", "justified", text.encode("utf-8").hex()):
        kind, data = line.split()
        out.append((kind, bytes.fromhex(data).decode("utf-8")))
    return out


def word(k: int) -> str:
    return "".join(chr(0x0628 + (k // 8 ** i) % 8) for i in range(3))


def test_a_run_drawn_again_takes_no_place_of_its_own(built):
    """The game's wrapped text draws at most 128 different characters or runs. 200 times the same word is one."""
    text = "\n".join([word(1), word(2)] * 100 + ["\u4e00"])
    got = [x for x in drawn(built, text) if x[1] != "\n"]
    assert got == [("run", word(1)), ("run", word(2))] * 100 + [("char", "\u4e00")]


def test_past_128_runs_no_character_is_drawn_as_a_whole_run(built):
    words = [word(k) for k in range(140)]
    got = [x for x in drawn(built, "\n".join(words)) if x[1] != "\n"]
    assert got[:128] == [("run", w) for w in words[:128]]
    assert got[128:] == [("char", "?")] * (12 * 3), "a character with no place left is a question mark"


# ---------------------------------------------------------------- shaped runs drawn with Unifont (VF2-97)
RUNS = {"Limbu": "\u1900\u1901\u1902", "Mende Kikakui": "\U0001e800\U0001e801\U0001e802",
        "Hebrew": "\u05e9\u05dc\u05d5\u05dd"}


@pytest.mark.parametrize("chosen", [None, "Segoe UI", "Unifont"])
@pytest.mark.parametrize("name", ["Segoe24", "Segoe24Bold", "Segoe36Bold"])
@pytest.mark.parametrize("script", RUNS)
def test_the_dll_and_the_patcher_draw_a_run_alike(built, script, name, chosen):
    if not R.available():
        pytest.skip("needs Windows' GDI")
    font = T.load_font(name)
    if chosen:
        font = T.with_unicode_font(font, chosen)
    px = font.override[1] if chosen else font.gdi["px"]
    text = RUNS[script]
    face, width, cell = run(built / "text.exe", "shaped", name, chosen or "-", str(px), str(ROOT / "runtime" / "fonts"),
                            text.encode("utf-8").hex())[0].split("|")
    glyph = font.run_glyph(text)
    assert glyph is not None and (face, int(width)) == (glyph.source, glyph.width)
    assert bytes.fromhex(cell) == bytes(glyph.alpha) and any(glyph.alpha)
    assert (face in R.UNIFONT_FACES) == (script != "Hebrew" or chosen == "Unifont")


def test_a_run_drawn_with_unifont_has_the_size_and_strokes_of_its_single_characters():
    """The game's letter height, and thicker strokes for a bold game font: a run's letters, which do not change shape
    here, are the ones drawn one at a time (runtime_glyph)."""
    if not R.available():
        pytest.skip("needs Windows' GDI")

    def rows(glyph, h):
        return [y for y in range(h) if any(glyph.alpha[y * glyph.width:(y + 1) * glyph.width])]
    text = RUNS["Mende Kikakui"]
    for name in ("Segoe24", "Segoe36Bold"):
        font = T.load_font(name)
        run_, singles = font.run_glyph(text), [font.glyph(u) for u in T.units(T.encode(text))]
        thick = (R.unifont_px(font.gdi["px"]) + 7) // 14 if font.gdi["weight"] >= 600 else 0
        assert run_.width == sum(s.width - thick for s in singles) + thick
        assert rows(run_, font.line_height) == sorted({y for s in singles for y in rows(s, font.line_height)})
