#!/usr/bin/env python3
"""Prove the Scrollable Item Slots sites against the B200 executables and emit the companion DLL's header.

    gen_b200_slots_sites.py --b200 "<core>\\Virtual Families 2 - B200.exe" [--write]
        [--also "<other variant or later build>.exe" ...]

The B200 image is relocated and every matrix variant links to different addresses, so the DLL holds no address.
This tool

* validate(core): reads the CORE variant with pefile and decodes every pin with capstone. It refuses (SiteError)
  unless every pin is the pinned bytes and whole instructions, every pin the DLL searches for is found exactly
  once, every pin found through a call is that call's target, every call the DLL retargets or relies on is a
  `call rel32` to the function it expects, every layout constant appears as an operand where the game uses it,
  theGameState's vtable holds MakeGameStatePath / Load / Save at the slots the DLL uses, the functions the DLL
  takes over have no caller but the ones it retargets, and the Decorate tab's storage holds 200h (512) items;
* build_model(core): the wildcard masks and every derivation;
* resolve(exe, model): the algorithm the DLL runs, in Python, on any executable;
* render_header(model): the C header, a pure function of b200_slots_sites and the core executable.

The generic pieces (the executable reader, the masks, the search, the locator) are the Outfit Pictures prover's
(gen_b200_outfits_sites.py), shared, not copied.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

RUNTIME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import b200_slots_sites as S  # noqa: E402
import gen_b200_outfits_sites as G  # noqa: E402
from gen_b200_outfits_sites import Exe, SiteError, call_target, calls_to, find_all, pin_mask  # noqa: E402,F401

HEADER = RUNTIME / "native" / "b200slots" / "b200slots_sites.h"


class Model:
    def __init__(self):
        self.pins = []        # dicts: name, bytes, mask, parent (-1 searched), offset, va
        self.sites = list(S.ADDRESS_CONSTANTS)
        self.evidence = []    # (site, kind 'L' or 'A', pin, offset)
        self.calls = []       # (pin, offset, function site): checked calls (the hooked ones included)
        self.call_hooks = []  # (site of the call, function site)


def _pin_index(name: str) -> int:
    for i, p in enumerate(S.PINS):
        if p.name == name:
            return i
    raise SiteError(f"no pin {name}")


def build_model(core: Exe) -> Model:
    m = Model()
    for p in S.PINS:
        mask = pin_mask(p, core)
        if p.how == S.SEARCH:
            parent, off = -1, 0
        else:
            kind, parent_name, off = p.how
            if kind != "call":
                raise SiteError(f"{p.name}: unknown locator {p.how}")
            parent = _pin_index(parent_name)
        m.pins.append({"name": p.name, "bytes": p.bytes, "mask": mask, "parent": parent, "offset": off,
                       "va": p.va})
    for si, name in enumerate(m.sites):
        if name in S.FUNCTIONS:
            m.evidence.append((si, "L", _pin_index(S.FUNCTIONS[name]), 0))
        elif name in S.GLOBALS:
            pin, off = S.GLOBALS[name]
            m.evidence.append((si, "A", _pin_index(pin), off))
            for pin2, off2 in S.GLOBAL_ALSO.get(name, ()):
                m.evidence.append((si, "A", _pin_index(pin2), off2))
        else:
            pin, off, _func = S.CALL_HOOKS[name]
            m.evidence.append((si, "L", _pin_index(pin), off))
    for name, (pin, off, func) in S.CALL_HOOKS.items():
        m.calls.append((_pin_index(pin), off, m.sites.index(func)))
        m.call_hooks.append((m.sites.index(name), m.sites.index(func)))
    for pin, off, func in S.CALLS:
        m.calls.append((_pin_index(pin), off, m.sites.index(func)))
    return m


def locate(exe: Exe, model: Model) -> list[int]:
    return G.locate(exe, model)


def resolve(exe: Exe, model: Model) -> dict[str, int]:
    """The DLL's algorithm. Returns {constant: VA in this executable}."""
    loc = locate(exe, model)
    value = {}
    for si, kind, pi, off in model.evidence:
        v = loc[pi] + off if kind == "L" else exe.u32(loc[pi] + off)
        name = model.sites[si]
        if value.setdefault(name, v) != v:
            raise SiteError(f"{name}: derivations disagree ({value[name]:#x} vs {v:#x})")
    for pi, off, func in model.calls:
        target = call_target(exe, loc[pi] + off)
        if target != value[model.sites[func]]:
            raise SiteError(f"{model.pins[pi]['name']}+{off:#x}: not a call to {model.sites[func]}")
    vt = value["GS_VTABLE"]
    if exe.u32(vt + S.GS_LOAD_VSLOT) != value["GS_LOAD"]:
        raise SiteError("theGameState's vtable does not hold Load at slot 13")
    if exe.u32(vt + S.GS_SAVE_VSLOT) != value["GS_SAVE"]:
        raise SiteError("theGameState's vtable does not hold Save at slot 14")
    for func, hooks in S.ONLY_CALLERS.items():
        if sorted(calls_to(exe, value[func])) != sorted(value[h] for h in hooks):
            raise SiteError(f"{func} has a caller the DLL does not hook")
    resets = sorted(calls_to(exe, value["TT_RESET"]))
    load_reset = value["TT_LOAD_STATE"] + 0x0A
    if resets != sorted([value[h] for h in S.RESET_CALLERS] + [load_reset]):
        raise SiteError("CToolTray::Reset has a caller the DLL does not know")
    return value


