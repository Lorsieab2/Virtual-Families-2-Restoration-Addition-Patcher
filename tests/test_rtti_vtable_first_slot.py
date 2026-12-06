"""The RTTI vtable searches (R Refreshes the Store, the title screen's name box, Unicode text) count a dword equal to
the class's complete object locator as a vtable only when the next dword, the vtable's slot 0, points into the code.

Found by the B212 release-candidate build at 944f7e6: in island_events_cheat_upgrades_behavior_patches the store's
locator is at 0x00574E20, whose bytes are " NW\\0", and four menu strings ("Walk NW", "Sit In Chair NW", ...) hold
those bytes 4-aligned. The search counted 5 vtables, so the generator refused that executable and the DLL, which runs
the same search, would have left R Refreshes the Store off in it. The executables are built at random addresses as
far as this is concerned, so any variant can be hit; these tests build the collision on purpose."""
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "runtime"))
sys.path.insert(0, str(ROOT / "runtime" / "tools"))
import gen_b200_refresh_sites as R  # noqa: E402
import gen_b200_titlebox_sites as T  # noqa: E402
import gen_b200_unicode_sites as U  # noqa: E402

CODE, RDATA, DATA = 0x401000, 0x500000, 0x600000
EXEC, READ, WRITE = 0x20000000, 0x40000000, 0x80000000


def image(type_name: bytes, decoys: int):
    """(sections, td, vtable): a type descriptor, its locator, its one real vtable, and `decoys` strings that hold
    the locator's address 4-aligned with text after it."""
    td = DATA + 0x10
    data = bytearray(0x200)
    data[0x18:0x18 + len(type_name) + 1] = type_name + b"\0"
    rdata = bytearray(0x800)
    col = RDATA + 0x100
    struct.pack_into("<IIIII", rdata, 0x100, 0, 0, 0, td, 0)
    vtable = RDATA + 0x204
    struct.pack_into("<III", rdata, 0x200, col, CODE + 0x10, CODE + 0x20)
    for k in range(decoys):                       # "...<locator>Walk": the locator's bytes inside a string
        off = 0x300 + 0x40 * k
        rdata[off - 4:off] = b"Sit "
        struct.pack_into("<I", rdata, off, col)
        rdata[off + 4:off + 12] = b"Walk N\0\0"
    code = bytearray(b"\xcc" * 0x100)
    sections = [(".text", CODE, bytes(code), EXEC | READ), (".rdata", RDATA, bytes(rdata), READ),
                (".data", DATA, bytes(data), READ | WRITE)]
    return sections, vtable


class FakeExe:
    """The generators' Exe, over hand-made sections."""

    def __init__(self, sections):
        self.sections = sections
        self.path = Path("fake.exe")

    def _u32(self, va):
        for _n, sva, raw, _c in self.sections:
            if sva <= va and va + 4 <= sva + len(raw):
                return struct.unpack_from("<I", raw, va - sva)[0]
        raise R.SiteError(f"{va:#x} is not backed")

    u32 = _u32

    # gen_b200_refresh_sites / gen_b200_titlebox_sites
    def executable(self):
        return [s + (len(s[2]),) for s in self.sections if s[3] & EXEC]

    def read_only_data(self):
        return [s + (len(s[2]),) for s in self.sections if not s[3] & (EXEC | WRITE) and s[3] & READ]

    def data_sections(self):
        return [s + (len(s[2]),) for s in self.sections if not s[3] & EXEC and s[3] & READ]

    # gen_b200_unicode_sites
    def code(self):
        return [s for s in self.sections if s[3] & EXEC]

    def rodata(self):
        return [s for s in self.sections if not s[3] & (EXEC | WRITE) and s[3] & READ]

    def data(self):
        return [s for s in self.sections if not s[3] & EXEC and s[3] & READ]


def test_the_store_search_skips_strings_that_hold_the_locator():
    sections, vtable = image(b".?AV" + R.S.STORE_CLASS.encode() + b"@@", decoys=4)
    assert R.store_vtable(FakeExe(sections)) == vtable


def test_the_menu_search_skips_strings_that_hold_the_locator():
    sections, vtable = image(b".?AV" + T.S.MENU_CLASS.encode() + b"@@", decoys=4)
    assert T.menu_vtable(FakeExe(sections)) == vtable


def test_the_unicode_search_skips_strings_that_hold_the_locator():
    for name in (U.S.GS_TYPE_NAME, U.S.FONT_TYPE_NAME, U.S.TEXT_TYPE_NAME):
        sections, vtable = image(name.encode(), decoys=4)
        assert U.vtable(FakeExe(sections), name) == vtable


def test_a_second_real_vtable_is_still_refused():
    sections, _vtable = image(b".?AV" + R.S.STORE_CLASS.encode() + b"@@", decoys=0)
    rdata = bytearray(sections[1][2])
    struct.pack_into("<II", rdata, 0x400, RDATA + 0x100, CODE + 0x30)       # a second locator ref, slot 0 in code
    sections[1] = (".rdata", RDATA, bytes(rdata), READ)
    try:
        R.store_vtable(FakeExe(sections))
    except R.SiteError as e:
        assert "2 vtables" in str(e)
    else:
        raise AssertionError("two real vtables must stay ambiguous")


def test_the_dlls_run_the_same_rule():
    """Each DLL's search keeps a candidate only when its slot 0 is inside an executable section."""
    for rel in ("b200refresh/b200refresh.cpp", "b200titlebox/b200titlebox.cpp", "b200unicode/b200unicode.cpp"):
        text = (ROOT / "runtime" / "native" / rel).read_text(encoding="utf-8")
        assert "static bool InCode(unsigned va, const ImageRange *code, unsigned codeCount)" in text, rel
        assert text.count("!InCode(*(const unsigned *)(p + 4), code, codeCount)) continue;") == 1, rel
