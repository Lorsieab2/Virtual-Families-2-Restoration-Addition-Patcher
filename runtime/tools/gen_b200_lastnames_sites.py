#!/usr/bin/env python3
"""Prove the Last Names sites against the B200 executables and emit the companion DLL's headers.

    gen_b200_lastnames_sites.py --b200 "<core>\\Virtual Families 2 - B200.exe" [--write] [--also "<other>.exe" ...]

The same method as gen_b200_history_sites.py (whose Exe, pin_mask, find_all and call_target it uses): validate(core)
proves every pin is the pinned bytes and whole instructions and is found exactly once, every call the DLL retargets is
a `call rel32` to the function it expects, every layout constant appears as an operand where the game uses it, and
theGameState's vtable holds MakeGameStatePath where the DLL calls it; resolve(exe, model) is the DLL's algorithm in
Python; render_header(model) the sites header, a pure function of b200_lastnames_sites and the core executable.

It also renders b200lastnames_pool.h, the pool of last names (src/vf2_last_names.POOL), so the DLL and the patcher
draw from one list; tests/test_b200_last_names.py checks both headers are fresh renders.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

RUNTIME = Path(__file__).resolve().parents[1]
ROOT = RUNTIME.parent
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(RUNTIME / "tools"))
sys.path.insert(0, str(ROOT / "src"))
import b200_lastnames_sites as S  # noqa: E402
import gen_b200_history_sites as G  # noqa: E402

HEADER = RUNTIME / "native" / "b200lastnames" / "b200lastnames_sites.h"
POOL_HEADER = RUNTIME / "native" / "b200lastnames" / "b200lastnames_pool.h"
SiteError = G.SiteError


class Model:
    def __init__(self):
        self.pins = []        # dicts: name, bytes, mask, va
        self.sites = list(S.ADDRESS_CONSTANTS)
        self.evidence = []    # (site, kind 'L' or 'A', pin, offset)
        self.call_hooks = []  # (site of the call, function site, kind)


def _pin_index(name: str) -> int:
    for i, p in enumerate(S.PINS):
        if p.name == name:
            return i
    raise SiteError(f"no pin {name}")


def build_model(core: G.Exe) -> Model:
    m = Model()
    for p in S.PINS:
        if p.how != S.SEARCH:
            raise SiteError(f"{p.name}: every Last Names pin is searched for")
        m.pins.append({"name": p.name, "bytes": p.bytes, "mask": G.pin_mask(p, core), "va": p.va})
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
    for name, (_pin, _off, func) in S.CALL_HOOKS.items():
        m.call_hooks.append((m.sites.index(name), m.sites.index(func), S.CALL_KINDS[name]))
    return m


def locate(exe: G.Exe, model: Model) -> list[int]:
    code = exe.executable()
    loc = []
    for e in model.pins:
        hits = G.find_all(code, e["bytes"], e["mask"])
        if len(hits) != 1:
            raise SiteError(f"{e['name']}: found {len(hits)} times")
        loc.append(hits[0])
    return loc


def resolve(exe: G.Exe, model: Model) -> dict[str, int]:
    """The DLL's algorithm on a stock executable. Returns {constant: VA in this executable}."""
    loc = locate(exe, model)
    value = {}
    for si, kind, pi, off in model.evidence:
        v = loc[pi] + off if kind == "L" else exe.u32(loc[pi] + off)
        name = model.sites[si]
        if value.setdefault(name, v) != v:
            raise SiteError(f"{name}: derivations disagree ({value[name]:#x} vs {v:#x})")
    for si, func, _kind in model.call_hooks:
        if G.call_target(exe, value[model.sites[si]]) != value[model.sites[func]]:
            raise SiteError(f"{model.sites[si]}: not a call to {model.sites[func]}")
    return value


