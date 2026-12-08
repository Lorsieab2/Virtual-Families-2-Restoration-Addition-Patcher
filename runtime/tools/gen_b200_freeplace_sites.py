#!/usr/bin/env python3
"""Prove the Free Placement sites against the B200 executables and emit the DLL's header.

    gen_b200_freeplace_sites.py --b200 "<core>\\Virtual Families 2 - B200.exe" [--write] [--also "<other>.exe" ...]

gen_b200_layers_sites.py's method (and functions) with b200_freeplace_sites: every pin is the core executable's bytes,
whole instructions and found exactly once; every function is derived where the pinned code calls it (and as its own
pin), each derivation agreeing; both retargeted calls are `call IsLegalSpot` whose answer goes to +9020h; the content
map's layout (the cells at +0Ch, 256 per row, Read's cell at +80010h, material 5) is the operands of the game's own
code; IsLegalSpot's furniture span is a wildcard the DLL reads. tests/test_b200_free_placement.py checks the header is
a fresh render.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

RUNTIME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(RUNTIME / "tools"))
import b200_freeplace_sites as S  # noqa: E402
import gen_b200_layers_sites as LG  # noqa: E402

G = LG.G
HEADER = RUNTIME / "native" / "b200freeplace" / "b200freeplace_sites.h"
PREFIX = "FP"
SiteError = G.SiteError
Model = LG.Model


def build_model(core):
    return LG.build_model(core, S)


def resolve(exe, model):
    return LG.resolve(exe, model)


def _cross_checks():
    return {
        "fm_is_legal": {S.FM_HELD, S.FM_ON_SELL_AREA, S.FM_RECORDS, S.FM_RECORDS + S.REC_ORIENTATION,
                        S.INFO_FMAP_COUNT, S.INFO_BLOCKS, S.INFO_IMAGE, S.ORIENTATIONS, S.LOWEST_MIDDLE,
                        (-S.FIRST_FURNITURE) & 0xFFFFFFFF, S.BLOCK_Y, 0x80000007},
        "fm_move": {S.FM_HELD, S.FM_RECORDS + S.REC_X, 0x9014, 0x9020},
        "fm_rotate": {S.FM_RECORDS, S.FM_RECORDS + S.REC_ORIENTATION, S.FM_RECORDS + S.REC_X,
                      S.FM_RECORDS + S.REC_Y, 0x9020, 0x9050},
        "wp_path_blocked": {0x0E, 0x1A, 0x30, 2 * S.NO_WALK_MATERIAL},
    }


def validate(exe_bytes: bytes) -> Model:
    core = G.Exe(exe_bytes)
    LG.check_common(core, S)
    model = build_model(core)
    got = LG.check_values(core, model, S, _cross_checks())
    by_name = {p.name: p for p in S.PINS}
    # Both retargeted calls give their answer to +9020h at once.
    for name, (pin, off, _f) in S.CALL_HOOKS.items():
        after = by_name[pin].bytes[off + 5:off + 5 + 7]
        if not (after[:6] == bytes.fromhex("888620900000") or after[1:7] == bytes.fromhex("888620900000")):
            raise SiteError(f"{name}: IsLegalSpot's answer does not go to +9020h")
    legal = by_name["fm_is_legal"]
    if legal.bytes[S.ITEM_SPAN_AT - 1] != 0x3D:
        raise SiteError("fm_is_legal: the furniture span is not cmp eax, imm32")
    span = core.u32(legal.va + S.ITEM_SPAN_AT)
    if not 0 < span < 0x400:
        raise SiteError(f"fm_is_legal: the furniture span {span:#x} is not plausible")
    wp = by_name["wp_path_blocked"]
    cm = got["CONTENT_MAP"]
    if struct.unpack_from("<I", wp.bytes, 0x15)[0] != cm + S.MAP_CURRENT:
        raise SiteError("wp_path_blocked: the cell is not read from ContentMap +80010h")
    read = G._md().disasm(core.read(got["CM_READ"], 0x80), got["CM_READ"])
    text = " ".join(f"{i.mnemonic} {i.op_str}" for i in read)
    for needle in ("shl eax, 8", f"[ecx + eax*4 + {S.MAP_CELLS:#x}]", f"[ecx + {S.MAP_CURRENT:#x}], eax", "ret 8"):
        if needle not in text:
            raise SiteError(f"CContentMap::Read(row, column) is not the raw cell read: no {needle!r}")
    return model


def validate_variant(exe_bytes: bytes, model: Model) -> dict[str, int]:
    return resolve(G.Exe(exe_bytes), model)


def render_header(model: Model) -> str:
    return LG.render_header(model, S, PREFIX, "gen_b200_freeplace_sites.py", "b200_freeplace_sites.py")


def main(argv=None) -> int:
    return LG.run(argv, validate, render_header, HEADER, S.PINS)


if __name__ == "__main__":
    sys.exit(main())
