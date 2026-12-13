"""Release-only tests (scripts/release_only.py): skipped unless `pytest --release` or VF2_RELEASE=1."""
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


# ------------------------------------------------------------------------------------- Tk roots freed safely
# Every patcher window test makes and destroys its own Tk root. A destroyed root stays in memory until Python's
# garbage collector frees it, and the collector runs on whichever thread happens to allocate: if that is a worker
# thread (the Upscaling tab's picture preview draws in one), Tcl aborts the whole run (exit code 3 on Windows,
# nothing after the progress dots). So after any test that made or destroyed a Tk root, the collector runs here,
# on the main thread, once every fixture of the test (a module's shared root too) is torn down.
_tk_events = [0]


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
def pytest_runtest_setup(item):
    item._vf2_tk_events = _tk_events[0]
    yield


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_teardown(item, nextitem):
    yield
    if _tk_events[0] != getattr(item, "_vf2_tk_events", None):   # set when the test was set up
        gc.collect()