def _cross_checks():
    """pin -> operands (immediates or displacements) that must appear in it."""
    neg = lambda v: (-v) & 0xFFFFFFFF  # noqa: E731
    return {
        "tt_add_item": {4},
        "tt_available": {S.TRAY_COUNT, S.TRAY_FIRST_FREE, 0xFFFFFFFF},
        "tt_update_hint": {S.TRAY_HELD, S.TRAY_IN_HAND, S.TRAY_ITEM_LIMIT},
        "tt_pickup_tool": {S.TRAY_HELD, S.TRAY_IN_HAND, 4, 0xFFFFFFFF},
        "st_tray_checks": {0x6C0, 0x6C3},
        "tt_item_in_tray": {neg(S.STORE_MALE_FIRST), neg(S.STORE_FEMALE_FIRST), S.STORE_OUTFIT_SPAN,
                            S.MALE_OUTFIT, S.FEMALE_OUTFIT, S.TRAY_COUNT},
        "tt_is_available": {0xFFFFFFFF},
        "tt_draw": {S.TRAY_COUNT, S.TRAY_HEIGHT, S.TRAY_LEFT, S.TRAY_TOP, S.TRAY_HELD, S.TRAY_IN_HAND},
        "tt_mouse_down": {S.TRAY_HIT_LEFT, S.TRAY_HIT_TOP, S.TRAY_HIT_RIGHT, S.TRAY_HIT_BOTTOM, S.TRAY_IN_HAND,
                          S.TRAY_HELD, S.TRAY_IN_USE},
        "tt_mouse_move": {S.TRAY_HIT_LEFT, S.TRAY_HIT_TOP, S.TRAY_HIT_RIGHT, S.TRAY_HIT_BOTTOM},
        "tt_mouse_up": {S.TRAY_IN_HAND, S.TRAY_HELD, S.TRAY_IN_USE},
        "tt_reset": {S.TRAY_HEIGHT, S.TRAY_PLACE_HEIGHT, S.TRAY_COUNT, S.TRAY_PLACES, S.TRAY_LEFT, S.TRAY_TOP,
                     S.TRAY_HIT_LEFT, S.TRAY_HELD, S.TRAY_IN_HAND},
        "tt_load_state": {S.TRAY_ITEM_LIMIT, S.TRAY_PLACES, S.TRAY_PLACE_SIZE, 4},
        "gs_load": {0x90, 0x25B18},
        "gs_save": {0x90},
    }


