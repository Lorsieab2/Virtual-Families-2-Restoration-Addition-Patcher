"""Virtual Families 2's side of the picture kit's Upscaled Art (picture_kit/, the Fish and Plant Tycoon Fix
Patcher's, copied unchanged; the owner, 2026-12-09: "all chats need to coordinate so they have the same upscaling
implementation, code etc!!!" and "make sure picture studio can have the upscaled art too").

Only what is this game's lives here: where the bundled 4x art is. The kit's listing format (upscaled_art.json:
{key: {"file", "sha256", "size", "upscaled", "png_sha256", "png_size"}}) and its Picture Studio drawing
(picture_kit/studio.py: upscaled_art, upscaling, art4, cut4, suspended, enlarged) are used as they are. The art is
"assets/vf2_upscaled_art" beside the patcher (or, in the repository, at its top): Picture Studio offers its
"Upscaled Art 4x" size only while that folder and its listing are there.
"""
from __future__ import annotations

import contextlib
from pathlib import Path

from picture_kit import PictureError
from picture_kit import studio as kit_studio
from picture_kit import upscaled_art as kit_art

ART_FOLDER = "vf2_upscaled_art"                 # assets/<game>_upscaled_art, the kit's layout
SIZE_KEY = kit_studio.SIZE_KEY                  # "art4"
SIZE_LABEL = kit_studio.SIZE_LABEL              # "Upscaled Art 4x"


def art_folder() -> Path | None:
    """The bundled 4x art's folder (with a listing that names at least one picture), or None when it is not there."""
    here = Path(__file__).resolve().parent
    for top in (here, here.parent):
        folder = top / "assets" / ART_FOLDER
        if kit_art.read_listing(folder):
            return folder
    return None


def available() -> bool:
    return art_folder() is not None


@contextlib.contextmanager
def drawing(on: bool):
    """with drawing(True): ... -- the drawing below is 4x from the bundled art (the kit's upscaled_art), when the
    art is there (else a PictureError); with False, at the game's size."""
    if not on:
        yield 1
        return
    folder = art_folder()
    if folder is None:
        raise PictureError("The Upscaled Art is not in this copy of the patcher.")
    with kit_studio.upscaled_art(folder):
        yield kit_studio.UPSCALE
