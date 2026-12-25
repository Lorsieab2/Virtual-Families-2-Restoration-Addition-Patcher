#!/usr/bin/env python3
"""Prove the Random Events Scale With Money sites and emit the DLL's header.

    gen_b200_money_events_sites.py [--write] [--exe "<Virtual Families 2 - B200>.exe" ...]

check() proves what the sites module says of its own bytes (each hooked offset is an E8 call whose displacement is a
wildcard, each field a 4-byte wildcard, every layout constant an operand of a pinned run, the events listed once);
render_header() is the header, a pure function of runtime/b200_money_events_sites.py; resolve(exe) is the DLL's
algorithm in Python (every pin found exactly once in the executable sections) plus every cross-check the DLL makes:
the fields of one name read the same address, the calls of one name call the same target, the two compose calls call
the same routine, The Broken Window's money call is The Talent Scout's, every run names the same CMoney, and the event
count is 1..7Fh.

PROVEN: resolve() found every pin exactly once, with every cross-check agreeing, on the B200 and B209 core executables
(and the B213 core), each pin where runtime/b200_money_events_sites.py's `va` says on B200 (its PROVEN paragraph).
"""
from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

RUNTIME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RUNTIME))
import b200_money_events_sites as S  # noqa: E402

HEADER = RUNTIME / "native" / "b200moneyevents" / "b200moneyevents_sites.h"


class SiteError(Exception):
    pass


def _wild4(p: S.Pin, off: int) -> bool:
    return all(off + k in p.wild for k in range(4))


def check() -> None:
    names = [p.name for p in S.PINS]
    if len(set(names)) != len(names):
        raise SiteError("two pins share a name")
    for p in S.PINS:
        if not p.wild or len(p.bytes) < 16:
            raise SiteError(f"{p.name}: too short, or no wildcard")
        if p.hook is not None and (p.bytes[p.hook] != 0xE8 or not _wild4(p, p.hook + 1)):
            raise SiteError(f"{p.name}: +{p.hook:#x} is not a call with a wildcard displacement")
        for field, offs in p.fields.items():
            for off in offs:
                if not _wild4(p, off):
                    raise SiteError(f"{p.name}: {field} +{off:#x} is not a 4-byte wildcard")
        for call, offs in p.calls.items():
            for off in offs:
                if p.bytes[off] != 0xE8 or not _wild4(p, off + 1):
                    raise SiteError(f"{p.name}: {call} +{off:#x} is not a call")
        if p.count is not None and (p.count not in p.wild or p.bytes[p.count - 2:p.count] != b"\x83\xFE"):
            raise SiteError(f"{p.name}: the count is not cmp esi's wildcard imm8")
        covered = set()
        for offs in p.fields.values():
            for off in offs:
                covered.update(range(off, off + 4))
        for offs in p.calls.values():
            for off in offs:
                covered.update(range(off + 1, off + 5))
        if p.hook is not None:
            covered.update(range(p.hook + 1, p.hook + 5))
        if p.count is not None:
            covered.add(p.count)
        stray = [w for w in p.wild if w not in covered]
        # A wildcard the DLL does not read is a call displacement it does not use: each must follow an E8.
        for w in stray:
            start = w
            while start - 1 in p.wild:
                start -= 1
            if p.bytes[start - 1] != 0xE8 or not _wild4(p, start):
                raise SiteError(f"{p.name}: wildcard +{w:#x} is neither a field nor a call displacement")
    open_run, click_run = S.IED_OPEN_COMPOSE.bytes, S.IED_CLICK_COMPOSE.bytes
    operands = (
        (open_run, bytes([0x8B, 0x4B, S.DIALOG_EVENT]), "the constructor reads the event at +50h"),
        (open_run, bytes([0xFF, 0x50, S.EVENT_CALC_AWARD_VSLOT]), "CalcAward is vtable +3Ch"),
        (open_run, bytes([0xFF, 0x50, S.EVENT_DESCRIPTION_VSLOT]) + b"\x50\x8B\xCB\xE8",
         "the composed description is vtable +0Ch"),
        (click_run, b"\x89\x96" + struct.pack("<I", S.DIALOG_CHOICE), "the choice is stored at +830h"),
        (click_run, bytes([0x8B, 0x4E, S.DIALOG_EVENT]), "HandleMessage reads the event at +50h"),
        (click_run, bytes([0xFF, 0x50, S.EVENT_RESULT_VSLOT]) + b"\x50\x8B\xCE\xE8", "the result text is vtable +2Ch"),
        (S.EV_BILL_MONEY.bytes, bytes([0x89, 0x46, S.EVENT_AWARD]), "the award is +0Ch"),
        (S.EV_SCOUT_PAY.bytes, bytes([0x66, 0x0F, 0x6E, 0x46, S.EVENT_AWARD]), "the scout pays the award at +0Ch"),
    )
    for run, needle, what in operands:
        if needle not in run:
            raise SiteError(f"not in the pinned code: {what}")
    if S.IED_OPEN_COMPOSE.hook != len(open_run) - 5 or S.IED_CLICK_COMPOSE.hook != len(click_run) - 5:
        raise SiteError("each compose run must end with its compose call")
    ids = [e[0] for e in S.EVENTS]
    if len(set(ids)) != len(ids) or S.BROKEN_WINDOW_DESCRIPTION in ids:
        raise SiteError("an event listed twice")
    for sid, name, when in S.EVENTS:
        if not when & (S.OPEN | S.CLICK | S.CLICK_B) or when & ~(S.OPEN | S.CLICK | S.CLAMP | S.CLICK_B):
            raise SiteError(f"{name}: no rule")