def check_storage_capacity(core: Exe) -> int:
    """The Decorate tab's capacity: CFurnitureManager::AddToStorage refuses once [this+1004h] reaches it."""
    head = bytes.fromhex(S.STORAGE_ADD_HEAD)
    hits = find_all(core.executable(), head, bytes(len(head)))
    if len(hits) != 1:
        raise SiteError(f"AddToStorage's head found {len(hits)} times")
    insns = list(G._md().disasm(core.read(hits[0], len(head) + 4), hits[0]))
    cmp = insns[4]
    if cmp.mnemonic != "cmp" or cmp.operands[0].mem.disp != S.STORAGE_COUNT_FIELD:
        raise SiteError("AddToStorage does not compare its count")
    capacity = cmp.operands[1].imm
    if capacity != S.LIST_PLACES:
        raise SiteError(f"the Decorate tab holds {capacity}, not {S.LIST_PLACES}")
    if insns[5].mnemonic != "jge":
        raise SiteError("AddToStorage does not refuse at its capacity")
    return capacity


def validate(exe_bytes: bytes) -> Model:
    """Prove the core variant; returns the model."""
    core = Exe(exe_bytes)
    if core.base != S.IMAGE_BASE:
        raise SiteError(f"image base {core.base:#x} is not {S.IMAGE_BASE:#x}")
    if not core.relocs:
        raise SiteError("the B200 image has no relocations: the ASLR handling would be untested")
    names = set()
    for pin in S.PINS:
        if pin.name in names:
            raise SiteError(f"duplicate pin {pin.name}")
        names.add(pin.name)
        if core.read(pin.va, len(pin.bytes)) != pin.bytes:
            raise SiteError(f"{pin.name} at {pin.va:#x}: the executable's bytes differ from the pinned bytes")
        insns = list(G._md().disasm(pin.bytes, pin.va))
        if sum(i.size for i in insns) != len(pin.bytes):
            raise SiteError(f"{pin.name}: pinned bytes are not whole instructions")
    by_name = {p.name: p for p in S.PINS}
    for name, values in _cross_checks().items():
        got = G._operands(by_name[name])
        for want in values:
            if (want & 0xFFFFFFFF) not in got:
                raise SiteError(f"{name}: no operand {want:#x}")
    model = build_model(core)
    for e in model.pins:
        if e["parent"] < 0:
            if sum(1 for w in e["mask"] if not w) < 16:
                raise SiteError(f"{e['name']}: too few fixed bytes to search for")
            hits = find_all(core.executable(), e["bytes"], e["mask"])
            if hits != [e["va"]]:
                raise SiteError(f"{e['name']}: found at {[hex(h) for h in hits]}")
        else:
            parent = model.pins[e["parent"]]
            if call_target(core, parent["va"] + e["offset"]) != e["va"]:
                raise SiteError(f"{e['name']}: not the target of the call at {parent['name']}+{e['offset']:#x}")
    for name, (pin, off, _func) in S.CALL_HOOKS.items():
        p = by_name[pin]
        starts = {i.address - p.va: i for i in G._md().disasm(p.bytes, p.va)}
        if off not in starts or starts[off].mnemonic != "call" or starts[off].size != 5 or p.bytes[off] != 0xE8:
            raise SiteError(f"{name}: {pin}+{off:#x} is not a call rel32 instruction")
    got = resolve(core, model)
    for name in S.FUNCTIONS:
        if got[name] != by_name[S.FUNCTIONS[name]].va:
            raise SiteError(f"{name}: derived {got[name]:#x}")
    for name in S.GLOBALS:
        if got[name] != S.CORE_VALUES[name]:
            raise SiteError(f"{name}: derived {got[name]:#x}, expected {S.CORE_VALUES[name]:#x}")
    if core.u32(got["GS_VTABLE"] + S.LDW_PATH_VSLOT) != S.CORE_MAKE_GAME_STATE_PATH:
        raise SiteError("theGameState's vtable +0Ch is not MakeGameStatePath")
    check_storage_capacity(core)
    return model


def validate_variant(exe_bytes: bytes, model: Model) -> dict[str, int]:
    """Prove another executable: every pin located, every derivation agrees."""
    return resolve(Exe(exe_bytes), model)