def _cross_checks():
    """pin -> operands (immediates or displacements) that must appear in it."""
    neg = lambda v: (-v) & 0xFFFFFFFF  # noqa: E731
    return {
        "imp_add1": {0x1CC0C, 0x6B1C, 1},
        "imp_add2": {0x1CC0C, 0x6B1C, 2},
        "imp_add3": {0x1CC0C, 0x6B1C},
        "ft_update_parents": {S.RECORD_PARENT2, S.RECORD_PARENT2 + S.PEEP_VALID, S.FAMILY_RECORD_SIZE,
                              neg(S.FAMILY_RECORD_BASE), S.VILLAGER_NAME, S.VILLAGER_GENDER, S.VILLAGER_HEAD,
                              S.VILLAGER_BODY, S.VILLAGER_SLOT},
        "ft_add_offspring": {S.FAMILY_RECORD_SIZE, S.PEEP_RECORD_SIZE, 6, S.VILLAGER_NAME, S.VILLAGER_GENDER,
                             S.VILLAGER_HEAD, S.VILLAGER_BODY, S.VILLAGER_SLOT, S.PEEP_VALID, S.PEEP_GENDER,
                             S.PEEP_HEAD, S.PEEP_BODY, S.PEEP_SLOT},
        "ad_handle_message": {S.VILLAGER_NAME, 0x19},
        "st_adoption": {0x3C, 0xFFFFFFFF},
        "ev_little_visitor1": {0x3C, 0},
        "ev_little_visitor2": {0x3C, 1},
        "gs_get": {S.CORE_VALUES["GAME_STATE_INSTANCE"]},
    }


def validate(exe_bytes: bytes) -> Model:
    """Prove the core variant; returns the model."""
    core = G.Exe(exe_bytes)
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
        size = sum(i.size for i in G._md().disasm(pin.bytes, pin.va))
        if size != len(pin.bytes):
            raise SiteError(f"{pin.name}: the pin is not whole instructions")
    model = build_model(core)
    got = resolve(core, model)
    by_name = {p.name: p for p in S.PINS}
    for name in S.FUNCTIONS:
        if got[name] != by_name[S.FUNCTIONS[name]].va:
            raise SiteError(f"{name}: derived {got[name]:#x}, pinned {by_name[S.FUNCTIONS[name]].va:#x}")
    for name in S.GLOBALS:
        if got[name] != S.CORE_VALUES[name]:
            raise SiteError(f"{name}: derived {got[name]:#x}, expected {S.CORE_VALUES[name]:#x}")
    for name, (pin, off, _func) in S.CALL_HOOKS.items():
        if got[name] != by_name[pin].va + off:
            raise SiteError(f"{name}: derived at the wrong place")
    if core.u32(got["GS_VTABLE"] + S.LDW_PATH_VSLOT) != S.CORE_MAKE_GAME_STATE_PATH:
        raise SiteError("theGameState's vtable does not hold MakeGameStatePath at +0Ch")
    checks = _cross_checks()
    for pin in S.PINS:
        want = checks.get(pin.name, set())
        have = {v for i in G._md().disasm(pin.bytes, pin.va) for op in i.operands
                for v in ((op.imm & 0xFFFFFFFF,) if op.type == G.X86_OP_IMM else
                          (op.mem.disp & 0xFFFFFFFF,) if op.type == G.X86_OP_MEM else ())}
        missing = want - have
        if missing:
            raise SiteError(f"{pin.name}: the layout constants {sorted(hex(v) for v in missing)} are not operands")
    return model


def validate_variant(exe_bytes: bytes, model: Model) -> dict[str, int]:
    return resolve(G.Exe(exe_bytes), model)


