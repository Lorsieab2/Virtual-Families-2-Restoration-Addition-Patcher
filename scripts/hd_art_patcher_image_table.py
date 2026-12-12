"""Make src/hd_art_pipeline/vf2_patcher_images.json: the image records the patcher adds to theGraphicsManager, read
from a built "All Enabled" executable, so the HD art pipeline cuts every patcher picture the way the game does.

The linked executable keeps two arrays of 0x30-byte image records (+0 id, +4 file*, +8 columns, +0Ch rows,
+10h second part of the file name*, +14h files across, +18h files down; see scripts/build_vf2_image_table.py): the
stock ImageList, and the patcher's own records (furniture, props, the VF3 TVs, store icons, ...). This reads both by
walking the .data records whose file pointers lead to picture names, keeps the records that are not the stock
table's (src/vf2_game_pictures.json), and writes them with the executable's SHA-256.

    python scripts/hd_art_patcher_image_table.py --exe "<copy of Virtual Families 2 - Modded Bnnn - All Enabled.exe>"
    python scripts/hd_art_patcher_image_table.py --zip <release zip> --member <the exe's path in the zip>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
STOCK = REPO / "src" / "vf2_game_pictures.json"
OUT = REPO / "src" / "hd_art_pipeline" / "vf2_patcher_images.json"
RECORD = 0x30
PICTURE = (b".png", b".jpg", b".gif", b".bmp")


class Exe:
    def __init__(self, data: bytes):
        self.data = data
        pe = struct.unpack_from("<I", data, 0x3C)[0]
        count = struct.unpack_from("<H", data, pe + 6)[0]
        opt = pe + 24
        self.base = struct.unpack_from("<I", data, opt + 28)[0]
        table = opt + struct.unpack_from("<H", data, pe + 20)[0]
        self.sections = []
        for i in range(count):
            name = data[table + 40 * i:table + 40 * i + 8].rstrip(b"\0")
            _vsize, va, rsize, raw = struct.unpack_from("<IIII", data, table + 40 * i + 8)
            self.sections.append((name, va, rsize, raw))

    def string(self, va: int) -> str | None:
        rva = va - self.base
        for _name, start, size, raw in self.sections:
            if start <= rva < start + size:
                at = raw + rva - start
                end = self.data.find(b"\0", at, at + 160)
                text = self.data[at:end] if end > at else b""
                if text and all(32 <= b < 127 for b in text):
                    return text.decode("ascii")
                return None
        return None

    def record(self, at: int) -> dict | None:
        image, name, cols, rows, name2, across, down = struct.unpack_from("<7I", self.data, at)
        if image > 0x4000 or cols > 512 or rows > 512 or across > 8 or down > 8:
            return None
        file = self.string(name)
        file2 = self.string(name2) if name2 else None
        if file is None or (name2 and file2 is None):
            return None
        if not (file.lower().encode().endswith(PICTURE) or (file2 or "").lower().encode().endswith(PICTURE)
                or file == "No Graphic"):
            return None
        return {"id": image, "file": file, "file2": file2, "cols": cols, "rows": rows, "across": across,
                "down": down}

    def runs(self) -> list[list[dict]]:
        """Every run of two or more image records in the data sections."""
        out = []
        for name, _va, size, raw in self.sections:
            if name not in (b".data", b".rdata"):
                continue
            at, end = raw, raw + size - RECORD
            while at <= end:
                first = self.record(at)
                if first is None:
                    at += 4
                    continue
                run, nxt = [first], at + RECORD
                while nxt <= end and (r := self.record(nxt)) is not None:
                    run.append(r)
                    nxt += RECORD
                if len(run) >= 2:
                    out.append(run)
                    at = nxt
                else:
                    at += 4
        return out


def patcher_records(data: bytes) -> list[dict]:
    stock = {(e["file"].lower(), e["cols"], e["rows"], (e["file2"] or "").lower(), e["across"], e["down"])
             for e in json.loads(STOCK.read_text(encoding="utf-8"))["table"]}
    seen, out = set(), []
    for run in Exe(data).runs():
        for r in run:
            key = (r["file"].lower(), r["cols"], r["rows"], (r["file2"] or "").lower(), r["across"], r["down"])
            if key in stock or key in seen or r["file"] == "No Graphic":
                continue
            seen.add(key)
            out.append(r)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--exe", type=Path)
    ap.add_argument("--zip", type=Path)
    ap.add_argument("--member")
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args(argv)
    if a.exe:
        data, name = a.exe.read_bytes(), a.exe.name
    elif a.zip and a.member:
        data, name = zipfile.ZipFile(a.zip).read(a.member), Path(a.member).name
    else:
        ap.error("--exe, or --zip and --member, is needed")
    records = patcher_records(data)
    body = {"made_by": "scripts/hd_art_patcher_image_table.py", "exe": name,
            "exe_sha256": hashlib.sha256(data).hexdigest(), "records": records}
    a.out.write_text(json.dumps(body, indent=1) + "\n", encoding="utf-8")
    print(f"{len(records)} patcher image records -> {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