def _c_bytes(data: bytes, indent: str = "    ") -> str:
    rows = []
    for i in range(0, len(data), 24):
        rows.append(indent + ", ".join(f"0x{b:02X}" for b in data[i:i + 24]) + ",")
    return "\n".join(rows)


def render_header() -> str:
    check()
    out = [
        "// GENERATED by runtime/tools/gen_b200_money_events_sites.py from runtime/b200_money_events_sites.py.",
        "// Do not edit. The DLL holds no game address: it searches the live executable for each pinned run (mask 1 =",
        "// wildcard: a relocated field or a call displacement), reads the globals and call targets out of the runs it",
        "// found, and retargets three calls. It installs nothing unless every pin is found exactly once and every",
        "// derivation agrees.",
        "// PROVEN: every pin found exactly once, every derivation agreeing, on the B200 and B209 core executables.",
        "#pragma once",
        "",
        "struct MoneyPin { const char *name; unsigned len; const unsigned char *bytes; const unsigned char *mask; };",
        "struct MoneyEvent { unsigned description; unsigned when; };",
        "",
        f"#define ME_STATUS_MAGIC 0x{S.STATUS_MAGIC:08X}u",
        f"#define ME_PROVEN {1 if S.PROVEN else 0}",
        f"#define ME_DIALOG_EVENT 0x{S.DIALOG_EVENT:X}u",
        f"#define ME_DIALOG_CHOICE 0x{S.DIALOG_CHOICE:X}u",
        f"#define ME_EVENT_AWARD 0x{S.EVENT_AWARD:X}u",
        f"#define ME_EVENT_DESCRIPTION_VSLOT 0x{S.EVENT_DESCRIPTION_VSLOT:X}u",
        f"#define ME_EVENT_LIST_MAX 0x{S.EVENT_LIST_MAX:X}u",
        f"#define ME_OPEN {S.OPEN}u",
        f"#define ME_CLICK {S.CLICK}u",
        f"#define ME_CLAMP {S.CLAMP}u",
        f"#define ME_CLICK_B {S.CLICK_B}u",
        f"#define ME_BROKEN_WINDOW_DESCRIPTION {S.BROKEN_WINDOW_DESCRIPTION}u",
        "",
        "enum MoneyPinIndex {",
    ]
    for p in S.PINS:
        out.append(f"    ME_PIN_{p.name.upper()},")
    out += ["    ME_PIN_COUNT", "};", ""]
    # The offsets the DLL uses, each named after its pin.
    open_p, click_p, list_p = S.IED_OPEN_COMPOSE, S.IED_CLICK_COMPOSE, S.IE_EVENT_LIST
    bill_p, scout_p, window_p = S.EV_BILL_MONEY, S.EV_SCOUT_PAY, S.EV_WINDOW_PAY
    defines = [
        ("ME_OPEN_COMPOSE_CALL", open_p.hook),
        ("ME_CLICK_COMPOSE_CALL", click_p.hook),
        ("ME_WINDOW_MONEY_CALL", window_p.hook),
        ("ME_EVENT_LIST_FIELD_A", list_p.fields["event_list"][0]),
        ("ME_EVENT_LIST_FIELD_B", list_p.fields["event_list"][1]),
        ("ME_EVENT_COUNT_IMM8", list_p.count),
        ("ME_SCOUT_MONEY_FIELD", scout_p.fields["money"][0]),
        ("ME_SCOUT_MONEY_CALL", scout_p.calls["money_call"][0]),
        ("ME_WINDOW_MONEY_FIELD", window_p.fields["money"][0]),
        ("ME_BILL_UPDATE_INTEREST_CALL_A", bill_p.calls["update_interest"][0]),
        ("ME_BILL_UPDATE_INTEREST_CALL_B", bill_p.calls["update_interest"][1]),
    ]
    for name, value in defines:
        out.append(f"#define {name} 0x{value:X}u")
    money = bill_p.fields["money"]
    out.append(f"static const unsigned kMeBillMoneyFields[{len(money)}] = {{ "
               + ", ".join(f"0x{o:X}u" for o in money) + " };")
    out.append("")
    for p in S.PINS:
        out.append(f"// {p.name}: {p.note}")
        out.append(f"static const unsigned char kMeBytes_{p.name}[{len(p.bytes)}] = {{")
        out.append(_c_bytes(p.bytes))
        out.append("};")
        out.append(f"static const unsigned char kMeMask_{p.name}[{len(p.bytes)}] = {{")
        out.append(_c_bytes(p.mask()))
        out.append("};")
    out += ["", "static const MoneyPin kMePins[ME_PIN_COUNT] = {"]
    for p in S.PINS:
        out.append(f'    {{ "{p.name}", {len(p.bytes)}u, kMeBytes_{p.name}, kMeMask_{p.name} }},')
    out += ["};", "", f"static const MoneyEvent kMeEvents[{len(S.EVENTS)}] = {{"]
    for sid, name, when in S.EVENTS:
        flags = " | ".join(f for f, bit in (("ME_OPEN", S.OPEN), ("ME_CLICK", S.CLICK), ("ME_CLICK_B", S.CLICK_B),
                                                ("ME_CLAMP", S.CLAMP))
                           if when & bit)
        out.append(f"    {{ {sid}u, {flags} }},   // {name}")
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
        vsize, va, rsize, raw = struct.unpack_from("<IIII", data, s + 8)
        chars = struct.unpack_from("<I", data, s + 36)[0]
        if chars & 0x20000000:
            out.append((raw, min(vsize or rsize, rsize), base + va))
    return out