# ---------------------------------------------------------------- header
def render_header(model: Model) -> str:
    def arr(b: bytes) -> str:
        return ", ".join(f"0x{x:02X}" for x in b)

    out = [
        "// GENERATED by runtime/tools/gen_b200_slots_sites.py from runtime/b200_slots_sites.py.",
        "// Do not edit. The DLL holds no game address: it searches the live executable for each pinned",
        "// run (mask 1 = wildcard: a relocated field, a call/jmp displacement, or the leading bytes of an",
        "// entry another companion DLL may have hooked), finds the pins marked with a parent as the target",
        "// of the call at that offset of the parent, and derives every address from where the runs were",
        "// found. It installs nothing unless every pin is found exactly once, every derivation agrees and",
        "// every call it relies on calls what the core variant calls.",
        "#pragma once",
        "",
        "struct SlotPin {",
        "    const char *name; unsigned len; const unsigned char *bytes; const unsigned char *mask;",
        "    int parent;           // -1: searched for; else the pin whose call at call_offset targets it",
        "    unsigned call_offset; // offset of that E8 byte in the parent",
        "};",
        "struct SlotEvidence { unsigned char site; char kind; unsigned char pin; unsigned offset; };",
        "struct SlotCall { unsigned char pin; unsigned offset; unsigned char function; };",
        "struct SlotCallHook { unsigned char site; unsigned char function; };",
        "",
    ]
    skip = set(S.CORE_ONLY_CONSTANTS)
    for key in sorted(vars(S)):
        value = getattr(S, key)
        if key.isupper() and isinstance(value, int) and not isinstance(value, bool) and key not in skip:
            out.append(f"#define SLOT_{key} 0x{value:X}u")
    out.append("")
    out.append("enum SlotSite {")
    for name in model.sites:
        out.append(f"    SLOT_SITE_{name},")
    out.append("    SLOT_SITE_COUNT")
    out.append("};")
    out.append("")
    for e in model.pins:
        out.append(f"static const unsigned char spin_{e['name']}[] = {{ {arr(e['bytes'])} }};")
        out.append(f"static const unsigned char smask_{e['name']}[] = {{ {arr(e['mask'])} }};")
    out.append("")
    out.append("static const SlotPin SLOT_PINS[] = {")
    for e in model.pins:
        out.append(f'    {{ "{e["name"]}", {len(e["bytes"])}u, spin_{e["name"]}, smask_{e["name"]}, '
                   f'{e["parent"]}, 0x{e["offset"]:X}u }},')
    out.append("};")
    out.append("")
    out.append("static const SlotEvidence SLOT_EVIDENCE[] = {")
    for si, kind, pi, off in model.evidence:
        out.append(f"    {{ SLOT_SITE_{model.sites[si]}, '{kind}', {pi}, 0x{off:X}u }},")
    out.append("};")
    out.append("static const SlotCall SLOT_CALLS[] = {")
    for pi, off, func in model.calls:
        out.append(f"    {{ {pi}, 0x{off:X}u, SLOT_SITE_{model.sites[func]} }},")
    out.append("};")
    out.append("static const SlotCallHook SLOT_CALL_HOOKS[] = {")
    for si, func in model.call_hooks:
        out.append(f"    {{ SLOT_SITE_{model.sites[si]}, SLOT_SITE_{model.sites[func]} }},")
    out.append("};")
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--b200", required=True, help="path to the CORE variant's Virtual Families 2 - B200.exe")
    ap.add_argument("--also", action="append", default=[], help="another executable to prove")
    ap.add_argument("--write", action="store_true", help="rewrite the committed header")
    args = ap.parse_args(argv)
    model = validate(Path(args.b200).read_bytes())
    for other in args.also:
        validate_variant(Path(other).read_bytes(), model)
    text = render_header(model)
    if args.write:
        HEADER.parent.mkdir(parents=True, exist_ok=True)
        HEADER.write_text(text, newline="\n")
        print(f"wrote {HEADER}")
    elif not HEADER.is_file() or HEADER.read_text() != text:
        print("the committed header differs from a fresh render")
        return 1
    print(f"{len(S.PINS)} pins proved on the core variant, {len(args.also)} other executables resolved")
    return 0


if __name__ == "__main__":
    sys.exit(main())
