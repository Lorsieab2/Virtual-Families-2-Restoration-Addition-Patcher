#!/usr/bin/env python3
"""Prove the Details Screen Upgrades sites and emit the DLL's header.

    gen_b200_upgrades_sites.py [--write] [--exe "<Virtual Families 2 - B200>.exe" ...]

check() proves what the sites module says of its own bytes (each pin's length and the instructions at every offset
the DLL uses); render_header() is the header, a pure function of runtime/b200_upgrades_sites.py; resolve(exe) is the
DLL's algorithm in Python (every pin found exactly once in the executable sections, the money static and the money
wrapper derived and cross-checked). tests/test_b200_details_upgrades.py checks the header is a fresh render.
"""
from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

RUNTIME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RUNTIME))
import b200_upgrades_sites as S  # noqa: E402

HEADER = RUNTIME / "native" / "b200upgrades" / "b200upgrades_sites.h"


class SiteError(Exception):
    pass


def check() -> None:
    hm = S.HANDLE_MOUSE.bytes
    if len(hm) != 0x169:
        raise SiteError(f"HandleMouse is {len(hm)} bytes, not 169h")
    if hm[S.SOUND_CALL - 7:S.SOUND_CALL - 5] != bytes([0x6A, S.SOUND_ID]) or hm[S.SOUND_CALL - 5] != 0xB9:
        raise SiteError("HandleMouse: the sound call is not push 5Bh; mov ecx, imm32")
    if hm[S.SOUND_CALL] != 0xE8 or S.SOUND_CALL + 1 not in S.HANDLE_MOUSE.wild:
        raise SiteError("HandleMouse: +5Eh is not a call rel32")
    if S.STORE_RESUME != S.SOUND_CALL + 5 or hm[S.STORE_RESUME:S.STORE_RESUME + 2] != b"\x8D\x8B":
        raise SiteError("HandleMouse: +63h is not lea ecx, [ebx+...] (the store page)")
    if hm[S.CLICK_TAIL:S.CLICK_TAIL + 9] != bytes.fromhex("5F5E32C05B5DC20C00"):
        raise SiteError("HandleMouse: +160h is not the tail pop edi; pop esi; xor al, al; pop ebx; pop ebp; ret 0Ch")
    ps = S.PURCHASE_SPEND.bytes
    if ps[S.MONEY_OPERAND - 1] != 0xB9 or S.MONEY_OPERAND not in S.PURCHASE_SPEND.wild:
        raise SiteError("purchase_spend: +18h is not mov ecx, imm32")
    if ps[S.MONEY_CALL] != 0xE8 or S.MONEY_CALL + 1 not in S.PURCHASE_SPEND.wild:
        raise SiteError("purchase_spend: +24h is not a call rel32")
    if not S.MONEY_SPEND_WRAPPER.bytes.endswith(b"\xC2\x08\x00"):
        raise SiteError("the money wrapper does not end in ret 8")
    cp = S.CALC_PRICE.bytes
    if cp[S.PRICE_STUB:S.PRICE_STUB + 2] != b"\x50\xE8" or S.PRICE_CALL != S.PRICE_STUB + 1 \
            or S.PRICE_CALL + 1 not in S.CALC_PRICE.wild:
        raise SiteError("calc_price: +8Ch is not push eax; call rel32")
    if cp[S.PRICE_CALL + 5:] != bytes.fromhex("83C4045F5E5B5DC20800"):
        raise SiteError("calc_price: the stub does not end add esp, 4; the epilogue; ret 8")
    for j in S.PRICE_JUMPS:
        if cp[j] != 0xE9 or j + 1 not in S.CALC_PRICE.wild \
                or j + 5 + int.from_bytes(cp[j + 1:j + 5], "little", signed=True) != S.PRICE_STUB:
            raise SiteError(f"calc_price: +{j:#x} is not a jmp to the stub")
    gc = S.GS_CTOR.bytes
    if gc[S.GS_VTABLE_FIELD - 2:S.GS_VTABLE_FIELD] != b"\xC7\x06" or S.GS_VTABLE_FIELD not in S.GS_CTOR.wild:
        raise SiteError("gs_ctor: +3Ah is not the imm32 of mov dword ptr [esi], imm32 (the vtable)")
    if gc[S.GS_CTOR_LOAD_CALL] != 0xE8 or S.GS_CTOR_LOAD_CALL + 1 not in S.GS_CTOR.wild:
        raise SiteError("gs_ctor: +0BFh is not a call rel32 (Load(0))")
    if gc[S.GS_CTOR_LOAD_CALL - 2:S.GS_CTOR_LOAD_CALL] != b"\x8B\xCE" or gc[S.GS_CTOR_LOAD_CALL - 4:S.GS_CTOR_LOAD_CALL - 2] != b"\x6A\x00":
        raise SiteError("gs_ctor: Load is not called as push 0; mov ecx, esi")
    for p in (S.GS_LOAD, S.GS_SAVE):
        if not {0, 1} <= set(p.wild):
            raise SiteError(f"{p.name}: its first 5 bytes (Up to 28 Children's entry jmp) are not wildcards")
    if S.DOUBLERS_FILE_SIZE != 36 + 4 + 8 or len(S.DOUBLERS_MAGIC) != 8:
        raise SiteError("the Doublers file does not have its layout")
    for p, at, byte in ((S.PAY_UPKEEP, S.PAY_UPKEEP_CALL, 0xE8), (S.PAY_CAREER, S.PAY_CAREER_CALL, 0xE8),
                        (S.FOOD_GROCERY, S.FOOD_GROCERY_CALL, 0xE8), (S.FOOD_FUNDRAISER, S.FOOD_FUND_JUMP, 0xE9),
                        (S.GS_NEW_FAMILY, S.NEW_FAMILY_CALL, 0xE8), (S.PAY_UPKEEP, S.PAY_UPKEEP_MONEY - 1, 0xB9),
                        (S.PAY_CAREER, S.PAY_CAREER_MONEY - 1, 0xB9), (S.FOOD_GROCERY, S.FOOD_GROCERY_STORE - 1, 0xB9),
                        (S.FOOD_FUNDRAISER, S.FOOD_FUND_STORE - 1, 0xB9)):
        if p.bytes[at] != byte or at + 1 not in p.wild:
            raise SiteError(f"{p.name}: +{at:#x} is not {byte:#x} and a wildcard field")
    sa = S.SET_AGE_18.bytes
    if sa[S.SET_AGE_WRITE:] != b"\xC7\x80" + struct.pack("<II", S.VILLAGER_AGE, S.AGE_18_UNITS):
        raise SiteError("set_age_18: +11h is not mov dword [eax + the age], 18 years")
    for p in [*S.PINS, S.SET_AGE_18]:
        for off in p.wild:
            if off + 4 > len(p.bytes):
                raise SiteError(f"{p.name}: wildcard {off:#x} past the end")