def _find(data: bytes, ranges, pin: S.Pin) -> list[int]:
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


def resolve(exe: Path) -> dict[str, int]:
    """The DLL's algorithm: every pin exactly once, then every derivation the DLL checks."""
    data = exe.read_bytes()
    ranges = _code_ranges(data)
    found: dict[str, int] = {}
    for p in S.PINS:
        hits = _find(data, ranges, p)
        if len(hits) != 1:
            raise SiteError(f"{exe.name}: {p.name} found {len(hits)} times")
        found[p.name] = hits[0]

    def at(va: int, n: int) -> bytes:
        for raw, size, sva in ranges:
            if sva <= va < sva + size:
                return data[raw + va - sva: raw + va - sva + n]
        raise SiteError(f"{va:#x} is not in a code section")

    def dword(va: int) -> int:
        return struct.unpack("<I", at(va, 4))[0]

    def target(va: int) -> int:
        return (va + 5 + struct.unpack("<i", at(va + 1, 4))[0]) & 0xFFFFFFFF

    def one(values: list[int], what: str) -> int:
        if len(set(values)) != 1:
            raise SiteError(f"{exe.name}: {what} disagree: {[hex(v) for v in values]}")
        return values[0]

    out = dict(found)
    money = []
    for p in (S.EV_BILL_MONEY, S.EV_SCOUT_PAY, S.EV_WINDOW_PAY):
        money += [dword(found[p.name] + off) for off in p.fields["money"]]
    out["money"] = one(money, "the CMoney fields")
    lists = [dword(found["ie_event_list"] + off) for off in S.IE_EVENT_LIST.fields["event_list"]]
    out["event_list"] = one(lists, "the mEventList fields")
    count = at(found["ie_event_list"] + S.IE_EVENT_LIST.count, 1)[0]
    if not 1 <= count <= S.EVENT_LIST_MAX:
        raise SiteError(f"{exe.name}: event count {count}")
    out["event_count"] = count
    out["update_interest"] = one([target(found["ev_bill_money"] + off)
                                  for off in S.EV_BILL_MONEY.calls["update_interest"]], "UpdateInterest calls")
    out["money_call"] = one([target(found["ev_scout_pay"] + S.EV_SCOUT_PAY.calls["money_call"][0]),
                             target(found["ev_window_pay"] + S.EV_WINDOW_PAY.calls["money_call"][0])],
                            "the money calls")
    out["compose"] = one([target(found["ied_open_compose"] + S.IED_OPEN_COMPOSE.hook),
                          target(found["ied_click_compose"] + S.IED_CLICK_COMPOSE.hook)], "the compose calls")
    return out


def expected_mismatches(sites: dict[str, int]) -> list[str]:
    """The pins not where Family History's proven B200 pins put them (only meaningful for the B200 core)."""
    return [f"{p.name} at {sites[p.name]:#x}, expected {p.va:#x}" for p in S.PINS
            if p.va is not None and sites.get(p.name) != p.va]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write", action="store_true", help="write the header")
    ap.add_argument("--exe", action="append", default=[], help="an executable to prove the pins against")
    args = ap.parse_args()
    text = render_header()
    for exe in args.exe:
        sites = resolve(Path(exe))
        print(Path(exe).name, {k: hex(v) for k, v in sites.items()})
        for line in expected_mismatches(sites):
            print("  note:", line)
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
