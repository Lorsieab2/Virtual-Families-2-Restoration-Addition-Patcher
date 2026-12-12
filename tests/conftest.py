"""Release-only tests (scripts/release_only.py): skipped unless `pytest --release` or VF2_RELEASE=1."""
import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "vf2_release_only", Path(__file__).resolve().parents[1] / "scripts" / "release_only.py")
_release_only = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_release_only)

pytest_addoption = _release_only.pytest_addoption
pytest_collection_modifyitems = _release_only.pytest_collection_modifyitems


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _own_picture_studio_pictures(tmp_path_factory, monkeypatch):
    """Picture Studio copies the game's pictures into "Picture Studio Pictures" beside the patcher
    (vf2_picture_image.cache_root); each test gets its own, empty, instead."""
    monkeypatch.setenv("VF2_PICTURE_STUDIO_PICTURES", str(tmp_path_factory.mktemp("pss") / "Picture Studio Pictures"))
