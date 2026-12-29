"""VV's upgrade-row icons in vf2upgrades_b200.dll (the owner, 2026-12-13: "VV's icon and checkmark beside each
upgrade").

* the icons are the Virtual Villagers patcher's own, byte for byte (data/origins_icons_source.json: SHA-256 and git
  blob of each, as VV's assets/origins holds it), in runtime/native/b200upgrades/origins;
* b200upgrades.rc builds each under VV's resource number (vv1_origins_icons.rc:1-10), and build_b200upgrades.bat
  compiles it and links it into the shipped DLL and its test build;
* the Upgrades window gives each row VV's picture at x 8, its words from x 40, and the checkmark badge at x 22, 12
  units lower, on Grant Youth, Grant Running and Set Age to 18 (VV2's dialog 212);
* the badge is shown only where VV shows it: never on a Villager Upgrades row.
The window built for real, with its pictures, is in tests/test_b200_details_upgrades.py (the harness's "icons")."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / "runtime" / "native"
UP = NATIVE / "b200upgrades"
RECORD = json.loads((ROOT / "data" / "origins_icons_source.json").read_text(encoding="utf-8"))
VV_NUMBERS = {"104-tech-point-doubler.ico": 104, "105-food-point-doubler.ico": 105, "106-grant-youth.ico": 106,
              "108-grant-running.ico": 108, "109-upgrade-checkmark.ico": 109}


def _git_blob(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def test_the_icons_are_vvs_byte_for_byte():
    assert RECORD["source_repository"] == "Lorsieab2/Virtual-Villagers-Fun-Patcher"
    assert RECORD["source_folder"] == "assets/origins"
    assert RECORD["folder"] == "runtime/native/b200upgrades/origins"
    folder = ROOT / RECORD["folder"]
    assert sorted(p.name for p in folder.iterdir()) == sorted(RECORD["files"])
    for name, entry in RECORD["files"].items():
        data = (folder / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == entry["sha256"], name
        assert _git_blob(data) == entry["git_blob"], name
        assert data[:4] == b"\0\0\1\0", name                         # an icon file


def test_the_rc_builds_each_icon_under_vvs_number_and_the_bat_links_it():
    rc = (UP / "b200upgrades.rc").read_text(encoding="utf-8")
    lines = re.findall(r'^(\d+) ICON "origins/([^"]+)"$', rc, re.M)
    assert sorted(name for _, name in lines) == sorted(RECORD["files"])
    for number, name in lines:
        assert int(number) == VV_NUMBERS[name], name
    bat = (NATIVE / "build_b200upgrades.bat").read_text(encoding="utf-8")
    res = '"%ROOT%\\build\\vf2upgrades_b200.res"'
    assert ('rc /nologo /i "%ROOT%\\native\\b200upgrades" /fo' + res +
            ' "%ROOT%\\native\\b200upgrades\\b200upgrades.rc" || exit /b 1') in bat
    builds = [line for line in bat.splitlines() if "b200upgrades\\b200upgrades.cpp" in line and "cl " in line]
    assert len(builds) == 2 and all('b200upgrades.cpp" ' + res in line for line in builds)   # shipped and test
    assert bat.index("rc /nologo") < bat.index("cl /nologo")


def test_the_rows_have_vvs_picture_and_badge_places():
    src = (UP / "b200upgrades.cpp").read_text(encoding="utf-8")
    assert "enum { ICON_YOUTH = 106, ICON_RUNNING = 108, ICON_CHECK = 109 };" in src
    assert "static const int kRowIcons[] = { ICON_YOUTH, ICON_RUNNING, ICON_YOUTH, ICON_YOUTH };" in src
    assert "static const int kRows[] = { ROW_YOUTH, ROW_RUNNING, ROW_AGE18, ROW_APPEARANCE };" in src
    assert "static const int kBadgeRows = 3;" in src
    body = src[src.index("static int ShowUpgrades(HWND owner)"):]
    body = body[:body.index("return (int)DialogBoxIndirectParamW")]
    assert "t.Item(STATIC, SS_ICON, 8, y - 2, 24, 24, kRows[i] + ID_UP_ICON, L\"\");" in body
    assert "t.Item(STATIC, SS_LEFT, 40, y, 195, 10, -1," in body
    assert "t.Item(STATIC, SS_ICON, 22, 20 + 32 * i, 12, 12, kRows[i] + ID_UP_CHECK, L\"\");" in body
    # VV's badge ids: ID_CHECK_FIRST + VV's row (1100 Grant Youth, 1102 Grant Running, 1103 Set Age to 18)
    assert "ID_UP_CHECK = 100" in src and "enum { ROW_YOUTH = 1000, ROW_RUNNING = 1002, ROW_AGE18 = 1003," in src


def test_the_badge_is_shown_only_where_vv_shows_it():
    src = (UP / "b200upgrades.cpp").read_text(encoding="utf-8")
    # VV shows the badge only on an owned Tech or Food Point Doubler: here an owned Money or Food Doubler
    assert ("static bool RowChecked(int row) {\n    return (row == ROW_MONEY_DOUBLER || row == ROW_FOOD_DOUBLER) && "
            "DoublerOwned(row);\n}") in src.replace("\r\n", "\n")
    proc = src[src.index("static INT_PTR CALLBACK UpgradesProc("):]
    proc = proc[:proc.index("if (msg == WM_COMMAND")]
    assert "SetIcon(dlg, kRows[i] + ID_UP_ICON, kRowIcons[i]);" in proc
    assert "ShowWindow(GetDlgItem(dlg, kRows[i] + ID_UP_CHECK), RowChecked(kRows[i]) ? SW_SHOW : SW_HIDE);" in proc


def test_the_doublers_have_vvs_pictures_and_the_checkmark_while_owned():
    src = (UP / "b200upgrades.cpp").read_text(encoding="utf-8")
    assert "enum { ICON_MONEY_DOUBLER = 104, ICON_FOOD_DOUBLER = 105 };" in src
    assert "static const int kDoublerIcons[] = { ICON_MONEY_DOUBLER, ICON_FOOD_DOUBLER };" in src
    proc = src[src.index("static INT_PTR CALLBACK UpgradesProc("):]
    proc = proc[:proc.index("if (msg == WM_COMMAND")]
    assert "SetIcon(dlg, kDoublerRows[i] + ID_UP_ICON, kDoublerIcons[i]);" in proc
    assert ("ShowWindow(GetDlgItem(dlg, kDoublerRows[i] + ID_UP_CHECK), RowChecked(kDoublerRows[i]) ? SW_SHOW : "
            "SW_HIDE);") in proc
    assert 'DoublerOwned(kDoublerRows[i]) ? TRW(L"Remove") : TRW(L"Buy")' in proc
