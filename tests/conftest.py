"""Release-only tests (scripts/release_only.py): skipped unless `pytest --release` or VF2_RELEASE=1."""
import sys
import gc
import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "vf2_release_only", Path(__file__).resolve().parents[1] / "scripts" / "release_only.py")
_release_only = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_release_only)

pytest_addoption = _release_only.pytest_addoption

import pytest  # noqa: E402

# tests/test_package_hd_art.py is the Virtual Villagers Fun Patcher's, byte for byte (data/hd_renderer_source.json):
# these of its tests read that patcher's own module (src/vv_fun_patcher.py), which this repository does not have (the
# Virtual Families 1 Fun Patcher skips the same two).
VV_PATCHER_ONLY = {
    "DerivedPictureTests::test_the_patcher_finds_the_skin_tone_copies",
    "DerivedPictureTests::test_the_hd_art_is_installed_after_the_skin_tone_copies_are_made",
}


def pytest_collection_modifyitems(config, items):
    vv_only = pytest.mark.skip(reason="the Virtual Villagers Fun Patcher's own module (VV_PATCHER_ONLY)")
    for item in items:
        if item.path.name == "test_package_hd_art.py" and item.nodeid.split("::", 1)[-1] in VV_PATCHER_ONLY:
            item.add_marker(vv_only)
    _release_only.pytest_collection_modifyitems(config, items)



@pytest.fixture(autouse=True)
def _own_picture_studio_pictures(tmp_path_factory, monkeypatch):
    """Picture Studio copies the game's pictures into "Picture Studio Pictures" beside the patcher
    (vf2_picture_image.cache_root); each test gets its own, empty, instead."""
    monkeypatch.setenv("VF2_PICTURE_STUDIO_PICTURES", str(tmp_path_factory.mktemp("pss") / "Picture Studio Pictures"))


# ------------------------------------------------------------------------------------- Tk objects freed safely
# Every patcher window test makes and destroys windows (and often its own Tk root). A closed window's Tk objects
# stay in memory until Python's garbage collector frees them, and the automatic collector runs on whichever thread
# happens to allocate: if that is a worker thread (a patching run, a copy behind the Please wait window, a picture
# preview), a Tk variable is freed there ("main thread is not in main loop") and a freed root or Tcl object makes
# Tcl abort the whole run (exit code 3 on Windows, nothing after the progress dots). So the automatic collector is
# off for the run, and the collector runs here instead, on the main thread, between tests: in full after any test
# that made or destroyed a Tk root (once every fixture of the test, a module's shared root too, is torn down) and
# every FULL_EVERY tests, and the young objects whenever as many were made as would have started the automatic one.
FULL_EVERY = 25
_tk_events = [0]
_tests_since_full = [0]
gc.disable()


def _count_tk_roots() -> None:
    try:
        import tkinter
    except ImportError:          # no Tk on this Python: no Tk tests either
        return
    made, destroy = tkinter.Tk.__init__, tkinter.Tk.destroy

    def counted_init(self, *args, **kwargs):
        _tk_events[0] += 1
        made(self, *args, **kwargs)

    def counted_destroy(self):
        _tk_events[0] += 1
        destroy(self)

    tkinter.Tk.__init__, tkinter.Tk.destroy = counted_init, counted_destroy


_count_tk_roots()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_call(item):
    # A mutation test (test_every_mutation_is_caught) builds a mutant DLL and its emulated worlds (tests/b200_time_emu.py).
    # With the automatic collector off (above), an emulator's unicorn engine, which a reference cycle keeps alive,
    # would wait for the next full collection: up to FULL_EVERY tests' worth of engines, each with the executable
    # mapped and its own code buffer. Every emulator the test body made is closed as soon as it returns. Only the
    # body's: a fixture's world (made at setup, maybe shared by the module) is left alone.
    emu = sys.modules.get("b200_time_emu") if item.name.startswith("test_every_mutation") else None
    before = set(emu.LIVE) if emu is not None and hasattr(emu, "LIVE") else None
    try:
        yield
    finally:
        emu = sys.modules.get("b200_time_emu")
        if item.name.startswith("test_every_mutation") and emu is not None and hasattr(emu, "close_since"):
            emu.close_since(before or set())


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_setup(item):
    item._vf2_tk_events = _tk_events[0]
    yield


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_teardown(item, nextitem):
    # The reconciliation workers (a family window's closing never waits for its own): none still running when this
    # test's folders are removed, so none writes a report into one afterwards.
    view = sys.modules.get("vf2_reconcile_view")
    if view is not None and hasattr(view, "wait_for_workers"):
        view.wait_for_workers()
    yield
    _tests_since_full[0] += 1
    if _tk_events[0] != getattr(item, "_vf2_tk_events", None) or _tests_since_full[0] >= FULL_EVERY:
        gc.collect()                                                # every generation, here on the main thread
        _tests_since_full[0] = 0
    elif gc.get_count()[0] >= gc.get_threshold()[0]:
        gc.collect(1)