def _c_bytes(data: bytes, indent: str = "    ") -> str:
    rows = []
    for i in range(0, len(data), 24):
        rows.append(indent + ", ".join(f"0x{b:02X}" for b in data[i:i + 24]) + ",")
    return "\n".join(rows)


def render_header() -> str:
    check()
    out = [
        "// GENERATED by runtime/tools/gen_b200_upgrades_sites.py from runtime/b200_upgrades_sites.py.",
        "// Do not edit. The DLL holds no game address: it searches the live executable for each pinned run (mask 1 =",
        "// wildcard: a relocated field or a call displacement) and derives every address from where the runs were",
        "// found. It installs nothing unless every stock pin is found exactly once.",
        "#pragma once",
        "",
        "// generated: not found once, the DLL still installs, without what needs it: calc_price, the patcher's own code",
        "// (then the base prices), and the Doublers' five runs (then the two Doubler rows refuse).",
        "struct UpPin { const char *name; unsigned len; const unsigned char *bytes; const unsigned char *mask; "
        "int generated; };",
        "",
        f"#define UP_STATUS_MAGIC 0x{S.STATUS_MAGIC:08X}u",
        f"#define UP_SOUND_CALL 0x{S.SOUND_CALL:X}",
        f"#define UP_STORE_RESUME 0x{S.STORE_RESUME:X}",
        f"#define UP_CLICK_TAIL 0x{S.CLICK_TAIL:X}",
        f"#define UP_MONEY_OPERAND 0x{S.MONEY_OPERAND:X}",
        f"#define UP_MONEY_CALL 0x{S.MONEY_CALL:X}",
        f"#define UP_PRICE_STUB 0x{S.PRICE_STUB:X}",
        f"#define UP_PRICE_CALL 0x{S.PRICE_CALL:X}",
        f"#define UP_PRICE_JUMP0 0x{S.PRICE_JUMPS[0]:X}",
        f"#define UP_PRICE_JUMP1 0x{S.PRICE_JUMPS[1]:X}",
        f"#define UP_SET_AGE_WRITE 0x{S.SET_AGE_WRITE:X}",
        f"#define UP_VILLAGER_AGE 0x{S.VILLAGER_AGE:X}",
        f"#define UP_VILLAGER_STATE 0x{S.VILLAGER_STATE:X}",
        f"#define UP_STATE_LIVED 0x{S.STATE_LIVED:X}",
        f"#define UP_STATE_HEALTH 0x{S.STATE_HEALTH:X}",
        f"#define UP_STATE_PREGNANT 0x{S.STATE_PREGNANT:X}",
        f"#define UP_STATE_ENERGY 0x{S.STATE_ENERGY:X}",
        f"#define UP_STATE_HAPPINESS 0x{S.STATE_HAPPINESS:X}",
        f"#define UP_STATE_HUNGER 0x{S.STATE_HUNGER:X}",
        f"#define UP_VILLAGER_CAREER 0x{S.VILLAGER_CAREER:X}",
        f"#define UP_VILLAGER_LIKES 0x{S.VILLAGER_LIKES:X}",
        f"#define UP_VILLAGER_DISLIKES 0x{S.VILLAGER_DISLIKES:X}",
        f"#define UP_LIKE_COUNT {S.LIKE_COUNT}",
        f"#define UP_RUNNING_LIKE 0x{S.RUNNING_LIKE:X}",
        f"#define UP_UNITS_PER_YEAR {S.UNITS_PER_YEAR}",
        f"#define UP_OLD_HEAD_AGE {S.OLD_HEAD_AGE}",
        f"#define UP_COST_YOUTH {S.COST_YOUTH}",
        f"#define UP_COST_RUNNING {S.COST_RUNNING}",
        f"#define UP_COST_AGE_18 {S.COST_AGE_18}",
        f"#define UP_COST_APPEARANCE {S.COST_APPEARANCE}",
        f"#define UP_COST_ALL {S.COST_ALL}",
        f"#define UP_COST_DOUBLER {S.COST_DOUBLER}",
        f"#define UP_GS_VTABLE_FIELD 0x{S.GS_VTABLE_FIELD:X}",
        f"#define UP_GS_CTOR_LOAD_CALL 0x{S.GS_CTOR_LOAD_CALL:X}",
        f"#define UP_GS_LOAD_VSLOT 0x{S.GS_LOAD_VSLOT:X}",
        f"#define UP_GS_SAVE_VSLOT 0x{S.GS_SAVE_VSLOT:X}",
        f"#define UP_LDW_PATH_VSLOT 0x{S.LDW_PATH_VSLOT:X}",
        f"#define UP_SAVE_BACKUP_OFFSET 0x{S.SAVE_BACKUP_OFFSET:X}",
        f'#define UP_DOUBLERS_FOLDER "{S.DOUBLERS_FOLDER}"',
        f'#define UP_DOUBLERS_MAGIC "{S.DOUBLERS_MAGIC.decode("ascii")}"',
        f"#define UP_DOUBLERS_FILE_VERSION {S.DOUBLERS_FILE_VERSION}",
        f"#define UP_DOUBLERS_FILE_SIZE {S.DOUBLERS_FILE_SIZE}",
        f"#define UP_PAY_UPKEEP_MONEY 0x{S.PAY_UPKEEP_MONEY:X}",
        f"#define UP_PAY_UPKEEP_CALL 0x{S.PAY_UPKEEP_CALL:X}",
        f"#define UP_PAY_CAREER_MONEY 0x{S.PAY_CAREER_MONEY:X}",
        f"#define UP_PAY_CAREER_CALL 0x{S.PAY_CAREER_CALL:X}",
        f"#define UP_FOOD_GROCERY_STORE 0x{S.FOOD_GROCERY_STORE:X}",
        f"#define UP_FOOD_GROCERY_CALL 0x{S.FOOD_GROCERY_CALL:X}",
        f"#define UP_FOOD_FUND_STORE 0x{S.FOOD_FUND_STORE:X}",
        f"#define UP_FOOD_FUND_JUMP 0x{S.FOOD_FUND_JUMP:X}",
        f"#define UP_NEW_FAMILY_CALL 0x{S.NEW_FAMILY_CALL:X}",
        f"#define UP_DOUBLERS_BITS_WORD {S.DOUBLERS_BITS_WORD}",
        f"#define UP_DOUBLER_MONEY_BIT {S.DOUBLER_MONEY_BIT}",
        f"#define UP_DOUBLER_FOOD_BIT {S.DOUBLER_FOOD_BIT}",
        f"#define UP_COST_APPEARANCE_ALL {S.COST_APPEARANCE_ALL}",
        f"#define UP_YOUTH_UNITS {S.YOUTH_UNITS}",
        f"#define UP_YOUTH_FLOOR_UNITS {S.YOUTH_FLOOR_UNITS}",
        f"#define UP_AGE_18_UNITS {S.AGE_18_UNITS}",
        f"#define UP_GROWN_UP_UNITS {S.GROWN_UP_UNITS}",
        f"#define UP_HEAD_COUNT {S.HEAD_COUNT}",
        f"#define UP_BODY_COUNT {S.BODY_COUNT}",
        f"#define UP_HOLIDAY_FIRST {S.HOLIDAY_BODIES[0]}",
        f"#define UP_HOLIDAY_COUNT {len(S.HOLIDAY_BODIES)}",
        "",
        "enum UpPinIndex {",
    ]
    for p in S.PINS:
        out.append(f"    UP_PIN_{p.name.upper()},")
    out += ["    UP_PIN_COUNT", "};", ""]
    for p in [*S.PINS, S.SET_AGE_18]:
        out.append(f"// {p.name}: {p.note}")
        out.append(f"static const unsigned char kUpBytes_{p.name}[{len(p.bytes)}] = {{")
        out.append(_c_bytes(p.bytes))
        out.append("};")
        out.append(f"static const unsigned char kUpMask_{p.name}[{len(p.bytes)}] = {{")
        out.append(_c_bytes(p.mask()))
        out.append("};")
    out += ["", "static const UpPin kUpPins[UP_PIN_COUNT] = {"]
    for p in S.PINS:
        generated = int(p.name in S.OPTIONAL_PINS)
        out.append(f'    {{ "{p.name}", {len(p.bytes)}u, kUpBytes_{p.name}, kUpMask_{p.name}, {generated} }},')
    out += ["};", ""]
    return "\n".join(out)


