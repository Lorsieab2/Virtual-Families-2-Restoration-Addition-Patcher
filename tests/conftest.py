"""Release-only tests (scripts/release_only.py): skipped unless `pytest --release` or VF2_RELEASE=1."""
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