# ---------------------------------------------------------------- headers
def render_header(model: Model) -> str:
    def arr(b: bytes) -> str:
        return ", ".join(f"0x{x:02X}" for x in b)

    out = [
        "// GENERATED by runtime/tools/gen_b200_lastnames_sites.py from runtime/b200_lastnames_sites.py. Do not edit.",
        "// The DLL holds no game address: it searches the live executable for each pinned run (mask 1 = wildcard: a",
        "// relocated field, a call/jmp displacement, or the leading bytes of an entry another companion DLL may have",
        "// hooked) and derives every address from where the runs were found. It installs nothing unless every pin is",
        "// found exactly once, every derivation agrees and every call it retargets calls the stock function or a",
        "// handler outside the executable (the Family History DLL's, loaded first).",
        "#pragma once",
        "",
        "struct LnPin { const char *name; unsigned len; const unsigned char *bytes; const unsigned char *mask; };",
        "struct LnEvidence { unsigned char site; char kind; unsigned char pin; unsigned offset; };",
        "struct LnCallHook { unsigned char site; unsigned char function; char kind; };   // b birth, m marriage, "
        "f founder, a arrival",
        "",
    ]
    skip = set(S.CORE_ONLY_CONSTANTS)
    for key in sorted(vars(S)):
        value = getattr(S, key)
        if key.isupper() and isinstance(value, int) and not isinstance(value, bool) and key not in skip:
            out.append(f"#define LN_{key} 0x{value:X}u")
    out.append("")
    out.append("enum LnSite {")
    for name in model.sites:
        out.append(f"    LN_SITE_{name},")
    out.append("    LN_SITE_COUNT")
    out.append("};")
    out.append("")
    for e in model.pins:
        out.append(f"static const unsigned char lpin_{e['name']}[] = {{ {arr(e['bytes'])} }};")
        out.append(f"static const unsigned char lmask_{e['name']}[] = {{ {arr(e['mask'])} }};")
    out.append("")
    out.append("static const LnPin LN_PINS[] = {")
    for e in model.pins:
        out.append(f'    {{ "{e["name"]}", {len(e["bytes"])}u, lpin_{e["name"]}, lmask_{e["name"]} }},')
    out.append("};")
    out.append("")
    out.append("static const LnEvidence LN_EVIDENCE[] = {")
    for si, kind, pi, off in model.evidence:
        out.append(f"    {{ LN_SITE_{model.sites[si]}, '{kind}', {pi}, 0x{off:X}u }},")
    out.append("};")
    out.append("static const LnCallHook LN_CALL_HOOKS[] = {")
    for si, func, kind in model.call_hooks:
        out.append(f"    {{ LN_SITE_{model.sites[si]}, LN_SITE_{model.sites[func]}, '{kind[0]}' }},")
    out.append("};")
    return "\n".join(out) + "\n"


def render_pool() -> str:
    import vf2_last_names as L
    out = [
        "// GENERATED by runtime/tools/gen_b200_lastnames_sites.py from src/vf2_last_names.py (POOL). Do not edit.",
        "// The random last names: the owner's list, then the Virtual Villagers games' own (one list for the patcher",
        "// and the DLL; tests/test_b200_last_names.py checks this file is a fresh render).",
        "#pragma once",
        "",
        f"static const unsigned kPoolCount = {len(L.POOL)}u;",
        f"static const unsigned kNameRoom = {L.ROOM}u;           // src/vf2_last_names.ROOM",
        "static const char *const kPool[] = {",
    ]
    for k in range(0, len(L.POOL), 8):
        out.append("    " + " ".join(f'"{n}",' for n in L.POOL[k:k + 8]))
    out.append("};")
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--b200", help="path to the CORE variant's Virtual Families 2 - B200.exe")
    ap.add_argument("--also", action="append", default=[], help="another executable to prove")
    ap.add_argument("--write", action="store_true", help="rewrite the committed headers")
    args = ap.parse_args(argv)
    texts = {POOL_HEADER: render_pool()}
    if args.b200:
        model = validate(Path(args.b200).read_bytes())
        for other in args.also:
            validate_variant(Path(other).read_bytes(), model)
        texts[HEADER] = render_header(model)
    status = 0
    for path, text in texts.items():
        if args.write:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, newline="\n")
            print(f"wrote {path}")
        elif not path.is_file() or path.read_text() != text:
            print(f"{path.name}: the committed header differs from a fresh render")
            status = 1
    if args.b200:
        print(f"{len(S.PINS)} pins proved on the core variant, {len(args.also)} other executables resolved")
    return status


if __name__ == "__main__":
    sys.exit(main())