def _code_ranges(data: bytes) -> list[tuple[int, int, int]]:
    """(file offset, size, virtual address) of every executable section."""
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    count = struct.unpack_from("<H", data, pe + 6)[0]
    opt = struct.unpack_from("<H", data, pe + 20)[0]
    base = struct.unpack_from("<I", data, pe + 24 + 28)[0]
    sec = pe + 24 + opt
    out = []
    for i in range(count):
        s = sec + i * 40
        vsize, va, rsize, raw, chars = struct.unpack_from("<IIII", data, s + 8) + (struct.unpack_from("<I", data,
                                                                                                        s + 36)[0],)
        if chars & 0x20000000:
            out.append((raw, min(vsize or rsize, rsize), base + va))
    return out


def _find(data: bytes, ranges, pin: Pin) -> list[int]:
    mask = pin.mask()
    key = next(k for k in range(len(pin.bytes)) if not mask[k])
    hits = []
    for raw, size, va in ranges:
        for pos in range(raw, raw + size - len(pin.bytes) + 1):
            if data[pos + key] != pin.bytes[key]:
                continue
            if all(mask[k] or data[pos + k] == pin.bytes[k] for k in range(len(pin.bytes))):
                hits.append(va + pos - raw)
    return hits


Pin = S.Pin


def resolve(exe: Path) -> dict[str, int | None]:
    """The DLL's algorithm: every stock pin exactly once; the money static and the money wrapper derived. The
    generated calc_price not found once: "price_multiplier" is None (the DLL charges the base prices)."""
    data = exe.read_bytes()
    ranges = _code_ranges(data)
    found = {}
    for p in S.PINS:
        hits = _find(data, ranges, p)
        if len(hits) != 1:
            if p.name in S.OPTIONAL_PINS:
                continue
            raise SiteError(f"{exe.name}: {p.name} found {len(hits)} times")
        found[p.name] = hits[0]

    def at(va: int, n: int) -> bytes:
        for raw, size, sva in ranges:
            if sva <= va < sva + size:
                return data[raw + va - sva: raw + va - sva + n]
        raise SiteError(f"{va:#x} is not in a code section")

    spend = found[S.PURCHASE_SPEND.name]
    money = struct.unpack("<I", at(spend + S.MONEY_OPERAND, 4))[0]
    wrapper = spend + S.MONEY_CALL + 5 + struct.unpack("<i", at(spend + S.MONEY_CALL + 1, 4))[0]
    if wrapper != found[S.MONEY_SPEND_WRAPPER.name]:
        raise SiteError(f"{exe.name}: the purchase's money call goes to {wrapper:#x}, not the money wrapper")
    hm = found[S.HANDLE_MOUSE.name]
    ctor = found[S.GS_CTOR.name]
    vtable = struct.unpack("<I", at(ctor + S.GS_VTABLE_FIELD, 4))[0]
    load = ctor + S.GS_CTOR_LOAD_CALL + 5 + struct.unpack("<i", at(ctor + S.GS_CTOR_LOAD_CALL + 1, 4))[0]
    if load != found[S.GS_LOAD.name]:
        raise SiteError(f"{exe.name}: theGameState's constructor calls {load:#x}, not the pinned Load")
    multiplier = None
    cp = found.get(S.CALC_PRICE.name)
    if cp is not None:
        for j in S.PRICE_JUMPS:
            if cp + j + 5 + struct.unpack("<i", at(cp + j + 1, 4))[0] != cp + S.PRICE_STUB:
                raise SiteError(f"{exe.name}: CalcPrice's return at +{j:#x} does not jump to the multiplier stub")
        multiplier = cp + S.PRICE_CALL + 5 + struct.unpack("<i", at(cp + S.PRICE_CALL + 1, 4))[0]
        at(multiplier, 1)                                # inside a code section
    doublers = None
    if all(name in found for name in S.DOUBLER_PINS):
        def target(site: int) -> int:
            return site + 5 + struct.unpack("<i", at(site + 1, 4))[0]
        up, job, bag, fund = (found[p.name] for p in (S.PAY_UPKEEP, S.PAY_CAREER, S.FOOD_GROCERY, S.FOOD_FUNDRAISER))
        store = at(bag + S.FOOD_GROCERY_STORE, 4)
        if at(up + S.PAY_UPKEEP_MONEY, 4) != at(job + S.PAY_CAREER_MONEY, 4) or at(up + S.PAY_UPKEEP_MONEY, 4) != \
                at(spend + S.MONEY_OPERAND, 4) or at(fund + S.FOOD_FUND_STORE, 4) != store:
            raise SiteError(f"{exe.name}: the Doublers' runs do not name one CMoney and one CFoodStore")
        pay, food = target(up + S.PAY_UPKEEP_CALL), target(bag + S.FOOD_GROCERY_CALL)
        if pay != target(job + S.PAY_CAREER_CALL) or food != target(fund + S.FOOD_FUND_JUMP):
            raise SiteError(f"{exe.name}: the Doublers' payments do not go to one salary and one food routine")
        reset = target(found[S.GS_NEW_FAMILY.name] + S.NEW_FAMILY_CALL)
        for va in (pay, food, reset):
            at(va, 1)                                    # inside a code section
        doublers = {"pay": pay, "food": food, "reset": reset}
    return {**{f"doublers_{k}": v for k, v in (doublers or {"pay": None, "food": None, "reset": None}).items()},
            "handle_mouse": hm, "sound_call": hm + S.SOUND_CALL, "money": money, "money_spend": wrapper,
            "price_multiplier": multiplier, "gs_vtable": vtable, "gs_load": load, "gs_save": found[S.GS_SAVE.name]}


def set_age_sites(exe: Path) -> list[int]:
    """Where the patcher's own Set Age to 18 row writes the age: the DLL changes it when there is exactly one."""
    data = exe.read_bytes()
    return [va + S.SET_AGE_WRITE for va in _find(data, _code_ranges(data), S.SET_AGE_18)]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write", action="store_true", help="write the header")
    ap.add_argument("--exe", action="append", default=[], help="an executable to prove the pins against")
    args = ap.parse_args()
    text = render_header()
    for exe in args.exe:
        sites = resolve(Path(exe))
        print(Path(exe).name, {k: hex(v) if v is not None else None for k, v in sites.items()})
    if args.write:
        HEADER.parent.mkdir(parents=True, exist_ok=True)
        HEADER.write_bytes(text.replace("\n", "\r\n").encode("ascii"))
        print(f"wrote {HEADER}")
    elif HEADER.is_file() and HEADER.read_bytes().replace(b"\r\n", b"\n").decode("ascii") != text:
        print("the header is stale: run with --write")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
